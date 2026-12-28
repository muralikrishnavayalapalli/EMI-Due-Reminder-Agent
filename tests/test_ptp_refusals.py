"""A refusal, a doubt or a question must never become a promise to pay."""
from datetime import UTC, date, datetime, timedelta

import pytest

from app import clock
from app.engine import handle_turn
from app.models import CallEvent
from app.tool_checks import dates_customer_agreed_to
from tests.helpers import ScriptedLLM, text, tool

TODAY = date(2026, 10, 26)  # a Monday
FRIDAY = date(2026, 10, 30)
SATURDAY = date(2026, 10, 31)


def agreed(*customer, agent="When will you pay?"):
    messages = []
    for words in customer:
        messages += [{"role": "assistant", "content": agent}, {"role": "user", "content": words}]
    return dates_customer_agreed_to(messages, TODAY)


@pytest.mark.parametrize(
    "words",
    [
        "I cannot pay in 3 days",
        "I can't pay on Friday",
        "I can’t pay on Friday",
        "I won't pay on Friday",
        "not in 3 days",
        "Not on Friday, 30 October",
        "I cannot pay on Friday, Saturday or Sunday",
        "I will not be able to pay on 30 October",
        "Friday nahi",
        "I might pay in 3 days",
        "Maybe Friday",
        "I will pay on Friday, but I am not sure",
        "I will pay on Friday if my salary comes",
        "Can I pay on Friday?",
    ],
)
def test_no_date_is_agreed(words):
    assert agreed(words) == set()


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("I will pay on Friday", FRIDAY),
        ("Not Friday, Saturday is fine", SATURDAY),
        ("I can't pay on Friday but I can pay on Saturday", SATURDAY),
        ("I can't pay today. I will pay on Friday.", FRIDAY),
        ("I can pay on Friday, not Saturday", FRIDAY),
        ("No problem, I will pay on Friday", FRIDAY),
        ("No later than Friday", FRIDAY),
        ("I can't pay the full amount, but 8000 on Friday is okay", FRIDAY),
    ],
)
def test_the_date_that_was_really_promised_is_kept(words, expected):
    assert agreed(words) == {expected}


@pytest.mark.parametrize("later", ["Actually I can't pay", "No", "I am not sure"])
def test_a_later_refusal_cancels_an_earlier_date(later):
    assert agreed("I will pay on Friday", later) == set()


def test_a_message_about_something_else_keeps_the_date():
    assert agreed("I will pay on Friday", "the full amount") == {FRIDAY}
    assert agreed("I will pay on Friday", "I can't pay the full amount") == {FRIDAY}
    assert agreed("I will pay on Friday", "How much is it?") == {FRIDAY}


def test_a_yes_with_a_refusal_is_not_a_yes():
    assert agreed("okay I won't pay", agent="Would Friday, 30 October work?") == set()


def test_a_yes_with_another_date_uses_that_date():
    assert agreed("Okay, Saturday", agent="Would Friday, 30 October work?") == {SATURDAY}


def test_a_refusal_is_not_saved_even_if_the_model_asks(db, verified_call):
    in_3_days = (clock.today() + timedelta(days=3)).isoformat()
    llm = ScriptedLLM(
        tool("log_promise_to_pay", {"ptp_date": in_3_days, "amount": 8499}),
        text("Which day would work for you?"),
    )
    handle_turn(db, verified_call, "I cannot pay in 3 days", llm=llm)
    assert verified_call.ptp_logged is False
    types = [e.type for e in db.query(CallEvent).filter_by(session_id=verified_call.id)]
    assert types == ["BLOCKED_TOOL"]


def test_the_day_follows_india_and_not_the_server():
    late_evening_utc = datetime(2026, 10, 26, 20, 0, tzinfo=UTC)
    assert clock.today(late_evening_utc) == date(2026, 10, 27)
