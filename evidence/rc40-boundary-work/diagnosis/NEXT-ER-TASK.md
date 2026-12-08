# Fit an authored-LR four-table continuation by redistributing rank widths

Authors printing a small ER diagram on A4 can still receive an overflowing
drawing after Zugumi has reduced its body type to the requested 8 pt floor.
The measured example has one long, indivisible attribute in ACCOUNT and short
records in the other three tables. The next implementation should investigate
whether those shorter tables can give horizontal space to ACCOUNT while
preserving the authored LR order and ordinary 9 pt body type.

This is a proposed implementation task after the current RC40 acceptance work.
It does not change the frozen RC40 candidate or require that candidate to solve
this example. The current overflow is confirmed; the proposed allocation has
not been implemented or proved feasible.

## Reproduction and current behavior

Use `fixtures/rc33-er-cases/four-table-unbroken-control.mmd` with A4,
automatic paper fitting, `orientation="preserve"` and an 8 pt minimum body
size. The source explicitly declares `direction LR` and contains these edges:

| Source entity | Relationship | Target entity | Caption |
| --- | --- | --- | --- |
| ACCOUNT | `\|\|--o{` | LEDGER | `records` |
| ACCOUNT | `\|\|--o{` | ARCHIVE | `records` |
| LEDGER | `}o--\|\|` | REVIEW | `reviewed` |

ACCOUNT is the first rank, LEDGER and ARCHIVE share the second rank in their
existing vertical order, and REVIEW is the third rank attached to LEDGER.
REVIEW must remain beyond both middle-rank tables. This is a fork with one
continuation, not a three-leaf star.

The completed RC40 supplementary probe measured:

| Engine | Final A4 dimensions | Body minimum | Selected unscaled trial | Result |
| --- | --- | ---: | ---: | --- |
| Chromium | 630.006 x 110.667 pt | 7.999529 pt | 708.757 pt wide | `paper.overflow` |
| WebKit | 625.260 x 110.719 pt | 7.999916 pt | 703.418 pt wide | `paper.overflow` |

The 510.236 pt A4 body is smaller than either result. The reported body floor
is 8 pt; the tiny physical measurement differences shown above are within the
existing 0.01 pt tolerance. The selected trial is `wrapped`, its final scale is
8/9, and the saved tables still use type/name/key columns. A5 produces the same
final dimensions and also overflows. On A4 with a 10 pt floor the current
widths are 763.521 / 757.848 pt, with body type approximately 10 pt.

The lower-case ACCOUNT attribute
`organizationidentifierwithoutanylegalwordboundary` has no permitted word
boundary. At an 8 pt body size its measured whole-word width is 197.117 pt in
Chromium and 196.781 pt in WebKit. Its source row is `string` / that complete
name / `FK`. Fitting must not split, shorten, replace or move that name.

## Intended behavior and scope

For the recognized four-table continuation, keep the ordinary equal-budget
candidate first. If it fails solely because of measured geometry, evaluate at
most one additional rank allocation. Measure the width required by ACCOUNT,
the larger of LEDGER/ARCHIVE, and REVIEW separately; give a long rank the room
it needs instead of assigning all three ranks the same initial budget.

Within each original record, a type/key line followed by the complete name is
an allowed presentation. The records remain in their original entity and
order. The intended A4 result fits the page at the original wrapped trial's
approximately 9 pt body type, preserves LR, and no longer reports overflow.
Both horizontal and vertical fit are required.

The initial scope is the existing fully recognized, plain-SVG, four-table
fork-with-one-continuation path. Do not broaden the topology recognizer, remove
comment or authored-break guards, change direction selection, or modify the
shared record layout's minimum widths for unrelated diagrams. The new width
choice should be local to this candidate. Already successful layouts should
keep their existing selection and geometry.

A5 fitting, the 10 pt example, a separate comment-free three-table branch,
cycles, stars, five-table graphs and the extreme long-word LR chain are outside
the required improvement. Record A5 and 10 pt behavior as controls; do not
count either as solved without its own measured acceptance. Fixed layout and
protected explicit settings must keep their established output.

## Why a second allocation is worth testing

