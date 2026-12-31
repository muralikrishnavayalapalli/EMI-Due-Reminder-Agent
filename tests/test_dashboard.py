"""The public totals. Nobody logs in, so nothing here may lead to one call."""
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import dashboard
from app.db import get_db
from app.main import app
from app.models import CallEvent, CallSession

NOW = datetime(2026, 12, 31, 11, 0, tzinfo=UTC)  # 4:30 pm in India


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(dashboard, "utcnow", lambda: NOW)
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def add(db, customer):
    def add_call(result, at=NOW, verified=True, **events):
        s = CallSession(
            customer_id=customer.id, disposition=result, verified=verified, started_at=at,
            state="ENDED" if result else "NEGOTIATING", history=[{"role": "user", "content": "my secret words"}],
        )
        db.add(s)
        db.flush()
        for kind, payload in events.items():
            db.add(CallEvent(session_id=s.id, type=kind, payload=payload, created_at=at))
        db.commit()
        return s
    return add_call


def test_an_empty_database_gives_zeros(client):
    data = client.get("/stats").json()
    assert (data["calls"], data["confirmed"], data["promises"], data["to_person"], data["open"]) == (0, 0, 0, 0, 0)
    assert len(data["columns"]) == 7 and data["payments"] == data["requests"] == []


def test_each_ended_call_counts_once(client, add):
    add("PTP_AGREED")
    for result in ("HARDSHIP_ESCALATED", "DISPUTED", "ESCALATED"):
        add(result)
    add("CUSTOMER_ENDED")
    add("FAILED_AUTH", verified=False)
    add(None)
    data = client.get("/stats").json()
    assert (data["calls"], data["confirmed"], data["promises"], data["to_person"]) == (6, 5, 1, 3)
    assert data["open"] == 1
    last = data["columns"][-1]
    assert (last["promise"], last["person"], last["stopped"]) == (1, 3, 2)
    assert sum(c["promise"] + c["person"] + c["stopped"] for c in data["columns"]) == data["calls"]


@pytest.mark.parametrize("period, columns", [("today", 6), ("week", 7), ("month", 4)])
def test_a_period_starts_at_midnight_in_india(client, add, period, columns):
    days = {"today": 1, "week": 7, "month": 28}[period]
    start = datetime(2026, 12, 30, 18, 30, tzinfo=UTC) - timedelta(days=days - 1)
    add("PTP_AGREED", at=start)
    add("PTP_AGREED", at=start - timedelta(seconds=1))
    data = client.get("/stats", params={"period": period}).json()
    assert data["calls"] == 1 and len(data["columns"]) == columns
    assert data["columns"][0]["promise"] == 1
    assert datetime.fromisoformat(data["columns"][0]["start"]) == start


def test_a_call_late_at_night_belongs_to_the_indian_day(client, add):
    add("CUSTOMER_ENDED", at=datetime(2026, 12, 29, 19, 0, tzinfo=UTC))  # 30 December, 0:30 am
    assert client.get("/stats").json()["columns"][5]["stopped"] == 1


def test_the_newest_promises_and_requests(client, add):
    for hour in range(8):
        add("PTP_AGREED", at=NOW - timedelta(hours=hour), PTP={"ptp_id": "PTP-SECRET", "ptp_date": "2027-01-05", "amount": 8000 + hour})
    add("HARDSHIP_ESCALATED", ESCALATION={"ticket_id": "ESC-1", "reason": "HARDSHIP", "summary": "lost my job"})
    data = client.get("/stats").json()
    assert [p["amount"] for p in data["payments"]] == [8000, 8001, 8002, 8003, 8004, 8005]
    assert data["payments"][0] == {"account_id": "ACC-88392", "amount": 8000, "ptp_date": "2027-01-05"}
    assert data["requests"] == [{"account_id": "ACC-88392", "result": "HARDSHIP_ESCALATED", "at": NOW.isoformat()}]


def test_nothing_leads_to_a_single_call(client, add):
    s = add("DISPUTED", ESCALATION={"ticket_id": "ESC-1", "reason": "DISPUTE", "summary": "private summary"})
    body = json.dumps(client.get("/stats").json())
    for secret in (s.id, "secret words", "ESC-1", "private summary", "Rahul"):
        assert secret not in body


def test_an_unknown_period_is_refused(client):
    assert client.get("/stats", params={"period": "year"}).status_code == 422
