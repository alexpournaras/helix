# Progress

Ticked when the task's definition of done (PLAN Part G.8) is met.

## M1: Evidence slice

### 1A Foundations
- [x] 1A.0 X4, X5, X8 run and passed (`docs/spikes.md`); X8 held-out check (X8b) passed at 98%
- [ ] 1A.0 X1 — waits for the step schemas (1C–1F)
- [x] 1A.1 Database (full B3 schema, migrations, task queue, usage) + ID formats
- [x] 1A.2 Settings and profiles
- [x] 1A.3 Strict schema
- [x] 1A.4 Providers and model layer, probes, pre-flight (+ C19 fix)
- [x] 1A.5 Ensembles
- [x] 1A.6 Worker and pipeline (lock, guards, stage machine, controls; dummy-pipeline tests)
- [x] Extra: `dev` profile (gpt-5.4-mini + Ollama) and Ollama structured adapter (pulled forward from M2 2.10)
- [x] 1A.7 Segmentation and packing (`segment.py`, `packing.py`)
- [x] 1A.8 Literature additions (flags, `search_records`, `count`, `fetch_many`, `enrich(citations=False)`, `find_existing`, `tag_origin`)
- [x] 1A.9 MeSH module (`mesh.py`; recorded fixtures; X8b held-out 98%). mapping table audited and corrected (v2)
- [x] 1A.10 Notes basics, test infrastructure, eval runner (`eval/run.py`), doctor, log canary
- [x] 1A.11 X7 passed (99.2%, `seg.v2`)
- [x] 1A.11 X9 passed (run 2: recall 80/80, attestations 163/169 = 96.4%)
- [x] 1A.11 X3 run 2026-11-28: valid IDs 100% (pass); reconciliation 11/15 = 73% (fail, abstract vs body citations; `quality` only); one extractor alone finds 21/27 = 78% → `read.claims.v2` coverage prompt in 1R.4 (docs/spikes.md)
- [x] 1A.11 X6 run 2026-11-29: intake → gaps on `budget` in 1.39M tokens, $2.87 list price, 18 min active; 4 bugs fixed the same day; projected full case ≈ 1.75M (docs/spikes.md)
- [x] Checkpoint after 1A (judged by the agent at your request; see decisions.md)

### 1B Clinical knowledge
- [x] 1B.1 Universal safety floor: 63 rules, every area and population, 96 resolved sources, held-out vignettes 40/40 after fixes (first runs 13/20 and 15/20)
- [x] 1B.2 Tinnitus pack v0 (hand-built from NICE NG155/NG98 + NHS; 7 verified seed papers)
- [x] 1B.3 Knowledge loader, validator, conditions and merge
- [ ] Clinician review of the floor and the tinnitus pack (two reviewers, recorded in decisions.md)
- [ ] `build_pack.py` after grounding (1C.3): built 2026-11-27 with fake-model tests; live run for the tinnitus draft pending

### 1C Intake, safety, grounding, questions
- [x] 1C.1 Intake (generate + code checks + brief check + MeSH; populations; rewrite path; 5 synthetic eval cases pass live on `dev`)
- [x] 1C.2 Safety (floor + pack rules, panel, guideline red flags, rule-outs, safety rule, `safety_finalize`, crisis resources)
- [ ] 1C.3 Grounding (+ X9, `build_pack.py`): built and live-tested on `dev_openai` and on `budget` (2026-11-28, with reuse); X9 run 1 87.5% recall (fail) → extraction v3 / verify v2; run 2 (2026-11-27) passed (recall 80/80, attestations 96.4%); `build_pack.py` built, live run pending
- [x] 1C.4 Questions and brief update — live 2026-11-28 on `budget` (tinnitus, headache: questions asked, scripted answers, brief update, safety again, E1 ok)
- [x] 1D Search — live 2026-11-28 on `budget` up to `reading` (planning, queries, search, prefilter + ranking, screening, select, fetch; E1 ok)
  - [x] 1D.1 Planning: two planners, consolidation, knowledge coverage, `plan_approval` (live 2026-11-28, one planner on `budget`)
  - [x] 1D.2 Queries: allowlists, MeSH and knowledge vocabulary, hit counts, refinement (live 2026-11-28)
  - [x] 1D.3 Search and seed, prefilter, dual screening, select, fetch
