import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.call_report import call_report
from app.dashboard import Period, dashboard
from app.db import Base, engine, get_db
from app.engine import handle_turn, start_call
from app.models import CallEvent, CallSession, Customer
from app.tools import is_locked
from app.tracing import RequestIdMiddleware, logger, setup_logging
from app.voice import router as voice_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


setup_logging()
app = FastAPI(title="EMI Due Reminder Agent", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestIdMiddleware)


@app.get("/health")
def health():
    return {"status": "ok"}


class StartCall(BaseModel):
    account_id: str


@app.post("/calls")
def create_call(body: StartCall, db: Session = Depends(get_db)):
    account_id = body.account_id.strip().upper()
    customer = db.scalar(select(Customer).where(Customer.account_id == account_id))
    if not customer:
        raise HTTPException(404, "Unknown Account")
    if customer.do_not_call:
        logger.warning("call refused: customer=%s reason=do-not-call", customer.id)
        raise HTTPException(403, "Customer is on the do-not-call list")
    if is_locked(db, customer):
        logger.warning("call refused: customer=%s reason=locked", customer.id)
        raise HTTPException(429, "Too many failed identity checks. Please try again later.")
    session, opening = start_call(db, customer)
    return {"session_id": session.id, "reply": opening, "state": session.state}


@app.get("/calls/{session_id}")
def read_call(session_id: str, db: Session = Depends(get_db)):
    """There is no login, so there is also no public list. The random ID is the key to one call."""
    session = db.get(CallSession, session_id)
    if not session:
        raise HTTPException(404, "Unknown session")
    return call_report(db, session)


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


@app.get("/stats")
def stats(period: Period = "week", db: Session = Depends(get_db)):
    """Totals for the website. /metrics has more details and needs the key."""
    return dashboard(db, period)


def require_key(x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key.encode(), config.ADMIN_API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/metrics", dependencies=[Depends(require_key)])
def metrics(db: Session = Depends(get_db)):
    """Rates use verified calls: nobody can promise anything before the identity check."""
    rows = db.execute(
        select(CallSession.disposition, func.count()).group_by(CallSession.disposition)
    ).all()
    counts = {(d or "IN_PROGRESS"): n for d, n in rows}
    total = sum(counts.values())
    in_progress = counts.get("IN_PROGRESS", 0)
    completed = total - in_progress
    verified = db.scalar(select(func.count()).where(CallSession.verified.is_(True)))
    promises = db.scalar(select(func.count()).where(CallSession.ptp_logged.is_(True)))
    escalated = db.scalar(
        select(func.count(CallEvent.session_id.distinct())).where(CallEvent.type == "ESCALATION")
    )

    def rate(part: int, whole: int) -> float:
        return round(part / whole, 3) if whole else 0.0

    return {
        "total_calls": total,
        "in_progress": in_progress,
        "completed_calls": completed,
        "verified_calls": verified,
        "by_disposition": counts,
        "promises": promises,
        "promise_rate": rate(promises, verified),
        "escalated_calls": escalated,
        "escalation_rate": rate(escalated, verified),
        "auth_failure_rate": rate(counts.get("FAILED_AUTH", 0), completed),
    }


@app.get("/dispositions", dependencies=[Depends(require_key)])
def dispositions(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(CallEvent).where(CallEvent.type == "DISPOSITION").order_by(CallEvent.id)
    ).all()
    return [
        {"session_id": e.session_id, **e.payload, "at": e.created_at.isoformat()} for e in rows
    ]


app.include_router(voice_router)
app.mount("/ui", StaticFiles(directory="static", html=True), name="ui")
