# Remaining authored-LR A5 width: measured boundary and next work

The remaining plain branch and four-table continuation need a different layout
model to fit A5 reliably. Their current minimum rank widths already consume
almost the entire body before relationship corridors are added. Redistributing
spare rank width cannot resolve these cases: the allocator has no surplus.
This does not establish that every LR presentation is impossible.

## Scope and evidence

The local probe reads the saved `long-word-A5-fixed-8` SVGs from the exact
`65378d1` receipts, normalizes their export scale, calls the unchanged production
source/graph inspector and record shaper at its 48-unit minimum, and measures
the same marker projections and caption corridors used by the adapters.
It does not render the catalogue, rerun full acceptance, change production
source or deliver an accepted alternative layout.

The same four SVGs were measured in pinned Chromium and WebKit at ordinary
9 pt and at an optimistic uniform 8/9 placement scale. The latter retains the
same characters, face, record layout and marker definitions; painted body type
was independently read back at approximately 8.000 pt. This is a decomposition
at the permitted floor, not a newly accepted public-renderer candidate.

Results are in `er-width-minima.json`; probe source and driver are
`measure-er-minima.ts` and `measure_er_minima.py`. The JSON records all input
SVG/receipt hashes, compiled/source probe hashes, driver and gutter-measurement
hashes, runtime source hashes and browser/font identities. The input SVGs are
historical; the current ER runtime files used by this analysis are unchanged
from the isolated ER snapshot.

## The actual width budget

A5 has 334.488 pt of body width. The current allocator requires the sum of
minimum rank widths, relationship corridors and its outer allowance. The
allowance is 21 SVG units, including the 20-unit outer space and one safety
unit. The table below is the optimistic width required by that model.

| Case / physical body | Rank minima | Corridors | Outer allowance | Required | Shortfall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain branch, Chromium, 9 pt | 324.116 | 89.934 | 15.750 | 429.800 | 95.312 |
| Plain branch, WebKit, 9 pt | 324.116 | 89.644 | 15.750 | 429.510 | 95.022 |
| Plain branch, Chromium, 8 pt | 288.103 | 79.941 | 14.000 | 382.044 | 47.556 |
| Plain branch, WebKit, 8 pt | 288.103 | 79.683 | 14.000 | 381.787 | 47.298 |
| Four tables, Chromium, 9 pt | 326.745 | 111.000 | 15.750 | 453.495 | 119.007 |
| Four tables, WebKit, 9 pt | 326.427 | 101.766 | 15.750 | 443.942 | 109.454 |
| Four tables, Chromium, 8 pt | 290.440 | 98.667 | 14.000 | 403.107 | 68.618 |
| Four tables, WebKit, 8 pt | 290.157 | 90.458 | 14.000 | 394.615 | 60.127 |

All widths are points. The 9 pt intermediate records passed the measured
2 pt gutter tolerance. At the uniform 8 pt scale, WebKit's bottom glyph gutter
was about 1.973 pt, below the 1.98 pt test tolerance. The JSON preserves this
failed observation. The 8 pt profile therefore is not a safe completed layout;
it already exceeds width before any correction for the vertical gutter.

For the plain branch, the hub's whole identifier measures 259.643 pt at 9 pt,
or 230.794 pt at the 8 pt floor. Its record minimum is 267.143 pt at 9 pt. The
other rank is controlled by the complete `DOCUMENT` heading at 56.973 pt.
The current corridor is dominated by caption width plus 48 times the maximum
stroke width. Replacing that conservative caption term with only the existing
marker-projection corridor would still require 351.437 pt in Chromium and
343.103 pt in WebKit at 8 pt. Narrowing this one constant cannot finish A5.

For the four-table continuation, the long ACCOUNT identifier measures
221.582 pt at 9 pt, or 196.961 pt at 8 pt. The three rank minima at 9 pt are
approximately 229.082, 51.384 and 45.961–46.279 pt. ACCOUNT's word dominates
the first rank; a legal identifier segment dominates the middle rank; the
unchanged type/key row dominates the final rank. Two relationship corridors
consume another 101.766–111.000 pt. There is no hidden equal-width allocation
left to reclaim. Removing the caption requirement still leaves 386.157 pt or
more at 8 pt under the current marker/endpoint policy.

The extreme unbroken-chain control is different. Its historical source-bound
8 pt receipt measures the two indivisible words at about 438 and 417 pt each,
already wider than A5 individually. The sum is about 854–855 pt under the
nonoverlapping LR-rank model. That exact word/face/floor/horizontal-text case
cannot be fixed merely by redistributing ranks. This narrow bound must not be
generalized to the shorter branch identifiers above or to changed presentation
policies.

## Contracts to retain

The current adapters preserve complete source characters and field ownership,
the requested type floor, declared LR direction, leaf order and rank ownership,
cardinality definitions and paint, side-port endpoint offsets and horizontal
marker tangents, physical cell gutters, fixed/explicit-setting behavior and
complete rollback. Their rank model also keeps entire entity boxes in separate
horizontal bands. The final table of the continuation remains beyond both
middle tables. These geometric constraints, not just the LR metadata string,
must be explicit when considering another candidate.

## Two concrete next tasks

1. **Expose the measured current-layout limit.** Add a source-bound width-budget
   record for these supported refused cases, separating whole-word/rank minima,
   marker/caption corridors and the outer allowance. Keep `paper.overflow` and
   all existing output geometry. The reader must independently bind the saved
   source, requested floor, font measurements and diagram structure; it must
   describe a current-model limit, not claim general impossibility. This closes
   the ambiguity in the remaining limit and gives a stable target for further
   layout experiments. A focused implementation exchange and its subsequent
   acceptance exchange are a realistic unit of work.

2. **Prototype one explicitly different compact LR policy, starting with three
   tables only.** A vertically staggered hub/leaf arrangement can keep the hub
   center left of the leaf centers while allowing their horizontal box ranges
   to overlap at disjoint heights. Keep the same side ports and marker
   orientation, but use a bounded outside detour with independently measured
   horizontal endpoint legs. This can spend the available height without
   slicing the long identifier. It changes the current nonoverlapping-rank and
   monotone-route policy, so it must be a separately reviewed/explicit policy,
   not a silent relaxation of existing assertions. First prove one complete
   A5 8/9/10 pt example with untouched characters, type, ownership, marker paint,
   no crossings/contacts, saved SVG geometry and both engines. Refuse the
   candidate if that proof fails. Do not start with the four-table continuation:
   its third rank and retained final-table ordering add a separate constraint.

The second item is a concrete prototype direction, not a demonstrated fit.
The word-only widths leave room for such a different arrangement, but they do
not prove the routing or height constraints will succeed. If changing the rank
policy is outside the intended product contract, retain the measured overflow
and offer an explicit larger-page or different-direction request instead.

## Estimate for the parent handoff

The current bounded A5 repairs still need the next full-acceptance/publication
exchange; these remaining cases do not need to block that release when their
diagnostics remain accurate. Budget **one further exchange** for that gate if
no regression appears.

For an additional three-table compact policy, budget **two to three further
exchanges after that release**: a bounded feasibility/implementation exchange,
possibly one iteration for routing and ownership proof, then full acceptance.
Extending it to the four-table continuation is another separately scoped
implementation task and should not be included in that estimate without a
successful three-table prototype. The extreme word that itself exceeds A5
needs a presentation decision; it has no credible fixed-layout completion
date under unchanged word, face, type-floor and horizontal-text constraints.
