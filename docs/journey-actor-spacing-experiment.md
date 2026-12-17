# Separate overlapping actor dots on auto-layout Journey cards

## Original two-actor change (PR #3)

When two actors share one task, Mermaid draws their seven-pixel circles ten pixels apart. The circles overlap, and a person reading a small print can mistake the two marks for one. In the two-actor, native-shape case, separate the strokes by 1.5 SVG units while keeping the pair centered at the same position. Keep actor colors, labels, order, legend, task and score plot unchanged.

This is not a Journey redesign. Fixed layout, explicit/required padding, authored styling, single-actor and three-actor groups, unproven SVG/CSS geometry, out-of-range score-face collisions, and host-locked actor pairs retain the previous behavior. The canary score of 10 is intentionally outside the usual range because the native renderer accepts it and may put a score face near the title row.

### Historical pair comparison

This comparison is specific to the original pre-pair and pair-only bundles. Its three-actor control intentionally predates the separate change below. Build those two distribution bundles independently and use the repository-pinned browser environments. Run:

```sh
bun test tests/journey-actor-spacing.test.ts
python tests/inspect_journey_actor_spacing.py --baseline-dist /path/to/base/dist --candidate-dist dist --output /path/to/artifacts
```

Review the same A4/A5 figures without scaling each panel individually. The paired verification checks fitted bounds, diagnostics, SVG structure, conventional and strict A5 proof output, and protected controls. The one intended change is positioned actor-circle centers. This is not system-wide or physical paper acceptance.

## Three-actor tasks on stock A4 and A5 paper

The same overlap hides part of the middle dot on a three-actor task. On a
stock auto-fit print layout, the proposed centers are 9.5, 26 and 42.5 SVG
units from the card's left edge. That leaves 2 units of inset and 1.5 units
between the outer strokes. The row may move only if all three dots, the card,
and its covered vertical line match the expected native drawing. Check the
full swept region against other visible ink, including wrapped captions.
Skip fixed layouts, custom paper, explicit appearance or font limits, vertical
pagination and unknown geometry. The earlier pair pass is unchanged.

Test a row in the connected SVG with the paper already inserted. If changing
its centers changes a presentation property destined for the standalone SVG
or invalidates a geometry check, restore that row only. This includes selectors
that depend on both the proposed centers and the paper. No source, score line,
caption, legend, marker order or color is changed.

In the [pinned offline environment](development.md), run:

```sh
bun test tests/journey-actor-{spacing,triple}.test.ts
bun run build
python tests/inspect_journey_actor_triple_frozen_paint.py
```

### Wrapped-caption clearance

A narrow stock card can have a generated three-line caption whose first line
enters the marker band. Moving the circles further right does not clear that
line. Try at most six SVG units of downward motion for the complete caption,
without changing its text, size, breaks, x positions or any other row. Require
the measured text boxes to retain their cell inset and clear the markers.
Reject decorated or stroked captions and test the caption's full sweep
against other painted shapes, including a margin for measurement rounding.

This is one transaction: combined movement of the caption and the three
markers either passes the same final-context CSS audit or rolls back together.
If the proof is unavailable, keep the original caption and marker positions.
The fallback is geometry-driven rather than browser-specific.

The live test turns two shared tasks in the on-call handoff fixture into trios
and checks A4, strict A5 proof output and both rollback paths. On pinned WPE
WebKit, the second caption (次の操作に合意) moves down by 5.75 SVG units
to clear its newly separated markers. It needs no movement in the pinned
Chromium drawing. A paper-dependent CSS selector that reacts to the trial
changes the apparent ink, so the whole row returns to its previous drawing;
the first task still improves. This is not physical-print acceptance.
