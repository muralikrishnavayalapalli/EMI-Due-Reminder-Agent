import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import get_db
from app.main import app\nfrom app.models import CallSession

KEY = {"X-API-Key": config.ADMIN_API_KEY}


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db  # use the test database
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_unknown_account_returns_404(client):
    assert client.post("/calls", json={"account_id": "NOPE"}).status_code == 404


def test_reports_require_the_api_key(client):
    assert client.get("/metrics").status_code == 401
    assert client.get("/dispositions").status_code == 401
    assert client.get("/metrics", headers={"X-API-Key": "wrong"}).status_code == 401


def test_account_id_is_case_insensitive(client):
    assert client.post("/calls", json={"account_id": "acc-88392"}).status_code == 200
    assert client.post("/calls", json={"account_id": "  Acc-88392 "}).status_code == 200


def test_call_creation_request_id_reuses_session(client):
    first = client.post("/calls", json={
        "account_id": "ACC-88392",
        "creation_request_id": "workspace-create-001",
    })
    retry = client.post("/calls", json={
        "account_id": "ACC-88392",
        "creation_request_id": "workspace-create-001",
    })
    fresh = client.post("/calls", json={
        "account_id": "ACC-88392",
        "creation_request_id": "workspace-create-002",
    })

    assert first.status_code == retry.status_code == fresh.status_code == 200
    assert first.json()["session_id"] == retry.json()["session_id"]
    assert retry.json()["reused"] is True
    assert fresh.json()["session_id"] != first.json()["session_id"]
    assert fresh.json()["reused"] is False
    assert client.get("/health").json() == {"status": "ok"}


def test_dnc_flow_metrics_and_blocking(client):
    r = client.post("/calls", json={"account_id": "ACC-88392"})
    assert r.status_code == 200
    sid = r.json()["session_id"]

    body = client.post(f"/calls/{sid}/turn", json={"text": "Please stop calling me"}).json()
    assert body["ended"] is True and body["disposition"] == "DO_NOT_CALL"

    m = client.get("/metrics", headers=KEY).json()
    assert m["total_calls"] == 1
    assert m["by_disposition"] == {"DO_NOT_CALL": 1}
    assert m["ptp_rate"] == 0.0 and m["containment_rate"] == 1.0

    d = client.get("/dispositions", headers=KEY).json()
    assert len(d) == 1 and d[0]["status"] == "DO_NOT_CALL"

    # the customer is now on the do-not-call list
    assert client.post("/calls", json={"account_id": "ACC-88392"}).status_code == 403


def test_reconciliation_report_is_key_protected_and_read_only(client, call):
    from app.models import CallEvent
    assert client.get("/reconciliation").status_code == 401
    before_state = call.state
    before_history = list(call.history)
    before_event_count = db_event_count = 0
    report = client.get("/reconciliation", headers=KEY)
    assert report.status_code == 200
    body = report.json()
    assert body["read_only"] is True
    assert "stale_active_sessions" in body
    assert "terminal_sessions_missing_fields" in body
    assert "session_event_mismatches" in body
    assert "duplicate_or_conflicting_disposition_events" in body
    assert call.state == before_state and call.history == before_history
