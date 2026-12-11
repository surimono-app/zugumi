# Fit an upper four-table LR continuation

A complete four-table ER continuation can exceed A5 width even when its
identifier and requested type size fit on the page individually. The explicit
`erRankPolicy: "staggered-continuation"` option permits horizontal table ranges
to overlap while keeping each complete table in its own vertical band. It
preserves the authored LR center order, the original upper/lower branch order,
source-owned fields and keys, relationship captions, and cardinality paint.

The default `"separate"` policy and the existing three-table `"staggered"`
policy keep their previous behavior. Four-table support has its own request
value and adapter; it does not broaden the three-table topology guard.

```ts
const result = await Zugumi.renderDiagram({
  source,
  mermaid,
  engine: "print",
  paper: Zugumi.paperPreset("A5", 15, 1),
  paperFit: "auto",
  nativeOrientation: "preserve",
  erRankPolicy: "staggered-continuation",
  minFontSizePt: 10,
});
```

The caller must inspect `fits`, diagnostics and the saved SVG.
`nativeLayout.erRankPolicy` records the requested policy, and
`nativeLayout.erStaggeredApplied` reports whether the selected drawing used the
corresponding adapter. An explicit request may legitimately retain the preceding
drawing, including when the existing separate layout already fits.

## Bounded graph and placement

The adapter recognizes exactly four complete, comment-free entities and three
forward LR relationships. One hub has two children, and the originally upper
child continues to one terminal entity. The upper/lower classification uses
finite measured child rectangles before any reshaping or repositioning. Tied,
overlapping, ambiguous or lower-continuing branches are refused.

For the nominated `four-table-unbroken-control.mmd` fixture, ACCOUNT branches to
LEDGER and ARCHIVE, and LEDGER continues to REVIEW. The vertical order is REVIEW,
LEDGER, ACCOUNT, ARCHIVE. ACCOUNT's center remains left of both branch centers;
REVIEW's center remains right of both. Complete records retain every source
character, including the indivisible identifier.

Each relationship uses six written points and five orthogonal segments. It
leaves the source's right side, passes through an exterior corridor and an empty
band, and enters the target's left side. The caption remains attached to its
source relationship. The final checks reject table or relationship crossings,
foreign marker masking, caption interference, insufficient physical gutters,
and painted content outside the delivered viewBox.

## Coordinate and clipping contract

The four-table policy accepts only placement scale 1 and unit translations in
the measured table and relationship coordinate systems. Other scales remain
refusal controls until separately proved. This restriction concerns placement
scale, not the requested font size: the renderer may construct native text at
the requested physical floor before invoking the adapter.

SVG path endpoints are represented at single precision in the supported browser
engines. Their rounding can differ from a table's measured rectangle after a
translation. The adapter therefore does not compare clipping with a global
geometric tolerance or infer preservation from equal sample counts.

For each source-owned endpoint, it performs these checks:

1. Read the actual endpoint with `getPointAtLength` and the actual owning table
   rectangle. Verify that the endpoint agrees with `Math.fround` of its parsed
   local path coordinates plus the measured unit translation.
2. Record the actual side gap and the normalized vertical position inside its
   owning table. After reshaping and positioning, construct the new endpoint
   from the new measured rectangle and those original values.
3. Write the complete six-point route and measure both endpoints again. Require
   each observation to agree with `Math.fround` of the actual written local
   coordinates plus the same translation.
4. Compare the old and new continuous intersections between each marker part's
   conservative rectangle and its opaque owner rectangle, in marker-local
   coordinates. A clipping boundary may differ only by that particular new
   endpoint write's measured rounding distance on the corresponding axis,
   plus the bounded double-arithmetic allowance below.

For local coordinate `p`, translation `t`, and observed root coordinate `o`,
the required predicted endpoint is `q = Math.fround(p) + t`. The comparison
allowance for the double additions and subtractions is
`a = 16 * Number.EPSILON * max(1, |px|, |py|, |tx|, |ty|, |ox|, |oy|)`.
The observation must satisfy `|o - q| <= a`. The permitted clipping boundary
band on each axis is `|q - (p + t)| + a` for that endpoint. Either axis exceeding
`1 / 8192` SVG units rejects the candidate. That ceiling is a refusal threshold;
it is not an allowance applied to every diagram or endpoint.

This is a bounded numerical preservation contract. It does not claim exact
real-number identity of every ink point. Raw visible/masked sample sets, actual
endpoint measurements and continuous clipping boundaries are separate evidence.
An equal sample count alone cannot establish this contract, and a successful
sample comparison cannot erase a measured clipping difference. Endpoint-shift
controls outside the measured rounding band must still be refused.

The outer table must supply an opaque, visible rectangular mask through all its
ancestors. Marker definitions, references, source ownership and effective paint
remain unchanged. Relationship paths must have `fill: none`; otherwise changing
the path would also change its implicit filled polygon. Unsupported paint,
transforms, transparency and text stroke retain the previous drawing.

## Transaction and verification boundary

Every trial snapshots complete serialized content and all root attributes,
including namespaced attributes. A refusal or exception restores that snapshot.
Written geometry is recorded and compared after final measurements; immutable
source, ownership and paint are checked independently. A measurement that
changes a route, table, caption, marker or other retained content causes rollback.
Reapplying an already selected arrangement does not change it.

The runtime audits all six written route coordinates using the proved
single-precision representation and measures the actual endpoints. The focused
independent reader must reopen the final saved SVG, reconstruct all four
rectangles and all three routes, and check source records, physical text floors,
gutters, ownership, ports, paint and viewBox containment. The runtime's plan or
its boolean return value is not a substitute for that saved-output inspection.

Fixed fitting, explicit or required padding, source/style mismatches, lower
continuations, unsupported topology and unproved scales remain conservative
controls. An attempted layout that fails either physical page dimension restores
its input and retains the existing diagnostics. Targeted results do not establish
whole-product acceptance: the successor release plan and final A4/A5 proof
inspection are required before promoting the candidate to `main`.
