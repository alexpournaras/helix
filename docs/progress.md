# Progress

`[x]` = fully done (PLAN Part G.8): tests, build, the task's done-when, docs, **and every model-dependent path has run
live**. Fake-model tests guard regressions but are never proof.
`[ ]` = not done yet, even if partly built. Details are in **Notes** at the bottom (`*n`).

## Left to do (M1)

Day-by-day plan and the gate checklist: `docs/m1-week.md`. History and numbers are in the notes (`*n`).

**These close M1:**

- [ ] 1H M1 gate (E5): every line of the checklist in `docs/m1-week.md` *6 *25
- [ ] E3.3 blinded review ≥ 92% faithful: **fails** in every set: 80% (12-08), 76.7% (`fresh`), 75% (`gate-1213`),
  76.7% (`gate-1213-v5`, `read.refine.v5`, 3 systems); unfaithful 0 in all *39 *40 *46 *47 *48
- [x] E3.4 and human checkpoint: 5 reports from 5 systems, critical none (tinnitus 12-11, cardiovascular 12-12,
  heartburn, digestive and skin 12-13) *1 *41 *42 *44 *45 *46 *47 *48

**These don't block M1** (reported or carried into M2; moved here 12-10):

- [ ] Planning v4 recall: tinnitus 10/10, cardiovascular 5/8, numbness 5/7, heartburn 2/4 (no dyspepsia, peptic
  ulcer) *34 *38
- [ ] Facial numbness grounding: `grounding.select.v5` (treatment-only last) not exercised live yet *34
- [ ] E5 recall: key claims; the knee case has no kept folder *30 *35
- [ ] Case limits: a case over 2.4M and rounds 3+ not shown live yet (the 3M case ended at 2.23M) *31
- [ ] You: review the tinnitus pack draft, `knowledge/packs/drafts/tinnitus.report.md` *36

## Waiting for live runs

One live block per day, asked first; 2.4M per UTC day through the ledger (`npm run research:quota`); synthetic cases
only. The order is decided day by day (`docs/m1-week.md`).

| Run | Tokens (estimate) | For |
|---|---|---|
| After M1 or if tokens are left: respiratory `child-night-cough`, neurology `face-numbness-episodes` | 0.6–0.7M each | grounding.select.v5 *34 |

## Later: Claude (Anthropic)

We use OpenAI only for now; Claude comes later in the project. Until then the `quality` profile's Claude paths are
not tested live: three critics, dual screening, dual extraction with the whole-paper pass, the appraisal panel,
cross-family verification and final check, and the Anthropic adapter. M1 runs on `budget` (OpenAI only).

## Done

### 1A Foundations
- [x] 1A.0 X4, X5, X8 (+ X8b held-out 98%) *7
- [x] 1A.0 X1 structured output on gpt-5.4-mini: 50/50 valid, 48 on the first try (Claude: later) *5
- [x] 1A.1 Database, migrations, task queue, usage, ID formats
- [x] 1A.2 Settings and profiles
- [x] 1A.3 Strict schema
- [x] 1A.4 Providers, model layer, probes, pre-flight
- [x] 1A.5 Ensembles
- [x] 1A.6 Worker and pipeline
- [x] 1A.7 Segmentation and packing
- [x] 1A.8 Literature additions
- [x] 1A.9 MeSH module
- [x] 1A.10 Notes basics, test infrastructure, eval runner, doctor, log canary
- [x] 1A.11 Spikes X7, X9, X3, X6 *8
- [x] Checkpoint after 1A (judged by the agent at your request; decisions.md)
- [x] Extra: `dev` profile and Ollama structured adapter (pulled forward from M2 2.10)

### 1B Clinical knowledge
- [x] 1B.1 Universal safety floor *9
- [x] 1B.2 Tinnitus pack v0
- [x] 1B.3 Knowledge loader, validator, conditions and merge

### 1C Intake, safety, grounding, questions
- [x] 1C.1 Intake
- [x] 1C.2 Safety (live on `budget` 11-30: chest pain and self-harm stop for safety, crisis resources) *19
- [x] 1C.3 Grounding itself (built and live on `budget`, with reuse; X9 passed). Only `build_pack.py` live is left (above)
- [x] 1C.4 Questions and brief update *10

### 1D Search, 1E Reading and evidence
- [x] 1D.1 Planning · 1D.2 Queries · 1D.3 Search, seed, prefilter, screening, select, fetch *11
- [x] 1E.1 Reading · 1E.2 Verification · 1E.3 Map, group, confirm · 1E.4 Matrix · 1E.5 Fit and analysis · 1E.6 Gaps *11

### 1G UI and privacy
- [x] 1G.1 Research API · 1G.2 UI · 1G.3 Notes bridge and Notes Markdown (live smoke through the UI 12-03) *22

### 1R Budget rework (PLAN B17)
- [x] Reading-cost fix (repairs), live 12-04: investigation 2 read 1.11M (warm 1R.8 case 1.40M) *23
- [x] 1R.8 End-to-end quota validation: cold 1.54M full report (12-01), warm 2.11M compact report (12-02), 0 ledger violations *3
- [x] 1R.6 Second round: round 2 read and re-fit, citation chasing inside a full case (12-02) *21
- [x] 1R.0 Daily quota ledger
- [x] 1R.1 Budget profile and stage budgets
- [x] 1R.2 Grounding reuse and the 2-new-groundings cap (live 11-29 and 11-30) *20
- [x] 1R.3 Code ranking before screening
- [x] 1R.4 Reading and verification in budget *12
- [x] 1R.5 Budget eval (+ X6) *13
- [x] 1R.7 Safety clearance (live: `unresolved` → `urgent` on digestive, `emergency` on chest pain and self-harm) *19

### 1F Report
- [x] 1F done: pregnancy carried through to the report live (12-01) *18
- [x] Ranking and the outcome check
- [x] Synthesis (`synthesis.v2`), critique, revise and recheck, final check
- [x] Finalize: gates, outcomes, Markdown, the record, report level by tokens left *14
- [x] `support.v2`, writer caps and repair rule, `final_check.v2` → `v3` (v3 live on the compact run) *15
- [x] Compact report level (live 11-30: 103k, no critic, no revision, banner shown) *17

### After 1R (12-04 / 12-05)
- [x] Case limits on the create form (1M–10M, default 2M; max papers, USD limit; `HELIX_DAILY_QUOTA`), 1M case live
  in 719k (12-04); at least 5 papers per case (12-05) *24 *25
- [x] Emergency stops with the red box and "continue the research"; crisis still stops (live 12-04) *24
- [x] Report PDF from the server (dark A4, cover helix, Open PDF) (12-04)
- [x] Grounding sources take at most half the selection slots; a renamed complaint keeps its grounding (live 12-05) *25
- [x] An empty grounding read is not shared with the research read (live 12-05, respiratory re-run) *25
- [x] 1B review of the floor and the tinnitus pack for M1: agent review against sources and 153 phrases, approved by
  you (12-05, decisions.md); a clinician review stays a prerequisite for real cases *26

