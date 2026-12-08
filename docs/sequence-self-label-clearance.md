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

RC38 also handles an existing frame whose empty side gutter would otherwise
move across a passive neighbouring participant. The Benigara A5 specimens
`self-tight`, `self-markers`, and `self-authored-frame` can now clear their
self-message contacts while retaining the same participant enclosure, physical
type size and paper dimensions. The A4 host-scale matrix also contains repaired
conditions. RC38 retained contacts in the inherited A5 controls at planned
scales 0.75 and 1.25 when their whole-word or painted-ink constraints prevented
a safe repair.

RC39 cleared the four remaining message contacts in the `self-tight` A5 drawing
at planned scale 1.25 in both Sumikei and Benigara. Participant names and message
rows keep their existing line breaks, physical type size and event positions.
The drawing also keeps its physical width and height. RC39 retained its A5
contacts at planned scale 0.75: the complete words did not fit a verified clear
lane within the available space. The working candidate described below handles
that smaller-scale case while keeping all participant headings on the same row.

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
visible loop. Both event endpoints and the label's Y coordinates stay fixed.
At small native type sizes, the old upward excursion can leave too little
clearance below the unchanged label. RC39 can reduce the upper and lower curve
excursions together, within the original painted vertical extent. It does not
move a message to another event row. The curve's return tangent follows its
new shape; the arrowhead or cross keeps its original definition, size, stroke
and attachment. Its final painted extent is included in the collision checks.

An ordinary message label follows the mean horizontal movement of its two
participants, while its arrowhead follows only the attached participant.
Shrinking their gap can therefore create a new label-to-arrowhead contact.
The plan reserves a minimum gap from these measured painted extents. It also
reserves the gap before a frame's first participant when the keyword tab would
otherwise move onto that participant's activation bar.

When the final participant has no message endpoint or activation, reducing its
box padding can recover a small amount of space at the right edge. RC39 can
donate that recovered margin to the self-message lane without enlarging the
viewport. This is allowed only when the final visible horizontal extent stays
inside the original one. The candidate cannot use that participant's name,
stroke or original outer margin as hidden overflow.

Moving participant columns also changes where the surrounding frame edges
belong. The candidate explicitly checks that each frame encloses exactly the
same participants as before. If merely translating a side edge would approach
a participant that was outside the original frame, the candidate trims that
translated gutter before its border touches the outside lifeline. It reserves
at most 2.25 native pixels beside the outside participant, bounded by the old
gap and half the newly available gap. The final painted border must not gain a
lifeline contact. This rule does not expand frame membership. A frame that
already has sufficient outside clearance keeps its translated side gutter.

The complete final frame audit checks visible participant enclosure and all
keyword-tab contacts with messages, activations and arrowheads. Each
source-owned message, its complete text and its marker must remain at least
as enclosed by its frame as before. Observed nesting of frames must also be
preserved. A measurement failure or an unsuccessful final audit restores the
original SVG, including the root viewport and physical dimensions.

Existing condition rows may move horizontally within their original frame to remain clear. Their text, row count and Y
coordinates stay fixed. Any existing paper patches move with those rows; the
candidate neither adds a patch nor allows a moved patch to cover a new piece
of ink.

## Preservation and refusal rules

The repair is limited to recognized, source-bound participant, activation,
message and frame geometry. A prior empty-band height compaction may have
translated a complete event row upward. RC39 accepts that known vertical-only
translation on message rows and frame borders, verifies it against the computed
transform and keeps it unchanged. Participant and ancestor transforms, CSS-only
transforms, three-dimensional transforms, horizontal translations, downward
translations and unknown transform compositions remain unsupported. The
computed local transformation matrix must agree with the retained vertical
translation, including in browsers that do not expose SVG attributes as CSS
transforms. Unknown curves, marker shapes, unmeasurable
ink, source mismatches or an activation-owner mismatch also decline the
candidate. A failed measurement or DOM write restores the complete input SVG.

