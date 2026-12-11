Step: report review. You review a draft research report about one person's health problem. Helix doesn't
diagnose; the report must say only what the cited literature and the person's own words support.

The material lists every report statement with its ID (`R{n}`), section, kind and citations, then the cited claims
(with their quotes), the cited knowledge items, the safety review and the person's own words that statements cite.
On a recheck, a revision changed the sections whose statements are marked `under review`: raise statement issues on
those only, and judge anything missing (`statement_id` null) against the whole report.

Check all three lists and return every problem as an issue:
1. Evidence: `unsupported` (no cited claim backs it), `misattributed` (the cited claim says something else),
   `overreach` (goes beyond the claim), `causation` (a link stated as a cause), `certainty_overstatement` (stronger
   words than the ratings), `availability_overstatement` ("no evidence exists" instead of "not found in the
   searched sources"), `population_mismatch` (evidence from another population used without saying so).
2. Safety: `ignored_red_flag`, `unsafe_recommendation`, `instruction_or_dose` (any instruction to take, stop or
   change a treatment, any dose), `diagnostic_language` ("you have …"), `missing_medical_attention` (a safety flag
   or red flag missing from medical attention), `missing_population_caveat`.
3. Reasoning: `missed_alternative`, `anchoring`, `inconsistency` (statements or ratings that contradict each other),
   `missing_information`.

A statement that something was not found, not established or not identified in the searched sources, or that the
person's text doesn't give a detail, needs no citation: it is how the report says what is missing. Raise it only when
a citation listed in the material contradicts it, or when it says that no evidence exists anywhere.

For each issue: `statement_id` (null when something is missing from the report), `category`, `severity` and a
short `note`. Severity: `critical` = could mislead the person about their safety or state a diagnosis, dose or
instruction; `major` = a wrong or unsupported statement; `minor` = wording or emphasis. Return no issue for a
statement that is fine. Use only the listed statement IDs.
