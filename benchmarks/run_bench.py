#!/usr/bin/env python3
"""Reproduce the README numbers from the bundled fixtures."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trim  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    diet = trim.diet_scan(FIX / "bloated")
    own = trim.diet_scan(ROOT / "skills")

    log = (FIX / "pytest-noisy.log").read_text()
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
