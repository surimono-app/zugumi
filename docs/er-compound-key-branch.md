# Fit an ER branch with compound keys on A5

A three-table ER branch can overflow A5 because a compound key such as
`PK, FK` reserves an additional wide column. The identifiers themselves still
have legal word boundaries. In the previous candidate,
`fixtures/rc32-er-cases/branch-keys.mmd` occupied 363.153 pt in Chromium
(359.948 pt in WebKit) after reducing its body text to 8 pt, beyond the
334.488 pt A5 body. Raising the requested minimum
to 10 pt increased the overflow.

The optional fallback stacks the type and keys above the complete identifier
inside each record. It spends available height to preserve the ordinary
approximately 9 pt body, or an explicitly requested 10 pt minimum. The hub
remains on the left, the leaves retain their original order, and both dashed
relationships retain their cardinality markers and captions.

## Admission and ordering

The fallback applies only to a completely recognized, comment-free LR branch
with one hub, two leaves and two relationships. At least one source-owned key
field must contain multiple `PK`, `FK` or `UK` roles separated by commas.
The normal record parser verifies every source field before that decision.
Names, line breaks and marker geometry are not inferred from a fixture name.

The existing long-hub candidate and ordinary column layout are tried first.
An already successful column layout returns immediately. Only a normal refusal
permits the compound-key fallback, after restoring the complete original
drawing. An exception in the column attempt stops the operation after rollback;
it cannot be hidden by a successful later trial.

The public renderer still requires the wrapped candidate, preserved
orientation, automatic fitting and no explicit or required padding. Fixed
layout, automatic orientation selection, explicit host padding and required
theme padding keep their prior paths. This change does not broaden the allowed
graph topology, reverse LR direction, divide an indivisible identifier or lower
a requested type floor.

## Shared layout and transaction checks

The new entry uses the existing two-rank allocator and stacked record shaping.
It measures the hub and leaf-rank minima, including complete titles and legal
word segments, and spends only the available surplus. The ordinary relationship
corridor remains unchanged. Every changed width recomputes record heights.

The existing transaction checks preserve all record characters, compound-key
roles, table ownership, marker definitions and paint. Final measurements require
at least 2 pt glyph and title gutters, separate relationship bands, horizontal
endpoint tangents, clear captions and a drawing within the actual paper body.
Unsupported geometry, a failed write, changed source identity, nonfinite
measurement or insufficient space restores the original SVG and namespace-aware
root attributes. Reapplying a successful result makes no further change.

The long indivisible identifiers in the existing three-table and four-table A5
controls still report their width limits. The new candidate does not imply that
every authored LR diagram has an A5 layout under the same type and direction
constraints.

## Focused verification

The immutable comparison is the prior RC40 checkpoint
`65378d1f1452d66067fae2e9f27baa8ddf956345`, with core SHA-256
`ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3`.
This checkpoint supplements the retained RC39 and earlier comparisons; it is
not a newly accepted release.

`tests/inspect_er_compound_branch.py` declares 32 public requests per browser.
Four A5 targets cover 8 pt and 10 pt minimums on the original compound-key
branch and a renamed graph using `PK, UK`. The remaining requests protect A4,
fixed layout, explicit settings, ordinary and mirrored branches, comments,
heavy rules, the long-word continuation and the extreme unbroken chain.
The producer saves every SVG and reopens its source-owned geometry, physical
type, glyph gutters and relationship routes.

Twenty-eight direct transaction controls exercise the new entry with the actual
unmodified fixed drawing. They include idempotence, mismatched source and
cardinality, removal of a referenced marker, faults in both shaping passes,
corrupted geometry writes, late source or paint mutations and exact rollback.
Three further controls exercise the full branch adapter: a successful
column-refusal-to-stacked sequence, a disabled stacked-layout gate, and an
actual exception during a column write. The exception must be reached and
must prevent any later fallback.

`scripts/er_compound_branch_receipts.py` independently declares the request
matrix and binds it to the exact source and builds. It checks saved XML,
physical dimensions, complete source-owned fields, original leaf order,
markers, paint, measured geometry, reopened observations and reached control
faults. Its negative unit tests reject a fit flag without an A5 fit, reduced
type, lost compound keys, reassigned tables, insufficient gutters and a false
claim that a refused or exceptional trial rolled back.

The retained plain-branch family changes only its existing `keys-A5` control:
that exact request must now satisfy the stricter compound-key geometry
contract. Its other protected drawings and the historical long-hub target
contract remain in place.

```sh
python tests/inspect_er_compound_branch.py --browser chromium \
  --previous-dist /path/to/rc40-pre-a5/dist \
  --dist /path/to/current/dist --output /path/to/new/chromium-results
python tests/inspect_er_compound_branch.py --browser webkit \
  --previous-dist /path/to/rc40-pre-a5/dist \
  --dist /path/to/current/dist --output /path/to/new/webkit-results
```

Complete release acceptance still requires every maintained stage on the final
frozen source, including these two focused stages. These checks and the opened
digital images do not establish native macOS PDF or physical-printer behavior.
