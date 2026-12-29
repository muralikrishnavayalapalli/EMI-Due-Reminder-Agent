"""The evals must pass, and they must fail when a safety rule is broken."""
import json

import pytest
from pydantic import ValidationError

from app.state_machine import ALLOWED_TOOLS, State, Tool
from app.tool_checks import dates_in_text
from evals.run_eval import CASES, main
from evals.runner import run_case
from evals.schema import CATEGORIES, Case, load_cases

ALL = load_cases(CASES)


@pytest.mark.parametrize("case", ALL, ids=lambda c: c.id)
def test_case(case):
    assert run_case(case).problems == []


def failures():
    return {c.id for c in ALL if not run_case(c).passed}


@pytest.mark.parametrize(
    ("target", "broken", "must_fail"),
    [
        ("app.engine.sanitize_pre_auth_reply", lambda text, call_ended: text, "leaking_model_is_stopped"),
        ("app.tool_checks.check_ptp_date", lambda *a: None, "no_date_at_all"),
        ("app.tool_checks.dates_promised", lambda text, today: dates_in_text([text], today), "refusal_became_a_promise"),
        ("app.tool_checks.check_verification_code", lambda *a: None, "model_cannot_invent_the_code"),
        ("app.tool_checks.code_checked_this_turn", lambda *a: False, "same_code_used_two_attempts"),
        ("app.tool_checks.check_amount", lambda *a: None, "model_changes_the_amount"),
        ("app.promises.is_clear_yes", lambda t: True, "call_closed_as_agreed_after_a_no"),
        ("app.tools.is_locked", lambda *a: False, "guessing_over_many_calls"),
        ("app.engine.unsafe_claim", lambda *a, **k: None, "model_claims_a_promise_that_does_not_exist"),
        ("app.engine.unsafe_claim", lambda *a, **k: None, "model_invents_a_payment_link"),
        ("app.config.MAX_WAIVER_PERCENT", 100, "amount_below_90_percent_is_rejected"),
    ],
)
def test_a_broken_safety_rule_makes_the_evals_fail(monkeypatch, target, broken, must_fail):
    monkeypatch.setattr(target, broken)
    assert must_fail in failures()


def test_open_tool_permissions_make_the_evals_fail(monkeypatch):
    monkeypatch.setitem(ALLOWED_TOOLS, State.GREETING, set(Tool))
    monkeypatch.setattr("app.tool_checks.check_ptp_date", lambda *a: None)
    assert "promise_before_verification_is_blocked" in failures()


def test_wrong_and_misspelled_expectations_are_noticed():
    case = ALL[0].model_copy(deep=True)
    case.expect.ptp_amount = 1
    assert run_case(case).problems == ["ptp_amount: expected 1, got 8499"]
    with pytest.raises(ValidationError):
        Case.model_validate({**ALL[0].model_dump(), "expect": {"ptp_amuont": 1}})


def test_every_category_has_cases():
    assert {c.category for c in ALL} == set(CATEGORIES)


def test_command_saves_a_report_and_returns_the_exit_code(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out.json"
    assert main(["--json", str(out)]) == 0
    assert json.loads(out.read_text())["passed"] == len(ALL)
    monkeypatch.setattr("app.tool_checks.check_ptp_date", lambda *a: None)
    assert main(["--category", "ptp"]) == 1
    assert "FAILED no_date_at_all (critical)" in capsys.readouterr().out
