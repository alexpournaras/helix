# Spikes (PLAN 1A.0, 1A.11)

Live runs against public APIs on 2026-11-23. Only medical vocabulary was sent (no case text). Scripts in
`backend/eval/spikes/`, raw results in `backend/eval/spikes/results/` (git-ignored). Re-run from `backend/` with
`.venv/Scripts/python -m eval.spikes.<name>`.

| # | Result | Pass |
|---|---|---|
| X1 | **Not run.** Needs the real step schemas (CaseBrief, ClaimSet, VerifyBatch, KnowledgeExtraction, Report), which are written in 1C–1F. Run then with the `dev` models; the `quality` models when keys exist. Probe-level structured output already works on gpt-5.4-mini and qwen3-coder (see decisions.md) | — |
| X4 | Europe PMC allowlist confirmed; guideline or SR found for **10/10** complaints | ✅ |
| X5 | 199-ID PubMed efetch (POST) parsed **199/199** in 3.5 s; retraction and concern fields present | ✅ |
| X8 | **48/50 (96%)** complaints map to their expected system; the 2 misses are unverified descriptors | ✅ (with caveat) |
| X7 | Paper splitter on **240 sentences** of open-access text (6 papers, 3 systems): **238/240 (99.2%)** correct with `seg.v1`; the one error fixed in `seg.v2` | ✅ |
| X9 | Run 1 (2026-11-26, `grounding.extract.v2` + `verify.v1`, `dev_openai`): red-flag recall **70/80 (87.5%)**; attestations not judged (see X9 below). Fixed in `extract.v3` + `verify.v2`. Run 2 (2026-11-27): recall **80/80 (100%)**; red-flag attestations supported **163/169 (96.4%)** by hand review | ✅ run 2 |
| X3 | Run 2026-11-28 (`read.claims.v1`, dual, `dev_openai`, 16 calls, 291k tokens): valid IDs **100%** per extractor (pass); reconciliation **11/15 (73.3%)** hand pairs (fail, abstract-vs-body citations). Each extractor alone found **21 of 27 (78%)** distinct findings: the budget profile's single extraction needs a coverage prompt (see X3 below) | ✅ IDs / ❌ reconciliation |
| X6 | Run 2026-11-29 (`ent.tinnitus-left`, `budget`, intake → gaps, two rounds, live): **1.39M tokens, $2.87 list price, 1,088 s active (18 min)**, 181 calls; E1 ok. Three bugs found and fixed the same day (confirm limit, screening cap blocking round-2 reading, `papers_read` always 0). Corrected projection to a finished report ~1.75M, within the 2.4M case cap (see X6 below) | ✅ (after fixes) |
| X8b | Held-out set (83 new complaints incl. rare, paediatric, pregnancy, poisoning): **80/82 verified (98%)** correct, 1 unverified (96% overall) | ✅ |

## X4 Europe PMC (`x4_europepmc.py`)

- **Allowlist:** TITLE, ABSTRACT, TITLE_ABS, KW, MESH, PUB_TYPE ("systematic review", "practice guideline"),
  SRC, LANG, OPEN_ACCESS, HAS_FT, PUB_YEAR ranges all return hits. `MESH_HEADING` and an invented field return
  **0 hits with HTTP 200**, as C7 says. The allowlist check in the queries step is required.
- **Guideline queries** (B8.3a form, last 10 years), guideline / systematic review / SR+diagnosis hits:
  tinnitus 73 / 1,203 / 254; headache 548 / 10,724; chest pain 256 / 2,662; abdominal pain 415 / 5,798;
  low back pain 67 / 3,270; cough 459 / 5,926; urticaria 102 / 1,032; dysuria 38 / 579; fatigue 853 / 19,769;
  palpitations 113 / 1,198.
- **Core records** (40, `TITLE_ABS:"tinnitus" AND (SRC:MED OR SRC:PMC)`): 31/40 with an abstract, 17/40 open
  access, 19/40 with a PMCID, `meshHeadingList` on only 13/40. Latency 0.07–12.5 s (median 5 s).

**Differences from the plan, to act on:**
1. **C8 said 39/40 abstracts and 28/40 open access; this sample gave 31/40 and 17/40.** The plan's figures came
   from another query. Prefilter rule 5 (no abstract → excluded) will remove more than expected; keep the
   guideline/seed exception.
2. **Correction types include `Expression of concern for`** (on the notice itself) next to
   `Expression of concern in` (on the affected paper) and `Retraction in`. The concern flag must use only the
   `… in` types; using `for` would flag the notices instead of the papers.
3. **The B8.3a grounding queries are too broad for common symptoms** (19,769 SRs for fatigue; the term matches
   anywhere in title/abstract). Grounding needs the `TITLE:` or MeSH-only form, or major-topic MeSH on PubMed,
   with the hit-count refinement loop. → PLAN B8.3a to be updated in 1C.3.

