# Sequence keyword clearance

A sequence keyword may cross the lower border of its tab even when the
diagram's events and participant labels have adequate space. RC39 adds a
bounded repair that expands the tab around the measured keyword and preserves
the surrounding drawing. The current candidate extends that operation to
source-matched `alt`, `opt`, `par`, `critical` and `break` frames, as well as
multiple sibling or nested frames. When an enlarged tab covers its own first
condition, the joint header repair can move that complete condition and its
existing paper patches within the unchanged header interval. These extensions
are pending complete release acceptance. See the
[joint header contract](sequence-joint-header-clearance.md).

## When a repair may apply

The renderer must recognize between one and 32 frames and match the source
participants, messages, activation ownership and every frame identity. At least
one keyword must currently overlap its tab edge. Every keyword's font size and
measured ink must be finite, and captions must avoid event ink. A pre-existing
caption contact is eligible only for the separately audited joint repair: every
contact must belong to the source-owned first condition and that same frame's
keyword text. Other caption, event, marker and border contacts remain refusal
conditions.

Frame matching includes the ordered branch dividers and the actual enclosure
of each source message. Closing event identities and source opening order
distinguish nested frames from siblings, including frames with repeated
keywords and identical condition text. Each tab remains anchored to the upper
left corner of its own frame. Swapping nested frame identities does not
authorize a repair merely because the displayed words still match.

The repair reuses the existing retained-text-box fitting operation for the tab.
The final minimum inset must be at least 20% of the largest keyword's font size,
within measurement tolerance. The tab-only operation changes only keyword
coordinates and the tab outline. The joint operation additionally permits one
complete first-condition y translation, including its existing paper patches,
within the original header. All remaining serialized geometry and style stay
exact.
Root dimensions, authored line breaks, message and activation positions,
participant rows and frame membership remain authoritative.

The operation is limited to automatic native layouts whose retained keywords
are all larger than the ordinary theme text. At ordinary theme size the existing
tab-padding candidate keeps its role, preserving its participant wrapping
and candidate selection at smaller host scales.

One additional case is the successful aligned-heading self-call repair at
planned scale 0.75. That candidate has already retained its physical type,
aligned participant boxes and event positions. If its existing paper placement
retains the requested physical text floor, the same tab-only transaction may
clear its remaining ordinary-size keyword overhang in place. It does not rerender the source,
rewrap another participant, or change the selected drawing's dimensions.
The transaction requires the completed aligned-heading marker and the exact
0.75 scale; a missing marker, another scale or paper space that would force type
below that floor retains the prior drawing. Any failed tab audit also retains
the preceding successful heading and self-message repair.

A naturally fitting, single-loop self-call drawing at scale 0.75 can also clear
its ordinary-size keyword while retaining its existing participant rows. This
entry point runs only while refining an existing wrapped candidate. Applying it
to the initial standard candidate could suppress the established tab-padding
trial and replace previously wrapped participant rows. The A4 Sumikei specimen
therefore retains its complete preceding drawing, including candidate choice.
The separate entry point requires the entire native viewport to fit both paper
axes without additional fitting, and all text to retain the requested physical
floor. It does not add a heading marker or change the participant presentation.
The A4 Benigara specimen exercises this case; its original width, height,
minimum text size and event coordinates must remain equal. Other scales,
unknown frames, missing self calls and unsafe paper budgets decline this entry
point. The same final tab transaction still protects all surrounding paint.

The extended multi-frame and non-loop operation additionally requires the native
viewport to fit both paper axes at the requested placement scale. Otherwise a
locally improved tab could cause later candidate selection to replace a larger,
wrapped layout with smaller type. That paper check leaves the established RC39
single-loop behavior intact.
Fixed layout and explicit padding retain their existing contract. Unsupported
source constructs, transformed or unrecognized tab geometry, unknown markers
and mismatched source decline the repair. The joint operation can move an
eligible first condition below its own tab only while keeping complete rows,
paint and background geometry, before the first event, divider or nested frame.
It does not move a frame or reflow condition text. Insufficient header space or
a contact outside that source-owned scope retains the original drawing.

## Final checks and rollback

The final measurement must prove the same tab identities and the same event-ink
signature. No new event, condition-caption, tab or frame-border contact is
allowed. Existing shared tab/frame-border contacts remain legal. A measurement failure,
failed write or changed surrounding drawing restores the original SVG and
root attributes, including their namespaces.
Applying the accepted repair a second time leaves it unchanged.

The retained RC39 browser comparison covers two manuscripts, two themes, A4 and A5,
and automatic, fixed and explicit-padding requests: 24 conditions per engine.
The A4 automatic examples must remove the existing keyword overhang while
retaining their dimensions, physical type and native event geometry without
adding another Mermaid render. Saved SVGs and direct transaction controls
provide the evidence; successful source-level checks alone do not prove
visible clearance.

`tests/inspect_sequence_nested_keyword_tabs.py` defines the extension's focused
RC39 comparison. Its 90 conditions per engine cover nine original positive
manuscripts in both paper sizes and two themes, plus three joint-header
manuscripts in Sumikei. Sumikei cases also include fixed-layout and
explicit-padding controls. The three joint A4 targets are nested-caption,
nested-triple and critical-narrow; their A5 and protected counterparts retain
the preceding presentation.

Twenty-five tab controls exercise source and nested-frame mismatches, ordinary
or mixed keyword sizes, idempotence, unsupported geometry and rollback. An
additional 83 joint-header controls verify the three source owners, whole
condition/patch translation, pre-existing contact classification, header
boundaries and late faults. Saved final SVGs bind those checks to source, event
geometry, complete rows, physical type and actual tab gutters. The focused
matrix does not replace the complete frozen-source acceptance plan.

The four-participant nested fixture fits A5 at its native type size, so the
same source-bound operation can improve both A4 and A5. The wider six-participant
fixtures preserve their existing A5 output exactly; their native drawings would
require scaling and therefore do not enter the extended repair.

The aligned-heading suite additionally requires final and reopened keyword
gutters for both A5/0.75 themes. Its 38 additional direct controls begin with a
successful heading repair and reproduced tab overhang. They cover repeated
application, missing or unknown heading markers, other scales, both paper
axes, requested and nonfinite font floors, nonfinite paper, source/alias/frame
mismatches, and rollback after measurement, write, namespace, caption,
event-time or heading-paint faults.
Independent receipt checks reject missing controls, faults that were not
reached, stale inset claims and any saved change outside the tab coordinates.
Reopened glyph boxes are additionally bound to the saved keyword and polygon
attributes, ancestor appearance, root appearance and physical scale. The reader
recomputes the inset from those boxes and rejects a moved word or changed font
whose positive inset measurements were retained from an earlier drawing.

The same source-bound glyph snapshot is required by the nested-frame receipt
reader, including successful and idempotent direct controls. Each saved frame
must provide its own keyword, polygon, ancestor attributes, glyph box and
physical scale. The reader recomputes the minimum gutter across those frames.
Updating an SVG hash after moving a keyword cannot reuse the old positive
measurement. A missing frame, changed scale or inconsistent gutter is rejected.

Nineteen further direct controls exercise the naturally fitting ordinary-size
case. They retain the input on protected scale, paper and type settings, and
on source, frame, measurement or late-write failures. These are additional
focused checks; the complete release gate remains pending.
