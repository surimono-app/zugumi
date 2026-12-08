# Next candidate: denser ER comments at planned scale 0.8

A three-table ER drawing fits A5 with intact identifiers and cell padding, but
`PAYMENT_ATTEMPT` uses eight comment lines and makes the selected drawing about
336 pt tall. This experiment shows a feasible horizontal allocation that reduces
that comment to five lines. It does **not** shorten the drawing, change the
shipped RC39 renderer, or add an accepted RC39 stage.

## Exact input and result

Both browser inputs come from the completed `er-horizontal-clearance` stage in
`evidence/rc39/acceptance-2/`, using the final RC39 core
`9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2`.
The request is `paper: A5`, `fit: auto`, `orientation: auto`, and
`plannedScale: 0.8`, with the included `manuscript.mmd`. The primary case ID is
`unbroken-auto-A5-auto-option-23`. The selected candidate remains `er-readable`
in TB orientation in the saved public-API results.

| Measured quantity | Chromium | WebKit |
| --- | ---: | ---: |
| Accepted and experimental outer width | 334.4882 pt | 334.4882 pt |
| Accepted and experimental outer height | 335.9067 pt | 336.9577 pt |
| PAYMENT_ATTEMPT comment lines | 8 → 5 | 8 → 5 |
| CUSTOMER comment lines | 3 → 3 | 3 → 4 |
| Sibling gap | 14.5444 → 9 pt | 13.4713 → 9 pt |
| Width donated by CUSTOMER | 3 pt | 3 pt |
| Width added to PAYMENT_ATTEMPT, including gap | 8.5444 pt | 7.4713 pt |
| Final minimum horizontal cell clearance | 1.6784 pt | 2.2487 pt |
| Final minimum vertical cell clearance | 2.0100 pt | 2.0483 pt |
| Unchanged minimum table text | 8.3910 pt | 8.4196 pt |
| Unchanged relationship label text | 7.8316 pt | 7.8583 pt |

The immutable RC38 `before.svg`, accepted RC39 `after.svg`, and experimental
`candidate.svg` are included for each engine. Primary receipt and SVG hashes,
complete measurements, and the pinned browser/font environment are in
`measurement.json` and `width-only-prototype.json`.

## Why the current layout is tall

The unbroken `paymentattemptidentifier` occupies about 102 pt. Padding then leaves
only enough width for two Japanese characters per line in its 15-character
comment. In the current planner, gap borrowing is attempted when a table has no
valid padded plan. Among equally tall valid plans, the smaller expansion remains
selected. The planner can widen a table into an unused gap but cannot contract
its sibling.

The unused gap alone is insufficient to admit a three-character comment line
while retaining a 9 pt gap. A 0.25 pt donation sweep found the first five-line
plan at an additional 2.5 pt donated by CUSTOMER in Chromium and 3 pt in WebKit.
The common 3 pt candidate therefore reduces the target comment in both engines.
WebKit's CUSTOMER comment gains a fourth line; that tradeoff must be an explicit
part of the next candidate's selection policy.

The current padding pass applies the largest required vertical expansion to
all tables and relationship geometry. The eight-line cell therefore increases
the height of otherwise shorter tables and the spaces between ranks. The new
width plan's minimum PAYMENT_ATTEMPT table height is about 79.26 / 79.54 pt, but
this experiment intentionally keeps the already accepted outer table heights
and global height. Those minimum plan heights are not produced compact drawings.

## What was verified

The independent prototype changes table widths and cell layout in a copy of the
saved SVG. It preserves the outer SVG attributes, all serialized relationship
paths, marker definitions and relationship caption elements. Whole cell text,
record association and paint are retained, including the unbroken identifier.
Table text sizes remain unchanged; measured cell clearance remains above 1.5 pt.
The proposed expansion strip has no measured route, marker or caption contact
under the existing bounded ink checker. Existing relationship-caption findings
are retained; this is not a claim that every possible contact is absent.

Each experimental SVG was reopened and its cell-padding measurements matched
those made before saving. This is a geometry and saved-byte check, not a visual
review, PDF proof, macOS WKWebView run, physical printing check, or accepted full
alternative renderer.

## Font-floor interpretation

The 7.83 / 7.86 pt relationship labels are permitted by the existing role-specific
contract. They are not a rounding exception or an 8 pt body-floor failure.
`docs/api.md` and `docs/layout-recipes.md` define `minFontSizePt` as the automatic
body and heading floor. `src/theme/presets.ts` defines the default relationship
minimum as `minimums.edgePt: 7.5`. `src/native-print.ts` uses that minimum for
`role === "edge"` and excludes edge labels from its final body-floor check.
The measured relationship labels exceed 7.5 pt; table text exceeds 8 pt.
`font-contract.json` binds the reviewed source/documents and exact observations.
These scale-0.8 measurements are separate from RC39's standard-scale proof pages.

## Next implementation boundary

1. Add an explicit regression for this public API request before changing the
   renderer. Preserve fixed layout, authored padding, source text, unbroken
   identifiers, outer width, body/heading and relationship minima, marker paint,
   endpoint ownership and measured table spacing.
2. Consider a joint width plan for the two known sibling tables. Compare the
   maximum required row height and donor wrapping, while keeping both outside
   edges and a measured 9 pt inner gap. Reject unknown transforms, routes,
   source mismatches, occupied strips or incomplete measurements.
3. Apply a selected joint plan to the original candidate before the existing
   global vertical expansion. Recompute table and relationship geometry from
   that original state. This experiment's padded SVG is not a safe starting
   point for an additional blanket vertical shrink.
4. Measure the final public-API SVG in both pinned browsers, reopen saved
   outputs, and inspect A4/A5 proofs. Report the actual new height and donor
   wrapping only after those results exist.

## Files and replay

`measure.py` is the original 25-width-per-engine probe producer, with the source
workspace and primary record paths retained for traceability. `density-plan.ts`
is an experimental copy of the production cell planner plus the measurement
adapter; its absolute imports identify that original source workspace. The
bundled `density-plan.js` is included to replay the width-only candidate without
a build. `LICENSE` retains the original code's MIT notice.

With the RC39 continuation source, pinned browsers and fonts available, replay
the saved inputs into a new directory:

```sh
python apply_width_candidate.py --source /path/to/rc39-source --output /path/to/fresh-replay
```

This replay uses the included manuscript, saved RC39 SVGs and experimental
bundle. It requires the source checkout's Python browser-test dependencies.
Verify `SHA256SUMS.txt` after extraction. `MANIFEST.json` describes the scope and
binds all payload files. Earlier experiments using a preliminary WebKit core
are retained separately and are not inputs to this evidence set.
