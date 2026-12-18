# RC42 browser and print evidence

Tested source `3d59f6c0a3d3f2eb33a30ed937d623e98b6b152e`, tree `4cb6b6ecc3438dfefaab5a5506592da70f9690f5`, classic bundle SHA-256 `1f4527004c554b4a824a8e6da765123522daea6ac8aa4c19688794d35da436fb`.

The 94 ordered Linux browser stages covered 1,440 current
catalogue conditions across Chromium and WebKit. Each engine compared its current catalogue
with accepted RC39, the unaccepted RC40 checkpoint and accepted RC41.
[Results by engine and reference](verification.json)

## Paper layout

The proof books contain 25 specimens. Each table cell describes the
candidate drawing for that engine and paper. Minimum type is measured in points.
The block rows count connectors. The ER rows count tables in the continuation layout.

| Specimen | Paper | Chromium | WebKit |
| --- | --- | --- | --- |
| upper-continuation-floor10 | A4 | 4 continuation tables, fits, 10.00 pt | 4 continuation tables, fits, 10.00 pt |
| upper-continuation-floor10 | A5 | 4 continuation tables, fits, 10.00 pt | 4 continuation tables, fits, 10.00 pt |
| upper-continuation-floor8 | A4 | 0 continuation tables, fits, 9.00 pt | 4 continuation tables, fits, 9.00 pt |
| upper-continuation-floor8 | A5 | 4 continuation tables, fits, 9.00 pt | 4 continuation tables, fits, 9.00 pt |
| lower-continuation-refusal | A4 | 0 continuation tables, fits, 10.00 pt | 0 continuation tables, fits, 10.00 pt |
| lower-continuation-refusal | A5 | 0 continuation tables, diagnostic, 10.00 pt | 0 continuation tables, diagnostic, 10.00 pt |
| queue-blocks | A4 | 4 connectors, fits, 9.00 pt | 4 connectors, fits, 9.00 pt |
| queue-blocks | A5 | 4 connectors, fits, 9.00 pt | 4 connectors, fits, 9.00 pt |
| block-batch-fanout | A4 | 5 connectors, fits, 9.00 pt | 5 connectors, fits, 9.00 pt |
| block-batch-fanout | A5 | 5 connectors, fits, 9.00 pt | 5 connectors, fits, 9.00 pt |

## Verification

- [Source checks](validation/source-readback.json) recorded 1,133 Bun tests,
  22,828 assertions and 1,432 executed Python methods.
  The maintained selection excluded 47 historical methods.
- The [A4](review-2/proof-A4.pdf) and [A5](review-2/proof-A5.pdf) proof books contain
  50 and 50 reviewed pages. Of those,
  86 printed drawings and 14 printed a paper-limit diagnostic.
  The [A4 observations](visual/a4.json) and [A5 observations](visual/a5.json) identify each page.
- The [dual SDK check](sdk/package-check.json) binds the predecessor and candidate packages.
  The [additional layout checks](focus/focus.json) cover Journey markers and class identifiers
  outside the formal stages. Native macOS WKWebView and physical printing require separate evidence.

## Inspect and restore

Open the [comparison reader](review-2/index.html) for the saved drawings.
Follow the [immutable archive instructions](https://github.com/surimono-app/zugumi/blob/f5855a5d11d2b154c52de20d424ed8be60fceb6d/README.md) to restore the complete stage outputs,
the 100 original proof rasters under `review/`, both original SDK tarballs, runtime and notices.
[Archive identity](raw-archive.json) · [HTTP readback](raw-archive-http.json) ·
[Downloaded restoration](raw-archive-restoration.json) · [Selection replay](promotion-evidence.json).
