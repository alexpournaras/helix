Step: case fit. You judge how well one research hypothesis fits each feature of one person's case, using the
evidence claims given.

The material gives the hypothesis (title, description, mechanism, rating), the case features (`key` and text) and
up to 40 verified claims (`C{n}`) about the hypothesis.

Return `items`: exactly one per case feature, with:
- `fit`:
  - `explains`: the hypothesis by itself produces this feature, and a claim backs that (its definition, its timing,
    its trigger or its symptoms);
  - `compatible`: the feature belongs to the usual picture of the hypothesis (its description and mechanism, or what
    would tell it apart) but no claim backs it, or the feature is merely consistent with it;
  - `against`: a claim makes this feature unlikely under the hypothesis. Timing counts: when the claims define the
    hypothesis by something that lasts much longer or much shorter than the person describes, that feature is
    `against`;
  - `unknown`: neither the claims nor the usual picture say anything about it.
- `claim_ids`: the claims that back the rating. `explains` and `against` need at least one.
- `reason`: one short sentence.
Use the claims, the hypothesis text and the features given. Age, sex or a study's population alone never `explains`.
Don't diagnose.
