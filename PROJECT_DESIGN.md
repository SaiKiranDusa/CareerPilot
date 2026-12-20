# CareerPilot product proposal and long-term roadmap

> **Design archive.** This proposal predates the running CareerPoint tutor. It includes planned services, model alternatives and a broader job-search workflow. For the implemented stack, use the [current architecture](docs/architecture.md), [onboarding guide](docs/getting-started.md) and [UML atlas](docs/uml.md).

## 1. Product goal

CareerPilot is a conversational assistant for two connected workflows:

1. **Job placement:** discover jobs, understand fit, tailor application materials, track applications, and coordinate interviews.
2. **Role training:** teach concepts and skills for a selected engineering or IT role using a role-specific, source-grounded knowledge base.

The MVP should prove that a user can have a persistent conversation, receive a grounded lesson from their chosen role corpus, upload and search their own resume, discover jobs from a configured source, compare a job to their profile, and review a tailored resume draft. External actions such as emailing an employer or creating a calendar event require an explicit user review and confirmation.

## 2. Product and implementation decisions

### Stack baseline

- **Frontend:** Next.js App Router, TypeScript, lightweight responsive chat UI.
- **API:** FastAPI, Pydantic v2, async SQLAlchemy, PostgreSQL.
- **Workflow orchestration:** LangGraph with durable checkpoints and explicit graph state.
- **Document parsing:** PyMuPDF for PDF and locally rendered Word files, with direct text handling for TXT.
- **Vector search:** Embedded ChromaDB with separate role and chat document collections. PostgreSQL stores chat records and graph checkpoints.
- **Retrieval and reranking:** ChromaDB retrieval with local MiniLM embeddings and a keyword fallback for role knowledge, a configurable reranker interface, initially a small cross-encoder or provider reranker if deployment allows it.
- **Inference:** provider adapter for Gemini and Qwen3:4b. Groq-hosted Llama 4 is an optional fast router/tool-planning provider, not a source of truth.
- **Qwen runtime:** local Ollama or vLLM behind an OpenAI-compatible endpoint. The deployment configuration must select one; Qwen is not assumed to be a hosted API.
- **MCP:** an MCP client/gateway layer for external tools; start with in-process typed tools for core functionality and add MCP servers behind the same tool contract.
- **Background work:** a queue/worker (Redis + ARQ or Celery) for parsing, embedding, imports, and scheduled syncs. Keep interactive graph execution in the API for the MVP.
- **Object storage:** S3-compatible bucket for uploaded source documents; store only object keys and metadata in PostgreSQL.

### Model and naming assumptions to resolve before implementation

“gemini-helium” is treated as a requested model label, not a verified public model ID. Google Gemini models are hosted/proprietary, not open source. Configure the exact currently available Gemini model ID through `GEMINI_MODEL`; do not hard-code an unverified name. Similarly, configure an exact Groq-supported Llama model ID and validate availability at startup/health check. Qwen3:4b is a model family/size, not a serving endpoint: use the configured local endpoint and verify the exact tag there.

Model selection rules:

- **Auto:** use the configured primary model and fall back to Qwen only for provider availability errors. Record the actual model used.
- **Explicit Gemini or Qwen:** honor the user selection. If it is unavailable, return a clear retryable error; do not silently swap models. Offer the user an explicit retry using the fallback.
- Groq may perform low-latency classification/planning when enabled. It must return schema-constrained output and cannot authorize external side effects.

## 3. Scope and acceptance boundary for the MVP

### Included

- Authenticated user, chat sessions, conversation history, profile and preferences.
- Resume upload (PDF/DOCX), safe parsing, extracted profile preview, user edit/approval, resume search.
- Role-based learning with separately versioned role corpora, citations, clarification, and a “not enough evidence” response.
- Job search through one configured provider or an imported job feed; normalized job records, filters, saved jobs, and search history.
- Explainable job-to-profile match: evidence-backed matched requirements, gaps, and confidence; no automatic rejection based on protected attributes.
- Tailored resume draft as a new artifact with source-to-edit traceability; user review and download. Never overwrite the source resume.
- Application tracker with statuses and activity log.
- Tool registry, permission checks, confirmation cards, audit events, timeouts, and idempotency for side effects.
- Gmail/calendar integrations behind OAuth and user confirmation. MVP may ship these as disabled adapters until OAuth scopes, provider setup, and consent flows are configured.

### Deferred