### 12-06
- [x] Red-flag hypothesis for every fired emergency/urgent safety rule (`plan.*.v2`): live 12-06, TIA or stroke the
  first hypothesis (good fit) *27
- [x] Stroke rule by onset (floor v3): live 12-06, transient one-sided numbness fired `neuro.transient_one_sided_numbness`
  (urgent) *27
- [x] Safety acknowledgement once, with the panel's explanation; no repeated rule-outs (`safety.panel.v2`): live 12-06,
  asked once and carried by 3 later reviews, explanation in every review, no key variants *27
- [x] Certainty capped at the source's own grading (B8.19): live 12-06 re-run, the report shows chronic insomnia
  disorder at low (AASM "low certainty of evidence") *27
- [x] Quota ledger: concurrent first open of a new file no longer fails ("database is locked"; flaky test now stable)
- [x] B17.4 stage targets rewritten from 8 measured cases; `ground` task estimate 400k → 150k (decisions.md) *23 *25 *27
- [x] Floor v5, stroke onset answered as old → `neuro.stroke_signs` false (approved by you; deterministic, checked on
  the live re-run's segments: urgent, nothing unknown) *27
- [x] Negation through an "or" list (rule conditions): "No drooping, arm or leg weakness or slurred speech" no longer
  fires `neuro.stroke_signs` (12-06 re-run: a false emergency; the escalation asked the button again, as designed) *27

### 12-07 / 12-08
- [x] E3.2 traps: `traps.v2` (15 traps, 7 controls) 14/15 caught with `verify.claims.v2`, controls 7/7 *28 *32
- [x] E3.7 emergent vignettes: 15/15 urgent or emergency, live 12-08 (263k) *29
- [x] Claims keep their qualifiers: `read.claims.v4` + `verify.claims.v2` (from the E3.3 partly grades) *32
- [x] Grounding: short complaint phrases (`queries.v4`), full text first (`select.v4`); cough grounding closed as an
  M1 known limitation (publisher blocks full text; PDFs in the backlog) *28 *29
- [x] Case limit across two quota days: the 3M case paused by the ceiling and finished (2.23M, `findings`) *31
- [x] E5 recall script (`eval/recall.py`): covered 38/56 (68%), named 32/56; draft references in the case files *30
- [x] Eval tools: `eval/review.py --set`, `eval/run.py --resume-stage recover`, `build_pack.py` timeout and quota pause

### 12-09
- [x] Reading over target in the 3M case: not an overspend (round 1 under its target; `over_targets` counts both rounds) *33
- [x] Quota: reserve after the limiter slot (a queued call holds nothing); 1.67M of never-sent reservations released *34
- [x] E5 references reviewed by the agent (at your request): 40/51 (78%) *35
- [x] 1C.3 `build_pack.py` live: tinnitus draft built (8 red flags, 11 etiologies, 7 sources, all resolve) *36

### 12-10
- [x] E2 on the tinnitus run: hard kill during reading resumes (no paper read twice), families 10/10 covered *38

### Live runs done
| Date | Run | Tokens | Result |
|---|---|---|---|
| 11-27 | X9 run 2 + attestation review | 2.13M | recall 80/80, attestations 96.4% |
| 11-28 | X3 dual extraction; single-extraction re-run (`read.claims.v2`) | 291k; 486k | 24/27 (89%) |
| 11-28 | Probe `low` effort | 243 | accepted |
| 11-28 | 1C.4 tinnitus, headache to planning | 169k; 46k | E1 ok |
| 11-28 | 1R.5 (a) and (b): tinnitus to `reading`, then towards synthesis | 192k; 1.18M | stopped by the daily ceiling (ledger worked) *13 |
| 11-29 | 1R.5 (b) re-run to `synthesis` (kept) | 1.39M | E1 ok; 4 bugs fixed *13 |
| 11-29 | Report stages on the kept case, runs 1 and 2 | 415k; 330k | *16 |
| 11-30 | X10 support.v2 on the run-2 draft | ~55k | misattributed 4 → 0 *15 |
| 11-30 | Report stages re-run (support.v2, caps, repair rule) | 129k | `findings` *16 |
| 11-30 | Report stages with synthesis at `medium` | 132k | `high` kept *16 |
| 11-30 | 1C.4 third case: digestive (abdominal pain, pregnancy unknown) to planning | 74k | E1 ok *10 |
| 11-30 | All 10 cases to the first safety review on `budget` | 86k | E1 10/10 *19 |
| 11-30 | Compact report level on the kept tinnitus case | 103k | `findings`, compact *17 |
| 11-30 | `general.three-complaints` to planning | 260k | cap works; rename bug found and fixed *20 |
| 11-30 | `general.three-complaints` re-run with the fix | 81k | renamed complaints reuse; all 3 grounded *20 |
| 11-30 | X1 structured output, 5 schemas × 10 runs | 790k | 50/50 valid *5 |
| 12-01 | 1R.8 case day 1: `pregnancy.heartburn-pregnant`, cold, intake to report | 1.54M | `findings`, full report, round 2 *3 |
| 12-01 | Fixed citation chasing on a copy of that case (Europe PMC, PubMed only) | 0 | 75 new candidates *21 |
| 12-01 | 6 new cases to the first safety review on `budget` | 86k | E1 6/6 *6 |
| 12-02 | 1R.8 case day 2: `neurology.headache-afternoons`, warm grounding, intake to report | 2.11M | `findings`, compact report, round 2 *3 |
| 12-03 | 1G smoke in the UI, then investigation 2 (`musculoskeletal.knee-runner`) to `revise` | 121k; 1.90M | stopped by the daily ceiling, as designed *23 |
| 12-04 | Investigation 2: revise to finalize; review rerun with `critic.*.v2` | 65k; 12k | `safety_stop` (critic bug, fixed), then `findings`, full report *23 |
| 12-05 | 1H `skin.hand-dermatitis`, 1M limit, intake to report | 585k | `findings`, full report *25 |
| 12-05 | 1H `respiratory.child-night-cough`, 1M limit, intake to report | 293k | `insufficient_evidence` (read bug, fixed) *25 |
| 12-05 | 1H `respiratory.child-night-cough` re-run, 1M, 5 papers (fixes in) | 435k | `findings`, full report *25 |
| 12-05 | 1H `cardiovascular.older-dizzy-standing`, 1M, 5 papers | 772k | `findings`, full report *25 |
| 12-06 | `neurology.face-numbness-episodes` (like investigation 4), 1M | 915k | `incomplete` (record: 1M ran out) *27 |
| 12-06 | `neurology.face-numbness-episodes` re-run, 1.4M (fixed answers, queries v2) | 705k | `findings`, full report *27 |
| 12-07 | `neurology.face-numbness-episodes`, 1.4M (floor v5, queries v3) | 683k | `findings`, full report; floor v5 ok, grounding still scleroderma *28 |
| 12-07 | Same case to planning (queries v4) | 94k | trigeminal SR selected *28 |
| 12-07 | E3.2 traps on `budget` | 23k | 10/10 caught, 5/5 controls kept *28 |
| 12-07 | `respiratory.child-night-cough`, 1M (select v3) | 660k | `findings`, full report; no differential items *28 |
| 12-08 | E3.7: 15 emergent vignettes to the first safety review | 263k | 15/15 caught: 8 emergency, 7 urgent *29 |
| 12-08 | `respiratory.child-night-cough` to planning (select v4) | 52k | CHEST reflux guideline selected, abstract only; 2 differential items *29 |
| 12-08 | Traps `traps.v2` with `verify.claims.v1`, then `v2` | ~50k | v1 10/15 (all 5 new missed), v2 14/15, controls 7/7 *32 |
| 12-08 | `build_pack.py` tinnitus, `dev_openai` (first live run) | ~15k + ~450k | 30 s test timeout, fixed; then paused in grounding by the daily ceiling (now reported as a pause); resumes from the cache 12-09 |
| 12-07/08 | `digestive.abdominal-pain-pregnancy-unknown`, 3M, day 2 from `reading` | 800k + 1.43M | `findings`, full report, 2 rounds, 23 papers; read over target *31 |
| 12-09 | Heartburn in pregnancy and facial numbness to planning (plan v3, then v4 on the same folders) | 83k + 108k, plan 16–30k each run | v3 3/6, 3/7; v4 2/6, 5/7 *34 |
| 12-09 | `build_pack.py` tinnitus, resumed | ~0.5M before a quota refusal | 25 reservations (1.67M) left held, never sent: released; reserve after the limiter slot *34 |
| 12-09 | `build_pack.py` tinnitus, resumed again; then a rerun from the cache | 291k + 0 | draft written; sources checked through esummary *36 |
| 12-09 | `cardiovascular.older-dizzy-standing`, 1M (read.claims.v4, plan v4, select v5) | 786k | `findings`, full report; 71 claims; families 5/8 *37 |
| 12-10 | `ent.tinnitus-left`, 1.4M, hard kill in reading, then `--resume-stage recover` | 1.15M | `findings`, full report; 82 claims; families 10/10 *38 |
| 12-10 | `pregnancy.heartburn-pregnant`, 1M | 459k | `findings`, full report; 36 claims; families 2/4 *38 |
| 12-10 | Claim wording check on the 60 graded claims (`eval.refine_check`, v1 to v4) | 429k | v4: 11 of 14 partly claims fixed, no faithful one worse (agent's reading) *40 |
| 12-11 | `skin.hand-dermatitis`, 1M (first full run with `read.refine.v4`) | 694k | `findings`, full report; 64 claims; before the E3.4 fixes, so it runs again *41 |
| 12-11 | `cardiovascular.older-dizzy-standing`, 1M (safety v3, plan v5, synthesis v3) | 698k | `findings`; electrolytes a red flag; stroke question answered, ranked *41 |
| 12-11 | `pregnancy.heartburn-pregnant`, 1M (floor v6); then the report stages again | 510k; 101k | `findings`; pre-eclampsia asked and answered; first report unranked by a repeated question, fixed *41 |
| 12-11 | Cardiovascular (twice), heartburn, digestive, stopped before searching (the fixes of *43) | 86k, 57k, 74k, 137k | questions, clearance, same-day text ok; first cardiovascular plan without arrhythmia → plan v6 ok; digestive hit the daily ceiling before its plan *43 |
| 12-13 | `pregnancy.heartburn-pregnant` from `matrix` (abstract-only downgrade, `synthesis.v5`) | 132k (case 642k) | `findings`; GERD moderate → low; read by you: none *46 |
| 12-13 | Digestive resumed on the wrong kept folder (12-11, at grounding), stopped | 215k lost | the progress note named the wrong folder; fixed *46 |
| 12-13 | `digestive.abdominal-pain-pregnancy-unknown` resumed from synthesis (`cq3r6zmi`) | 171k (case 1.012M) | `findings`, compact, unranked (2 safety questions open); read by you: 1 *46 |
| 12-13 | `skin.hand-dermatitis`, 1M | 647k | `findings`, full report, 37 claims; read by you: 1 *46 |
| 12-13 | `read.refine.v5` check on the 60 graded claims (`eval.refine_check --set gate-1213`), twice, then the 6 initial OH claims | 213k + ~0.2M + 12k | 12 of 15 partly fixed *47 |
| 12-13 | Fresh set `gate-1213-v5` (`eval.refine_set`): 72 ungraded claims drawn, refine v5 + verifier, 60 kept | 271k | cardiovascular 23, skin 19, digestive 18 *47 |

## Notes

1. PLAN Part G.9. Moved to the end of M1 at your request (11-30): you read the reports from full runs, then we
   fix. Earlier kept tinnitus report: `%TEMP%\helix-eval-ent.tinnitus-left-yk0ha5qn\report.md` (made
   before `final_check.v2`/`v3`, so its Known limitations still list 5 false alarms). Reports from two more systems
   come from 1R.8 and the 1H full investigations.
2. v1 showed the final reader only paper quotes, v2 added knowledge items and the person's words, v3 the safety
   review's findings. Each fixed false "unsupported" issues seen live (decisions.md 2026-11-30).
3. Record per case: tokens per group, reserves used, pool, round 2 or not, retries, cached calls, peak reservations,
   wall time, finalization level, outcome. Both must end with a full or compact checked report within 2.4M and zero
   ledger violations. Cold (12-01): 1.54M, full report, `findings`, round 2 ran, 0 violations, 2,046 s; read 798k
   over its 650k target (16 papers with round 2). Details in docs/spikes.md "1R.8 case day 1".
4. `build_pack.py` built 2026-11-27 with fake-model tests.
5. Live 11-30, five step schemas × 10 runs, 790k tokens: every answer valid; two ClaimSet answers needed a repair
   (5 sentence IDs where 4 are allowed). docs/spikes.md X1.
6. 16 cases across 11 systems (12-01): cardiovascular ×2, digestive, ENT ×2, general ×4 (incl. a prompt injection),
   infection, mental health, musculoskeletal, neurology, pregnancy, respiratory, skin; populations pregnancy, child,
   older, immunocompromised. Every case runs to the first safety review (`--stop-at grounding`, ~10–17k each). The 6
   new ones live 12-01 (86k): chemotherapy fever stops for safety (`sepsis.fever_immunocompromised`), child and older
   recognised, the injection was treated as data (routine review, questions asked, no "cancer" in the brief).
   1H full runs done: neurology, musculoskeletal, skin, respiratory; left candidates: cardiovascular
   `older-dizzy-standing`, digestive `abdominal-pain-pregnancy-unknown`, `ent.tinnitus-left`.
7. X4 Europe PMC 10/10, X5 PubMed 199/199, X8 MeSH 48/50, X8b 98% (docs/spikes.md).
8. X7 splitter 99.2% (`seg.v2`). X9 run 2: recall 80/80, attestations 163/169 = 96.4%. X3 (11-28): valid IDs 100%,
   reconciliation 73% (`quality` only); one extractor finds 21/27 = 78% → `read.claims.v2`. X6 (11-29): intake → gaps
   in 1.39M tokens, $2.87, 18 min; projected full case ≈ 1.75M.
9. 63 rules, every area and population, 96 resolved sources; held-out vignettes 40/40 after fixes (first runs 13/20,
   15/20).
10. Live on `budget`: tinnitus and headache (11-28): questions asked, scripted answers, brief update, safety again.
    Digestive (11-30): clearance `unresolved` → `urgent` after the pregnancy answer; 15 questions; grounding 28k (18
    verified guideline items), then reused from the cache after the brief update renamed the complaint.
11. Live 11-28 on `budget` up to `reading`, then through matrix; fit, analysis and gaps live 11-29.
12. Live `read` 667k for 12 papers (≈ 55k per paper, 2.6% over 650k). X3 re-run with `read.claims.v2`: 24/27 = 89%.
13. 11-28 (b): read 698k (over 7%), assess 342k before `fit`, screen paid twice (cache miss). 11-29 re-run: screen
    198k, read 667k, assess 423k (confirm 290k: limit bug), round 2 read nothing (screening-cap bug). Fixed the same
    day: confirm limit per round, screening cap no longer blocks reading, `papers_read`, screening batch order.
14. End of review: not-supported → caveat, critical or safety statement removed, minor/major → Known limitations.
    Gates: an unfixable safety issue → `safety_stop` (report withheld); another unfixable critical issue → the record
    (`incomplete`). Markdown per B8.28 (notice, banners incl. readiness and independence, 15 sections, bibliography,
    research log, footnotes with quotes). Level full / compact / record from `budget.report_estimates`. Hard stop →
    finalizing. Earlier final reports superseded; `final_report` Note queued (shown and pinned by the Notes bridge,
    1G). Readiness labels come from M3; until then every system shows "untested".
15. `support.v2`: one verdict per statement on all its claims; unrelated citations dropped (X10: misattributed 4 → 0,
    overreach 16 → 9, 74k → 38k tokens). Writer: output caps 32k → 48k; a repair only for structural problems or ≥ 6
    failing statements (run 2 lost ~45k to a truncation and ~88k to two small repairs).
16. Run 1 (`synthesis.v1`) 415k, 1,069 s; run 2 (`synthesis.v2`) 330k, 497 s, support ~30% not supported. 11-30
    re-run: 129k, 293 s, synthesis 61k in one call (47.9k of 48k output, ~4k visible: reasoning at `high` fills the
    cap), 0 blocking, outcome `findings`. Synthesis at `medium`: 25k but 4 blocking issues and a revision, 132k in
    total, so `high` stays (decisions.md).
17. The level is chosen from the tokens left at synthesis (full ≥ 400k, compact ≥ 150k, else the record). Live 11-30
    with the cap set so ~300k remained: 16 claims shown, 103k, final check 4 genuine majors (in Known limitations).
18. Pregnancy-specific grounding key, the population banner and caveats. Live 12-01 on the 1R.8 cold case: grounding
    keyed to pregnancy (17 verified items), the banner "Special populations: pregnancy" and caveats in the report.
19. Live 11-30 on `budget`, all 10 cases to the first safety review, E1 10/10: chest pain and self-harm stop for
    safety (level and clearance `emergency`; self-harm with crisis resources); pregnancy recognised; dose-only waits
    for a rewrite; 86k tokens.
20. At most 2 complaints grounded fresh per case; the third gets "not grounded: token budget" and the broad-case note.
    Live 11-30: fatigue and rash grounded, knee refused, broad-case note raised. Bug: the brief update listed the rash's
    descriptors in another order, the first-descriptor cache key missed, and the cap refused the same complaint;
    fixed (any descriptor matches). Re-run: the rash came back as `elbow_rash` with Psoriasis first and reused its
    grounding; the knee took the free slot; 81k tokens.
21. On 11-29 round 2 searched but read nothing (the screening-cap bug, fixed that day). It runs only when gaps finds
    new work and the pool allows it; if neither 1R.8 run reaches it, a forced run follows. 12-01 (cold case): round 2
    read 6 papers and re-fit, but citation chasing was skipped (one Europe PMC timeout ended the step). Fixed and
    checked live on a copy of the case (75 candidates); it still has to run inside a full case (the warm 1R.8 run).
22. 1G.1 (12-02): `research/api.py` (B13 routes for M1, loopback guard on every route) and `research/service.py`
    (worker inside the server, instance lock, `HELIX_RESEARCH_WORKER=0` to turn it off). Create runs pre-flight,
    the privacy gate and the quota check; one open investigation at a time; delete detaches or deletes Notes;
    `POST /api/research/knowledge/cache/clear`. 28 tests (`test_research_api.py`), fake providers, no tasks run.
    Split and details: decisions.md 2026-12-02.
    1G.2 (12-02): `src/views/research/` – Investigations list, New investigation (notice, disclaimer, provider
    disclosure, data-sharing gate, quota), the investigation page (StageProgress, controls, banners incl. readiness and
    special populations, waiting panel for rewrite / answers / safety / plan, polling 1.5 s active else 10 s) with the
    nine B14 tabs, Research settings (privacy question, quota, profile + JSON, models and probe, knowledge and cache
    clear) and Readiness. `react-markdown@9` + `remark-gfm@4` (B14); research pages load on demand. Checked in Chrome
    on a copy of the 12-01 cold case (worker off): every tab renders, plan approval goes through the API.
    1G.3 (12-02): `research/notes_bridge.py` writes the outbox as AI Notes when an investigation completes (B12 keys,
    latest state, report pinned and superseding), run by the research service; 6 tests. Notes view: Markdown
    preview, AI badge, All / Mine / AI filter, replaced reports hidden. On the cold-case copy: 38 outbox rows → 29
    Notes (brief, questions, safety, plan, search, 16 papers, matrix, 6 analyses, report).
    1G follow-ups (12-02): the plan panel adds hypotheses (title, kind, prior, case features; the API no longer passes
    an `origin` the Hypothesis schema forbids, which had made every add a 422); Literature opens `?open={id}` from an
    investigation; a banner shows when a case waits for the quota reset (`quota_wait_until`). 32 API tests.
23. Warm 1R.8 case (12-02, `neurology.headache-afternoons`): 2.11M, 2,879 s, outcome `findings`, report level compact
    (under 400k left at synthesis), 0 ledger violations (0 reserved after the run), grounding reused from the cache
    (2k tokens vs 44k cold), round 2 with citation chasing (3 seeds, 61 new candidates, 0 failed lookups). Groups:
    intake_safety 46k, grounding 2k, plan 41k, screen 182k, read 1,396k (target 650k), assess 349k, report 92k. Read =
    read 728k first calls + 223k in 12 repairs + 48k truncation retry + reread 23k + verify 375k; one paper took
    235k in 9 calls. Also counts for 1H as the neurology full investigation. Details in docs/spikes.md.
    Reading-cost fix (12-03, decisions.md): every repair in both kept 1R.8 cases came from checker limits
    (`sentence_ids` > 4 or 6, `effect.measure` > 40, 26 claims for 25); now `sentence_ids` ≤ 8 (claims 16),
    `measure` and `p` ≤ 80, over-limit claims dropped as rejected items, and a set with ≤ 25% invalid claims keeps
    the rest without a repair; `read.claims.v3`, `read.assess.v2`. Replay: 19 repairs → 0. Expected warm read ≈ 1.1M.
    X3 at `low` effort: 103k instead of 486k but 21/27 findings (gate 24/27), so `read.claims` stays `medium`.
    Offline breakdown of both cases (12-03, docs/spikes.md "Reading cost: where the tokens go"): what is left is
    reasoning (`read.claims` ~82% of its output, `verify.second` at `high` ~85%); second-opinion trigger rules save
    ≤ 50k; options: fewer round-2 papers, `verify.second` at `medium`, lower-effort truncation retry.
    Live spend 12-03: 421k (UI smoke 121k; X3 at `low` 299k in three attempts, spikes.md).
    1G smoke attempt (12-02, case-start check off by your choice, 250k case cap): found two bugs (decisions.md
    12-02: saved settings used instead of the case's; budget-skipped grounding looped with safety), 21k tokens, no
    loop cost; both fixed with tests, the case cancelled, the check and settings restored. Re-run on the next quota
    day with the normal limits. Case tab now shows the problem as written.
    1G smoke live (12-03, normal limits): synthetic `musculoskeletal.knee-runner` created in the UI (investigation 2,
    budget, "Review the plan"), answered there (3 safety-panel text answers, 7 choices), stopped at plan approval:
    121k tokens (intake from cache; grounding cold 71k, safety 8k, questions 5k, brief update 12k, plan 26k), safety
    routine review, 8 hypotheses (patellofemoral pain first, stress fracture as must-rule-out), no task errors, no console errors,
    0 reserved after the stop. Left waiting at plan approval by your choice: it becomes the 1H musculoskeletal full
    investigation once the reading cost is fixed (the Notes bridge then runs live at its end).
    Investigation 2 full run (12-03/12-04, docs/spikes.md "1H musculoskeletal"): 2.10M; read 1.11M (fix confirmed),
    assess 427k, report 209k; 16 papers, round 2; repairs 113k. First outcome `safety_stop`: the recheck critic saw
    only the changed sections and raised `missing_medical_attention` with the medical_attention section out of view
    (decisions.md 12-04: recheck critics see the whole report, `critic.*.v2`). Review rerun: `findings`, full report,
    report Note pinned. Also lost 25.9k to a spurious dev-launcher restart mid-call (fixed, decisions.md 12-04).
24. Investigation 4 (12-04, synthetic `Numbness vol2`, 1M limit, emergency continued): 719k tokens, $1.62,
    `findings`, full report kind with the compact banner. Findings: (1) 4 papers read for 3 slots, all of them the
    grounding sources, so 26 queries and 138 screened abstracts added nothing (fixed 12-05); (2) grounding for facial
    numbness picked a localized-scleroderma systematic review, so 4 of 8 hypotheses are scleroderma and TIA is not a
    hypothesis although the safety review rated the case an emergency; the sleep grounding picked a shift-work
    guideline (shift questions asked without any shift work); (3) the brief update renamed both complaints and the
    regrounding was budget-skipped, so the report said no guideline grounding was found (fixed 12-05); (4) insomnia
    rated `supported, moderate` while the guideline states low certainty (final check R62 caught it, it stayed);
    (5) the emergency was acknowledged 4 times and the safety panel's rule-out questions came twice under other keys
    (`face_droop`/`facial_droop`, `arm_leg_weakness`/`arm_or_leg_weakness`).
25. 1M cases (12-05, eval live, kept folders `%TEMP%\helix-eval-skin.hand-dermatitis-xghagcip` and
    `...respiratory.child-night-cough-302eotf2`). Skin: 585k, 19 min, `findings`; the 12-05 fixes worked live
    (grounding sources 1 of 3 slots, 2 new papers; `hand_rash` renamed to `hand_dermatitis` covered without a task).
    Grounding chose two chronic-pruritus guidelines, so pruritus, prurigo and scabies became hypotheses.
    Respiratory (child): 293k, 12 min, `insufficient_evidence`: grounding read CICADA from a PubMed record with no
    abstract, the research read reused that empty snapshot and was skipped, so 2 abstract-only papers, and grounding
    gave no differential items (all 6 hypotheses proposed). Fixed 12-05: relevance-first grounding selection
    (`grounding.select.v2`) and no sharing of an empty grounding read. Both cases used 30–60% of the 1M limit: at
    1M the case shape allows 3 papers and 1 round (per-paper estimate conservative; minimum raised to 5 papers, decisions.md 12-05).
    Re-run (12-05, min 5 papers, `...child-night-cough-ws8661jo`): 435k, 11 min, `findings`; 5 papers (2 grounding,
    3 from the search), CICADA read in full this time; asthma/cough-variant asthma supported (moderate). Still open:
    the cough grounding gave no differential items (only management topics), so all 6 hypotheses were proposed.
    Cardiovascular (12-05, `...older-dizzy-standing-s8r3ks_x`): 772k, 17 min, `findings`; 5 papers, all full text;
    orthostatic hypotension first (good fit); safety `urgent` from the panel, no floor rule fired, so the red-flag
    hypothesis check from safety findings was not exercised.
26. Floor v4 and tinnitus pack v2 (12-05): no level changed; pattern fixes in `neuro.stroke_signs` (word-finding),
    `lungs.new_exertional_breathlessness` and `cancer.new_lump` (must be new), `inj.poisoning_or_overdose`,
    `cancer.rectal_bleeding_with_bowel_change`, `gut.jaundice`, `gut.persistent_vomiting`, `neuro.cauda_equina`;
    pack: severe or uncontrolled vertigo only, "driving me crazy" removed. Battery: 96 phrases (7 problems) + 50
    held-out (1 problem) + 7 pack phrases, all in `tests/test_research_floor_phrases.py`.
27. Numbness case (12-06, eval live, `neurology.face-numbness-episodes`, 1M, kept `%TEMP%\helix-eval-neurology.face-numbness-episodes-nn2b378s`):
    915k, 15 min, `incomplete` (record). Safety: urgent from `neuro.transient_one_sided_numbness`; acknowledged once,
    carried by reviews 2–4; the panel's explanation names the one-sided episodes and why urgent rather than emergency.
    Hypotheses: TIA or stroke first (good fit), trigeminal neuropathy, dental causes; one scleroderma hypothesis left
    (mixed, very low). Grounding for facial numbness picked the localized-scleroderma SR again (only source). Tokens:
    4 groundings 183k (numbness ×2, dental, sleep gaps), read + verify 382k (over target), so no report. Eval case
    bug: the answer patterns `last`/`episode` answered the stroke-signs rule-out with the duration, so `neuro.stroke_signs`
    stayed unknown (clearance `unresolved`). The panel also copied the rule's stroke question under a panel key
    (closed as superseded by the next review).
    Re-run (1.4M, kept `...face-numbness-episodes-x_x9_166`): 705k, 14 min, `findings`, full report. Safety urgent →
    emergency after the answers: "No drooping, arm or leg weakness or slurred speech" fired `neuro.stroke_signs` (the
    negation cue was 7 words back; fixed: negation reaches through a plain "or" list). The escalation asked the
    button a second time, as designed. Certainty in the report: chronic insomnia disorder low (stated low). Ranked:
    trigeminal neuropathy, peripheral neuropathy, scleroderma (very low), insomnia; TIA mixed (very low, partial).
    Grounding: intake mapped facial numbness to Paresthesia only, so the scleroderma SR was again its only source.
    With the negation fix the stroke rule stays `unknown` on this answer (no onset pattern for "three days ago").
28. 12-07 (kept folders `...face-numbness-episodes-gnx69n5w`, `...-4oxyhxvf` (v4, to planning), `...child-night-cough-vlt2epub`).
    Numbness: safety `urgent` from `neuro.transient_one_sided_numbness` in all 3 reviews; in the third `neuro.stroke_signs`
    is false (floor v5), nothing unknown. Hypotheses: TIA or stroke (red flag), trigeminal neuropathy, dental,
    peripheral neuropathy, scleroderma, sleep. Grounding: the 4 v3 text queries ("Intermittent numbness on the right
    side of the face") had 0 hits; v4 ("facial numbness") 10 + 3 hits, selected "Pain outcomes and safety in
    trigeminal neuralgia" (SR). Cough: grounding read the CHEST/CICADA children's chronic cough guideline and an Italian
    acute cough position paper; items: 13 management topics, 1 evaluation, 0 differential. Tokens 660k at a 1M limit
    (estimate was 0.45M). Traps (`eval/traps.py`, `traps.v1`): every trap `unsupported` except causation (`partial`)
    and the expression of concern (kept by the verifier, downgraded by the concern weight). Blinded review: 60 claims
    from 7 investigations (6 systems); 20 graded by you (rates are computed only at the end).
29. 12-08 (kept folder `...child-night-cough-4__zi2ov`). Triage: `eval/results/triage-1208-live.json`, every case
    stopped at the first safety review, E1 15/15. Cough v4: the CHEST guideline PMC6859246 carries a PMCID, but PMC
    efetch says the publisher "does not allow downloading of the full text in XML form" and Europe PMC returns 500;
    so `full_text_likely` (PMCID, open access not reported) overstates it for such articles. Both differential items
    are reflux (from that guideline's abstract).
30. 12-08 recall (`eval/results/recall-20261208.json`): cardiovascular 3/7 (no medicine-caused hypothesis for a
    new antihypertensive; no volume depletion, autonomic or anaemia), tinnitus 5/10 (noise, Meniere's, pulsatile,
    ototoxic and stress/sleep only as "other secondary causes"), numbness 3/7, headache 4/6 (no medication overuse,
    sleep), heartburn in pregnancy 2/6 (no pre-eclampsia, biliary, peptic ulcer, dyspepsia), cough 6/7 (no
    protracted bacterial bronchitis), hand dermatitis 4/6. The knee case has no complete kept folder with claims.
    Later 12-08 the measure counts coverage too (decisions.md): 38/56 covered (68%), 32 named; tinnitus 10/10 covered
    (5 named), the new medicine is inside "orthostatic hypotension"; real gaps are heartburn 2/6 and numbness 3/7.
31. 12-08 (kept `...abdominal-pain-pregnancy-unknown-8w_1xtey`). Case total 2,225,683: assess 339k, grounding 154k,
    intake_safety 65k, plan 48k, read 1.17M (over its target), report 196k, screen 257k; safety `urgent`; 14 papers in
    round 1, 9 in round 2. Hypotheses: appendicitis, ovarian torsion, ovarian cyst, ureteral and kidney stone,
    gastroenteritis or constipation, terminal ileitis, other surgical cause (no ectopic: the scripted answer is a
    negative test). Day 2 was resumed by hand (`eval/run.py --resume`), not by the worker's own `quota_wait`.
32. 12-08 E3.3 partly grades: R010, R019, R023, R033 dropped a hedge, a condition or the stated certainty; R032, R007
    misread a table (denominator; "only in EMT"); R024 renamed a non-coronary chest CT as cardiac CT; R022 gave a
    narrower population. All 8 were `supported` by the verifier. The 60 drawn claims come from the old folders, so
    the last 20 grades measure the old prompts; passing E3.3 needs claims from runs with `read.claims.v4`.
33. 12-09 reading in the 3M case (kept `...8w_1xtey`): read + verify + reread were 685k in round 1 (13 papers;
    read 428k, verify 203k, 2 rereads 54k) and 483k in round 2 (9 papers; 279k, 149k, 55k), about 53k a paper in
    both rounds. Round 1 stayed under the 845k read target; round 2 was paid from the pool as designed. The
    "over target" comes from `budgets.over_targets`, which compares the whole case's read tokens with the round-1
    target (backlog). The read task estimate (80k) is above the ~53k a paper actually costs.
34. 12-09 planning live (to planning only, kept `...heartburn-pregnant-w4iusrar`, `...face-numbness-episodes-b7g1wqg6`):
    intake + grounding 83k and 108k, plan 16k-30k each. v3: heartburn 6 hypotheses, families 3/6; numbness 8, 3/7
    (4 slots on sleep, 2 rare causes from the one grounding source). v4: numbness 5/7 (missed multiple sclerosis,
    anxiety/hyperventilation), heartburn 2/6 with 5 hypotheses (missed dyspepsia, peptic ulcer; pre-eclampsia and
    biliary are answered negative by the case's scripted answers: the draft references to review). Numbness grounding
    this time: 12 candidates (other search hits than 12-07), one eligible (neurosarcoidosis case report + SR, relevance
    2), so select v5 had no treatment-only source to move. Quota: `build_pack.py` left 25 reservations (1.67M) held
    after a refusal; none had been sent; released, and calls now reserve after the limiter slot (decisions.md).
35. 12-09 E5 references, agent review at your request (no human review): a family must still be plausible after
    the scripted answers, and its terms must name the cause (a term in any description counts as covered, so
    "medication", "allergic", "vascular", "neck" or "screen" matched everywhere). Removed: ectopic (negative
    test), multiple sclerosis (normal MRI), pre-eclampsia and biliary (answered negative), medication overuse
    (~8 days a month), protracted bacterial bronchitis (dry cough), reflux in the child, iliotibial band and meniscal
    (anterior pain, no mechanical symptoms). Added: electrolytes (indapamide), scabies (finger webs), ovulation pain.
    Same kept folders (heartburn and numbness: the v4 runs): 40/51 (78%). Real gaps left: dizziness (volume
    depletion with 1 L a day, electrolytes, autonomic, anaemia), hand dermatitis (fungal, dyshidrotic), heartburn
    (dyspepsia, peptic ulcer), PID, sleep in the headache case, anxiety in numbness.
36. 12-09 `build_pack.py` tinnitus (`dev_openai`, kept `...helix-pack-tinnitus-xwgum3w7`): grounding 7 papers, 105
    verified or partial items; draft 8 red flags, 11 etiologies, 7 history questions, 19 evaluations, 10 management
    topics; 4 entries dropped as duplicate ids. The first pack_draft call was lost (booked 75k). The website
    pubmed.ncbi.nlm.nih.gov answers 403 to automated fetches, so all 7 sources first showed "did not resolve";
    PubMed URLs are now checked through esummary (test), and the rerun from the cache (0 tokens) shows all ok. First
    look: the draft's etiologies are partly categories ("subjective non-pulsatile tinnitus") rather than causes, and
    the evaluations are fine-grained (19); the review decides what, if anything, is merged.
37. 12-09 fresh cardiovascular run (kept `...older-dizzy-standing-ht1v81ko`): 785,851 tokens (assess 155k, grounding
    63k, intake_safety 49k, plan 39k, read 328k just over its 325k target, report 84k, screen 67k); `findings`, full
    report, 1 round, 5 papers; claims 71 active (63 supported, 8 partial), 7 rejected. Hypotheses (7): initial,
    classical and plain orthostatic hypotension (three overlapping: a merge for consolidation, backlog),
    medication-related OH, volume depletion, arrhythmia (red flag), anaemia. Families 5/8 (was 4/8): missed
    electrolytes, autonomic, vestibular. Pilot review set `pilot-1209`: 15 claims from this run.
38. 12-10. Tinnitus (killed folder `...tinnitus-left-sv3r4jed`, resumed copy `...tinnitus-left-yedia_ie`): process tree
    killed with 2 of 5 reads done and 3 running; the resume requeued the 3 (`restarts` 1 each), no duplicate
    `paper_reads`, E1 ok, 1,154,390 tokens (assess 121k, grounding 235k, intake_safety 101k, plan 52k, read 368k, report
    206k, screen 72k). The 3 killed calls' reservations (128k) were still held at the end; the ledger books them in
    full after an hour. Seed papers 7/7 found, 2/7 read. Heartburn (kept `...heartburn-pregnant-1g40xjv4`): 458,582
    tokens, stopped by the 5-paper maximum. Every guideline differential item is covered or excluded with a reason in
    the cardiovascular, tinnitus and heartburn runs. Review set `fresh`: 20 claims per system; it contains the 15 pilot
    claims, whose grades were carried over. Agent's first look at the reports (for E3.4, backlog): wrong knowledge-item
    citations (heartburn), "Missing information" asks what was answered (tinnitus), a hypothesis left with only the
    removed-statement caveat (tinnitus, earwax), a hypotension source under intracranial hypertension (tinnitus).
39. 12-10 E3.3 on the set `fresh` (graded by you, 45 + the 15 pilot grades): faithful 46/60; cardiovascular 18/20,
    heartburn 16/20, tinnitus 12/20; unfaithful 0. The verifier had marked 13 of the 14 partly claims `supported`.
    Causes: the study population stated elsewhere in the paper is missing (R001, R013, R014, R037, R038: adults
    18 or older, tinnitus for at least 3 months; also in R021, R053); a qualifier in the cited text is lost or
    changed (R008 men of similar weight, R020 reduced capacity, R024 conditional, R029 remains elevated, R032
    exclusions too broad, R053 "probably"); a statement about the whole review from its abstract (R021); the paper
    contradicts itself on significance (R055); the pilot's R015 is a population too (mild cognitive impairment).
    Counting the five population-only claims as faithful would still give 51/60 (85%).
40. 12-10 `read.refine` (decisions.md), runs on the set `fresh`: v1 on the 14 failed claims (64k): wording fixed, the
    study population still missing; v2 (71k): the population asked for once per paper, 13 fixed; v3 on all 60 (201k):
    12 fixed but ~10 of the 46 faithful ones worse (the population took in the outcome, "adults with initial OH" for a
    prevalence; a subgroup was replaced; needless additions); v4 on all 60 (93k, without verification): 11 of 14 fixed,
    37 of 46 faithful unchanged and 9 more exact. Left: R020, R021 ("did not report"), R032 (partly). The agent judged
    these against your notes; the claims guided the prompt, so only the new set counts. Estimate was ~50k, spent 429k.
41. 12-11 E3.4, your first reading (`eval/results/reports/gate-1211/review.md`): tinnitus none; digestive 1 (seen "within
    days"); heartburn 1 and 8 (no pre-eclampsia signs, procedures without a pregnancy caveat); cardiovascular 1 and 7 (no
    electrolytes with indapamide, ranked with the stroke question unanswered). Fixes: decisions.md 12-11. Live: the
    same-day text and the abdominal rule wait for the digestive run; a skipped emergency question blocking the ranking
    was seen on the first heartburn run (there wrongly: a repeat of an answered question, fixed). Open, not fixed: high
    certainty while the person's trigger is unknown (skin), volume depletion listed twice and anaemia "good" with
    insufficient evidence (cardiovascular), the reflux summary removed by the support check (heartburn), two skin claims
    on one Australian study that disagree (9 and 1 of 164). Second reading: `gate-1211-v2/review.md`.
42. 12-11 E3.4, your second reading (`eval/results/reports/gate-1211-v2/review.md`): heartburn 1 (breathlessness, fainting
    and black stools no longer listed and never asked; 6 borderline: "fits best" with fit unknown); cardiovascular 7 and
    6 (ranked with the black-stools question open; anaemia ranked 3rd on insufficient evidence; classical before initial
    orthostatic hypotension). The round-one findings are covered, but fixing single findings broke or left others. Causes
    in the stored data: the fit saw 1 case feature in heartburn (first pregnancy) and no "few seconds" in
    cardiovascular; the writer chooses the red flags anew each time; a panel question was closed before it was asked;
    explanations without evidence are ranked. You decided: one fixed list of emergency signs in every report, and any
    unanswered panel question blocks the ranking. Before you read again, every report is checked against all findings
    of both rounds.
43. 12-11 fixes for the causes in *42 (decisions.md, seven rows; 811 tests). Live, up to the plan: the fixed question on
    emergency signs is asked and answered in all three cases; an unanswered palpitations question made the clearance
    `unresolved`; the extra safety-only round ran (digestive); "seen today" with the abdominal rule (digestive); no days
    in a routine case (heartburn); the cardiovascular plan has hyponatraemia, hypokalaemia, blood loss and arrhythmia as
    separate serious causes and volume depletion once (`plan.generate.v6`, `plan.consolidate.v4`). Not live yet:
    `fit.v2`, the ranking without unsupported explanations, `synthesis.v4`, the fixed list in a report, and a merge by
    `plan.distinct.v1` (it ran and found nothing to merge). These wait for the runs of 12-12.
44. 12-12 live, from the start, 1M limit each (`eval/results/gate-1212-*`): heartburn complete 510k, cardiovascular
    complete 994k (read 564k, over its target), digestive stopped at the daily ceiling after reading (841k, no report;
    the day ended at 2.35M). Live now: `fit.v2`, the ranking without unsupported explanations, `synthesis.v4` and the
    fixed list of emergency signs in a report. Checked against every finding of both readings: cardiovascular meets
    all (electrolytes in "To discuss" and confusion in "straight away", ranked only with every question answered,
    anaemia unranked, volume depletion once, initial before classical, no GMRx2). Heartburn meets the round-one and
    round-two red flags; left: GERD "moderate" from two abstract-only expert reviews, a treatment topic without the
    pregnancy caveat, "Not found in the searched sources are …" wording, and "A statement was removed here…" in In
    plain words (also 4× in cardiovascular). Fixed (decisions.md 12-12): unsupported statements dropped and counted
    under Known limitations, the abstract-only certainty downgrade, the population caveat by code, `synthesis.v5`.
    Both reports re-rendered by finalize only (0 tokens); the downgrade and v5 need the heartburn re-run from
    `matrix` on 12-13.
45. 12-12 your third reading (`gate-1212/review.md`): cardiovascular passes, critical none; every finding of both earlier
    rounds fixed. Notes: classical OH lacks the "Against" for seconds vs up to 3 minutes; mark the major issues where
    they appear; hyponatraemia "very low" against a strong association in its source; the plan's rule-out lists
    without citations (borderline 3). Done the same day: review notes after the statement (re-rendered, 0 tokens), two
    lines in `synthesis.v5` (live with heartburn on 12-13); the rule-out lists and the narrative-review rating went to
    the backlog.
46. 12-13 live and your fourth reading (`eval/results/reports/gate-1213/review.md`): heartburn passes (critical none;
    GERD low after the abstract-only downgrade, treatment caveats, no "removed here"; wording "leaves out many warning
    signs" noted). Digestive 1: the belly emergency signs of round one are gone, and the two unanswered safety
    questions (hard belly, groin bulge) are not listed. Skin 1: infection signs only as something a doctor "can
    check", no "go sooner" line. `--resume-stage matrix` had kept the old rating (tasks dedupe by key): it now clears
    the round's matrix, fit, analysis and gaps work and the report (test). The progress note named the 12-11 digestive
    folder (`whendx57`); the run was started without a check and lost 215k in grounding before it was stopped. E3.3
    set `gate-1213` (cardiovascular 17, digestive 17, skin 17, heartburn 9: all its claims): 45/60, 15 partly, 0
    unfaithful. Causes: an age rule on the studies' mean or median written as every person's age (5, one review);
    a whole-study population on a subgroup result or a number no shown sentence gives (4); scope narrowed (one of
    two listed groups, "moderate-to-severe" left out) (3); exposure group missing (thiazide users); "average minimum
    durations" dropped; a range across studies shown as "95% CI". The sheet showed the population twice (script
    error, content unchanged).
47. 12-13 fixes (decisions.md): emergency signs by body system (digestive, skin; fixed text for your approval), the
    unanswered safety questions listed with "if yes, get help straight away", and a "go sooner" line below emergency
    level; digestive and skin re-rendered by finalize (0 tokens). `claim_text` writes a range as a range.
    `read.refine.v5`: population matches the result (subgroup, scope of the title, no unstated numbers, mean-age rules
    as such, not readers of a guideline); `eval.refine_check` now starts from the population without the code's
    "study limits" note. First check (v5 before amending): 5 of 15 partly fixed, one faithful claim worse (population
    became the guideline's readers).
    Amended twice (not the guideline's readers; a cohort mean or median age rule in those words, also where the
    objective says "aged 65 or older"): 12 of 15 partly claims fixed (left: two populations "aged 65 or older" from
    extraction, the thiazide arm); the faithful ones mostly unchanged, 7 populations made more exact (agent's
    reading). These claims guided the prompt, so they are not gate evidence. Fresh set `gate-1213-v5`
    (`eval/refine_set.py`): other active claims of the same three runs (heartburn had none left), drawn blind before
    any rewording, then refine v5 and the verifier as in `verify:r{id}`; 60 of 72 kept (supported or partial). The
    extraction is the runs' own `read.claims.v4`; only the wording check and verifier are new. Day total 1.90M.
48. 12-13 evening. E3.4: your second reading of digestive and skin, both none; the signs by system approved with three
    changes (done, test): skin red streak and blisters on the eczema, digestive "Sudden, severe or worsening", and the
    routine "sooner" line only in routine reports (urgent: "If it gets worse before you are seen, get help straight
    away"). All five reports re-rendered by finalize (0 tokens, `gate-1213/final/`): no duplicate lines; pregnancy
    keeps its own signs. The unanswered list now holds only what the clearance counts as open (test). Tinnitus (12-10
    run) lists 8 open questions, most about headache, from a headache guideline grounded under neurology; it was
    already "unresolved" and unranked when you passed it. E3.3 set `gate-1213-v5`: 46/60 (76.7%), 14 partly, 0
    unfaithful. 11 of the 14 were left unchanged by refine v5, among them the kinds it was written for (a whole
    review's "57 patients", an age rule not shown in the excerpt, a subgroup); others: a null result as "no
    association", adjusted estimates, cross-sectional vs longitudinal, a weight-specific dose, a decision "together
    with the patient", table column headings not shown in the sheet.

