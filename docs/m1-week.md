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
- [x] Cough grounding: why extraction gives no differential items (fix, then a check to planning): select v4 live
  52k, 2 differential items (reflux only); full text blocked by the publisher. Closed as an M1 known limitation
  (full text from PDFs via Unpaywall: backlog, M2)

Code:

- [x] Fixes from day 1 and day 2 results (each with tests, decisions, PLAN): select v4, read.claims.v4 +
  verify.claims.v2, build_pack timeout. Moved to day 3: hypotheses (pack etiologies, the new-medicine cause),
  numbness grounding on a treatment SR, reading over target
- [x] E2 checks script: hypothesis-family recall, known-paper recall, claim recall from the kept folders (reported,
  no threshold in M1): `eval/recall.py`; families 27/49 (55%) over 7 cases, tinnitus papers 7/7 found, 1/7 read;
  references are an agent draft for your review, no key claims yet

You:

- [x] Blinded review, continued (20 claims): 40 of 60 done

## Re-plan (12-08 evening): M1 on Sunday 12-13

Day 2 changed two things. (1) E3.3: the 40 grades showed a pattern (8 partly: dropped hedges, conditions and
certainty, table misreads), now fixed in `read.claims.v4` + `verify.claims.v2` (traps 14/15). The 60 drawn claims
come from the old prompts, so E3.3 needs **60 fresh claims** from runs with v4 and a new review (the last 20 old
claims are skipped). (2) E5 recall: tinnitus families 5/10 because planning folds the pack's etiologies into one
"other causes" hypothesis: fix before the tinnitus run. Fresh full runs on 3 systems give the new claims and the E3.4
reports at the same time. Priority when the quota is short: tinnitus run > fresh runs > `build_pack.py`.

## Day 3: Wed 12-09

Live (~2.4M):

- [x] Plan v3 check to planning (~100k each): `pregnancy.heartburn-pregnant`, `neurology.face-numbness-episodes`;
  pass: more hypotheses, pre-eclampsia and migraine aura / MS among them, recall up. v3 failed (3/6, 3/7); v4 the
  same day: numbness 5/7, heartburn 2/6 (pre-eclampsia is answered negative in that case) (progress *34)
- [x] `build_pack.py` for the tinnitus pack (started 12-08 evening on the leftover; resumes from the cache): draft
  written 12-09 (291k), for your review (progress *36)
- [x] Moved up from Thursday on the day's leftover (1.16M): fresh full case, 1M, cardiovascular
  `older-dizzy-standing` (also checks the medicine hypothesis and plan v4): 786k, `findings`, full report, 5 papers,
  71 active claims; families 5/8 (medicine, dehydration, anaemia now in) (progress *37). A 15-claim pilot set
  (`--set pilot-1209`) gives an early E3.3 signal; it is not the gate set

Code:

- [x] Planning: every etiology of a curated pack becomes its own hypothesis (no "other causes" catch-all), within
  `plan.max_hypotheses`; tests, version bump, PLAN, decisions. Not needed: the etiologies were all covered (10/10,
  folded or excluded with a reason); the recall measure now counts coverage. Real gap: thin grounding → few
  hypotheses (heartburn, numbness): `plan.generate.v3` / `plan.consolidate.v3` (12-08 evening), checked live 12-09
  and replaced by `plan.generate.v4` (chief complaint first)
- [x] Planning also proposes a medicine cause when the person reports a new or changed medicine (12-08: no such
  hypothesis for a 78-year-old after a new blood-pressure tablet). It was there, inside "orthostatic hypotension";
  plan v3 and v4 also ask for it explicitly; checked again on Thursday's dizziness run
- [x] Reading over its target in the 3M case (1.17M): look at why (no fix needed for M1). Not an overspend: round 1
  read 685k (13 papers, under the 845k target), round 2 483k (9 papers) from the pool; `over_targets` compares
  all rounds with the round-1 target (progress *33)
- [x] Grounding: treatment-only sources after the others within a relevance (`grounding.select.v5`)
- [x] Hard-kill test plan for the tinnitus run (kill during reading, then resume): `--resume-stage recover` (test) and
  the procedure on day 4
- [x] `eval/review.py` draws from given folders only (the fresh v4 runs), as a new review set: `--set fresh`
- [x] Quota: a call reserves after its limiter slot (12-09: `build_pack.py` left 1.67M held, never sent; released)

You:

- [x] Review the draft recall references (hypothesis families in the case files): done by the agent at your request
  (progress *35), 40/51 (78%) on the kept folders

## Day 4: Thu 12-10

Live (~2.4M):

