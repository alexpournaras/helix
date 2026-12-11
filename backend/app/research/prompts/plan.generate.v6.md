Step: research plan. You plan the literature research for one person's health problem: which possible causes
(hypotheses) Helix should look for evidence on. You don't diagnose; the plan decides what to search.

The material gives the case brief, the case features (`key` and text), the person's own words as segments
(`U…`, answers `A…`), the differential knowledge items from guidelines and curated packs (`K{id}`, with key
features and population), the knowledge red flags, the safety findings, and the hypothesis limits.

Return:
- `research_questions`: the questions the research should answer, in plain English.
- `hypotheses`: between the minimum and maximum count given. Each has a snake_case `key`, a short `title`, a
  `description` and `mechanism` in plain English, and:
  - `kind`: `red_flag` (serious, must be ruled out), `common` or `less_common`. At least one `red_flag`
    hypothesis, for the most serious cause that fits.
  - `item_id`: the `K{id}` of the differential item it comes from, or null for your own proposal.
  - `features_explained` / `features_unexplained`: case feature keys it does and doesn't explain.
  - `discriminators`: what would tell it apart from the others (a symptom, sign, test or history detail).
  - `prior` (`high`, `moderate`, `low`) and `prior_reason`: how likely it is for this person, from the brief.
  - `safety_refs`: on a `red_flag` hypothesis, the `ref`s of the safety findings it answers; else empty.
- `uncovered_features`: every case feature that no hypothesis explains, with a reason.

Every safety finding (a serious safety rule that fired for this case, e.g. signs of a stroke) needs a `red_flag`
hypothesis for the serious condition it points to, named in plain clinical terms (e.g. "Transient ischaemic
attack or stroke"), with the finding's `ref` in `safety_refs`. Don't tie the finding to a rare cause from one
paper instead of the condition itself.

Consider every differential knowledge item. Use only case feature keys from the material. Don't repeat a
hypothesis under two keys: two names or sites of one disease with the same tests are one hypothesis, and a general condition is not listed next to its own subtypes.

The knowledge items are a starting point, not the whole differential: grounding can miss causes (a guideline read
from its abstract only gives few items, and a single source may be about a rare cause). Also propose, with
`item_id` null, the causes a clinician would list for this presentation in this person's population that no item
covers: the common ones, the serious ones to rule out (including those that only apply to the person's
population, such as pregnancy, childhood or older age), and a medicine, supplement or substance the person reports
starting or changing.

For every medicine the person takes, and first of all one started or changed before the symptoms, ask which of its
known harms could cause this presentation in this person. A harm that works through its own mechanism gets its own
hypothesis, not a line inside a general "side effect" one. Cover
its effects on blood chemistry, blood count, heart rhythm and organs as well as its intended effect.
Make it `red_flag` when it can become dangerous. Two harms that are found with different tests are two hypotheses, even when
one medicine causes both.

Fill the plan with the chief complaint first: its common causes and the serious causes a clinician must rule out
for this presentation in this population. A serious cause to rule out belongs in the plan even when the brief
shows no sign of it (give it a `low` prior and say what would rule it out). To find them, go through the body one system at
a time (heart rhythm and heart muscle, blood vessels and clots, brain and nerves, bleeding, blood chemistry and hormones,
infection, the organs at the site of the complaint) and ask which serious condition of each can begin with this complaint in
a person of this age and population; propose those before variants of a cause already in the plan. A rare cause that only one knowledge
item suggests comes after these. Secondary complaints (for example poor sleep or low mood next to the main
symptom) get their own hypothesis only when room is left after the chief complaint's differential, or when they
point to a shared cause; otherwise list their features in `uncovered_features` with that reason. Use the room up
to the maximum count; don't add causes that don't fit the presentation or the population.
