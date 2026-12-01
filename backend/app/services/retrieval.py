import asyncio
import re
import uuid
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Document, DocumentChunk
from app.services.ingestion import ConfigurationError

_WORD_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
    }
)


@dataclass(slots=True)
class RetrievedChunk:
    """Ranked chunk returned from hybrid vector + keyword retrieval."""

    document_id: uuid.UUID
    filename: str
    page_number: int
    chunk_index: int
    content: str
    similarity_score: float
    keyword_score: float
    combined_score: float

    def to_citation_dict(self, snippet_max_len: int = 320) -> dict[str, Any]:
        """Serialize chunk metadata into a citation payload."""
        collapsed = re.sub(r"\s+", " ", self.content).strip()
        if len(collapsed) > snippet_max_len:
            snippet = collapsed[: snippet_max_len - 3].rstrip() + "..."
        else:
            snippet = collapsed
        return {
            "document_id": str(self.document_id),
            "filename": self.filename,
            "page_number": self.page_number,
            "chunk_index": self.chunk_index,
            "similarity_score": round(self.similarity_score, 4),
            "snippet": snippet,
        }


def validate_gemini_api_key() -> str:
    """Validate that a real Gemini API key is configured."""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key or api_key == "your_api_key_here":
        raise ConfigurationError(
            "GEMINI_API_KEY is not configured. Set a valid Gemini API key in backend/.env."
        )
    return api_key


def embed_query(query: str) -> list[float]:
    """Generate a 768-dimensional retrieval embedding for a user query."""
    api_key = validate_gemini_api_key()
    client = genai.Client(api_key=api_key)
    response = client.models.embed_content(
        model=settings.EMBEDDING_MODEL,
        contents=query,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=settings.EMBEDDING_DIMENSIONS,
        ),
    )
    embeddings = response.embeddings or []
    if not embeddings or not embeddings[0].values:
        raise RuntimeError("Gemini failed to return a query embedding.")
    values = list(embeddings[0].values)
    if len(values) != settings.EMBEDDING_DIMENSIONS:
        raise RuntimeError(
            f"Unexpected query embedding dimension {len(values)}; "
            f"expected {settings.EMBEDDING_DIMENSIONS}."
        )
    return values


def _compute_term_overlap(query: str, content: str) -> float:
    """Compute fraction of meaningful query terms present in the chunk content."""
    terms = {
        term for term in _WORD_RE.findall(query.lower()) if term not in _STOPWORDS
    }
    if not terms:
        terms = set(_WORD_RE.findall(query.lower()))
    if not terms:
        return 0.0
    lowered_content = content.lower()
    hits = sum(1 for term in terms if term in lowered_content)
    return hits / len(terms)


async def retrieve_relevant_chunks(
    db: AsyncSession,
    org_id: uuid.UUID,
    query: str,
    document_ids: list[uuid.UUID] | None = None,
    candidate_limit: int = 15,
    top_k: int = 5,
    preferred_threshold: float = 0.35,
    min_threshold: float = 0.25,
) -> list[RetrievedChunk]:
    """Retrieve and re-rank top tenant-isolated chunks using cosine similarity + keyword boost."""
    if document_ids is not None and len(document_ids) == 0:
        return []

    query_vector = await asyncio.to_thread(embed_query, query)

    distance_expr = DocumentChunk.embedding.cosine_distance(query_vector)
    similarity_expr = (1.0 - distance_expr).label("similarity_score")
    ts_rank_expr = func.ts_rank_cd(
        func.to_tsvector("english", DocumentChunk.content),
        func.plainto_tsquery("english", query),
    ).label("ts_rank")

    stmt = (
        select(
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            similarity_expr,
            ts_rank_expr,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(
            DocumentChunk.org_id == org_id,
            Document.org_id == org_id,
            Document.status == "indexed",
        )
    )

    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    stmt = stmt.order_by(distance_expr.asc()).limit(candidate_limit)
    result = await db.execute(stmt)
    rows = result.all()

    strong: list[RetrievedChunk] = []
    borderline: list[RetrievedChunk] = []

    for row in rows:
        similarity = float(row.similarity_score or 0.0)
        if similarity < min_threshold:
            continue

        norm_ts = min(1.0, float(row.ts_rank or 0.0) * 2.0)
        overlap = _compute_term_overlap(query, row.content)
        keyword_score = 0.5 * norm_ts + 0.5 * overlap
        combined_score = 0.80 * similarity + 0.20 * keyword_score

        chunk = RetrievedChunk(
            document_id=row.document_id,
            filename=row.filename,
            page_number=int(row.page_number),
            chunk_index=int(row.chunk_index),
            content=row.content,
            similarity_score=similarity,
            keyword_score=keyword_score,
            combined_score=combined_score,
        )
        if similarity >= preferred_threshold:
            strong.append(chunk)
        else:
            borderline.append(chunk)

    strong.sort(key=lambda item: item.combined_score, reverse=True)
    borderline.sort(key=lambda item: item.combined_score, reverse=True)

    if len(strong) >= top_k:
        return strong[:top_k]
    return (strong + borderline)[:top_k]
