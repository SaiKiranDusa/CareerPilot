# Retrieval, document parsing and citation provenance

[Handbook](README.md) / 05     ·     [Next — models](models.md)

Retrieval-augmented generation (RAG) looks up evidence at question time and places it in the model prompt. Uploading a file changes a searchable collection. It does not update Qwen's weights.

## From a file to an indexed passage

```mermaid
flowchart LR
  PDF[PDF] --> P[PyMuPDF]
  W[DOC or DOCX] --> L[LibreOffice] --> P
  T[TXT] --> D[Text decoder]
  P --> N[Page-local line numbers]
  D --> N
  N --> B[Overlapping chunks]
  B --> E[MiniLM embedding]
  E --> C[(Chroma uploads)]
  B -->|text and coordinates| C
```

The [multipart route](../services/api/app/api/v1/chat.py) checks the thread, normalizes the filename and reads at most the per-file limit plus one byte. [VectorStore.upload](../services/api/app/rag/store.py) prepares the batch before adding it. Names are unique within a thread after case folding. The dialog and server enforce a maximum of five files. The parser enforces 10 MiB, 100 pages and 250,000 extracted characters per file.

### Format-specific paths

| Input | Implementation in [parser.py](../services/api/app/rag/parser.py) | Consequence |
| --- | --- | --- |
| PDF | Check PDF signature and password status. Open the byte stream with `pymupdf.open`. Read each page with `get_text("text", sort=True)` under a process lock | Text is in extracted reading order. PDF pages keep physical numbering, even across blank pages |
| DOCX | Check ZIP structure for `word/document.xml` and limit expanded members to 60 MiB | Invalid archives fail before conversion |
| DOC | Check the binary compound file signature | Renamed text or HTML files need a real Word export |
| Both Word formats | Run headless LibreOffice Writer in an isolated temporary folder with a private profile and a 45-second conversion timeout. Parse the resulting PDF with PyMuPDF | Office font substitution and layout can shift page breaks |
| TXT | Decode UTF-8 with optional BOM, or UTF-16 with a BOM. Reject NULs. Split on form feed | The file is one logical page unless explicit page breaks exist |

The parser extracts text. Figures, image-only pages, OCR, semantic table reconstruction and image embeddings are outside this implementation. A fully empty result is rejected. A mixed scanned/text PDF can still omit information on scanned pages.

### The chunking algorithm

1. Number each extracted page from 1. Split it into lines and assign numbers **before** dropping blank lines.
2. Split lines longer than 700 characters into pieces. Each piece retains the original line number.
3. Pack complete pieces, accounting for newline separators, into chunks of at most 850 characters. A chunk stays within one page.
4. When more text remains, reuse up to 130 characters of whole trailing pieces, always advancing the starting position. A long line can yield zero overlap.
5. Save the first and last original lines plus the exact line number for every retained text row.

These limits are character counts. The MiniLM tokenizer can truncate a dense passage at its token limit, especially for code and unusual punctuation. Evaluate recall before increasing chunk size. Larger overlap raises the risk of near-duplicate search results.

### Walk through a real example

In [workshop.txt](examples/workshop.txt), `Room: Cedar 204` is on line 3. Line 6 is blank. The final session is on line 8. The parser produces one chunk with `page=1`, `first=1`, `last=8` and `line_numbers=(1,2,3,4,5,7,8)`. Reproduce this from the checkout with no model server.

```powershell
uv run --frozen python -c "from pathlib import Path; from app.rag.parser import parse; p=Path('docs/examples/workshop.txt'); print(parse(p.name,p.read_bytes()))"
```

The generated Chroma key is `<file UUID>:<zero-based position>`. Metadata includes `thread`, `file`, `name`, `position`, `page`, `first`, `last` and `lines`. Position zero doubles as a manifest. Its `locked` flag changes on the first submitted turn without re-embedding any text.

## Three ways to select evidence

| Path | Candidate set | Ordering and limit |
| --- | --- | --- |
| Role | Chroma `roles`, filtered by role ID | Up to 3 nearest sections with distance below 1.5 |
| Document Q&A | Chroma `uploads`, filtered by thread and file IDs | Up to 4 nearest chunks |
| Summary | Same scoped uploads | All chunks sorted by filename then position |

### Role lessons

[retrieval.py](../services/api/app/rag/retrieval.py) reads Markdown files under `knowledge/roles/<role_id>`. Heading lines delimit sections. Non-empty sections become passages. The source ID comes from the filename stem. Readiness reflects available passages on disk. The first role query in a process populates its Chroma collection. A detected passage change reindexes that role.

The store uses Chroma's default distance space. The role path calculates `1 − distance / 2` for retained candidates. If role search raises an exception, it logs the failure and counts occurrences of distinct query terms in role sections. The document path never falls back to another chat or the role corpus.

To add geometry lessons to the UI Engineer role, add a UTF-8 file with headings in [the UI corpus](../knowledge/roles/ui_engineer), rebuild the API if using Compose and ask a targeted question. To expose a new role, also add its ID and title to `role_catalog`. Keep IDs lowercase with digits or underscores.

### Document questions

[documents.py](../services/api/app/rag/documents.py) checks for case-insensitive filename mentions. If any match, it restricts the query to those files. Otherwise the search spans the current attachment set. An exact name such as `workshop.txt` is the most predictable way to focus a question.

For questions shorter than five words or containing follow-up cues such as “it” or “those”, `reformulate` combines the previous question's first 240 characters and answer's first 200 with the current question. Old numeric citations are stripped. This is a heuristic. It can bring an earlier topic into an unrelated short question. An explicit subject improves precision.

MiniLM embeds the resulting query. Chroma returns text and metadata. The backend numbers each block, adds the request and asks Qwen for an evidence-only answer. If the sources lack an answer, the prompt asks for `NOT_FOUND`. No independent relevance grader or cross-encoder checks the result.

### Whole-document summaries

The summary detector matches phrases including “summarize”, “overview”, “key points” and “recap”. The Summarize button supplies a known phrase. The pipeline reads the complete selected text without a similarity query.

| Input blocks | Intermediate work | Final call |
| --- | --- | --- |
| 1–4 | None | Summarize the original blocks |
| 5 | Summarize the first four, carry the last block forward intact | Combine two blocks |
| 18 | Form five groups, then reduce the resulting five notes to two blocks | Combine two blocks |

Each intermediate prompt requests points linked to original evidence IDs. Intermediate generations are capped at 192 tokens or the lower configured limit. The code filters out numbers absent from each group. Singletons pass through. Progress appears during the stream. Each reduction may lose details, so ask a focused follow-up for important exceptions.

## How citations are checked

`cited` maps references back to stored evidence. It strips out-of-range numeric references and compacts valid ones in first-use order. It also tries a normalized contiguous text match for each answer line. An unambiguous match of at least five normalized characters can narrow the source to a single original line. Repeated matching text on different lines remains ambiguous.

For example, a verbatim `Room: Cedar 204` can resolve to page 1, line 3. “The workshop is hosted in Cedar 204” may cite the full page 1, lines 1–8 chunk. When no reference can be resolved, the UI gets a warning and up to four passages to check. A missing-answer sentinel produces an abstention with no citations. An in-range ID proves a source exists. It does not establish that the source entails the claim.

[Parser and retrieval tests](../services/api/tests/test_documents.py) · [Quality checks](operations.md#acceptance-checks)