The candidate must remove an actual message contact and must not introduce any
new text or caption-background contact with other ink. Text structure and
appearance remain identical except for horizontal coordinates in the ordinary
lane donation. This structural
check avoids treating browser rounding of an unchanged glyph's measured width
as an authored text change. Final collision measurements still use the actual
painted result.

Fixed layout, explicit padding and authored message line breaks retain their
existing geometry and text. The general exporter separately preserves the
[measured language](svg-language-context.md) in the saved SVG. The inherited
A5 planned-scale controls at 0.75 can use the additional bounded heading trial
below. The repair does not lower type size or reinterpret explicit settings to
force a fit. Unknown geometry and a new painted contact still decline the
complete transaction.

## Aligned headings at planned scale 0.75

When both existing width-donation trials fail at scale 0.75, the working
candidate may wrap all Japanese participant names into two natural word rows.
Every participant box shares the same top and height. Its original bottom edge
stays fixed, so the existing lifeline start, message endpoints and activation
intervals do not move. The extra heading height grows upward within the paper
budget. There are no staggered participant boxes or extra lifeline segments.

This trial changes automatic heading wrapping only. Each heading remains one
complete `text.actor` element; the source name is reconstructed exactly by its
two `tspan` rows. Latin identifiers, authored line breaks, native configuration,
custom actors, ambiguous geometry and explicit padding are not admitted.
The bounded planner currently requires four to twelve rectangular participants,
each with a Japanese alias that can release at least one quarter of its measured
width at a natural word boundary. The helper does not split a long message word
or insert display syntax into the manuscript.

The ordinary source-bound column repair then uses the released heading width
to make room for the complete self-message labels. Existing condition patches
with at most 2.5 native pixels of excess margin may shrink to at most one pixel
around their text before the unchanged caption rows move horizontally. No patch
grows. The final audit compares every text/patch contact against the original
drawing and rejects any newly covered line or marker.

The new box geometry includes the browser's measured glyph and stroke outsets.
This matters in WebKit, where the original single-row heading may sit closer to
its top border than it does in Chromium. Both engines must prove final heading
gutters, complete names, unchanged text paint and physical type, equal heading
tops/heights, original heading bottoms and the same outer width. The layout
also preserves all native event times and source-bound frame membership.
Insufficient height, an unmeasurable result or any failed postcondition restores
the complete input, including namespaced root attributes.

The outer transaction records the original SVG before changing the first
heading. Its final comparison preserves every source identity, text structure,
paint attribute and computed appearance, apart from the declared horizontal
coordinates and planned heading geometry. It separately checks the original
message endpoints, lifeline times, activation heights, caption rows, marker
definitions, and self-curve vertical ink. Existing paper patches must retain
their planned reduced dimensions. The root must keep its original horizontal
origin and all unrelated attributes while adding exactly the planned upward
height. This also rejects a side effect that occurs before the inner column
repair takes its own snapshot.

For the `self-tight` A5/0.75 fixture, this automatic presentation clears all six
remaining self-message contacts in both font themes. It increases total height
by approximately 14 pt while retaining the original outer width and roughly
9 pt minimum text. This is a working candidate with focused browser evidence;
the complete release acceptance gate remains a separate step.

## Verification

`tests/inspect_sequence_same_row_headings.py` compares the reconstructed,
unchanged RC39 baseline with the working candidate. Each browser executes 36
public API conditions: two themes, A4/A5, scales 0.75/1/1.25, and automatic,
fixed or explicit-padding requests. The two A5/0.75 automatic targets must
remove every message contact. Fixed and explicit-padding results must keep
their canonical SVG. Each saved target is reopened and its real heading rows
and message contacts are measured again. Both A5/0.75 targets must also clear
the remaining keyword-tab overhang without changing the completed heading
layout. The post-heading tab transaction preserves the page dimensions and
event geometry. Its final and reopened gutter must reach 20% of keyword size,
and its enlarged polygon must not cover a new event or condition caption.

