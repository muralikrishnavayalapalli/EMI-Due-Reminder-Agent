import hmac
import secrets
from datetime import date, timedelta
from typing import Callable, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func

from app import clock, config
from app.models import CallEvent, CallSession, Customer, utcnow
from app.security import hash_code, mask_name
from app.state_machine import ALLOWED_TOOLS, State, Tool, next_state
from app.tracing import request_id

# ---------- Argument schemas (also used to generate the LLM tool schemas) ----------
class VerifyArgs(BaseModel):
    verification_code: str = Field(
        pattern=r"^\d{4}$",
        description="Last 4 digits of PAN, or 4-digit birth year. Send as a string.",
    )
    @field_validator("verification_code", mode="before")
    @classmethod
    def _to_str(cls, v):
        return str(v).strip() if v is not None else v

class PTPArgs(BaseModel):
    ptp_date: date = Field(description="Promised payment date, ISO-8601 (YYYY-MM-DD)")
    amount: int = Field(gt=0, description="Promised amount in rupees")

class EscalateArgs(BaseModel):
    reason: Literal["DISPUTE", "HARDSHIP", "WAIVER_REQUEST", "OTHER"]
    summary: str = ""

class DispositionArgs(BaseModel):
    status: Literal[
        "PTP_AGREED",
        "ALREADY_PAID",
        "DISPUTED",
        "HARDSHIP_ESCALATED",
        "WRONG_PERSON",
        "NO_RESPONSE",
    ]
    notes: str = ""

# Statuses the LLM may use before the customer is verified.
# DO_NOT_CALL is missing on purpose: only the customer's own words can set it (engine.precheck).
PRE_AUTH_STATUSES = {"WRONG_PERSON", "NO_RESPONSE"}
NEEDS_ESCALATION = {"DISPUTED", "HARDSHIP_ESCALATED"}

# documentation description and Pydantic argument schema for each tool.
TOOL_SPECS: dict[Tool, tuple[str, type[BaseModel]]] = {
    Tool.VERIFY_CUSTOMER: (
        "Verify the customer's identity. Must succeed before discussing any account detail.",
        VerifyArgs,
    ),
    Tool.LOG_PTP: (
        "Propose the customer's promise to pay. It counts only after the customer confirms it. "
        "Call it again if the customer corrects the date or the amount.",
        PTPArgs,
    ),
    Tool.ESCALATE: (
        "Hand over to a human agent for disputes, hardship or discount requests.",
        EscalateArgs,
    ),
    Tool.MARK_DISPOSITION: (
        "Record the final outcome of the call. This ends the call.",
        DispositionArgs,
    ),
}
"""
The LLM is only allowed to call tools in the current state, and must provide valid arguments for the tool.
Input: It takes the current state of the call (e.g., State.GREETING, State.VERIFYING, or State.NEGOTIATING).
Output: It returns a list of dictionaries formatted specifically as OpenAI/Groq-compatible tool (function) declarations.
"""
def schemas_for_state(state: State) -> list[dict]:
    """Only the tools allowed in this state are ever shown to the LLM."""
    return [
        {
            "type": "function", # Specifies that this tool is a function call.
            "function": {
                "name": t.value, # The name of the tool (e.g., "verify_customer").
                "description": TOOL_SPECS[t][0], #  text description from TOOL_SPECS  in tools.py
                "parameters": TOOL_SPECS[t][1].model_json_schema(), # converts it into a standard JSON Schema so the LLM knows what arguments it is required to provide.
            },
        }
        for t in sorted(ALLOWED_TOOLS[state], key=lambda t: t.value)
        # ALLOWED_TOOLS Looks up the lookup table in state_machine.py to find the exact set of tool enums permitted in the current state
    ]

# ---------- Helpers ----------


def log_event(db, s: CallSession, type_: str, payload: dict) -> None:
    if current := request_id.get():
        payload = {**payload, "request_id": current}
    db.add(CallEvent(session_id=s.id, type=type_, payload=payload))


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(6).upper()}"

