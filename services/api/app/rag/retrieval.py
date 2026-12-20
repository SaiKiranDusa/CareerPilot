import logging
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.rag.store import get_store

CORPUS_ROOT = get_settings().knowledge_root.resolve() / "roles"
TOKEN_RE = re.compile(r"[a-zA-Z0-9+#.]+")


@dataclass(frozen=True)
class Passage:
    source_id: str
    title: str
    section: str
    role_id: str
    content: str


@dataclass(frozen=True)
class RetrievedPassage:
    passage: Passage
    score: float


def _parse_document(path: Path, role_id: str) -> list[Passage]:
    text = path.read_text(encoding="utf-8")
    title = path.stem.replace("_", " ").title()
    sections: list[Passage] = []
    current_heading = title
    current_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            if current_lines:
                body = "\n".join(current_lines).strip()
                if body:
                    sections.append(Passage(path.stem, title, current_heading, role_id, body))
            current_heading = line.lstrip("# ").strip() or title
            current_lines = []
        elif line.strip():
            current_lines.append(line.strip())
    if current_lines:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append(Passage(path.stem, title, current_heading, role_id, body))
    return sections


def load_passages(role_id: str) -> list[Passage]:
    if not re.fullmatch(r"[a-z0-9_]+", role_id):
        return []
    role_dir = CORPUS_ROOT / role_id
    if not role_dir.is_dir():
        return []
    return [
        passage
        for path in sorted(role_dir.glob("*.md"))
        for passage in _parse_document(path, role_id)
    ]


def retrieve(query: str, role_id: str, limit: int = 5) -> list[RetrievedPassage]:
    passages = load_passages(role_id)
    if not passages:
        return []
    try:
        store = get_store()
        with store.lock:
            if store.indexed.get(role_id) != passages:
                store.roles.delete(where={"role": role_id})
                store.roles.add(
                    ids=[f"{role_id}:{i}" for i in range(len(passages))],
                    documents=[f"{p.section}\n{p.content}" for p in passages],
                    metadatas=[{"role": role_id, "index": i} for i in range(len(passages))],
                )
                store.indexed[role_id] = passages
            results = store.roles.query(
                where={"role": role_id}, query_texts=[query], n_results=min(limit, len(passages)),
            )
        return [
            RetrievedPassage(passages[meta["index"]], 1 - distance / 2)
            for meta, distance in zip(results["metadatas"][0], results["distances"][0])
            if distance < 1.5
        ]
    except Exception:
        logging.exception("Chroma role search unavailable, using keyword retrieval")
    terms = {token.casefold() for token in TOKEN_RE.findall(query) if len(token) > 1}
    scored: list[RetrievedPassage] = []
    for passage in passages:
        searchable = f"{passage.section} {passage.content}".casefold()
        score = sum(searchable.count(term) for term in terms)
        if score:
            scored.append(RetrievedPassage(passage, score))
    return sorted(scored, key=lambda item: item.score, reverse=True)[:limit]


def role_catalog() -> list[dict[str, object]]:
    titles = {
        "ui_engineer": "UI Engineer",
        "ui_ux_designer": "UI/UX Designer",
        "backend_engineer": "Backend Software Engineer",
        "fullstack_engineer": "Full Stack Software Engineer",
        "ai_engineer": "AI Engineer",
        "devops_engineer": "DevOps Engineer",
        "security_engineer": "Security Engineer",
        "data_engineer": "Data Engineer",
        "data_analyst": "Data Analyst",
        "product_manager": "Product Manager",
    }
    return [
        {
            "role_id": role_id,
            "title": title,
            "corpus_ready": bool(load_passages(role_id)),
            "indexed_documents": len(list((CORPUS_ROOT / role_id).glob("*.md")))
            if (CORPUS_ROOT / role_id).is_dir()
            else 0,
        }
        for role_id, title in titles.items()
    ]