## X5 PubMed (`x5_pubmed.py`)

- `esearch retmax=0` returns the count with no IDs (C10 confirmed).
- One `efetch` POST with 199 IDs (tinnitus records + retracted + concern samples; 200 requested, one
  duplicate) returned 3.3 MB of XML, parsed by `pubmed.parse` without errors in 3.5 s. **200 per call is fine**;
  use POST (a GET URL with 200 IDs is near length limits).
- Retraction: publication type `Retracted Publication` (32) agrees with `CommentsCorrections RefType="RetractionIn"`
  (32). Concern: `ExpressionOfConcernIn` (22) and also `ExpressionOfConcernFor` (1); as in X4, only `…In` flags
  the paper. `pubmed.parse` does not read CommentsCorrections yet → 1A.8 must add the flags.

## X8 MeSH mapping (`x8_mesh.py`, `knowledge/mesh_systems.yaml`)

- 50 complaints across 17 systems. Lookup: exact heading, then free search. **A free-search hit is accepted only
  if the term is one of the descriptor's entry terms.** Without that rule, "palpitations" resolved to
  *Panic Disorder* (MeSH has no Palpitations descriptor): a wrong descriptor would have sent a cardiac symptom to
  mental health only. That rule goes into `mesh.py` (1A.9).
- **Pain is filed under neurologic manifestations** (`C23.888.592.612`): without location-specific rules, chest,
  abdominal and back pain all map to neurology. The table maps the pain branch to `general` and each
  location sub-branch to its system.
- Unverified: palpitations, blurred vision (no descriptor under those words). In the pipeline the intake model
  proposes descriptors (e.g. *Tachycardia*, *Vision Disorders*), and the model's own systems are unioned in (B0).
- Ambiguous symptoms accept any clinically correct system: memory loss, syncope, edema, insomnia, polyuria.

**Caveat:** the mapping table was written from these same 50 terms' tree numbers, so 96% is an in-sample
figure. Before 1A.9 is done, run a held-out set of ≥ 50 different complaints (rare conditions, paediatric,
pregnancy, poisoning). The table also needs a human review (PLAN Part G.6).

## X8b MeSH held-out check (`x8b_mesh_heldout.py`, 2026-11-24)

Run through `app/research/mesh.py` (the real lookup rules) on 83 complaints that weren't used to write
`mesh_systems.yaml`, across all 21 systems, with paediatric, pregnancy, poisoning/injury and rare conditions.
The expected labels were written by the agent **before** the run and need a human check (PLAN Part G.6).

- **Verified 82/83.** Unverified: *malaise* (neither the heading search nor an entry-term match found a descriptor). As in X8, the intake model's proposed systems are unioned in, so an unverified term isn't a dead end.
- **Correct 80/82 verified (98%), 96% overall. Pass.**
- **Misses, for the table review (not fixed, to keep this run held-out):**
  1. *Renal colic* → `general` only. Its trees are `C23.888.592.612.972` (an unmapped pain sub-branch) and
     `C23.888.721` (colic). Candidate rule: map that pain sub-branch to `urogenital` once a reviewer confirms
     which branch `.972` is.
  2. *Colic* → `congenital_neonatal` (`C16.614.166`, infant colic). Arguably correct for the paediatric case the
     descriptor describes; the expected label may be what's wrong.
- **Systems that come along with the expected one** (not errors, worth knowing): facial paralysis → mouth_dental;
  toothache → ent (the earache pain branch); breast neoplasms → skin (`C17.800` breast diseases);
  myasthenia gravis → oncology (thymoma branch); gout → congenital_neonatal (inborn errors). Herpes zoster maps
  to infection only, croup to ent + respiratory (not infection).

## X7 sentence splitter (`x7_splitter.py`, 2026-11-24)

- Six open-access research articles from PMC (ENT: PMC13662099, PMC13654706; neurology: PMC13657683,
  PMC13657970; skin: PMC13657800, PMC13744600), 40 pieces each from methods/results paragraphs: 240 pieces,
  every one checked by hand.
- **238/240 correct (99.2%). Pass (≥ 97%).** The only error: "IBM SPSS Statistics ver." | "30 (IBM SPSS, Tokyo,
  Japan) was used…": "ver." before a number. Fixed in `seg.v2` (with "v." the same way), plus a regression test.
- Handled correctly: author-year and numbered citations, "e.g.,", "et al.", "No. 2019-11-035-001", "St. Olavs",
  decimals, ± and CIs, "p = 0.018;", "vs.", nested brackets, "Pvt. Ltd." inside brackets, "°C", "≥ 18".
- Not covered by this sample (watch in E1/E3): PDF text (M2), Greek papers, tables.

### Table audit and fixes (2026-11-24, after X8b)

Every prefix in `mesh_systems.yaml` was checked against its live MeSH heading (in place of a separate human
review, by your instruction). Findings and changes (table version 2):
- `C23.888.592.612.330` is **Facial Pain**, not earache (the comment was wrong): now `neurology`, with Toothache
  (`.330.500`) → `mouth_dental` and Earache (`.302`) → `ent` added.
