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

The delivered SVG must retain at least 1.5 pt of measured clearance between
every populated cell and its surrounding rules. The pass initially reserves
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
can receive larger gutters. The pass retains its bounded text wrapping and
vertical expansion limits. If any table cannot accommodate the whole
identifier and its comments, the complete prior SVG is restored, including
the original root attributes. Unknown table structures, authored comment
markup, unsupported routes or markers, heavy rules, and final measurement
failures also retain the original result.

In particular, the existing `unbroken-name-control` manuscript gains clearance
on A4. Its 24-character `paymentattemptidentifier` field still leaves too
little comment width on A5 for this bounded adjustment. Its A5 result therefore
remains unchanged. The shorter `reference` example demonstrates the same
correction on both A4 and A5 without changing direction, identifier spelling,
or font size.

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
