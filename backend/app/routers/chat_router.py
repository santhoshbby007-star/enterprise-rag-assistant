import asyncio
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import AsyncSessionLocal, get_db
from app.models import ChatMessage, ChatSession, User
from app.schemas import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageResponse,
    ChatSessionListResponse,
    ChatSessionMessagesResponse,
    ChatSessionResponse,
    CitationSchema,
    DeleteSessionResponse,
)
from app.services.cache import get_cached_rag_response, set_cached_rag_response
from app.services.ingestion import ConfigurationError
from app.services.rag_engine import generate_grounded_answer, stream_grounded_answer
from app.services.retrieval import (
    RetrievedChunk,
    retrieve_relevant_chunks,
    validate_gemini_api_key,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["Chat"])


def _format_sse(event: str, data: dict[str, Any]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _build_session_title(query: str) -> str:
    """Auto-generate a clean session title truncated to 80 characters."""
    cleaned = re.sub(r"\s+", " ", query).strip()
    if len(cleaned) <= 80:
        return cleaned
    return cleaned[:77].rstrip() + "..."


async def _load_existing_session(
    db: AsyncSession,
    user: User,
    session_id: uuid.UUID,
) -> tuple[ChatSession, list[tuple[str, str]]]:
    """Load a tenant- and user-owned chat session along with recent conversation turns."""
    stmt = select(ChatSession).where(
        ChatSession.id == session_id,
        ChatSession.org_id == user.org_id,
        ChatSession.user_id == user.id,
    )
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )

    history_stmt = (
        select(ChatMessage.role, ChatMessage.content)
        .where(
            ChatMessage.session_id == session.id,
            ChatMessage.org_id == user.org_id,
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(4)
    )
    history_rows = (await db.execute(history_stmt)).all()
    history = [(row.role, row.content) for row in reversed(history_rows)]
    return session, history


async def _ensure_session(
    db: AsyncSession,
    user: User,
    existing_session: ChatSession | None,
    query: str,
) -> ChatSession:
    """Return existing session or create and persist a new one from the initial query."""
    if existing_session is not None:
        return existing_session
    session = ChatSession(
        org_id=user.org_id,
        user_id=user.id,
        title=_build_session_title(query),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.post("/ask", response_model=ChatAskResponse)
async def ask_question(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatAskResponse:
    """Answer a policy/document question using hybrid retrieval, Gemini RAG, and Redis cache."""
    start = time.perf_counter()
    query = payload.query.strip()
    if not query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="query cannot be blank.",
        )

    existing_session: ChatSession | None = None
    history: list[tuple[str, str]] = []
    if payload.session_id is not None:
        existing_session, history = await _load_existing_session(
            db, current_user, payload.session_id
        )

    use_cache = len(history) == 0
    cached_payload = (
        await get_cached_rag_response(
            org_id=current_user.org_id,
            query=query,
            document_ids=payload.document_ids,
        )
        if use_cache
        else None
    )

    if cached_payload is not None:
        answer = cached_payload["answer"]
        citations_dicts: list[dict[str, Any]] = cached_payload["citations"]
        is_cached = True
    else:
        try:
            chunks = await retrieve_relevant_chunks(
                db=db,
                org_id=current_user.org_id,
                query=query,
                document_ids=payload.document_ids,
            )
            answer = await asyncio.to_thread(
                generate_grounded_answer,
                query,
                chunks,
                history,
            )
        except ConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

        citations_dicts = [chunk.to_citation_dict() for chunk in chunks]
        is_cached = False
        if use_cache:
            await set_cached_rag_response(
                org_id=current_user.org_id,
                query=query,
                answer=answer,
                citations=citations_dicts,
                document_ids=payload.document_ids,
            )

    session = await _ensure_session(db, current_user, existing_session, query)
    latency_ms = max(1, int((time.perf_counter() - start) * 1000))

    user_msg = ChatMessage(
        session_id=session.id,
        org_id=current_user.org_id,
        role="user",
        content=query,
        citations=None,
        cached=False,
        latency_ms=None,
    )
    assistant_msg = ChatMessage(
        session_id=session.id,
        org_id=current_user.org_id,
        role="assistant",
        content=answer,
        citations=citations_dicts,
        cached=is_cached,
        latency_ms=latency_ms,
    )
    session.updated_at = datetime.now(timezone.utc)
    db.add_all([user_msg, assistant_msg])
    await db.commit()
    await db.refresh(assistant_msg)

    return ChatAskResponse(
        session_id=session.id,
        message_id=assistant_msg.id,
        answer=answer,
        citations=[CitationSchema(**item) for item in citations_dicts],
        cached=is_cached,
        latency_ms=latency_ms,
    )


@router.post("/stream")
async def stream_question(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream citations and grounded Gemini tokens over Server-Sent Events (SSE)."""
    start = time.perf_counter()
    query = payload.query.strip()
    if not query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="query cannot be blank.",
        )

    existing_session: ChatSession | None = None
    history: list[tuple[str, str]] = []
    if payload.session_id is not None:
        existing_session, history = await _load_existing_session(
            db, current_user, payload.session_id
        )

    use_cache = len(history) == 0
    cached_payload = (
        await get_cached_rag_response(
            org_id=current_user.org_id,
            query=query,
            document_ids=payload.document_ids,
        )
        if use_cache
        else None
    )

    chunks: list[RetrievedChunk] = []
    if cached_payload is not None:
        cached_answer: str | None = cached_payload["answer"]
        citations_dicts: list[dict[str, Any]] = cached_payload["citations"]
        is_cached = True
    else:
        cached_answer = None
        is_cached = False
        try:
            validate_gemini_api_key()
            chunks = await retrieve_relevant_chunks(
                db=db,
                org_id=current_user.org_id,
                query=query,
                document_ids=payload.document_ids,
            )
        except ConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        citations_dicts = [chunk.to_citation_dict() for chunk in chunks]

    session = await _ensure_session(db, current_user, existing_session, query)
    session_id = session.id
    org_id = current_user.org_id
    document_ids = payload.document_ids

    async def event_generator():
        yield _format_sse(
            "citations",
            {
                "session_id": str(session_id),
                "citations": citations_dicts,
                "cached": is_cached,
            },
        )

        token_parts: list[str] = []
        try:
            if is_cached and cached_answer is not None:
                token_parts.append(cached_answer)
                yield _format_sse("token", {"text": cached_answer})
            else:
                async for token in stream_grounded_answer(
                    query=query,
                    chunks=chunks,
                    history=history,
                ):
                    token_parts.append(token)
                    yield _format_sse("token", {"text": token})

            full_answer = "".join(token_parts).strip()
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))

            async with AsyncSessionLocal() as stream_db:
                user_msg = ChatMessage(
                    session_id=session_id,
                    org_id=org_id,
                    role="user",
                    content=query,
                    citations=None,
                    cached=False,
                    latency_ms=None,
                )
                assistant_msg = ChatMessage(
                    session_id=session_id,
                    org_id=org_id,
                    role="assistant",
                    content=full_answer,
                    citations=citations_dicts,
                    cached=is_cached,
                    latency_ms=latency_ms,
                )
                stream_db.add_all([user_msg, assistant_msg])
                await stream_db.execute(
                    update(ChatSession)
                    .where(ChatSession.id == session_id, ChatSession.org_id == org_id)
                    .values(updated_at=datetime.now(timezone.utc))
                )
                await stream_db.commit()
                await stream_db.refresh(assistant_msg)
                assistant_message_id = assistant_msg.id

            if use_cache and not is_cached:
                await set_cached_rag_response(
                    org_id=org_id,
                    query=query,
                    answer=full_answer,
                    citations=citations_dicts,
                    document_ids=document_ids,
                )

            yield _format_sse(
                "done",
                {
                    "message_id": str(assistant_message_id),
                    "latency_ms": latency_ms,
                    "cached": is_cached,
                },
            )
        except Exception as exc:
            logger.exception("Error while streaming RAG response for session_id=%s", session_id)
            yield _format_sse("error", {"detail": str(exc)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=ChatSessionListResponse)
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSessionListResponse:
    """List all chat sessions owned by the current user within their organization."""
    stmt = (
        select(ChatSession)
        .where(
            ChatSession.org_id == current_user.org_id,
            ChatSession.user_id == current_user.id,
        )
        .order_by(ChatSession.updated_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    sessions = [ChatSessionResponse.model_validate(item) for item in rows]
    return ChatSessionListResponse(sessions=sessions, total=len(sessions))


@router.get("/sessions/{session_id}/messages", response_model=ChatSessionMessagesResponse)
async def get_session_messages(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSessionMessagesResponse:
    """Return full ordered message history and citations for an owned chat session."""
    session_stmt = select(ChatSession).where(
        ChatSession.id == session_id,
        ChatSession.org_id == current_user.org_id,
        ChatSession.user_id == current_user.id,
    )
    session = (await db.execute(session_stmt)).scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )

    messages_stmt = (
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session.id,
            ChatMessage.org_id == current_user.org_id,
        )
        .order_by(ChatMessage.created_at.asc())
    )
    rows = (await db.execute(messages_stmt)).scalars().all()
    return ChatSessionMessagesResponse(
        session=ChatSessionResponse.model_validate(session),
        messages=[ChatMessageResponse.model_validate(msg) for msg in rows],
    )


@router.delete("/sessions/{session_id}", response_model=DeleteSessionResponse)
async def delete_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeleteSessionResponse:
    """Delete a chat session and its cascaded messages if owned by the current user/org."""
    stmt = select(ChatSession).where(
        ChatSession.id == session_id,
        ChatSession.org_id == current_user.org_id,
        ChatSession.user_id == current_user.id,
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )

    await db.delete(session)
    await db.commit()
    return DeleteSessionResponse(
        message="Chat session deleted successfully.",
        session_id=session_id,
    )