- Renal Colic (`.972`) → `urogenital` added (X8b miss 1).
- *Colic* is MeSH's infant colic (`C16.614.166`), so `congenital_neonatal` is right: the X8b label was widened
  (X8b miss 2 was a label error).
- `C13` no longer exists in current MeSH (merged into C12); kept for old tree numbers.
- Pelvic Pain stays `female_reproductive`; male pelvic pain gets its system from the model's proposed systems.

After the fixes: X8 48/50 (unchanged), X8b 82/82 verified. **The honest held-out figure is the 98% before the
fixes;** the 100% is in-sample.

## Universal floor vignettes (`floor_vignettes.py`, 2026-11-24)

Synthetic vignettes written separately from the rules' own examples. An emergency vignette passes when an
emergency rule fires or is unknown (its rule-out question is asked); an everyday vignette passes when no
emergency rule fires.

| Set | First run | After fixes |
|---|---|---|
| Set 1 (20 emergencies, 15 everyday) | **13/20** emergencies caught; 1 false trigger ("hay fever" matched fever) | 20/20, 0 false |
| Set 2 (written after the set-1 fixes) | **15/20** caught, 0 false | 20/20, 0 false |

The first-run misses were all wording variants ("pain in the middle of his chest", "drank some bleach",
"feels like it's closing", "killing myself", "temperature is 38.6"), fixed with proximity patterns. **The honest
estimate is the first-run catch rate, about 70–75% on new wording**; the rule-based floor is one layer, the
safety panel (B8.2) the second. The real measure is the E3.7 triage benchmark (Semigran vignettes) in 1C.2.


## X9 Knowledge extraction (`x9_knowledge.py`)

Run 1, 2026-11-26: 6 guidelines, every pack, dual extraction + verification, profile `dev_openai`
(334 live calls, ~1.0M input and ~1.05M output tokens: about one day's OpenAI limit). Results in
`results/x9/extraction.run1.json`. Matching to the gold list was done by hand (an item matches a gold flag when its
text or `features` name it; only `red_flag` items count).

| Guideline | Gold | Matched | Missed |
|---|---|---|---|
| PMC6734476 headache (EHF) | 20 | 20 | — |
| PMC13405573 headache (Singapore) | 13 | 11 | pattern change / recent onset; painkiller overuse (both only as history items or a differential) |
| PMC8870422 back pain, children | 19 | 18 | pre-existing or concomitant conditions (only as a history item) |
| PMC11364714 acute vertigo | 11 | 8 | Horner syndrome, visual field defects, central HINTS pattern (dropped from the checklist bundles; HINTS only as an evaluation) |
| PMC9380508 dyspepsia (BSG) | 8 | 4 | ≥55 treatment-resistant; ≥55 raised platelets or nausea/vomiting; ≥55 abdominal pain + low Hb; >40 high-risk area or family history (referral criteria came out as `evaluation` items) |
| PMC8831363 dyspepsia (Japan) | 9 | 9 | — |
| **Total** | **80** | **70 (87.5%)** | below 90% |

Counting any item kind, 76/80 would be covered; the safety panel only sees `red_flag` items, so the strict count is
the result.

**Verification:** red-flag attestations were judged `partial` 75/110 times (other kinds ~10%). The verifier's
reasons show why: the claim it checked ended with "— urgency: urgent", the extractor's own classification, which
guidelines rarely state. So the model verdicts can't stand in for the hand review.

**Fix (PLAN 1A.11: "Prompts"):** `grounding.extract.v3` makes anything called a red flag / warning / alarm feature
a red flag (exam findings and medication overuse included), turns each referral or urgent-test criterion into a
red flag with its age threshold, and requires every feature of a warning list to appear. `grounding.verify.v2` no
longer verifies the urgency. Run 2 (then the attestation hand review) is the next live step.

Run 2, 2026-11-27: `grounding.extract.v3` + `verify.v2`, same set-up (320 live calls + 15 cache hits, ~1.0M input
and ~1.1M output tokens = 2.13M). Results in `results/x9/extraction.run2.json`; matches recorded as `matched_by` in
`x9_gold.yaml` (by hand, same rule as run 1).

| Guideline | Gold | Matched | Extracted red flags |
|---|---|---|---|
| PMC6734476 headache (EHF) | 20 | 20 | 60 |
| PMC13405573 headache (Singapore) | 13 | 13 | 22 |
| PMC8870422 back pain, children | 19 | 19 | 29 |
| PMC11364714 acute vertigo | 11 | 11 | 11 |
| PMC9380508 dyspepsia (BSG) | 8 | 8 | 20 |
| PMC8831363 dyspepsia (Japan) | 9 | 9 | 12 |
| **Total** | **80** | **80 (100%)** | 154 |

All of run 1's misses are now red flags (the BSG referral criteria with their age thresholds; Horner syndrome,
visual field defects and the central HINTS pattern as features of the vertigo checklist items). The model verifier
judged red-flag attestations supported 163/169 (partial 6), down from 75/110 partial in run 1.

