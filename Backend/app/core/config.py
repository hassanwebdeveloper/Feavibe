from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Backend/ directory (two levels up from this file: app/core/config.py).
BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    # API configuration
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = True

    # Storage locations (auto-created on startup, no manual setup required).
    DATA_DIR: Path = DATA_DIR
    SQLITE_PATH: Path = DATA_DIR / "feavibe.db"
    QDRANT_PATH: Path = DATA_DIR / "qdrant"

    # Cursor SDK for business-feature discovery (local agent). When the key is
    # empty the app falls back to heuristic file-based feature detection.
    CURSOR_API_KEY: str = ""
    CURSOR_SDK_MODEL: str = "composer-2.5"
    CURSOR_SDK_TIMEOUT: float = 600.0
    # Seconds to wait for the local Node bridge to start (SDK default is 30s).
    CURSOR_BRIDGE_TIMEOUT: float = 120.0
    CURSOR_BRIDGE_RETRIES: int = 3
    # plan = read-only explore mode; agent = full agent (still guarded by read-only enforcement).
    CURSOR_AGENT_MODE: str = "plan"
    # Local SDK sandbox (Linux/macOS only in most setups). Off by default on Windows.
    CURSOR_SDK_SANDBOX: bool = False

    # Local embedding model used for semantic search (cached after first run).
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def sqlite_url(self) -> str:
        return f"sqlite:///{self.SQLITE_PATH.as_posix()}"

    @property
    def cursor_sdk_enabled(self) -> bool:
        return bool(self.CURSOR_API_KEY.strip())


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    settings.QDRANT_PATH.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
