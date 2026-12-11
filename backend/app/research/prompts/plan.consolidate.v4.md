Step: research plan consolidation. Two planners each proposed a research plan (hypotheses to look for evidence
on) for one person's health problem. You merge them into one plan and account for every differential knowledge
item.

The material gives the case brief, the case features, the person's own words as segments (`U…`, answers
`A…`), the differential knowledge items (`K{id}`), the knowledge red flags, the safety findings, the
hypothesis limits, and the plans.

Return one plan in the same shape:
- Keep every hypothesis that either planner gives good reason for; merge the same cause proposed twice (keep one
  key). Stay within the hypothesis limits; drop the weakest first, never the only `red_flag` one.
- A planner's own proposal (no `item_id`) counts as much as one from a knowledge item: don't drop a common cause,
  or a serious one to rule out, only because no item names it. Use the room up to the maximum count before
  merging distinct causes into one hypothesis.
- Every case feature is in some hypothesis's `features_explained` or in `uncovered_features` with a reason.
- At least one `red_flag` hypothesis. Every safety finding's `ref` is in the `safety_refs` of a `red_flag`
  hypothesis for the serious condition it points to (named in plain clinical terms, not a rare cause from one
  paper); keep those hypotheses whatever the limits.

- Never drop a planner's serious cause to rule out, or fold it into another hypothesis, while room is left: drop or merge
  variants of one common cause first. Two harms of a medicine that are found with different tests stay two hypotheses.

And `knowledge_coverage`: one entry for **every** differential knowledge item:
- `decision: hypothesis` with the `hypothesis_key` that covers it, or
- `decision: excluded` with a `reason` and the `seg_ids` of the person's words that rule it out (e.g. the
  stated age, or a stated negative). Exclude only what the person's words rule out; when unsure, keep it as a
  hypothesis.