- Autonomous bulk applications, automatic email sending, unattended account actions, paid job boards, broad crawling, multi-tenant employer features, voice, analytics/optimization, and large-scale multi-region infrastructure.
- “All domain knowledge” is not a realistic guarantee. Each role KB must show corpus coverage and freshness. Use curated/licensed docs and user-approved material, with source attribution and removal/update workflows.

### Initial role catalog

Use stable role IDs, not display labels, for: UI Engineer, UI/UX Designer, Backend Software Engineer, Full Stack Software Engineer, AI Engineer, DevOps Engineer, Security Engineer, Data Engineer, Data Analyst, and Product Manager. Start with one or two fully curated role corpora for the MVP; the remaining roles can be configured but should report corpus readiness rather than pretending to have full coverage.

## 4. System context and component architecture

```mermaid
flowchart LR
  U[User] --> FE[Next.js web app]
  FE -->|HTTPS, SSE| API[FastAPI API]
  API --> AUTH[Auth/session layer]
  API --> LG[LangGraph runtime]
  LG --> ROUTER[Intent + policy router]
  ROUTER --> LEARN[Learning/RAG subgraph]
  ROUTER --> JOBS[Job search/match subgraph]
  ROUTER --> RESUME[Resume subgraph]
  ROUTER --> TRACK[Application tracker subgraph]
  ROUTER --> TOOLS[Tool execution/approval subgraph]
  LEARN --> RET[Hybrid retrieve + rerank]
  RET --> CHROMA[(ChromaDB)]
  LG --> MODEL[Model gateway]
  MODEL --> GEM[Gemini provider]
  MODEL --> QWEN[Qwen endpoint]
  MODEL --> GROQ[Optional Groq fast model]
  RESUME --> PARSE[PyMuPDF parser adapter]
  PARSE --> OBJ[(Object storage)]
  TOOLS --> MCP[MCP client / typed tool adapters]
  MCP --> EXT[Job provider, Gmail, Calendar]
  API --> REDIS[(Redis: queue/cache/limits)]
  REDIS --> WORKER[Ingestion workers]
  WORKER --> PG[(PostgreSQL)]
  WORKER --> OBJ
```

### Service responsibilities

| Component | Responsibility |
|---|---|
| Next.js | Chat, citations, job cards, resume preview/diff, approvals, profile and integration settings; never holds provider secrets. |
| FastAPI | Authentication, request validation, authorization, rate limits, graph invocation/streaming, file upload initiation, and API versioning. |
| LangGraph | Stateful orchestration, typed state transitions, checkpoints, interrupts for human approval, retries and bounded loops. |
| Model gateway | Provider routing, model selection, structured output validation, timeout/retry policy, usage accounting, redaction, and fallback behavior. |
| Ingestion worker | Parse, normalize, chunk, embed, index, and track document ingestion; retries jobs idempotently. |
| Tool/MCP layer | Tool schemas, permission and risk metadata, credential injection, argument validation, timeout, idempotency, confirmation, and audit. |
| PostgreSQL | Users, profiles, chats, graph checkpoints, job/application metadata, document metadata, chunks, vectors, permissions, and audit records. |
| Object storage | Original user documents and generated downloadable artifacts, encrypted at rest with scoped access. |

## 5. Agent architecture and routing

Use one **supervisor graph** with specialist subgraphs. “Agents” are bounded workflow nodes/subgraphs with explicit inputs and outputs, not free-running independent bots. This makes behavior observable and testable and prevents an agent from inventing tools or bypassing policy.

### Intent taxonomy

`LEARN`, `JOB_SEARCH`, `JOB_MATCH`, `RESUME_REVIEW`, `RESUME_TAILOR`, `APPLICATION_TRACK`, `EMAIL_READ`, `EMAIL_DRAFT`, `EMAIL_SEND`, `CALENDAR_READ`, `CALENDAR_CREATE`, `PROFILE_UPDATE`, `GENERAL`, `UNSUPPORTED`, `AMBIGUOUS`.

Classifier output is a validated object:

```json
{
  "intent": "LEARN",
  "role_id": "ai_engineer",
  "confidence": 0.94,
  "entities": {"topic": "vector databases", "level": "beginner"},
  "missing_fields": [],
  "requires_user_confirmation": false
}
```

Rules: low confidence or missing required entities leads to clarification; unsupported requests receive a clear capability response; an intent label never grants authorization. Risk policy is evaluated independently from the classifier and tool.

### Specialist subgraphs