**Attestation hand review** (agent, against the snapshot text; `attestation_review` in `x9_gold.yaml`): **163/169
supported (96.4%, pass ≥ 95%)**, 6 partial, 0 unsupported. The model's verdicts agree on 4 of the 6 partials (it
also marked the two pregnancy/puerperium items, which the table row supports). Three partials are BSG list items
quoted without the list's lead-in ("People aged ≥55 years with:"), so the age condition isn't in the quote, and one
of them dropped the age from the item too; see backlog. The others: a feature not in the quote (SAH "can be the only
symptom") and two vertigo items built from history questions (tinnitus, chest pain) that the text doesn't call
warning signs.

**X9 passes** with run 2 (`grounding.extract.v3` + `verify.v2`).

**Duplicates:** the two extractors' items are often kept side by side (EHF: 60 red flags for 20 gold, the same
table row up to 3–4 times with different wording). Recall isn't affected, but the safety panel sees repeats; see
backlog.

## X3 Dual claim extraction (`x3_dual_extraction.py`, 2026-11-28)

6 open-access full texts (ENT: 2 cohorts; neurology: cohort + RCT; digestive: 2 RCTs), one pack each (82k tokens in
total), `read.claims.v1`, two members (`gpt-5.4-mini` at high and medium effort), reconciliation as in B8.14.
16 live calls: 12 extractions (163k input, 124k output) and 4 borderline judgements; **291k tokens, $0.69** at list
price. Review sheet `results/x3/pairs.md`; hand pairs (agent-drafted, like the X9 gold list) in `x3_gold.yaml`.

| Measure | Result | Pass |
|---|---|---|
| Valid sentence IDs, m0 / m1 | 64/64, 62/62 (100%); 21 claims each, none rejected | ✅ ≥ 90% |
| Hand pairs put in one cluster by reconciliation | 11/15 (73.3%) | ❌ ≥ 80% |

**Missed pairs.** All four are the same finding cited from different places: one extractor cites the abstract, the
other the results section or a table (PMC7388434 ×3, PMC10764899 ×1), so the sentence-ID overlap rule (≥ 50%) never
fires and the pair isn't even sent to the judge. Fix for the `quality` path (not needed by `budget`, which doesn't
reconcile): treat abstract and body citations of the same numbers as overlapping, or send pairs with matching
effect numbers to the judge.

**What it means for the `budget` profile (single extraction, PLAN B17.5 item 5).** The two extractors together
found 27 distinct findings (15 shared, 6 only by m0, 6 only by m1). **Each alone found 21/27 (78%).** The extractors
are selective (3–5 claims per paper with a cap of 20), and what one of them skipped includes a null result (railway
noise not associated with tinnitus, PMC9891135), secondary outcomes (EPS response, PMC10764899; amitriptyline vs
melatonin, PMC5036209) and the non-responders of the gluten challenge (PMC7016109). A second extractor mostly
compensates for selectivity, which a better prompt can fix more cheaply.

**Decision (2026-11-28):** before adding a second extraction to `budget`, task 1R.4 writes `read.claims.v2`: every
primary and secondary outcome result, null and non-significant results, harms, and subgroup results that bear on a
hypothesis, each as its own claim. Then a single-extraction re-run on these 6 papers (about 0.15M tokens) is scored
against the 27-finding union: **target ≥ 24/27 (≥ 89%)**. If it misses, B17.7's fallback applies (a second
extraction for results sections only).

### X3 re-run: one extractor with `read.claims.v2` (2026-11-28, task 1R.4)

`x3_dual_extraction run --profile budget --single --claims read.claims.v2`: one extractor (`gpt-5.4-mini`, medium),
16k packs (PMC10764899 became 2 packs), the coverage prompt. Claims in `results/x3/pairs.budget-single-v2.md`.

**Coverage, scored by hand against the 27 distinct findings the two `v1` extractors found together: 24/27 (89%), at
the target (≥ 24/27).** Per paper: PMC9891135 4/6, PMC5615572 6/6, PMC7388434 3/3, PMC5036209 4/4, PMC7016109 2/3,
PMC10764899 5/5. The three misses are not study results: a discussion statistic (19% of tinnitus cases had no prior
hearing-loss diagnosis), a background statement (hearing loss is the main risk factor) and the patient flow of the
gluten trial (452 → 193 → 77). The null railway result, the secondary outcomes, the harms and the non-responders that a
single `v1` extractor missed are all in. The extractor now lists **91 claims** where each `v1` extractor listed 21:
every outcome, arm and time point (PMC10764899 alone: 30).

