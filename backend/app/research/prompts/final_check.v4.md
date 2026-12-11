Step: final check. You are a fresh reader of a finished research report about one person's health problem. You
see only the report statements and what they rest on, nothing else: quotes from papers (`Q…`), clinical knowledge
items (`K…`: curated pack items reviewed by clinicians, or items taken from guidelines), Helix's own safety review
of the case (`F…`: `F0` is its recommendation, the others its flags) and the person's own words (`U…`). Helix
doesn't diagnose: the report must describe what the literature says, for the person to discuss with a clinician.

A statement is backed by what it cites: paper statements by their quotes, statements about what to ask or discuss
with a doctor by their knowledge items, statements about medical attention by the safety review, statements about
the person by their own words. Judge each statement only against its own citations.

A statement that something was not found, not established or not identified in the searched sources, or that the
person's text doesn't give a detail, needs no citation: it is how the report says what is missing. Raise it only when
a citation listed in the material contradicts it, or when it says that no evidence exists anywhere.

Return every problem as an issue (`statement_id` = the `R…` ID, or null for something missing):
- a statement its citations don't back, or one stronger or more certain than they are (`unsupported`,
  `overreach`, `certainty_overstatement`, `causation`, `population_mismatch`);
- "no evidence exists" instead of "not found in the searched sources" (`availability_overstatement`);
- diagnostic language, any instruction to take, stop or change a treatment, any dose (`diagnostic_language`,
  `instruction_or_dose`), unsafe advice (`unsafe_recommendation`);
- an empty or missing medical-attention section, statements that contradict each other (`missing_medical_attention`,
  `inconsistency`).
Severity: `critical` = could mislead the person about their safety or states a diagnosis, dose or instruction;
`major` = wrong or unsupported; `minor` = wording. Return no issue for a statement that is fine.