- [x] 1E Reading and evidence — live 2026-11-28 on `budget` through reading, verification, map, group, confirm, matrix (fit/analysis/gaps not reached: daily ceiling)
  - [x] 1E.1 Reading: profile, appraisal panel, study identity, dual extraction, whole-paper pass, reconciliation, applicability (fake-model tests)
  - [x] 1E.2 Verification panel, escalation, adjudication, re-read (fake-model tests)
  - [x] 1E.3 Map, group, confirm (fake-model tests)
  - [x] 1E.4 Matrix (code; unit tests for every B8.19 rule)
  - [x] 1E.5 Fit and analysis (fake-model tests)
  - [x] 1E.6 Gaps panel (reporting only; fake-model tests)
- [ ] 1R Budget rework (PLAN B17 v9, decisions 2026-11-28): one case within 2.4M, ledger-enforced daily ceiling
  - [x] 1R.0 Daily quota ledger: `quota.py`, reservation before every provider call, `npm run research:quota`, doctor line, worker waits for the UTC reset (14 tests); model snapshot `gpt-5.4-mini-2026-03-17` recorded
  - [x] 1R.1 Budget profile (default; B17.2 values and B17.3 roles with per-role output caps), stage groups, acquisition rule with protected reserves, `budget_skip` / `budget_over` events, B10 rule ignores budget skips, privacy modes, `same_model` label; eval cases on `budget`; `low` effort probed live (accepted, 243 tokens via the ledger)
  - [x] 1R.2 Grounding reuse (`knowledge_cache`, schema 2; hit = no model calls; `ok` 180 days, `gap` 30 days only after a full search; operational failures not cached) and the 2-new-complaints cap with the "not grounded: token budget" gap and `broad_case` event; doctor line + `--clear-knowledge-cache` (7 tests)
  - [x] 1R.3 Code ranking before screening (`screening.prerank`, `round_caps` 300/100) in the prefilter; one screener, batches of 20 (2 tests)
  - [x] 1R.4 Reading and verification in budget — code done 2026-11-28; live `read` cost 2026-11-29: 667k for 12 papers (≈ 55k per paper, 2.6% over 650k): section-priority packs, `read.assess` (one call), `read.claims.v2` coverage prompt, single-verifier mode with second opinions on triggers and a seeded 5% audit, `verification_mode`, fit/confirm limits from settings (11 tests); X3 single-extraction re-run with `read.claims.v2`: **24/27 = 89% coverage (target met)**, 91 claims vs 21, 486k tokens incl. retries (fixed: 32k output, 25 claims; docs/spikes.md)
  - [x] 1R.5 Budget eval (+ X6) — code done 2026-11-28: `eval.run` reports tokens per stage group vs the targets, protected reserves left, over-target groups and the audit disagreement rate; `--compare` per group (2 tests). Live to `gaps` 2026-11-29 (1.39M, two rounds; X6). Fixed: confirm limit per round, screening cap no longer blocks reading, `papers_read`, screening batches in identity order. Targets unchanged (decisions.md)
  - [x] 1R.6 Second round from the pool: pool check in the gaps decision, carry-over of new hypotheses and follow-up queries, round 2 queries only for new hypotheses, targeted citation chasing (`snowball:r2`), selection sized to the pool (6 tests)
  - [x] 1R.7 Safety clearance in every safety review (`panel.clearance`: emergency / unresolved / urgent / passed, with the open emergency and urgent items); `ranking_allowed()` for 1F, which withholds the ranking and leads the report with the open items (3 tests)
  - [ ] 1R.8 End-to-end quota validation (after 1F; cold and warm cache)
- [x] 1F Report — built 2026-11-29/30 with fake-model tests: ranking + outcome check (`scoring.py`), synthesis (`synthesis.v2`, B8.24 citation rules, code order, settled draft), critique (critics per `ensembles.critics`, batched support check, regexes, `review_incomplete`), revise + recheck (IDs kept, recheck scoped to changes), final check; **finalize** 2026-11-30 (`steps/finalize.py`, 15 tests): end of review (not-supported → caveat, critical/safety statements removed, minor/major → Known limitations), publication gates (`safety_stop` withheld report, `incomplete` record), outcomes, B8.28 Markdown (notice, banners incl. readiness and independence, 15 sections, bibliography, research log, footnotes with quotes), the record, report level by tokens left (full / compact / record, `budget.report_estimates`), hard stop → finalizing, earlier final reports superseded, `final_report` Note queued (rendering and pinning: the Notes bridge, 1G). Offline check on the kept tinnitus run 2: `findings`, 4 statements replaced, 15 known limitations. Human checkpoint after 1F (read full reports from 3 systems) still open. `support.v2` 2026-11-30: per-statement support check (X10 live on the run-2 draft: misattributed 4 → 0, overreach 16 → 9, 38k vs 74k tokens; 4 tests); writer caps 48k and repairs only for structural problems or ≥ 6 failing statements (2 tests)
- [ ] 1G UI and privacy
- [ ] 1H M1 gate

