# Architecture and data ownership

[Handbook](README.md) / 02     ·     [Next — frontend](frontend.md)

CareerPoint separates **conversation memory**, **searchable evidence** and **generation**. A thread ID ties them together. The UI shows the CareerPilot name. The deployed assistant is Learning Tutor.

![Service architecture](diagrams/components.svg)

## Four running services

| Service | Entry point | Responsibility and dependencies |
| --- | --- | --- |
| `web` | [ChatWorkspace](../apps/web/src/components/chat/ChatWorkspace.tsx) | Next.js serves the application. Browser requests go straight to FastAPI, using the public build-time URL |
| `api` | [create_app](../services/api/app/main.py) | FastAPI owns the connection pool, graph, parser, ONNX model, Chroma client and provider gateway |
| `db` | [schema.sql](../services/api/app/db/schema.sql) | PostgreSQL stores product-facing records and the checkpointer's separate state |
| `qwen` | [server.py](../services/qwen/server.py) | Loads the tokenizer and language model on CPU and serves an OpenAI-compatible subset |

Chroma is embedded in the API process. LibreOffice is a short-lived subprocess for Word inputs. Gemini is an optional outbound HTTPS integration. The demo needs no separate queue, vector server, parser service or GPU.

## Ownership and retention

| Data | Primary location | How it changes |
| --- | --- | --- |
| Draft question and locally selected files | React state | Cleared on submission, cancellation or navigation |
| Uploaded binary | Multipart spool, worker memory and temporary Word folder | Temporary. The app exposes no original-file download |
| Extracted text, vectors and location metadata | Chroma `uploads` | A draft can be deleted. First submission locks it. Chat deletion drops all scoped records |
| Role source text | `knowledge/roles/<role_id>/*.md` | Curated in Git. A process refreshes the role index on first use or detected passage change |
| Chat title and user/assistant rows | PostgreSQL `threads` and `messages` | New turns append two rows together. User metadata records the files present at send time |
| Graph state | PostgreSQL LangGraph checkpoint tables | Saved per thread. The UI rebuilds history from messages. Chat deletion also clears checkpoints |
| Model weights | `qwen_models` and the API image's MiniLM cache | Reused across turns. A new model build can require a fresh download |

## What happens during a turn

**Upload.** The browser creates a thread when needed. The endpoint validates its existence, reads the multipart files, then runs parsing and indexing in a worker thread. The response contains IDs, filenames and lock states. The original bytes never go to the language model.

**Submission.** The API reads the current attachment set under the same process lock used for upload and removal. It marks newly submitted files as locked before calling a provider. A newly uploaded file in this chat remains removable until the next submission. The message snapshot represents all attached files at submission. The sources panel represents only passages used or offered for verification.

**Orchestration.** [LangGraph](backend.md#graph-execution) runs three nodes. Classification prioritizes attached documents over résumé and job keywords. Role retrieval runs in the retrieve node. The document path fetches its evidence inside the respond node. The graph receives recent matching conversation history and emits text while running.

**Completion.** The service saves the question, file snapshot and assistant result in one PostgreSQL transaction. A completed stream supplies authoritative text, compact references and the model name. A saved failure keeps the lock. Chroma and PostgreSQL use separate writes. A network disconnect or failed database write can leave a locked upload without a completed turn. Reopen the chat before retrying.

## Decision record

| Decision | Why it fits this implementation | Cost or review trigger |
| --- | --- | --- |
| Fixed LangGraph nodes | Routing is inspectable and deterministic. Checkpointing is already integrated | New tool loops require branches, budgets and validation |
| Separate role and document search | Distinct sources and policies. Document turns stay on Qwen | Comparing private material with a role library needs an explicit workflow |
| PyMuPDF text extraction | Retains physical pages and sorted text lines in-process | Columns, tables and scanned pages need additional extraction evaluation |
| Word rendered to PDF | One page coordinate system for Word and PDF | Rendering depends on available fonts and LibreOffice |
| MiniLM with embedded Chroma | Local embeddings and metadata filters without a separate service | One process per store. Validate recall on long or multilingual inputs |
| Whole-document reduction | A relevant top-four subset can omit entire chapters | Many sequential generations on large inputs |
| Lock on submit and persist a snapshot | Old message chips stay accurate as new files arrive | Locked files require a new chat for a different evidence set |
| Optional Gemini for role chat | Hosted inference can be selected independently | Role prompts can leave the machine. Review provider settings before using sensitive material |

## Growth path

A multi-user release needs authentication, ownership checks on every fetch and mutation, isolated indexes, request limits, retention rules, backups and auditability. The current filter is a thread boundary inside a shared guest workspace. A worker queue could move slow parsing and reductions out of HTTP handlers. Preserve the evidence IDs and observable progress when moving this work.

See the [UML atlas](uml.md) for the current components and [future tool loop](uml.md#future-tool-loop). The [original proposal](../PROJECT_DESIGN.md) describes a larger roadmap.
