# RC41 browser and print evidence

The tested source is `989eb600c6cd097138afe40b67ffd8bc7725125a` (tree `d2c7a8b3225b79dca1e46599ffa1ffd58a3b659d`).
The core SHA-256 is `06d91b3c83ec520b7f83be7b7005380bf525257a6ee728ca48a1a71f8237825e`. The records commit has its own Git identity.

## Paper layout

The explicit `erRankPolicy: "staggered-continuation"` option can place four complete
tables when the original upper branch continues. The default separate layout and
the lower-branch refusal remain available for comparison. These measured opt-in
results use the saved physical type floor. A diagnostic page preserves an overflow.

| Specimen | Paper | Chromium | WebKit |
| --- | --- | --- | --- |
| upper-continuation-floor10 | A4 | four-table policy applied, fits, 10.00 pt | four-table policy applied, fits, 10.00 pt |
| upper-continuation-floor10 | A5 | four-table policy applied, fits, 10.00 pt | four-table policy applied, fits, 10.00 pt |
| upper-continuation-floor8 | A4 | preceding layout retained, fits, 9.00 pt | four-table policy applied, fits, 9.00 pt |
| upper-continuation-floor8 | A5 | four-table policy applied, fits, 9.00 pt | four-table policy applied, fits, 9.00 pt |
| lower-continuation-refusal | A4 | preceding layout retained, fits, 10.00 pt | preceding layout retained, fits, 10.00 pt |
| lower-continuation-refusal | A5 | preceding layout retained, diagnostic, 10.00 pt | preceding layout retained, diagnostic, 10.00 pt |

The work from #22 through #25 includes the verified source and bundle audit,
separation of three Journey actor markers, clearance for wrapped captions, and
whole class identifiers for the explicit A5 10 pt request. On the recorded
class specimen, five split identifiers became zero in both engines. These
additional before/after checks have their own [receipt](focus/focus.json).

| Explicit A5 10 pt class diagram | Before | After |
| --- | --- | --- |
| Chromium | ![Before, five split identifiers](focus/class/chromium-A5-before.png) | ![After, whole identifiers](focus/class/chromium-A5-after.png) |
| WebKit | [Before](focus/class/webkit-A5-before.png) | [After](focus/class/webkit-A5-after.png) |

The Journey A5 captures show the three actor markers and their caption in
[Chromium before](focus/journey/chromium-A5-before-stock.png) and
[after](focus/journey/chromium-A5-after-stock.png), and in
[WebKit before](focus/journey/webkit-A5-before-stock.png) and
[after](focus/journey/webkit-A5-after-stock.png).

## Verification

- 90 ordered Linux browser stages passed. Each engine drew 360 manuscripts
  on A4 and A5. The 1,440 current drawings were each compared with accepted RC39
  and the unaccepted frozen RC40 checkpoint. Each baseline had 720 comparisons
  per engine and zero regressions. The [measured catalogue results](verification.json)
  include newly clean and retained diagnostic conditions.
- 1,090 Bun tests and 22,522 assertions passed.
  1,365 selected Python methods ran. The 47 historical
  exclusions were not executed. [Source checks](validation/source-readback.json)
- The 23 specimens cover 11 families. Both engines contributed 23 pages per
  paper. Of the 92 individually reviewed pages, 78 print
  drawings and 14 show paper-limit diagnostics.
  Native macOS WKWebView and physical printer acceptance remain unverified.

## Inspect and restore

- [Comparison reader](review-2/index.html), [original A4 PDF](review-2/proof-A4.pdf),
  [original A5 PDF](review-2/proof-A5.pdf)
- [A4 observations and PNG filenames](visual/a4.json), [A5 observations and PNG filenames](visual/a5.json)
- [Immutable archive and restore instructions](https://github.com/surimono-app/zugumi/blob/da10723fbbfd1be05477868f0979138df9062e48/README.md) for original PNGs under
  `review/`, the full stage evidence, runtime, and license files
- [Raw archive identities](raw-archive.json), [HTTP verification](raw-archive-http.json),
  [restoration verification](raw-archive-restoration.json)
- [RC41 acceptance procedure](../../docs/rc41-acceptance.md),
  [architecture](../../docs/architecture.md), [distribution and licensing](../../docs/licensing.md)

## Supplementary checks

The [font environment](supplement/environment.json) describes the runner used for the
90 accepted stages and for the separate checks below. The [supplement inventory](supplement/inventory.json)
records their file identities. The original selected records and their inventory retain their scope.

- Experimental lower continuation, [Chromium](supplement/lower/chromium/public.json)
  and [WebKit](supplement/lower/webkit/public.json). Each engine ran 22 proof trials
  on one manuscript across 11 conditions with control and after builds. Three fitted
  and 19 were refused. Only the after build of `lower-A5-10` changed the layout.
  The control build is `d1146840`. The RC39 and frozen RC40 catalogue comparisons
  belong to the original acceptance. Each engine has four **view-mode** PNGs.
  The two `lower-A5-10-control.png` files illustrate a condition whose proof was
  refused. A refused proof produced no SVG.
- The [installed SDK sample](supplement/sdk/sdk-proof.json) used the
  [prepared inputs](supplement/sdk/prepared.json). The four saved SVGs are downloads
  of the guide's built-in sample on A4 and A5 in Chromium and WebKit. Both engines
  checked late results after a source edit and after a paper change. Chromium PDF
  measurements appear in the receipt. The PDFs and print rasters are omitted.

These additional checks are outside the 90 acceptance stages. Human visual assessment,
native macOS WKWebView output, and physical printing require separate evidence.
