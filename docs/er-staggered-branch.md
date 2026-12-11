# Fit a long LR branch with an explicit staggered policy

This option remains restricted to three tables. The separate
[`staggered-continuation` policy](er-staggered-continuation.md) handles a bounded
upper four-table continuation without changing this option's topology guard.

A three-table ER branch can exceed A5 because its long, indivisible identifier
and its two horizontal ranks cannot share enough width. The optional
`erRankPolicy: "staggered"` policy places the complete tables in separate
vertical bands while preserving the LR order of their centers. Its connection
lines use measured space around the tables. Text, records, keys, captions and
cardinality markers retain their source ownership.

This policy is explicit because overlapping horizontal table ranges have a
different visual meaning from the default nonoverlapping rank layout. The
default remains `"separate"`. A caller must request the print engine,
`paperFit: "auto"`, and `nativeOrientation: "preserve"` to use the new fallback.

```ts
const result = await Zugumi.renderDiagram({
  source,
  mermaid,
  engine: "print",
  paper: Zugumi.paperPreset("A5", 15, 1),
  paperFit: "auto",
  nativeOrientation: "preserve",
  erRankPolicy: "staggered",
  minFontSizePt: 10,
});
```

Keep the host's normal font setup and inspect `fits`, diagnostics and the saved
SVG. `nativeLayout.erRankPolicy` identifies an explicitly requested policy;
`nativeLayout.erStaggeredApplied` says whether the selected candidate actually
used it. A request can legitimately retain its preceding drawing and report
`false`, including when that preceding drawing already fits.

## Supported behavior

The bounded adapter recognizes a plain LR star: one table has exactly two
outgoing relationships to two leaves. It requires three complete, source-matched
tables without descriptive comments, supported horizontal endpoint geometry,
known markers, opaque table fills and measurable text without extra text stroke.
It is considered after the existing branch allocation has refused, within the
wrapped candidate.

The hub occupies the middle vertical band. The upper and lower leaves remain
to its right by center position. Each route leaves the hub's existing right
side, turns outside the table, passes through a clear band, and reaches the
leaf's existing left side. Endpoints retain their table-relative vertical
positions, original gap and complete cardinality markers. Neither table
records nor relationship captions change order or content.

The adapter first tries its ordinary exterior allowance and straight marker
legs. It may then try a bounded tighter allowance if the painted diagram still
retains at least 2 pt outside the rules and at the marker's following turn. Cell
padding is measured separately and must retain at least 2 pt inside the painted
table rules. The final viewBox must contain table rules, text, routes, captions
and complete measured marker paint at the actual host scale.

Every accepted arrangement must fit both paper dimensions. The adapter does not
reduce a requested font floor, abbreviate an identifier, replace a relationship
marker, or change the source's LR direction. The existing opaque-table clipping
of a marker at its own endpoint is preserved exactly; new overlaps with another
table, marker, caption or route are rejected.

## Requests that retain their preceding layout

Fixed fitting and explicit padding are protected. Four-table continuations,
reverse-directed branches, comments, unknown source forms, unsupported marker
paint or transforms, and any failed source/geometry check do not use the new
fallback. An attempted arrangement that exceeds height or width also restores
its input. Existing diagnostics remain visible.

`"staggered"` with automatic direction comparison is rejected as
`request.invalid` at `erRankPolicy`: the caller must choose which direction
policy it wants. A non-ER diagram or a non-print engine reports
`er-rank-policy-unsupported`. An invalid policy value is rejected before a
provider is invoked. An explicit `"separate"` retains the default policy.

## Verification boundary

The focused family compares representative results with accepted RC39 and also
renders the current default policy for the same request. The latter comparison
isolates fixed and explicit-setting controls from unrelated improvements since
RC39. Both browser engines save and reopen the final SVGs; the independent
reader verifies source fields, font floors, physical gutters, painted extent,
route geometry, source-owned markers and selected-candidate metadata.

Direct controls inject failures during content reshaping, geometry writes and
final measurements, then verify complete restoration. A refusal must leave the complete original
SVG and root attributes unchanged, including namespaced attributes. Repetition
must be stable. The full catalogue, proof PDFs, `main` merge and shared Site
publication remain exchange-2 acceptance work.
