"""Totals of all calls for the public dashboard. No call ID, no transcript and no notes leave the server."""
from datetime import UTC, datetime, time, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import CallEvent, CallSession, Customer, utcnow

Period = Literal["today", "week", "month"]
# Number of columns and the length of one column.
COLUMNS: dict[str, tuple[int, timedelta]] = {
    "today": (6, timedelta(hours=4)),
    "week": (7, timedelta(days=1)),
    "month": (4, timedelta(days=7)),
}
TO_PERSON = {"HARDSHIP_ESCALATED", "DISPUTED", "ESCALATED"}
NEWEST = 6


def _aware(value: datetime) -> datetime:
    """SQLite forgets the time zone. Everything is saved in UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _kind(disposition: str) -> str:
    if disposition == "PTP_AGREED":
        return "promise"
    return "person" if disposition in TO_PERSON else "stopped"


def dashboard(db: Session, period: Period) -> dict:
    count, length = COLUMNS[period]
    now = utcnow()
    midnight = datetime.combine(clock.today(now), time(), tzinfo=clock.INDIA)
    start = midnight + timedelta(days=1) - count * length
    columns = [
        {"start": (start + i * length).isoformat(), "promise": 0, "person": 0, "stopped": 0} for i in range(count)
    ]

    since = start.astimezone(UTC)
    calls = db.execute(
        select(CallSession.started_at, CallSession.disposition, CallSession.verified)
        .where(CallSession.started_at >= since)
    ).all()
    ended = [call for call in calls if call.disposition]
    for call in ended:
        column = min((_aware(call.started_at) - start) // length, count - 1)
        columns[column][_kind(call.disposition)] += 1

    payments = db.execute(
        select(Customer.account_id, CallEvent.payload)
        .join(CallSession, CallSession.customer_id == Customer.id)
        .join(CallEvent, CallEvent.session_id == CallSession.id)
        .where(CallSession.started_at >= since, CallSession.disposition == "PTP_AGREED", CallEvent.type == "PTP")
        .order_by(CallSession.started_at.desc())
        .limit(NEWEST)
    ).all()
    requests = db.execute(
        select(Customer.account_id, CallSession.disposition, CallSession.started_at)
        .join(CallSession, CallSession.customer_id == Customer.id)
        .where(CallSession.started_at >= since, CallSession.disposition.in_(TO_PERSON))
        .order_by(CallSession.started_at.desc())
        .limit(NEWEST)
    ).all()

    return {
        "period": period,
        "calls": len(ended),
        "open": len(calls) - len(ended),
        "confirmed": sum(call.verified for call in ended),
        "promises": sum(column["promise"] for column in columns),
        "to_person": sum(column["person"] for column in columns),
        "columns": columns,
        "payments": [
            {"account_id": account_id, "amount": promise["amount"], "ptp_date": promise["ptp_date"]}
            for account_id, promise in payments
        ],
        "requests": [
            {"account_id": account_id, "result": result, "at": _aware(at).isoformat()}
            for account_id, result, at in requests
        ],
    }
