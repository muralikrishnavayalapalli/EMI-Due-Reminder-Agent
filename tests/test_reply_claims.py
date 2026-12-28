"""The model may not invent a recorded promise, a link or a payment id."""
import pytest

from app.engine import handle_turn
from app.guardrails import NO_LINKS_REPLY, NOTHING_RECORDED_REPLY, SAFE_VERIFY_PROMPT, unsafe_claim
from app.models import CallEvent
from tests.helpers import ScriptedLLM, text


def blocked(db, call):
    return [e.payload["reason"] for e in db.query(CallEvent).filter_by(session_id=call.id, type="BLOCKED_REPLY")]


@pytest.mark.parametrize(
    "reply",
    [
        "Your promise is recorded for Friday.",
        "I've recorded Friday, 30 October.",
        "I have noted your payment of ₹8,499.",
        "Your payment has been scheduled for 30 October.",
    ],
)
def test_a_false_promise_claim_is_replaced(db, verified_call, reply):
    result = handle_turn(db, verified_call, "hello", llm=ScriptedLLM(text(reply)))
    assert result.reply == NOTHING_RECORDED_REPLY
    assert verified_call.history[-1]["content"] == NOTHING_RECORDED_REPLY
    assert blocked(db, verified_call) == ["false promise claim"]


@pytest.mark.parametrize(
    "reply",
    ["Pay at https://pay.example.com/123", "Please use www.pay-emi.in", "Send it to lender@upi"],
)
def test_an_invented_link_or_payment_id_is_replaced(db, verified_call, reply):
    result = handle_turn(db, verified_call, "How can I pay?", llm=ScriptedLLM(text(reply)))
    assert result.reply == NO_LINKS_REPLY
    assert blocked(db, verified_call) == ["link or payment id"]


def test_a_true_promise_claim_is_kept():
    assert unsafe_claim("Your promise is recorded for Friday.", promise_recorded=True) is None


@pytest.mark.parametrize(
    "reply",
    [
        "I have noted your concern.",
        "No promise is recorded yet.",
        "I have not recorded a promise.",
        "Would Friday, 30 October work for you?",
        "Please pay through the lender's official app or website.",
    ],
)
def test_normal_replies_are_kept(reply):
    assert unsafe_claim(reply, promise_recorded=False) is None


def test_an_unverified_person_still_gets_the_verification_question(db, call):
    result = handle_turn(db, call, "Yes", llm=ScriptedLLM(text("Pay at https://pay.example.com")))
    assert result.reply == SAFE_VERIFY_PROMPT
