"""A promise counts only after the customer has confirmed the right day and the right amount."""
from datetime import date

import pytest

from app import clock
from app.engine import handle_turn
from app.models import CallEvent
from app.tool_checks import amounts_customer_agreed_to, dates_promised
from tests.helpers import ScriptedLLM, text, tool

TODAY = date(2026, 12, 29)  # a Tuesday
FRIDAY, SATURDAY = "2027-01-01", "2027-01-02"


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def save(day, amount=8499):
    return tool("log_promise_to_pay", {"ptp_date": day, "amount": amount})


def close():
    return tool("mark_disposition", {"status": "PTP_AGREED"})


def events(db, call, *types):
    rows = db.query(CallEvent).filter_by(session_id=call.id).order_by(CallEvent.id)
    return [(e.type, e.payload.get("ptp_date"), e.payload.get("amount")) for e in rows if e.type in types]


def promises(db, call):
    return events(db, call, "PTP_PROPOSED", "PTP")


def propose(db, call, words="I will pay on Friday", day=FRIDAY, amount=8499, reply="Thank you."):
    return handle_turn(db, call, words, llm=ScriptedLLM(save(day, amount), text(reply)))


def test_a_promise_is_only_proposed_at_first(db, verified_call):
    result = propose(db, verified_call)
    assert promises(db, verified_call) == [("PTP_PROPOSED", FRIDAY, 8499)]
    assert verified_call.ptp_logged is False
    # The model forgot to read it back, so code does it.
    assert "₹8,499 on Friday, 1 January" in result.reply and result.reply.endswith("Is that correct?")


def test_a_clear_yes_confirms_it_even_if_the_model_does_nothing(db, verified_call):
    propose(db, verified_call)
    handle_turn(db, verified_call, "Yes, correct", llm=ScriptedLLM(text("Thank you.")))
    assert promises(db, verified_call)[-1] == ("PTP", FRIDAY, 8499)
    assert verified_call.ptp_logged is True


def test_a_correction_replaces_the_proposal(db, verified_call):
    propose(db, verified_call)
    handle_turn(
        db, verified_call, "No, that is wrong. I will pay on Saturday",
        llm=ScriptedLLM(save(SATURDAY), text("Thank you.")),
    )
    handle_turn(db, verified_call, "Yes", llm=ScriptedLLM(close(), text("Goodbye.")))
    assert promises(db, verified_call) == [
        ("PTP_PROPOSED", FRIDAY, 8499), ("PTP_PROPOSED", SATURDAY, 8499), ("PTP", SATURDAY, 8499),
    ]
    assert verified_call.disposition == "PTP_AGREED"


def test_the_call_cannot_close_as_agreed_after_a_no(db, verified_call):
    propose(db, verified_call)
    handle_turn(
        db, verified_call, "No, that is wrong. I will pay on Saturday",
        llm=ScriptedLLM(close(), text("Which day is right?")),
    )
    assert verified_call.disposition is None
    assert [t for t, *_ in promises(db, verified_call)] == ["PTP_PROPOSED"]


@pytest.mark.parametrize("answer", ["Yes, but on Saturday", "Yes, Saturday", "Yes, 8000", "Okay?", "I am not sure"])
def test_a_yes_to_something_else_confirms_nothing(db, verified_call, answer):
    propose(db, verified_call)
    handle_turn(db, verified_call, answer, llm=ScriptedLLM(text("Let me check that.")))
    assert verified_call.ptp_logged is False


def test_a_yes_without_a_read_back_confirms_nothing(db, verified_call):
    propose(db, verified_call)
    handle_turn(db, verified_call, "Is the app safe?", llm=ScriptedLLM(text("Yes. Shall we go on?")))
    handle_turn(db, verified_call, "Yes", llm=ScriptedLLM(text("Which day was it?")))
    assert verified_call.ptp_logged is False


@pytest.mark.parametrize(
    ("words", "amount", "accepted"),
    [
        ("I will pay 8000 on Friday", 8499, False),
        ("I will pay 8000 on Friday", 8000, True),
        ("I will pay ₹8,000 on Friday", 8000, True),
        ("I will pay 8k on Friday", 8000, True),
        ("I will pay the full amount on Friday", 7650, False),
        ("I will pay the full amount on Friday", 8499, True),
        ("I will pay on Friday", 8000, False),
        ("I will pay on Friday", 8499, True),
        ("I can't pay the full amount, only 8000 on Friday", 8000, True),
        ("I can't pay the full amount, only 8000 on Friday", 8499, False),
    ],
)
def test_the_amount_must_be_the_customers_amount(db, verified_call, words, amount, accepted):
    handle_turn(db, verified_call, words, llm=ScriptedLLM(save(FRIDAY, amount), text("ok")))
    assert bool(promises(db, verified_call)) is accepted


def test_amounts_ignore_the_verification_code_and_dates():
    def said(*pairs):
        return [m for a, u in pairs for m in ({"role": "assistant", "content": a}, {"role": "user", "content": u})]

    code = ("Please share the last four digits of your PAN.", "1234")
    assert amounts_customer_agreed_to(said(code, ("When?", "On 1 January 2027")), 8499) == {8499}
    assert amounts_customer_agreed_to(said(code, ("Can you pay ₹8,000 on Friday?", "Yes")), 8499) == {8000}


@pytest.mark.parametrize(
    "words",
    ["My salary comes on Friday", "I will travel on Friday", "I already paid on Monday", "I have an exam on 5 January"],
)
def test_a_date_that_is_not_about_paying_is_ignored(words):
    assert dates_promised(words, TODAY) == set()


@pytest.mark.parametrize(
    ("words", "day"),
    [
        ("Friday", 1), ("Friday evening", 1), ("Friday works for me", 1), ("Let's do Friday", 1),
        ("My salary comes on Friday, I will pay then", 1),
        ("I will travel on Friday, but I will pay on Saturday", 2),
        ("Friday, 8 January", 8),
    ],
)
def test_the_payment_date_is_found(words, day):
    assert dates_promised(words, TODAY) == {date(2027, 1, day)}


def test_a_second_request_sees_what_the_first_one_saved(db, verified_call):
    """Two requests at once: the second one must not work with old data."""
    from sqlalchemy.orm import Session

    propose(db, verified_call)
    with Session(db.get_bind(), expire_on_commit=False) as other:
        same_call = other.get(type(verified_call), verified_call.id)
        assert same_call.ptp_logged is False
        handle_turn(db, verified_call, "Yes", llm=ScriptedLLM(text("Thank you.")))
        handle_turn(other, same_call, "Yes", llm=ScriptedLLM(text("Thank you.")))
        assert [t for t, *_ in promises(other, same_call)].count("PTP") == 1
        assert len(same_call.history) == 7  # opening, and three messages with answers
