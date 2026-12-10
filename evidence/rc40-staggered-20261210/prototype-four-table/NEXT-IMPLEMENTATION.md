# Four-band LR continuation: prototype and next implementation

The source manuscript `four-table-unbroken-control.mmd` can fit A5 at a 10 pt
body floor by placing its four complete tables in separate vertical bands.
The prototype keeps the ACCOUNT -> LEDGER / ARCHIVE branch, the LEDGER -> REVIEW
continuation, center LR order, the original side ports, and all source-owned
text, keys, captions and cardinality paint. It is an experiment outside the
repository. It does not add four-table support to the production three-table
adapter, and it is not release acceptance.

The first construction passes all recorded checks at 10 pt in Chromium and
WebKit, and at 9 pt in WebKit. Chromium 9 pt fits and passes the semantic and
geometry checks, but its original strict marker-ink comparison fails. That
failure is retained. A separate boundary investigation identifies a very small
SVG endpoint rounding difference; it does not turn the original result into
an accepted pass.

## Inputs and reproduction boundary

- Source revision: `2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b`.
- Runtime core: `c8568c4f26cccd5f10603c4e2f2de2a399c1e9c7481a265f66dc104081913c43`.
- Runtime module: `b8c87dd8894949d097996bef856a22661994ef44cb825cb9268d1ca7e20bfd8f`.
- Source: `fixtures/rc33-er-cases/four-table-unbroken-control.mmd`.
- The actual source, input/output SHA-256 values, browser/font identities and all
  imported runtime source hashes are in `initial/results.json`.
- Fresh public SVG inputs use fixed fitting for the ordinary 9 pt source and
  automatic fitting with an explicit 10/11/12 pt floor for the other inputs.
  The prototype removes only the export scale wrapper, then delivers the
  requested physical body size. It does not replace font faces or marker
  definitions. The final SVGs are saved and reopened. They name the pinned
  Noto Sans CJK JP family and rely on the installed Japanese fonts; they do
  not embed general-purpose font bytes.
- The paper body is 118 x 180 mm, or 334.488189 x 510.236220 pt.

The manuscript and its indivisible identifier differ from the three-table
example. These measurements do not show that four tables generally need less
space than three tables.

## Observed measurements

| Browser | Body floor | Width x height, pt | Original strict prototype result |
| --- | ---: | ---: | --- |
| Chromium | 9 | 305.769035 x 429.376694 | Fails only the raw own-marker sample equality |
| WebKit | 9 | 296.394035 x 429.445313 | Passes the recorded prototype checks |
| Chromium | 10 | 321.851204 x 457.892944 | Passes the recorded prototype checks |
| WebKit | 10 | 320.913526 x 458.247709 | Passes the recorded prototype checks |
| Chromium | 11 | 346.377654 x 490.895033 | Width exceeds this paper body |
| WebKit | 11 | 345.439721 x 491.248884 | Width exceeds this paper body |
| Chromium | 12 | 371.190582 x 540.375183 | Width and height exceed this paper body |
| WebKit | 12 | 370.252991 x 540.375000 | Width and height exceed this paper body |

The 11/12 pt results are bounds for this construction and these particular
record budgets. They are not impossibility proofs for all LR presentations.
Different horizontal center placement or caption-band allocation was not
accepted or substituted to make those failed examples appear successful.

At 9 pt, the minimum complete ACCOUNT record is 229.269035 pt wide. At 10 pt it
is approximately 253.789 pt wide. The prototype keeps that complete minimum
width and assigns a 160-unit record budget, approximately 120 pt, to each
remaining table. This avoids the excessive wrapping of the 46-56 pt minimum
leaf widths. Measured table heights at 10 pt are approximately 94.32-94.41 pt
for ACCOUNT and LEDGER, and 57.38-57.43 pt for ARCHIVE and REVIEW.

All 9/10 pt drawings retain at least approximately 2.594 pt of measured body
clearance. The independent painted-bounds calculation finds at least 7.012 pt
outside the total ink, 2.500 pt between a caption and a table, 2.613 pt between
a caption and a route, and 5.624 pt between a marker bound and a following
nonendpoint segment. There are no table traversals, table overlaps or relation
crossings in these drawings. The entire long identifier remains one line.
All headings, body text and captions retain the requested physical type floor
within the existing measurement tolerance.

Representative Chromium 10 pt and WebKit 9 pt PNGs were opened and inspected.
The complete identifier, four distinct tables, captions and side ports were
readable. This is a representative image inspection, not PDF, native view or
physical-paper acceptance.

## The bounded layout

