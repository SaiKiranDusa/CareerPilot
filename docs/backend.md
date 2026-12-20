# FastAPI, LangGraph and storage

[Handbook](README.md) / 04     ·     [Next — document pipeline](retrieval.md)

## Startup

[create_app](../services/api/app/main.py) loads [settings](../services/api/app/core/config.py), configures CORS for one web origin and registers the health and versioned routers. Its lifespan starts an async psycopg pool, waits for connectivity, prepares `AsyncPostgresSaver`, applies [schema.sql](../services/api/app/db/schema.sql) and builds the graph. The pool closes at shutdown. [Dependencies](../services/api/app/api/deps.py) resolve the shared graph and repository from application state.

## HTTP contract

All application paths below are relative to `/api/v1`. The two health routes live at the server root. The [route definitions](../services/api/app/api/v1/chat.py) and [Pydantic models](../services/api/app/schemas/chat.py) define the wire contract.

| Method | Path | Input and output |
| --- | --- | --- |
| GET | `/roles` | Role IDs, display names, Markdown readiness and document counts |
| POST | `/chat` | Optional title or message. Returns 201 with thread ID and title |
| GET | `/chat` | Thread summaries ordered by most recent update |
| GET | `/chat/threads/{id}` | Title, current attachments and ordered messages with metadata |
| POST | `/chat/{id}/attachments` | Multipart `files` fields. Returns 201 with all current files, including locked ones |
| DELETE | `/chat/{id}/attachments/{file_id}` | Removes an unlocked file. 204 for removal or an absent file. 409 for a submitted file |
| POST | `/chat/{id}/user-message` | Message, role ID and preference. Add `?stream=true` for NDJSON |
| POST | `/chat/turns` | Non-streaming alternative with an optional body `thread_id`. Omitting it creates a thread |
| POST | `/chat/{id}/title` | Uses request text or first user question as the title seed |
| DELETE | `/chat/{id}` | Removes the chat and its scoped vectors, messages and checkpoints. Returns 204 |

The role defaults to `ai_engineer`. Preferences are `gemini`, `qwen` and `auto`. Messages accept 1–12,000 characters. Generated titles normalize whitespace and truncate at 60 characters. Explicit titles accept up to 120 characters.

## Exercise the API

Use PowerShell 7 from the project root with a running stack. This creates a new sample chat. Use only the returned ID in the final cleanup command.

```powershell
$base = 'http://localhost:8000/api/v1/chat'
$chat = Invoke-RestMethod -Method Post -Uri $base -ContentType 'application/json' -Body '{}'
$id = $chat.thread_id
$form = @{ files = Get-Item docs/examples/workshop.txt }
$files = Invoke-RestMethod -Method Post -Uri "$base/$id/attachments" -Form $form
$body = @{message='Which room hosts the workshop?'; model_preference='qwen'} | ConvertTo-Json
$turn = Invoke-RestMethod -Method Post -Uri "$base/$id/user-message" -ContentType 'application/json' -Body $body
$turn.answer
$turn.citations
$thread = Invoke-RestMethod "$base/threads/$id"
$thread.messages[0].metadata.attachments
```

Expect a file with `locked = True`. When finished with this specific sample, `Invoke-RestMethod -Method Delete -Uri "$base/$id"` removes its chat.

A successful streaming turn returns one JSON object per line. This abbreviated example shows how a client reconciles the final answer.

```json
{"delta":"Cedar 204"}
{"done":{"answer":"Cedar 204 [1]","attachments":[{"id":"file-1","name":"workshop.txt","locked":true}],"citations":[{"source_id":"file-1","title":"workshop.txt","section":"Page 1, lines 3–3","excerpt":"Room: Cedar 204"}]}}
```

A full `done` object also carries `thread_id`, `turn_id`, `intent`, `role_id`, `model_used` and `needs_clarification`. A stream can return `{"error":"…","saved":true}` even if HTTP already reported 200. Non-streaming provider errors return 503. A missing conversation normally returns 404, a file over 10 MiB returns 413, and invalid content typically returns 422. Multipart parsing can reject invalid forms earlier.

## Graph execution

[turn_events](../services/api/app/services/chat.py) is the common entry to streaming and non-streaming requests. It resolves a thread, calls `VectorStore.submit`, loads matching messages and supplies `configurable.thread_id` to [the compiled state graph](../services/api/app/agents/graphs/learning/graph.py).

```mermaid
flowchart LR
  A([START]) --> B[classify]
  B --> C[retrieve]
  C --> D[respond]
  D --> E([END])
  C -. LEARN .-> F[Role search]
  D -. DOCUMENT_QA .-> G[Top four chunks]
  D -. SUMMARY .-> H[Ordered reduction]
  D -. JOB_SEARCH or RESUME .-> I[Planned feature reply]
```

[CareerState](../services/api/app/agents/state.py) is a partial TypedDict. Inputs include thread, question, documents, role, preference, stream flag and history. Nodes return field updates. Inspect [the node closures](../services/api/app/agents/graphs/learning/nodes.py) when changing routing.

| Node | Reads | Writes and delegates |
| --- | --- | --- |
| `classify` | Documents, message, role | Assigns `SUMMARY` or `DOCUMENT_QA` first when files exist. Otherwise checks job and résumé keywords before `LEARN` |
| `retrieve` | Intent, question, role | Fetches at most three role passages for learning. Clears stale passages on other paths |
| `respond` | Intent, history, role evidence, attachments | Calls document_answer, returns a planned-feature notice, or builds a role prompt. Produces answer, citations and model name |

With `astream`, custom events carry model text or summary progress. Value events contain successive graph states. The service saves the final state once. With `ainvoke` it awaits the final result directly. The UI never needs to deserialize graph checkpoints.

## Persistence contract

[ChatRepository](../services/api/app/db/repository.py) owns parameterized SQL. A thread ID is a UUID string. `messages.thread_id` references `threads.id` with cascading deletion. User and assistant rows share a timestamp. A role sort puts the question first. The returned turn ID is the assistant message ID.

- User JSON for a document question holds `document_turn` and a list of file snapshots. A role question normally has empty metadata.
- Assistant JSON records intent, role, model, citations, failure flag and document mode. Saved failures are excluded from subsequent model context. Document and role histories are filtered separately.
- `save_turn` inserts both rows and updates thread recency in one transaction. Title adjustment follows that transaction. A placeholder title becomes the first real question.
- Chroma's first chunk per file stores the lock. The in-process lock serializes first use with removal. A new upload cannot retroactively modify persisted question chips.
- Chat deletion clears the Chroma scope, then deletes the thread and checkpoints. This crosses stores. Protect both stores in backups.

For an earlier deployment that recorded only `document_turn`, use the [checkpoint recovery procedure](operations.md#recover-legacy-attachment-chips).
