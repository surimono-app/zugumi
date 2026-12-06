# Preserve authored C4 captions while comparing native spacing

Some C4 container diagrams place a relationship caption over a node even though
the author explicitly set that caption's offset. Moving the caption would
discard that instruction. The automatic print layout now compares one additional
native drawing with more room between nodes. It keeps the supplied offset and
accepts the alternative only when the final drawing preserves the source,
improves the measured geometry, and fits without reducing the preceding text
size or falling below the requested physical floor.

The bounded improvement addresses two existing manuscripts:

| Manuscript | Automatic result at the default scale |
| --- | --- |
| `fixtures/paper-cases/c4-author-position.mmd` | A4 and A5 compare one column and a 42 px native shape margin. The author-supplied offsets remain unchanged. |
| `fixtures/c4-refinement-cases/c4-one-authored-caption.mmd` | A4 compares a 60 px native shape margin while retaining the explicit two-column layout. A5 keeps the preceding result and its geometry warning because the alternative would not fit at the retained text size. |

Fixed layout, explicit host padding, and an already clean drawing do not enter
this comparison. The existing safe authored-caption and colour-with-auto-caption
manuscripts remain unchanged. The original candidate stays available throughout
the optional trial, including render errors, incomplete audits and cancellation.

## Supported source and native drawing

The source planner accepts a deliberately small subset of `C4Container`:

- Two `Container` or `ContainerDb` nodes and one plain `Rel`, with no explicit
  row setting; or four such nodes inside one `System_Boundary`, three unique
  plain relationships, and the explicit settings `c4ShapeInRow="2"` and
  `c4BoundaryInRow="1"`.
- Exactly one `UpdateRelStyle` specifying both numeric `offsetX` and `offsetY`,
  each within 128 native units of zero. The named ordered relationship must
  exist. No colour or additional style option is accepted by this planner.
- Unique node aliases and visible names; plain quoted names, technologies,
  descriptions and captions without escapes, markup or entities. Comments are
  parsed as comments even when their contents resemble calls or braces.
- At most 8,192 source characters. Additional calls, nested boundaries, repeated
  or reversed relationship pairs, ambiguous visible captions, unsupported node
  types and incomplete grouping leave the existing behavior in place.

For the two-node case, the display copy appends one native
`UpdateLayoutConfig` statement. No existing statement is rewritten. The grouped
case passes the original text to Mermaid unchanged. In both cases the public
result returns the byte-identical original source.

The SVG audit binds native node aliases before ID namespacing, then verifies
visible node names, types, descriptions, boundary membership, ordered rows,
relationship labels, technology captions, endpoint ownership and arrowheads.
It accepts the known rectangle or cylinder outlines and the native 12 by 12
triangle marker. Marker transforms, a marker `viewBox`, unknown marker shapes
and unresolved endpoint geometry decline the trial. The audit compares marker
paint as well as its geometric settings.

## Keep the authored anchor through the final SVG

The locked caption is measured before optional C4 caption processing. Its
coordinates relative to the native relationship midpoint, text runs, positioning
attributes, typography and paint form a snapshot. The final connected SVG is
measured again after normalization. The candidate is valid only if the locked
snapshot, ordered node geometry, relationship endpoints and visible source
signature still match. Metadata alone does not establish preservation.

Automatic captions may use the existing C4 clearance and leader logic, but the
locked caption must retain the native position produced from the unchanged
offset. A change to its anchor or style rejects the whole alternative and leaves
the preceding candidate selected. The comparison itself does not move SVG
elements or rewrite labels.

The paper check uses natural dimensions at the host's `plannedScale`. Both axes
must fit without an extra uniform reduction. The candidate's smallest physical
text must be no smaller than the preceding candidate and must meet the public
`minFontSizePt` value, whose default is 8 pt. The value is retained through the
request snapshot; custom values follow the existing public validation contract.
This conservative candidate check applies the requested floor to all measured
text in the alternative. A drawing outside that bound keeps its preceding
candidate and diagnostics.

In particular, a reduced host scale can make an existing drawing fall below its
body floor. Removing a caption contact must not make that physical limitation
disappear from the result. The focused regression checks that view mode retains
the original warning and strict proof mode returns the source with the
below-minimum diagnostic. A separate 7 pt control checks that a supported custom
floor reaches the candidate selector instead of silently using 8 pt.

## Verification

The focused command requires the immutable RC33 distribution, the current built
distribution and a new output directory. It refuses an existing path, including
a dangling symlink.

```sh
bun test tests/c4-authored-captions.test.ts
python tests/inspect_c4_authored_captions.py \
  --browser chromium \
  --previous-dist /path/to/rc33/dist \
  --dist dist \
  --output /path/to/new/chromium-evidence
python tests/inspect_c4_authored_captions.py \
  --browser webkit \
  --previous-dist /path/to/rc33/dist \
  --dist dist \
  --output /path/to/new/webkit-evidence
```

Each engine compares both manuscripts on A4 and A5, then the A5 variants at
planned scales 0.75 and 1.25. It saves and reopens the final SVG separately from
the native provider output. Raw native coordinates are compared at the recorded
uniform layout scale when checking a prior RC33 result. New selected candidates
must require no such reduction. The final SVG's physical dimensions already
include `plannedScale`, so the screen-matrix text measurement does not multiply
that scale a second time.

Protected controls cover fixed layout, explicit host padding and the previously
clean authored examples. Fault controls cover rendering failure, post-render
failure, an unknown marker and a late change to the locked anchor. Direct final
SVG controls cover caption coordinates, text and paint; node ownership and rows;
relationship counts and arrow direction; and marker shape, transform and paint.
A delayed candidate is cancelled while another request is queued to check that
the shared Mermaid transaction still restores site configuration before the next
request starts.

The receipt records source and distribution hashes before and after execution,
the pinned RC33 core hash, browser identity, final physical text, source-bound
rows and relations, locked native anchors and styles, selected trials, saved
artifact hashes, page errors and attempted external requests. It also states
that these browser checks do not constitute macOS WKWebView or physical-printer
acceptance.

This work does not resolve every authored C4 overlap. The default-scale A5
one-authored-caption warning remains an explicit limit. Other node families,
more complex boundaries, multiple authored caption styles, custom row settings
and unsupported marker geometry continue through the preceding layout path.
