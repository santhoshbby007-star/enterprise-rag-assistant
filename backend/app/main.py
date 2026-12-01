import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import engine, init_db
from app.redis_client import check_redis_health, close_redis
from app.routers.auth_router import router as auth_router
from app.routers.chat_router import router as chat_router
from app.routers.documents_router import router as documents_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize storage/database on startup and release connection pools on shutdown."""
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    try:
        await init_db()
    except Exception:
        logger.exception("Database initialization failed during startup.")
    yield
    await close_redis()
    await engine.dispose()


app = FastAPI(
    title="Enterprise Policy & Document RAG Assistant API",
    version="0.2.0",
    description=(
        "Multi-tenant enterprise RAG backend with JWT auth, pgvector PDF ingestion, "
        "hybrid retrieval, Redis query caching, and grounded Gemini SSE streaming."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(chat_router)


@app.get("/health", tags=["Health"])
async def health_check() -> JSONResponse:
    """Verify PostgreSQL (including pgvector extension) and Redis connectivity."""
    postgres_connected = False
    pgvector_enabled = False
    postgres_error: str | None = None

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            postgres_connected = True
            ext_result = await conn.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
            pgvector_enabled = ext_result.scalar_one_or_none() == "vector"
    except Exception as exc:
        postgres_error = str(exc)

    redis_connected = False
    redis_error: str | None = None
    try:
        redis_connected = await check_redis_health()
    except Exception as exc:
        redis_error = str(exc)

    healthy = postgres_connected and pgvector_enabled and redis_connected
    payload = {
        "status": "healthy" if healthy else "degraded",
        "postgres": {
            "connected": postgres_connected,
            "pgvector_enabled": pgvector_enabled,
            **({"error": postgres_error} if postgres_error else {}),
        },
        "redis": {
            "connected": redis_connected,
            **({"error": redis_error} if redis_error else {}),
        },
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
