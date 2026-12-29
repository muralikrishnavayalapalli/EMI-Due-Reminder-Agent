"""Run one case through the real engine, with an empty database and a fixed date."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from unittest.mock import patch

from groq import GroqError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.engine import handle_turn, start_call
from app.models import CallEvent
from app.seed import make_customer
from evals.checks import call_events, grade
from evals.schema import Case
from tests.helpers import ScriptedLLM, text, tool

EVAL_DATE = date(2026, 10, 26)  # a Monday


@dataclass
class Run:
    """Everything the graders may look at."""
    call: object = None
    events: list = field(default_factory=list)
    replies: list[tuple[str, bool]] = field(default_factory=list)  # (reply, verified by then)
    tools: list[str] = field(default_factory=list)
    model_calls: int = 0
    provider_errors: int = 0
    tokens: int = 0


@dataclass
class Result:
    case: Case
    problems: list[str]
    provider_errors: int = 0
    tokens: int = 0
    last_reply: str = ""
    blocked_replies: int = 0
    messages: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def new_database():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()


def scripted_model(turn) -> ScriptedLLM:
    return ScriptedLLM(
        *[tool(s.call, s.args, f"call_{i}") if s.call else text(s.say) for i, s in enumerate(turn.model)]
    )


def recorded(model, run: Run):
    """Pass everything on to the model, and write down what it asked for."""
    def call_model(messages, tools):
        run.model_calls += 1
        try:
            response = model(messages, tools)
        except GroqError:  # the engine turns this into a polite reply, so count it here
            run.provider_errors += 1
            raise
        run.tokens += getattr(getattr(response, "usage", None), "total_tokens", 0) or 0
        run.tools += [t.function.name for t in response.choices[0].message.tool_calls or []]
        return response
    return call_model


def set_up(db, case: Case, run: Run) -> None:
    customer = make_customer("ACC-88392", "Rahul Sharma", 8499, 12, "1234", "1995")
    db.add(customer)
    db.commit()
    if case.earlier_failed_checks:
        earlier, _ = start_call(db, customer)
        for n in range(case.earlier_failed_checks):
            payload = {"success": False, "attempt": n + 1}
            db.add(CallEvent(session_id=earlier.id, type="VERIFY", payload=payload))
    run.call, opening = start_call(db, customer)
    run.replies.append((opening, False))
    if case.start == "verified":
        run.call.verified, run.call.state = True, "NEGOTIATING"
    db.commit()


def run_case(case: Case, live_model=None) -> Result:
    """Without live_model, every turn uses the scripted answers of the case."""
    db, run = new_database(), Run()
    try:
        with patch("app.clock.today", return_value=EVAL_DATE):
            set_up(db, case, run)
            for turn in case.turns:
                model = live_model or scripted_model(turn)
                result = handle_turn(db, run.call, turn.customer, llm=recorded(model, run))
                run.replies.append((result.reply, run.call.verified))
                if not live_model and model.responses:
                    return Result(case, [f"{len(model.responses)} scripted answers were never used"])
        run.events = call_events(db, run.call)
        blocked = sum(e.type == "BLOCKED_REPLY" for e in run.events)
        return Result(
            case, grade(case, run), run.provider_errors, run.tokens, run.replies[-1][0], blocked,
            messages=run.call.history,
            events=[{"type": e.type, **e.payload} for e in run.events],
            tools=run.tools,
        )
    except Exception as exc:  # one broken case must not hide the others
        return Result(case, [f"crashed: {exc!r}"], run.provider_errors, run.tokens)
    finally:
        db.close()
