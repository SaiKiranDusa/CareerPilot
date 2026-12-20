from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings

ModelPreference = Literal["auto", "gemini", "qwen"]
MAX_SOURCES = 3


class ChatTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12_000)
    thread_id: str | None = None
    role_id: str = "ai_engineer"
    model_preference: ModelPreference = Field(
        default_factory=lambda: get_settings().default_model_preference, validate_default=True
    )


class CreateChatRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    message: str | None = Field(default=None, max_length=12_000)


class CreateChatResponse(BaseModel):
    thread_id: str
    title: str


class GenerateTitleRequest(BaseModel):
    message: str | None = Field(default=None, max_length=12_000)


class ChatSummary(BaseModel):
    thread_id: str
    title: str
    updated_at: str


class GenerateTitleResponse(BaseModel):
    thread_id: str
    title: str


class Citation(BaseModel):
    source_id: str
    title: str
    section: str
    excerpt: str


class Attachment(BaseModel):
    id: str
    name: str
    locked: bool = False


class ChatTurnResponse(BaseModel):
    attachments: list[Attachment] = Field(default_factory=list)
    thread_id: str
    turn_id: str
    answer: str
    intent: str
    role_id: str
    model_used: str
    citations: list[Citation]
    needs_clarification: bool = False


class ThreadMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: str
    metadata: dict = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def limit_saved_sources(cls, metadata: dict) -> dict:
        # Older threads may have more sources. Leave the original database rows intact.
        citations = metadata.get("citations")
        if isinstance(citations, list) and metadata.get("intent") not in {"DOCUMENT_QA", "SUMMARY"}:
            return {**metadata, "citations": citations[:MAX_SOURCES]}
        return metadata


class ThreadResponse(BaseModel):
    attachments: list[Attachment] = Field(default_factory=list)
    thread_id: str
    title: str
    messages: list[ThreadMessage]
