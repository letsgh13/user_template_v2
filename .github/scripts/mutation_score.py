#!/usr/bin/env python3
"""Liczy mutation score po `mutmut run`, zapisuje raport i pilnuje minimum.

Wynik = (zabite + timeouty) / (wszystkie - pominięte). Mutanty bez testów obniżają wynik.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min", type=float, default=60, help="minimalny wynik w procentach")
    args = parser.parse_args()

    subprocess.run(["mutmut", "export-cicd-stats"], check=True)  # noqa: S607
    stats = json.loads(Path("mutants/mutmut-cicd-stats.json").read_text("utf-8"))
    results = subprocess.run(["mutmut", "results"], check=True, capture_output=True, text=True)  # noqa: S607

    detected = stats["killed"] + stats["timeout"]
    total = stats["total"] - stats["skipped"]
    score = 100 * detected / total if total else 0.0
    passed = score >= args.min

    verdict = "OK" if passed else "FAIL"
    summary = (
        f"## Mutation score: {score:.1f}% (minimum {args.min:.0f}%) - {verdict}\n\n"
        f"Wykryte: {detected} z {total}. Przeżyły: {stats['survived']}, "
        f"bez testów: {stats['no_tests']}, timeouty: {stats['timeout']}.\n"
    )
    print(summary)
    Path("mutation-report.md").write_text(
        f"{summary}\n### Niewykryte mutanty\n\n```\n{results.stdout}```\n", "utf-8"
    )
    if step_summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(step_summary, "a", encoding="utf-8") as file:
            file.write(summary)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
