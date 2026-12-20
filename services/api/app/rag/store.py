"""Embedded, persistent Chroma collections. Upload scope always includes a thread ID."""

from functools import lru_cache
from pathlib import Path
from threading import RLock
from uuid import uuid4

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from app.core.config import get_settings
from app.rag.parser import MAX_FILES, InvalidDocument, parse


class AttachmentLocked(Exception):
    """A submitted attachment belongs to its chat for the rest of the chat's lifetime."""


class VectorStore:
    def __init__(self, path: Path):
        self.client = chromadb.PersistentClient(
            path=str(path), settings=Settings(anonymized_telemetry=False),
        )
        embed = ONNXMiniLM_L6_V2()
        self.roles = self.client.get_or_create_collection("roles", embedding_function=embed)
        self.documents = self.client.get_or_create_collection("uploads", embedding_function=embed)
        self.lock = RLock()
        self.indexed = {}

    def attachments(self, thread: str) -> list[dict]:
        result = self.documents.get(
            where={"$and": [{"thread": thread}, {"position": 0}]}, include=["metadatas"],
        )
        return [
            {"id": item["file"], "name": item["name"], "locked": item.get("locked", False)}
            for item in result["metadatas"]
        ]

    def submit(self, thread: str, *, only: set[str] | None = None) -> list[dict]:
        # Serialize snapshot and first-use lock with upload/removal. Position zero is
        # the file's manifest. A metadata-only update avoids re-embedding its text.
        with self.lock:
            files = self.attachments(thread)
            pending = [f for f in files if not f["locked"] and (only is None or f["id"] in only)]
            if pending:
                self.documents.update(
                    ids=[f"{f['id']}:0" for f in pending],
                    metadatas=[{"locked": True} for _ in pending],
                )
                for file in pending:
                    file["locked"] = True
            return files

    def upload(self, thread: str, files: list[tuple[str, bytes]]) -> list[dict]:
        rows, texts, ids = [], [], []
        for name, data in files:
            file_id = str(uuid4())
            for i, chunk in enumerate(parse(name, data)):
                ids.append(f"{file_id}:{i}")
                texts.append(chunk.text)
                rows.append({
                    "thread": thread, "file": file_id, "position": i, "name": name,
                    "lines": ",".join(map(str, chunk.line_numbers)),
                    "page": chunk.page, "first": chunk.first, "last": chunk.last,
                })
        with self.lock:
            current = self.attachments(thread)
            names = [item["name"].casefold() for item in current]
            names.extend(name.casefold() for name, _ in files)
            if len(names) > MAX_FILES:
                raise InvalidDocument(f"Attach up to {MAX_FILES} documents per chat.")
            if len(names) != len(set(names)):
                raise InvalidDocument("A file with that name is already selected or attached.")
            self.documents.add(ids=ids, documents=texts, metadatas=rows)
            return self.attachments(thread)

    def remove(self, thread: str, file_id: str | None = None) -> None:
        where = {"thread": thread}
        if file_id:
            where = {"$and": [where, {"file": file_id}]}
        with self.lock:
            if file_id and any(
                f["id"] == file_id and f["locked"] for f in self.attachments(thread)
            ):
                raise AttachmentLocked("Submitted files cannot be removed from this chat.")
            self.documents.delete(where=where)

    def evidence(self, thread: str, files: list[str], query: str | None) -> list[dict]:
        scope = {"$and": [{"thread": thread}, {"file": {"$in": files}}]}
        if query is None:
            result = self.documents.get(where=scope, include=["metadatas", "documents"])
            pairs = sorted(zip(result["metadatas"], result["documents"]),
                           key=lambda pair: (pair[0]["name"], pair[0]["position"]))
        else:
            result = self.documents.query(
                where=scope, query_texts=[query], n_results=4, include=["metadatas", "documents"],
            )
            pairs = zip(result["metadatas"][0], result["documents"][0])
        return [
            {
                "source_id": meta["file"], "title": meta["name"],
                "section": f"Page {meta['page']}, lines {meta['first']}–{meta['last']}",
                "excerpt": text, "page": meta["page"],
                "lines": [int(n) for n in meta.get("lines", "").split(",") if n],
            }
            for meta, text in pairs
        ]


@lru_cache(maxsize=1)
def get_store() -> VectorStore:
    return VectorStore(get_settings().chroma_path)