"""
gracefully wrap up a call session by updating its status, setting timestamps, and logging the final outcome."""
def end_call(db, s: CallSession, status: str, notes: str = "") -> None:
    s.state = next_state(State(s.state), "ended").value
    if not s.verified:
        s._hide_codes = True
    s.disposition = status   # final outcome, status, or categorization of a call
    s.ended_at = utcnow()
    if status == "DO_NOT_CALL":
        s.customer.do_not_call = True
    log_event(db, s, "DISPOSITION", {"status": status, "notes": notes})
    db.commit()


def result_so_far(db, s: CallSession) -> str | None:
    """The result of a verified call that ends now, or None if nothing was agreed or passed on."""
    if s.ptp_logged:
        return "PTP_AGREED"
    escalation = (
        db.query(CallEvent)
        .filter_by(session_id=s.id, type="ESCALATION")
        .order_by(CallEvent.id.desc())
        .first()
    )
    if not escalation:
        return None
    return {
        "DISPUTE": "DISPUTED", "HARDSHIP": "HARDSHIP_ESCALATED", "WAIVER_REQUEST": "HARDSHIP_ESCALATED",
    }.get(escalation.payload.get("reason"), "ESCALATED")


def is_locked(db, customer: Customer) -> bool:
    """True if this customer has too many failed identity checks, in any call."""
    since = utcnow() - timedelta(hours=config.LOCKOUT_HOURS)
    checks = (
        db.query(CallEvent)
        .join(CallSession, CallSession.id == CallEvent.session_id)
        .filter(
            CallSession.customer_id == customer.id,
            CallEvent.type == "VERIFY",
            CallEvent.created_at >= since,
        )
    )
    last_reset = (
        db.query(func.max(CallEvent.id))
        .join(CallSession, CallSession.id == CallEvent.session_id)
        .filter(CallSession.customer_id == customer.id, CallEvent.type == "LOCK_RESET")
        .scalar()
    ) or 0
    failures = sum(not c.payload["success"] for c in checks if c.id > last_reset)
    return failures >= config.LOCKOUT_FAILURES


# ---------- Handlers ----------
def _verify(db, s: CallSession, raw: dict) -> dict:
    # Implementation for verifying customer identity
    args = VerifyArgs.model_validate(raw)
    c = s.customer
    # PostgreSQL lets one check per customer run at a time, so parallel calls cannot pass the limit.
    db.query(Customer.id).filter_by(id=c.id).with_for_update().one()
    if is_locked(db, c):
        end_call(db, s, "FAILED_AUTH", "Locked after too many failed checks")
        return {"ok": True, "verified": False, "call_ended": True}
    s.verify_attempts += 1
    h = hash_code(args.verification_code, c.salt)
    ok = hmac.compare_digest(h, c.pan_last4_hash) or hmac.compare_digest(
        h, c.birth_year_hash
    )
    log_event(db, s, "VERIFY", {"success": ok, "attempt": s.verify_attempts})
    if ok:
        s.verified = True
        s._hide_codes = True  # finalize() removes the digits from the saved conversation
        s.state = next_state(State(s.state), "verified").value
        db.commit()
        return {"ok": True, "verified": True, "customer_name": mask_name(c.full_name)}

    if s.verify_attempts >= config.MAX_VERIFY_ATTEMPTS:
        end_call(db, s, "FAILED_AUTH", "Failed verification twice")
        return {"ok": True, "verified": False, "call_ended": True}

    db.commit()
    return {
        "ok": True,
        "verified": False,
        "attempts_left": config.MAX_VERIFY_ATTEMPTS - s.verify_attempts,
    }

