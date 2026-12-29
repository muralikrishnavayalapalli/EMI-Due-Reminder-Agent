"""Do-not-call, holds, reply checks and broken model answers."""
from datetime import date
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app import clock, seed
from app.db import get_db
from app.engine import handle_turn, start_call
from app.guardrails import DNC_RE, is_abusive, leaks_debt_info, unsafe_claim, wants_hold
from app.main import app
from app.models import CallEvent, Customer
from app.prompts import build_system_prompt
from app.tools import is_locked
from tests.helpers import ScriptedLLM, text, tool


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 29))


# ---- do not call ----
@pytest.mark.parametrize(
    "words",
    ["Stop calling me", "Please do not call me again", "Don't call me", "never call me again",
     "remove my number", "Don't call this number", "mujhe call mat karo"],
)
def test_a_clear_wish_is_obeyed(words):
    assert DNC_RE.search(words)


@pytest.mark.parametrize(
    "words",
    ["Please don't call me at 9, call me at 6", "Don't call me before 6", "Don't call me a liar",
     "Don't call me today, I am at work", "Do not call my office"],
)
def test_other_wishes_do_not_block_the_customer(words):
    assert not DNC_RE.search(words)


def test_the_model_alone_cannot_block_a_customer(db, call):
    llm = ScriptedLLM(tool("mark_disposition", {"status": "DO_NOT_CALL"}), text("Could you share the digits?"))
    handle_turn(db, call, "Yes, speaking", llm=llm)
    assert call.customer.do_not_call is False and call.state != "ENDED"


def test_demo_reset_unblocks_and_unlocks(db, customer):
    call, _ = start_call(db, customer)
    customer.do_not_call = True
    for n in range(6):
        db.add(CallEvent(session_id=call.id, type="VERIFY", payload={"success": False, "attempt": n}))
    db.commit()
    seed.reset(db)
    fresh = db.query(Customer).filter_by(account_id="ACC-88392").one()
    assert fresh.do_not_call is False
    assert start_call(db, fresh)
    assert not is_locked(db, fresh)
    assert db.query(CallEvent).filter_by(type="VERIFY").count() == 6  # the history stays


# ---- replies ----
@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        ("No problem, your promise is recorded for Friday.", "false promise claim"),
        ("Not to worry, I have noted Friday.", "false promise claim"),
        ("You are all set for Friday.", "false promise claim"),
        ("Please pay at pay.example.com/123", "link or payment id"),
        ("Go to emi-pay.in today.", "link or payment id"),
        ("Pay to account 123456789012.", "link or payment id"),
        ("The IFSC is HDFC0001234.", "link or payment id"),
    ],
)
def test_unsafe_replies_are_found(reply, problem):
    assert unsafe_claim(reply, promise_recorded=False) == problem


@pytest.mark.parametrize(
    "reply",
    ["No promise is recorded yet.", "Nothing has been recorded.", "I have not recorded a promise for Friday.",
     "That is fine.Is Friday good?", "Thank you.Your amount is ₹8,499.", "Would Friday work for you?"],
)
def test_harmless_replies_are_kept(reply):
    assert unsafe_claim(reply, promise_recorded=False) is None


def test_a_wrong_day_after_a_confirmed_promise_is_replaced(db, verified_call):
    verified_call.ptp_logged = True
    db.add(CallEvent(session_id=verified_call.id, type="PTP",
                     payload={"ptp_id": "PTP-1", "ptp_date": "2027-01-01", "amount": 8499}))
    db.commit()
    result = handle_turn(db, verified_call, "thanks", llm=ScriptedLLM(text("Your promise is recorded for 5 March.")))
    assert "1 January" in result.reply and "₹8,499" in result.reply
    result = handle_turn(db, verified_call, "thanks", llm=ScriptedLLM(text("Your promise is recorded for 1 January.")))
    assert result.reply == "Your promise is recorded for 1 January."


# ---- hold and abuse ----
def test_a_promise_is_not_swallowed_by_the_hold_rule():
    assert not wants_hold("Let me see, I can pay on Friday")
    assert wants_hold("Let me check my PAN") and wants_hold("give me two minutes")


def test_criticism_of_the_app_is_not_abuse():
    assert not is_abusive("This app is useless")
    assert is_abusive("You are useless") and is_abusive("you useless idiot")


# ---- broken model answers ----
@pytest.mark.parametrize("raw", ["[]", "null", '"x"', "7", "{broken"])
def test_strange_tool_arguments_do_not_crash(db, verified_call, raw):
    strange = tool("log_promise_to_pay", {})
    strange.choices[0].message.tool_calls[0].function.arguments = raw
    result = handle_turn(db, verified_call, "I will pay on Friday", llm=ScriptedLLM(strange, text("Which day?")))
    assert result.reply == "Which day?"


def test_an_empty_model_answer_does_not_crash(db, verified_call):
    result = handle_turn(db, verified_call, "hello", llm=lambda *a: NS(choices=[]))
    assert "repeat" in result.reply


def test_a_key_with_special_letters_is_refused(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app, raise_server_exceptions=False)
        assert client.get("/metrics", headers={"X-API-Key": "é".encode()}).status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_the_prompt_before_verification_names_no_debt(call):
    first_line = build_system_prompt(call).splitlines()[0]
    assert not leaks_debt_info(first_line)
