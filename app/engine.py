import json
import logging
import re
from dataclasses import dataclass
from groq import GroqError
from sqlalchemy.orm import Session
from app import clock, config
from app.guardrails import (
    DNC_RE, friendly_ending, NO_LINKS_REPLY, NOTHING_RECORDED_REPLY, SAFE_GOODBYE, THIRD_PARTY_RE,
    clean_reply, fix_weekdays, is_abusive, leaks_debt_info, sanitize_pre_auth_reply, tidy_reply, unsafe_claim,
    says_goodbye, wants_hold, wants_to_hang_up,
)
from app.introduction import (
    DECLINED_REPLY, WRONG_PURPOSE_RE, asks_who_or_why, declines_check, introduction, opening_line,
)
from app.tool_checks import check_tool_request
from app.tools import end_call, execute_tool, log_event, result_so_far, schemas_for_state
from app.llm import chat
from app.models import CallEvent, CallSession, Customer
from app.promises import (
    answered_read_back, confirm_promise, confirmed_promise, contradicts, lock_call, open_proposal,
    propose_named_day, read_back, reads_back, recorded_text,
)
from app.prompts import build_system_prompt
from app.state_machine import State, next_state

logger = logging.getLogger("emi_agent")
CLOSING_REPLY = "Thank you for your time. Have a good day."
FALLBACK_REPLY = "Sorry, I didn't catch that. Could you please repeat?"
HOLD_REPLY = "Of course, please take your time. I can wait here for up to two minutes. I'll stay on the line; just say 'I'm ready' whenever you're back."
HOLD_LIMIT_REPLY = "I'm sorry, I can't wait again in this call. Shall we continue now?"
HANG_UP_REPLY = "Of course. Thank you for your time, and take care."

@dataclass
class TurnResult:
    reply: str
    state: str
    ended: bool
    disposition: str | None
    hold_seconds: int = 0

def start_call(db: Session, customer: Customer) -> tuple[CallSession, str]:
    opening = opening_line(customer.full_name)  # nobody is verified yet, so no hint at a loan
    session = CallSession(
        customer_id=customer.id,
        state=State.GREETING.value,
        history=[{"role": "assistant", "content": opening}],
    )
    session.customer = customer
    db.add(session)
    db.commit()
    return session, opening

def precheck(db: Session, s: CallSession, user_text: str) -> str | None:
    """Return a canned reply if handled without the LLM; otherwise None."""
    text = (user_text or "").strip()
    if s.state == State.ENDED.value:
        return "This call has already ended."

    if not text:
        s.silence_count += 1
        log_event(db, s, "SILENCE", {"n": s.silence_count})
        if s.silence_count >= 2:
            end_call(db, s, "NO_RESPONSE", "No response after re-prompt")
            return "I'm not able to hear you, so I'll end the call for now. Thank you, and take care."
        db.commit()
        return "Hello, are you still there?"
    s.silence_count = 0

    if DNC_RE.search(text):
        end_call(db, s, "DO_NOT_CALL", "Customer asked not to be called")
        return "Understood. We won't call you again. Thank you for your time, and take care."
    if is_abusive(text):
        s.warnings_given += 1
        log_event(db, s, "ABUSE_WARNING", {"n": s.warnings_given})
        if s.warnings_given >= 2:
            end_call(db, s, "TERMINATED_ABUSE", "Ended after repeated abusive language")
            return "I'm ending this call now. Thank you for your time."
        db.commit()
        return "I understand this is frustrating, but I'll need us to keep this respectful to continue."

    if not s.verified and THIRD_PARTY_RE.search(text):
        end_call(db, s, "WRONG_PERSON", "Someone other than the customer answered.")
        return SAFE_GOODBYE

    # A message with digits goes to the identity check, even if it also asks something.
    if not s.verified and not re.search(r"\d{4}", text):
        if declines_check(text) or wants_to_hang_up(text):
            end_call(db, s, "IDENTITY_DECLINED", "Customer did not want to share a secret detail")
            return DECLINED_REPLY
        if asks_who_or_why(text):
            earlier = db.query(CallEvent).filter_by(session_id=s.id, type="INTRODUCTION").count()
            answer = introduction(s, text, earlier)
            if answer is None:
                end_call(db, s, "IDENTITY_DECLINED", "Customer still had doubts about the call")
                return DECLINED_REPLY
            log_event(db, s, "INTRODUCTION", {"n": earlier + 1})
            db.commit()
            return answer

    # "Yes, that is correct. Bye" must first confirm the open promise.
    if s.verified and wants_to_hang_up(text) and (s.ptp_logged or not open_proposal(db, s)):
        end_call(db, s, result_so_far(db, s) or "CUSTOMER_ENDED", "Customer ended the call")
        return HANG_UP_REPLY

    if wants_hold(text):
        holds = db.query(CallEvent).filter_by(session_id=s.id, type="HOLD").count()
        if holds < config.MAX_HOLDS:
            log_event(db, s, "HOLD", {"seconds": config.HOLD_SECONDS, "n": holds + 1})
            db.commit()
            s._hold_seconds = config.HOLD_SECONDS
            return HOLD_REPLY
        return HOLD_LIMIT_REPLY

    return None

