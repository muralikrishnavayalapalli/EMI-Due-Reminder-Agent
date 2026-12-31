"""The agent says who it is and why it calls, without private details."""
import pytest

from app import config
from app.engine import handle_turn
from app.guardrails import leaks_debt_info
from app.introduction import asks_who_or_why, check_company_name, declines_check
from app.models import CallEvent
from app.prompts import build_system_prompt
from tests.helpers import ScriptedLLM, text, tool

NO_MODEL = ScriptedLLM()  # fails if the model is asked


def events(db, call):
    return [e.type for e in db.query(CallEvent).filter_by(session_id=call.id).order_by(CallEvent.id)]


def test_the_first_sentence_names_the_agent_and_the_company(call):
    opening = call.history[0]["content"]
    assert opening == (
        f"Hello, this is {config.AGENT_NAME}, an automated assistant from {config.COMPANY_NAME}. "
        "Am I speaking with Rahul Sharma?"
    )
    assert not leaks_debt_info(opening)


@pytest.mark.parametrize("words", [
    "Could you tell me why you're calling?",
    "Yeah, first introduce yourself. Who are you?",
    "what the purpose you call me?",
    "Are you a scammer?",
    "Who the hell are you? Why do you want to check my identity?",
    "Why you need my PAN?",
    "Where do you get my number?",
    "Which company is this?",
    "What is this call about?",
    "Is this a fraud call?",
    "How can I trust you?",
])
def test_questions_about_the_caller_are_noticed(words):
    assert asks_who_or_why(words)


@pytest.mark.parametrize("words", [
    "Yes, speaking", "1995", "My year of birth is 1995", "I am the one who takes calls here",
    "It is one two three four", "Please repeat that",
])
def test_normal_answers_are_not_questions_about_the_caller(words):
    assert not asks_who_or_why(words)


@pytest.mark.parametrize("words", [
    "I won't share my PAN", "I don't want to give you my details", "I am not going to tell you",
    "Not interested", "Please end the call", "No, I will not share anything",
])
def test_a_clear_refusal_is_noticed(words):
    assert declines_check(words)


@pytest.mark.parametrize("words", ["I can't find my PAN", "Don't end the call", "No", "Yes, I will share it"])
def test_other_words_are_no_refusal(words):
    assert not declines_check(words)


def test_a_question_before_the_name_is_confirmed_asks_for_the_name_again(db, call):
    r = handle_turn(db, call, "Could you tell me why you're calling?", NO_MODEL)
    assert config.COMPANY_NAME in r.reply and "about your account" in r.reply
    assert r.reply.endswith("Am I speaking with Rahul Sharma?")
    assert not leaks_debt_info(r.reply)
    assert events(db, call) == ["INTRODUCTION"]


def test_doubts_get_better_answers_instead_of_the_same_question(db, call):
    replies = [handle_turn(db, call, words, NO_MODEL) for words in (
        "Why are you calling?", "Who are you?", "Are you a scammer?", "Tell me exactly who are you",
    )]
    assert len({r.reply for r in replies}) == 4
    assert "OTP" in replies[1].reply and "official app" in replies[1].reply
    assert "end the call" in replies[2].reply and not replies[2].ended
    assert replies[3].ended and replies[3].disposition == "IDENTITY_DECLINED"
    assert not any(leaks_debt_info(r.reply) for r in replies)
    assert call.customer.do_not_call is False


def test_the_first_doubt_about_fraud_gets_the_careful_answer_at_once(db, call):
    r = handle_turn(db, call, "Yes speaking, but is this a scam?", NO_MODEL)
    assert "never ask for an OTP" in r.reply and "year of birth" in r.reply


def test_where_the_number_comes_from_is_not_invented(db, call):
    r = handle_turn(db, call, "Where did you get my number?", NO_MODEL)
    assert "don't have that information" in r.reply


def test_a_refusal_ends_the_call_politely(db, call):
    handle_turn(db, call, "Yes, speaking", ScriptedLLM(text("What is your year of birth?")))
    r = handle_turn(db, call, "I won't share that", NO_MODEL)
    assert r.ended and r.disposition == "IDENTITY_DECLINED"
    assert "official app" in r.reply and not leaks_debt_info(r.reply)


def test_a_code_with_a_question_is_still_checked(db, call):
    llm = ScriptedLLM(tool("verify_customer", {"verification_code": "1995"}), text("Thank you, Rahul."))
    handle_turn(db, call, "It is 1995, but why are you calling?", llm)
    assert call.verified is True


def test_after_the_check_the_model_answers_questions(db, verified_call):
    r = handle_turn(db, verified_call, "Why are you calling?", ScriptedLLM(text("Your EMI is overdue.")))
    assert r.reply == "Your EMI is overdue."


def test_an_invented_reason_is_replaced(db, call):
    r = handle_turn(db, call, "Yes, tell me", ScriptedLLM(
        text("I'm an automated assistant calling for a security check. Please tell me your birth year.")))
    assert "security check" not in r.reply and config.COMPANY_NAME in r.reply
    assert "BLOCKED_REPLY" in events(db, call)


def test_the_prompt_knows_the_name_and_forbids_other_reasons(call, verified_call):
    prompt = build_system_prompt(call)
    assert config.AGENT_NAME in prompt and config.COMPANY_NAME in prompt
    assert "Never name any company" not in prompt


def test_a_company_name_that_reveals_a_debt_is_refused():
    check_company_name("Demo Finance")
    with pytest.raises(ValueError, match="COMPANY_NAME"):
        check_company_name("Quick Loans")
