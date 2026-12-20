from typing import TypedDict


class EvidencePassage(TypedDict):
    source_id: str
    title: str
    section: str
    role_id: str
    content: str
    score: float


class ConversationMessage(TypedDict):
    role: str
    content: str


class CareerState(TypedDict, total=False):
    thread_id: str
    documents: list[dict]
    message: str
    role_id: str
    model_preference: str
    stream: bool
    history: list[ConversationMessage]
    intent: str
    needs_clarification: bool
    passages: list[EvidencePassage]
    answer: str
    model_used: str
    citations: list[dict]