def build_messages(s: CallSession, user_text: str) -> list[dict]:
    system = {"role": "system", "content": build_system_prompt(s)}
    return [system] + list(s.history)[-20:] + [{"role": "user", "content": user_text}]

def model_error(db: Session, s: CallSession, error: str, status: int | None = None) -> None:
    logger.warning("LLM call failed: call=%s error=%s status=%s", s.id, error, status)
    log_event(db, s, "MODEL_ERROR", {"error": error, "status": status})

def llm_round(db: Session, s: CallSession, messages: list[dict], llm=chat):
    try:
        response = llm(messages, schemas_for_state(State(s.state)))
    except GroqError as exc:
        # The error text can contain parts of the conversation, so only its kind is kept.
        model_error(db, s, type(exc).__name__, getattr(exc, "status_code", None))
        return FALLBACK_REPLY, messages
    if not response.choices:
        model_error(db, s, "no answer")
        return FALLBACK_REPLY, messages
    msg = response.choices[0].message
    if getattr(response.choices[0], "finish_reason", None) == "length":
        logger.warning("LLM reply was cut off by max_tokens: call=%s", s.id)
    if not msg.tool_calls:
        text = (msg.content or "").strip()
        if not text:
            model_error(db, s, "empty reply")
        return text, messages

    messages = messages + [{
        "role": "assistant",
        "content": msg.content or "",
        "tool_calls": [{
            "id": tc.id,
            "type": "function",
            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
        } for tc in msg.tool_calls],
    }]

    for tc in msg.tool_calls:
        try:
            args = json.loads(tc.function.arguments or "{}")
        except json.JSONDecodeError:
            args = {}
        if not isinstance(args, dict):  # valid JSON, but not an object: [] or null
            args = {}
        lock_call(db, s)
        problem = check_tool_request(
            tc.function.name, args, messages, clock.today(), s.customer.overdue_amount
        )
        if problem:
            log_event(db, s, "BLOCKED_TOOL", {
                "tool": tc.function.name, "state": s.state, "reason": problem,
            })
            db.commit()
            result = {"ok": False, "error": problem}
        else:
            result = execute_tool(db, s, tc.function.name, args)
            if getattr(s, "_just_proposed", False) and answered_read_back(db, s, messages):
                s._just_proposed = False
                result = {"ok": True, "confirmed": True, "next": "The promise is recorded. Do not ask again. "
                          "Call mark_disposition with PTP_AGREED, then thank the customer and wish them a good day."}
        messages.append({
            "role": "tool",
            "tool_call_id": tc.id,
            "content": json.dumps(result),
        })

    # Verification or another tool may have changed the session state.
    messages[0] = {"role": "system", "content": build_system_prompt(s)}
    return None, messages