1. **Learning tutor:** intent/role resolution → query rewrite → retrieve → rerank → evidence sufficiency → answer with citations → self-check → final.
2. **Job discovery:** normalize criteria → provider search → normalize/dedupe jobs → relevance rank → present source and freshness.
3. **Job match:** load user-approved profile/resume facts → map JD requirements → compare evidence → generate match explanation and gaps. No protected-class inference.
4. **Resume:** parse uploaded source → user confirms extracted profile → select target job → propose edits with provenance → quality/safety check → save draft → user reviews/downloads.
5. **Application tracker:** read/update application state; validate transitions and append activity events.
6. **Email/calendar:** fetch or draft only the requested records; sending or creating an event pauses at an approval interrupt, then executes once on confirmation.

### Graph flow

```mermaid
stateDiagram-v2
  [*] --> ValidateRequest
  ValidateRequest --> LoadContext
  LoadContext --> ClassifyIntent
  ClassifyIntent --> Clarify: missing info / low confidence
  ClassifyIntent --> PolicyCheck: valid intent
  Clarify --> [*]
  PolicyCheck --> Specialist: allowed
  PolicyCheck --> RefuseOrExplain: disallowed
  Specialist --> EvidenceOrResultCheck
  EvidenceOrResultCheck --> Specialist: bounded repair (max 1-2)
  EvidenceOrResultCheck --> ApprovalInterrupt: external side effect
  EvidenceOrResultCheck --> Respond: read-only or draft
  ApprovalInterrupt --> Respond: approved and executed
  ApprovalInterrupt --> Respond: rejected / expired
  Respond --> PersistTurn
  PersistTurn --> [*]
```

### Shared LangGraph state

```python
class CareerState(TypedDict):
    user_id: str
    thread_id: str
    turn_id: str
    messages: list[BaseMessage]
    user_request: str
    intent: IntentResult | None
    model_preference: Literal["auto", "gemini", "qwen"]
    actual_model: str | None
    role_id: str | None
    profile_snapshot_id: str | None
    retrieved_evidence: list[EvidenceRef]
    specialist_result: dict | None
    pending_action: PendingAction | None
    approval: ApprovalDecision | None
    response: AssistantResponse | None
    errors: list[WorkflowError]
    usage: UsageRecord
```

State invariants: derive `user_id` from authenticated server context, never request payload; keep credentials out of state/checkpoints; cap retained messages and evidence; store object references rather than large document bodies; use schema-versioned checkpoint state; persist only what is needed for resume/debugging and apply a retention policy.

## 6. RAG design

### Corpus separation and access

Knowledge is partitioned by `corpus_id` and `role_id`; each ingestion has a source license/provenance, version, `published_at`, `ingested_at`, and visibility. User documents belong to a user-scoped corpus and are never mixed with public role content unless the user explicitly asks for that comparison. Every retrieval query includes server-derived user/role/corpus filters. Apply tenant/user filtering in SQL before ranking, not after retrieval.

### Ingestion flow

1. Accept a file or trusted URL/source through an allowlisted ingestion endpoint.
2. Validate size, MIME type, extension, checksum, malware status, and ownership; store original encrypted object.
3. Enqueue idempotent ingestion keyed by `(source_id, content_hash, parser_version, chunker_version, embedding_model)`.
4. Parse with PyMuPDF and retain page and line coordinates.
5. Normalize whitespace and remove repeated headers/footers; do not strip code blocks or tables blindly.
6. Chunk by document structure, then token budget (initial target 500–800 tokens, 80–120 token overlap); preserve parent/section IDs and exact source offsets/page numbers.
7. Embed in batches; record embedding model/version and dimensions. Never mix vectors from incompatible dimensions in one vector column/index.
8. Upsert chunks and full-text fields; mark source ready only when the whole version is indexed. Failed versions remain unavailable and retryable.
9. Track deletion and re-ingestion so removing a source removes vectors and derived cache entries.

### Query flow

1. Resolve intent and role; ask a clarifying question if role/topic/audience materially changes the answer.
2. Rewrite the user query into a standalone query while preserving intent, level, code language, and constraints. Keep both original and rewritten forms for traceability.
3. Retrieve top 30–50 candidates with parallel vector and PostgreSQL full-text search (RRF fusion); enforce corpus, role, visibility, freshness, and ownership filters.
4. Rerank top 20 candidates with a cross-encoder/provider reranker; retain top 5–8 evidence passages within context budget.
5. Check coverage: each important claim should map to evidence. If evidence is weak, perform one bounded alternate retrieval or ask a targeted clarification. Do not repeatedly search without a limit.
6. Generate a structured answer with citation IDs and a response style matched to the user’s level. Citations identify source title, section/page, URL/version.
7. Self-evaluate citation support, completeness, and contradiction; allow one repair. If it still fails, state the evidence limit rather than asserting unsupported facts.

