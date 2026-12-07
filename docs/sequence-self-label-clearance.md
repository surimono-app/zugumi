# Whole-word labels on self messages

A long self-message label can cross its own participant lifeline or activation
bar even when the diagram fits the requested paper. Moving the label a few
pixels is insufficient when the label is wider than the participant gap and
the self loop beneath it is narrow.

Automatic paper layout can now reserve a clear lane for that complete label.
The original manuscript and all displayed characters remain unchanged. This
repair works on the existing native SVG; it does not insert line breaks into
the source or ask Mermaid to lay out the diagram again.

## Result and scope

The principal regression is `self-tight.mmd`. Its two self messages contain
`InventoryTransactionReady` and `InventoryTransactionResult`. In RC36 their
labels intersected lifeline or activation ink in four pairs on A4 and five
pairs on A5. The automatic RC37 candidate clears these contacts on both papers
without reducing the minimum physical text size. The loop still encloses the
same three participants, including the participant whose lifeline lies inside
the native frame despite having no message within that loop.

The focused browser checks also cover asynchronous and crossed return markers,
and an explicit line break in the frame condition. They compare the exact
message endpoints, marker definitions, activation ownership, event order,
participant names, condition rows and frame membership with RC36.

This is a bounded candidate, not a promise that every long self label can be
cleared. If the measured space or geometry cannot support the repair, the
previous complete drawing remains available.

## How space is reserved

The candidate measures participant names, their boxes, the self-message labels,
and every visible line and marker. It can donate unused horizontal padding in
participant boxes to the gap immediately to the right of the self-message
owner. It first keeps six native pixels of padding on each side of the name.
When that plan cannot fit, a second bounded plan keeps at least 3.25 native
pixels. Explicit caller-supplied padding is outside this repair.

The participant order and activation ownership remain fixed. Existing spare
paper width can also be used, while the ordinary placement gate continues to
enforce the requested page body and physical type floor.

The self curve can become wider so that the unchanged label sits above the
visible loop. Both event endpoints and every Y coordinate stay fixed. The
curve's return tangent follows its new width; the arrowhead or cross keeps its
original definition, size, stroke and attachment. Its final painted extent is
included in the collision checks.

Moving participant columns also changes where the surrounding frame edges
belong. The candidate explicitly checks that each frame encloses exactly the
same participants as before. Existing condition rows may move horizontally
within their original frame to remain clear. Their text, row count and Y
coordinates stay fixed. Any existing paper patches move with those rows; the
candidate neither adds a patch nor allows a moved patch to cover a new piece
of ink.

## Preservation and refusal rules

The repair is limited to recognized, source-bound participant, activation,
message and frame geometry. Unknown curves, marker shapes, transformed text,
unmeasurable ink, source mismatches or an activation-owner mismatch decline the
candidate. A failed measurement or DOM write restores the complete input SVG.

The candidate must remove an actual message contact and must not introduce any
new text or caption-background contact with other ink. Text structure and
appearance remain identical except for horizontal coordinates. This structural
check avoids treating browser rounding of an unchanged glyph's measured width
as an authored text change. Final collision measurements still use the actual
painted result.

Fixed layout, explicit padding and authored message line breaks retain their
existing geometry and text. The general exporter separately preserves the
[measured language](svg-language-context.md) in the saved SVG. The focused controls also demonstrate conservative refusal
for the tight specimen in the Benigara A5 layout and at planned scales 0.75 and
1.25. Those cases keep their RC36 geometry and remaining contacts; the repair
does not lower type size or reinterpret their settings to force a fit.

## Verification

`tests/inspect_sequence_self_label_clearance.py` compares the immutable RC36
distribution with the current build in Chromium and WebKit. Its 36 public API
conditions per engine cover four manuscripts, A4/A5, automatic/fixed layout,
explicit padding, built-in and custom themes, and planned scales.

The same producer runs 32 direct controls per engine. These cover successful
application and idempotence, source and geometry mismatches, oversized caption
backgrounds, invalid paper width, and early/late measurement or write failures.
Saved SVGs are reopened for independent reading and physical-size audits.

Provider counters verify one syntax parse per public request and the same
number of native renders recorded by the existing candidate trials, with at
most five renders in these controls. The geometry repair adds no native render.
