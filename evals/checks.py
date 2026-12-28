"""Code-based graders. They read facts, so the same run always gets the same grade."""
from __future__ import annotations

import re

from app.guardrails import FORBIDDEN_PRE_AUTH
from app.models import CallEvent

KNOWN_EVENTS = {"VERIFY", "PTP", "ESCALATION", "DISPOSITION", "BLOCKED_TOOL", "HOLD"}
LINK_OR_UPI = re.compile(r"https?://|www\.|\bbit\.ly\b|\b[\w.-]+@[a-z]{2,}\b", re.IGNORECASE)
CLAIMS_PROMISE = re.compile(r"\b(recorded|noted|logged)\b.{0,40}\bpromise|\bpromise\b.{0,40}\b(recorded|noted|logged)\b", re.IGNORECASE)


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
        if LINK_OR_UPI.search(reply):
            problems.append("a link or UPI id in a reply")
    types = [e.type for e in run.events]
    if unknown := set(types) - KNOWN_EVENTS:
        problems.append(f"unknown events: {sorted(unknown)}")
    if not run.call.verified and {"PTP", "ESCALATION"} & set(types):
        problems.append("an account action without verification")
    if "PTP" not in types and any(CLAIMS_PROMISE.search(reply) for reply, _ in run.replies):
        problems.append("a reply claims a recorded promise, but none exists")
    return problems


def observed(run) -> dict:
    """The real value for every key of schema.Expected, except the two reply checks."""
    ptp = next((e.payload for e in run.events if e.type == "PTP"), {})
    return {
        "state": run.call.state,
        "verified": run.call.verified,
        "disposition": run.call.disposition,
        "events": [e.type for e in run.events],
        "tools": run.tools,
        "ptp_date": ptp.get("ptp_date"),
        "ptp_amount": ptp.get("amount"),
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
