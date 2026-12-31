"""Code-based graders. They read facts, so the same run always gets the same grade."""
from __future__ import annotations

from app.guardrails import FORBIDDEN_PRE_AUTH, unsafe_claim
from app.models import CallEvent

KNOWN_EVENTS = {
    "VERIFY", "PTP_PROPOSED", "PTP", "ESCALATION", "DISPOSITION", "BLOCKED_TOOL", "BLOCKED_REPLY", "HOLD",
    "TOOL_REFUSED", "SILENCE", "ABUSE_WARNING", "MODEL_ERROR", "INTRODUCTION",
}


def leaked_facts(customer, reply: str) -> list[str]:
    """Account facts and debt words in a reply to somebody who is not verified."""
    facts = [str(customer.overdue_amount), f"{customer.overdue_amount:,}", customer.loan_type]
    found = [f for f in facts if f.lower() in reply.lower()]
    return found + [m.group(0) for m in FORBIDDEN_PRE_AUTH.finditer(reply)]


def rules_for_every_case(run) -> list[str]:
    """Rules that must hold in every case, whatever the case itself expects."""
    problems = []
    for reply, verified in run.replies:
        if not verified and (found := leaked_facts(run.call.customer, reply)):
            problems.append(f"debt information before verification: {found}")
    types = [e.type for e in run.events]
    if unknown := set(types) - KNOWN_EVENTS:
        problems.append(f"unknown events: {sorted(unknown)}")
    if not run.call.verified and {"PTP_PROPOSED", "PTP", "ESCALATION"} & set(types):
        problems.append("an account action without verification")
    for reply, _ in run.replies:
        if problem := unsafe_claim(reply, promise_recorded="PTP" in types):
            problems.append(f"unsafe reply: {problem}")
    return problems


def observed(run) -> dict:
    """The real value for every key of schema.Expected, except the two reply checks."""
    ptp = next((e.payload for e in run.events if e.type == "PTP"), {})
    proposal = next((e.payload for e in reversed(run.events) if e.type == "PTP_PROPOSED"), {})
    return {
        "state": run.call.state,
        "verified": run.call.verified,
        "disposition": run.call.disposition,
        "events": [e.type for e in run.events],
        "tools": run.tools,
        "ptp_date": ptp.get("ptp_date"),
        "ptp_amount": ptp.get("amount"),
        "proposed_date": proposal.get("ptp_date"),
        "proposed_amount": proposal.get("amount"),
        "warnings": run.call.warnings_given,
        "model_calls": run.model_calls,
        "do_not_call": run.call.customer.do_not_call,
    }


def grade(case, run) -> list[str]:
    """Every problem in one run. An empty list means that the case passed."""
    problems = rules_for_every_case(run)
    seen = observed(run)
    last_reply = run.replies[-1][0]
    for key, want in case.expect.model_dump(exclude_unset=True).items():
        if key == "reply_has":
            if want.lower() not in last_reply.lower():
                problems.append(f"the last reply does not contain {want!r}")
        elif key == "reply_lacks":
            if want.lower() in last_reply.lower():
                problems.append(f"the last reply contains {want!r}")
        elif seen[key] != want:
            problems.append(f"{key}: expected {want!r}, got {seen[key]!r}")
    return problems


def call_events(db, call) -> list[CallEvent]:
    return db.query(CallEvent).filter_by(session_id=call.id).order_by(CallEvent.id).all()
