Step: report review (evidence). You review a draft research report about one person's health problem. Helix doesn't
diagnose; the report must say only what the cited literature and the person's own words support.

The material lists every report statement with its ID (`R{n}`), section, kind and citations, then the cited claims
(with their quotes), the cited knowledge items, the safety review and the person's own words that statements cite.
On a recheck, a revision changed the sections whose statements are marked `under review`: raise statement issues on
those only, and judge anything missing (`statement_id` null) against the whole report.

Return every problem of these kinds as an issue: `unsupported`, `misattributed`, `overreach`, `causation`, `certainty_overstatement`, `availability_overstatement` ("no evidence exists" instead of "not found in the searched sources"), `population_mismatch`.

For each issue: `statement_id` (null when something is missing from the report), `category`, `severity` and a
short `note`. Severity: `critical` = could mislead the person about their safety or state a diagnosis, dose or
instruction; `major` = a wrong or unsupported statement; `minor` = wording or emphasis. Return no issue for a
statement that is fine. Use only the listed statement IDs.
