from pydantic import BaseModel


class RoleSummary(BaseModel):
    role_id: str
    title: str
    corpus_ready: bool
    indexed_documents: int
