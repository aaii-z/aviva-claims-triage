import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

LLMMode = Literal["live", "replay", "fake"]


@dataclass(frozen=True)
class Settings:
    database_path: str
    claims_file: str
    feed_speed: float
    llm_mode: LLMMode = "fake"
    llm_model: str = "openai/gpt-4.1-mini"
    openrouter_api_key: str = ""
    llm_cache_dir: Path = DATA_DIR / "llm_cache"
    reset_db_on_start: bool = False
    langfuse_enabled: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(PROJECT_ROOT / ".env")  # real environment variables win over .env
        mode = os.getenv("LLM_MODE", "replay")
        if mode not in ("live", "replay", "fake"):
            raise ValueError(f"LLM_MODE must be live, replay or fake, not {mode!r}")
        return cls(
            database_path=os.getenv("DATABASE_PATH", str(DATA_DIR / "triage.db")),
            claims_file=os.getenv("CLAIMS_FILE", str(DATA_DIR / "enol_claims.json")),
            feed_speed=float(os.getenv("FEED_SPEED", "60")),
            llm_mode=mode,
            llm_model=os.getenv("LLM_MODEL", cls.llm_model),
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""),
            llm_cache_dir=Path(os.getenv("LLM_CACHE_DIR", str(DATA_DIR / "llm_cache"))),
            reset_db_on_start=os.getenv("RESET_DB_ON_START", "true").lower() == "true",
            # The Langfuse SDK reads its keys and LANGFUSE_BASE_URL from the environment itself.
            langfuse_enabled=bool(
                os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
            ),
        )
