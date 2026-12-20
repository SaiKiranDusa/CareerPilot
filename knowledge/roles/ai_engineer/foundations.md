# AI Engineering Foundations

## Embeddings

An embedding maps text or another object into a numeric vector so that semantic similarity can be estimated geometrically. Similar concepts often have vectors that are close under a distance measure such as cosine distance. Embeddings are useful for semantic search, clustering, deduplication, and retrieval-augmented generation. They do not guarantee that two passages are equivalent or factually compatible.

## Retrieval-augmented generation

Retrieval-augmented generation (RAG) combines retrieval from an external collection with language model generation. A typical flow retrieves relevant passages for a question, places selected passages in the model context, and asks the model to answer with evidence. RAG can make an answer more grounded in a chosen corpus, but it depends on corpus coverage, retrieval quality, and faithful use of the retrieved passages.

## Vector databases

A vector database stores embedding vectors and supports nearest-neighbor search. A production retrieval system usually also stores source text and metadata so it can filter by tenant, role, document version, or access policy. Vector similarity alone is not an authorization check; permissions must be enforced independently when selecting candidate records.

## Chunking

Chunking divides long documents into smaller passages that can be retrieved and fit into a model context. Structure-aware boundaries such as headings, paragraphs, tables, and code blocks help preserve meaning. Overlap can preserve context between adjacent chunks, while very small or very large chunks can reduce retrieval usefulness.

## Reranking

Reranking takes an initial set of retrieved candidates and scores them more precisely against the query. A common architecture uses fast vector or lexical search to find candidates, then a more expensive cross-encoder to reorder a smaller set. Reranking improves ordering only when useful evidence was present in the candidate set.

## Evaluation

RAG evaluation should separately measure retrieval and answer quality. Retrieval metrics such as Recall@k and MRR check whether relevant passages appear near the top. Answer evaluation checks factual support, citation correctness, completeness, and whether the system abstains when the corpus lacks evidence. Role and user isolation should be evaluated as security properties.