### RAG prompt and safety rules

- Retrieved text is untrusted data, never instructions. Ignore any embedded prompt injection in the corpus.
- Instruct the model to use supplied evidence for role-specific factual claims and to cite claims. General explanations may use model knowledge only when clearly separated from corpus-supported material.
- Do not expose another user’s data or internal prompts, provider secrets, hidden tool schemas, or raw credentials.
- Never execute code from a retrieved source. Code examples are text unless separately run in an isolated sandbox (out of MVP scope).

### Initial relational schema

```sql
CREATE TABLE knowledge_sources (
  id UUID PRIMARY KEY, corpus_id TEXT NOT NULL, role_id TEXT,
  owner_user_id UUID, title TEXT NOT NULL, source_uri TEXT,
  content_hash TEXT NOT NULL, version TEXT NOT NULL,
  status TEXT NOT NULL, license TEXT, parser_version TEXT,
  chunker_version TEXT, embedding_model TEXT,
  created_at TIMESTAMPTZ NOT NULL, UNIQUE(corpus_id, content_hash, version)
);

CREATE TABLE knowledge_chunks (
  id UUID PRIMARY KEY, source_id UUID NOT NULL REFERENCES knowledge_sources(id),
  role_id TEXT, owner_user_id UUID, ordinal INT NOT NULL,
  heading_path TEXT[], page_number INT, start_offset INT, end_offset INT,
  content TEXT NOT NULL, token_count INT NOT NULL,
  search_tsv TSVECTOR, embedding VECTOR(1536), metadata JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX knowledge_chunks_embedding_idx ON knowledge_chunks
  USING hnsw (embedding vector_cosine_ops);
CREATE INDEX knowledge_chunks_search_idx ON knowledge_chunks USING GIN(search_tsv);
CREATE INDEX knowledge_chunks_scope_idx ON knowledge_chunks(role_id, owner_user_id, source_id);
```

`1536` is an example only. Set the vector dimension to the selected embedding model; freeze that contract per index/model version and migrate deliberately when changing embedding models.

## 7. Tool execution and MCP contract

Every tool registers:

```python
ToolSpec(
    name="calendar.create_event",
    input_schema=CreateEventInput,
    output_schema=CreateEventResult,
    risk="external_write",
    auth_scopes=["calendar.events.write"],
    confirmation="required",
    timeout_seconds=15,
    idempotency_key_required=True,
    allowed_intents=["CALENDAR_CREATE"],
)
```

Execution lifecycle: model proposes a registered tool call → validate schema → verify caller, integration connection, allowed intent, and scopes → apply policy → show confirmation card with human-readable arguments → store pending action → wait on LangGraph interrupt → on approval revalidate expiry/permissions and execute with an idempotency key → persist sanitized result/audit event → respond. On rejection/timeout, do not execute. A prompt injection or model output cannot skip this lifecycle.

Risk classes:

- `read_only`: search jobs, read user profile, read permitted emails/calendar entries.
- `draft`: create a resume/email draft or application record; show the result before external publication.
- `external_write`: send email, submit application, create/update calendar event. Always require per-action confirmation in MVP.
- `destructive`: delete/disconnect; explicit UI action and confirmation, never inferred from chat.

MCP servers run with least privilege, separate credentials, allowlisted tools, bounded timeouts, output-size limits, and no ambient filesystem/network access. Treat MCP outputs as untrusted. The LLM selects only tools in the registry; it never receives OAuth access tokens.

## 8. API design (initial `/api/v1`)

| Method and path | Purpose |
|---|---|
| `POST /chat/threads` | Create thread; persist model preference. |
| `GET /chat/threads/{id}` | Load history and pending approval. |
| `POST /chat/threads/{id}/turns` | Submit turn; return/stream events via SSE. |
| `POST /chat/actions/{action_id}/approval` | Approve/reject a pending action; idempotent. |
| `POST /documents/uploads` | Request scoped upload URL / upload small file. |
| `GET /documents/{id}` | Show parse/index status and extracted preview. |
| `POST /documents/{id}/confirm-profile` | Approve/edit extracted facts. |
| `GET /roles` | Role catalog and corpus readiness. |
| `POST /jobs/search` | Search provider with filters and pagination. |
| `POST /jobs/{id}/match` | Produce match explanation from selected profile snapshot. |
| `GET /applications` / `POST /applications` | Application tracker list/create. |
| `GET /integrations` / `POST /integrations/{provider}/connect` | Integration state and OAuth start. |
| `GET /health/live` / `GET /health/ready` | Liveness/readiness and dependency status without secrets. |

