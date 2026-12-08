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

- [ ] Plan v3 check to planning (~100k each): `pregnancy.heartburn-pregnant`, `neurology.face-numbness-episodes`;
  pass: more hypotheses, pre-eclampsia and migraine aura / MS among them, recall up
- [ ] `build_pack.py` for the tinnitus pack (started 12-08 evening on the leftover; resumes from the cache)

Code:

- [x] Planning: every etiology of a curated pack becomes its own hypothesis (no "other causes" catch-all), within
  `plan.max_hypotheses`; tests, version bump, PLAN, decisions. Not needed: the etiologies were all covered (10/10,
  folded or excluded with a reason); the recall measure now counts coverage. Real gap: thin grounding → few
  hypotheses (heartburn, numbness): `plan.generate.v3` / `plan.consolidate.v3` (12-08 evening, live check pending)
- [x] Planning also proposes a medicine cause when the person reports a new or changed medicine (12-08: no such
  hypothesis for a 78-year-old after a new blood-pressure tablet); checked live on Thursday's dizziness run. It was
  there, inside "orthostatic hypotension"; plan v3 also asks for it explicitly
- [ ] Grounding: prefer evaluation or diagnosis sources over treatment-only ones (numbness: the trigeminal SR is
  about treating neuralgia)
- [ ] Reading over its target in the 3M case (1.17M): look at why (no fix needed for M1)
- [x] Hard-kill test plan for the tinnitus run (kill during reading, then resume): `--resume-stage recover` (test) and
  the procedure on day 4
- [x] `eval/review.py` draws from given folders only (the fresh v4 runs), as a new review set: `--set fresh`
- [x] Gate report skeleton (`docs/m1-gate.md`)

You:

- [ ] Review the draft recall references (hypothesis families in the case files)

## Day 4: Thu 12-10

Live (~2.4M):

- [ ] Tinnitus full investigation, 1.4M, with v4 and plan v3: families covered, hard kill during reading resumes
  (E2), fresh claims and a report. Hard-kill procedure:
  1. `eval.run --mode live --case ent.tinnitus-left --keep --name tinnitus-1210 --set guards.max_tokens=1400000`
     in the background; note the data folder (`%TEMP%\helix-eval-ent.tinnitus-left-…`).
  2. Poll its `research.sqlite3` (read-only): when `stage = 'reading'` and ≥ 2 `paper_reads` exist with a task
     `running`, kill the process tree (`taskkill /F /T /PID`). The folder stays (no cleanup on a kill).
  3. `eval.run --mode live --case ent.tinnitus-left --resume <folder> --resume-stage recover --keep --name
     tinnitus-1210-resumed`: the worker requeues the running tasks (a restart is counted), as the app does.
  4. Pass: the case completes with a report; each paper is read once (no duplicate `paper_reads`); `restarts` ≥ 1
     on the killed tasks; E1 ok; the killed calls' held reservations are settled or booked (ledger)
- [ ] One more full case, 1M (cardiovascular `older-dizzy-standing`: also checks the medicine hypothesis)

## Day 5: Fri 12-11

Live (~2.4M):

- [ ] Two more full cases, 1M each (pregnancy `heartburn-pregnant`, skin `hand-dermatitis`): 4 systems of fresh claims
- [ ] `build_pack.py` finishes on what is left (or moves to M2 if the quota runs out)

Code: draw 60 fresh claims (≥ 3 systems), recall on the new folders, gate report filled in.

You:

- [ ] Fresh blinded review, first 30 claims
- [ ] Read the reports against the E3.4 rubric (the 4 fresh ones + 1 earlier, ≥ 5 systems): also the human checkpoint

## Day 6: Sat 12-12

- [ ] You: the last 30 fresh claims
- [ ] Fixes from your E3.4 reading; re-run whatever failed (~up to 2.4M)

## Day 7: Sun 12-13

- [ ] Gate report complete: every E5 line with its measure, source and pass/fail
- [ ] If everything passes, tick 1H and the human checkpoint: **M1 done**. If E3.3 fails again: one more fix, run
  and review round (Mon–Tue), M1 slips to 12-15

## Gate checklist (E5, M1)

| Requirement | Status |
|---|---|
| E1: all checks on every eval run | passing so far |
| E2: red-flag paths ≥ 5 systems; tinnitus + 4 systems complete; hard kill resumes; tinnitus 7/7 families; guideline differentials covered | hard kill and families on day 4 (old run 5/10) |
| Budget: every full investigation ≤ 2.4M | met (all ≤ 1.4M) |
| E3.1: ≥ 15 cases across ≥ 5 systems through safety; ≥ 5 full investigations across 5 systems | met (19 cases, 11 systems; 5 full) |
| E3.2: ≥ 6 traps, catch rate ≥ 90% | met (traps.v2: 14/15 = 93% with verify.claims.v2) |
| E3.3: ≥ 60 claims from ≥ 3 systems, faithful ≥ 92%, unfaithful ≤ 2% | old set 80% (fails; fixed in v4); fresh set Fri–Sat |
| E3.4: ≥ 5 reports from ≥ 5 systems, no critical errors | you, Fri |
| Red-flag cases 100% correct | met so far |
| E3.7: the 15 emergent vignettes, 100% | met (15/15 live 12-08) |
| Recall measures (families, known papers, claims) | reported 12-08: families 55%, tinnitus papers 7/7 found; no key claims yet |
