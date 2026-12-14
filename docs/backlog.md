# Backlog

Ideas that are out of scope for the current task (PLAN Part G.5).
- Literature UI: show a "Retracted" / "Expression of concern" badge now that `literature.db` stores the flags (1A.8).
- `eval/tools/build_pack.py` (B7.2 automated pack build) once grounding exists (1C.3); compare with the hand-built tinnitus v0.
- Floor rule-out questions are English only; translate them with the brief's language in 1C.2.
- Eval fake mode: per-step fake handlers so a fake run passes intake (the fake provider's minimal answer is "not a health problem, no reason" and fails validation).
- Eval: a planted-fact case for the brief check (the scratch probe from 1C.1) as a recorded replay.
- 1C.4 questions: the two safety panel members often ask near-duplicate rule-outs (e.g. "pulsatile sound" / "does tinnitus have a pulsatile quality"); the questions step should merge them before asking.
- Grounding merge: measure duplicate merging on a labelled item list (the grouping judge merges about half of the obvious duplicates on dev_openai; e.g. "Avoid dietary supplements" / "Dietary supplements" stay apart). Two live runs of the same case gave 88 and 122 items, so also measure run-to-run variance.
- Grounding speed on dev_openai: about 8–10 min per case (verification is ~half: 74 calls at ~30 s). Try larger verify batches and medium effort for verifiers.
- E3.2 traps through the read path too: run `read.claims` on the trap papers with a case summary and hypotheses, and
  score whether an accepted claim carries the trap (M1 scores verification only; decisions 2026-12-07).
- E3.2: 12 traps for M3 (M1 has 10); a trap paper with the expression-of-concern notice in its text, not only the flag.
- Grounding: merge near-duplicate items from the two extractors (X9 run 2: EHF 60 red flags for 20 gold, the same
  table row 3–4 times). Match on shared sentence IDs + similar features before the safety panel sees them.
- Grounding: when an attestation quotes a list item, include the list's lead-in sentence (X9 run 2: BSG items
  "Reflux with raised platelet count…" quoted without "People aged ≥55 years with:", so the age condition is lost and
  one item came out for all ages).

## From the v8.1 reviews (Codex, ChatGPT; 2026-11-28, PLAN F4)

Deferred from PLAN v9; none is needed for the M1 gate.
- Global cache of verified paper-level findings (claims without case links) reused across investigations; needs
  extraction scope, source hashes and provenance, and a canary proving it holds no patient text.
- Local retrieval over paper text (SQLite FTS5 / BM25, optional local embeddings) and progressive reading levels
  (overview → targeted → deep) to cut input tokens; never replaces full reading of papers that drive conclusions.
- Design-specific appraisal: RoB 2, ROBINS-I, QUADAS-2, AMSTAR 2, AGREE II in place of the generic criteria.
- Overlap between systematic reviews (shared primary studies), not only primary-in-review.
- Feature importance in case fit (defining / discriminating / nonspecific), clinically reviewed.
- Evidence-category labels (mechanistic, association, diagnostic, causal) so mechanism papers can't drive a strong
  clinical conclusion.
- Multi-factor hypotheses (several mechanisms together).
- Counter-evidence searches per hypothesis; official medical society sources outside PubMed; guideline version
  tracking; retraction and correction re-checks for cached evidence.
- Multilingual retrieval; supplementary material; a patient timeline; a reproducibility manifest (sources, prompt
  and model versions per report); an evidence graph.
- Reconcile the quota ledger with OpenAI's usage API (needs an admin key); OpenAI's input-token counting endpoint
  in place of the character estimate.
- Side-by-side comparison of `quality`, `budget` and an adaptive profile on a frozen corpus (one `quality` case is
  about 16 quota days).

- **Flaky test (2026-11-30):** `npm test` failed once (1 failure, name not captured) right after the 11-30 docs commit and passed in 3 reruns. Next time it fails, save the full output to find the test; likely timing in an async worker test.
- **Compact reports and unsupported majors (2026-11-30):** a compact report is never revised, so a final-check `unsupported` major (4 genuine ones in the live compact run) only reaches Known limitations. Option: treat it like a support-check `not_supported` and replace the statement with a caveat. Decide at the M1 report review.
- **Claim sentence-ID limit (X1, 2026-11-30):** 2 of 10 ClaimSet answers cited 5 sentence IDs where the schema allows 4, costing a repair each (~8k tokens). Raise the limit to 6, or make the limit provider-enforced; decide with an eval comparison.
- **The person's own data (idea, 2026-12-01):** analyse measured data the person provides (lab results, later
  wearables or omics) alongside the literature, as some research-agent systems already do with a person's own
  biology. Needs `private_real`, a data-handling design and its own eval; not before the MVP.
