# Validate A4 and A5 output on macOS

Print the same Japanese manuscript to A4 and A5 PDFs using a real WKWebView on macOS. Page width, Japanese glyphs, and final text/rule dimensions can differ between Linux-generated PDFs and the macOS print path. Acceptance covers four conditions: A4 and A5 at planned placement scales of 100% and 80%.

This is a reproducible acceptance procedure. Historical Linux browser and PDF observations below are separate from a completed macOS run, actual Surimono application interactions, and a physical printer check.

## Run the acceptance harness

Use a logged-in GUI session on macOS 15 or later with Xcode Command Line Tools, Python 3.9 or later, and Hiragino Kaku Gothic or another supported Japanese font. Extract the complete development handoff and run the command from its `zugumi` directory. A source checkout must first build the JavaScript assets as described in the [development guide](../../docs/development.md). The proof harness uses the supplied JavaScript and standard macOS frameworks; running it does not download extra packages or send a job to a physical printer.

```sh
python3 scripts/mac_proof.py --output "$HOME/Downloads/zugumi-mac-proof"
```

The harness attaches a hidden web view to a window and runs a save-only `NSPrintOperation`. The output directory must be new. Existing results are not overwritten; a failure retains diagnostics and any files already produced. It reports exit code 0 and a successful `report.json` only when every check passes.

| Output | What it records |
| --- | --- |
| `a4-100.pdf`, `a4-80.pdf`, `a5-100.pdf`, `a5-80.pdf` | Four actual PDFs produced through the Mac print path from the same manuscript. Each contains one page of the requested size. |
| Matching `.svg` and `.png` files | The SVG is the complete original drawing recovered by the upstream diagram index from real PDF links. PDFKit creates the PNG preview from the finished PDF. |
| Four indexed PDFs under `index/` | A second print pass with diagram-identification links. The four finished PDFs omit these links. |
| `sankey-whole.svg`, `sankey-paper.svg` | The saved original and placed SVG from the A5 Sankey success control. Each has its own SHA-256. |
| `native.json` | macOS/WebKit versions; SHA-256 values for JavaScript, source, and harness code; fonts; placement conditions; PDFKit text/position summaries; and Quartz measurements of text and rules. |
| `scanner-check.json` | The same Quartz scanner's measurements of a four-page calibration PDF with known dimensions. |
| `report.json` | Dimensions, fonts, hashes, and passed/pending status for all four conditions. Physical paper and Surimono application interactions remain `pending`. |

A second computer with the same candidate can check that saved reports still correspond to their files. This command does not print; it checks recorded measurements, paper conditions, and file SHA-256 values:

```sh
python3 scripts/mac_proof.py --verify "$HOME/Downloads/zugumi-mac-proof"
```

Schema 2 requires the four printing cases, the successful Sankey control and the separate style rejection. The verifier checks the entire output directory, including `index/`. Finder metadata (`.DS_Store`) is allowed only as a regular file directly under the output directory or `index/`. Keep independent audit logs and visual review files outside it. Use the matching historical source to recheck older schema 1 receipts.

## Measurements and acceptance

1. **Inputs and rendering.** Select a Japanese font available on the Mac and load the pinned official Mermaid bundle, distributed `dist/zugumi.js`, and distributed `dist/surimono-bridge.js` into a named `WKContentWorld`. Check that the ordinary page world has no exposed script API. Pass the manuscript as text in `.mermaid-block > .mermaid-source`.
2. **Page area and original drawing.** Pass the A4/A5 body with 15 mm margins on all sides in host units (1.25 CSS px/pt). At both 100% and 80%, require proof acceptance, complete fit, and preserved source. Match 14 nodes, 14 edges, 2 groups, and 19 distinct labels in the saved original. The separate A5 Sankey control must fit. Read both saved SVGs and compare node labels, quantities, link endpoints, local stroke-gradient references and proportional widths with the original CSV. The three-line flowchart using `style A,B fill:yellow` must return `source-unsupported` at `source.line[3]`, retain the original source, and produce no SVG or PDF.
3. **Output.** Follow the upstream horizontal-writing path: round print width, reserve 2 pt of page height, add that allowance to the bottom margin, then crop back to finished height. Reopen each PDF and measure its page count, MediaBox, extracted labels, and positions of every non-whitespace character. Page-size and text-boundary checks allow up to 0.75 pt for printer rounding.
4. **Physical dimensions.** Request 7.55 pt edge labels and 0.51 pt ordinary rules. Use Quartz `CGPDFScanner` to trace actual text-painting and stroke-painting operations, composing nested Form XObjects, transformation matrices, save/restore state, and line widths. The smallest visible text em must be at least 7.5 pt and the thinnest stroke at least 0.5 pt. These minima have no extra tolerance. A zero-width hairline counts as 0 pt. Raster images and unknown resources also fail acceptance.
5. **Recover the original SVG from the real PDF.** Print a second time for indexing. Read the links inserted by the pinned upstream `DiagramGeometry.anchors`; the same upstream `DiagramGeometry.Pass.diagrams` must return the original drawing, page number, and physical dimensions. Compare four independently located label centers in the finished PDF with index-predicted positions; each axis must differ by no more than 3 pt. Use `RenderedDiagram.hitTest` to check that selecting a real label retrieves its drawing and selecting outside the drawing does not. Also verify the recovered SVG's aspect ratio, all 14 arrowheads, all 19 distinct labels, and agreement with PDF dimensions within 1 pt. See [pinned upstream types and license](upstream/README.md).
6. **Calibrate the scanner.** Before accepting precision results, scan known controls: artwork whose 0.8 placement scale produces 8 pt text and a 0.48 pt rule; nested forms with nonuniform transformations; zero-width rules and invisible text; and raster artwork. Compare expected dimensions, paint-operation counts, and unmeasurable-operation counts. A calibration failure must never produce a passing paper result.

