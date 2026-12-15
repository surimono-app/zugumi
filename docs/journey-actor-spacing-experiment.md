# Separate overlapping actor dots on auto-layout Journey cards

When two actors share one task, Mermaid draws their seven-pixel circles ten pixels apart. The circles overlap, and a person reading a small print can mistake the two marks for one. In the two-actor, native-shape case, separate the strokes by 1.5 SVG units while keeping the pair centered at the same position. Keep actor colors, labels, order, legend, task and score plot unchanged.

This is not a Journey redesign. Fixed layout, explicit/required padding, authored styling, single-actor and three-actor groups, unproven SVG/CSS geometry, out-of-range score-face collisions, and host-locked actor pairs retain the previous behavior. The canary score of 10 is intentionally outside the usual range because the native renderer accepts it and may put a score face near the title row.

## Targeted evidence to reproduce

Build the baseline and candidate distribution bundles independently and use the repository-pinned browser environments. Run:

```sh
bun test tests/journey-actor-spacing.test.ts
python tests/inspect_journey_actor_spacing.py --baseline-dist /path/to/base/dist --candidate-dist dist --output /path/to/artifacts
```

Review the same A4/A5 figures without scaling each panel individually. The paired verification checks fitted bounds, diagnostics, SVG structure, conventional and strict A5 proof output, and protected controls. The one intended change is positioned actor-circle centers. This is not system-wide or physical paper acceptance.
