"""From a real call: the customer named 5 January, the agent offered 8 January and then asked twice."""
from datetime import date

import pytest

from app import clock
from app.engine import handle_turn
from app.models import CallEvent
from app.prompts import build_system_prompt
from app.tool_checks import dates_promised
from tests.helpers import ScriptedLLM, text, tool

TODAY = date(2026, 12, 31)
FIFTH = {"ptp_date": "2027-01-05", "amount": 8499}
QUESTION = "Okay, Rahul, you plan to pay the full overdue amount of ₹8,499 on Tuesday, 5 January. Is that correct?"


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def agent_said(db, call, words):
    call.history = list(call.history or []) + [{"role": "assistant", "content": words}]
    db.commit()


def promises(db):
    return [e.payload for e in db.query(CallEvent).filter_by(type="PTP")]


# ---- "I think" with a day is a day ----
@pytest.mark.parametrize("words", [
    "I think I can able to pay on January 5th.",
    "I think I can pay on 5 January",
    "I guess I will pay on January 5th",
])
def test_i_think_with_a_day_is_an_offer(words):
    assert dates_promised(words, TODAY) == {date(2027, 1, 5)}


@pytest.mark.parametrize("words", [
    "I think so", "Maybe on January 5th", "I think maybe January 5th", "I might pay on January 5th",
    "I don't think I can pay on January 5th", "I think I can't pay on January 5th",
    "I think I can pay on January 5th, but I am not sure", "Can I pay on January 5th?",
    "I think my salary comes on January 5th", "I think I paid on January 5th",
    "I think I can pay on January 5th or January 9th",
])
def test_real_doubt_is_still_not_an_offer(words):
    assert dates_promised(words, TODAY) == set()


def test_the_named_day_is_read_back_and_nothing_is_recorded_yet(db, verified_call):
    r = handle_turn(db, verified_call, "I think I can able to pay on January 5th.", ScriptedLLM(
        tool("log_promise_to_pay", FIFTH), text("Would Friday, 8 January work?"),
    ))
    assert "₹8,499 on Tuesday, 5 January" in r.reply and "8 January" not in r.reply.replace("5 January", "")
    assert not promises(db)


# ---- one question is enough ----
def test_a_yes_to_the_exact_day_and_amount_is_not_asked_again(db, verified_call):
    agent_said(db, verified_call, QUESTION)
    r = handle_turn(db, verified_call, "Yes, I will pay on that day.", ScriptedLLM(
        tool("log_promise_to_pay", FIFTH),
        text("Thank you, Rahul. You can pay through the lender's official app or website. Goodbye."),
    ))
    assert [(p["ptp_date"], p["amount"]) for p in promises(db)] == [("2027-01-05", 8499)]
    assert "Is that correct" not in r.reply and r.ended and r.disposition == "PTP_AGREED"


@pytest.mark.parametrize("agent, answer", [
    ("Would Tuesday, 5 January work?", "Yes"),                       # no amount was heard
    ("Your EMI of ₹8,499 is overdue. On which day can you pay?", "Yes, on 5 January"),
    (QUESTION, "Yes, but only if my salary comes"),
    ("I can note ₹8,499 for Tuesday, 5 January.", "Okay"),           # not a question
])
def test_without_a_full_question_and_a_clear_yes_nothing_is_recorded(db, verified_call, agent, answer):
    agent_said(db, verified_call, agent)
    handle_turn(db, verified_call, answer, ScriptedLLM(
        tool("log_promise_to_pay", FIFTH), text("₹8,499 on Tuesday, 5 January. Is that correct?"),
    ))
    assert not promises(db)


def test_the_prompt_asks_about_the_day_the_customer_named(verified_call):
    prompt = build_system_prompt(verified_call)
    assert "never offer a different day" in prompt