def finalize(
    db: Session, s: CallSession, user_text: str, reply: str | None, was_ended: bool = False
) -> TurnResult:
    lock_call(db, s)
    hold_seconds = getattr(s, "_hold_seconds", 0)
    s._hold_seconds = 0

    reply = (reply or "").strip() or FALLBACK_REPLY
    reply = clean_reply(reply)
    reply = tidy_reply(reply)
    reply = fix_weekdays(reply, clock.today())
    problem = unsafe_claim(reply, promise_recorded=s.ptp_logged)
    if problem:
        log_event(db, s, "BLOCKED_REPLY", {"reason": problem, "text": reply[:200]})
    if s.state == State.NEGOTIATING.value and not s.ptp_logged and propose_named_day(db, s, user_text, reply):
        log_event(db, s, "BLOCKED_REPLY", {"reason": "another day than the customer named", "text": reply[:200]})
    proposal = open_proposal(db, s) if s.state == State.NEGOTIATING.value else None
    just_proposed, s._just_proposed = getattr(s, "_just_proposed", False), False
    if proposal and just_proposed and (problem or not reads_back(reply, proposal)):
        reply = read_back(proposal)  # the customer must hear exactly what will be saved
    elif proposal and problem == "false promise claim":
        reply = read_back(proposal)
    elif problem:
        if problem == "link or payment id":
            reply = NO_LINKS_REPLY
        else:
            reply = CLOSING_REPLY if s.state == State.ENDED.value else NOTHING_RECORDED_REPLY
    promise = confirmed_promise(db, s)
    if promise and contradicts(reply, promise):
        log_event(db, s, "BLOCKED_REPLY", {"reason": "wrong day or amount", "text": reply[:200]})
        reply = recorded_text(promise)
    if not s.verified and leaks_debt_info(reply):
        log_event(db, s, "BLOCKED_REPLY", {
            "reason": "debt information", "text": re.sub(r"\d{4,}", "[digits]", reply[:200]),
        })
        reply = sanitize_pre_auth_reply(reply, call_ended=s.state == State.ENDED.value)
    if s.state == State.NEGOTIATING.value and says_goodbye(reply) and (result := result_so_far(db, s)):
        # The model said goodbye but forgot to close the call. The customer would wait in silence.
        end_call(db, s, result, "Closed after the goodbye")
    if not s.verified and WRONG_PURPOSE_RE.search(reply):
        log_event(db, s, "BLOCKED_REPLY", {
            "reason": "wrong purpose", "text": re.sub(r"\d{4,}", "[digits]", reply[:200]),
        })
        reply = SAFE_GOODBYE if s.state == State.ENDED.value else introduction(s, user_text, earlier=0)
    if s.state == State.ENDED.value and not was_ended and s.disposition != "TERMINATED_ABUSE":
        in_trouble = s.disposition == "HARDSHIP_ESCALATED"
        reply = friendly_ending(reply, "Take care." if in_trouble else "Have a good day.")
    if s.state == State.GREETING.value:
        s.state = next_state(State.GREETING, "turn_done").value
    history = list(s.history) + [
        {"role": "user", "content": user_text.strip() or "(silence)"},
        {"role": "assistant", "content": reply},
    ]
    if getattr(s, "_hide_codes", False):
        # The identity check is over. Nothing needs the digits any more.
        s._hide_codes = False
        history = [
            {**m, "content": re.sub(r"\d{4,}", "[code]", m["content"])} if m["role"] == "user" else m
            for m in history
        ]
    s.history = history[-40:]
    db.commit()
    return TurnResult(
        reply=reply,
        state=s.state,
        ended=s.state == State.ENDED.value,
        disposition=s.disposition,
        hold_seconds=hold_seconds,
    )


def handle_turn(db: Session, s: CallSession, user_text: str, llm=chat) -> TurnResult:
    user_text = (user_text or "").strip()
    lock_call(db, s)
    was_ended = s.state == State.ENDED.value
    reply = precheck(db, s, user_text)
    if reply is None:
        confirm_promise(db, s, user_text)
        messages = build_messages(s, user_text)
        for _ in range(config.MAX_TOOL_ROUNDS):
            reply, messages = llm_round(db, s, messages, llm)
            if reply is not None:
                break
        # If every round ran tools (reply is None), finalize uses FALLBACK_REPLY.
    return finalize(db, s, user_text, reply, was_ended)