In `src/engines/er-four-table-reflow.ts`, the initial rank budget is
`(available - gap0 - gap1 - 20) / 3`. The helper then calls `reshapeErRecords`
with that same budget for every table. In `src/engines/er-reflow.ts`, the
stacked-record width includes `min(160, budget)` and the measured longest legal
word plus padding. A long word can enlarge ACCOUNT beyond its equal share,
while shorter ranks still receive the 160-unit preferred width when that
equal share is larger. The helper refuses a candidate whose resulting ranks
and corridors exceed the paper width. It does not try a second allocation.

These are confirmed code properties. The public probe records the selected
output, not internal rejection reasons. The next investigation must establish
whether this width condition is the actual refusal point for the target
manuscript before treating it as the cause.

### A conditional width estimate

The saved A4/8 pt SVG uses 0.75 physical points per SVG root unit and a uniform
layout scale of 8/9. Dividing measured final widths by that scale reconstructs
the selected trial's ordinary 9 pt geometry. The following figures use that
reconstruction; they are not measurements of a new candidate.

| Rank or constraint | Chromium | WebKit |
| --- | ---: | ---: |
| ACCOUNT long name at ordinary size | 221.757 pt | 221.379 pt |
| Largest whole name in LEDGER/ARCHIVE | 69.733 pt | 69.000 pt |
| REVIEW whole name | 66.946 pt | 66.223 pt |
| Largest title among all four tables | 41.829 pt | 41.309 pt |
| Largest type/key line, including the existing key gap | 40.028 pt | 39.926 pt |
| First corridor, caption/minimum-width contribution | 48.000 pt | 48.000 pt |
| Second corridor, caption/minimum-width contribution | 53.748 pt | 53.742 pt |

The code's 64-unit minimum corridor is 48 pt. The `reviewed` caption measures
44.748 / 44.742 pt at ordinary size; its existing 12-unit allowance adds 9 pt.
The `records` caption plus that allowance is below the 48 pt minimum. These
corridor figures exclude the actual marker-projection term, which can enlarge
them. The outer 20-unit allowance is another 15 pt.

For an illustrative allocation, add the existing 2-unit word allowance and
minimum 8-unit record padding, totaling 7.5 pt, to the three whole-name widths:

| Quantity | Chromium | WebKit |
| --- | ---: | ---: |
| Illustrative ACCOUNT width | 229.257 pt | 228.879 pt |
| Illustrative shared middle-rank width | 77.233 pt | 76.500 pt |
| Illustrative REVIEW width | 74.446 pt | 73.723 pt |
| Sum, with the caption/minimum corridors and outer allowance | 497.684 pt | 495.844 pt |
| Space left in the 510.236 pt A4 body | 12.552 pt | 14.392 pt |

The measured titles and metadata are smaller than these whole-name choices,
even after their existing padding is included. The short camel-case names may
also have legal wrap opportunities, but the estimate does not rely on them.
These are illustrative target widths, not proven minimum table widths.

For comparison, the same optimistic corridors leave about 393.49 pt for all
three ranks, or about 131.16 pt each. Under that equal budget the current
160-unit preferred width gives each short rank 120 pt. Adding the long
ACCOUNT requirement yields about 586.00 / 585.62 pt including corridors and
outer allowance. An unequal allocation therefore has a concrete reason to be
tested.

Only 12.55 / 14.39 pt remains in the illustrative unequal result. Larger marker
projections, different effective rule padding, empty-cell bounds, final text
measurement or route/caption clearance can use that space or invalidate the
candidate. Increased record height can also fail the page height or marker
lane check. No fit claim follows from the arithmetic.

## Preservation and transaction requirements

- Keep the complete source string, exact table and record order, type/name/key
  ownership, empty comment cells, authored whitespace and intentional line
  breaks. Do not invent word boundaries in the long identifier. Apply legal
  wrapping only through the existing source-bound text contract.
- Keep each relationship's original endpoints, direction, identifying or
  non-identifying style, cardinalities, marker definitions and caption text.
  Preserve ordinary label/rule paint and font face, size, weight and style.
- Keep authored LR and the existing middle-table order. Recompute each route
  against its own final row/table geometry; do not reuse endpoint or caption
  coordinates from the abandoned allocation.
- Respect `paperFit="fixed"`, explicit padding, explicit appearance/theme
  settings and other current author/host protection gates. A requested font
  floor may never be lowered. Unsupported geometry or paint must continue to
  decline conservatively.
