"""From a real call: a question was taken for "please wait", and a goodbye did not end the call."""
from datetime import date

import pytest

from app import clock, config
from app.engine import handle_turn
from app.guardrails import wants_hold, wants_to_hang_up
from app.models import CallEvent
from app.prompts import build_system_prompt
from tests.helpers import ScriptedLLM, text, tool

NO_MODEL = ScriptedLLM()  # fails if the model is asked


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 31))


# ---- waiting ----
@pytest.mark.parametrize("words", [
    "Let me think of it. So 12 days, what is the meant by 12 days overdue? What was the final date?",
    "Okay, yeah, first let me think of it. This overdue ends when? Could you tell me that?",
])
def test_a_question_is_answered_and_not_put_on_hold(words):
    assert not wants_hold(words)


@pytest.mark.parametrize("words", [
    "Could you wait for one minute?",
    "We are on the call. Could you wait for one minute? I will cross check it.",
    "That's why wait for just one or two minutes. I will check it in my mobile.",
])
def test_a_request_to_wait_is_still_noticed(words):
    assert wants_hold(words)


def test_the_customer_can_ask_for_a_moment_more_than_once(db, verified_call):
    for _ in range(config.MAX_HOLDS):
        assert handle_turn(db, verified_call, "wait a minute", NO_MODEL).hold_seconds > 0
    last = handle_turn(db, verified_call, "wait a minute", NO_MODEL)
    assert config.MAX_HOLDS >= 2 and last.hold_seconds == 0 and "can't wait again" in last.reply


# ---- a goodbye ends the call ----
@pytest.mark.parametrize("reason, disposition", [
    ("OTHER", "ESCALATED"), ("DISPUTE", "DISPUTED"),
    ("HARDSHIP", "HARDSHIP_ESCALATED"), ("WAIVER_REQUEST", "HARDSHIP_ESCALATED"),
])
def test_goodbye_after_passing_to_a_person_ends_the_call(db, verified_call, reason, disposition):
    r = handle_turn(db, verified_call, "I will talk to the human agent about it", ScriptedLLM(
        tool("escalate_to_agent", {"reason": reason}),
        text("I've escalated your request. A human agent will contact you shortly. Thank you and goodbye."),
    ))
    assert r.ended and r.disposition == disposition and verified_call.ended_at


def test_a_goodbye_after_a_promise_ends_the_call(db, verified_call):
    verified_call.ptp_logged = True
    db.commit()
    r = handle_turn(db, verified_call, "Okay thanks", ScriptedLLM(text("Thank you, Rahul. Goodbye.")))
    assert r.ended and r.disposition == "PTP_AGREED"


def test_the_model_alone_cannot_end_a_call_without_a_result(db, verified_call):
    r = handle_turn(db, verified_call, "Hmm", ScriptedLLM(text("Thank you. Goodbye.")))
    assert not r.ended


def test_a_person_was_offered_but_the_call_goes_on(db, verified_call):
    r = handle_turn(db, verified_call, "What about charges?", ScriptedLLM(
        tool("escalate_to_agent", {"reason": "OTHER"}),
        text("A human agent will tell you about charges. On which day can you pay?"),
    ))
    assert not r.ended


# ---- the customer hangs up ----
@pytest.mark.parametrize("words", ["Just cut the call", "Please end the call.", "Okay, bye", "I will hang up now", "Goodbye"])
def test_the_customer_can_end_the_call(db, verified_call, words):
    assert wants_to_hang_up(words)
    r = handle_turn(db, verified_call, words, NO_MODEL)
    assert r.ended and r.disposition == "CUSTOMER_ENDED"
    assert not db.query(CallEvent).filter_by(type="PTP").count()


@pytest.mark.parametrize("words", [
    "Don't cut the call", "Why did you cut the call?", "I will pay by Friday", "Please do not hang up", "Did you end the call?",
])
def test_other_sentences_do_not_end_the_call(words):
    assert not wants_to_hang_up(words)


def test_yes_and_bye_still_records_the_promise(db, verified_call):
    handle_turn(db, verified_call, "I will pay the full amount on Friday", ScriptedLLM(
        tool("log_promise_to_pay", {"ptp_date": "2027-01-01", "amount": 8499}),
        text("That is ₹8,499 on Friday, 1 January. Is that correct?"),
    ))
    r = handle_turn(db, verified_call, "Yes, that is correct. Bye", ScriptedLLM(text("Thank you, Rahul. Goodbye.")))
    assert verified_call.ptp_logged and r.ended and r.disposition == "PTP_AGREED"


# ---- facts ----
def test_the_prompt_holds_the_due_date_so_the_model_need_not_count(verified_call):
    prompt = build_system_prompt(verified_call)
    assert "due on 19 December" in prompt and "the original due date" not in prompt
