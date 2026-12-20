# Models, inference and integrations

[Handbook](README.md) / 06     ·     [Next — operations](operations.md)

## Which model does what?

| System | Input → output | Runtime |
| --- | --- | --- |
| `all-MiniLM-L6-v2` | Text → 384-dimensional embedding | Chroma's `ONNXMiniLM_L6_V2` in the API process |
| `Qwen/Qwen3-1.7B` | Prompt and source text → generated answer or intermediate summary | Hugging Face Transformers in the local Qwen container |
| Gemini | Role question, selected evidence and matching history → hosted answer | Optional Google Interactions API over HTTPS |

The pipeline uses pretrained inference. There is no training job or feedback-driven fine-tuning. Chroma is the vector database. Qwen is the generator. MiniLM is the embedder. Keeping those concerns separate allows retrieval to operate without loading the full language model in the API process.

## An inference request

1. [The nodes](../services/api/app/agents/graphs/learning/nodes.py) construct a role prompt or call [the document workflow](../services/api/app/rag/documents.py). Document prompts number evidence and instruct the model to ignore instructions embedded in the passages.
2. [ModelGateway.generate](../services/api/app/models/gateway.py) chooses a provider. The Qwen payload uses [two chat messages](../services/api/app/models/qwen3_model.py), temperature 0.25, an output limit and `enable_thinking=false` at both the request and template levels.
3. [The Qwen server](../services/qwen/server.py) loads the tokenizer and weights once at startup. It applies the chat template, calculates prompt space and runs `model.generate` under PyTorch inference mode on CPU.
4. Streaming generation uses `AsyncTextIteratorStreamer` to emit OpenAI-style SSE deltas. The gateway passes visible text to LangGraph. The public FastAPI chat route converts that into newline-delimited JSON. Non-streaming calls return a completed JSON response.
5. The API validates document references after generation. Clients replace interim text with the canonical saved response. The UI displays the actual answering model.

## Routing rules

| Request | Provider behavior |
| --- | --- |
| Attachments present | Force Qwen, including summaries and follow-ups |
| Explicit Qwen | Call the configured compatible endpoint |
| Explicit Gemini | Require a configured key and accessible model. Fail if unavailable |
| Auto | Try Gemini when a key exists. If it fails before visible output, allow Qwen when enabled |
| Auto without a usable provider | With no configured Gemini key and automatic Qwen disabled, the gateway can return a local evidence preview |

The Gemini adapter uses `store: false`, filters thought parts and handles multiple response shapes. It may retry one transient 502/503/504 or 429 before output begins. The latter respects a bounded Retry-After or retry delay. No fallback replays partial text after streaming has begun. The app's sample Gemini model name is a configuration value. Verify availability with your account before enabling it.

## Context and latency

| Budget | Behavior |
| --- | --- |
| Native Qwen context | `GET /health` reports `max_position_embeddings`. This deployment reports 40,960 tokens including the answer |
| Role history | The latest 12 matching messages appear in the normal prompt. For Qwen, up to 12 preceding messages contribute up to 1,024 extra tokens when present |
| Overflow | The local server trims earlier dialogue when it can identify the history block. A prompt that still cannot fit returns 422 |
| Final answer | `QWEN_MAX_TOKENS` defaults to 1,024. API settings accept 32–2,048. The model can finish earlier |
| Summary notes | At most 192 new tokens per intermediate request, subject to the configured ceiling |
| CPU | Compose sends `QWEN_CPU_THREADS` to `OMP_NUM_THREADS`. Default 4. Benchmark on the target host |
| Timeouts | Non-document turns have an outer 119-second Gemini or 610-second Qwen/Auto budget. Qwen HTTP read timeout is 600 seconds. Document turns allow multiple calls. The browser resets its inactivity timer on text |

Document Q&A uses a short contextual rewrite rather than a full role-history prompt. The extra history allowance affects the bundled Qwen server. A different OpenAI-compatible server may ignore or reject fields such as `earlier_history` or `chat_template_kwargs`.

For a fair speed comparison, warm the model first, then alternate identical prompts and hold CPU settings, sampling and concurrency constant. Record time to first visible token and total completion time separately. Increasing a ceiling does not force the model to fill it. Additional prompt tokens, longer generations and repeated summary calls still consume CPU time.

## Integration boundaries

- **Docker networking.** The API uses `http://qwen:30000/v1` in Compose. A native API normally uses `http://localhost:30000/v1`. The local server exposes health, `GET /v1/models` and `POST /v1/chat/completions`.
- **Model identity.** Changing the API's `QWEN_MODEL` label alone does not replace weights. Change the server's `MODEL_NAME`, verify tokenizer and template compatibility, rebuild Qwen and check actual memory use.
- **Embedding compatibility.** The [Python project](../pyproject.toml) constrains tokenizers to the 0.22 series for Chroma's ONNX tokenizer. The [API image](../services/api/Dockerfile) preloads the embedding model. A native install caches it at first use.
- **Changing the embedder.** For a Qwen embedding model or Nomic experiment, version the collection and re-embed both corpora from authorized source material. Use the same encoder at query time. Compare retrieval quality before switching. Keep the existing collections for rollback.
- **Privacy.** The default document path calls the configured Qwen endpoint. Overriding its base URL changes where evidence is sent. A Gemini role turn can send role history and evidence externally. The browser should never receive provider keys.

[Provider tests](../services/api/tests/test_gateway.py) · [Qwen container](../services/qwen/Dockerfile) · [Agent extension plan](uml.md#future-tool-loop)
