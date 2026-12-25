# Surimono page placement and complete-diagram export

`dist/surimono-bridge.js` applies Zugumi to one `.mermaid-block > .mermaid-source` produced from Markdown or Org. It places the SVG in Surimono's print coordinate system and returns the complete original drawing for export at the same physical size in an ordinary SVG viewer. The host chooses the output destination.

The integration tests use the real pagination code and diagram index from Surimono commit `0cddd0c8be6eb8341fee6afac1696686b8a63d37`. The pinned host sources do not need modification for these tests. Integrating the bridge into the Swift application still requires host code to select a rendering engine and call this contract. Linux browser results described here do not establish acceptance of the actual macOS application or a physical printer.

A manuscript can set its lane count and reading order immediately after the Mermaid declaration, for example `%% zugumi: lanes=4 style=return`. Explicit fields in the host's `request` take precedence. Page dimensions and placement scale come from the host's measurements. See [manuscript options](../../docs/api.md#manuscript-options).

The bridge subtracts the block's vertical margins, padding, borders, and the pinned paginator's 2 CSS px allowance from the available body height. This prevents the paginator's additional scaling from reducing text or rules below their requested minimum when a drawing fills the body. The final placement measurement also accounts for a preceding heading and the final CSS.

To try fixed-page artwork without modifying the application, the full-history handoff contains `evidence/rc7/folded-manuscripts.zip`, with placed SVGs and A4/A5 Markdown manuscripts. Its archived `.docs/batch-export.md` describes generating other manuscripts. That workflow inserts a drawing prepared for a selected page; the bridge below instead uses each document's actual print area. Historical evidence and design files are omitted from the lean public source checkout.

## Call sequence

1. Load the existing official Mermaid bundle, `zugumi.js`, and `surimono-bridge.js` in the same `WKContentWorld.world(name: "surimono")` that Surimono uses to prepare printing. Also load `beautiful-1.1.3.js` when selecting the Beautiful engine. Initialize `surimonoRenderedDiagrams` as usual when using the export index.
2. Call `renderBlock` for each selected flowchart or development diagram. Pass the full page body's width and height after margins in print CSS px, and the intended scale in `plannedScale`. Unsupported input, cancellation, or a font mismatch retains the original source and reports the reason. A block assigned to Zugumi must not subsequently pass through ordinary Mermaid rendering: that would re-render an input rejected by proof mode with another engine. The host's engine selection must assign each block once.
3. Switch to print media and call `DiagramScript.fitPages` once for the complete document. A proof candidate that exceeds only the page height has `result.fits === false` and a `paper.overflow` diagnostic. Width, glyph coverage, appearance, minimum text, and minimum rules remain required at this stage.
4. Call `finishPlacement` for each successful candidate. Proof mode accepts it only if the actual SVG transformation keeps text and rules above their minima and within the page. Missing bands or unmeasurable placement are rejected in view mode as well. A rejected drawing is removed from the export index and restored to source text. The host can display the returned diagnostics before printing.
   A stale result can include `stalePlacementReconciled: true`: the bridge has already reconciled its own stale bands and retained externally edited content. Do not replace the block a second time. The marker is produced only for the completed cleanup, not for missing, foreign, repeated, or SVG-mismatched attempts. The diagnostic alone does not certify cleanup.

5. `DiagramGeometry.anchors` maps every page band to the same complete original drawing. Saving from any band must return the entire SVG. PDF generation and the actual PDFKit save interaction require macOS acceptance.

```js
// Run in the shared preparation world after the host chooses paper and engine.
const attempt = await ZugumiSurimono.renderBlock(preElement, {
  widthPx: printedColumnWidth,
  heightPx: printedColumnHeight,
  plannedScale: 1,
  request: { engine: "print", mode: "proof", mermaid: globalThis.mermaid },
});
if (attempt.ok) pendingDiagrams.push(attempt);
else recordDiagnostics(attempt.source, attempt.diagnostics);

// Call after document-wide fitPages, before constructing the index or PDF.
for (const drawing of pendingDiagrams) {
  const final = ZugumiSurimono.finishPlacement(drawing);
  if (!final.ok || final.diagnostics.length) {
    recordDiagnostics(final.source, final.diagnostics);
  }
}
```

The host supplies `pendingDiagrams` and `recordDiagnostics`. This example retains each initial rendering result in the same content world. Inside lists or quotations, measure the block after applying the print width and subtract its horizontal padding before wrapping Japanese text. When returning data to native code, select the required numbers, diagnostics, and source instead of serializing the live SVG node. The generated types are in `dist/types/surimono-bridge.d.ts`.

## Folding within the page

The host can set `request.paperFold` per drawing to make a long flowchart readable on one page. It uses the same print-oriented layout as the comparison workbench. The available body area reflects page size, the narrower column inside a list or quotation, and the planned scale.

| Value | Placement behavior |
| --- | --- |
| `"off"` (default) | Keep ordinary layout. Existing proof and pagination rules handle width or height overflow. |
| `"auto"` | Measure body width, height, and text wrapping, then choose a row or column count when needed. Combine with `paperFoldStyle: "auto"` to compare reading orders. Closed branches and cyclic regions with one external entry and one external exit stay together. |
| `"linear"` | Fold an overflowing straight sequence into adjacent columns for a vertical flow, or subsequent rows for a horizontal flow. |
| `"branches"` | Also handle branches that merge again, keeping the region from the split to its merge together. |

```js
const attempt = await ZugumiSurimono.renderBlock(preElement, {
  widthPx: printedColumnWidth,
  heightPx: printedColumnHeight,
  request: { engine: "print", mode: "proof", mermaid, paperFold: "auto", paperFoldStyle: "auto" },
});
if (attempt.ok) {
  const fold = attempt.result.layout?.fold;
  if (fold) {
    // axis is "rows" or "columns"; lanes is the row or column count.
    showFoldSummary(fold.axis, fold.lanes, fold.style, fold.branchBlocks, fold.cycleBlocks);
  }
  pendingDiagrams.push(attempt);
}
```

`request.paperFold` overrides the manuscript. Use `defaultPaperFold: "auto"` instead when folding is only the host's initial choice: `fold=off`, `lanes=2` and other authored hints, including those of a matching text-area rule, then stay in force.

`showFoldSummary` is an example host display function. Read the accepted order from `fold.style`. `"snake"` reverses direction in the adjacent row or column; `"return"` reads every row or column in the same direction. A horizontal manuscript returns to the start of the next row, and a vertical manuscript to the start of the next column. Authored `BT` and `RL` directions remain respected.

To request exactly three return-style lanes, use `paperFold: "branches", paperFoldLanes: 3, paperFoldStyle: "return"`. The renderer considers this count even if ordinary layout already fits. If page dimensions, enclosing frames, cycle entry/exit, or routing prevent that count, it returns the original layout with a `paper-fold-unavailable` reason. Proof overflow diagnostics are reported separately.

When the reading order is omitted, folding returns to the start of the next lane. Use `paperFoldStyle: "snake"` for alternating directions or `"auto"` to compare both. `paperFoldWhen: "elongated"` also considers narrow, elongated diagrams that already fit. Both automatic folding and explicit `branches` can keep a revision/review cycle with one entry and one exit in a single lane. Sequential enclosing frames on the same axis are also considered while preserving frame membership and inter-stage connections.

`paperFit: "auto"` (the default) considers label wrapping and text size to fit the page. `"fixed"` keeps the theme's text sizes. `minFontSizePt` sets the permitted lower bound for automatically adjusted node labels and headings from 7 to 12 pt. Inspect the actual median node size and smallest text through `layout.printFit.bodyPt` and `layout.printFit.smallestTextPt` in a print-engine result.

Folding and pagination are separate decisions. Even a candidate that fits one page must pass through `fitPages` and `finishPlacement`. A proof candidate exceeding only the page height can still be placed in bands by the host. Selecting `paperFold` does not itself decide final PDF acceptance or the number of bands.

The pinned `WebPaginator.prepareDOM` checks Mermaid targets, runs `prepareMermaid`, and then calls `DiagramScript.fitPages`. After choosing an engine, the host must assign print-engine blocks to `renderBlock` without rendering them twice. Blocks assigned to ordinary Mermaid can continue to use that engine, the pinned paginator, and the export index.

Historical comparison of the supplied `surimono-master-20261203-012720.zip` confirmed that five relevant pagination, export-index, body-CSS, and page-CSS files match the pinned revision. The original comparison is `evidence/rc7/host-snapshot.json` in the full-history handoff. Exposing these choices in the Surimono application's settings still requires the host to pass its settings into this request.

## Qualify a new bundled version

Standalone browser acceptance and Surimono compatibility are separate gates.
A Surimono build can use the same Mermaid release and bridge entry points and
still render a different result in its isolated macOS WebKit content world.
Before proposing a bundle update:

1. Build the candidate from a frozen commit. Compare the host and candidate
   Mermaid bundle bytes, build the core and bridge as a matched pair, and apply
   only the host's documented compatibility patches. Record the candidate commit,
   build hashes, and host version or revision alongside the results.
2. In an isolated host checkout, run the same host tests before and after
   substituting the core and bridge. Keep the document, paper options, OS, and
   other bundled binaries the same. The installed app and its settings should
   not move as part of the comparison.
3. Exercise the actual HTML exporter and PDF rendering path. Check A4/A5
   dimensions where the host supports them, marker references, one complete
   export from every split band, intended fallback diagnostics, and rejected
   input preservation. Do not treat a zero exit status or an SVG from the
   fallback engine as proof that the candidate rendered.
4. Repeat runtime-sensitive cases on the supported macOS versions before
   promoting the host update. Record any OS, PDF, or printer result that was
   not exercised. Linux Chromium/WebKit coverage complements this check but
   does not replace WKWebView or a physical proof.

`erRankPolicy: "staggered-continuation"` is an explicit request field. Replacing
the bundles alone does not turn the policy on in a host that supplies no
`erRankPolicy`. If the host later exposes it, qualify the opt-in path separately:
check an upper-continuation drawing on both paper sizes and verify the default,
fixed settings, and lower-continuation refusal remain unchanged.

## Physical dimensions and scaling

Ordinary CSS uses 1 pt = 96/72 px; Surimono's print coordinates use 1 pt = 1.25 px. A drawing intended to measure 100 pt therefore occupies 125 px in Surimono's body, or approximately 133.33 px under ordinary SVG/CSS conversion. The bridge preserves drawing coordinates and glyphs and converts only the outer page-placement dimensions. Every split band uses the same coordinate system.

The pinned host normally scales a drawing onto one page when the required scale is at least 70% of its original width. If that scale makes text or rules smaller than the allowed minimum, proof mode restores the original source and returns `paper.below-minimum`. View mode returns the scaled presentation with diagnostics. The same dimension checks apply when no safe cut can be found, when the 40-band limit is exceeded, or when the document's cloned-element budget is exceeded.

Use the [macOS acceptance procedure](../macos/README.md) and [development verification guide](../../docs/development.md) for the final PDF and printer checks. The archived physical-size procedure remains in `.docs/verification.md` in the full-history handoff.

### Keep endpoint markers together at page boundaries

When a tall drawing is split across pages at its original size, each arrowhead, circle, or cross must remain entirely on one page. A connection can still break along an ordinary segment. In the historical A5 example with 48 vertical stages, the first page ends with "校正11"; the arrowhead entering "第12工程の確認" is printed on the second page.

For overflowing SVGs, the bridge derives protected cut intervals from actual endpoints, marker sizes and reference points, stroke widths, and transformations. The calculation works in every direction. It adds invisible rectangles only to the print-preparation DOM; those rectangles are excluded from the original drawing recovered through the export index. Historical checks covered the print, Mermaid, and Beautiful engines and lines with markers at both ends. The full-history handoff preserves `evidence/rc9/host-font/page-marker-comparison.png` and `evidence/rc9/host-font/surimono-font-a5.pdf`.

## Verification material and provenance

The following evidence paths refer to the full-history handoff, not files included in the lean source checkout. They describe their original runs. Reusing a historical figure does not mean that the current renderer or actual macOS application has rerun that acceptance.

| Archived material | What it records |
| --- | --- |
| `evidence/rc7/surimono-folded-a5.pdf` and `surimono-folded-pdf.json` | One page per folded horizontal or branched manuscript; physical-size comparison of exported boxes, connections, and arrowheads with printed PDF ink. |
| `evidence/host-roundtrip/48-steps-a5.pdf` and `48-steps-a5.png` | Bands chosen by the pinned host and converted to ordinary Chromium print coordinates; page labels are checked for omissions and duplication. |
| `evidence/host-roundtrip/48-steps-a5-press.pdf` and `evidence/host-roundtrip-print.json` | Five pages prepared with 7.55 pt text and 0.51 pt rules; PDF paint commands are checked against 7.5 pt and 0.5 pt minima. |
| `evidence/host-roundtrip/ink-at-the-cut.png` | Original, unprotected, and protected artwork at the same split, including a pixel check that a Beautiful node's upper border remains visible. |
| `evidence/host-roundtrip/performance.png` and `evidence/host-roundtrip-performance-{chromium,webkit}.json` | Pagination, placement verification, and original-diagram indexing time for already rendered 14-, 48-, and 120-stage drawings. |
| `evidence/host-roundtrip/48-steps-original.svg` | The complete standalone SVG actually returned by the pinned index, preserving 48 stages and 47 edge labels. |

The [pinned upstream files](upstream/) contain pagination JavaScript, Swift diagram-index code, body/page CSS, and the original MIT license. They are development inputs and are not bundled into the distributed bridge. The [round-trip acceptance script](../../scripts/host_roundtrip.py) checks their hashes, source restoration after proof rejection, independent diagram identity, and band/index/export dimensions in both browsers.

After building and preparing the pinned browser environment described in the [development guide](../../docs/development.md), the historical commands are:

```sh
python tests/inspect_surimono_folding.py --browser chromium --output evidence/rc7/surimono-fold-chromium.json
python tests/inspect_surimono_folding.py --browser webkit --output evidence/rc7/surimono-fold-webkit.json
python tests/inspect_fold_host_pdf.py --output-dir evidence/rc7
python scripts/host_roundtrip.py --strict-environment --visuals evidence/host-roundtrip --report evidence/host-roundtrip-chromium.json
python scripts/host_roundtrip.py --browser webkit --strict-environment --report evidence/host-roundtrip-webkit.json
python scripts/host_roundtrip_visuals.py --strict-environment
python scripts/host_roundtrip_performance.py --browser chromium --strict-environment --report evidence/host-roundtrip-performance-chromium.json
python scripts/host_roundtrip_performance.py --browser webkit --strict-environment --report evidence/host-roundtrip-performance-webkit.json
```

In the pinned upstream revision, [WebPaginatorDOMPreparation.swift](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/WebPaginatorDOMPreparation.swift) owns preparation and pagination, while [DiagramGeometry.swift](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/DiagramGeometry.swift) owns the original-drawing index. The bundled upstream development inputs are copyright 2026 phyten under [MIT](upstream/LICENSE).

### Use the document's print font in diagrams

To match body and diagram fonts, register the TTF, OTF, WOFF, or WOFF2 bytes loaded by Surimono in the document used for diagram measurement and printing. This example uses one family for nodes, edge labels, and group headings. Register and assign separate families when these roles differ.

```js
const face = await Zugumi.registerDiagramFont({
  family: "出版社明朝",
  data: fontFileBytes,
});
const family = [face.family];
const request = {
  engine: "print",
  mode: "proof",
  theme: {
    ...Zugumi.builtinThemes.shoseki,
    fonts: { node: family, edge: family, group: family },
  },
  additionalFonts: family,
};
const result = await ZugumiSurimono.renderBlock(sourceElement, {
  widthPx: bodyWidthPx,
  heightPx: bodyHeightPx,
  request,
});
// Dispose only after final placement and PDF generation have completed.
face.dispose();
```

Replace the example family with the font's actual family name so another computer can resolve the same face. Loading a font and verifying its glyph coverage are separate steps; proof mode diagnoses missing Japanese characters. If the host restricts candidates through `availableFonts`, include the registered name there too. A normal exported SVG refers to the font by family name. Transferring font data, embedding it in PDFs, and redistributing it inside SVGs remain subject to that font's license.

The comparison workbench's diagram-font control offers theme fonts, Mincho, Gothic, and a local file. Theme mode first checks whether an installed face with the requested name can render the specimen; otherwise it uses a bundled WOFF with verified coverage. A local file is read in the current tab. Its bytes enter a standalone SVG only when the user chooses embedding. Comparison-setting files record font names and identifiers, not font bytes or the embedding choice.
