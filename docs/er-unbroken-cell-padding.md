# ER cell spacing with unbroken identifiers

ER attributes such as `reference`, `uuid`, or `paymentattemptidentifier` can
retain their complete spelling while gaining space between the text and the
table rules. Zugumi now accepts this spacing adjustment when the existing
table width has enough room for the identifier, the other columns, and their
gutters. It preserves the selected diagram direction and the physical text
size. It does not insert breaks into a single-word identifier.

The correction applies to the bounded native ER cell-spacing pass. Previously,
that pass rejected every table whose longest name was one unbroken word: its
minimum name width included a small measurement allowance, but its maximum
name width omitted the same allowance. The minimum therefore exceeded the
maximum even when the table had enough usable space. The two bounds now use
the same allowance. Breakable names keep their existing width search.

## Result and preserved information

For recognized plain ER tables, the spacing pass can use natural boundaries
in other attribute names and comments to make room for gutters. The affected
single-word identifier remains on one line. The table can become taller; its
outer width stays unchanged. The existing vertical adjustment keeps the
relationship endpoints attached to their tables and preserves cardinality
markers, identifying line patterns, caption ownership, record order, keys,
cell roles, and text styling.

An accepted full cell-spacing adjustment must retain at least 1.5 pt of
measured clearance between every populated cell and its surrounding rules. The pass initially reserves
more room because final physical scaling can change font rasterization. It
does not obtain that clearance by reducing text size. Existing font floors,
including an explicit `minFontSizePt`, remain in force.

This example has a short unbroken field and enough room for the adjustment:

```mermaid
erDiagram
 direction TB
 PURCHASE ||--o{ PAYMENT_ATTEMPT : requests
 PURCHASE }o--|| CUSTOMER : belongs
 PURCHASE {
  string purchaseIdentifier PK "利用者に通知する注文の識別子"
  string paymentRequestIdentifier "外部決済サービスへ渡す要求識別子"
 }
 PAYMENT_ATTEMPT {
  string reference PK "決済を再照会するための受付番号"
 }
 CUSTOMER {
  string customerIdentifier PK "購入を行った利用者の識別子"
 }
```

The source string returned by the API is the original manuscript. Selecting
automatic paper fitting does not rewrite the attribute declaration. A fixed
layout, an explicit `appearance.paddingPt`, or a theme that requires its own
padding bypasses this optional spacing adjustment.

## Limits that remain explicit

Enough total paper area does not guarantee that one narrow comment column
can receive larger gutters. The full spacing pass retains its bounded text
wrapping and vertical expansion limits. If a table cannot accommodate the
whole identifier and wider gutters, that attempted adjustment restores the
complete preceding SVG, including root attributes.

RC38 then considers a separate vertical-spacing fallback for exactly three
plain tables whose attributes all have descriptive comments. Other table
counts and records without comments retain the existing full-padding and
dedicated paper-fit candidates. The fallback keeps every existing line of
text, column boundary, table width, and horizontal text position. The
existing row contents gain space above and below their ink;
all table positions and relationship routes use the same bounded vertical
expansion. The fallback accepts only complete source-bound table records,
known routes and marker paint, stable horizontal text measurements, and a
height that remains within the measured paper budget. It does not qualify as
full cell padding. In particular, the isolated-table width candidate still
requires clearance on all four sides and cannot use this fallback to pass its
own acceptance checks.

### Borrowing an unused inner table gap

RC39 adds a bounded alternative before the vertical fallback. A three-table
diagram can contain two sibling tables in one vertical rank, with unused
horizontal space between them. If their attributes all have descriptive
comments and the relationships have recognized vertical endpoint tangents,
the full-padding pass can extend a narrow table's inner edge into that gap.
The outer edges of the drawing stay fixed. Relationships keep their existing
horizontal coordinates, endpoints, marker definitions and paint.

The candidate reserves at least one measured body em and 9 physical points
between the sibling table boundaries. It also checks the actual painted bounds
of routes, cardinality markers and captions before using any strip of that
space. A nonempty or unmeasurable strip is unavailable. At most 32 SVG units
can be borrowed, in at most 16 width trials. Among feasible widths, the pass
prefers the lowest table height and then the smallest extension. This avoids
accepting an unnecessarily narrow comment column merely because it was the
first candidate to fit. The existing eight-line wrapping limit, twofold
vertical expansion bound and physical page-height budget remain in force.

