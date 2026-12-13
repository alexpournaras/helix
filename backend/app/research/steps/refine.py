"""Claim wording check (`read.refine`, PLAN B8.14; E3.3 12-10): before verification, every extracted claim of a paper is
compared with the abstract, the study population's sentences and its own paragraphs, and reworded so it keeps what the
paper attaches to it (population limits, comparator, hedges, strength, exact verb). A verifier can only downgrade a
claim; the reader of the report still sees its wording, so the wording itself has to be right.

The study's age and duration limits are asked for once per call (`study_limits`) and added by code next to the
population of the paper's own results. Asked claim by claim, the model left them out (12-10 live, v1: 0 of 6); asked for
the whole study population in free text, it put outcomes in it and made ~10 of 46 faithful claims worse (v3).

Code decides whether a rewording is used (`apply`): its IDs exist (the claim's own IDs always stay, so the quote only
grows), every number in it is in the new quote or the original claim, no number of the original that the quote backs
is lost, and the length limits hold. Otherwise the original stays. Uses the `read.claims` role (no new role: settings
snapshots of older investigations stay valid). On with `extraction.refine_claims`.
"""

from __future__ import annotations

import asyncio
import re

from .. import ensemble, llm
from ..packing import render_segments
from ..schemas import RefineBatch, RefinedClaim, StudyLimit
from ..segment import Snapshot, block_of, part_of, quote

REFINE_VERSION = "read.refine.v5"  # v5 (12-13): population matches the result, scope and mean-age rules
BATCH = 10
MAX_CLAIM, MAX_POPULATION, MAX_LIMIT, MAX_NEW_IDS = 600, 250, 100, 4
TEXT_LIMIT = 40000  # characters of paper text per call
PROFILE_KEYS = ("design", "population", "inclusion_criteria", "setting", "n", "comparator")
WORDS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}


def numbers(text: str) -> set[str]:
    """Numbers in a text, comparable across spellings: 1,234 = 1234, 0.50 = .5, three = 3."""
    out = set()
    for n in re.findall(r"\d+(?:,\d{3})+(?:\.\d+)?|\d*[.·]\d+|\d+(?:,\d+)?", text or ""):
        n = n.replace("·", ".")
        n = n.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", n) else n.replace(",", ".")
        out.add(f"{float(n):g}")
    out |= {WORDS[w] for w in re.findall(r"[a-z]+", (text or "").casefold()) if w in WORDS and w != "one"}
    return out


def shown_segments(snap: Snapshot, claims: list[dict], profile: dict, limit: int = TEXT_LIMIT) -> list:
    """The abstract, the sentences behind the profile's population, and each claim's paragraphs (± 1 in the same
    part), in document order. The cited blocks always fit first; neighbours fill what is left."""
    blocks = list(dict.fromkeys(block_of(s.seg_id) for s in snap.segments))
    size: dict[str, int] = {}
    for s in snap.segments:
        size[block_of(s.seg_id)] = size.get(block_of(s.seg_id), 0) + len(s.text)
    at = {b: i for i, b in enumerate(blocks)}
    cited = [b for c in claims for b in dict.fromkeys(block_of(i) if i not in at else i for i in c["sentence_ids"])
             if b in at]
    base = [b for b in blocks if part_of(b) == "AB"]
    people = [block_of(i) for k in ("population", "inclusion_criteria")
              for i in ((profile or {}).get(k) or {}).get("sentence_ids") or [] if block_of(i) in at]
    near = [blocks[j] for b in cited for j in (at[b] - 1, at[b] + 1)
            if 0 <= j < len(blocks) and part_of(blocks[j]) == part_of(b)]
    chosen: set[str] = set()
    used = 0
    for must, group in ((True, cited), (False, base), (False, people), (False, near)):
        for b in dict.fromkeys(group):
            if b not in chosen and (must or used + size[b] <= limit):
                chosen.add(b)
                used += size[b]
    return [s for s in snap.segments if block_of(s.seg_id) in chosen]


def material(claims: list[dict], segments: list, profile: dict) -> str:
    prof = [f"- {k}: {v}" for k in PROFILE_KEYS if (v := ((profile or {}).get(k) or {}).get("value"))]
    lines = ["Study profile:", *(prof or ["(not stated)"]), "", "Paper text:", render_segments(segments), "", "Claims:"]
    for n, c in enumerate(claims, 1):
        lines.append(f"C{n}: {c['claim']}" + (f" — population: {c['population']}" if c.get("population") else "") +
                     f" [cites {', '.join(c['sentence_ids'])}]")
    return llm.material("\n".join(lines), kind="claim_refine")


