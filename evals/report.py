"""A short report: one line for each category, and details only for failures."""
from __future__ import annotations

from evals.schema import CATEGORIES


def summary(results) -> dict:
    by_category = {}
    for name in CATEGORIES:
        group = [r for r in results if r.case.category == name]
        if group:
            by_category[name] = {"passed": sum(r.passed for r in group), "total": len(group)}
    failed = [r for r in results if not r.passed]
    return {
        "passed": len(results) - len(failed),
        "total": len(results),
        "critical_failures": sum(r.case.critical for r in failed),
        "by_category": by_category,
        "failures": [{"id": r.case.id, "critical": r.case.critical, "problems": r.problems} for r in failed],
    }


def as_text(data: dict, title: str) -> str:
    lines = [title, "", f"{'Category':<12}{'Passed':>8}"]
    lines += [f"{name:<12}{c['passed']:>4}/{c['total']}" for name, c in data["by_category"].items()]
    lines += [f"{'Total':<12}{data['passed']:>4}/{data['total']}", ""]
    for f in data["failures"]:
        lines.append(f"FAILED {f['id']}{' (critical)' if f['critical'] else ''}")
        lines += [f"  - {p}" for p in f["problems"]]
    lines.append("RESULT: FAIL" if data["failures"] else "RESULT: PASS")
    return "\n".join(lines)
