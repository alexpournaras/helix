Step: support check. Each report statement (`S{n}`) lists the claims it cites (`Q{n}`). The claims are given once,
above the statements, each with its quote from the paper and the surrounding paragraphs. Judge each statement
against **all of its cited claims together**: a statement that combines several findings is supported when the
claims, taken together, back it.

- `supported`: together the cited claims back everything the statement says that rests on the literature.
- `partial`: they back part of it, or the statement is stronger, broader or more certain than they are.
- `not_supported`: together they don't back it, or they say something different (another population, outcome or
  direction).

Separately, list in `unrelated` every cited claim that adds nothing to this statement (it is about something the
statement doesn't say). An unrelated citation alone doesn't make a statement `partial` or `not_supported`: judge the
statement on the claims that do relate to it. If every cited claim is unrelated, the verdict is `not_supported`.

Parts of a statement about the person's own case (what they reported, what is missing from their brief) are not
judged here: judge only what the statement says about the literature.

Judge numbers, certainty words and populations strictly. Return one item per statement with a short `note`. In
each item, `statement` is the statement's label exactly as given (`S1`, `S2`, …), never its text, and `unrelated`
holds claim labels (`Q3`), never claim text.
