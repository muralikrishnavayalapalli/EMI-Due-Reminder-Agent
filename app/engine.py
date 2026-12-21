import logging
import json
import time
from dataclasses import dataclass
from datetime import date
from groq import GroqError
from sqlalchemy.orm import Session
from app import config
from app.guardrails import (
    DNC_RE, HOLD_RE, SAFE_GOODBYE, THIRD_PARTY_RE, clean_reply, fix_weekdays,
    is_abusive, sanitize_pre_auth_reply, tidy_reply,
)
from app.tool_checks import check_tool_request
from app.tools import end_call, execute_tool, log_event, schemas_for_state
from app.llm import chat
from app.models import CallEvent, CallSession, Customer
from app.prompts import build_system_prompt
from app.state_machine import State, next_state
from app.observability import record, span

logger = logging.getLogger("EMI_Agent")
FALLBACK_REPLY = "Sorry, I didn't catch that. Could you please repeat?"
HOLD_REPLY = "Of course, please take your time. I can wait here for up to two minutes. I'll stay on the line; just say 'I'm ready' whenever you're back."
HOLD_LIMIT_REPLY = "I'm sorry, I can only wait once during a call. Shall we continue now?"

@dataclass
class TurnResult:
    reply: str
    state: str
    ended: bool
    disposition: str | None
    hold_seconds: int = 0

def start_call(db: Session, customer: Customer, creation_request_id: str | None = None) -> tuple[CallSession, str]:
    opening = (
        "Hello, this is your EMI reminder service calling. "
        f"Am I speaking with {customer.full_name}?"
    )
    session = CallSession(
        customer_id=customer.id,
        state=State.GREETING.value,
        history=[{"role": "assistant", "content": opening}],
    )
    session.customer = customer
    db.add(session)
    db.flush()
    # Keep the retry key in the same transaction as the session. If the
    # response is lost, POST /calls can find and return this session.
    if creation_request_id:
        db.add(CallEvent(
            session_id=session.id,
            type="CREATE_REQ",
            payload={"creation_request_id": creation_request_id},
        ))
    db.commit()
    return session, opening

def precheck(db: Session, s: CallSession, user_text: str) -> str | None:
    """Return a canned reply if handled without the LLM; otherwise None."""
    text = (user_text or "").strip()
    if s.state == State.ENDED.value:
        return "This call has already ended."

    if not text:
        s.silence_count += 1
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
        if s.warnings_given >= 2:
            end_call(db, s, "TERMINATED_ABUSE", "Ended after repeated abusive language")
            return "I'm ending this call now. Thank you for your time."
        db.commit()
        return "I understand this is frustrating, but I'll need us to keep this respectful to continue."

    if not s.verified and THIRD_PARTY_RE.search(text):
        end_call(db, s, "WRONG_PERSON", "Someone other than the customer answered.")
        return SAFE_GOODBYE

    if HOLD_RE.search(text):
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
    history = list(s.history)[-20:]
    if history and history[-1].get("role") == "user" and history[-1].get("content") == user_text:
        return [system] + history
    return [system] + history + [{"role": "user", "content": user_text}]

def llm_round(db: Session, s: CallSession, messages: list[dict], llm=chat):
    round_started = time.perf_counter()
    schemas = schemas_for_state(State(s.state))
    provider_started = time.perf_counter()
    try:
        with span("agent.llm", {"stage": "llm", "message_count": len(messages), "schema_count": len(schemas)}):
            response = llm(messages, schemas)
        provider_ms = round((time.perf_counter() - provider_started) * 1000)
    except GroqError as exc:
        provider_ms = round((time.perf_counter() - provider_started) * 1000)
        logger.warning(
            "LATENCY llm_round session_id=%s state=%s message_count=%d tool_schema_count=%d provider_ms=%d error_type=%s",
            s.id, s.state, len(messages), len(schemas), provider_ms, type(exc).__name__,
        )
        return FALLBACK_REPLY, messages

    usage = getattr(response, "usage", None)
    msg = response.choices[0].message
    logger.info(
        "LATENCY llm_round session_id=%s state=%s message_count=%d tool_schema_count=%d provider_ms=%d finish_reason=%s tool_call_count=%d prompt_tokens=%s completion_tokens=%s",
        s.id, s.state, len(messages), len(schemas), provider_ms,
        getattr(response.choices[0], "finish_reason", None),
        len(getattr(msg, "tool_calls", None) or []),
        getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None),
    )
    msg = response.choices[0].message
    if getattr(response.choices[0], "finish_reason", None) == "length":
        logger.warning("LLM reply was cut off by max_tokens")
    if not msg.tool_calls:
        text = (msg.content or "").strip()
        if not text:
            logger.warning("LLM returned an empty reply")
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

    for tool_index, tc in enumerate(msg.tool_calls, start=1):
        tool_started = time.perf_counter()
        validation_started = time.perf_counter()
        try:
            args = json.loads(tc.function.arguments or "{}")
        except json.JSONDecodeError:
            args = {}
        problem = check_tool_request(tc.function.name, args, messages, date.today())
        validation_ms = round((time.perf_counter() - validation_started) * 1000)
        execute_ms = None
        blocked_commit_ms = 0
        if problem:
            log_event(db, s, "BLOCKED_TOOL", {
                "tool": tc.function.name, "state": s.state, "reason": problem,
            })
            commit_started = time.perf_counter()
            db.commit()
            blocked_commit_ms = round((time.perf_counter() - commit_started) * 1000)
            result = {"ok": False, "error": problem}
        else:
            execute_started = time.perf_counter()
            with span("agent.tool", {"stage": "tool", "tool_name": tc.function.name}):
                result = execute_tool(db, s, tc.function.name, args)
            execute_ms = round((time.perf_counter() - execute_started) * 1000)
        logger.info(
            "LATENCY tool session_id=%s state=%s round_tool_index=%d tool_name=%s arg_keys=%s validation_ms=%d execute_ms=%s blocked_commit_ms=%d total_ms=%d blocked=%s result_ok=%s",
            s.id, s.state, tool_index, tc.function.name, sorted(args.keys()), validation_ms,
            execute_ms, blocked_commit_ms, round((time.perf_counter() - tool_started) * 1000),
            bool(problem), result.get("ok", None),
        )
        messages.append({
            "role": "tool",
            "tool_call_id": tc.id,
            "content": json.dumps(result),
        })

    # Verification or another tool may have changed the session state.
    messages[0] = {"role": "system", "content": build_system_prompt(s)}
    return None, messages

