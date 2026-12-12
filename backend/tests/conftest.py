import asyncio
import copy
import json

import pytest
from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings
from app.db.connection import connect
from app.db.repository import ClaimRepository
from app.domain.models import Claim
from app.llm.client import FakeLLM
from app.main import create_app
from app.triage.graph import build_graph, run_triage
from app.triage.llm import fake_classify_answer

CLAIMS_FILE = PROJECT_ROOT / "data" / "enol_claims.json"


@pytest.fixture(scope="session")
def _records() -> list[dict]:
    return json.loads(CLAIMS_FILE.read_text())


@pytest.fixture
def records(_records) -> list[dict]:
    return copy.deepcopy(_records)


@pytest.fixture
def repo() -> ClaimRepository:
    return ClaimRepository(connect(":memory:"))


@pytest.fixture
def client():
    # Huge speed so the whole feed replays almost instantly once played.
    settings = Settings(database_path=":memory:", claims_file=str(CLAIMS_FILE), feed_speed=1e6)
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def triaged_repo(records) -> ClaimRepository:
    """All 50 sample claims stored and triaged with the fake LLM."""
    repo = ClaimRepository(connect(":memory:"))
    graph = build_graph(FakeLLM(fake_classify_answer))
    for record in records:
        claim = Claim.model_validate(record)
        repo.add(claim)
        repo.save_assessment(*asyncio.run(run_triage(graph, claim)))
    return repo
