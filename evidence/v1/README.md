# Zugumi 1.0.0 verification

When a saved SVG is opened in another reader, a milestone can move away from its date and words can run together. The standard automatic print layout now keeps the rotation with the milestone and preserves the spaces already present in eligible requirement fields. The [release notes](../../docs/releases/v1.md) describe the exact conditions, protected author settings and fallback behavior.

[Download all files](https://github.com/surimono-app/zugumi/tree/66893ae868323914b76ca6132fa7b27daa914c21) · [Bundled runtime](https://raw.githubusercontent.com/surimono-app/zugumi/66893ae868323914b76ca6132fa7b27daa914c21/zugumi-1.0.0-runtime.zip) · [Example page](https://raw.githubusercontent.com/surimono-app/zugumi/66893ae868323914b76ca6132fa7b27daa914c21/index.html) · [Compare the figures](https://zugumi-paper-routing.phyten.chatgpt.site/evidence/v1/compare)

## See the changes

Both rows show A5 crops from the same pairs of converted PDFs. Chromium produced the original SVGs. The two sides use the same scale and crop. Open an image to inspect it at full size.

| What to read | RC42 | 1.0.0 |
| --- | --- | --- |
| Follow the red mark from April 8 to Mark m1. Look for the dashed outline at Mark m3. | ![The red diamond overlaps Signoff on the left](figures/gantt-before.png) | ![The red diamond on its date and row and the outlined active diamond](figures/gantt-after.png) |
| Read the four words after Text. | ![Restoretheauditlog runs together](figures/words-before.png) | ![Restore the audit log has spaces](figures/words-after.png) |

| SVG origin | Centers on the intended date and row | Word boundaries measured | After deduplicating SVGs | New spacing |
| --- | ---: | ---: | ---: | ---: |
| Chromium | 0 → 16 of 16 | 61 | 35 | 2.34–2.49 pt |
| WebKit | 0 → 16 of 16 | 61 | 35 | 2.34–2.49 pt |

The measurements repeat A4 and A5 placements. Some placements reuse the same SVG. The standalone conversion and the browser checks have different purposes. In the browser all five adjusted requirement pairs per engine retained identical pixels. Both PDF readers detected extra whitespace after conversion.

In the [browser-only image pairs](visual/browser-reopens.json), adding a dashed outline to Mark m3 changed only a 24 × 25 pixel region. The requirement text retained its word spacing in the browser. All 16 PNG identities from the interim inspection match their entries in the terminal receipt.

The Gantt calendar rules still cross parts of some labels. This check addresses position and the stock active outline. A clear diagram on every page size is a separate question. The [offline comparison ZIP](https://raw.githubusercontent.com/surimono-app/zugumi/66893ae868323914b76ca6132fa7b27daa914c21/zugumi-1.0.0-comparison.zip) includes both paper sizes, both drawing engines and the two complete books.

## One implementation, one browser run

The [implementation](https://github.com/surimono-app/zugumi/commit/7bbfeb298337ddca3a7a2edfedc2705da237d6aa) has tree `a836849a0a254f013f435216b20d10d46d50dfbd`. A separate [guide correction](https://github.com/surimono-app/zugumi/commit/f5a214d8ea259a3cdde586ada2bef44a8336cd4a) updates one obsolete example link. All subsequent release records are outside the implementation. The delivered SDK differs from the original test package only in `docs/api.md`, as shown in the [member comparison](sdk/guide-change.json).

| Check | Result |
| --- | --- |
| [Browser run](acceptance/acceptance.json) | 102 ordered stages, 51 per engine. The first WebKit stage started in a separate container. |
| [Independent readback](validation/intervals.json) | 22 intervals on the same run, including all 1,854 frozen inputs. |
| [Seven source gates](validation/source-readback.json) | Lint, type checking, 1,167 Bun tests, build, bundle audit, test selection and 1,470 Python tests passed. Lint reported 28 warnings. The 47 excluded historical tests did not run. |
| [SDK and consumer](sdk/clients.json) | Local install and entry points, TypeScript examples and expected failures, offline browser use, and the installed guide. The final example and guide images have their own [inspection](sdk/images.json). |
| [Offline readers](validation/readers.json) | Both ZIPs were extracted and opened. Each browser exercised 16 view combinations, including zoom and switching versions, with no external requests. |

Run `4c8a4320ca4a4b10afed70f07a12fb36` used classic script SHA-256 `97665508c6cd1cd7c8667f99c2ffe919901b03b0749a81f54636a78da4e87ac5`. The SHA-256 of the terminal receipt is `c8106b1946ca013229bdc2119a5a37585d07e7c1049206e7be60a77627c81776`. See the [reproduction procedure](../../docs/v1-acceptance.md) and [full evidence location](raw-archive.json).

## Regression scope

Each engine rendered 360 manuscripts on A4 and A5. The same 1,440 current conditions were compared to four references. RC40 is a frozen development checkpoint. It was never accepted. Repeated comparisons add no current conditions.

| Reference | Chromium regressions / 720 | WebKit regressions / 720 | New clean passes across both engines |
| --- | ---: | ---: | ---: |
| accepted RC39 | 0 | 0 | 0 |
| frozen RC40 (unaccepted) | 0 | 0 | 0 |
| accepted RC41 | 0 | 0 | 0 |
| accepted RC42 | 0 | 0 | 0 |

The eight continuing diagnostic conditions comprise two manuscripts on both papers and both engines. An unbroken left-to-right ER row exceeds the available width (`paper.overflow`). The sequence example requests an unsupported native orientation (`native-orientation-unsupported`). A second overflow inspection of the same condition adds no case.

In the A4 book, the WebKit ER drawings on pages 33, 34, 42 and 43 place a small open circle just beyond a short turn. The gap makes the optional end look detached, although its relationship is still identifiable. In the A5 book, a final Japanese character sometimes wraps onto its own line in CUSTOMER. These are retained reading constraints. The RGB interiors of all 100 page images matched the corresponding RC42 pages after excluding the top and bottom 40 pixels for the running text.

For a future comparison use these exact current catalogues for [Chromium](acceptance/development-chromium.json) and [WebKit](acceptance/development-webkit.json). Their file digests are in the corresponding catalogue stages of the terminal receipt. The complete drawings live in the raw archive.

[Complete counts and identities](visual/summary.json) · [Class and journey checks](focus/focus.json) · Additional experimental ER checks for [Chromium](focus/lower-replay-chromium.json) and [WebKit](focus/lower-replay-webkit.json). The extra checks add zero formal stages.

## What was actually printed

- **Standalone conversion.** The [22 vector pages](visual/vector-pages.json) were produced with librsvg and reopened independently of browser printing. [Geometry and spacing](visual/vector-measurements.json) and [crop locations](visual/crop-readback.json) identify the exact files.
- **Browser print.** The [paper review ZIP](https://raw.githubusercontent.com/surimono-app/zugumi/66893ae868323914b76ca6132fa7b27daa914c21/zugumi-1.0.0-review.zip) contains 25 further manuscripts. The first 25 pages of each book use Chromium drawings and the second 25 use WebKit drawings. Chromium printed both books. Of 100 reopened pages, 86 show a drawing and 14 document a paper constraint. [PDF readback](visual/retained-pdf-readback.json) and [individual observations](visual/retained-pages.json) are separate.
- **Native PDF.** The macOS WKWebView sample was printed to PDF at 100% and 80% on A4 and A5. All four files were reopened. [Measurements](native/measurements.json) and [observations](native/wkwebview.json) refer to those PDFs only.
- **Open work.** A physical printer and the Surimono application were not exercised. Font availability and printer margins can affect the final sheet.

[Distribution checksums](distribution/SHA256SUMS.txt) · [Distribution manifest](distribution/release.json) · [Public download verification](distribution/http.json) · [Retrieved raw archive verification](validation/raw-restored.json)
