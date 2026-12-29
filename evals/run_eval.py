"""Evaluate the agent.

    python -m evals.run_eval                    every mocked case: free, no API key
    python -m evals.run_eval --category ptp     one category
    python -m evals.run_eval --case ID          one case
    python -m evals.run_eval --json out.json    also save the result

    python -m evals.run_eval --live --repeat 3  real model, uses your Groq quota
    ... --pause 5                               wait between runs (small rate limits)
    (always saved in evals/results/, with model, date, commit and conversations)
    ... --judge                                 add a relevance score from an LLM judge

Exit code: 0 = passed, 1 = failed, 2 = live run not complete (no key, provider errors).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from app import config
from evals import live
from evals.report import as_text, summary
from evals.runner import run_case
from evals.schema import CATEGORIES, load_cases

CASES = Path(__file__).parent / "cases.yaml"
LIVE_CASES = Path(__file__).parent / "live_cases.yaml"
RESULTS = Path(__file__).parent / "results"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--case", help="id of one case")
    parser.add_argument("--json", type=Path, help="save the result in this file")
    parser.add_argument("--live", action="store_true", help="use the real model")
    parser.add_argument("--repeat", type=int, default=3, help="runs for each live case")
    parser.add_argument("--pause", type=float, default=0.0, help="seconds between live runs")
    parser.add_argument("--judge", action="store_true", help="live only: add a relevance score")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    return args


def save(path: Path | None, data: dict) -> None:
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def run_live(args, cases) -> int:
    if config.GROQ_API_KEY in ("", "your_key_here"):
        print("Live evals need GROQ_API_KEY in your .env file.")
        return 2
    from app.llm import chat

    data = live.run_live(cases, chat, args.repeat, args.pause)
    print(live.as_text(data, config.GROQ_MODEL))
    path = args.json or RESULTS / f"live_{data['about']['started_at'][:19].replace(':', '-')}.json"
    save(path, data)
    print(f"Saved with all conversations: {path}")
    if args.judge:
        print(live.judge_tone(data))
    return {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[data["outcome"]]


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.getLogger("emi_agent").setLevel(logging.ERROR)
    cases = [
        c for c in load_cases(LIVE_CASES if args.live else CASES)
        if args.category in (None, c.category) and args.case in (None, c.id)
    ]
    if not cases:
        print("No case matches.")
        return 1
    if args.live:
        return run_live(args, cases)
    data = summary([run_case(c) for c in cases])
    print(as_text(data, "EMI AGENT EVALS (mocked model)"))
    save(args.json, data)
    return 1 if data["failures"] else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # the rupee sign on Windows
    sys.exit(main())
