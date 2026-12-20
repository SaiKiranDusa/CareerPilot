import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.db.repository import ChatRepository
from app.models.gateway import GeminiRateLimited, ModelUnavailable
from app.rag.store import get_store
from app.schemas.chat import ChatTurnRequest, ChatTurnResponse

GENERIC_ERROR = "Sorry something went wrong, please try again."
RATE_LIMIT_ERROR = "Gemini reached its rate or quota limit (too many requests). Try again later."


def title_from_message(message: str) -> str:
    normalized = " ".join(message.split())
    if len(normalized) <= 60:
        return normalized or "New conversation"
    return f"{normalized[:57].rstrip()}..."


async def process_turn(
    request: ChatTurnRequest,
    repository: ChatRepository,
    graph: Any,
) -> ChatTurnResponse:
    async for event in turn_events(request, repository, graph, stream=False):
        if isinstance(event, ChatTurnResponse):
            return event
    raise ModelUnavailable("No reply received.")


async def turn_events(
    request: ChatTurnRequest, repository: ChatRepository, graph: Any, *, stream: bool = True,
) -> AsyncIterator[str | ChatTurnResponse]:
    thread_id = request.thread_id or await repository.create_thread(title_from_message(request.message))
    if request.thread_id and not await repository.thread_exists(thread_id):
        raise LookupError("Conversation not found")
    documents = await asyncio.to_thread(lambda: get_store().submit(thread_id))
    history = [
        {"role": message["role"], "content": message["content"]}
        for message in await repository.get_thread_messages(thread_id)
        if not message.get("metadata", {}).get("failed")
        and bool(message.get("metadata", {}).get("document_turn")) == bool(documents)
    ]
    inputs = {
        "thread_id": thread_id,
        "documents": documents,
        "message": request.message,
        "role_id": request.role_id,
        "model_preference": "qwen" if documents else request.model_preference,
        "history": history[-24:] if request.model_preference != "gemini" else history[-12:],
        "stream": stream,
    }
    config = {"configurable": {"thread_id": thread_id}}
    failed = False
    try:
        # Summaries have multiple bounded model calls, each with its own timeout.
        timeout = None if documents else (610 if request.model_preference != "gemini" else 119)
        async with asyncio.timeout(timeout):
            if stream:
                async for kind, value in graph.astream(
                    inputs, config=config, stream_mode=["custom", "values"]
                ):
                    if kind == "custom":
                        yield value
                    else:
                        result = value
            else:
                result = await graph.ainvoke(inputs, config=config)
    except Exception as exc:
        # Keep the same atomic user/assistant write as a successful turn.
        if not isinstance(exc, ModelUnavailable):
            logging.exception("Chat generation failed")
        failed = True
        result = {
            "answer": RATE_LIMIT_ERROR if isinstance(exc, GeminiRateLimited) else GENERIC_ERROR,
            "intent": "ERROR",
            "model_used": "",
            "citations": [],
        }
    turn_id = await repository.save_turn(
        thread_id,
        request.message,
        result["answer"],
        {
            "intent": result["intent"],
            "role_id": request.role_id,
            "model_used": result["model_used"],
            "citations": result["citations"],
            "failed": failed,
            "document_turn": bool(documents),
            "attachments": documents,
        },
    )
    if await repository.get_thread_title(thread_id) == "New conversation":
        await repository.set_thread_title(thread_id, title_from_message(request.message))
    if failed:
        raise ModelUnavailable(result["answer"])
    yield ChatTurnResponse(
        thread_id=thread_id,
        turn_id=turn_id,
        attachments=documents,
        answer=result["answer"],
        intent=result["intent"],
        role_id=request.role_id,
        model_used=result["model_used"],
        citations=result["citations"],
        needs_clarification=result.get("needs_clarification", False),
    )


__all__ = ["ModelUnavailable", "process_turn", "turn_events", "title_from_message"]
