# UML atlas

[Handbook](README.md) / 08     ·     [Open the interactive playbook](https://saikirandusa.github.io/CareerPoint/playbook.html)

The first four views trace the deployed Learning Tutor. The fifth shows a proposed extension. Each SVG is rendered from an editable PlantUML source. Open an SVG in its own tab to zoom.

## 1. Use case diagram

The learner submits questions, supplies reference material and reviews evidence. The maintainer updates the shared role library. The generation service and ChromaDB participate in different parts of the workflow. The application owns the agent logic.

[Source](diagrams/use-cases.puml) · [Full-size SVG](diagrams/use-cases.svg)

![Learner and maintainer use cases](diagrams/use-cases.svg)

## 2. Component diagram

The API process contains the graph, parser, embedding function and embedded vector store. PostgreSQL and Qwen have separate service lifecycles. Gemini participates only in eligible role turns.

[Source](diagrams/components.puml) · [Full-size SVG](diagrams/components.svg)

![Service boundaries and integration paths](diagrams/components.svg)

## 3. Sequence diagram

Follow one submission through the two document branches. A question requests nearest passages. A summary reads all selected sections. Both converge on generation, citation processing and transaction commit. The diagram compresses repeated checkpoints and progress events for clarity.

[Source](diagrams/query.puml) · [Full-size SVG](diagrams/query.svg)

![Question and summary sequence with retrieval and reduction alternatives](diagrams/query.svg)

## 4. Class diagram

Python uses functions and a compiled graph alongside classes. Stereotypes identify the async generator, module, state dictionary, Pydantic schemas and concrete service objects. The `Chunk` object is transient. Chroma associates its embedding with the stored text and metadata.

[Source](diagrams/classes.puml) · [Full-size SVG](diagrams/classes.svg)

![Chat request, graph state, retrieval and persistence types](diagrams/classes.svg)

## Future tool loop

**Proposal only.** A planner could select tools after a relevance check reveals missing evidence. An independent policy gate would validate typed arguments, scope, budget and any required approval. The planner would receive a bounded result with provenance or an explicit failure. Only structured actions and user-facing explanations belong in the interface.

[Source](diagrams/extensions.puml) · [Full-size SVG](diagrams/extensions.svg)

![Proposed planner, relevance grader, policy gate and tool execution](diagrams/extensions.svg)

| Blueprint capability | Current implementation | Extension point |
| --- | --- | --- |
| Agent planning and memory | Fixed LangGraph nodes, CareerState and PostgreSQL checkpoints | Add a planner node with a bounded action count |
| Query rewrite, retrieve and rank | Follow-up heuristic, MiniLM and scoped Chroma ranking | Evaluate a relevance grader and reranker on a labeled set |
| Document loader | PyMuPDF text, Word rendering and TXT decoding | OCR and image extraction with separate coordinates |
| Embed and store | ONNX MiniLM and Chroma | Evaluate Qwen embeddings or Nomic in a versioned index. FAISS would require its own metadata and persistence design |
| Generate and validate | ModelGateway plus citation ID checks and exact-line matching | Add evidence support scores and explicit review triggers |
| Tool execution | Application code calls defined services directly | Define a Tool contract with name, description, argument schema and execute. Consider read-only search, a calculator, scoped database queries or domain APIs. Isolate any future code execution |

## Regenerate diagrams

Edit a `.puml` file, then run from the checkout root in PowerShell with Docker installed. The renderer sees only the diagram folder. Commit source and SVG together.

```powershell
docker run --rm --network none -v "${PWD}/docs/diagrams:/work" plantuml/plantuml -tsvg -nometadata /work
```

The checked-in files were rendered with PlantUML 1.2026.10. Check the resulting labels and arrow directions after changes. All references in the HTML playbook are local.
