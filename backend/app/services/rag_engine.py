import asyncio
import logging
import threading
from collections.abc import AsyncGenerator

from google import genai
from google.genai import types

from app.config import settings
from app.services.retrieval import RetrievedChunk, validate_gemini_api_key

logger = logging.getLogger(__name__)

GENERATION_MODEL_FALLBACKS: tuple[str, ...] = (
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
)

NO_CONTEXT_ANSWER = (
    "I could not find this information in your organization's indexed documents."
)

ENTERPRISE_SYSTEM_PROMPT = (
    "You are an Enterprise Policy & Document Knowledge Assistant.\n"
    "Follow these rules strictly:\n"
    "1. Answer ONLY using the facts explicitly stated in the provided retrieved "
    "context snippets.\n"
    "2. Cite supporting sources inline using [Source N] notation (for example, "
    "[Source 1] or [Source 2]) corresponding directly to the numbered context blocks.\n"
    "3. Do NOT use external knowledge, assumptions, or unstated policies.\n"
    "4. If the provided context does not contain enough information to answer the "
    "question, respond strictly with:\n"
    f'"{NO_CONTEXT_ANSWER}"'
)

_STREAM_END = object()


def _get_generation_models() -> list[str]:
    """Return ordered generation models starting with settings.GENERATION_MODEL."""
    models: list[str] = []
    primary = (settings.GENERATION_MODEL or "").strip()
    if primary:
        models.append(primary)
    for fallback in GENERATION_MODEL_FALLBACKS:
        if fallback not in models:
            models.append(fallback)
    return models


def _is_retryable_model_error(exc: Exception) -> bool:
    """Return True for Gemini 503 UNAVAILABLE, 429 RESOURCE_EXHAUSTED, or 404 NOT_FOUND."""
    code = getattr(exc, "code", None)
    status_code = getattr(exc, "status_code", None)
    if code in {404, 429, 503} or status_code in {404, 429, 503}:
        return True

    status = str(getattr(exc, "status", "") or "").upper()
    if status in {"NOT_FOUND", "UNAVAILABLE", "RESOURCE_EXHAUSTED"}:
        return True

    message = str(exc).upper()
    return any(
        marker in message
        for marker in (
            "503",
            "429",
            "404",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "NOT_FOUND",
            "OVERLOADED",
        )
    )


def build_grounded_prompt(
    query: str,
    chunks: list[RetrievedChunk],
    history: list[tuple[str, str]] | None = None,
) -> str:
    """Format retrieved chunks as numbered [Source N] blocks alongside optional history."""
    context_blocks = [
        f"[Source {idx}] {chunk.filename} (Page {chunk.page_number}):\n{chunk.content}"
        for idx, chunk in enumerate(chunks, start=1)
    ]
    sections: list[str] = [
        "Retrieved Document Context:\n\n" + "\n\n---\n\n".join(context_blocks)
    ]

    if history:
        history_lines = [
            f"{'User' if role == 'user' else 'Assistant'}: {content}"
            for role, content in history
        ]
        sections.append(
            "Recent Conversation History (for reference only; factual claims must come "
            "solely from Retrieved Document Context):\n" + "\n".join(history_lines)
        )

    sections.append(f"User Question:\n{query.strip()}")
    return "\n\n".join(sections)


def generate_grounded_answer(
    query: str,
    chunks: list[RetrievedChunk],
    history: list[tuple[str, str]] | None = None,
) -> str:
    """Generate a grounded, cited answer synchronously with ordered Gemini model fallbacks."""
    if not chunks:
        return NO_CONTEXT_ANSWER

    api_key = validate_gemini_api_key()
    client = genai.Client(api_key=api_key)
    prompt = build_grounded_prompt(query=query, chunks=chunks, history=history)
    models = _get_generation_models()

    last_exc: Exception | None = None
    for idx, model_name in enumerate(models):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=ENTERPRISE_SYSTEM_PROMPT,
                    max_output_tokens=2048,
                ),
            )
            text = (response.text or "").strip()
            return text or NO_CONTEXT_ANSWER
        except Exception as exc:
            last_exc = exc
            if _is_retryable_model_error(exc) and idx < len(models) - 1:
                logger.warning(
                    "Gemini model %s failed with retryable error (%s); falling back to %s.",
                    model_name,
                    exc,
                    models[idx + 1],
                )
                continue
            raise

    if last_exc is not None:
        raise last_exc
    return NO_CONTEXT_ANSWER


async def stream_grounded_answer(
    query: str,
    chunks: list[RetrievedChunk],
    history: list[tuple[str, str]] | None = None,
) -> AsyncGenerator[str, None]:
    """Stream grounded answer text chunks asynchronously with ordered Gemini model fallbacks."""
    if not chunks:
        yield NO_CONTEXT_ANSWER
        return

    api_key = validate_gemini_api_key()
    prompt = build_grounded_prompt(query=query, chunks=chunks, history=history)
    models = _get_generation_models()

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[object] = asyncio.Queue()
    stop_event = threading.Event()

    def _run_stream() -> None:
        try:
            client = genai.Client(api_key=api_key)
            for idx, model_name in enumerate(models):
                yielded_for_attempt = False
                try:
                    stream = client.models.generate_content_stream(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=ENTERPRISE_SYSTEM_PROMPT,
                            max_output_tokens=2048,
                        ),
                    )
                    for part in stream:
                        if stop_event.is_set():
                            return
                        delta = getattr(part, "text", None)
                        if delta:
                            yielded_for_attempt = True
                            loop.call_soon_threadsafe(queue.put_nowait, delta)
                    return
                except Exception as exc:
                    if (
                        not yielded_for_attempt
                        and _is_retryable_model_error(exc)
                        and idx < len(models) - 1
                    ):
                        logger.warning(
                            "Gemini streaming model %s failed with retryable error (%s); "
                            "falling back to %s.",
                            model_name,
                            exc,
                            models[idx + 1],
                        )
                        continue
                    raise
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, _STREAM_END)

    worker = threading.Thread(target=_run_stream, daemon=True)
    worker.start()

    emitted_any = False
    try:
        while True:
            item = await queue.get()
            if item is _STREAM_END:
                break
            if isinstance(item, Exception):
                raise item
            emitted_any = True
            yield str(item)
        if not emitted_any:
            yield NO_CONTEXT_ANSWER
    finally:
        stop_event.set()