def _ptp(db, s: CallSession, raw: dict) -> dict:
    """Check the limits and save a proposal. promises.confirm_promise() turns it into a promise."""
    if s.ptp_logged:
        return {
            "ok": False,
            "error": "A promise to pay is already confirmed in this call. For a change, escalate to a human agent.",
        }

    a = PTPArgs.model_validate(raw) #ensures ptp_date is a valid date (in YYYY-MM-DD format) and amount is a positive integer.
    c = s.customer #customer profile linked to the current call session
    today = clock.today()

    if a.ptp_date < today or a.ptp_date > today + timedelta(days=config.MAX_PTP_DAYS_AHEAD):
        return {"ok": False,
                "error": f"ptp_date must be between today and {config.MAX_PTP_DAYS_AHEAD} days ahead."
        }
    if a.amount > c.overdue_amount: #A customer cannot promise to pay more than their total overdue balance
        return {"ok": False, "error": "Amount is higher than the overdue amount."}

    min_amount = c.overdue_amount * (100 - config.MAX_WAIVER_PERCENT) / 100
    if a.amount < min_amount:
        return {
            "ok": False,
            "error": "Amount is below the allowed limit. Escalate to a human agent.",
            "must_escalate": True,
        }
    proposal = {"ptp_date": a.ptp_date.isoformat(), "amount": a.amount}
    log_event(db, s, "PTP_PROPOSED", proposal)
    db.commit()
    s._just_proposed = True  # finalize() makes sure that the reply reads it back
    return {
        "ok": True,
        "confirmed": False,
        **proposal,
        "next": "Read this date and amount back and ask if they are correct. "
                "The application records the promise when the customer says yes.",
    }

def _escalate(db, s: CallSession, raw: dict) -> dict:
    a = EscalateArgs.model_validate(raw)
    ticket = new_id("ESC")
    log_event(db, s, "ESCALATION", {"ticket_id": ticket, "reason": a.reason, "summary": a.summary})
    db.commit()
    return {"ok": True, "ticket_id": ticket}

def _disposition(db, s: CallSession, raw: dict) -> dict:
    a = DispositionArgs.model_validate(raw)
    if not s.verified and a.status not in PRE_AUTH_STATUSES:
        return {"ok": False, "error": f"Status {a.status} is not allowed before verification."}
    if a.status == "PTP_AGREED" and not s.ptp_logged:
        return {
            "ok": False,
            "error": "The customer has not confirmed a promise yet. Read the date and the amount "
                     "back and wait for a clear yes. If something is wrong, log the corrected promise.",
        }
    if a.status in NEEDS_ESCALATION:
        escalated = db.query(CallEvent).filter_by(session_id = s.id, type = "ESCALATION").count()
        if not escalated:
            return{
               "ok": False,
                "error": "Call escalate_to_agent first, tell the customer a human agent "
                         "will follow up, then end the call.", 
            } 

    end_call(db, s, a.status, f"[LLM-written] {a.notes}" if a.notes else "")
    return {"ok": True, "disposition_logged": a.status, "call_ended": True}

HANDLERS: dict[Tool, Callable[..., dict]] = {
    Tool.VERIFY_CUSTOMER: _verify,
    Tool.LOG_PTP: _ptp,
    Tool.ESCALATE: _escalate,
    Tool.MARK_DISPOSITION: _disposition,
}

def _refused(db, s: CallSession, name: str, result: dict) -> dict:
    log_event(db, s, "TOOL_REFUSED", {"tool": name, "reason": result["error"]})
    db.commit()
    return result


def execute_tool(db, s: CallSession, name: str, raw_args: dict) -> dict:
    try:
        tool = Tool(name)
    except ValueError:
        return _refused(db, s, name[:50], {"ok": False, "error": f"Unknown tool: {name[:50]}"})

    if s.state == State.ENDED.value or tool not in ALLOWED_TOOLS[State(s.state)]:
        log_event(db, s, "BLOCKED_TOOL", {"tool": name, "state": s.state})
        db.commit()
        return {"ok": False, "error": f"Tool {name} is not allowed in state {s.state}"}
    try:
        result = HANDLERS[tool](db, s, raw_args)
    except ValidationError as e:
        # Names and rules only: the values could contain what the customer said.
        fields = "; ".join(f"{'.'.join(map(str, p['loc']))}: {p['msg']}" for p in e.errors())
        result = {"ok": False, "error": f"Invalid arguments: {fields}"}
    return result if result["ok"] else _refused(db, s, name, result)
