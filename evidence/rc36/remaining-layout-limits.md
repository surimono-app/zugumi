# RC36 remaining layout limits

RC36 improves specific sequence captions and ER cell padding. Paper fit,
complete source meaning, readable type and every possible visual intersection
are separate properties. The release evidence states which of these were
measured for each manuscript.

## Retained catalogue diagnostics

| Manuscript | Paper | Retained behavior | Available action |
| --- | --- | --- | --- |
| `er-fit-unbroken-lr` | A4 and A5 | The authored left-to-right arrangement of long unbroken identifiers exceeds the body width. Strict proof remains unsuccessful. | Choose a larger paper body or explicitly change the manuscript's direction. The renderer keeps the complete identifiers and authored direction. |
| `sequence-orientation-unsupported` | A4 and A5 | Automatic orientation is unsupported for sequence diagrams. | Remove that request or explicitly select `orientation=preserve` / `nativeOrientation: "preserve"`. |

The long ER identifiers alone impose a measured horizontal lower bound of
approximately 855.07 pt in Chromium and 854.24 pt in WebKit at an 8 pt floor. The
`unbroken-limit` rows in the final ER comparison record contain these bounds.
The 15 mm bodies provide about 510 pt on A4 and
334 pt on A5. Padding adjustments cannot remove that conflict without changing
the requested direction, text, or type-size floor. This lower-bound analysis
is explanatory evidence; it does not replace the final SVG acceptance checks.

## Tight self-message labels

The `caption-self-tight` specimen retains contacts between its long message
labels and participant or activation strokes: four measured pairs on A4 and five on
A5 in both pinned engines. The drawing fits, and ordinary words remain whole,
but the message contact count is not zero. The separate condition caption has
zero measured contacts. The comparison reader and proof pages retain
this drawing so that a reviewer can see the actual limitation.

A display-wrap experiment changed which participant the native frame enclosed.
That candidate was rejected. A future fix must preserve the original enclosed
participants and event order while separating the message labels from the measured
ink. Hiding an activation body or silently changing frame membership would
not satisfy that requirement.

## ER padding is conditional

The original unbroken `paymentattemptidentifier` control receives a real name
cell inset on A4. On A5 its comment column cannot safely give up enough width,
so the preceding drawing is retained. The shorter `reference` control can
receive an inset on A5 while preserving its authored top-to-bottom direction,
9 pt type, and total table width. These are distinct conditions, not a promise
that every unbroken identifier can receive padding on every page.

Padding can also increase height while preserving width and type size. In the
single-table `er-readable-audit-table` A5 control, the eight comments change
from two lines to three as cell insets become usable. The table grows from
about 240 pt to 377 pt high at 9 pt, within the 510 pt body height. Its minimum
measured cell clearance changes from a slight border overlap to more than
2 pt. A future layout option could use more of the empty page width for this
unconnected table, but RC36 preserves the established table-width contract.

## Verification boundaries

The final acceptance uses pinned Linux Chromium and WebKit. Saved SVGs, browser
measurements, digital PDF conversion and opened proof images have their own
records. Native macOS WKWebView and physical printers were not tested.

The maintained current-source Python gate records the exact discovered and
executed test IDs. The same 47 individual historical tests remain excluded
because ten original immutable inputs were unavailable with the separate
full-history attachment. The unchanged discovery provenance remains at
`source-logs/inherited-python-provenance.json`; its older counts are historical
scope, not a new execution. A complete historical-suite pass and recovery of
the original development history are not claimed.

The public-history bundle preserves the Git history actually fetched from
GitHub. The continuation package includes current source, exact comparison
distributions, runtime and accepted evidence so that a new maintainer can
continue without treating an inherited receipt as a fresh test run.
