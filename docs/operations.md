# Operations and verification

[Handbook](README.md) / 07     ·     [Next — UML atlas](uml.md)

## Routine commands

Run these from the repository root. Compose builds the source into images. Editing a source file on the host does not update an already running container.

```powershell
docker compose config --quiet
docker compose ps
docker compose logs --tail 50 api qwen
docker compose up -d --build api web
Invoke-RestMethod http://localhost:8000/health/live
Invoke-RestMethod http://localhost:8000/health/ready
Invoke-RestMethod http://localhost:30000/health
```

The API liveness endpoint checks the process. Readiness performs `SELECT 1`. Neither tests embeddings, model answers or Word conversion. Test a real turn before declaring a release ready. Treat logs as potentially sensitive.

## Automated checks

```powershell
uv sync --frozen
uv lock --check
uv run --frozen python -m unittest discover -s services/api/tests -v
npm --prefix apps/web ci
npm --prefix apps/web run build
```

The [test suite](../services/api/tests) covers parser behavior, scoped Chroma retrieval, lock persistence, multi-stage summaries, citation cleanup, provider failures, streams, history selection and SQLite import. Model calls are mocked in the automated graph tests. The document tests use a real local Chroma collection with random thread IDs. Use a separate test directory such as `$env:CHROMA_PATH = "$PWD/.chroma/tests"` before running tests. Use a fresh terminal for normal development afterward. Allow a first-run download of the ONNX model.

## Acceptance checks

| Test | Action | Expected observation |
| --- | --- | --- |
| Navigation | Start a new chat and resize the window | One paperclip beside the composer New chat control. The welcome label includes the document hint |
| Draft | Upload then remove the sample before submitting | The chip disappears and the selectors re-enable if no files remain |
| Message | Submit a question with the sample attached | The × in the gray chip is disabled. The question shows a file chip without × |
| Server lock | In a disposable test chat, try deleting the submitted file by API | 409. Reopening shows the same file and flag |
| Snapshot | Upload a second file after the first question | It is removable. Earlier user messages keep their original file set |
| Scope | Start a different chat | No attachment from the original chat appears |
| Follow-up | Ask about the workshop, then its start time | 09:30 with an excerpt from the file |
| Summary | Use five or more chunks with distinct facts near the start and end | Progress appears. Check final coverage and original references |
| Missing evidence | Ask the sample about a lunch price | No invented price. Inspect any unsupported claims as evaluation failures |
| Error handling | Use a test gateway that times out after submission | Saved error, no partial answer in history, attachment remains locked |

When comparing retrieval changes, record whether the expected source is present in the top four, whether cited lines support the statement, how often missing facts produce abstentions, and the median and slowest response time. Count retrieval misses separately from generation errors. Include repeated lines, blank pages, long paragraphs and questions spanning two files.

## Persistent storage and recovery

| Volume | Contents | Backup consideration |
| --- | --- | --- |
| `postgres_data` | Threads, messages, metadata and checkpoints | Take a PostgreSQL backup including all tables |
| `chroma_data` | Uploaded text, role index, vectors and attachment locks | Copy a consistent snapshot while the API is stopped |
| `qwen_models` | Hugging Face model cache | Reusable weights. A new cache requires another download |

Quiesce the API before a paired backup. Use PostgreSQL's native backup tools and a volume snapshot of Chroma from the same pause. Store both outside Git. Restore into an isolated project and check a known thread, its citations and a scoped query before switching over. Original upload binaries are temporary. A database-only restore cannot reconstruct every document chunk. Avoid `docker compose down -v` when retaining data.

### Recover legacy attachment chips

Older document messages can contain a `document_turn` flag without their own file list. [backfill_attachments.py](../services/api/app/db/backfill_attachments.py) matches the thread and question to LangGraph input checkpoints. Missing or conflicting file sets are skipped. The command adds metadata only to messages still missing it and locks the corresponding existing files. It can be run again.

First create a backup and build the updated API. Preview the match count without modifying records.

```powershell
docker compose build api
docker compose run --rm --no-deps api .venv/bin/python -m app.db.backfill_attachments
```

If the match count is expected, stop the API so only one process opens the embedded index, then apply the migration and restart.

```powershell
docker compose stop api
try {
  docker compose run --rm --no-deps api .venv/bin/python -m app.db.backfill_attachments --apply
} finally {
  docker compose up -d api
}
```

For a legacy SQLite chat database, point the native API configuration at the intended PostgreSQL database and run `uv run python -m app.db.migrate_sqlite --source careerpilot.sqlite3`. The [importer](../services/api/app/db/migrate_sqlite.py) reads SQLite in read-only mode, preserves IDs and skips conflicts. It copies messages and threads independently of Chroma and LangGraph history.

## Troubleshooting

| Symptom | First check | Action |
| --- | --- | --- |
| Browser reports API unavailable | `/health/ready`, published ports and `WEB_ORIGIN` | Fix the connection or origin. Rebuild web for a changed public URL |
| Qwen still starting | Model health and container logs | Check first-download connectivity, disk space, CPU and memory |
| Gemini rate error | Account quota and enabled model ID | Allow retry delay or choose Qwen for the next role turn |
| No role evidence | `GET /api/v1/roles` and Markdown headings | Add a section under the role directory and rebuild the API image |
| Word conversion fails | `docker compose exec api soffice --version` | Use a valid unencrypted Word file or export PDF |
| PDF has no readable text | Try selecting actual text in the PDF | Run OCR externally and upload the searchable result |
| Sources differ from editor lines | Check format, layout and original page breaks | Compare the extracted excerpt. Prefer a fixed-layout PDF for stable page references |
| History exists but attachments are missing | Current Compose project, index path and volume pair | Restore the matching Chroma snapshot. Avoid switching index directories mid-thread |
| Upload locked unexpectedly | Was a question or summary submitted, even if generation failed? | Start a fresh chat for a different file set |
| Response stream interrupted | Reopen the chat and inspect the last turn | Retry only after checking whether the API saved it |

## Before sharing a deployment

The guest workspace has no per-user authorization. Restrict host access to web and API ports. A public service would need ownership checks, quotas, upload screening, isolated document conversion, encryption, retention and deletion controls. Treat retrieved text as untrusted. Keep real credentials in environment configuration and rotate any exposed keys. Review model and dependency terms before redistribution.
