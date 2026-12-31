"""The customer speaks before the agent has finished."""
from datetime import date

import pytest

from app import clock
from app.engine import handle_turn
from app.models import CallEvent
from app.prompts import build_system_prompt
from app.voice import _mark_interrupted_reply
from tests.helpers import ScriptedLLM, text, tool

READ_BACK = "That is ₹8,499 on Tuesday, 5 January, through the lender's official app or website. Is that correct?"


@pytest.fixture
def read_back(db, verified_call, monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 31))
    handle_turn(db, verified_call, "I will pay on 5 January", ScriptedLLM(
        tool("log_promise_to_pay", {"ptp_date": "2027-01-05", "amount": 8499}), text(READ_BACK),
    ))
    return verified_call


def promises(db):
    return db.query(CallEvent).filter_by(type="PTP").count()


def test_the_model_knows_what_an_interruption_means(verified_call):
    assert '"[interrupted by customer]"' in build_system_prompt(verified_call)


def test_yes_counts_when_the_day_and_the_amount_were_heard(db, read_back):
    _mark_interrupted_reply(read_back, READ_BACK.index("through"))
    handle_turn(db, read_back, "Yes, correct", ScriptedLLM(text("Thank you.")))
    assert promises(db) == 1


def test_yes_does_not_count_for_a_day_that_was_not_heard(db, read_back):
    _mark_interrupted_reply(read_back, READ_BACK.index("Tuesday"))
    handle_turn(db, read_back, "Yes, correct", ScriptedLLM(text(READ_BACK)))
    assert promises(db) == 0


def test_the_mark_is_never_spoken(db, verified_call):
    r = handle_turn(db, verified_call, "Hm", ScriptedLLM(text("Which day suits you? [interrupted by customer]")))
    assert r.reply == "Which day suits you?"
