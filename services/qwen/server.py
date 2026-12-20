import asyncio
import json
from contextlib import asynccontextmanager
from threading import Event

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from transformers import AsyncTextIteratorStreamer, AutoModelForCausalLM, AutoTokenizer

MODEL_NAME = "Qwen/Qwen3-1.7B"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str = MODEL_NAME
    messages: list[ChatMessage] = Field(min_length=1)
    earlier_history: str = ""
    temperature: float = 0.25
    max_tokens: int = Field(default=1024, ge=1)
    enable_thinking: bool = False
    stream: bool = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    app.state.model = AutoModelForCausalLM.from_pretrained(
        MODEL_NAME,
        dtype="auto",
        device_map="cpu",
        low_cpu_mem_usage=True,
    )
    app.state.model.eval()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "context_tokens": app.state.model.config.max_position_embeddings}


@app.get("/v1/models")
def models():
    return {
        "object": "list",
        "data": [{"id": MODEL_NAME, "object": "model", "owned_by": "local"}],
    }


@app.post("/v1/chat/completions")
def chat_completions(request: ChatCompletionRequest):
    messages = [{"role": message.role, "content": message.content} for message in request.messages]
    # Allow 1,024 extra tokens before the usual twelve-message history. No extra
    # tokenization or padding on shorter conversations.
    if request.earlier_history:
        older = app.state.tokenizer.encode(request.earlier_history, add_special_tokens=False)
        prior = app.state.tokenizer.decode(older[-1024:], skip_special_tokens=True)
        messages[-1]["content"] = messages[-1]["content"].replace(
            "CONVERSATION HISTORY:\n", f"CONVERSATION HISTORY:\n{prior}\n", 1,
        )
    text = app.state.tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=request.enable_thinking,
    )
    model_inputs = app.state.tokenizer([text], return_tensors="pt")
    # Use the model's full native context. Only trim older dialogue, never the question.
    available = app.state.model.config.max_position_embeddings - request.max_tokens
    if model_inputs.input_ids.shape[1] > available:
        prefix, marker, tail = messages[-1]["content"].rpartition("\n\nQUESTION:\n")
        if marker and prefix.startswith("CONVERSATION HISTORY:"):
            history = app.state.tokenizer.encode(prefix, add_special_tokens=False)
            drop = model_inputs.input_ids.shape[1] - available + 16
            recent = app.state.tokenizer.decode(history[drop:], skip_special_tokens=True)
            messages[-1]["content"] = "CONVERSATION HISTORY:\n" + recent + marker + tail
            text = app.state.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True,
                enable_thinking=request.enable_thinking,
            )
            model_inputs = app.state.tokenizer([text], return_tensors="pt")
        if model_inputs.input_ids.shape[1] > available:
            raise HTTPException(422, "Prompt and requested reply exceed the model context.")
    model_inputs = model_inputs.to(app.state.model.device)

    stopped = Event()

    @torch.inference_mode()
    def generate(streamer=None):
        return app.state.model.generate(
            **model_inputs,
            max_new_tokens=request.max_tokens,
            temperature=request.temperature,
            do_sample=request.temperature > 0,
            streamer=streamer,
            stopping_criteria=[lambda *args, **kwargs: stopped.is_set()],
        )

    if request.stream and not request.enable_thinking:
        async def chunks():
            streamer = AsyncTextIteratorStreamer(
                app.state.tokenizer, skip_prompt=True, skip_special_tokens=True,
            )
            try:
                async with asyncio.TaskGroup() as group:
                    group.create_task(asyncio.to_thread(generate, streamer))
                    async for text in streamer:
                        if text:
                            chunk = {"choices": [{"delta": {"content": text}}]}
                            yield f"data: {json.dumps(chunk)}\n\n"
                yield "data: [DONE]\n\n"
            finally:
                stopped.set()

        return StreamingResponse(chunks(), media_type="text/event-stream")

    generated_ids = generate()
    prompt_length = model_inputs.input_ids.shape[1]
    output_ids = generated_ids[0][prompt_length:].tolist()

    decoded = app.state.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    reasoning_content = ""
    content = decoded
    if "</think>" in decoded:
        reasoning_content, content = decoded.split("</think>", maxsplit=1)
        reasoning_content = reasoning_content.strip()
        content = content.strip()
    return {
        "id": "chatcmpl-qwen3",
        "object": "chat.completion",
        "model": request.model or MODEL_NAME,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                    "reasoning_content": reasoning_content,
                },
                "finish_reason": "stop",
            }
        ],
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=30000)
