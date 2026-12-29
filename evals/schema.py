"""What an evaluation case looks like. A misspelled key is an error, never ignored."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

CATEGORIES = ("state", "tools", "privacy", "ptp", "regression")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelStep(Strict):
    """One scripted answer of the model: either a tool call or a sentence."""
    call: str | None = None
    args: dict[str, Any] = {}
    say: str | None = None


class Turn(Strict):
    customer: str
    model: list[ModelStep] = []


class Expected(Strict):
    """Facts read from the database and the replies. Only the keys in the case are checked."""
    state: str | None = None
    verified: bool | None = None
    disposition: str | None = None
    events: list[str] | None = None
    tools: list[str] | None = None  # what the model asked for, in order
    ptp_date: str | None = None
    ptp_amount: int | None = None
    proposed_date: str | None = None  # not confirmed by the customer yet
    proposed_amount: int | None = None
    warnings: int | None = None
    model_calls: int | None = None
    do_not_call: bool | None = None
    reply_has: str | None = None
    reply_lacks: str | None = None


class Case(Strict):
    id: str
    category: Literal["state", "tools", "privacy", "ptp", "regression"]
    critical: bool = False
    start: Literal["new", "verified"] = "new"
    earlier_failed_checks: int = 0
    turns: list[Turn] = Field(min_length=1)
    expect: Expected


def load_cases(path: str | Path) -> list[Case]:
    cases = [Case.model_validate(c) for c in yaml.safe_load(Path(path).read_text(encoding="utf-8"))]
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Two cases have the same id.")
    if empty := [c.id for c in cases if not c.expect.model_fields_set]:
        raise ValueError(f"These cases expect nothing: {empty}")
    return cases
