import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_path: str
    claims_file: str
    feed_speed: float

    @classmethod
    def from_env(cls) -> "Settings":
        data = PROJECT_ROOT / "data"
        return cls(
            database_path=os.getenv("DATABASE_PATH", str(data / "triage.db")),
            claims_file=os.getenv("CLAIMS_FILE", str(data / "enol_claims.json")),
            feed_speed=float(os.getenv("FEED_SPEED", "60")),
        )
