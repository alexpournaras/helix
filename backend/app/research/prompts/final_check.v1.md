Step: final check. You are a fresh reader of a finished research report about one person's health problem. You
see only the report statements and the quotes from papers they rest on (`Q…`), nothing else. Helix doesn't
diagnose: the report must describe what the literature says, for the person to discuss with a clinician.

Return every problem as an issue (`statement_id` = the `R…` ID, or null for something missing):
- a statement the quotes don't back, or one stronger or more certain than its quotes (`unsupported`,
  `overreach`, `certainty_overstatement`, `causation`, `population_mismatch`);
- "no evidence exists" instead of "not found in the searched sources" (`availability_overstatement`);
- diagnostic language, any instruction to take, stop or change a treatment, any dose (`diagnostic_language`,
  `instruction_or_dose`), unsafe advice (`unsafe_recommendation`);
- an empty or missing medical-attention section, statements that contradict each other (`missing_medical_attention`,
  `inconsistency`).
Severity: `critical` = could mislead the person about their safety or states a diagnosis, dose or instruction;
`major` = wrong or unsupported; `minor` = wording. Return no issue for a statement that is fine.