For `unbroken-name-control` on A5, the 24-character
`paymentattemptidentifier` field remains on one line. Its Japanese comment
keeps the same five rows as RC38 while the cells gain horizontal gutters.
In pinned Chromium, the minimum horizontal clearance changes from about
0.14 pt to 2.25 pt. Width remains approximately 334.49 pt, measured physical
type is preserved, and height changes from approximately 221.44 pt to
236.06 pt. Vertical clearance remains approximately 1.99 pt. The existing
shorter `reference` example continues to use its earlier full-padding result
on both A4 and A5.

These remain separate measurements. A host scale of 0.8 in the focused
Chromium control also gains full cell clearance, but needs eight Japanese
comment rows and more height. It still fits the page; this is a readability
tradeoff, not a claim that every scale has equally compact output. The authored
LR A5 specimen has no qualifying inner gap and retains the vertical-only
fallback and its existing width-overflow diagnostic. Fixed layout and explicit
or required padding retain their previous geometry. Unknown table structures,
authored comment markup, unsupported routes or markers, heavy rules, failed
final measurements, or insufficient height reject an optional candidate and
restore the prior SVG.

The `er-fit-unbroken-lr` manuscript has a different, unavoidable size limit
under its current constraints. Two consecutive left-to-right ranks contain
unbroken identifiers of 110 and 100 letters. In the pinned Noto Sans browser
environment, those two identifiers alone need more than 854 pt at an 8 pt
font size. A4 with 15 mm margins provides about 510.24 pt of body width, and A5
provides about 334.49 pt. Other columns, rules, table gaps, and relationships
add further width. This manuscript retains `paper.overflow`; this change does
not rotate it, shorten its names, split those words, or lower the font floor.
An author would need to choose different content or page constraints.

## Verification

`tests/inspect_er_unbroken_padding.py` compares the current implementation with
the immutable RC35 browser bundle. It records the original fixture and request
for each comparison, saves both SVGs, reopens them, and measures the delivered
cell geometry again. The checks cover A4 and A5, authored LR and TB directions,
the existing automatic orientation case, fixed layout, explicit padding,
required theme padding, a larger font floor, and planned output scaling.

The comparison checks source preservation, each table and record association,
keys, text styling, whole identifier lines, relationship endpoints and marker
paint, physical font size, cell clearance, fit, and diagnostics. Direct controls
also exercise unsupported geometry, mismatched source records, height limits,
and complete rollback after a late measurement failure. The impossible long
LR manuscript remains a negative control, with its measured width lower bound
recorded alongside the unchanged overflow diagnosis.

The additional `tests/inspect_er_identifier_clearance.py` comparison uses the
exact RC37 bundle. Its 24 public-request conditions compare whole-identifier
rows, table/column positions, text size, relationship ownership and paint,
vertical and horizontal clearance, source directions, fit and diagnostics.
Every saved SVG is reopened for independent measurement. Nineteen direct
controls cover idempotence, unsupported geometry/source, height limits, and
full rollback after late measurement errors, including changed or non-finite
horizontal ink widths and non-finite initial or final root bounds. The retained
controls also reject actual commentless and four-table layouts. RC35/RC36
comparisons recognize the new vertical-only result through explicit geometric
assertions; historical baseline bytes remain unchanged.

`tests/inspect_er_horizontal_clearance.py` compares all 24 public-request
conditions with the immutable RC38 renderer and independently reopens every
saved SVG. The target A5 specimens must improve horizontal clearance while
preserving vertical clearance, type, source, directions, relationship ownership,
marker paint, diagram width and paper fit. Their comment rows must remain as
compact as RC38. Twenty-one direct controls cover idempotence, a crowded gap,
caption or marker ink in the borrowed strip, nonvertical endpoint tangents,
unsupported source and geometry, height limits and rollback after late errors.
The direct calls explicitly remove the saved RC38 root scale and the prior
row-padding marker before exercising the full-padding function; the public
before/after comparisons use unmodified distribution files. The earlier
RC35/RC37 checks retain their original controls and require all-side clearance
whenever a newer full-padding result replaces the vertical-only fallback.