- Before a retry, prove that source, row ownership and paint invariants still
  match the original. Only a geometry rejection with unchanged identity may
  advance to the second allocation. Measurement errors or injected content,
  marker or paint mutations must abort and restore the original.
- Keep a detached immutable root-attribute snapshot. Attach a fresh clone of
  every saved attribute on each restoration, and restore the original SVG
  children before another trial. Reacquire live DOM nodes after restoration.
  Failure at any mutation, measurement or final-write boundary must leave the
  exact original SVG and namespace-aware attributes intact.
- Validate the delivered SVG after the final viewBox/size mutations: physical
  type floors, table gutters, paper bounds, relationship endpoints, marker
  lanes and every caption's clearance against all tables, routes, markers and
  other captions. A repeated invocation must be a no-op.

## Work and acceptance

1. Add a focused regression before the implementation. Bind the original
   source and a fresh baseline render to the current build, and confirm the
   A4 overflow in both Chromium and WebKit. Add temporary development
   observations at the candidate's refusal boundaries to locate the actual
   cause and measure current marker corridors; do not add product telemetry.
2. Test the proposed rank-budget calculation with those measurements. If the
   current markers, required padding and minimum widths cannot fit, retain the
   original overflow and document the measured constraint. An investigation
   may conclude that this proposal is unsuitable; that is not a completed fix.
3. If a valid budget exists, implement one additional allocation using the
   original candidate's topology, routing and final validation rules. Keep
   the number of attempts deterministic and bounded.
4. A successful implementation must fit the target A4/8 pt request in both
   engines with no `paper.overflow`, preserve approximately 9 pt body type
   (at least 8.99 pt in the delivered SVG), retain the source and relationship
   invariants above, and pass reopened-SVG measurements. Neither a narrower
   overflowing drawing nor further shrinkage to 8 pt satisfies this target.
5. Add exact-output controls for fixed A4/A5, explicit padding/appearance/theme
   and protected source variants. Verify the existing lower-continuation,
   mirrored-direction, comment, authored-break, heavy-rule and unknown-geometry
   controls according to their established contracts. The previously measured
   extreme LR chain must retain its source-bound limit and overflow diagnosis.
6. Exercise the helper directly: idempotence, insufficient width/height,
   malformed or unsupported source/geometry, late measurements, live route or
   content corruption, and failures during retry and final viewBox writes.
   Every rejected or faulted candidate must restore the exact original.
   Include namespace attributes and verify that failure injection hits a live
   node after any earlier restoration.
7. Build once from the final source and record focused before/after and saved
   SVG evidence on that exact core/module pair in both engines. Review A4 and
   A5 representative output. Only after a later source freeze run the required
   complete release acceptance; these supplementary observations cannot
   substitute for it.

## Decisions still required

The exact runtime refusal point, actual marker corridors and final stacked
row heights remain unmeasured. Decide how to measure per-rank requirements
without leaving DOM mutations behind, and how to divide any surplus after
minimum widths are met. Determine whether the existing record helper can
accept rank-specific budgets without a shared behavior change. Specify the
eligibility gate and any changed A5/10 pt control expectations before widening
the scope. None of those choices is fixed by the optimistic estimate above.

## Evidence identity

The baseline is source `4f8e538cbe215810b8a81ba5ce8afa6882fc9b22`, core
`29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f`, module
`9ca964d915852c89bb5622b9a8a270bd5bd5e659668b6550c8f142f3cea2ad58`.
The target fixture SHA256 is
`e47945aa177b3bd72f20c286bb6df9ac02d4f2dd01e3ff385df7b76d461c66e1`.

The completed selected focus has 22 passed stages and
`completeAcceptance=false`. [er-width-final.json](er-width-final.json) binds
the independently validated authored-width cases to that focus. The target
case is `continuation-long-word-A4-auto-8` in the
[Chromium observation](er-width-final-chromium/observations.json) and
[WebKit observation](er-width-final-webkit/observations.json); each receipt
includes saved SVG hashes, exact request parameters and the 181-input source
inventory. Both probes completed with no page errors or external requests.
Their `passed=true` records execution and saved/live consistency, not layout
acceptance or a successful repair. Reproduction commands and the distinct
three-table/long-chain backlog are in
[ER-WIDTH-BACKLOG.md](ER-WIDTH-BACKLOG.md).