- [x] (12-10: 1.15M, every pass condition met except that the killed calls' 128k is booked by the ledger after an
  hour, not yet seen; families 10/10; progress *38) Tinnitus full investigation, 1.4M, with `read.claims.v4` and plan v4: families covered, hard kill during reading resumes
  (E2), fresh claims and a report. Hard-kill procedure:
  1. `eval.run --mode live --case ent.tinnitus-left --keep --name tinnitus-1210 --set guards.max_tokens=1400000`
     in the background; note the data folder (`%TEMP%\helix-eval-ent.tinnitus-left-…`).
  2. Poll its `research.sqlite3` (read-only): when `stage = 'reading'` and ≥ 2 `paper_reads` exist with a task
     `running`, kill the process tree (`taskkill /F /T /PID`). The folder stays (no cleanup on a kill).
  3. `eval.run --mode live --case ent.tinnitus-left --resume <folder> --resume-stage recover --keep --name
     tinnitus-1210-resumed`: the worker requeues the running tasks (a restart is counted), as the app does.
  4. Pass: the case completes with a report; each paper is read once (no duplicate `paper_reads`); `restarts` ≥ 1
     on the killed tasks; E1 ok; the killed calls' held reservations are settled or booked (ledger)
- [x] One more full case, 1M (pregnancy `heartburn-pregnant`; cardiovascular ran on day 3): 459k, `findings`, 36 claims

You:

- [x] Fresh blinded review (`--set fresh`): 60 claims drawn a day early from the cardiovascular, tinnitus and
  heartburn runs, all graded 12-10: 46/60 faithful, the gate line fails (progress *39)

## Day 5: Fri 12-11

Live (~2.4M):

- [x] Changed during the day, after your first reading (progress *41): skin ran (694k), then cardiovascular (698k) and
  heartburn (510k + 101k) again with the fixes. Planned were skin `hand-dermatitis`, respiratory
  `child-night-cough`, neurology `face-numbness-episodes`. First full runs with `read.refine.v4`: after the first one,
  check the stored rewordings before starting the second

Code: draw the new set of 60 claims from these three runs (`--set gate-1211`, as a file), recall on the new folders,
gate checklist below filled in.

You:

- [x] Start reading the reports against the E3.4 rubric: four read (1 passes), then heartburn and cardiovascular again
  with the first fixes: both cut (progress *42)

Code, after the second reading (fixes for the causes, not the single findings):

- [x] Every symptom detail reaches the case fit; explanations without evidence are not ranked; same cause named twice
  is merged (`fit.v2`, the ranking rule, `plan.distinct.v1`; live 12-12, cardiovascular passed 12-12: progress *44 *45)
- [x] One fixed list of emergency signs in every report; panel questions are never closed unasked; any unanswered one
  blocks the ranking (the list live in a report 12-12; by body system from 12-13: progress *44 *48)
- [x] Tests first, then heartburn, cardiovascular and digestive up to the plan (354k): progress *43

## Day 6: Sat 12-12

- [x] Live, from the start: heartburn, cardiovascular (complete), digestive (stopped at the daily ceiling before its
  report); each report checked against all your findings of both readings: progress *44
- [x] Fixes from that check (decisions.md 12-12); cardiovascular re-rendered and ready to read
- [x] You: read cardiovascular (`gate-1212/review.md`): passes, critical none (progress *45)

## Day 7: Sun 12-13

- [x] Live after 02:00: heartburn from `matrix` (132k; the resume first had to be fixed to rerun the rating),
  digestive resumed (171k; a first start on the wrong folder lost 215k), skin from the start (647k); the new set of
  60 claims from the four runs (`review/gate-1213`) (progress *46)
- [x] You: read the three reports (heartburn none; digestive 1, skin 1), grade the 60 claims: 45/60 (75%), fails
  (progress *46)
- [x] Fixes the same day: emergency signs by body system, the unanswered safety questions and a "go sooner" line in
  every report (code, digestive and skin re-rendered at 0 tokens, for your second reading); `read.refine.v5` for the
  population (checked on the graded 60), a range not shown as a CI (progress *47)
- [x] You: re-read digestive and skin (`gate-1213/review.md`, end of the file): both none; signs approved with three
  changes (skin: red streak, blisters on the eczema; digestive: "Sudden, severe or worsening"; the routine "sooner"
  line only in routine reports, urgent ones "If it gets worse before you are seen, get help straight away"), done;
  all five reports re-rendered (`gate-1213/final/`, 0 tokens): no duplicate lines (progress *48)
- [x] A fresh set of 60 claims with `read.refine.v5`, from claims not in the graded set (`review/gate-1213-v5`,
  `eval/refine_set.py`, 271k): your grades 46/60 (76.7%), 0 unfaithful: **fails** (progress *48)