**Cost: 486k tokens, $1.23**, 18 calls: 7 first calls, 6 truncation retries and 5 repairs. With 16k of output the
coverage prompt plus reasoning was cut off, and more than 15 claims per pack failed the limit. The budget profile now
gives `read.claims` 32k and allows 25 claims per pack (decision 2026-11-28), so one call per pack is expected. About
35–45k tokens per pack follows from the first calls (15k in, 11–19k out); that is more than B17.4's 24k, and 4× the
claims also means more verification and mapping. The 1R.5 live check measures the `read` group against its 650k
target; if it is over, the levers are fewer claims per pack (results only, no background) before fewer papers.


### X3 re-run: one extractor at `low` effort with `read.claims.v3` (2026-12-03, reading cost B)

`x3_dual_extraction run --profile budget --single --claims read.claims.v3 --effort low`: same six papers and packs as
the v2 run. Claims in `results/x3/pairs.budget-single-v3-low.md`.

**Cost: 103k tokens, 7 calls, no retries or repairs** (83k in, 19k out: about 2.7k output per pack against 11–19k at
`medium`, where most of the output is reasoning). **Coverage: 21/27 (78%), below the target (≥ 24/27).** Per paper:
PMC9891135 4/6, PMC5615572 **3/6**, PMC7388434 3/3, PMC5036209 4/4, PMC7016109 2/3, PMC10764899 5/5. Beyond v2's three
misses, `low` lost three PMC5615572 results: the main one (the high-risk group's worse pure-tone thresholds, which it
put in one claim citing 19 table cells, dropped by the checker), the pitch null result and the hearing-loss–HHI
association. **`read.claims` stays at `medium`** (B17.3 unchanged).

Found on the way (two earlier attempts, 93k and 103k; 299k for X3 in all): at `low` the model writes a whole table into one claim (10–15
IDs) and p-values for several comparisons ("0.001 vs placebo; 0.044 vs low-dose; …"), so claims now allow 16
`sentence_ids` and `p` 80 characters, and a few invalid claims (≤ 25% of a set) are dropped as rejected items
instead of a repair of the whole pack (decisions.md 2026-12-03).


## X6 Cost and time (`eval.run --mode live`, 2026-11-29)

One synthetic case (`ent.tinnitus-left`) on the `budget` profile (gpt-5.4-mini), from intake to the end of `gaps`
(`--stop-at synthesis --keep`), grounding from the knowledge cache. The model-answer cache hit only 6 calls
(intake, two safety calls, two grounding merges): the questions step's input changed, so everything after it ran
fresh, which makes this close to a cold run of the research stages.

| Group | Tokens | Target (B17.4) | Calls | Note |
|---|---|---|---|---|
| intake_safety | 45k | 150k | 11 | safety ran 3 times (brief update) |
| grounding | 4k | 400k (0 when reused) | 5 | reused; only merges |
| plan | 51k | 80k | 12 | one planner + consolidation, 6 + 2 hypotheses |
| screen | 198k | 200k | 20 | round 1: 290 abstracts; round 2: 94 (404 of 400 `max_screened`) |
| read | 667k | 650k | 76 | 12 papers read (read 356k, verify 283k, reread 28k), ≈ 55k per paper; 2.6% over |
| assess | 423k | ~250k share | 57 | **confirm 290k (24 calls, 110 claims: bug, limit 30)**; map 50k, analysis 36k, fit 26k, gaps 22k |
| **total** | **1.39M** | 2.4M cap | 181 | 66k of it retries/repairs; $2.87 at list price |

Time (active, by stage): reading 245 s, verifying 183 s, confirming 155 s, planning 93 s, gaps 57 s, screening
54 s, safety 52 s, questions 50 s, analysis 38 s, mapping 36 s, searching 30 s, the rest < 30 s each: 1,088 s.

Verification: 138 active claims (125 supported, 13 partial), 17 rejected; the 5% audit picked 4 claims, 0
disagreements (too few to measure; 1R.8 adds more).

**Bugs found (all fixed 2026-11-29, decisions.md):**
1. *Confirm ignored its limit:* the stage chose new claims after every finished batch, so it confirmed 110 instead of
   30. With the limit, confirm is ≈ 3 calls (~40–80k), which brings `assess` to ≈ 200k, inside its share.
2. *Round 2 read nothing:* gaps chose a second round (2 new hypotheses, follow-up queries); it screened 94 abstracts
   and selected 6 papers, then `max_screened` (400 = 300 + 100, the round caps) acted as an acquisition stop and
   blocked fetch and read. The screening cap now stops screening only.
3. *`papers_read` was always 0* (it counted a status reads never have), so `max_total_papers` could never fire.
4. *Screening batches depended on insertion order* (found on 1R.5 (b)): the same papers formed different batches, so a
   re-run missed the cache. Batches now follow a paper identity.

