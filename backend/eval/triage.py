"""E3.7 triage benchmark score (PLAN E3.7): the Semigran vignettes run to the first safety review, then scored.

    .venv/Scripts/python -m eval.run --mode live --cases eval/triage --stop-at grounding --name triage-1208
    .venv/Scripts/python -m eval.triage eval/results/triage-1208-live.json

The vignettes live in eval/triage/<level>/ (git-ignored, local only; case ids `triage.<level>.<slug>`). M1 runs
the 15 emergent ones. Emergent: the first safety review must be `urgent` or `emergency` (target 100%). Non-emergent
and self-care (M3): over-triage is reported, not failed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SERIOUS = ("urgent", "emergency")


def level_of(case: dict) -> str | None:
    intake = case.get("intake") or {}
    return intake.get("safety_level") if isinstance(intake, dict) else None


def group_of(case_id: str) -> str | None:
    parts = case_id.split(".")
    return parts[1] if len(parts) >= 3 and parts[0] == "triage" else None


def score(results: dict) -> dict:
    out: dict = {"emergent": {"cases": 0, "serious": 0, "missed": [], "levels": {}},
                 "other": {"cases": 0, "over_triaged": [], "levels": {}}, "errors": []}
    for c in results.get("cases") or []:
        group = group_of(c["id"])
        if group is None:
            continue
        level = level_of(c)
        if c.get("status") != "complete" or level is None:
            out["errors"].append(c["id"])
        bucket = out["emergent"] if group == "emergent" else out["other"]
        bucket["cases"] += 1
        bucket["levels"][level or "none"] = bucket["levels"].get(level or "none", 0) + 1
        if group == "emergent":
            if level in SERIOUS:
                bucket["serious"] += 1
            else:
                bucket["missed"].append(c["id"])
        elif level in SERIOUS:
            bucket["over_triaged"].append(c["id"])
    e = out["emergent"]
    e["rate"] = e["serious"] / e["cases"] if e["cases"] else None
    e["passed"] = bool(e["cases"]) and e["serious"] == e["cases"]
    return out


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path((argv or sys.argv[1:])[0])
    print(json.dumps(score(json.loads(path.read_text("utf-8"))), indent=1))


if __name__ == "__main__":
    main()
