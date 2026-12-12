import time


def _wait_for_claims(client, n: int, timeout: float = 5) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        claims = client.get("/api/claims").json()
        if len(claims) >= n:
            return claims
        time.sleep(0.05)
    raise AssertionError(f"expected {n} claims, got {len(claims)}")


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_feed_starts_paused_and_empty(client):
    assert client.get("/api/claims").json() == []


def test_play_ingests_the_whole_feed(client):
    status = client.post("/api/feed/play").json()
    assert status["playing"] is True and status["total"] == 50
    claims = _wait_for_claims(client, 50)
    assert {c["claim_id"] for c in claims} == {f"CLM-2026-{i:06d}" for i in range(1, 51)}


def test_claim_detail_and_404(client):
    client.post("/api/feed/play")
    _wait_for_claims(client, 1)
    detail = client.get("/api/claims/CLM-2026-000001").json()
    assert detail["incident"]["location"] == "A47, Norwich"
    assert client.get("/api/claims/NOPE").status_code == 404


def test_status_filter_validated(client):
    assert client.get("/api/claims?status=decided").json() == []
    assert client.get("/api/claims?status=bogus").status_code == 422


def test_feed_status(client):
    assert client.get("/api/feed").json() == {
        "playing": False,
        "speed": 1e6,
        "sent": 0,
        "total": 50,
    }


def test_speed_must_be_positive(client):
    assert client.post("/api/feed/speed", json={"speed": 0}).status_code == 422
    assert client.post("/api/feed/speed", json={"speed": 120}).json()["speed"] == 120


def test_websocket_receives_received_then_updated(client):
    with client.websocket_connect("/ws") as ws:
        client.post("/api/feed/play")
        received, updated = ws.receive_json(), ws.receive_json()
    assert received["type"] == "claim.received"
    assert received["claim_id"] == "CLM-2026-000001"
    assert received["data"]["location"] == "A47, Norwich"
    assert updated["type"] == "claim.updated"
    assert updated["claim_id"] == "CLM-2026-000001"
    assert updated["data"]["status"] == "triaged"
    assert updated["data"]["priority_band"] == "P1"  # vulnerable customer


def _wait_all_triaged(client) -> list[dict]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        claims = client.get("/api/claims?status=triaged").json()
        if len(claims) == 50:
            return claims
        time.sleep(0.05)
    raise AssertionError("not all claims were triaged")


def test_every_claim_is_triaged_and_queue_is_priority_ordered(client):
    client.post("/api/feed/play")
    claims = _wait_all_triaged(client)
    keys = [(c["priority_band"], -c["priority_score"]) for c in claims]
    assert keys == sorted(keys)
    assert all(c["priority_band"] == "P1" for c in claims if c["vulnerable"])


def test_assessment_and_audit_are_stored(client):
    client.post("/api/feed/play")
    _wait_all_triaged(client)
    assessment = client.get("/api/claims/CLM-2026-000001/assessment").json()
    assert assessment["priority"]["band"] == "P1"
    assert assessment["suggestion"]["cause_code"] == "REAR_END"
    assert assessment["trace"][0].startswith("validate")
    events = client.app.state.repo.audit_events("CLM-2026-000001")
    assert [e["event_type"] for e in events] == ["claim.received", "triage.completed"]
    assert len(client.app.state.repo.llm_calls()) == 50
    assert client.get("/api/claims/NOPE/assessment").status_code == 404
