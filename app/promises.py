"""A promise to pay has two steps: it is proposed, and the customer confirms it.

PTP_PROPOSED  the customer named a day and an amount; the agent must read them back
PTP           the customer answered the read-back with a clear yes
"""
from datetime import date, timedelta

from app import clock, config
from app.models import CallEvent, CallSession
from app.tool_checks import (
    amounts_customer_agreed_to, amounts_in_text, dates_in_text, dates_promised, is_clear_yes,
)
from app.tools import execute_tool, log_event, new_id

INTERRUPTED = "[interrupted by customer]"


def lock_call(db, s: CallSession) -> None:
    """Read the call again and, on PostgreSQL, make other requests for the same call wait."""
    db.flush()
    db.refresh(s, with_for_update=True)


def open_proposal(db, s: CallSession) -> dict | None:
    """The newest proposal, while no promise is confirmed yet."""
    if s.ptp_logged:
        return None
    event = (
        db.query(CallEvent)
        .filter_by(session_id=s.id, type="PTP_PROPOSED")
        .order_by(CallEvent.id.desc())
        .first()
    )
    return event.payload if event else None


def confirmed_promise(db, s: CallSession) -> dict | None:
    if not s.ptp_logged:
        return None
    event = (
        db.query(CallEvent)
        .filter_by(session_id=s.id, type="PTP")
        .order_by(CallEvent.id.desc())
        .first()
    )
    return event.payload if event else None


def _spoken(promise: dict) -> str:
    day = date.fromisoformat(promise["ptp_date"])
    return f"₹{promise['amount']:,} on {day.strftime('%A')}, {day.day} {day.strftime('%B')}"


def recorded_text(promise: dict) -> str:
    return f"Your promise is recorded: {_spoken(promise)}. Thank you."


def contradicts(text: str, promise: dict) -> bool:
    """True if a reply names another day or another amount than the confirmed promise."""
    days, amounts = dates_in_text([text], clock.today()), amounts_in_text(text)
    return bool(
        (days and date.fromisoformat(promise["ptp_date"]) not in days)
        or (amounts and promise["amount"] not in amounts)
    )


def read_back(proposal: dict) -> str:
    return (
        f"That is {_spoken(proposal)}, "
        "through the lender's official app or website. Is that correct?"
    )


def reads_back(text: str, proposal: dict) -> bool:
    """True if this reply names exactly the proposed day and amount."""
    return (
        dates_in_text([text], clock.today()) == {date.fromisoformat(proposal["ptp_date"])}
        and amounts_in_text(text) == {proposal["amount"]}
    )


def confirm_promise(db, s: CallSession, user_text: str) -> bool:
    """Record the promise if the customer clearly says yes to the read-back."""
    proposal = open_proposal(db, s)
    if not proposal or not is_clear_yes(user_text):
        return False
    last = s.history[-1] if s.history else {}
    if last.get("role") != "assistant" or not reads_back(last["content"], proposal):
        return False
    # "Yes, Saturday" or "Yes, 8000" is a correction, not a yes.
    days = dates_promised(user_text, clock.today())
    if days and date.fromisoformat(proposal["ptp_date"]) not in days:
        return False
    amounts = amounts_in_text(user_text)
    if amounts and proposal["amount"] not in amounts:
        return False
    s.ptp_logged = True
    promise = {"ptp_id": new_id("PTP"), "ptp_date": proposal["ptp_date"], "amount": proposal["amount"]}
    log_event(db, s, "PTP", promise)
    db.commit()
    return True


def answered_read_back(db, s: CallSession, messages: list[dict]) -> bool:
    """Record a new proposal at once if the customer has just said yes to exactly this day and amount.

    The agent sometimes reads the promise back before it saves the proposal. Asking again
    would be the same question twice.
    """
    last = s.history[-1] if s.history else {}
    heard = (last.get("content") or "").rstrip()
    if not heard.endswith(("?", INTERRUPTED)):  # "Is that" is enough, the day and the amount were heard
        return False
    said = next((m.get("content") or "" for m in reversed(messages) if m.get("role") == "user"), "")
    return confirm_promise(db, s, said)


def propose_named_day(db, s: CallSession, user_text: str, reply: str) -> bool:
    """Save the day that the customer named if the reply offers a different one.

    The model once took 1 January 2027 for a day that is too late and offered 8 January.
    """
    today = clock.today()
    named, offered = dates_promised(user_text, today), dates_in_text([reply], today)
    if len(named) != 1 or not offered or named & offered:
        return False
    day = named.pop()
    amounts = amounts_customer_agreed_to([*s.history, {"role": "user", "content": user_text}], s.customer.overdue_amount)
    if day > today + timedelta(days=config.MAX_PTP_DAYS_AHEAD) or not amounts or len(amounts) != 1:
        return False
    return execute_tool(db, s, "log_promise_to_pay", {"ptp_date": day.isoformat(), "amount": amounts.pop()})["ok"]
