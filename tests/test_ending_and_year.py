"""From a real call on 31 December: "up to 30 January 2026", 8 January instead of 1 January, and a cold "Goodbye"."""
from datetime import date

import pytest

from app import clock
from app.engine import handle_turn, precheck
from app.guardrails import friendly_ending, says_goodbye
from app.models import CallEvent
from app.prompts import build_system_prompt
from app.tool_checks import dates_promised
from tests.helpers import ScriptedLLM, text, tool

TODAY = date(2026, 12, 31)
FIRST = {"ptp_date": "2027-01-01", "amount": 8499}
WRONG = "Rahul, we can accept payment up to 30 January 2026. Would Friday, 8 January work for you?"


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def agent_said(db, call, words):
    call.history = list(call.history or []) + [{"role": "assistant", "content": words}]
    db.commit()


def promises(db):
    return [(e.payload["ptp_date"], e.payload["amount"]) for e in db.query(CallEvent).filter_by(type="PTP")]


# ---- the year ----
def test_the_prompt_names_the_year_of_every_day(verified_call):
    prompt = build_system_prompt(verified_call)
    assert "Latest day you may propose or accept: 30 January 2027" in prompt
    assert "Thursday, 31 December 2026" in prompt and "Friday, 1 January 2027" in prompt


# ---- the day that the customer named ----
@pytest.mark.parametrize("words, day", [
    ("I will pay on tomorrow, okay?", date(2027, 1, 1)),
    ("No, no, I will pay on January 1 itself, okay?", date(2027, 1, 1)),
    ("Yes, yes, I will pay on January 1, 2027.", date(2027, 1, 1)),
])
def test_okay_at_the_end_is_not_a_doubt(words, day):
    assert dates_promised(words, TODAY) == {day}


@pytest.mark.parametrize("words", ["Is Friday okay?", "Can I pay tomorrow, okay?", "Maybe tomorrow, okay?"])
def test_a_real_question_is_still_a_question(words):
    assert dates_promised(words, TODAY) == set()


def test_another_day_is_never_offered_when_the_named_day_is_allowed(db, verified_call):
    r = handle_turn(db, verified_call, "Yes, yes, I will pay on January 1, 2027.", ScriptedLLM(text(WRONG)))
    assert "₹8,499 on Friday, 1 January" in r.reply and "8 January" not in r.reply
    assert not promises(db)  # it still needs a yes
    r = handle_turn(db, verified_call, "Yes, correct", ScriptedLLM(text("Thank you.")))
    assert promises(db) == [("2027-01-01", 8499)]


def test_a_day_that_is_too_late_may_get_another_offer(db, verified_call):
    offer = "The latest possible day is 30 January. Would Friday, 29 January work?"
    r = handle_turn(db, verified_call, "I will pay on 15 March", ScriptedLLM(text(offer)))
    assert r.reply == offer


def test_yes_counts_when_the_customer_interrupts_the_question(db, verified_call):
    agent_said(db, verified_call, "Rahul, you will pay ₹8,499 on 1 January 2027. Is that [interrupted by customer]")
    r = handle_turn(db, verified_call, "Yes, book it. Confirm it.", ScriptedLLM(
        tool("log_promise_to_pay", FIRST),
        text("Thank you, Rahul. Please pay on 1 January 2027 via the Demo Finance app or website. Goodbye."),
    ))
    assert promises(db) == [("2027-01-01", 8499)]
    assert r.ended and r.disposition == "PTP_AGREED"
    assert r.reply == (
        "Thank you, Rahul. Please pay on 1 January 2027 via the Demo Finance app or website. Have a good day."
    )


# ---- the last words ----
@pytest.mark.parametrize("model, spoken", [
    ("Thank you, Rahul. Goodbye.", "Thank you, Rahul. Have a good day."),
    ("Thank you, Rahul. Goodbye!", "Thank you, Rahul. Have a good day."),
    ("A person will contact you. Thank you and goodbye.", "A person will contact you. Thank you. Have a good day."),
    ("Thank you Rahul, goodbye for now.", "Thank you Rahul. Have a good day."),
    ("Goodbye.", "Have a good day."),
    ("Thank you. Have a great day. Goodbye.", "Thank you. Have a great day."),
    ("Thank you, Rahul. Have a nice evening, bye!", "Thank you, Rahul. Have a nice evening!"),
    ("Thank you for your time, and take care.", "Thank you for your time, and take care."),
    ("Thank you, Rahul", "Thank you, Rahul. Have a good day."),
])
def test_the_last_words_are_friendly(model, spoken):
    assert friendly_ending(model) == spoken


def test_a_customer_in_trouble_hears_take_care(db, verified_call):
    r = handle_turn(db, verified_call, "I lost my job, I cannot pay", ScriptedLLM(
        tool("escalate_to_agent", {"reason": "HARDSHIP", "summary": "job loss"}),
        tool("mark_disposition", {"status": "HARDSHIP_ESCALATED"}),
        text("I am sorry to hear that. A human agent will contact you. Goodbye."),
    ))
    assert r.reply == "I am sorry to hear that. A human agent will contact you. Take care."


def test_have_a_good_day_also_ends_the_call(db, verified_call):
    assert says_goodbye("Thank you. Have a good day.") and not says_goodbye("Is Friday a good day?")
    verified_call.ptp_logged = True
    db.add(CallEvent(session_id=verified_call.id, type="PTP", payload=FIRST))
    db.commit()
    r = handle_turn(db, verified_call, "Okay thanks", ScriptedLLM(text("Thank you, Rahul. Have a good day.")))
    assert r.ended and r.disposition == "PTP_AGREED"


def test_a_wrong_number_hears_no_goodbye(db, call):
    assert precheck(db, call, "Wrong number") == "Sorry for the interruption. Have a good day."


def test_the_prompt_asks_for_the_friendly_words(db, verified_call):
    assert "goodbye" not in build_system_prompt(verified_call).lower().replace('never say "goodbye"', "")
