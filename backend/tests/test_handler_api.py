import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.models import Claim
from app.llm.client import FakeLLM
from app.main import create_app
from app.questions.llm import PROMPT_VERSION as QUESTION_PROMPT
from app.triage.llm import fake_classify_answer
from tests.conftest import CLAIMS_FILE
from tests.test_query import NO_FILTERS

CLAIM = "CLM-2026-000001"


def _all_triaged(client):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if len(client.get("/api/claims?status=triaged").json()) == 50:
            return
        time.sleep(0.05)
    raise AssertionError("not all claims triaged")


@pytest.fixture
def ready(client):
    client.post("/api/feed/play")
    _all_triaged(client)
    return client


def _suggested(client, claim_id=CLAIM):
    s = client.get(f"/api/claims/{claim_id}/assessment").json()["suggestion"]
    return s["cause_code"], s["liability"]


def test_confirm_marks_decided_and_audits(ready):
    cause, liability = _suggested(ready)
    r = ready.post(
        f"/api/claims/{CLAIM}/decision",
        json={"handler": "sam", "cause_code": cause, "liability": liability},
    )
    assert r.status_code == 201 and r.json()["agreed"] is True
    assert ready.get(f"/api/claims/{CLAIM}").status_code == 200
    statuses = {c["claim_id"]: c["status"] for c in ready.get("/api/claims").json()}
    assert statuses[CLAIM] == "decided"
    events = [e["event_type"] for e in ready.get(f"/api/claims/{CLAIM}/audit").json()]
    assert events == ["claim.received", "triage.completed", "decision.confirmed"]


def test_override_needs_a_reason(ready):
    body = {"handler": "sam", "cause_code": "SIDE_SWIPE", "liability": "SPLIT"}
    assert ready.post(f"/api/claims/{CLAIM}/decision", json=body).status_code == 422
    body["reason"] = "too short"
    assert ready.post(f"/api/claims/{CLAIM}/decision", json=body).status_code == 422
    body["reason"] = "Photos show side damage, not rear."
    r = ready.post(f"/api/claims/{CLAIM}/decision", json=body)
    assert r.status_code == 201 and r.json()["agreed"] is False
    audit = ready.get(f"/api/claims/{CLAIM}/audit").json()
    assert audit[-1]["event_type"] == "decision.overridden"
    assert audit[-1]["actor"] == "sam"
    assert audit[-1]["details"]["reason"] == body["reason"]


def test_deciding_again_keeps_history_newest_first(ready):
    cause, liability = _suggested(ready)
    ok = {"handler": "a", "cause_code": cause, "liability": liability}
    ready.post(f"/api/claims/{CLAIM}/decision", json=ok)
    ready.post(
        f"/api/claims/{CLAIM}/decision",
        json={
            **ok,
            "handler": "b",
            "liability": "SPLIT" if liability != "SPLIT" else "FAULT",
            "reason": "Second look at the photos.",
        },
    )
    history = ready.get(f"/api/claims/{CLAIM}/decisions").json()
    assert [d["handler"] for d in history] == ["b", "a"]


def test_cannot_decide_untriaged_or_unknown(ready, records):
    record = records[0] | {"claim_id": "CLM-NEW"}
    ready.app.state.repo.add(Claim.model_validate(record))  # stored, never triaged
    body = {"handler": "sam", "cause_code": "REAR_END", "liability": "NON_FAULT"}
    assert ready.post("/api/claims/CLM-NEW/decision", json=body).status_code == 409
    assert ready.post("/api/claims/NOPE/decision", json=body).status_code == 404
    assert ready.get("/api/claims/NOPE/audit").status_code == 404
    assert ready.get("/api/claims/NOPE/decisions").status_code == 404


def test_decision_is_pushed_over_websocket(ready):
    cause, liability = _suggested(ready)
    with ready.websocket_connect("/ws") as ws:
        ready.post(
            f"/api/claims/{CLAIM}/decision",
            json={"handler": "sam", "cause_code": cause, "liability": liability},
        )
        event = ws.receive_json()
    assert event["type"] == "claim.updated" and event["data"]["status"] == "decided"


def test_workload(ready):
    cause, liability = _suggested(ready)
    ready.post(
        f"/api/claims/{CLAIM}/decision",
        json={"handler": "a", "cause_code": cause, "liability": liability},
    )
    cause2, _ = _suggested(ready, "CLM-2026-000002")
    ready.post(
        "/api/claims/CLM-2026-000002/decision",
        json={
            "handler": "a",
            "cause_code": cause2,
            "liability": "FAULT",
            "reason": "Our driver failed to give way.",
        },
    )
    w = ready.get("/api/workload").json()
    assert w["total"] == 50
    assert w["by_status"] == {"decided": 2, "triaged": 48}
    assert sum(w["open_by_band"].values()) == 48
    assert w["decisions"] == 2 and w["agreement_rate"] == 0.5
    assert sum(h["received"] for h in w["per_hour"]) == 50
    assert sum(h["decided"] for h in w["per_hour"]) == 2
    assert w["ai"]["llm_calls"] == 50 and w["ai"]["failed_calls"] == 0
    assert w["ai"]["mode"] == "fake"  # the dashboard shows "no model cost" outside live mode


def _question_client(answer):
    def fake(prompt_version, facts):
        if prompt_version == QUESTION_PROMPT:
            return answer(facts["question"])
        return fake_classify_answer(prompt_version, facts)

    settings = Settings(database_path=":memory:", claims_file=str(CLAIMS_FILE), feed_speed=1e6)
    return TestClient(create_app(settings, llm=FakeLLM(fake)))


def _spec(**changes):
    base = {
        "interpretation": "Uncertain claims.",
        "unsupported": False,
        "unsupported_reason": None,
        "filters": {**NO_FILTERS, "uncertain": True},
        "group_by": "none",
        "metric": "count",
        "sort": "priority",
        "limit": 20,
    }
    return base | changes


def test_question_runs_the_spec_and_logs_the_call():
    with _question_client(lambda q: _spec()) as client:
        client.post("/api/feed/play")
        _all_triaged(client)
        r = client.post("/api/questions", json={"question": "Which claims are uncertain?"}).json()
        uncertain = [c for c in client.get("/api/claims").json() if c["uncertain"]]
        assert r["result"]["total_matching"] == len(uncertain)
        assert r["answer"].startswith(f"{len(uncertain)} claim")
        assert r["spec"]["interpretation"] == "Uncertain claims."
        purposes = [c["purpose"] for c in client.app.state.repo.llm_calls()]
        assert purposes.count("question") == 1


def test_unsupported_and_failed_questions():
    refuse = _spec(unsupported=True, unsupported_reason="this is read-only")
    with _question_client(lambda q: refuse if "approve" in q.lower() else None) as client:
        r = client.post("/api/questions", json={"question": "Approve all claims"}).json()
        assert r["result"] is None and "read-only" in r["answer"]
        r = client.post("/api/questions", json={"question": "something odd"}).json()
        assert r["spec"] is None and "could not interpret" in r["answer"]
        assert client.post("/api/questions", json={"question": ""}).status_code == 422
        assert client.post("/api/questions", json={"question": "x" * 501}).status_code == 422
