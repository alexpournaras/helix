# M1 week plan (2026-12-07 → 12-13)

Goal: pass the M1 gate (PLAN 1H, E5) within the week. Every live run stays on the complimentary quota: at most 2.4M
tokens per UTC day through the ledger, with no billed runs in M1 (decided 2026-12-06). The quota resets at 00:00 UTC
(02:00 Greek time). Each live run is asked first, with its estimate. Code is written before the reset so that no
quota day is lost. Tick items here and in `docs/progress.md` as they close.

Remaining M1 items (progress.md): grounding live checks (numbness, cough), case limits (3M across two days),
`build_pack.py` (1C.3), E5 gate, human checkpoint.

## Day 1: Mon 12-07

Live (~2.35M):

- [x] `neurology.face-numbness-episodes`, 1.4M (~0.7M; 683k + 94k for the v4 check): facial numbness grounds on trigeminal sources, not the
  scleroderma SR (queries v3); stroke rule urgent with nothing unknown (floor v5). Floor v5 ok; v3 failed (0 hits),
  v4 fixed it live (a trigeminal SR, though about treatment)
- [x] `respiratory.child-night-cough`, 1M (~0.45M; 660k): grounding gives differential items (select v3).
  CICADA now read, but still no differential items: a fix on day 2
- [x] Start a 3M case (~0.9M today; `digestive.abdominal-pain-pregnancy-unknown`): it pauses at the daily ceiling and continues after the reset

Code (no tokens):

- [x] E3.2 trap set (10 traps + 5 controls; live 10/10 caught, 23k, run a day early): ≥ 6 synthetic trap papers (non-significant result, subgroup-only, abstract spin, animal or
  in-vitro, negation, expression of concern) and a runner that scores reject/downgrade
- [x] E3.7 triage set (CC BY-NC 4.0; condensed form, first person): check the Semigran vignette licence; add the 15 emergent vignettes as eval cases
  (`--stop-at grounding`), plus a scorer
- [x] Blinded-review page for E3.3 (`eval/review.py serve`): random claims from the kept 1H folders (≥ 3 systems), showing quote, paragraph
  and claim, with no verdicts; it saves your grades

You:

- [x] Start the blinded review once the page is ready (aim for 20 claims a day): 20 done

## Day 2: Tue 12-08

Live (~2.3M):

- [x] The 3M case finishes (~1.8M): the case limit holds across two quota days, and a report comes out: 2.23M in
  total (1.43M today), `findings`, full report, 2 rounds
- [x] Emergent triage vignettes (~0.25–0.75M; the traps ran on day 1): 15/15, 263k
- [ ] Cough grounding: why extraction gives no differential items (fix, then a check to planning): select v4 live
  52k, 2 differential items (reflux only); full text blocked by the publisher

Code:

- [ ] Fixes from day 1 and day 2 results (each with tests, decisions, PLAN)
- [x] E2 checks script: hypothesis-family recall, known-paper recall, claim recall from the kept folders (reported,
  no threshold in M1): `eval/recall.py`; families 27/49 (55%) over 7 cases, tinnitus papers 7/7 found, 1/7 read;
  references are an agent draft for your review, no key claims yet

You:

- [x] Blinded review, continued (20 claims): 40 of 60 done

## Day 3: Wed 12-09

Live (~2.4M):

- [ ] `build_pack.py` for the tinnitus pack draft (1C.3), first quota day

Code:

- [ ] Fixes from the traps and the triage scores
- [ ] Hard-kill test plan for the tinnitus run (kill during reading, then resume)

You:

- [ ] Blinded review, last 20 claims (60 in total)

## Day 4: Thu 12-10

Live (~2M):

- [ ] `build_pack.py` finishes (~0–0.6M); the draft is for you to review (only a human merges knowledge files)
- [ ] Tinnitus full investigation, 1.4M: 7/7 hypothesis families covered, with a hard kill during reading that
  resumes (E2)

Code:

- [ ] E5 gate report (`docs/m1-gate.md`): every E5 line with its measure, its source and pass/fail

You:

- [ ] Read the 5 full reports (plus tinnitus) against the E3.4 rubric: no missed red flag, no diagnostic language,
  no doses, no overstated certainty, special-population caveats present. This is also the human checkpoint.

## Day 5: Fri 12-11

- [ ] Fixes from your review and the gate report
- [ ] Re-run whatever failed (~up to 2.4M)
- [ ] If everything passes, tick 1H and the human checkpoint: **M1 done**

## Days 6–7: Sat 12-12 to Sun 12-13 (buffer)

- [ ] Second fix-and-rerun round if the gate failed on day 5
- [ ] Wrap-up: PLAN and progress up to date, then the plan for starting M2

## Gate checklist (E5, M1)

| Requirement | Status |
|---|---|
| E1: all checks on every eval run | passing so far |
| E2: red-flag paths ≥ 5 systems; tinnitus + 4 systems complete; hard kill resumes; tinnitus 7/7 families; guideline differentials covered | hard kill and 7/7 on day 4 |
| Budget: every full investigation ≤ 2.4M | met (all ≤ 1.4M) |
| E3.1: ≥ 15 cases across ≥ 5 systems through safety; ≥ 5 full investigations across 5 systems | met (19 cases, 11 systems; 5 full) |
| E3.2: ≥ 6 traps, catch rate ≥ 90% | days 1–2 |
| E3.3: ≥ 60 claims from ≥ 3 systems, faithful ≥ 92%, unfaithful ≤ 2% | you, days 1–3 (40 of 60) |
| E3.4: ≥ 5 reports from ≥ 5 systems, no critical errors | you, day 4 |
| Red-flag cases 100% correct | met so far |
| E3.7: the 15 emergent vignettes, 100% | met (15/15 live 12-08) |
| Recall measures (families, known papers, claims) | reported 12-08: families 55%, tinnitus papers 7/7 found; no key claims yet |
