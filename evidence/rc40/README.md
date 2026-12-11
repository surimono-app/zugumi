# RC40 accepted cloud verification

RC40 preserves source text, table ownership, sequence events, arrowheads,
authored directions and requested physical type while applying bounded layout
repairs. The default ER layout remains separate ranks. The explicit
`erRankPolicy: "staggered"` option additionally supports plain three-table
LR branches under the documented print, automatic-layout and preserve-direction
conditions. Four-table staggered layout is outside this accepted API.

## Accepted result

- Tested source: `5217d5c3ca6ae482d3d95a35e493c04549756190`; tree `d761460235281bd63f3e878707ca8fec0adfb5fa`.
- **86 ordered browser stages passed**, covering all 66 inherited stages and
  ten additional feature families in Chromium and WebKit.
- **1,440 catalogue conditions**, with **zero regressions**. The per-engine
  retained diagnostics and newly clean conditions are reported in
  [verification.json](verification.json), alongside the focused feature results.
- **972 Bun tests / 21,357 assertions**
  and **1,265 current Python methods** passed. Lint,
  type checks, rebuilding and bundle audit passed for the same source.
  47 explicitly listed historical Python
  methods were excluded and are not counted as executed tests.
- **80 final PDF pages were individually inspected**: 68
  drawing pages and 12 explicit paper-limit pages.
  Each saved PNG was reproduced from the exact final PDF page at 1.1 scale.

The [independent acceptance reader](independent-acceptance.json),
[independent report/PDF reader](independent-report-proof.json) and
[page observations](proof-visual-review.json) bind these results to the selected
source and final saved bytes. A completed gate does not imply that every diagram
fits or that all inherited contacts have been eliminated. Measured ER width
budgets describe the recorded current-layout trial at its measured physical font size;
they do not establish a general impossibility of fitting the same source.

## Inspect and restore

- [Release behavior](../../docs/releases/rc40.md)
- [Comparison reader and both final PDF books](review-2/index.html)
- [Shared comparison page](https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc40/review-2/online.html)
- [Reproduction procedure](../../docs/rc40-acceptance.md)
- [Complete immutable raw evidence and restoration instructions](https://github.com/surimono-app/zugumi/blob/be1e2a0e03b94bd7a7005423b3708008dfbe0863/README.md)
- [Raw archive hashes and HTTP/restoration receipts](raw-archive.json)
- [Further bounded layout work](../../docs/next-steps.md)

The selected public copy omits the 80 PNG proof rasters and most raw stage
artwork. The immutable raw archive preserves those originals and complete
inventories, including saved width-budget trials and the staggered-branch control
receipts. Full acceptance/report paths refer to the restored archive; the
selected source checkout intentionally contains a smaller reading copy.
Both development catalogues remain here for later accepted-baseline comparisons.

RC39 is the previously accepted baseline. The RC40 checkpoint and pre-A5 builds
are unaccepted, family-specific comparisons, each with four pinned JavaScript
files. Their results do not replace either accepted RC39 evidence or this full
86-stage run. Additional preserved inputs have separate archive namespaces and
are not added to the successful stage or page counts. Site deployment is recorded
separately after its final HTTP behavior has been checked.