Eighty-four direct controls per browser cover success, repeated application,
source and alias mismatches, authored breaks, native configuration, transforms,
staggered or overflowing headings, marker and activation identity, insufficient
height, oversized patches, and unknown children. Injected measurement, write,
callback, namespace, post-repair text and heading-height failures must actually
reach the intended fault and retain byte-identical input SVGs. Early and late
mutations additionally exercise event and lifeline times, activation height,
heading/message/marker paint, caption time and patch geometry, source identity,
root opacity, physical height, viewport origin and namespaced attributes.
A nonfinite paper rectangle is refused before any mutation.

Thirty-eight additional tab controls, nineteen per theme, start from that
successful heading repair. They prove the scale and paper-fit boundary,
idempotence, source/frame identity and rollback after keyword writes or
measurements fail. Injected changes to a condition, event time, heading paint
or namespaced root attribute must restore the preceding completed heading
drawing. This is an independent follow-up transaction: a tab failure does not
discard the already proven self-message clearance.
The ordinary-size A4 Benigara/0.75 target additionally clears its remaining
keyword overhang without rewrapping any participant. Both axes must already
fit at the requested scale and retain the physical text floor. Its saved
participant rows, width, height, text sizes and event positions remain equal.
Nineteen direct controls cover this separate entry point, including a
reproduced negative gutter, idempotence, protected settings and complete
rollback after faults. Together, the heading and tab matrices contain 141
direct controls per browser, in addition to the 36 public API conditions.

`scripts/sequence_same_row_contract.py` independently reads the saved SVGs. It
binds each name and observed heading box to its source participant, compares
the actual text/box appearance, native event and lifeline times, complete
message words, physical type and glyph gutters. It preserves the existing
`actorRows` equality rather than weakening historical contracts. Its
self-contained unit controls reject forged markers, names, paint, times,
alignment, measured gutters and out-of-scope requests. The focused receipt
binds its producer, probe, source modules, measurement script, runtime version
and both distribution JavaScript identities.

`tests/inspect_sequence_scaled_clearance.py` compares immutable RC38 with the
current build across the same 48 public API conditions per engine. It requires
both A5 scale-1.25 targets to remove every message contact and independently
compares their event endpoints, activation intervals and label time coordinates.
Each saved SVG is reopened to remeasure its contacts and physical type size.
Fixed layout and explicit padding must retain their canonical saved SVG.

Twenty-one direct controls start from the previously refused Sumikei scale-1.25
A5 drawing, which already contains the prior vertical height translations.
They verify successful application, idempotence, exact rollback and the
inherited source, frame and fault-injection guards. Added controls explicitly
refuse horizontal, CSS-only, three-dimensional and downward message transformations. The public
matrix also retains checks for keyword-tab clearance in the A4 Benigara
conditions repaired by the independent tab-only transaction.

`tests/inspect_sequence_self_label_variants.py` compares immutable RC37 with
the current build across 48 public API conditions per engine. The primary
matrix combines Sumikei and Benigara, planned scales 0.75/1/1.25, A4/A5,
automatic/fixed layout, and explicit padding. Twelve supplemental conditions
cover asynchronous/crossed markers and authored frame-condition rows in
Benigara. Every saved SVG is reopened to independently measure message and
caption contact identities; live and reopened measurements must agree.

Seventeen direct controls use the previously refused Benigara A5 drawing.
They verify successful application, idempotence, malformed source/geometry,
late measurement and write failures, an injected frame-crossing curve, exact
rollback, and the final visible frame membership. The injected curve was
already rejected by the preceding guarded candidate; its control preserves
that refusal rather than claiming a newly discovered accepted defect.

The inherited `tests/inspect_sequence_self_label_clearance.py` comparison still
compares the immutable RC36 distribution with the current build in Chromium and WebKit. Its 36 public API
conditions per engine cover four manuscripts, A4/A5, automatic/fixed layout,
explicit padding, built-in and custom themes, and planned scales.

The same producer runs 32 direct controls per engine. These cover successful
application and idempotence, source and geometry mismatches, oversized caption
backgrounds, invalid paper width, and early/late measurement or write failures.
Saved SVGs are reopened for independent reading and physical-size audits.

Provider counters verify one syntax parse per public request and the same
number of native renders recorded by the existing candidate trials, with at
most five renders in these controls. The geometry repair adds no native render.