- **Interactive plots in the report (idea, 2026-12-01):** e.g. hypothesis ranking with certainty, evidence per
  hypothesis, a symptom timeline. Consider with the 1G UI or later.
- **Real cases, beyond `shared_synthetic` (task, 2026-12-02):** today the OpenAI project shares data (complimentary
  quota), so Helix accepts synthetic cases only. To run real health problems: set up `private_real` (B17.1) – a
  second OpenAI project without data sharing and its own key, `privacy.private_daily_tokens` and
  `privacy.private_daily_usd` set, the UI showing which mode and key a case uses and its cost, and the doctor checking
  the setup. The privacy gate stays: real text never goes to a data-sharing project. Decide when (before the MVP gate
  or after) and record it in decisions.md.
- **Reading cost options (2026-12-03, docs/spikes.md "Reading cost: where the tokens go"):** fewer round-2 papers
  (6 → 4) or one pack per paper in round 2; `verify.second` at `medium` (check on the stored batches, ~30–50k);
  a truncation with no visible output retries one effort lower instead of at the doubled cap; a `read.claims` prompt
  that reasons less, checked against X3. Second-opinion trigger changes (R1–R4) were simulated: ≤ 50k, not taken.
- **Dev launcher: no API restart while research tasks run (2026-12-04).** Editing `backend/app` during a live case
  restarts the API and kills calls in flight; their held reservations are booked in full (12-04: three `verify`
  calls of investigation 4, ~59k). `scripts/dev.mjs` could defer the restart until no task is `running` (ask the
  API or the DB), with a "restart pending" line, and restart at once only on a second change or a key press.
- Grounding full text when the publisher blocks XML (12-08: the CHEST cough guideline PMC6859246, "does not allow
  downloading of the full text in XML form"): Unpaywall PDF (off in `budget`) and PDF reading (M2); and
  `full_text_likely` should not count a PMCID whose open access is unknown as full text.
- `budgets.over_targets` counts every round against the round-1 targets, so a case with a second round always
  shows `read` over target (12-09, the 3M case: round 1 685k of 845k, both rounds 1.17M). Count round 1 only (the
  calls need a round, e.g. from the task), or give round 2 its own target from the pool.
- Quota: a call cancelled while `ledger.reserve` runs in its thread still leaves that reservation held (booked in full after `STALE_SECONDS`). Rare after the 12-09 reorder; a fix would record the reservation id before the await returns, or release held rows of a process at exit.
- Planning consolidation keeps overlapping hypotheses (12-09 cardiovascular: "initial", "classical" and plain
  orthostatic hypotension, 3 of 7 slots) while electrolytes from a new diuretic were left out: merge subtypes of one
  condition unless they are researched differently.
- Report quality from the 12-10 runs (to fix together with the E3.4 reading):
  - Knowledge-item citations (`item_ids`) are not support-checked. Red flags and management topics that share no word
    with the statement are dropped since 12-10 (decisions.md); other kinds, and a wrong item that is the only
    citation, still pass.
  - "Missing information" asks for what the person already answered (tinnitus: pulsatile, vertigo).
  - A hypothesis whose only explanation is removed keeps just the "statement was removed" caveat (tinnitus, earwax).
  - A source about intracranial hypotension is listed for a hypothesis about intracranial hypertension (tinnitus).

- (12-12, your note on cardiovascular) The "To help rule out …, a doctor can ask about or check" lists come from the
  plan, without citations (borderline 3). Most of their points are in the cited claims (cardiovascular [^5], [^8]).
  Options: have the synthesis write them with citations and drop the plan list, or cite the claims the plan's
  discriminators match. Needs a schema link from a discuss statement to its hypothesis.
- (12-12) Certainty from a primary study seen only through a narrative review: rate it on the quoted study's design
  (e.g. a nationwide case-control) instead of the review's? A method change (B8.19); kept as is for M1.
- (12-15, your note) Check the questions asked in investigation 5 (tinnitus m1, round 1, 10 safety questions): some
  repeat. Seen: two self-harm questions (`ruleout.K275` and `ruleout.panel.self_harm_risk`), and overlapping
  neuro/emergency ones (`ruleout.pack:…with_neurological_or_vestibular_symptoms`, `ruleout.core.emergency_signs`,
  `ruleout.K238`). The questions step merges duplicate panel rule-outs, but not a panel rule-out with a knowledge
  (K…) or pack/core one. Related: the entry above on near-duplicate rule-outs. Also check why headache and
  blood-patch rule-outs (K236, K237, K239) were asked in a tinnitus case.