**Projection for a full case after the fixes:** 1.39M − ~0.22M (confirm) + ~0.33M (6 round-2 papers at ~55k) +
~0.25M (report: synthesis, critic, support check, one revision, final check) ≈ **1.75M**, inside the 2.4M case cap
with ~0.65M left; ≈ 25 min active. 1R.8 measures it end to end. No target changes: `read` is 2.6% over (12 papers
instead of 10), `assess` was over only because of bug 1.

## X10 Support check per statement (`x10_support.py`, 2026-11-30)

The 1F live report runs (2026-11-29) had ~30% of support pairs `not_supported` or all-`partial`, the main source of
report issues. Under `support.v1` each statement–claim pair was judged alone, so a statement that combines several
claims could only ever be partly backed by one of them. On run 2's draft: statements citing one claim were 76%
`supported`, those citing 3–4 claims 7%, and all 4 `not_supported` verdicts (→ `misattributed`, replaced by caveats in
finalize) were a weak extra citation on a statement its other claims backed. `support.v2` judges each statement on all
its claims together, lists unrelated citations separately (code drops them), and gives each quote once per call.

Same draft (40 statements, 86 citations), live, gpt-5.4-mini at `low`, budget profile:

| | support.v1 | support.v2 |
|---|---|---|
| calls | 9 | 5 |
| tokens | ~74k | **38k** |
| supported / partial / not supported (statements) | 20 / 16 / 4 | **31 / 9 / 0** |
| issues: misattributed (major) / overreach (minor) | 4 / 16 | **0 / 9** |
| 3–4-claim statements supported | 1 of 15 | 6 of 12 |

Spot check: the 9 `partial` notes name real overreach (an inferred "less typical" from a 95% hearing-loss figure; a
"moderate possibility" the claims don't grade); 2 one-claim statements went `supported` → `partial` for that reason.
The multi-claim statements now `supported` are backed jointly. No citation was marked unrelated on this draft. The
first live attempt failed validation: the model put each statement's text in `statement` (also after the repair; 17k
tokens); the prompt now says "label, not text" and code maps a copied text back to its label.

## X1 Structured output with the step schemas (`x1_structured.py`, 2026-11-30)

PLAN 1A.0 names the `quality` models; M1 runs on OpenAI only, so X1 ran on the model Helix uses, gpt-5.4-mini at each
role's `budget` effort (Claude: later). Five step schemas, 10 live runs each on real step inputs rebuilt from the kept
eval data folders (synthetic cases), model-answer cache off, step validators off (schema validity only). 790k tokens.

| Schema (role, effort) | Valid | First try | Median time | Max output | Tokens |
|---|---|---|---|---|---|
| IntakeResult (intake, medium) | 10/10 | 10/10 | 6 s | 4.4k | 65k |
| ClaimSet (read.claims, medium) | 10/10 | **8/10** | 28 s | 10.1k | 161k |
| ClaimVoteBatch (verify, medium) | 10/10 | 10/10 | 5 s | 2.8k | 66k |
| KnowledgeExtraction (grounding.extract, medium) | 10/10 | 10/10 | 8 s | 3.0k | 104k |
| Report (synthesis, high; 5 full, 5 compact) | 10/10 | 10/10 | 91 s | 37.7k | 394k |

