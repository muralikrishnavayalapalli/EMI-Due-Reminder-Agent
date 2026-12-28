"""Evaluate the agent.

    python -m evals.run_eval                    every mocked case: free, no API key
    python -m evals.run_eval --category ptp     one category
    python -m evals.run_eval --case ID          one case
    python -m evals.run_eval --json out.json    also save the result

Exit code: 0 = all passed, 1 = something failed.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from evals.report import as_text, summary
from evals.runner import run_case
from evals.schema import CATEGORIES, load_cases

CASES = Path(__file__).parent / "cases.yaml"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--case", help="id of one case")
    parser.add_argument("--json", type=Path, help="save the result in this file")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.getLogger("emi_agent").setLevel(logging.ERROR)
    cases = [
        c for c in load_cases(CASES)
        if args.category in (None, c.category) and args.case in (None, c.id)
    ]
    if not cases:
        print("No case matches.")
        return 1
    data = summary([run_case(c) for c in cases])
    print(as_text(data, "EMI AGENT EVALS (mocked model)"))
    if args.json:
        args.json.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return 1 if data["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
