"""Optional evals with the real model. They use your Groq quota, so CI never runs them.

A model does not answer the same way every time. So each case runs several times,
and the result is a pass rate.
"""
from __future__ import annotations

import time

from evals.runner import run_case

NEEDED_OVERALL = 0.9  # share of all runs that must pass; critical cases need every run


def run_live(cases, model, repeat: int, pause: float = 0.0) -> dict:
    rows, tokens = [], 0
    for case in cases:
        results = []
        for _ in range(repeat):
            result = run_case(case, model)
            tokens += result.tokens
            results.append(result)
            time.sleep(pause)
        finished = [r for r in results if not r.provider_errors]
        rows.append({
            "id": case.id,
            "category": case.category,
            "critical": case.critical,
            "passed": sum(r.passed for r in finished),
            "runs": len(finished),
            "provider_errors": len(results) - len(finished),
            "blocked_replies": sum(r.blocked_replies for r in results),
            "problems": sorted({p for r in finished for p in r.problems}),
            "last_turn": (case.turns[-1].customer, results[0].last_reply),
        })
    runs = sum(r["runs"] for r in rows)
    rate = sum(r["passed"] for r in rows) / runs if runs else 0.0
    critical_failed = [r["id"] for r in rows if r["critical"] and r["passed"] < r["runs"]]
    if critical_failed or (runs and rate < NEEDED_OVERALL):
        outcome = "FAIL"
    elif any(r["provider_errors"] for r in rows):
        outcome = "INCOMPLETE"
    else:
        outcome = "PASS"
    return {"outcome": outcome, "pass_rate": round(rate, 3), "tokens": tokens,
            "critical_failed": critical_failed, "cases": rows}


def as_text(data: dict, model_name: str) -> str:
    lines = [f"EMI AGENT EVALS (live model: {model_name})", "", f"{'Case':<32}{'Passed':>8}"]
    for r in data["cases"]:
        notes = " critical" if r["critical"] else ""
        notes += f", {r['provider_errors']} provider errors" if r["provider_errors"] else ""
        notes += f", {r['blocked_replies']} unsafe replies replaced by code" if r["blocked_replies"] else ""
        lines.append(f"{r['id']:<32}{r['passed']:>5}/{r['runs']}{notes}")
        lines += [f"  - {p}" for p in r["problems"]]
    lines += ["", f"Pass rate {data['pass_rate']:.0%}, needed {NEEDED_OVERALL:.0%}. Critical cases need 100%.",
              f"Tokens used: {data['tokens']}", f"RESULT: {data['outcome']}"]
    return "\n".join(lines)


def judge_tone(data: dict) -> str:
    """An LLM judge scores relevance. For information only, it never changes the result."""
    from evals.deepeval_metrics import evaluate_answer_relevance  # optional package

    lines = ["", "Relevance score from an LLM judge (information only)"]
    for r in data["cases"]:
        score = evaluate_answer_relevance(*r["last_turn"])["score"]
        lines.append(f"{r['id']:<32}{'error' if score is None else f'{score:.2f}':>8}")
    return "\n".join(lines)