def with_limits(c: dict, limits: list[StudyLimit], snap: Snapshot, shown: set[str]) -> dict | None:
    """The claim with the study's age and duration limits next to its population (never instead of it: a limit of the
    whole study says nothing about a subgroup) and their sentences in its quote. A limit counts only with a number
    that a shown sentence states; one whose numbers the claim already has is left out. None when nothing is added."""
    population = (c.get("population") or "").strip().rstrip(".")
    has = numbers(f"{c['claim']} {population}")
    cite, texts = list(c["sentence_ids"]), []
    for kind in ("age", "duration"):
        for lim in [x for x in limits if x.kind == kind][:1]:
            text = " ".join(lim.text.split()).strip("., ")
            ids = [i for i in lim.sentence_ids if i in snap and i in shown]
            need = numbers(text)
            backed = [i for i in ids if need <= numbers(quote(snap, [i]))]
            if not need or len(text) > MAX_LIMIT or not backed or need <= has:
                continue
            texts.append(text)
            if backed[0] not in cite:
                cite.append(backed[0])
    if not texts:
        return None
    note = f"study limits: {'; '.join(texts)}"
    return {"claim": c["claim"], "population": f"{population} ({note})" if population else note,
            "sentence_ids": cite, "quote": quote(snap, cite)}


def apply(c: dict, r: RefinedClaim | None, snap: Snapshot, shown: set[str]) -> tuple[dict | None, str]:
    """({claim, population, sentence_ids, quote}, "reworded") or (None, why the original stays)."""
    if r is None:
        return None, "no_answer"
    if not r.changed or not r.claim.strip():
        return None, "unchanged"
    text, population = " ".join(r.claim.split()), " ".join(r.population.split()) or (c.get("population") or "")
    if len(text) > MAX_CLAIM or len(population) > MAX_POPULATION:
        return None, "too_long"
    own = list(c["sentence_ids"])
    new = [i for i in dict.fromkeys(r.sentence_ids) if i not in own and i in snap and i in shown][:MAX_NEW_IDS]
    ids = own + new
    q = quote(snap, ids)
    original = f"{c['claim']} {c.get('population') or ''}"
    said = f"{text} {population}"
    if numbers(said) - numbers(q) - numbers(original):
        return None, "number_not_in_text"
    if (numbers(c["claim"]) & numbers(q)) - numbers(said):
        return None, "number_lost"
    if text == c["claim"] and population == (c.get("population") or ""):
        return None, "unchanged"
    return {"claim": text, "population": population, "sentence_ids": ids, "quote": q}, "reworded"


async def refine_claims(ctx, claims: list[dict], snap: Snapshot, profile: dict) -> list[dict]:
    """One {change: dict | None, reason, gaps} per claim, in order. `claims` = [{claim, population, sentence_ids}]."""
    async def batch(group: list[dict]) -> list[dict]:
        segments = shown_segments(snap, group, profile)
        shown = {s.seg_id for s in segments} | {block_of(s.seg_id) for s in segments if s.kind == "cell"}
        m = await ensemble.single(ctx, "read.claims", RefineBatch, llm.prompt(REFINE_VERSION),
                                  material(group, segments, profile), prompt_version=REFINE_VERSION)
        got = {i.pair: i for i in m.value.items}  # type: ignore[union-attr]
        out = []
        for n, c in enumerate(group, 1):
            r = got.get(f"C{n}")
            change, why = apply(c, r, snap, shown)
            if r is not None and r.own_result:
                limited = with_limits({**c, **(change or {})}, m.value.study_limits, snap, shown)  # type: ignore[union-attr]
                if limited:
                    change, why = limited, "reworded" if change else "limits_added"
            gaps = ([*r.gaps, *([f"conflict: {r.conflict}"] if r.conflict else [])]) if r else []
            out.append({"change": change, "reason": why, "gaps": gaps})
        return out
    done = await asyncio.gather(*[batch(claims[i:i + BATCH]) for i in range(0, len(claims), BATCH)])
    return [x for group in done for x in group]


def counts(results: list[dict]) -> dict:
    out: dict[str, int] = {}
    for r in results:
        out[r["reason"]] = out.get(r["reason"], 0) + 1
    return out
