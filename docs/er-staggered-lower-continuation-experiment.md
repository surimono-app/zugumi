# Try a lower ER continuation only after measured width overflow

A long identifier can force a plain four-table LR ER diagram beyond A5 even
though every complete table can fit on its own. The existing
`staggered-continuation` policy recognizes only the originally upper child.
Keep that policy, the three-table opt-in and the default separate ranks
unchanged. The new `staggered-lower-continuation` print request is experimental;
it is not a general ER layout algorithm or a new default.

```ts
const result = await Zugumi.renderDiagram({
  source,
  mermaid,
  engine: "print",
  mode: "proof",
  paper: Zugumi.paperPreset("A5", 15, 1),
  paperFit: "auto",
  nativeOrientation: "preserve",
  erRankPolicy: "staggered-lower-continuation",
  minFontSizePt: 10,
});
```

Check the result's diagnostics and fit status. The opt-in does not guarantee
that the adapter was applied. The selected layout can report
`nativeLayout.erStaggeredApplied`; in the saved SVG the four applied nodes
carry `data-zg-er-staggered-continuation="lower"`.

## What is preserved

First measure the three ordinary whole-SVG candidates: standard, compact and
wrapped. All three must have the same nonempty measured text key, retain the
requested body size, and have no outside, overlapping or overfull labels or
output diagnostics. Each must exceed the usable width even when scaled as far
as the body size floor permits. The wrapped candidate's four-table allocator
must independently report a width shortfall for the same source. A generic
renderer, measurement, or font failure is not a reason to change the layout.

Only retry normalization of the same wrapped Mermaid drawing. The retry must
have exactly four complete, comment-free entities and three forward
relationships, with the initially lower child continuing to a terminal entity.
Place the original upper child, hub, original lower child and terminal edge
target into four disjoint bands, in that order. Keep authored LR ranks, port
ownership, source records, captions, typography and cardinality paint. Do not
reflect the actual SVG, glyphs or marker paint. The lower unit test uses
reflection of abstract bands and port offsets only as a cross-check.

Apply the retry only if both physical paper dimensions, placement scale 1,
typing floor and the pre-existing candidate and clip guards pass. If the
normal result already fits, or if any required evidence is missing, keep
it. Fixed fit, explicit or required padding, non-unit placement scale,
authored direction changes and different topologies remain outside this
experiment. The same goes for unproved arrow or caption geometry.

## Focused evidence, not release acceptance

With `lower-continuation-control.mmd` and 15 mm margins:

| Fixture | Chromium | WebKitGTK |
| --- | --- | --- |
| A4, 10 pt | Same ordinary SVG (generated IDs excepted); identical image | Same ordinary SVG (generated IDs excepted); identical image |
| A5, 10 pt | Overflow in control; 321.85 × 457.88 pt after | Overflow in control; 320.92 × 458.02 pt after |
| A5, 9 or 12 pt | Overflow remains | Overflow remains |
| A5, 8 pt (additional observation) | Overflow remains | Fits in this experiment only |

The A5/10 result is against approximately 334.49 × 510.24 pt of available page
area. The nominal body floor is 10.00005 pt, with reopened text measured near
9.99977 pt within the existing 0.01 pt measurement tolerance. Minimum measured
cell and title clearances exceed 2.59 pt. The column order is not chosen freely;
the hub is still to the left, and the terminal still to the right.

The focused smoke below requires the pinned comparator bundle built at
`d1146840307fc15fc9a0517035aaefc9636d53ea`. It pins the two entry-point hashes
and source fixture, reopens saved SVG, reads actual table and route geometry,
and then checks the same cases in strict proof mode without `allowOverflow`.
The identified 9 pt refusals are intentional controls for this candidate,
not evidence that 9 pt can never be supported.

```sh
bun run build
bun run typecheck
bun test tests/native-er-lower-continuation.test.ts tests/native-er-staggered-continuation.test.ts tests/er-rank-policy-request.test.ts
for engine in chromium webkit; do
  python3 tests/inspect_er_lower_continuation.py --browser "$engine" \
    --baseline-dist "$BASELINE_DIST" --output "$FRESH_OUTPUT/lower-$engine"
done
```

Do not change or regenerate the historical upper-only RC41 evidence to count
this experiment. Before promotion, add a distinct receipt format and require
its independent readback in the next applicable release plan; rerun the
existing upper gates unchanged. Cover pinned macOS WKWebView, Surimono host
integration and physical PDF/print checks separately. The Surimono bridge
and runtime options remain unchanged unless a caller explicitly opts in.
No paper print, integration, full-corpus validity or performance result is
implied by this experiment.
