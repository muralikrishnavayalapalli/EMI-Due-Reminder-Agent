"""Privacy of the opening line, and limits on guessing the verification code."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import get_db
from app.engine import handle_turn, start_call
from app.guardrails import leaks_debt_info
from app.main import app
from app.models import CallEvent
from tests.helpers import ScriptedLLM, text, tool


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def guess(db, call, code):
    llm = ScriptedLLM(tool("verify_customer", {"verification_code": code}), text("Thank you."))
    return handle_turn(db, call, code, llm=llm)


def fail_until_locked(db, customer):
    for n in range(config.LOCKOUT_FAILURES):
        call, _ = start_call(db, customer)
        guess(db, call, f"{n:04d}")


def test_the_opening_line_reveals_no_debt(db, customer):
    _, opening = start_call(db, customer)
    assert not leaks_debt_info(opening)
    assert customer.full_name in opening


def test_failures_are_added_up_across_calls(db, customer, client):
    fail_until_locked(db, customer)
    response = client.post("/calls", json={"account_id": customer.account_id})
    assert response.status_code == 429


def test_an_open_call_cannot_check_more_codes_after_the_lock(db, customer):
    open_call, _ = start_call(db, customer)
    fail_until_locked(db, customer)
    result = guess(db, open_call, "1234")  # the right code, but too late
    assert open_call.verified is False
    assert result.ended and result.disposition == "FAILED_AUTH"


def test_the_lock_ends_after_the_configured_time(db, customer, client):
    fail_until_locked(db, customer)
    for event in db.query(CallEvent).filter_by(type="VERIFY"):
        event.created_at -= timedelta(hours=config.LOCKOUT_HOURS, minutes=1)
    db.commit()
    assert client.post("/calls", json={"account_id": customer.account_id}).status_code == 200


def test_fewer_failures_do_not_lock(db, customer, client):
    for n in range(config.LOCKOUT_FAILURES - 1):
        call, _ = start_call(db, customer)
        guess(db, call, f"{n:04d}")
    assert client.post("/calls", json={"account_id": customer.account_id}).status_code == 200


def test_one_message_uses_only_one_attempt(db, call):
    wish = tool("verify_customer", {"verification_code": "9999"})
    handle_turn(db, call, "9999", llm=ScriptedLLM(wish, wish, text("Could you check the digits?")))
    assert call.verify_attempts == 1
    assert call.state != "ENDED"
