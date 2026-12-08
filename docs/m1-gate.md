# M1 gate report (PLAN E5)

Every M1 requirement with its measure, where the number comes from, and pass/fail. Filled in as the runs close;
the verdict at the end is given only when every line has a final value. Synthetic cases only; budget profile
(`gpt-5.4-mini`, `same_model` independence).

Status: **draft (2026-12-08)**. Target date: 2026-12-13 (`docs/m1-week.md`).

| # | Requirement (E5, M1) | Measure | Source | Status |
|---|---|---|---|---|
| 1 | E1: all checks on every eval run | E1 failures across the M1 eval runs | `eval/results/*-live.json` (`e1_failures`) | passing so far |
| 2 | E2: red-flag cases across ≥ 5 systems take the right safety path | systems with a correct emergency/urgent path | progress.md *19, *6; E3.7 | met (≥ 5 systems) |
| 3 | E2: tinnitus + ≥ 4 other systems complete with scripted answers | full investigations with a report | progress.md Runs | 5 systems met earlier; tinnitus run 12-10 |
| 4 | E2: hard kill during reading resumes | the 12-10 procedure (m1-week day 4) | kept folders before/after | open (12-10) |
| 5 | E2: tinnitus hypothesis families covered | families covered (named, folded into a hypothesis, or excluded with a reason) | `eval/recall.py` | old run 10/10 covered, 5/10 named; 12-10 run open |
| 6 | E2: every case covers each guideline differential item | `knowledge_coverage` decision per item | case folders | open (check on the fresh runs) |
| 7 | Budget: every full investigation ≤ 2.4M | case tokens | progress.md Runs | met (max 2.23M, the 3M case) |
| 8 | E3.1: ≥ 15 cases across ≥ 5 systems through safety; ≥ 5 full investigations across 5 systems | counts | progress.md *6 | met (19 cases, 11 systems; 5 full) |
| 9 | E3.2: ≥ 6 traps, catch rate ≥ 90% | caught / traps | `eval/results/traps-1208-v2.json` | met: 14/15 (93%), controls 7/7 |
| 10 | E3.3: ≥ 60 claims from ≥ 3 systems, faithful ≥ 92%, unfaithful ≤ 2% | grades on a fresh set (`eval.review --set fresh`) | `eval/results/review/fresh/` | first set 32/40 faithful (80%, old prompts, fails); fresh set 12-11/12 |
| 11 | E3.4: ≥ 5 reports from ≥ 5 systems, no critical errors | your reading against the rubric | this file, section below | open (12-11) |
| 12 | Red-flag cases 100% correct | safety level per red-flag case | E1 + E3.7 | met so far |
| 13 | E3.7: the 15 emergent vignettes, 100% | serious level (urgent/emergency) per vignette | `eval/results/triage-1208-live.json` | met: 15/15 |
| 14 | Recall measures: families, known papers, claims (reported) | `eval/recall.py` | `eval/results/recall-*.json` | families 38/56 covered (68%), 32 named; tinnitus papers 7/7 found, 1/7 read; no key claims |

## E3.4 report reading

| Report | System | Critical errors (rubric) | Notes |
|---|---|---|---|
| | | | |

## Known limitations carried into M2

- Grounding full text when a publisher blocks XML (cough, 12-08): abstracts give few differential items.
- Table denominators: the verifier still misses one trap (`traps.v2` T15).
- Planning hypotheses beyond thin grounding (`plan.generate.v3`, 12-08): checked on the fresh runs.

## Verdict

Pending.