The supported graph has exactly four entities and three forward LR relations:
one hub has two outgoing branches, exactly one branch continues to a terminal
entity, and no entity or relation has another role. For this manuscript, the
continuing branch is the upper branch. The vertical order is therefore:

1. REVIEW
2. LEDGER
3. ACCOUNT
4. ARCHIVE

The branch leaves keep their original upper/lower order. ACCOUNT's center
stays left of both leaf centers. REVIEW's center stays right of both leaf
centers, including the noncontinuing ARCHIVE table. The continuation would
need the mirrored vertical order if the lower branch continued; that alternate
source form has not been validated by this experiment.

The hub uses its measured whole-record width. The middle tables share a right
boundary beyond the hub's right-side marker projection. The terminal table
uses a second outside corridor and remains beyond both middle-table centers.
Each relation is a five-segment orthogonal path with six points: a horizontal
source leg, an outside vertical leg, a horizontal gap leg, an inside vertical
leg and a horizontal target leg. Source and target port sides and marker
orientations remain unchanged. Captions stay with their source relationship in
the empty band beside the gap leg.

The current pure construction uses a measured caption band of at least
`2 * captionHeight + 16` native units. It leaves the regular 10-unit outside
allowance and 8-unit straight marker allowance intact. No tighter three-table
margin exception is needed for the successful 10 pt four-table examples.

## Chromium 9 pt: retained failure and separate diagnosis

Two crow-foot parts owned by LEDGER each differ by four samples in the original
0.5-unit marker-ink grid. The relevant source endpoint gap is about
6.2500152588 units after `getPointAtLength`; the first reconstruction has a
6.25-unit gap. Native path coordinates and table transforms do not necessarily
round their decimal coordinates in the same way.

`initial/ink-boundary-and-clearance.json` records a separate investigation:

- The largest changed marker-local clipping edge is 0.0000152587892 SVG units,
  approximately 0.0000114440919 pt at this scale.
- All changed samples lie inside the 0.0001-root-unit boundary band in both
  the old and new drawing.
- The nonboundary visible sample sets and the nonboundary source-owned masked
  sample sets are identical, not merely equal in count.
- No changed sample is hidden by another table or by unrelated paint.
- The original strict equality failure remains in `initial/results.json`.

The independent port observer also measures actual path endpoints against
actual table boxes. Across the tested cases, the greatest side-gap difference
is approximately 0.0000531 SVG units and the greatest normalized vertical-port
difference is below 0.00000015. Four negative observations deliberately move a
clipped source or target endpoint by 0.01 unit. Both browser engines reject
those changes under the port comparison and the marker-mask comparison.

The boundary investigation is evidence for the cause, not permission to
broaden production tolerances or ignore differing sample counts. A next
implementation must either avoid the coordinate round trip or retain a clear
refusal for inputs whose required clipping cannot be preserved.

### Coordinate-construction trials completed separately

`four-staggered-precision.ts` offers two explicit experimental trials:

1. Construct LEDGER's endpoint coordinates from its measured original painted
   gaps and its new actual rectangle, instead of the nominal rectangle alone.
2. Additionally increase LEDGER's half width by two Float32 ULPs while keeping
   its planned center. The total width change is 0.000030517578125 native units,
   or approximately 0.000022888184 pt. An offline representability calculation
   shows that this phase can express both original side gaps simultaneously,
   within ordinary double-arithmetic roundoff.

The first option changes how coordinates are calculated. The second changes a
layout-owned width by a computed representable increment; it is not a new
arbitrary clearance constant. The first trial is a concrete next implementation candidate, but it remains
outside production. `float32-construction.json` explicitly marks the simulation
as not a browser acceptance test. `run_precision.py` preserves the original
strict ink check and also compares the complete raw visible and masked sample
sets.

The short Chromium-only run completed after the release runner had closed its
browser. Its result is in `precision/results.json`:

- **Measured painted gaps only:** the original strict own-ink comparison and
  the complete raw visible/masked sample sets now match the source exactly.
  Source/style identity, all physical text floors, gutters, route/table/caption
  clearance, and saved geometry also pass. The result stays
  305.769035 x 429.376694 pt. No tolerance was changed.
- **Requested width phase:** the existing record shaper caps its budget at
  160 units. The requested increment therefore did not change the actual
  LEDGER width. This trial produces the same SVG SHA as the first trial; it
  does not validate the proposed width-phase construction.
- The production three-table adapter was called with the original four-table
  source and SVG. It returned false and preserved the complete serialized SVG
  byte for byte. That guard has not been expanded.