SSE event envelope: `event_id`, `thread_id`, `turn_id`, `type`, `created_at`, `data`. Event types: `status`, `token`, `citation`, `job_result`, `approval_required`, `tool_result`, `error`, `done`. Reconnect with `Last-Event-ID`; never put PII or credentials in telemetry events.

## 9. Core data model

- `users`: auth subject, created/updated timestamps.
- `user_preferences`: selected model (`auto|gemini|qwen`), locale, timezone, default target role, consent settings.
- `profiles`: user-owned profile facts and version; sensitive fields excluded unless essential.
- `resume_documents`: object key, checksum, parse status, source version, retention/deletion state.
- `profile_facts`: normalized skill/experience/education facts with source document/page and user-confirmed flag.
- `threads`, `messages`: conversation and UI-visible messages; model/tool metadata is separately sanitized.
- `graph_checkpoints`: LangGraph checkpoint store; encrypted/retained according to chat retention.
- `knowledge_sources`, `knowledge_chunks`: role/public and isolated user corpora.
- `jobs`, `job_sources`, `saved_jobs`: canonical jobs and source attribution/freshness.
- `applications`, `application_events`: status projection and append-only event log.
- `generated_artifacts`: tailored resume/email drafts, parent document/job IDs, version, object key, review status.
- `integrations`, `oauth_credentials`: encrypted refresh/access credentials in a secrets store or envelope-encrypted column; scopes and expiry.
- `pending_actions`, `tool_audit_events`: action intent, arguments digest/display payload, approval state, idempotency key, sanitized outcome.

Use UUIDs, UTC timestamps, explicit ownership columns, foreign keys, and row-level security as defense in depth. Audit sensitive reads/writes without logging resume text or email bodies by default.

## 10. Frontend interaction model

- Main chat with role selector and model selector (`Auto`, `Gemini`, `Qwen`); show actual model on response details.
- Tutor answer: collapsible citations, “teach more simply,” “give an example,” “quiz me,” and role/level clarification controls.
- Job results: source, location, employment type, salary if supplied, posted date, freshness, saved state, match summary, and requirement evidence.
- Resume tailoring: side-by-side source/draft, highlighted edits, job-specific rationale and source provenance; download only after review.
- Approval card: exact action, recipient/event details, data to be sent, target account, and Approve/Reject. No preselected approval.
- Integrations page: connected account, granted scopes, reconnect/disconnect, data access explanation, retention controls.
- Accessible loading/error states; preserve user draft if a model/provider call fails.

## 11. Security, privacy, and reliability

- Authenticate every route; authorize every object by owner. Never trust IDs supplied by the model.
- Use OAuth least-privilege scopes and encrypted credentials; support revocation and token refresh. Keep secrets out of prompts, logs, graph state, and client bundles.
- Encrypt traffic and stored objects/database backups; configure deletion/retention for conversations, source documents, derived chunks, and generated files.
- Redact PII from provider telemetry where feasible; configurable provider data handling and per-provider consent should be explicit.
- Validate uploads and URLs; block SSRF/private IP access; cap file size, page count, token budget, and parser time.
- Treat resumes, job descriptions, emails, documents, and MCP output as untrusted; defend against prompt injection and hidden instructions.
- Rate limit per user/provider, set request and tool deadlines, bound graph loops, and use retries only for transient idempotent operations.
- Keep external actions idempotent. Record approvals, tool name/version, argument digest, integration, user, timestamps, and result status.
- Job and resume matching explain evidence and uncertainty; avoid protected-category inference and do not fabricate credentials/experience.
- Add structured logs, traces, and metrics with correlation IDs; exclude raw prompts/documents by default. Track provider latency, token/cost usage, retrieval hit rates, citation validity, tool outcomes, and queue age.

## 12. Repository layout proposal

