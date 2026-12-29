"""What must be left behind after a call, so that somebody can explain it later."""
import logging

import pytest
from fastapi.testclient import TestClient
from groq import GroqError

from app import config
from app.db import get_db
from app.engine import handle_turn, start_call
from app.main import app
from app.models import CallEvent
from tests.helpers import FailingLLM, ScriptedLLM, text, tool


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def events(db, call):
    return [(e.type, e.payload) for e in db.query(CallEvent).filter_by(session_id=call.id).order_by(CallEvent.id)]


def only(db, call, type_):
    return [p for t, p in events(db, call) if t == type_]


def test_a_refused_amount_leaves_an_event(db, verified_call):
    llm = ScriptedLLM(tool("log_promise_to_pay", {"ptp_date": "2030-01-01", "amount": 5000}), text("Sorry."))
    handle_turn(db, verified_call, "I will pay 5000 on 2030-01-01", llm=llm)
    (refused,) = only(db, verified_call, "TOOL_REFUSED")
    assert refused["tool"] == "log_promise_to_pay" and "days ahead" in refused["reason"]


def test_silence_and_abuse_leave_events(db, call):
    handle_turn(db, call, "", llm=ScriptedLLM())
    handle_turn(db, call, "you idiot", llm=ScriptedLLM())
    assert [t for t, _ in events(db, call)] == ["SILENCE", "ABUSE_WARNING"]


def test_a_model_error_leaves_an_event_without_details(db, call):
    handle_turn(db, call, "hello", llm=FailingLLM(GroqError("secret detail")))
    (error,) = only(db, call, "MODEL_ERROR")
    assert error["error"] == "GroqError" and "secret detail" not in str(error)


def test_a_blocked_reply_keeps_the_text_but_no_code(db, call):
    handle_turn(db, call, "9999", llm=ScriptedLLM(text("You said 9999. This is about your loan.")))
    (blocked,) = only(db, call, "BLOCKED_REPLY")
    assert "about your loan" in blocked["text"] and "9999" not in blocked["text"]


def test_a_refused_new_call_leaves_a_log_line(db, customer, client, caplog):
    customer.do_not_call = True
    db.commit()
    with caplog.at_level(logging.WARNING, logger="emi_agent"):
        client.post("/calls", json={"account_id": customer.account_id})
    assert "call refused" in caplog.text and "do-not-call" in caplog.text
    assert customer.full_name not in caplog.text


def test_one_request_id_is_in_the_header_the_events_and_the_log(db, customer, client, caplog, monkeypatch):
    monkeypatch.setattr("app.main.handle_turn", lambda d, s, t: handle_turn(d, s, t, llm=FailingLLM(GroqError("x"))))
    session_id = client.post("/calls", json={"account_id": customer.account_id}).json()["session_id"]
    with caplog.at_level(logging.WARNING, logger="emi_agent"):
        response = client.post(f"/calls/{session_id}/turn", json={"text": "hello"})
    request_id = response.headers["X-Request-ID"]
    event = db.query(CallEvent).filter_by(type="MODEL_ERROR").one()
    assert len(request_id) == 12 and event.payload["request_id"] == request_id
    record = next(r for r in caplog.records if "LLM call failed" in r.message)
    assert record.request_id == request_id and session_id in record.getMessage()


def test_every_request_gets_its_own_id(client):
    ids = {client.get("/health", headers={"X-Request-ID": "from-outside"}).headers["X-Request-ID"] for _ in range(3)}
    assert len(ids) == 3 and "from-outside" not in ids


def test_the_code_is_hidden_after_verification(db, call):
    handle_turn(db, call, "My code is 1234", llm=ScriptedLLM(
        tool("verify_customer", {"verification_code": "1234"}), text("Thank you.")))
    assert call.verified is True
    assert "1234" not in str(call.history) and "[code]" in str(call.history)


def test_earlier_wrong_codes_are_hidden_too(db, call):
    handle_turn(db, call, "9999", llm=ScriptedLLM(
        tool("verify_customer", {"verification_code": "9999"}), text("Please try again.")))
    handle_turn(db, call, "1995", llm=ScriptedLLM(
        tool("verify_customer", {"verification_code": "1995"}), text("Thank you.")))
    assert "9999" not in str(call.history) and "1995" not in str(call.history)


def test_the_code_is_hidden_when_the_call_ends_without_success(db, call):
    for code in ("9999", "8888"):
        handle_turn(db, call, code, llm=ScriptedLLM(
            tool("verify_customer", {"verification_code": code}), text("Sorry.")))
    assert call.state == "ENDED"
    assert "9999" not in str(call.history) and "8888" not in str(call.history)


def test_metrics_do_not_praise_failed_calls(db, customer, client):
    def ended(disposition, verified=False, promise=False, escalated=False):
        call, _ = start_call(db, customer)
        call.disposition, call.verified, call.ptp_logged = disposition, verified, promise
        call.state = "ENDED" if disposition else "NEGOTIATING"
        if escalated:
            db.add(CallEvent(session_id=call.id, type="ESCALATION", payload={}))

    for _ in range(3):
        ended("FAILED_AUTH")
    ended("DO_NOT_CALL")
    ended("PTP_AGREED", verified=True, promise=True)
    ended("HARDSHIP_ESCALATED", verified=True, escalated=True)
    ended(None, verified=True, promise=True)  # confirmed, then the customer left
    db.commit()
    data = client.get("/metrics", headers={"X-API-Key": config.ADMIN_API_KEY}).json()
    assert data["total_calls"] == 7 and data["in_progress"] == 1 and data["verified_calls"] == 3
    assert data["promises"] == 2 and data["escalated_calls"] == 1
    assert data["promise_rate"] == pytest.approx(2 / 3, abs=0.001)
    assert data["escalation_rate"] == pytest.approx(1 / 3, abs=0.001)
    assert data["auth_failure_rate"] == 0.5
    assert "containment_rate" not in data


def test_promise_numbers_cannot_repeat(db, verified_call):
    from app.tools import new_id
    assert len({new_id("PTP") for _ in range(20000)}) == 20000
    assert new_id("ESC").startswith("ESC-")
