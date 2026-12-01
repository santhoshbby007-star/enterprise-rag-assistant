from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+asyncpg://rag_user:rag_pass@localhost:5432/rag_db"
    REDIS_URL: str = "redis://localhost:6379/0"
    JWT_SECRET: str = "dev-super-secret-jwt-key-change-in-production-9f8e7d6c5b4a"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    GEMINI_API_KEY: str = "your_api_key_here"
    UPLOAD_DIR: str = "./uploads"
    CORS_ORIGINS: str = "http://localhost:5173"

    MAX_UPLOAD_SIZE_BYTES: int = 20 * 1024 * 1024  # 20 MB
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSIONS: int = 768
    GENERATION_MODEL: str = "gemini-3.8-flash"
    RAG_CACHE_TTL_SECONDS: int = 3600

    @property
    def upload_path(self) -> Path:
        """Resolve upload directory path relative to backend root when not absolute."""
        path = Path(self.UPLOAD_DIR)
        if path.is_absolute():
            return path
        return (BACKEND_DIR / path).resolve()

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a cleaned list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
