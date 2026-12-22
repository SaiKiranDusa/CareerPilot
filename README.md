# CareerPilot

**A learning tutor that can show its work in the source material.** Ask about an engineering concept, bring your own reading, or turn several documents into a cited study guide.

**[Watch the CareerPilot demo (1:51) ↗](https://saikirandusa.github.io/CareerPilot/demo.html)** · Watch Gemini explain a UI concept, then see how to check Qwen’s summary of a sample résumé against the cited pages and lines.

**[Open the interactive playbook ↗](https://saikirandusa.github.io/CareerPilot/playbook.html)** · Explore the retrieval workflow, switch between five UML diagrams and try the verification checklist in your browser. No installation required.

[Get started](docs/getting-started.md) · [Architecture](docs/architecture.md) · [UML atlas](docs/uml.md) · [Engineering handbook](docs/README.md)

| Try this | What the tutor does | Where the evidence comes from |
| --- | --- | --- |
| “Explain why embeddings help semantic search.” | Teaches a concept in the selected role | Up to three sections of curated Markdown |
| “What time does the workshop start?” | Resolves the question in the current chat | Up to four matching document chunks |
| “Summarize the attached documents.” | Combines the main points across the selected files | All extracted sections, reduced in groups of four |

## Start locally

Install Git and Docker with Compose v2. From a PowerShell terminal, clone the repository and create your local configuration once.

```powershell
git clone https://github.com/SaiKiranDusa/CareerPilot.git
Set-Location CareerPilot
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set a unique `POSTGRES_PASSWORD` in `.env` before creating the database. For a local-only walkthrough you can leave the Gemini key empty. Select **Qwen** in the role chat model dropdown. The document workflow selects Qwen automatically.

```powershell
docker compose up --build -d
docker compose ps
```

Open [Learning Tutor](http://localhost:3000), [API Explorer](http://localhost:8000/docs) or [Qwen health](http://localhost:30000/health). The first launch downloads dependencies and model weights. Wait for Qwen to report healthy before asking it a question. The [onboarding guide](docs/getting-started.md) includes native development, configuration and a repeatable first run.

## Your first cited answer

1. Save [workshop.txt](docs/examples/workshop.txt) locally or use the copy in your checkout.
2. Click the **paperclip beside New chat in the composer**. Choose the file and click **Upload**. You can still remove it with **×**.
3. Send “Which room hosts the workshop?” Look for **Cedar 204**. Expand **Sources** to check the excerpt. Exact matches can point to line 3. Paraphrases can cite a wider range.
4. The composer chip turns gray and locks. The message keeps a copy of its file list. Try “When does it start?” and then **Summarize**.
5. Reopen the chat to verify its history. Start a new chat to switch back to role learning. Deleting the whole chat also removes its document index entries.

Uploads support PDF, DOC, DOCX and TXT. Each chat holds up to five documents. Each document is limited to 10 MiB, 100 pages and 250,000 extracted characters. Scanned PDFs need OCR beforehand. Word page numbers follow LibreOffice's rendering.

## Architecture at a glance

![CareerPilot components and service boundaries](docs/diagrams/components.svg)

| Layer | Implementation | Responsibility |
| --- | --- | --- |
| [Web](docs/frontend.md) | Next.js App Router, React, TypeScript | Chat history, file selection, streamed answers and source inspection |
| [API and graph](docs/backend.md) | FastAPI, Pydantic, LangGraph | Validate requests and run `classify → retrieve → respond` with per-thread checkpoints |
| [Ingestion](docs/retrieval.md) | PyMuPDF, LibreOffice Writer, text decoder | Extract page-local lines, chunk text and retain source coordinates |
| [Retrieval](docs/retrieval.md) | ONNX MiniLM, persistent ChromaDB | Encode text and search separate role and document collections |
| [Inference](docs/models.md) | Qwen3-1.7B on Transformers CPU, optional Gemini | Local document answers, hierarchical summaries and role lessons |
| [Persistence](docs/operations.md) | PostgreSQL 17, ChromaDB, Docker volumes | Store turns, file snapshots, checkpoints, chunks and cached weights |

LangGraph orchestrates a fixed workflow. It delegates document processing to Python functions. The [extension design](docs/uml.md#future-tool-loop) describes a possible planner, relevance grader and approval-gated tool loop. Job search and Resume Studio are placeholders.

## Repository map

```text
apps/web/src/               Chat routes, components, client, hooks and types
services/api/app/
  agents/                   CareerState, graph definition and nodes
  api/                      HTTP routes and dependency accessors
  core/                     Environment settings
  db/                       Schema, chat repository and recovery utilities
  models/                   Provider gateway and Qwen request helpers
  rag/                      Parsing, vector store, retrieval and citation checks
  schemas/                  Request and response contracts
  services/                 Turn processing and streaming
services/api/tests/         Parser, retrieval, provider, graph and migration tests
services/api/qwen_samples/  Reference material, outside the runtime path
services/qwen/              Local inference server and image
knowledge/roles/            Curated Markdown by role
docs/                       Guides, sample input, UML sources, SVGs and HTML
docker-compose.yml          Runtime services and volumes
pyproject.toml + uv.lock    Python dependencies
```

## Verify a change

With [uv and Node.js installed](docs/getting-started.md#native-development), run these from the repository root. The first vector test can download the embedding model.

```powershell
uv sync --frozen
uv run --frozen python -m unittest discover -s services/api/tests -v
npm --prefix apps/web ci
npm --prefix apps/web run build
```

For the live acceptance checklist, error handling, migrations and backups see [Operations](docs/operations.md). GitHub Pages hosts the [playbook](https://saikirandusa.github.io/CareerPilot/playbook.html). The tutor itself runs locally. For offline reading, open `docs/playbook.html` from your checkout and keep the neighboring `diagrams` folder in place.

## Deployment boundary

This is a **single-user prototype**. Anyone who can reach the API can access its chat endpoints. Keep it on a trusted machine and restrict access to exposed ports. PostgreSQL and Chroma store text on disk. Keep `.env`, live volumes, logs and personal files out of Git. Review important answers against their excerpts. Citation validation checks references and exact matches, and cannot prove every generated claim.

[Original design and roadmap](PROJECT_DESIGN.md) · [Implementation decisions](docs/architecture.md#decision-record) · [Troubleshooting](docs/operations.md#troubleshooting)
