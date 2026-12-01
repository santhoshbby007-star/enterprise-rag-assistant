import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import fitz
from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Document, DocumentChunk

logger = logging.getLogger(__name__)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_EMBEDDING_BATCH_SIZE = 50


class ConfigurationError(Exception):
    """Raised when required external service credentials are missing or invalid."""


@dataclass(slots=True)
class TextChunk:
    """Intermediate representation of a page-attributed document text chunk."""

    chunk_index: int
    page_number: int
    content: str
    token_count: int


def _clean_page_text(raw_text: str) -> str:
    """Normalize line breaks and strip extraneous whitespace while keeping paragraphs."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    joined = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def extract_pages_from_pdf(file_path: Path) -> tuple[int, list[tuple[int, str]]]:
    """Extract text page-by-page from a PDF using PyMuPDF, preserving 1-based page numbers."""
    pages: list[tuple[int, str]] = []
    with fitz.open(str(file_path)) as pdf_doc:
        page_count = len(pdf_doc)
        for idx, page in enumerate(pdf_doc, start=1):
            cleaned = _clean_page_text(page.get_text("text"))
            if cleaned:
                pages.append((idx, cleaned))
    return page_count, pages


def _split_oversized_unit(unit: str, max_len: int) -> list[str]:
    """Split an oversized text block along word boundaries or hard slices."""
    words = unit.split()
    if not words:
        return [unit[i : i + max_len] for i in range(0, len(unit), max_len)]

    pieces: list[str] = []
    current = ""
    for word in words:
        if len(word) > max_len:
            if current:
                pieces.append(current)
                current = ""
            for i in range(0, len(word), max_len):
                pieces.append(word[i : i + max_len])
            continue
        candidate = f"{current} {word}" if current else word
        if len(candidate) <= max_len:
            current = candidate
        else:
            pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def _break_page_into_units(text: str, chunk_size: int) -> list[str]:
    """Break page text into paragraphs, falling back to sentences/words only when oversized."""
    units: list[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    for para in paragraphs:
        if len(para) <= chunk_size:
            units.append(para)
            continue
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip()]
        for sentence in sentences:
            if len(sentence) <= chunk_size:
                units.append(sentence)
            else:
                units.extend(_split_oversized_unit(sentence, chunk_size))
    return units


def _trailing_overlap(text: str, overlap_chars: int) -> str:
    """Return up to overlap_chars from the end of text, trimmed cleanly to a word boundary."""
    if overlap_chars <= 0 or not text:
        return ""
    if len(text) <= overlap_chars:
        return text
    snippet = text[-overlap_chars:]
    first_space = snippet.find(" ")
    if 0 < first_space < len(snippet) - 1:
        snippet = snippet[first_space + 1 :]
    return snippet.strip()


def split_text_into_chunks(
    pages: list[tuple[int, str]],
    chunk_size: int = 2000,
    chunk_overlap: int = 200,
) -> list[TextChunk]:
    """Split page text into overlapping chunks (~500 tokens / ~2000 chars) respecting boundaries."""
    chunks: list[TextChunk] = []
    global_index = 0

    for page_number, page_text in pages:
        units = _break_page_into_units(page_text, chunk_size)
        if not units:
            continue

        current_units: list[str] = []
        current_len = 0
        overlap_prefix = ""

        for unit in units:
            sep_len = 2 if current_units else (1 if overlap_prefix else 0)
            projected_len = (
                (len(overlap_prefix) if not current_units else 0)
                + current_len
                + sep_len
                + len(unit)
            )

            if current_units and projected_len > chunk_size:
                chunk_text = "\n\n".join(current_units)
                if overlap_prefix:
                    chunk_text = f"{overlap_prefix}\n\n{chunk_text}".strip()
                chunks.append(
                    TextChunk(
                        chunk_index=global_index,
                        page_number=page_number,
                        content=chunk_text,
                        token_count=max(1, round(len(chunk_text) / 4)),
                    )
                )
                global_index += 1

                overlap_prefix = _trailing_overlap(chunk_text, chunk_overlap)
                # Ensure the overlap prefix leaves room for the incoming unit
                if overlap_prefix and len(overlap_prefix) + 2 + len(unit) > chunk_size:
                    overlap_prefix = ""
                current_units = [unit]
                current_len = len(unit) + (len(overlap_prefix) + 2 if overlap_prefix else 0)
            else:
                if not current_units and overlap_prefix:
                    current_len = len(overlap_prefix) + 2 + len(unit)
                else:
                    current_len += (2 if current_units else 0) + len(unit)
                current_units.append(unit)

        if current_units:
            chunk_text = "\n\n".join(current_units)
            if overlap_prefix:
                chunk_text = f"{overlap_prefix}\n\n{chunk_text}".strip()
            chunks.append(
                TextChunk(
                    chunk_index=global_index,
                    page_number=page_number,
                    content=chunk_text,
                    token_count=max(1, round(len(chunk_text) / 4)),
                )
            )
            global_index += 1

    return chunks


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate 768-dimensional document embeddings using the Gemini SDK."""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key or api_key == "your_api_key_here":
        raise ConfigurationError(
            "GEMINI_API_KEY is not configured. Set a valid Gemini API key in backend/.env."
        )

    client = genai.Client(api_key=api_key)
    all_embeddings: list[list[float]] = []

    for start in range(0, len(texts), _EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + _EMBEDDING_BATCH_SIZE]
        response = client.models.embed_content(
            model=settings.EMBEDDING_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_DOCUMENT",
                output_dimensionality=settings.EMBEDDING_DIMENSIONS,
            ),
        )
        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(batch)}, got {len(embeddings)}."
            )
        for item in embeddings:
            values = list(item.values or [])
            if len(values) != settings.EMBEDDING_DIMENSIONS:
                raise RuntimeError(
                    f"Unexpected embedding dimension {len(values)}; "
                    f"expected {settings.EMBEDDING_DIMENSIONS}."
                )
            all_embeddings.append(values)

    return all_embeddings


async def ingest_document(
    db: AsyncSession,
    document: Document,
    file_path: Path,
) -> tuple[Document, int]:
    """Extract PDF text, chunk it, generate embeddings, and store DocumentChunks."""
    doc_id = document.id
    org_id = document.org_id
    extracted_page_count = 0

    try:
        page_count, pages = await asyncio.to_thread(extract_pages_from_pdf, file_path)
        extracted_page_count = page_count
        document.page_count = page_count
        await db.flush()

        chunks = split_text_into_chunks(pages)
        if not chunks:
            raise ValueError("No extractable text found in the uploaded PDF.")

        embeddings = await asyncio.to_thread(
            generate_embeddings, [chunk.content for chunk in chunks]
        )

        chunk_records = [
            DocumentChunk(
                document_id=doc_id,
                org_id=org_id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
                token_count=chunk.token_count,
                embedding=embedding,
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        db.add_all(chunk_records)

        document.status = "indexed"
        document.error_message = None
        await db.commit()
        await db.refresh(document)
        return document, len(chunk_records)

    except Exception as exc:
        logger.exception("Document ingestion failed for document_id=%s", doc_id)
        await db.rollback()
        result = await db.execute(select(Document).where(Document.id == doc_id))
        failed_doc = result.scalar_one()
        if extracted_page_count > 0:
            failed_doc.page_count = extracted_page_count
        failed_doc.status = "failed"
        failed_doc.error_message = str(exc)[:2000]
        await db.commit()
        await db.refresh(failed_doc)
        return failed_doc, 0