This standalone harness uses the print API and host units of Surimono's horizontal-writing path. Actual application menus, complete documents with multiple diagrams, long-diagram pagination, and output after the printer driver remain separate acceptance items. References: [pinned host printing code](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/PaginationSession.swift) and [Apple's WKWebView print API](https://developer.apple.com/documentation/webkit/wkwebview/printoperation(with:)).

## Record physical-paper acceptance

Select the required conditions from the four PDFs and print with the intended production printer, paper, and driver settings. Record the PDF viewer's print scale separately from the diagram's planned placement scale. A person performing the measurements must record the physical results.

| Record | Required observation |
| --- | --- |
| Date, operator, environment | Mac model/OS, paper, printer, print scale, target PDF filename, and SHA-256. |
| Readability | On A5, can the reader distinguish "観察した場所は？", "比較できる過去記事がある場合", and the terminal "配布部数を記録する"? |
| Merge connections | Can the two solid connections and one dashed connection entering "特集の構成を決める" be followed independently? Record any confusion with an enclosing frame. |
| Physical sheet | Margins on all sides, clipped edges, and additional driver scaling. Keep actual-paper judgment separate from PDF acceptance. |
| Decision | Acceptable, needs correction, or not performed. For discrepancies, record the paper/PDF location, measured value, and print settings. |

## What Linux can verify beforehand

`python3 -m unittest discover -s tests -p test_mac_proof.py` uses synthetic verifier inputs to test the Swift overload warning guard, both Sankey drawings, the style rejection, unsupported operating systems, corrupted files, missing originals, incorrect paper, text outside the page, below-minimum dimensions, calibration failures, and unexpected output from rejected inputs.

`python3 scripts/mac_proof_browser.py --strict-environment` runs the rendering code shared with the Mac harness and the upstream original-recovery scripts in pinned Linux Chromium and WPE WebKit. It records results in a fresh `evidence/mac-proof-linux-v2.json` and saves both Sankey drawings per engine in its sibling `mac-proof-linux-v2-drawings/` directory. Supply `--report` with a new path for another run. A real `native.json` and physical-paper observations are produced only by the corresponding Mac and printer checks. Passing Linux WebKit is not macOS WKWebView acceptance.

In a development environment with PDF-reading tools installed, a separate PDF implementation can audit the actual Mac results. The following command uses PyMuPDF to require text and rules above their minima, dark ink inside every non-whitespace character box, and measurements within 0.02 pt of Quartz. PyMuPDF is not required for the ordinary Mac harness:

```sh
python3 scripts/mac_proof_audit.py "$HOME/Downloads/zugumi-mac-proof"
```

The full-history handoff contains a historical application of this independent audit to a Linux-printed PDF: `evidence/print-margin-example.pdf` and `evidence/mac-proof-audit.png`. That run checked positions and ink for 137 characters and 29 vector rules. These archived artifacts are omitted from the lean public source checkout and are not measurements of a newly built candidate.

### Negative control: printing the same DOM in an ordinary browser

A historical negative control prints the A5 DOM prepared for Mac host units directly in Chromium. The ordinary PDF has no index links, and the indexed PDF has one; their printed pixels match. However, printing a drawing prepared at 1.25 CSS px/pt using ordinary CSS units produces approximately 93.75% of the intended width.

In the representative A5/100% condition, measured text was 7.0725 pt and the rule was 0.47810 pt, both below their minima. The index link width was 313.5 pt against an intended SVG width of approximately 334.4 pt. Actual Mac acceptance must be recorded separately from this negative control.

The original artifacts remain in the full-history handoff at `evidence/mac-proof-chromium-native-units.pdf`, `evidence/mac-proof-chromium-native-units-index.pdf`, and `evidence/mac-proof-linux.json`.