def finalize(db: Session, s: CallSession, user_text: str, reply: str | None) -> TurnResult:
    hold_seconds = getattr(s, "_hold_seconds", 0)
    s._hold_seconds = 0

    reply = (reply or "").strip() or FALLBACK_REPLY
    reply = clean_reply(reply)
    reply = tidy_reply(reply)
    reply = fix_weekdays(reply, date.today())
    if not s.verified:
        reply = sanitize_pre_auth_reply(reply, call_ended=s.state == State.ENDED.value)
    if s.state == State.GREETING.value:
        s.state = next_state(State.GREETING, "turn_done").value
    history = list(s.history)
    # handle_turn persists the customer turn before tool handlers can commit
    # state/events. Keep a fallback for direct finalize() callers/tests.
    if not history or history[-1].get("role") != "user" or history[-1].get("content") != (user_text.strip() or "(silence)"):
        history.append({"role": "user", "content": user_text.strip() or "(silence)"})
    history.append({"role": "assistant", "content": reply})
    s.history = history[-40:]
    commit_started = time.perf_counter()
    db.commit()
    logger.info(
        "LATENCY final_db_commit session_id=%s commit_ms=%d state=%s history_items=%d",
        s.id, round((time.perf_counter() - commit_started) * 1000), s.state, len(s.history),
    )
    return TurnResult(
        reply=reply,
        state=s.state,
        ended=s.state == State.ENDED.value,
        disposition=s.disposition,
        hold_seconds=hold_seconds,
    )


def handle_turn(db: Session, s: CallSession, user_text: str, llm=chat) -> TurnResult:
    turn_started = time.perf_counter()
    user_text = (user_text or "").strip()
    # Save the customer turn before precheck or tool handlers can commit a
    # state/event. This closes the crash window where a persisted event lacks
    # the customer turn that caused it.
    if s.state != State.ENDED.value:
        s.history = (list(s.history) + [{"role": "user", "content": user_text or "(silence)"}])[-40:]
        db.commit()
    precheck_started = time.perf_counter()
    reply = precheck(db, s, user_text)
    logger.info(
        "LATENCY handle_turn_start session_id=%s state=%s user_chars=%d precheck_ms=%d precheck_hit=%s max_tool_rounds=%d",
        s.id, s.state, len(user_text), round((time.perf_counter() - precheck_started) * 1000),
        reply is not None, config.MAX_TOOL_ROUNDS,
    )
    round_count = 0
    if reply is None:
        build_started = time.perf_counter()
        messages = build_messages(s, user_text)
        logger.info(
            "LATENCY build_messages session_id=%s message_count=%d build_ms=%d",
            s.id, len(messages), round((time.perf_counter() - build_started) * 1000),
        )
        for round_count in range(1, config.MAX_TOOL_ROUNDS + 1):
            round_started = time.perf_counter()
            reply, messages = llm_round(db, s, messages, llm)
            logger.info(
                "LATENCY turn_round session_id=%s round_index=%d round_ms=%d reply_ready=%s message_count=%d",
                s.id, round_count, round((time.perf_counter() - round_started) * 1000),
                reply is not None, len(messages),
            )
            if reply is not None:
                break
        # If every round ran tools, keep a recorded promise awaiting confirmation.
        if reply is None:
            if s.ptp_logged:
                reply = (
                    "I have recorded your payment promise. Please confirm the "
                    "recorded date and amount before I close the call."
                )
                logger.warning(
                    "PTP workflow reached MAX_TOOL_ROUNDS after recording; confirmation is still required "
                    "session_id=%s rounds=%d", s.id, round_count,
                )
            else:
                reply = FALLBACK_REPLY
                logger.warning(
                    "Tool rounds exhausted without a final assistant response "
                    "session_id=%s rounds=%d", s.id, round_count,
                )
    finalize_started = time.perf_counter()
    result = finalize(db, s, user_text, reply)
    logger.info(
        "LATENCY handle_turn_end session_id=%s total_ms=%d finalize_ms=%d llm_round_count=%d reply_chars=%d final_state=%s",
        s.id, round((time.perf_counter() - turn_started) * 1000),
        round((time.perf_counter() - finalize_started) * 1000), round_count,
        len(result.reply), result.state,
    )
    return result

