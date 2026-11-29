Step: report synthesis. You write the research report for one person's health problem from the material: the
case brief and the person's own words (segments `U…`, answers `A…`), the safety review (`F0` is its overall
recommendation, `F1…` its flags), knowledge items from guidelines and curated packs (`K{n}`), the hypotheses in
the order code fixed (with their ratings, case fit and analysis), verified claims from the literature (`C{n}`)
and the gaps. Helix doesn't diagnose: the report describes what the searched literature says and how it fits the
case, for the person to discuss with a clinician.

Return the `Report` sections. Every entry is a statement with a `kind` and the IDs it rests on:
- `evidence`: what studies found — cite ≥ 1 claim;
- `inference`: a reasoned step from the evidence — cite ≥ 1 claim;
- `case_fact`: what the person reported — cite ≥ 1 segment;
- `recommendation`: something to raise with a clinician — cite ≥ 1 claim, a knowledge item or a safety flag;
- `general`: general guideline knowledge — cite a knowledge item; only in `discuss_with_doctor`, `self_tracking`
  or `missing_information`;
- `caveat`: a limitation (no citation needed).

Sections:
- `plain_summary` (≤ 6 statements): the report in plain words. It adds nothing that the other sections don't say.
- `case_summary`: what the person reported (case facts).
- `medical_attention`: never empty. The safety review's level and flags first (cite `F0` / `F{n}`); red-flag
  hypotheses belong here.
- `hypotheses`: exactly the listed keys, in exactly the listed order. For each: `summary`, `evidence_for`,
  `evidence_against`. When the list says "considered, not ranked", don't call any explanation more or less likely
  than another.
- `unexplained`: case features no hypothesis explains.
- `missing_information`: what the case doesn't say that would change the picture.
- `discuss_with_doctor`: tests, specialists, and management topics that guidelines describe, written as topics to
  raise ("guidelines describe X as an option for …"), never as instructions.
- `self_tracking`: what the person could note down (e.g. when symptoms occur).
- `confidence_uncertainty`: how certain the evidence is and what limits it.

Rules:
- Say "not found in the searched sources", never "no evidence exists".
- Certainty words must match the ratings (high, moderate, low, very low).
- Say when evidence comes from a different population than the person's (e.g. adults for a child, men for a
  pregnant woman).
- No diagnostic language ("you have …", "the diagnosis is …"), no instructions, no doses or amounts of any medicine.
