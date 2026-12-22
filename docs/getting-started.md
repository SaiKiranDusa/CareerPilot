# Onboarding from a clean checkout

[Handbook](README.md) / 01     ·     [Next — architecture](architecture.md)

## Choose a path

Use Docker Compose for the full application, including Word conversion and Qwen. Use native development to change React or Python with reload enabled. Examples below use PowerShell at the checkout root. Commands assume a local, single-user installation.

| Prerequisite | Compose | Native web and API |
| --- | --- | --- |
| Git and access to the repository | Required | Required |
| Docker engine with Compose v2 | All four services | Convenient for PostgreSQL and Qwen |
| Python, uv | Inside image | uv with Python 3.13.17 |
| Node and npm | Inside image | Node 20.9+ and npm, image uses Node 22 |
| LibreOffice Writer | Inside API image | Put `soffice` or `libreoffice` on PATH for Word |
| Internet for first setup | Packages, images and model weights | Same, including the first MiniLM run |

## Full stack

```powershell
git clone https://github.com/SaiKiranDusa/CareerPilot.git
Set-Location CareerPilot
docker version
docker compose version
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open `.env` locally. Replace the example database password with a strong URI-safe value before the first boot. Compose builds its database URL from the three `POSTGRES_*` settings. A native API reads `DATABASE_URL` directly. Keep them consistent if switching modes. Existing database volumes retain their original credentials.

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs --tail 40 qwen
Invoke-RestMethod http://localhost:8000/health/ready
Invoke-RestMethod http://localhost:30000/health
Invoke-RestMethod http://localhost:8000/api/v1/roles
```

| Address | What to expect |
| --- | --- |
| [Web](http://localhost:3000) | A chat, role selector, model selector and paperclip in the composer |
| [API readiness](http://localhost:8000/health/ready) | `ready` after the database responds |
| [Interactive API](http://localhost:8000/docs) | FastAPI schemas and endpoints. Use the [multipart example](backend.md#exercise-the-api) for files |
| [Model health](http://localhost:30000/health) | `ok` and the loaded model context limit after startup |
| `127.0.0.1:5432` | PostgreSQL traffic for local database clients |

Qwen starts independently. A healthy API can precede a ready model. The app uses separate volumes for PostgreSQL, Chroma and weights. Stop it with `docker compose stop` and resume with `docker compose start`. Avoid volume deletion when rebuilding. Keep the same Compose project name and directory if you expect existing chats to reappear.

## First five minutes

1. Choose **AI Engineer** and **Qwen**. Ask “What is an embedding?” Expand Sources. For a role marked “corpus coming soon”, expect limited evidence.
2. Start **New chat**, select the paperclip below the text area and upload [workshop.txt](examples/workshop.txt). Before sending, click × and confirm the chip disappears.
3. Upload it again and send “Which room hosts the workshop?” Confirm the chip becomes gray, × is disabled, and the question displays the file name without ×. The source text should mention Cedar 204.
4. Ask “When does it start?” Look for 09:30. Then ask “How much does lunch cost?” The file contains no price. A grounded answer should acknowledge that gap.
5. Click **Summarize** with an empty draft. Check that registration closes on 10 December. Refresh, reopen the thread and check the file chips and citations.
6. Start a new chat for a separate set of materials. Locked attachments remain scoped to the original thread.

## Native development

Use the same root `.env` as above. Set `DATABASE_URL` to a reachable database on localhost. Stop the Compose web and API processes before using their ports. The native Chroma directory and the Compose volume are different. Use a separate development database or a matched pair of restored stores to avoid seeing a conversation without its files.

```powershell
docker compose stop web api
docker compose up -d db qwen
uv python install 3.13.17
uv sync --frozen
uv run --frozen python -m uvicorn app.main:app --app-dir services/api --reload
```

In another terminal, start the frontend.

```powershell
Set-Location apps/web
if (!(Test-Path .env.local)) { Copy-Item .env.local.example .env.local }
npm ci
npm run dev
```

Run one API process per embedded index. On a native installation, `Get-Command soffice` should resolve if you plan to test Word. PDF and TXT parsing work without LibreOffice.

## Configuration map

| Variable | Meaning and scope |
| --- | --- |
| `APP_ENV`, `WEB_ORIGIN` | API environment label and the one browser origin allowed by CORS. Include scheme and port |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose database initialization and internal connection string |
| `DATABASE_URL`, `DATABASE_POOL_MAX_SIZE` | Native connection string and psycopg pool upper bound, default 10 |
| `CHROMA_PATH`, `KNOWLEDGE_ROOT` | Native index directory and curated corpus. Compose sets `/data/chroma` and `/app/knowledge` |
| `NEXT_PUBLIC_API_BASE_URL` | Browser-visible URL including `/api/v1`. Set at web build time. Rebuild web when it changes |
| `DEFAULT_MODEL_PREFERENCE` | API default for omitted preferences. The UI starts with Gemini and sends an explicit choice |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional hosted provider. Use a model ID enabled for the account |
| `QWEN_BASE_URL`, `QWEN_DOCKER_BASE_URL` | Native API URL and Compose override. Include `/v1` |
| `QWEN_ENABLED`, `QWEN_MODEL`, `QWEN_API_KEY` | Automatic fallback flag, request model ID and optional bearer key. Explicit Qwen and documents still route to Qwen |
| `QWEN_MAX_TOKENS`, `QWEN_CPU_THREADS` | Reply budget and Compose CPU thread count. See [model budgets](models.md) |
| `GROQ_API_KEY`, `GROQ_MODEL` | Reserved configuration. The running graph has no Groq call |

[Root environment template](../.env.example) · [Web template](../apps/web/.env.local.example) · [Compose definition](../docker-compose.yml) · [Troubleshooting](operations.md#troubleshooting)