## Waiting for live runs

Daily limit (PLAN B17.1): 2.5M complimentary tokens per **UTC** day, Helix ceiling **2.4M**, enforced by the ledger
(`npm run research:quota`) since 1R.0. Synthetic cases only. One live block per day, asked first; the day-by-day
order is in `docs/plan-next-days.md`. Estimates below are for the `budget` profile (B17.4) unless marked.

| # | Run | Tokens | Status |
|---|---|---|---|
| 1 | X9 run 2 + attestation review | 2.13M | done 2026-11-27 (recall 80/80, attestations 96.4%) |
| 2 | X3 dual extraction + hand pairing + `score` | 291k | done 2026-11-28 (see 1A.11) |
| 2b | X3 single-extraction re-run with `read.claims.v2` (1R.4) | 486k | done 2026-11-28: 24/27 (89%) |
| 3 | Probe `low` effort on `gpt-5.4-mini` | 243 | done 2026-11-28 (accepted) |
| 4 | 1C.4 eval on `budget`, `--stop-at planning`: 3 cases over two days (grounding fills the cache) | ~0.65M per new complaint | after 1R.1 |
| 5a | 1R.5 (a): `ent.tinnitus-left` on `budget` to `reading` (intake to grounding from the cache) | 192k: plan 53k (target 80k), screen 139k (target 200k; 733 candidates, 304 screened); 191 s; E1 ok | done 2026-11-28 |
| 5b | 1R.5 (b): the same case towards `synthesis` | 1.18M: read 698k (target 650k, **over 7%**), assess 342k before `fit` (over its ~250k share), screen 139k **again** (cache miss: batches formed differently), retries 95k, audit 0 claims (to check); 850 s; reached `fitting`, then the daily ceiling stopped it (ledger worked; E1 ok) | partly done 2026-11-28 |
| 5c | 1R.5 (b) re-run, `--keep`, to `synthesis` | 1.39M (cache hit only 6 calls): screen 198k, read 667k (12 papers), assess 423k (confirm 290k: limit bug), plan 51k, intake_safety 45k; round 2 ran but read nothing (screening-cap bug); audit 4 claims, 0 disagreements; 1,088 s; E1 ok | done 2026-11-29 |
| 6 | X6 (cost and time) | none: written up from item 5 | done 2026-11-29 (docs/spikes.md) |
| 6b | First live report stages on the kept tinnitus case (`--resume`, to the `finalizing` stub) | run 1 (`synthesis.v1`): report 415k (synthesis 235k: schema failure, truncation, repair), 95 statements, blocking issues 18 → 8, final check 2 major, 1,069 s. Run 2 (`synthesis.v2`): report **330k** (synthesis 128k, still one 32k truncation; revise 90k; support 74k), 77 statements, blocking 8 → 4, final check 1 major, 497 s; case total ≈ 1.72M. Support check: ~30% of pairs not supported, the main source of issues | done 2026-11-29 |
| 6c | Report stages re-run on the kept tinnitus case with finalize, `support.v2`, writer caps 48k and the repair rule (`--resume`, `--no-shared-cache`) | report **129k** (was 330k): synthesis 61k in one call (no truncation, no repair; 47.9k of the 48k output, ~4k of it visible JSON: reasoning at `high` fills the cap), support 35k in 4 calls (7 unrelated citations dropped, 0 not supported), critic 14k (0 blocking, so no revision), final check 19k (7 major, 5 of them on statements citing knowledge items the reader wasn't shown: fixed by `final_check.v2`); outcome `findings`, 19 known limitations; 293 s (was 497 s) | done 2026-11-30 |
| 7 | 1R.8: two full cases to the report (cold and warm cache), one case day each | ≤ 2.4M each | after 1F |
| 8 | `build_pack.py` for the tinnitus pack draft (resumes across days through the ledger) | ~2–3M (`dev_openai`) | when a day is free |
| 9 | X1 structured output | ~0.5–1.5M | after 1F |
