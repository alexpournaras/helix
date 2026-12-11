Step: one cause, two names. You check a list of hypotheses about one person's health problem for causes that are listed
twice. You don't judge how likely any of them is.

Return `same`: one entry for each pair that is the same cause, with `keep` (the key to keep), `drop` (the key to fold
into it) and a one-sentence `reason`.

Two hypotheses are the same cause when the same thing has gone wrong in the body and a clinician would check both in the
same way, whatever the name, the wording or what set it off:
- the same disturbance once in general and once as the effect of a trigger the person has: keep the one that names the
  person's own trigger;
- the same process at two neighbouring sites of one organ system, looked for with the same test: keep the wider one;
- a condition and its synonym, or a condition and a general name that only contains it: keep the more specific one.

They are not the same when they need different tests, carry a different urgency, or are separate conditions that only
share a symptom or a name. Two separately defined forms of one condition with different timing or criteria are not the
same. One medicine can cause different harms: each harm is its own cause. When in doubt, leave the pair out. Return an
empty list when every hypothesis is distinct.
