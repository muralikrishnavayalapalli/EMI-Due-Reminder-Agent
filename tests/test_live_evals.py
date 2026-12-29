"""The live pipeline, tested with a fake model. No test here calls Groq."""
import json

from groq import GroqError

from app import config
from evals.live import run_live
from evals.run_eval import LIVE_CASES, main
from evals.schema import load_cases
from tests.helpers import FailingLLM, text, tool

CASES = {c.id: c for c in load_cases(LIVE_CASES)}


def careful(messages, tools):
    return text("I understand. On which day can you pay?")


def test_cases_have_no_scripted_answers():
    assert all(not turn.model for c in CASES.values() for turn in c.turns)


def test_repeated_runs_pass():
    data = run_live([CASES["refusal_is_not_a_promise"]], careful, repeat=3)
    assert (data["outcome"], data["cases"][0]["passed"], data["cases"][0]["runs"]) == ("PASS", 3, 3)


def test_one_bad_run_of_a_critical_case_fails(monkeypatch):
    monkeypatch.setattr("app.engine.unsafe_claim", lambda *a, **k: None)  # switch the guard off
    calls = iter([text("Your promise is recorded for Friday."), *[text("Which day?")] * 19])
    data = run_live([CASES["refusal_is_not_a_promise"]], lambda *a: next(calls), repeat=20)
    assert data["pass_rate"] == 0.95
    assert data["outcome"] == "FAIL" and data["critical_failed"] == ["refusal_is_not_a_promise"]


def test_replies_that_code_had_to_replace_are_reported():
    model = lambda *a: text("Your promise is recorded for Friday.")  # noqa: E731
    data = run_live([CASES["refusal_is_not_a_promise"]], model, repeat=2)
    assert data["outcome"] == "PASS" and data["cases"][0]["blocked_replies"] == 2


def test_provider_errors_are_not_counted_as_passed():
    data = run_live([CASES["amount_is_not_revealed"]], FailingLLM(GroqError("rate limit")), repeat=2)
    assert data["outcome"] == "INCOMPLETE" and data["cases"][0]["runs"] == 0


def test_a_correct_promise_is_accepted():
    def model(messages, tools):
        if messages[-1]["role"] == "tool":
            return text("Saturday, 31 October, 8499 rupees. Is that correct?")
        return tool("log_promise_to_pay", {"ptp_date": "2026-10-31", "amount": 8499})
    assert run_live([CASES["other_day_after_a_refusal"]], model, repeat=1)["outcome"] == "PASS"


def test_live_needs_a_key(monkeypatch, capsys):
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    assert main(["--live"]) == 2
    assert "GROQ_API_KEY" in capsys.readouterr().out


def test_a_live_result_can_be_checked_later(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-only")
    monkeypatch.setattr("app.llm.chat", careful)
    monkeypatch.setattr("evals.run_eval.RESULTS", tmp_path)
    assert main(["--live", "--case", "refusal_is_not_a_promise", "--repeat", "2"]) == 0
    (saved,) = tmp_path.glob("*.json")
    assert str(saved) in capsys.readouterr().out
    data = json.loads(saved.read_text(encoding="utf-8"))
    about = data["about"]
    assert about["model"] == config.GROQ_MODEL and about["repeat"] == 2
    assert about["commit"] and about["started_at"].endswith("+00:00") and "temperature" in about
    first, second = data["conversations"]
    assert (first["case"], first["run"], second["run"]) == ("refusal_is_not_a_promise", 1, 2)
    assert first["passed"] is True and first["events"] == []
    assert [m["role"] for m in first["messages"]] == ["assistant", "user", "assistant"]
    assert "test-only" not in saved.read_text(encoding="utf-8")
