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
    assert claims[0]["claim_id"] == "CLM-2026-000001"
    assert all(c["status"] == "new" for c in claims)


def test_claim_detail_and_404(client):
    client.post("/api/feed/play")
    _wait_for_claims(client, 1)
    detail = client.get("/api/claims/CLM-2026-000001").json()
    assert detail["incident"]["location"] == "A47, Norwich"
    assert client.get("/api/claims/NOPE").status_code == 404


def test_status_filter_validated(client):
    assert client.get("/api/claims?status=decided").json() == []
    assert client.get("/api/claims?status=bogus").status_code == 422


def test_speed_must_be_positive(client):
    assert client.post("/api/feed/speed", json={"speed": 0}).status_code == 422
    assert client.post("/api/feed/speed", json={"speed": 120}).json()["speed"] == 120


def test_websocket_receives_claim_received(client):
    with client.websocket_connect("/ws") as ws:
        client.post("/api/feed/play")
        event = ws.receive_json()
    assert event["type"] == "claim.received"
    assert event["claim_id"] == "CLM-2026-000001"
    assert event["data"]["location"] == "A47, Norwich"
