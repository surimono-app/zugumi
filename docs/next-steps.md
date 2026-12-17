# Continue from the recorded RC41 renderer

Use the [release notes](releases/rc41.md) for the changes visible on paper.
The [evidence index](../evidence/rc41/README.md) separates the frozen implementation,
the later records and the full raw archive. Start work on a clean branch from the
current accepted head. Verify the remote SHA and preserve local edits before
switching branches.

## Inspect the final drawing

Open the [A4 proof](../evidence/rc41/review-2/proof-A4.pdf) beside the
[A5 proof](../evidence/rc41/review-2/proof-A5.pdf). Pages 1–23 use Chromium
drawings and pages 24–46 use WebKit drawings.

- On pages 8–9 and 31–32 of A4, follow the lower relationship out of
  `PURCHASE`. Its circle sits outside the first turn. The same geometry is
  present in RC39. The stacked A5 fields now fit, but the last character in
  the `CUSTOMER` comment sits on its own line. Preserve the written identifier
  and the direction when improving either result.
- On A5 pages 25–26, the second Japanese line in each participant heading is
  close to its bottom border. Compare the space above and below the glyphs
  with pages 2–3. Keep the self-call names intact and the first message clear.
- Pages 21 and 44 show the four-table upper continuation at 10 pt. On A5
  pages 23 and 46 the lower branch retains its width diagnosis by design.
  Check that a change to the upper path leaves the refusal intact.

For the rest of the catalogue, start with these checks.

- **Sequence diagrams.** Can a reader distinguish the return arrow from the
  bottom rule of its containing frame? Check the painted marker and the dash
  pattern, then the next message and adjacent frames.
- **C4 diagrams.** Can a reader trace a caption to its relationship when the
  leader runs beside a dashed system boundary? Keep the attached endpoint,
  relationship geometry, headers and author positions stable.
- **State diagrams.** Do composite titles clear their top rule and divider?
  Does the connector show through a transition label? Check the exported ink
  in each browser. Measure the actual glyphs, including the font selected for
  Japanese text, before moving a title.
- **Gantt diagrams.** Open both [migration examples](releases/rc41.md) in
  the producing browser and a standalone SVG reader. Compare a copy with
  only the milestone rectangle removed. Check the diamond against the
  labeled date and task row. Include a tall drawing and test for a
  diamond on the wrong date as well as a missing one. Check whether the
  vertical grid crosses the task caption beside a bar.
- **Block diagrams.** An earlier `block-beta` output suggests that the
  inbound arrows from transformation and verification to storage turn back
  inside the cylinder. Compare the source directions with the final SVG
  and check where the arrow shafts emerge and how much remains visible.
  Repeat for A4 and A5 in Chromium and WebKit.

Treat each observation as a hypothesis. Capture a failing final SVG with its
source, paper, minimum type, fonts and browser. Compare the same area at the same
scale after a focused repair. Check fixed layout, explicit appearance settings,
authored breaks and styles, other scripts and nearby controls. If ownership or
measurement is uncertain, keep the original. Retain the failed example as a test.

Keep the [lower ER experiment](er-staggered-lower-continuation-experiment.md)
separate. Before promoting that policy, require a dedicated acceptance receipt
and an independent readback of its applied and refused cases, including saved
SVGs and the measured print constraints.

## Preserve the comparison history

The [RC41 procedure](rc41-acceptance.md) specifies the four shipping scripts,
three RC40 checkpoints and the RC39 baseline. The unchanged
`zugumi-immutable-assets-rc29-rc38-v1.zip` provides the ten older releases and
the pinned Noto fonts. The two RC40 comparisons in the catalogue use the
[recovered records](../evidence/rc40/acceptance-2/development-chromium.json)
and the corresponding [WebKit record](../evidence/rc40/acceptance-2/development-webkit.json).
Their measurements remain specific to their own renderer.
The [RC41 environment supplement](../evidence/rc41/supplement/environment.json)
records the eight Debian DejaVu TTF files used in both engines for the entire
fresh Linux run. With generic fallback, changing the fonts can change text
widths, wraps, pagination and raster output. The strict fingerprint measures
the Japanese Noto faces. Generic font selections in historical environments
are unknown.

For the next renderer, add the two RC41 catalogues as references alongside the
existing baselines. Keep inherited checks and add focused cases to cover each
new behavior. Freeze the candidate before starting a new run. Every resume must
preserve its plan, source, runtime, inputs, environment and saved evidence.
Recheck all source gates and review the resulting proof pages individually.
Publish measured limitations and current comparisons with the accepted source.

## Keep host checks separate

The [browser example](package.md) runs without the desktop application.
The [Surimono bridge](../integration/surimono/README.md) translates host units
and preserves manuscript edits. Keep its integration tests separate from the
standalone [WKWebView PDF procedure](../integration/macos/README.md) and from
the final check of a sheet printed with a named printer and driver.
