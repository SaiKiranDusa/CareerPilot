# CareerPilot API

See the CareerPoint [backend contracts](../../docs/backend.md), [RAG implementation](../../docs/retrieval.md) and [operations guide](../../docs/operations.md).

## Run locally

For the full local stack, follow the Docker Compose instructions in the repository [README](../../README.md). To run only the API, use a reachable PostgreSQL instance, then from the repository root:

```powershell
uv python install 3.13.17
uv sync --python 3.13.17
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv run -- python -m uvicorn app.main:app --app-dir services/api --reload
```

Copy `.env.example` to `.env` and set `DATABASE_URL` to the PostgreSQL instance. uv manages the `.venv` and lockfile; no direct pip invocation is needed. Startup initializes the PostgreSQL-backed LangGraph checkpointer and app tables.

The API listens on `http://localhost:8000`. Swagger UI is available at `/docs`. Set `GEMINI_API_KEY` for the default Gemini Helium model. Auto tries Gemini first and can fall back to Qwen before streaming starts. The Compose API reaches Qwen at `http://qwen:30000/v1` by default. Use `QWEN_DOCKER_BASE_URL` to override it.

## API endpoints

- `GET /health/live`, `GET /health/ready`
- `GET /api/v1/roles`
- `POST /api/v1/chat` (create a conversation, optionally passing `message` to generate its title)
- `GET /api/v1/chat` (list conversations)
- `POST /api/v1/chat/{thread_id}/user-message` (RAG/graph entry point). Add `?stream=true` for newline-delimited JSON, with `delta` text as it arrives, then `done` containing the saved turn or `error` on failure. Omitting the flag returns a single JSON response.
- `POST /api/v1/chat/{thread_id}/title`
- `POST /api/v1/chat/{thread_id}/attachments` accepts multipart uploads with repeated `files` fields and returns all active attachments. Reopen a chat to retrieve its `attachments` list.
- `DELETE /api/v1/chat/{thread_id}/attachments/{file_id}` removes an unsubmitted attachment. Submitted files are locked and return 409. User messages retain a snapshot in `metadata.attachments`.
- `DELETE /api/v1/chat/{thread_id}`
- `POST /api/v1/chat/turns` (legacy-compatible alias)
- `GET /api/v1/chat/threads/{thread_id}`

This phase is a single-user tutor foundation. It does not include authentication, tenant isolation, external tool execution, or email/calendar access. Do not expose it to the public internet until authentication, authorization, tenant isolation, and secret management are implemented.

Role answers use at most three ranked sources. Document Q&A retrieves up to four passages and summaries use all sections. Document citations retain their page and extracted line references after reopening. Gemini retries a transient overload or rate limit at most once before any text arrives. An interrupted reply is never automatically replayed.