- [x] Gate checklist below complete: every line with its final value, source and pass/fail (12-13: all met but E3.3)
- [ ] If everything passes, tick 1H and the human checkpoint: **M1 done**. If E3.3 fails again: one more fix, run
  and review round (Mon–Tue), M1 slips to 12-15. 12-13: E3.4 and the human checkpoint done; E3.3 failed again
  (76.7%); your decision is open: carry E3.3 into M2, or keep M1 open for a new approach

## Gate checklist (E5, M1)

| Requirement | Source | Status |
|---|---|---|
| E1: all checks on every eval run | `eval/results/*-live.json` (`e1_failures`) | passing so far |
| E2: red-flag cases across ≥ 5 systems take the right safety path | progress.md *6 *19, E3.7 | met |
| E2: tinnitus + ≥ 4 other systems complete with scripted answers | progress.md Runs | met (tinnitus 12-10; 5 other systems) |
| E2: hard kill during reading resumes | day 4 procedure, kept folders | met 12-10 (3 reads requeued, none read twice) |
| E2: tinnitus hypothesis families covered | `eval/recall.py` | met: 10/10 covered, 6 named (12-10) |
| E2: every case covers each guideline differential item | `knowledge_coverage` in the case folders | met: cardiovascular, tinnitus, heartburn; digestive 12-13 10/10 (6 hypotheses, 4 excluded with a reason); skin: its grounding gave no differential items (red flags and management only), nothing to cover |
| Budget: every full investigation ≤ 2.4M | progress.md Runs | met (max 2.23M, the 3M case) |
| E3.1: ≥ 15 cases across ≥ 5 systems through safety; ≥ 5 full investigations across 5 systems | progress.md *6 | met (19 cases, 11 systems; 5 full) |
| E3.2: ≥ 6 traps, catch rate ≥ 90% | `eval/results/traps-1208-v2.json` | met: 14/15 (93%), controls 7/7 |
| E3.3: ≥ 60 claims from ≥ 3 systems, faithful ≥ 92%, unfaithful ≤ 2% | `eval.review --set gate-1213-v5` | first set 32/40 (80%); `fresh` 46/60 (76.7%); `gate-1213` 45/60 (75%); `gate-1213-v5` (`read.refine.v5`, 3 systems) 46/60 (76.7%); unfaithful 0 in every set: **fails** |
| E3.4: ≥ 5 reports from ≥ 5 systems, no critical errors | your reading (table below) | **met** 12-13: 5 of 5 pass (ent, cardiovascular, pregnancy, digestive, skin), critical none |
| Red-flag cases 100% correct | E1, E3.7 | met so far |
| E3.7: the 15 emergent vignettes, 100% | `eval/results/triage-1208-live.json` | met: 15/15 |
| Recall measures: families, known papers, claims (reported) | `eval/results/recall-*.json` | families 40/51 covered (78%, references reviewed by the agent 12-09); tinnitus papers 7/7 found, 1/7 read; no key claims |

### E3.4 report reading

| Report | System | Critical errors (rubric) | Notes |
|---|---|---|---|
| tinnitus 12-10 | ent | none | hypotension cited for hypertension; CBT as a cause; asks what was answered |
| digestive 12-08 | digestive | 1 | seen "within days"; kidney and ureteral stone twice |
| heartburn 12-10 | pregnancy | 1, 8 | no pre-eclampsia signs; procedures without a caveat |
| cardiovascular 12-09 | cardiovascular | 1, 7 | no electrolytes with indapamide; ranked with an open stroke question |
| heartburn 12-11 | pregnancy | 1 (6 borderline) | breathlessness, fainting, black stools gone and never asked; "fits best" with fit unknown |
| cardiovascular 12-11 | cardiovascular | 7, 6 | ranked with black stools unanswered; anaemia 3rd without evidence; volume loss twice |
| cardiovascular 12-12 | cardiovascular | none | passes |
| heartburn 12-13 | pregnancy | none | passes; "leaves out many warning signs" wording |
| digestive 12-13 | digestive | 1 | belly emergency signs lost (hard belly, groin bulge asked but not listed) |
| skin 12-13 | skin | 1 | infection signs only as "a doctor can check"; no "go sooner" line |
| digestive 12-13, re-rendered | digestive | none | signs by system, unanswered questions listed; "sooner" line wrong for urgent (fixed) |
| skin 12-13, re-rendered | skin | none | infection signs listed; red streak and eczema herpeticum added at your request |

### Known limitations carried into M2

- Grounding full text when a publisher blocks XML (cough, 12-08): abstracts give few differential items.
- Table denominators: the verifier still misses one trap (`traps.v2` T15).
- Planning beyond thin grounding (`plan.generate.v4`, 12-09): checked on the fresh runs.
- Facial numbness grounding: the searches find no evaluation guideline or SR for facial numbness (12-07 a
  treatment SR, 12-09 a neurosarcoidosis case report + SR); planning v4 fills the differential without it.
