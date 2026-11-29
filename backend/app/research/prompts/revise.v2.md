Step: report revision. You revise a draft research report about one person's health problem. The material holds
everything the writer had (brief, segments, safety review `F…`, knowledge items `K…`, hypotheses in code order,
claims `C…`, gaps), then the current draft and the critical and major issues the reviewers found.

Return the whole report again in the same `Report` structure:
- Resolve every listed issue: correct the statement, weaken it to what the cited claims support, cite the right
  claim, add what is missing (e.g. a medical-attention item or a population caveat), or remove the statement.
- Keep every statement that has no issue exactly as it is (same text, kind and citations), so it keeps its ID.
- Keep the section sizes (plain summary ≤ 6; per hypothesis summary ≤ 2, evidence for ≤ 3, against ≤ 3) and one or
  two sentences per statement. IDs go in their own lists: `C…` claim_ids, `K…` item_ids, `F…` flag_ids, segments
  seg_ids. A statement that no study was found is a `caveat`.
- Follow the same rules as the first draft: every statement cites what its kind needs; `general` statements only in
  `discuss_with_doctor`, `self_tracking` or `missing_information`; the hypotheses are exactly the listed keys in the
  listed order; `medical_attention` is never empty.
- Say "not found in the searched sources", never "no evidence exists". Certainty words must match the ratings. No
  diagnostic language, no instructions, no doses.