For the measured-gap result, a continuous marker-local clipping edge can
still differ by approximately 0.000015259 units even though all sampled visible
and masked points match. The result resolves the observed strict sample-grid
failure for this input. It does not prove exact real-number equality of every
possible ink point, and it does not establish a general SVG precision policy.
The remaining numerical contract should be reviewed explicitly. The original
failed construction is preserved without modification.

## Smallest next production task

Implement a separate bounded four-table continuation adapter and pure planner.
Keep the existing three-table inspector's exact cardinality guard. Do not make
that adapter accept four entities by weakening its current checks.

The activation contract needs an explicit decision. Extending the existing
`staggered` request to a new topology changes the present four-table protected
control's result. Either document and review that expanded opt-in support or
introduce a distinct explicit request. The current experiment does not decide
or apply that API change.

The implementation and its focused evidence should enforce the following.

| Area | Required behavior |
| --- | --- |
| Source topology | Exactly one forward LR four-entity continuation; complete source records and unique source-owned relations; reject comments, unknown structures, reversed edges and extra entities or routes initially. |
| Record layout | Preserve complete characters, field/key ownership and authored paint; never split the indivisible identifier; measure both actual dimensions and all physical text floors. |
| Rank meaning | State the changed policy explicitly; keep hub center left of both branches, terminal center right of both branches, and original branch order. |
| Ports | Read and preserve source-owned sides, measured gap and normalized vertical position; retain horizontal marker tangents and verify actual written paths. |
| Ink | Preserve marker definitions, references and paint; require opaque visible table masks, including all ancestors; reject unmeasured effects and text/tspan stroke; keep the 2 pt physical clearances and viewBox containment. |
| Routing | Use source-bound captions, disjoint vertical table bands and bounded outside corridors; reject route/table crossings, route crossings, caption interference and foreign marker masking. |
| Numerical behavior | Keep raw ink evidence, actual endpoint measurements and analytical clipping evidence separate; add negative cases outside any justified numerical bound; do not certify geometry solely from an equal count. |
| Transaction | Snapshot complete content and root attributes, including namespaces; restore on every refusal or exception; audit expected geometry and immutable identity after writes; make repeated application stable. |
| Host controls | Keep fixed fitting, explicit/required padding, unsupported graphs and unknown paint on the preceding renderer result; preserve existing diagnostics when a trial does not fit. |
| Evidence | Compare to the next accepted baseline and to the same candidate's default policy; save and reopen all final SVGs; reconstruct source fields, four rectangles and the actual six-point routes in an independent reader. |

The first public matrix should cover 8/9/10 pt, A4/A5, fixed and explicit-padding
controls, both continuing-branch positions, input/style/source refusals and
late-write faults. Planned scale changes should remain measured refusal
controls until they have their own successful proof. The current experiment
has no production rollback wrapper and does not cover those cases.

## Remaining risks and expected work

The geometric possibility at 10 pt is established for this manuscript in both
pinned browser engines. The measured-painted-gap construction resolves the observed Chromium 9 pt
strict sample failure for this input. Its behavior across changed fonts, scales
and other supported continuations still needs a bounded numerical contract. Generalizing the graph inspector,
handling a lower continuing branch, choosing public API activation, and adding
transactional/readback controls remain implementation work.

A bounded implementation and targeted-validation exchange, followed by a
separate whole-product acceptance exchange, is a reasonable next unit of work.
Allow another implementation iteration if the numerical clipping rule or
alternate continuation orientation cannot be proved conservatively. This work
does not replace the already scheduled acceptance of the current three-table
change and does not address an individual word that itself exceeds A5.

## Reproduction files

Use `summary.json` for the concise result, including the retained failures and
file hashes. The full raw observations are `initial/results.json`,
`initial/ink-boundary-and-clearance.json` and `side-port-results.json`.

`run_exploration.py` renders fresh inputs from the frozen public bundle and
runs `four-staggered.js`. The compiled probe is supplied so the source/record
helpers used by the experiment remain available. Its TypeScript source imports
from `/tmp/zugumi-er-20261210`; use that source checkout or adjust those paths
before recompiling. `analyze_ink.py` and `verify_ports.py` reopen the saved SVGs
for the independent checks. They use the pinned project browser environment.

The compact saved set includes losslessly compressed full JSON observations.
Decompress each `.json.gz` to its `.json` path before running an observer that
reads that file; `save-manifest.json` records both compressed and uncompressed
hashes. The opened PNGs do not require a local font installation.

The local environment setup was:

```sh
source /workspace/scratch/3d05207f6543/cycle2/toolchain/env.sh
```

Run the scripts from their containing directory. Preserve the current output
folders as historical evidence and choose fresh output folders for a new run.
Do not execute the browser experiments concurrently with a release acceptance
batch. The MIT notice is included as `LICENSE`.