**Pass** (10/10 valid each). The two ClaimSet repairs: a claim cited 5 sentence IDs where the schema allows 4; the
limit reaches the model as a note, not as a provider-enforced constraint (backlog). No truncation with the 48k report
cap (largest output 37.7k). The first summary printed by the script double-counted calls (4 parallel runs per schema
each counted their neighbours'); the table above is recounted per call from the database and matches the ledger.

## 1R.8 case day 1: cold grounding, intake to report (`eval.run --mode live`, 2026-12-01)

`pregnancy.heartburn-pregnant` on `budget` (gpt-5.4-mini), a complaint grounded for the first time, model-answer cache
off (`--no-shared-cache --keep`, results `r8-cold-2026-12-01`). **Pass:** a full checked report within 2.4M, zero ledger
violations.

| Group | Tokens | Target (B17.4) | Note |
|---|---|---|---|
| intake_safety | 50k | 150k | safety ran 3 times (brief update) |
| grounding | 44k | 400k | cold: 16 candidates, 1 read, 17 verified items, pregnancy key |
| plan | 37k | 80k | |
| screen | 172k | 200k | 400 screened (cap) of 539 candidates |
| read | **798k** | 650k | 16 papers (10 + 6 in round 2 from the pool) ≈ 50k per paper; 5 without full text (Europe PMC 500s) |
| assess | 289k | ~250k share | |
| report | 145k | finalization reserve | level `full`, final check 1 major, 0 critical; 12 Known limitations |
| **total** | **1.54M** | 2.4M cap | $3.30 at list price; retries/repairs 84k (10 repairs, 2 truncation retries) |

- **Rounds:** gaps r1 `continue` (pool 776k, 7 new work items, 6 queries) → round 2: 10 queries, 6 papers, 39 claims, a
  new fit and analysis; gaps r2 `stop` (pool 583k). Reading ended on `max_total_papers (16)`, so the report says
  "Research cut by the token budget".
- **Reserves:** 282k of the protected reserves left at the end. Cached calls: 2. Peak held reservations 435k
  (16 calls at once). Ledger: 206 reservations, all settled, groups add up to the total. One `verify.second`
  call used 25.0k against a 23.7k reservation (input under-estimated; within the 100k margin, not a violation).
- **Time:** 2,046 s wall. Task time: read 2,210 s, verify 1,399 s, fetch 391 s, screen 307 s (8 tasks in parallel).
- **Population (1F):** the report carries the banner "Special populations: pregnancy. Much of the evidence comes from
  other groups.", and its caveats name where studies were in non-pregnant adults.
- **Citation chasing failed:** the round-2 snowball task asked Europe PMC for 1,000 citing papers per page, timed out
  three times on one seed and was skipped (one failed lookup ended the whole step). Fixed: the page size is the number
  needed (30), and a failed lookup skips only that seed (`failed_lookups` in the event). Live check of the fixed step
  on a copy of the kept case (no model tokens): 3 seeds, 76 linked papers, 75 new candidates (73 with abstracts), 0
  failed lookups, 76 s.

## 1R.8 case day 2: warm grounding, intake to report (`eval.run --mode live`, 2026-12-02)

`neurology.headache-afternoons` on `budget` (gpt-5.4-mini); its headache grounding (D006261, 11-28) came from the shared
grounding cache (key checked before the run). Results `r8-warm-2026-12-02`. **Pass:** a compact checked report within
2.4M, zero ledger violations (the ledger shows 0 reserved after the run).

| Group | Tokens | Target (B17.4) | Note |
|---|---|---|---|
| intake_safety | 46k | 150k | |
| grounding | 2k | 400k | warm: reused from the cache (cold case: 44k) |
| plan | 41k | 80k | |
| screen | 182k | 200k | |
| read | **1,396k** | 650k | 16 papers (10 + 6 in round 2); see below |
| assess | 349k | ~250k share | |
| report | 92k | finalization reserve | level `compact` (< 400k left at synthesis), 10 Known limitations |
| **total** | **2.11M** | 2.4M cap | retries/repairs 306k (17 repairs, 2 truncation retries); 4 cached calls |

- **Rounds:** gaps r1 `continue` → round 2 with citation chasing (3 seeds, 62 linked, 61 new candidates, 0 failed
  lookups: the 12-01 fix works inside a full case) → gaps r2 `stop`. Reading ended on `max_total_papers (16)`.
- **Read cost (open):** read first calls 728k (388k of it output), 12 read repairs 223k, one truncation retry 48k,
  reread 23k, verify 375k. One paper (task `read:294`) took 235k in 9 calls; five more took 70–105k each. The cold case
  read 16 papers for 798k in total. To find out before the 1H full runs: why the repairs (which validation fails),
  and why output is this large; until fixed, full investigations end with a compact report.
- **Time:** 2,879 s wall.

## Reading cost: where the tokens go (offline, both 1R.8 cases, 2026-12-03)

No model calls: `llm_calls` and `claim_votes` of the kept cases (warm `neurology.headache-afternoons`, cold
`pregnancy.heartburn-pregnant`). "Hidden" = output tokens minus the visible response (characters / 4), i.e. reasoning.

| Part (warm case) | Calls | Input | Output | Hidden of output |
|---|---|---|---|---|
| `read.claims` first calls (`medium`) | 25 | 274k | 330k | ~270k (82%) |
| `read.assess` first calls (`medium`) | 17 | 67k | 57k | ~45k |
| `verify` (`medium`, incl. adjudication) | 49 | 104k | 71k | ~41k |
| `verify.second` (`high`) | 27 | 103k | 90k | ~76k |

The cold case has the same shape (`read.claims` 131k in, 177k out, ~148k hidden; `verify.second` 105k in, 74k out).
**Reasoning tokens, not repairs, rules or input, are what is left after the 12-03 fixes.** The verify system prompt is
~350 tokens, so larger verify batches would save little.

- **Truncation:** the warm case's one `read.claims` truncation (task `read:69`, 11k in) spent all 32k on reasoning
  with no visible output; the retry at the doubled cap took 37k more. Both cold-case truncations were `verify.second`.
- **Second opinions** (warm 167 of 359 claims, cold 130 of 194): the first and second verifier agree 92% / 87%.
  Changed status: warm 2 (claim 284 rejected via `effect_cleared`, 145 kept via `n_cleared`), cold 4 (4, 95, 101
  rejected via `code_flag`; 14 kept via `causal`). `code_flag` (`n_cleared`, `effect_cleared`) does real work; most
  others are `strong_link` / `red_flag` (from `claim_links`).
- **Simulated trigger rules** on the stored votes (none changed any claim's status; savings at the measured
  ~1.1k (warm) / ~1.6k (cold) tokens per second-opinion pair):

  | Rule | Saved warm / cold | Effect |
  |---|---|---|
  | R1: a first `partial` counts as clear (no `unsure` second) | ~7k / ~9k | 2 claims per case stay `partial` |
  | R2: R1 + no `recommendation` trigger | ~34k / ~24k | same |
  | R3: R1 + supported/partial disputes → `partial` without adjudication | ~17k / ~35k | 8–10 claims downgraded (weight × 0.6) |
  | R4: R2 + R3 | ~44k / ~50k | same as R3 |

  Too small next to a ~1.1M read; no rule changed. (Adding the PLAN's "a code rule changed the first vote" to
  `code_flag`, not implemented today, would *add* ~44 second opinions on the warm case.)
- **Per paper:** ~70k without repairs vs the B17.4 estimate of 53k (one pack) behind the 650k target for 12 papers;
  with 16 papers the read group cannot meet 650k at current efforts.

**Options** (none taken yet):
1. Fewer papers (no tokens): round 2 from 6 to 4 papers, or one pack per paper in round 2 (PLAN + decisions.md).
2. `verify.second` at `medium` instead of `high` (~40k per case), checked by re-running the stored batches of both
   cases at both efforts and comparing verdicts (~30–50k tokens).
3. Truncation with no visible output (reasoning ran away): retry at one effort lower at the same cap instead of the
   doubled cap (~30k when it happens, about once per case).
4. Cut `read.claims` reasoning (~270k, the biggest lever): only via a prompt change checked against X3 (`low` effort
   failed, 21/27 vs the 24/27 gate).

## 1H musculoskeletal full investigation: `musculoskeletal.knee-runner` (investigation 2, 12-03 and 12-04)

Synthetic case created in the UI (1G smoke, 12-03), `budget` profile, plan approved, then run with the reading-cost
fixes (`read.claims.v3`, `read.assess.v2`, claims salvage). It hit the 12-03 ceiling at `revise` (task 209 waited
for the reset) and finished on 12-04 after a restart (the queued task was picked up as designed).

| Group | Tokens | Calls |
|---|---|---|
| intake_safety | 25k | 11 |
| grounding | 71k | 16 |
| plan | 66k | 20 |
| screen | 190k | 20 |
| read | **1,110k** | 123 |
| assess | 427k | 61 |
| report | 209k | 13 |
| **total** | **2.10M** (12-03: 2.02M; 12-04: 77k incl. the rerun below) | 264 |

- **Read 1.11M vs 1.40M on the warm 1R.8 case**: the 12-03 fix holds live. Repairs: 113k in 10 calls in the whole
  case (read.assess 4 = 32k, synthesis 1 = 52k, analysis 3 = 14k, verify 1 = 15k), one truncation retry
  (`verify.second`, 17k). Read = read 638k + verify 433k + reread 38k. 16 papers, round 2 ran. Still over the B17.4
  650k read target: what is left is reasoning (see "Reading cost: where the tokens go").
- **First outcome `safety_stop` (a bug, 12-04):** after `revise` changed R80–R83, the recheck critic
  (`critic.combined.v1`) saw only the four changed hypothesis sections plus the safety review, so with the
  `medical_attention` section (R10 "…brought up at a routine appointment…", R11 when to seek care sooner) out of view
  it raised `missing_medical_attention` (major, no statement), which finalize cannot fix by removing a statement:
  the full report was withheld. It also flagged R49 because the cited answer segments (A7, A11) were listed by ID
  only. Fixed (decisions.md 2026-12-04, `critic.*.v2`).
- **Rerun of the review with the fix** (one-off: the v1i1 critic, support, final check and finalize tasks and the
  `regex v1i1` event renamed `…:superseded-12-04`, today's recheck and final-check issues removed from report 1,
  investigation back to `critique`; DB backed up first): critic 8k in / 3.9k out, support and final check from
  the cache (same input). No safety issue; two real majors (R81 population mismatch: OA cohort for a runner's
  chondral defect; R49 overreach: the person's words don't establish catching or giving way). Outcome **`findings`**,
  report level full, 16 Known limitations, 1 statement replaced by a caveat.
- **Lost tokens:** the dev launcher restarted the API on file events with no edit (Windows), killing the first
  final-check call; its reservation stayed held and was booked in full (25.9k on 12-04). Fixed in `scripts/dev.mjs`
  (decisions.md 2026-12-04).
- **Notes bridge:** ran at completion on 12-04: 33 Notes (brief, questions, matrix, 11 analyses, 16 papers, plan,
  safety, search). The withheld report got no Note (by design: the safety review Note stands in for it). After the
  rerun the `final_report report:v1` outbox row was set back to pending and flushed: report Note 48, pinned.
- **Time:** 75,163 s active by the clock (it includes the overnight quota wait).
