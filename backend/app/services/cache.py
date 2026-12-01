import hashlib
import json
import logging
import re
import uuid
from typing import Any

from app.config import settings
from app.redis_client import get_redis

logger = logging.getLogger(__name__)


def build_rag_cache_key(
    org_id: uuid.UUID,
    query: str,
    document_ids: list[uuid.UUID] | None = None,
) -> str:
    """Build a tenant-scoped Redis cache key from normalized query and sorted doc IDs."""
    normalized_query = re.sub(r"\s+", " ", query.strip().lower())
    sorted_doc_ids = (
        ",".join(sorted(str(doc_id) for doc_id in set(document_ids)))
        if document_ids
        else ""
    )
    payload = f"{normalized_query}||{sorted_doc_ids}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"rag:cache:{org_id}:{digest}"


async def get_cached_rag_response(
    org_id: uuid.UUID,
    query: str,
    document_ids: list[uuid.UUID] | None = None,
) -> dict[str, Any] | None:
    """Fetch a cached RAG answer and citations from Redis, returning None on miss or error."""
    key = build_rag_cache_key(org_id=org_id, query=query, document_ids=document_ids)
    try:
        raw = await get_redis().get(key)
        if not raw:
            return None
        parsed = json.loads(raw)
        if (
            isinstance(parsed, dict)
            and isinstance(parsed.get("answer"), str)
            and isinstance(parsed.get("citations"), list)
        ):
            return parsed
    except Exception:
        logger.warning("Failed to read RAG cache key=%s", key, exc_info=True)
    return None


async def set_cached_rag_response(
    org_id: uuid.UUID,
    query: str,
    answer: str,
    citations: list[dict[str, Any]],
    document_ids: list[uuid.UUID] | None = None,
    ttl_seconds: int = settings.RAG_CACHE_TTL_SECONDS,
) -> None:
    """Cache a grounded RAG response and citations in Redis with a TTL."""
    key = build_rag_cache_key(org_id=org_id, query=query, document_ids=document_ids)
    payload = json.dumps({"answer": answer, "citations": citations})
    try:
        await get_redis().setex(key, ttl_seconds, payload)
    except Exception:
        logger.warning("Failed to write RAG cache key=%s", key, exc_info=True)


async def invalidate_org_cache(org_id: uuid.UUID) -> int:
    """Delete all cached RAG answers for an organization when its documents change."""
    pattern = f"rag:cache:{org_id}:*"
    deleted = 0
    try:
        client = get_redis()
        batch: list[str] = []
        async for key in client.scan_iter(match=pattern, count=100):
            batch.append(key)
            if len(batch) >= 100:
                deleted += int(await client.delete(*batch))
                batch.clear()
        if batch:
            deleted += int(await client.delete(*batch))
    except Exception:
        logger.warning(
            "Failed to invalidate RAG cache for org_id=%s", org_id, exc_info=True
        )
    return deleted
