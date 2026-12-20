import hmac
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.db import Base, engine, get_db
from app.engine import handle_turn, start_call
from app.models import CallEvent, CallSession, Customer
from app.voice import router as voice_router
from app.observability import TRACE_ID, new_trace_id, record
from app.observability_api import router as observability_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


logger = logging.getLogger(__name__)
app = FastAPI(title="EMI Due Reminder Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "X-Trace-ID"],
)


@app.middleware("http")
async def observability_request_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-ID", "").strip()
    if not trace_id or len(trace_id) > 64 or not trace_id.isalnum():
        trace_id = new_trace_id()
    token = TRACE_ID.set(trace_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        record("http.request", {"route": request.url.path, "method": request.method,
                                "status": response.status_code,
                                "duration_ms": round((time.perf_counter() - started) * 1000)})
        response.headers["X-Trace-ID"] = trace_id
        return response
    except Exception as exc:
        record("http.error", {"route": request.url.path, "method": request.method,
                              "status": 500, "duration_ms": round((time.perf_counter() - started) * 1000),
                              "error_type": type(exc).__name__})
        raise
    finally:
        TRACE_ID.reset(token)


@app.get("/health")
def health():
    return {"status": "ok"}


class StartCall(BaseModel):
    account_id: str
    creation_request_id: str | None = None


@app.post("/calls")
def create_call(body: StartCall, db: Session = Depends(get_db)):
    account_id = body.account_id.strip().upper()
    request_id = (body.creation_request_id or "").strip() or None

    # A browser workspace retries with the same key after a lost response.
    # The marker is stored as a session event, avoiding a new schema column.
    if request_id:
        marker = db.scalar(
            select(CallEvent).where(
                CallEvent.type == "CREATE_REQ",
                CallEvent.payload["creation_request_id"].as_string() == request_id,
            )
        )
        if marker:
            existing = db.get(CallSession, marker.session_id)
            if existing:
                customer = db.get(Customer, existing.customer_id)
                opening = existing.history[0]["content"] if existing.history else (
                    f"Hello, this is your EMI reminder service calling. Am I speaking with {customer.full_name}?"
                )
                return {"session_id": existing.id, "reply": opening, "state": existing.state, "reused": True}

    customer = db.scalar(select(Customer).where(Customer.account_id == account_id))
    if not customer:
        raise HTTPException(404, "Unknown Account")
    if customer.do_not_call:
        raise HTTPException(403, "Customer is on the do-not-call list")
    try:
        session, opening = start_call(db, customer, creation_request_id=request_id)
    except Exception as exc:
        record("call.create.error", {"stage": "create_call", "error_type": type(exc).__name__})
        logger.error("Call session creation failed (trace_id=%s, error_type=%s)",
                     TRACE_ID.get(), type(exc).__name__)
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not start the call session")
    return {"session_id": session.id, "reply": opening, "state": session.state, "reused": False}


class Turn(BaseModel):
    text: str = ""  # empty text = customer silence


@app.post("/calls/{session_id}/turn")
def turn(session_id: str, body: Turn, db: Session = Depends(get_db)):
    session = db.get(CallSession, session_id)
    if not session:
        raise HTTPException(404, "Unknown session")
    result = handle_turn(db, session, body.text)
    return {
        "reply": result.reply,
        "state": result.state,
        "ended": result.ended,
        "disposition": result.disposition,
        "hold_seconds": result.hold_seconds,
    }


def require_key(x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key, config.ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/metrics", dependencies=[Depends(require_key)])
def metrics(db: Session = Depends(get_db)):
    rows = db.execute(
        select(CallSession.disposition, func.count()).group_by(CallSession.disposition)
    ).all()
    counts = {(d or "IN_PROGRESS"): n for d, n in rows}
    total = sum(counts.values())
    done = total - counts.get("IN_PROGRESS", 0)

    def rate(key: str) -> float:
        return round(counts.get(key, 0) / done, 3) if done else 0.0

    escalated = counts.get("DISPUTED", 0) + counts.get("HARDSHIP_ESCALATED", 0)
    return {
        "total_calls": total,
        "completed_calls": done,
        "by_disposition": counts,
        "ptp_rate": rate("PTP_AGREED"),
        "auth_failure_rate": rate("FAILED_AUTH"),
        "containment_rate": round(1 - escalated / done, 3) if done else 0.0,
    }


@app.get("/dispositions", dependencies=[Depends(require_key)])
def dispositions(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(CallEvent).where(CallEvent.type == "DISPOSITION").order_by(CallEvent.id)
    ).all()
    return [
        {"session_id": e.session_id, **e.payload, "at": e.created_at.isoformat()} for e in rows
    ]


@app.get("/reconciliation", dependencies=[Depends(require_key)])
def reconciliation(db: Session = Depends(get_db)):
    """Read-only consistency report; does not repair sessions or rewrite event history."""
    sessions = db.scalars(select(CallSession)).all()
    events = db.scalars(select(CallEvent).order_by(CallEvent.id)).all()
    by_session = {}
    for event in events:
        by_session.setdefault(event.session_id, []).append(event)

    stale_active = []
    terminal_missing_fields = []
    session_event_mismatches = []
    disposition_event_issues = []
    now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)

    for session in sessions:
        sid = session.id
        session_events = by_session.get(sid, [])
        dispositions = [e for e in session_events if e.type == "DISPOSITION"]
        if session.state != "ENDED" and session.started_at:
            started = session.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=__import__("datetime").timezone.utc)
            age_hours = (now - started).total_seconds() / 3600
            if age_hours >= 24:
                stale_active.append({"session_id": sid, "state": session.state, "age_hours": round(age_hours, 1)})
        if session.state == "ENDED" and (not session.ended_at or not session.disposition):
            terminal_missing_fields.append({
                "session_id": sid, "missing_ended_at": session.ended_at is None,
                "missing_disposition": not session.disposition,
            })
        if session.disposition and (len(dispositions) != 1 or dispositions[0].payload.get("status") != session.disposition):
            session_event_mismatches.append({
                "session_id": sid, "session_disposition": session.disposition,
                "disposition_event_count": len(dispositions),
                "event_statuses": [e.payload.get("status") for e in dispositions],
            })
        if len(dispositions) > 1:
            statuses = [e.payload.get("status") for e in dispositions]
            disposition_event_issues.append({
                "session_id": sid, "issue": "duplicate_or_conflicting_disposition_events",
                "statuses": statuses,
            })
        if dispositions and session.state != "ENDED":
            session_event_mismatches.append({
                "session_id": sid, "session_state": session.state,
                "event_statuses": [e.payload.get("status") for e in dispositions],
            })

    return {
        "read_only": True,
        "stale_active_sessions": stale_active,
        "terminal_sessions_missing_fields": terminal_missing_fields,
        "session_event_mismatches": session_event_mismatches,
        "duplicate_or_conflicting_disposition_events": disposition_event_issues,
        "checked_sessions": len(sessions),
        "checked_events": len(events),
    }


app.include_router(voice_router)
app.include_router(observability_router)
