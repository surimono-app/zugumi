# RC39 verified release evidence

RC39 removes measured self-message contacts in the recognized A5 1.25-scale
sequence conditions, increases horizontal gutters around complete ER identifiers
in the supported three-table layout, and keeps a retained native-size loop
keyword inside its tab. The existing design and its original implementation
phases remain complete; this release continues that renderer.

## Recorded result

- All **66 formal acceptance stages** passed on pinned Chromium and Linux WebKit.
- chromium: 360 manuscripts / 720 A4–A5 conditions; 0 regressions; 4 retained diagnostic conditions.
- webkit: 360 manuscripts / 720 A4–A5 conditions; 0 regressions; 4 retained diagnostic conditions.
- The three new browser families contain **48 / 24 / 24 public conditions**
  and **21 / 21 / 20 direct controls** per browser.
  The newly improved scaled-sequence examples are the two `self-tight`
  A5 / 1.25 conditions (Sumikei and Benigara), each with 4 → 0 contacts.
  The wider matrix includes unchanged and refused conditions; the algorithm
  does not special-case the numeric scale value 1.25.
- **908 Bun tests**, **21,064 assertions** and
  **909 current-source Python tests** passed.
  Lint, type checks, build, bundle audit and isolated SDK consumers passed.
- An independent clean checkout reproduced all **154 distribution files**,
  including **150 type declarations**, with identical bytes and modes.
- All **16 digital proof pages** were individually opened and reviewed.
  The two books contain **16 actual drawings** and
  **0 overflow explanation pages. Their saved rasters
  were reproduced from the exact final PDF bytes.

The [verification receipt](verification.json) binds the accepted source,
runtime, SDK, measurements and proof pages. The [complete-stage archive](acceptance-records.tar.xz)
and its [manifest](acceptance-records-manifest.json) preserve every final stage
receipt, log and non-artwork probe. The continuation contains the complete
browser SVG/PNG evidence and all **ten exact RC38–RC29 comparison distributions**.
The separate verification archive includes the selected drawings and proof
rasters without duplicating all raw browser output.

## Inspect the result

- [Shared comparison reader and exact-size PDFs](https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc39/review-1/online.html)
- [Release behavior and supported conditions](../../docs/releases/rc39.md)
- [Source checks and execution scope](source-checks.json)
- [Public source equivalence](public-source-equivalence.json)
- [Measured remaining limits](remaining-layout-limits.md)
- [Next implementation work](../../docs/next-steps.md)
- [Development and reproduction guide](../../docs/development.md)

The fixed public implementation commit is
[`6c7ccfb0dd962f0cf78210da69df93ec1a88e26a`](https://github.com/surimono-app/zugumi/tree/6c7ccfb0dd962f0cf78210da69df93ec1a88e26a).
Its entire Git tree, including file contents and modes, matches the independently
checked local source `f3b85a93c10a3c7a8e3c64882da81c38b5c4276d`. The commit metadata differs.
This equivalence does not claim another build or browser run from the fetched
public commit. The later records commit adds these receipts without changing
the accepted implementation.

## Remaining scope

Automatic A5 scale-0.75 self-message cases still retain measured contacts in the
shipped renderer. The horizontal ER repair requires exactly three recognized
tables: two siblings at one vertical rank and a third table at another rank,
with a usable inner gap and descriptive comments on every attribute. At scale 0.8 its
comments can occupy eight rows and require a taller diagram. Explicit LR layouts
and larger type floors can retain narrow gutters or overflow. The new keyword
repair covers one source-matched loop with a retained keyword larger than
ordinary theme text. Other fragment forms and uncertain geometry still decline
the transformation. Fixed layout and explicit padding keep their prior behavior.
Authored direction and requested type floors are retained under their own
contracts; geometry preservation is not described as byte identity for all ER
controls.

The comparison reader reports the full matrix; selected clean proof pages do
not imply that every condition is contact-free. Any follow-up experiment is
separate from RC39's accepted stages and shipped JavaScript.

[Follow-up evidence](https://github.com/surimono-app/zugumi/tree/main/evidence/rc39-follow-up)
contains two unadopted candidates. A staggered passive participant heading clears
the scale-0.75 contacts but changes the aligned-heading presentation and may
change the perceived time origin. A joint ER width allocation reduces the
target comment from eight to five rows, while retaining the current total
height and increasing one donor comment from three to four rows in WebKit.
Their own records describe their narrower checks and remaining decisions.

No package registry publication is claimed. The same
**47 historical Python methods** remain individually excluded
because **10 original immutable inputs** were unavailable.
They are not counted as passed. The history bundle preserves the actual public
repository history without reconstructing unavailable original development
history. Native macOS WKWebView and a physical printer were not checked.
