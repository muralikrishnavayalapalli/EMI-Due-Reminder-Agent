"""One saved call, in the form that the website shows. Whoever has the call ID can read it."""
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CallEvent, CallSession

INTERRUPTED = "[interrupted by customer]"

# Only these events and these fields leave the server. The rest can hold notes,
# refused texts of the AI or technical details.
STEP_FIELDS: dict[str, tuple[str, ...]] = {
    "INTRODUCTION": (),
    "VERIFY": ("success",),
    "PTP_PROPOSED": ("ptp_date", "amount"),
    "PTP": ("ptp_date", "amount"),
    "ESCALATION": (),
    "DISPOSITION": ("status",),
    "SILENCE": (),
    "HOLD": ("seconds",),
    "ABUSE_WARNING": (),
    "BLOCKED_TOOL": (),
    "BLOCKED_REPLY": (),
    "SPEECH_ERROR": (),
    "MODEL_ERROR": (),
}


def _utc(value: datetime | None) -> str | None:
    """SQLite forgets the time zone. Everything is saved in UTC."""
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


def _line(message: dict, verified: bool) -> dict:
    text = message["content"]
    if message["role"] == "user":
        # A call that stopped during the identity check still has the digits.
        # After the check, a year like 2026 belongs to a date.
        secret = r"(?!\b20[2-3]\d\b)\d{4,}|\[code\]" if verified else r"\d{4,}|\[code\]"
        text = re.sub(secret, "••••", text)
        return {"speaker": "customer", "text": "" if text == "(silence)" else text, "interrupted": False}
    return {
        "speaker": "agent",
        "text": text.replace(INTERRUPTED, "").strip(),
        "interrupted": INTERRUPTED in text,
    }


def call_report(db: Session, session: CallSession) -> dict:
    events = db.scalars(
        select(CallEvent)
        .where(CallEvent.session_id == session.id, CallEvent.type.in_(STEP_FIELDS))
        .order_by(CallEvent.id)
    )
    return {
        "account_id": session.customer.account_id,
        "started_at": _utc(session.started_at),
        "ended_at": _utc(session.ended_at),
        "disposition": session.disposition,
        "lines": [_line(message, session.verified) for message in session.history],
        "steps": [
            {
                "type": event.type,
                "at": _utc(event.created_at),
                **{name: event.payload[name] for name in STEP_FIELDS[event.type] if name in event.payload},
            }
            for event in events
        ],
    }
