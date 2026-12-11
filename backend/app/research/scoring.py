"""Publication-type map, design weights and screening score (PLAN B8.11). Selection and claim weights join in 1D/1E."""

from __future__ import annotations

import math
from typing import Iterable

# First match wins (B8.11). Publication types are compared case-insensitively.
PUB_TYPE_DESIGN: list[tuple[tuple[str, ...], str]] = [
    (("practice guideline", "guideline", "consensus development conference"), "guideline"),
    (("systematic review", "meta-analysis"), "systematic_review"),
    (("randomized controlled trial",), "rct"),
    (("case reports",), "case_report"),
    (("editorial", "comment", "letter"), "opinion"),
    (("review",), "narrative_review"),
]
DESIGN_WEIGHT = {"guideline": 1.0, "systematic_review": .95, "rct": .85, "cohort": .7, "diagnostic_accuracy": .7,
                 "case_control": .6, "cross_sectional": .5, "narrative_review": .45, "mechanistic": .4,
                 "case_series": .35, "case_report": .25, "opinion": .15, "other": .3}


def design_from_pub_types(pub_types: Iterable[str]) -> str | None:
    """The design the publication types imply, or None (then the model's design is used)."""
    types = {t.strip().casefold() for t in pub_types if t}
    for names, design in PUB_TYPE_DESIGN:
        if any(n in types for n in names):
            return design
    return None


def design_for(pub_types: Iterable[str], model_design: str | None) -> str:
    return design_from_pub_types(pub_types) or model_design or "other"


def recency(year: int | None, this_year: int) -> float:
    if year is None:
        return .5
    return max(0.0, 1 - (this_year - year) / 15)


def citations(cited_by: int | None) -> float:
    if cited_by is None:
        return .25
    return min(1.0, math.log10(1 + cited_by) / 3)


def score(*, relevance: int, design: str, year: int | None, this_year: int, cited_by: int | None,
          full_text_likely: bool, n_queries: int, seed: bool = False, population_match: bool = False) -> tuple[float, dict]:
    parts = {"relevance": .45 * relevance / 3, "design": .20 * DESIGN_WEIGHT.get(design, .3),
             "recency": .10 * recency(year, this_year), "citations": .10 * citations(cited_by),
             "full_text": .10 * (1.0 if full_text_likely else 0.0),
             "multi_query": .05 * min(1.0, max(0, n_queries - 1) / 3),
             "seed": .1 if seed else 0.0, "population": .05 if population_match else 0.0}
    return round(sum(parts.values()), 4), {k: round(v, 4) for k, v in parts.items()}


# ---------- ranking and the outcome check (B8.23) ----------
# Orders (best first): case fit good > partial > unknown > poor (None = unknown); direction supported > mixed >
# insufficient > contradicted; certainty high > moderate > low > very_low > none; then S (higher first); then the
# key, so equal ratings always give the same order. Red flags come first (listed under medical attention).

FIT_ORDER = {"good": 0, "partial": 1, "unknown": 2, "poor": 3}
DIRECTION_ORDER = {"supported": 0, "mixed": 1, "insufficient": 2, "contradicted": 3}
CERTAINTY_ORDER = {"high": 0, "moderate": 1, "low": 2, "very_low": 3}
MIN_UNITS_FOR_FINDINGS = 3


def has_evidence(h: dict) -> bool:
    """Only explanations the searched sources support, at least in part, are ranked; the others are listed after them
    (12-11: anaemia came 3rd with a good fit and insufficient evidence)."""
    return h.get("direction") in ("supported", "mixed")


def _sort_key(h: dict) -> tuple:
    S = float(((h.get("ratings") or {}).get("S")) or 0)
    return (h.get("kind") != "red_flag", not has_evidence(h), FIT_ORDER.get(h.get("case_fit") or "unknown", 2),
            DIRECTION_ORDER.get(h.get("direction") or "insufficient", 2), CERTAINTY_ORDER.get(h.get("certainty"), 4),
            -S, h["key"])


def rank(hypotheses: list[dict]) -> list[dict]:
    """Active hypotheses in report order (B8.23)."""
    return sorted(hypotheses, key=_sort_key)


def rank_key(h: dict) -> str:
    """A string that sorts like `rank` (stored in `hypotheses.rank_key`)."""
    rf, bare, fit, d, c, negS, key = _sort_key(h)
    return f"{int(rf)}{int(bare)}{fit}{d}{c}:{10 ** 6 - round(-negS * 1000):07d}:{key}"


def independent_units(hypotheses: list[dict]) -> set:
    """Distinct independent studies behind any hypothesis, in either direction."""
    out = set()
    for h in hypotheses:
        units = ((h.get("ratings") or {}).get("units")) or {}
        for u in (units.get("supports") or []) + (units.get("contradicts") or []):
            if u.get("independent"):
                out.add(u["study"])
    return out


def outcome_check(hypotheses: list[dict]) -> str:
    """`insufficient_evidence` when every non-red-flag hypothesis is insufficient or fewer than 3 independent units
    exist in total; otherwise `findings` (B8.23; the report's own checks can still make it `incomplete`)."""
    others = [h for h in hypotheses if h.get("kind") != "red_flag"]
    if not others or all((h.get("direction") or "insufficient") == "insufficient" for h in others):
        return "insufficient_evidence"
    if len(independent_units(hypotheses)) < MIN_UNITS_FOR_FINDINGS:
        return "insufficient_evidence"
    return "findings"
