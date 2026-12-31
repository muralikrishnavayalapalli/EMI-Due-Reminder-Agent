from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.engine import handle_turn
from app.main import app
from app.tools import log_event
from tests.helpers import ScriptedLLM, text, tool


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_unknown_call_returns_404(client):
    assert client.get("/calls/nope").status_code == 404


def test_there_is_no_public_list_of_calls(client, call):
    assert client.get("/calls").status_code == 405


def test_open_call_shows_its_lines(client, call):
    body = client.get(f"/calls/{call.id}").json()
    assert body["account_id"] == "ACC-88392"
    assert body["disposition"] is None and body["ended_at"] is None
    assert body["lines"] == [{
        "speaker": "agent",
        "text": "Hello, this is Asha, an automated assistant from Demo Finance. Am I speaking with Rahul Sharma?",
        "interrupted": False,
    }]
    assert body["steps"] == []


def test_times_say_that_they_are_utc(client, db, call):
    handle_turn(db, call, "please stop calling me")
    body = client.get(f"/calls/{call.id}").json()
    for value in (body["started_at"], body["ended_at"], body["steps"][0]["at"]):
        assert datetime.fromisoformat(value).utcoffset() is not None


def test_steps_come_in_order_with_only_the_fields_a_visitor_needs(client, db, call):
    handle_turn(db, call, "yes", ScriptedLLM(text("What is your year of birth?")))
    handle_turn(db, call, "1995", ScriptedLLM(
        tool("verify_customer", {"verification_code": "1995"}), text("Thank you.")))
    log_event(db, call, "ESCALATION", {"ticket_id": "ESC-1", "reason": "hardship", "summary": "private notes"})
    log_event(db, call, "BLOCKED_REPLY", {"reason": "debt information", "text": "what the AI wanted to say"})
    log_event(db, call, "PTP", {"ptp_id": "PTP-1", "ptp_date": "2026-12-31", "amount": 8499, "request_id": "r1"})
    db.commit()
    assert [{k: v for k, v in step.items() if k != "at"} for step in client.get(f"/calls/{call.id}").json()["steps"]] == [
        {"type": "VERIFY", "success": True},
        {"type": "ESCALATION"},
        {"type": "BLOCKED_REPLY"},
        {"type": "PTP", "ptp_date": "2026-12-31", "amount": 8499},
    ]


def test_steps_of_another_call_stay_out(client, db, customer, call):
    from app.engine import start_call

    other, _ = start_call(db, customer)
    log_event(db, other, "HOLD", {"seconds": 120})
    db.commit()
    assert client.get(f"/calls/{call.id}").json()["steps"] == []


def test_secret_digits_are_hidden_even_if_the_check_never_finished(client, db, call):
    handle_turn(db, call, "my code is 4321", ScriptedLLM(text("Let me check.")))
    body = client.get(f"/calls/{call.id}")
    assert "4321" not in body.text
    assert body.json()["lines"][1]["text"] == "my code is ••••"


def test_an_interrupted_reply_is_marked_and_silence_is_empty(client, db, call):
    call.history = [
        {"role": "assistant", "content": "Hello, this is [interrupted by customer]"},
        {"role": "user", "content": "(silence)"},
        {"role": "user", "content": "it is [code]"},
    ]
    db.commit()
    assert client.get(f"/calls/{call.id}").json()["lines"] == [
        {"speaker": "agent", "text": "Hello, this is", "interrupted": True},
        {"speaker": "customer", "text": "", "interrupted": False},
        {"speaker": "customer", "text": "it is ••••", "interrupted": False},
    ]


def test_a_year_in_a_date_is_not_a_secret_after_the_check(client, db, verified_call):
    verified_call.history = [{"role": "user", "content": "It is [code]"},
                             {"role": "user", "content": "It was due in December 2026, and I was born in 1995"}]
    db.commit()
    texts = [line["text"] for line in client.get(f"/calls/{verified_call.id}").json()["lines"]]
    assert texts == ["It is ••••", "It was due in December 2026, and I was born in ••••"]
