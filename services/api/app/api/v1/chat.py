import asyncio
import json
from pathlib import Path
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from starlette.datastructures import UploadFile
from fastapi.responses import StreamingResponse

from app.api.deps import get_career_graph, get_chat_repository
from app.db.repository import ChatRepository
from app.models.gateway import ModelUnavailable
from app.rag.parser import MAX_BYTES, MAX_FILES, InvalidDocument
from app.rag.store import AttachmentLocked, get_store
from app.schemas.chat import (
    Attachment,
    ChatSummary,
    ChatTurnRequest,
    ChatTurnResponse,
    CreateChatRequest,
    CreateChatResponse,
    GenerateTitleRequest,
    GenerateTitleResponse,
    ThreadResponse,
)
from app.services.chat import GENERIC_ERROR, process_turn, title_from_message, turn_events

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=CreateChatResponse, status_code=status.HTTP_201_CREATED)
async def create_chat(
    request: CreateChatRequest,
    repository: ChatRepository = Depends(get_chat_repository),
) -> CreateChatResponse:
    title = (request.title or "").strip() or title_from_message(request.message or "")
    thread_id = await repository.create_thread(title)
    return CreateChatResponse(thread_id=thread_id, title=title)


@router.get("", response_model=list[ChatSummary])
async def list_chats(
    repository: ChatRepository = Depends(get_chat_repository),
) -> list[ChatSummary]:
    return [ChatSummary(**thread) for thread in await repository.list_threads()]


@router.post("/turns", response_model=ChatTurnResponse)
async def chat_turn(
    request: ChatTurnRequest,
    repository: ChatRepository = Depends(get_chat_repository),
    graph=Depends(get_career_graph),
) -> ChatTurnResponse:
    try:
        return await process_turn(request, repository, graph)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{thread_id}/user-message", response_model=ChatTurnResponse)
async def user_message(
    thread_id: str,
    request: ChatTurnRequest,
    stream: bool = False,
    repository: ChatRepository = Depends(get_chat_repository),
    graph=Depends(get_career_graph),
) -> ChatTurnResponse | StreamingResponse:
    request = request.model_copy(update={"thread_id": thread_id})
    if not stream:
        return await chat_turn(request, repository, graph)

    async def events():
        try:
            async for event in turn_events(request, repository, graph):
                if isinstance(event, str):
                    yield json.dumps({"delta": event}) + "\n"
                else:
                    yield json.dumps({"done": event.model_dump()}) + "\n"
        except ModelUnavailable as exc:
            yield json.dumps({"error": str(exc), "saved": True}) + "\n"
        except LookupError as exc:
            yield json.dumps({"error": str(exc)}) + "\n"
        except Exception:
            logging.exception("Failed to complete streamed chat turn")
            yield json.dumps({"error": GENERIC_ERROR}) + "\n"

    return StreamingResponse(
        events(), media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/{thread_id}/title", response_model=GenerateTitleResponse)
async def generate_title(
    thread_id: str,
    request: GenerateTitleRequest,
    repository: ChatRepository = Depends(get_chat_repository),
) -> GenerateTitleResponse:
    if not await repository.thread_exists(thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    source = request.message
    if not source:
        messages = await repository.get_thread_messages(thread_id)
        source = next((item["content"] for item in messages if item["role"] == "user"), "")
    if not source:
        raise HTTPException(status_code=422, detail="A message is required to generate a title")
    title = title_from_message(source)
    await repository.set_thread_title(thread_id, title)
    return GenerateTitleResponse(thread_id=thread_id, title=title)


@router.post("/{thread_id}/attachments", response_model=list[Attachment], status_code=201)
async def upload_documents(
    thread_id: str, request: Request,
    repository: ChatRepository = Depends(get_chat_repository),
):
    if not await repository.thread_exists(thread_id):
        raise HTTPException(404, "Conversation not found")
    files = []
    async with request.form(max_files=MAX_FILES, max_fields=0) as form:
        for file in form.getlist("files"):
            if not isinstance(file, UploadFile):
                raise HTTPException(422, "Expected document uploads.")
            name = Path((file.filename or "").replace("\\", "/")).name.strip()
            if not name or len(name) > 180 or not name.isprintable():
                raise HTTPException(422, "Invalid or excessively long filename.")
            data = await file.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise HTTPException(413, "Each file must be at most 10 MB.")
            files.append((name, data))
    if not files:
        raise HTTPException(422, "Select at least one document.")
    try:
        attachments = await asyncio.to_thread(lambda: get_store().upload(thread_id, files))
    except InvalidDocument as exc:
        raise HTTPException(422, str(exc)) from exc
    if not await repository.thread_exists(thread_id):
        await asyncio.to_thread(get_store().remove, thread_id)
        raise HTTPException(404, "Conversation not found")
    return attachments


@router.delete("/{thread_id}/attachments/{file_id}", status_code=204)
async def remove_document(
    thread_id: str, file_id: str, repository: ChatRepository = Depends(get_chat_repository),
):
    if not await repository.thread_exists(thread_id):
        raise HTTPException(404, "Conversation not found")
    try:
        await asyncio.to_thread(lambda: get_store().remove(thread_id, file_id))
    except AttachmentLocked as exc:
        raise HTTPException(409, str(exc)) from exc
    return Response(status_code=204)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
    thread_id: str,
    repository: ChatRepository = Depends(get_chat_repository),
) -> Response:
    if not await repository.thread_exists(thread_id):
        raise HTTPException(404, "Conversation not found")
    await asyncio.to_thread(lambda: get_store().remove(thread_id))
    if not await repository.delete_thread(thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/threads/{thread_id}", response_model=ThreadResponse)
async def get_thread(
    thread_id: str,
    repository: ChatRepository = Depends(get_chat_repository),
) -> ThreadResponse:
    if not await repository.thread_exists(thread_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ThreadResponse(
        thread_id=thread_id,
        title=await repository.get_thread_title(thread_id),
        messages=await repository.get_thread_messages(thread_id),
        attachments=await asyncio.to_thread(lambda: get_store().attachments(thread_id)),
    )