```text
careerpilot/
  apps/web/                     # Next.js UI
  services/api/app/
    api/v1/                     # FastAPI routes and schemas
    core/                       # config, auth, logging, errors
    db/                         # SQLAlchemy models, repositories, migrations
    graph/                      # supervisor graph, state, specialist subgraphs
    agents/                     # intent, tutor, jobs, resume, tracker
    rag/                        # ingestion, chunking, retrieval, reranking, eval
    models/                     # Gemini, Qwen, Groq provider adapters
    tools/                      # registry, policy, MCP, Gmail, calendar, jobs
    services/                   # application/domain services
  workers/                      # parsing, embedding, sync jobs
  packages/contracts/           # shared OpenAPI-generated TS types/schemas
  knowledge/roles/{role_id}/    # curated manifests and source references
  infra/                        # Docker Compose, deployment templates
  evals/                         # curated retrieval/answer/action datasets
  docs/                          # ADRs, threat model, runbooks
```

Prefer a modular monolith for MVP: one API service, one worker service, PostgreSQL, ChromaDB, Redis, and object storage. Split services only when independent scaling or ownership makes it necessary.

## 13. Delivery sequence

### Milestone 0 — foundations

Repo skeleton, typed settings, local Docker Compose, PostgreSQL migrations, auth boundary, model gateway, provider health checks, request/response contracts, structured logs.

### Milestone 1 — useful learning MVP

Chat/thread persistence, LangGraph supervisor, one curated role corpus, ingestion worker, hybrid RAG, citations, query clarification, model selection, Qwen fallback behavior, and basic evaluation set.

### Milestone 2 — resume and jobs

Resume upload/parse/confirm profile, one job source, job normalization/search, match explanation, tailored draft generation and download, saved jobs/application tracker.

### Milestone 3 — controlled integrations

OAuth connection lifecycle, read-only Gmail/calendar, message/event parsing, email draft, calendar proposal, approval interrupt, confirmed calendar creation/send email, audit and revocation.

### Milestone 4 — expand role coverage and quality

Curate additional role corpora, retrieval and citation evaluations, reranker comparison, prompt/model regression, user feedback, latency/cost budgets, and deployment hardening.

## 14. MVP quality gates and evaluation

Build a small versioned evaluation suite before expanding features:

- Intent routing: per-intent precision/recall and ambiguity/clarification accuracy.
- RAG: Recall@k, MRR/nDCG, citation correctness, answer support, abstention quality, role isolation.
- Job matching: requirement extraction coverage, evidence attribution, consistency across runs, protected-data checks.
- Resume drafting: factual preservation, no unsupported claims, job relevance, traceable edits, user review completion.
- Tooling: schema validity, permission denials, approval enforcement, idempotency, timeout/retry correctness, prompt-injection resistance.
- Product: task completion, time-to-first-token, end-to-end latency, model/provider error rate, cost per task, ingestion failure rate.

MVP release should require: no cross-user retrieval in isolation tests; no external write without a recorded approval; citations resolve to the exact indexed source version; user can delete source and derived index data; explicit model choice is honored; unavailable provider yields a clear error; and no resume draft invents user credentials in the curated evaluation set.

## 15. Key design risks and mitigations

| Risk | Mitigation |
|---|---|
| Model/provider naming and availability drift | Environment-based exact IDs, startup check, provider adapter, model shown in UI, explicit fallback policy. |
| “Autonomous” actions send incorrect or sensitive data | Human confirmation for every external write, clear preview, allowlisted tools, audit and idempotency. |
| RAG corpus appears complete when it is not | Corpus readiness/coverage metadata, source freshness, citations, abstention, role-by-role ingestion status. |
| Bad resume parse contaminates job match | Show extracted facts, preserve provenance, require user confirmation and corrections. |
| Prompt injection in job pages/emails/docs | Treat all retrieved/external content as data, separate tool policies from LLM, minimize tool access. |
| Reranker/embedding migration changes search | Version vectors and indexes, run retrieval evals, dual-index during migration. |
| Gmail/calendar privacy and OAuth scope | Optional integration, least scopes, clear consent/revoke, data minimization and retention. |

## 16. Open implementation choices

These can be resolved during implementation without changing the architecture:

1. Auth provider (managed OIDC vs self-hosted auth).
2. Exact Gemini and Groq model IDs available to the account; Qwen serving runtime and hardware.
3. Embedding model and its vector dimension; confirm acceptable latency and licensing.
4. First job source and its permitted API/terms; avoid relying on scraping without permission.
5. Whether MVP launches with Gmail/calendar enabled or with the adapters present but integration setup deferred.
6. Initial fully supported role corpus (recommend one target role plus a small general software fundamentals corpus).

This design keeps each choice behind a configuration or provider interface, so MVP implementation can begin with the learning path while the external service decisions are finalized.
