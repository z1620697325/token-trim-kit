#!/usr/bin/env python3
"""Reproduce the README numbers from the bundled fixtures.

Exits 1 if a headline claim stops holding: both pytest
failures kept, >=90% squeeze reduction, 1 repeated diet
rule, both invented packages caught, resident < 200.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trim  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    diet = trim.diet_scan(FIX / "bloated")
    own = trim.diet_scan(ROOT / "skills")

    log = (FIX / "pytest-noisy.log").read_text(encoding="utf-8")
    squeezed = trim.squeeze_text(log, "pytest")
    before, after = trim.estimate_tokens(log), trim.estimate_tokens(squeezed)

    gate = trim.gate_check(FIX / "project", [FIX / "project"], [])

    result = {
        "diet_fixture_tokens": diet["total_tokens"],
        "diet_duplicate_rules": len(diet["duplicates"]),
        "own_skills_resident_description_tokens": own["resident_description_tokens"],
        "own_skills_total_tokens": own["total_tokens"],
        "squeeze_before_tokens": before,
        "squeeze_after_tokens": after,
        "squeeze_reduction_pct": round(100 * (1 - after / before), 1),
        "gate_problems_found": gate["problems"],
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))

    failures = re.findall(r"^FAILED (\S+)", log, re.M)
    problems = []
    if len(failures) != 2 or not all(name in squeezed for name in failures):
        problems.append(f"squeeze lost a failure: {failures}")
    if result["squeeze_reduction_pct"] < 90:
        problems.append(f"squeeze reduction {result['squeeze_reduction_pct']}% < 90%")
    if len(diet["duplicates"]) != 1:
        problems.append(f"diet duplicates {len(diet['duplicates'])} != 1")
    if own["resident_description_tokens"] >= 200:
        problems.append("own skills resident descriptions >= 200 tokens")
    gate_text = " ".join(gate["problems"])
    if len(gate["problems"]) != 2 or not all(
            pkg in gate_text for pkg in ("totally_made_up_lib", "magic-ui-lib")):
        problems.append(f"gate did not catch both invented packages: {gate['problems']}")
    for problem in problems:
        print(f"benchmark assertion failed: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
