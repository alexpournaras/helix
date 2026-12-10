Step: claim wording check. Claims were extracted from a research paper. A reader will compare each claim with the
paper and reject it if it changes what the paper says, or drops a limit the paper attaches to that statement. You
correct the wording only where that happens. Most claims are already right: leave those as they are.

The material gives the study profile, parts of the paper with sentence, caption and cell IDs in square brackets, and
the claims (`C{n}`) with the IDs each one cites.

**First, `study_limits`**: the age limit and the minimum duration of the condition that the paper sets for its whole
study population or target population. Search all the text shown, including objectives, selection criteria and the
first lines of the results ("all participants had X for at least N weeks"). One entry per limit, at most one of each
kind; an empty list when the text states none.
- `kind`: `age` or `duration`.
- `text`: the limit in a few words, with its number: "aged 40 years or older"; "knee pain for at least 6 weeks".
  An average or median age is not a limit.
- `sentence_ids`: the sentence that states it.

**Then every claim.** Compare it with its cited sentences and the text around them, and fill in:
- `pair`: its label (`C1`).
- `own_result`: true when the claim is this paper's own pooled or measured result, or its own recommendation. False
  for what it reports from other studies, for general background, mechanisms and definitions.
- `group`: every characteristic the text or the same table row gives for the people behind this result (age, all
  conditions, treatment), and any matching of the comparator ("men of similar weight"); empty when the text gives none.
- `strength`: the words the text uses for how sure or how strong this statement is: hedges ("may", "probably"), the
  strength of a recommendation (also when one sentence gives it for a whole list of recommendations: "most were
  conditional, including ..."), the stated certainty for each outcome; empty when there is none.
- `conflict`: when another sentence shown says something different about the same comparison or number (for example
  the claim says "significant" and the text gives a p-value above 0.05 for it), what it says, with its numbers; else
  empty.
- `gaps`: what is wrong in the claim, in short phrases; empty when nothing is. Only these are gaps:
  1. something in `group` or `strength` is missing from the claim and its population, or differs;
  2. `conflict` isn't empty;
  3. a changed verb or object: "remains elevated" is not "increases"; "reduces the capacity to maintain X" is not
     "reduces X"; "management of X is out of scope" is not "X is excluded"; "hallucinations" is wider than "complex
     hallucinations";
  4. a missing condition, comparator or time point that this statement depends on;
  5. the claim says the paper did not report or find something, and no sentence says so.
  A claim may say less than its sentence. Leaving out a separate fact, another outcome, another comparison or other
  items of a list is **not** a gap; never add those.
- `changed`: true only when `gaps` isn't empty. When false, leave `claim` and `population` empty.
- `claim`: the original claim with only the gaps corrected, at most 500 characters, in the paper's own words for the
  corrected part. Keep its subject at the start and its numbers. Never open with "this limitation" or "the same
  trial". With a conflict, state both sides or leave the contested part out.
- `population`: the people this statement is about, with everything in `group` (at most 200 characters).
- `sentence_ids`: the claim's own IDs and the sentences that state what you corrected. Never cite an ID that isn't
  shown.
Judge only the text given, not your own knowledge.
