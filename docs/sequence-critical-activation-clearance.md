# Keep a critical frame keyword clear of its activation

The narrow critical/option specimen has readable, fitting A4 and A5 layouts, but
its keyword tab covers the activation of the first participant inside the frame.
The activation begins before the frame and continues through both branches.
Clearing the condition caption alone cannot expose that activation.

The bounded operation extends the frame into the unused space on its left
and moves the tab and keyword by the same amount. A5 also shortens only the
unused sloping end of the tab and lowers the header below the preceding arrow.
The activation, participant columns, message times, conditions and frame's right
edge stay in place. The
left neighbour remains outside the frame. This is an independent frame
transaction; the existing keyword-padding and condition-y contracts remain
unchanged.

## Eligible presentation

The supported request is
`fixtures/sequence-caption-cases/seq-caption-critical-six.mmd`, automatic print
layout, A4 or A5 portrait with 15 mm margins, and planned scale 1. A4's native
`compact` candidate must already fit without scaling and retain 16 px keyword
type, approximately 12 physical points. A5's `sequence-tab-padding` candidate
must fit at 12 px, approximately 9 physical points. The operation does not
request another Mermaid render or introduce another candidate.

The source must have six explicitly aliased participants, one critical/option
frame, two conditions, six messages and one activation owned by the second
participant. Both the keyword and its tab must cover that activation initially.
The activation uses explicit `activate` and `deactivate` statements; the inline
activation spelling retains its established layout.
Every alias, complete condition and event is bound to the source before a write.
Authored HTML breaks, unsupported configuration, actor shapes and nested frames
remain outside this operation.

The public caller also preserves fixed layout, explicit appearance, explicit
minimum type, required theme properties and nondefault planned scales. Other
body dimensions retain their existing output. Built-in and user themes
share these geometry and presentation checks; no theme ID selects the repair.

## A4 geometry

The planner uses the complete stroke envelope. It moves the tab until its right
ink edge is 2.25 native pixels to the left of the activation's left ink edge.
The extended left rule must remain at least 4 native pixels to the right of the
previous excluded lifeline and at least 2 pixels inside the current viewport.
Both conditions have to hold without moving any participant.

Exactly these coordinates may change:

- Both x coordinates of the left vertical border.
- The left endpoint of the top, divider and bottom horizontal rules.
- Every x coordinate of the tab polygon.
- The plain keyword's x coordinate.

The frame identity, source ownership, right boundary, all y coordinates, rules,
dash patterns, markers, text, conditions, activations, physical type and complete
viewport remain unchanged. The frame still encloses the same two lifelines.
No new contact may appear between any changed member and any measured graphic
or marker. Existing intentional frame intersections do not authorize a new pair.

The current A4 specimen clears two separately recorded tab/activation contacts:
one for the polygon and one for the keyword. The production tab/event audit
combines these into one source event identity. Both representations must become
empty. Condition-caption clearance is measured separately and must remain empty.

## A5 geometry

A5 has too little horizontal space for the complete A4 translation. The compact
planner uses the available gap while retaining the same 4 px lifeline and 2 px
viewport gutters. It then shortens the tab's two rightmost polygon vertices by
the minimum distance needed to leave 2.25 px beside the activation. The lower
bevel vertex and the rectangular area containing the keyword keep their relative
positions. At least 2.4 px of bevel must remain; a smaller remainder rejects the
transaction.

This horizontal change alone would expose the activation while leaving the tab
against the preceding arrowhead. The A5 planner therefore lowers the header by
the minimum distance required to leave 2.25 px below that marker's ink envelope.
Only the tab, keyword, top horizontal rule and the top endpoints of the two
vertical rules move down. The condition text and its paper patches do not move.
Neither do the divider, lower frame edge, event labels, message lines, markers,
activation or participant columns.

The proposed header must still end at least 2.25 px before the first branch's
event ink and divider. The upper rule must remain at least 2.25 px above every
condition and its paper patch. The transaction rejects insufficient space. It
does not move events or compress type to manufacture that space.

Before modification, A5 must have exactly the source-owned activation and
incoming-marker contacts. Both must be absent after modification. This stronger
check is necessary because the older tab/event overlap count records the two
activation overlaps but does not include marker paint. The complete paint audit
also rejects any new contact with other graphics or arrowheads.

## Atomic mutation and candidate protection

The helper captures the original complete SVG and namespaced root attributes.
It rejects mutations made during initial measurement before constructing an
independent expected tree. The expected tree contains only the explicitly
planned coordinate changes. After live writes, the final audits check complete
markup, source identity, participant membership, event and marker geometry,
computed paint, caption clearance and contact sets. A last markup check follows
the final live measurement. Every refusal or fault restores the full original
SVG, including namespaced root attributes.

The public integration runs only inside the eligible candidate, after
the existing keyword/condition operation. The focused receipt protects the
selected native profile, provider parse/render counts, fit, physical dimensions
and minimum type. A changed local collision score cannot silently select a
different smaller or wider candidate.

## Focused evidence contract

`tests/inspect_sequence_critical_activation_clearance.py` renders 24 public
requests per browser against the unaccepted RC40 checkpoint at source
`4b1ca871fca5d8a34eb637a7e1d45376a435ac37`, core
`0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df`.
This checkpoint is a comparison input, not an accepted release. Its baseline
role is `rc40-checkpoint` / `unaccepted-checkpoint`.

The matrix contains both paper improvements, fixed and explicit-presentation
controls on each paper, planned scales 0.75 and 1.25, and eight related source controls. Both
A4 and A5 public outputs have before/after SVG and PNG files. The 34 direct
controls on A4 and 37 on A5 exercise success, idempotence, source/owner/shape/paper refusal,
insufficient space, a newly occupied gap, partial and ineffective writes,
initial and final measurement faults, paint changes and namespace rollback.
A5 additionally checks an insufficient bevel, a late bevel collapse, and an
unauthorized keyword displacement. Required group type uses a valid 12 pt A4
or 9 pt A5 control; unsupported required sizes remain diagnostic rejections.

`scripts/sequence_critical_activation_receipts.py` independently rereads every
saved SVG and binds the public source, request, candidate/checkpoint modules,
probe files and measurement input hashes. Its `criticalFrameGeometry` records
all visible members with their exact attributes, ancestors, native
matrices, glyph bounds, stroke envelopes and marker identities. The reader
compares the public drawing with `reopenedCriticalFrameGeometry`, ignoring only
the host file URL portion of an otherwise identical marker paint reference.
It then binds the reopened measurements to the saved XML. The reader
reconstructs rectangles, polygons and straight rules from saved coordinates.
Pinned-browser glyph bounds remain measurements; they are not a substitute for
a saved text, style or viewport identity.

`fixtures/sequence-identifier-cases/seq-identifier-left-active.mmd` contains the
same source bytes as the target. It is the same improvement input under another
fixture name, not an additional protected or executed case. The receipt checks
that identity; a future change to either source requires an explicit scope
decision. The distinct authored-break, inline-activation and long-condition
manuscripts each have an executed A4 protection control.

The reader also exposes `normalize_critical_frame_extension` and
`normalize_critical_frame_bevel_extension`. The inherited
RC39 nested-keyword family first audits the final source-owned frame extension,
then uses the returned copy with the existing condition-y reader. The A5 reader
independently reconstructs the horizontal shift, bevel budget, minimum vertical
shift, branch-event ceiling and unchanged conditions from the saved geometry.
This permits
the two independently audited transactions to compose without allowing an
arbitrary moved border or relaxing the old surrounding-content comparison.

The Bun planner tests and Python saved-geometry tests cover the pure horizontal
budget, incomplete/stale geometry, new contacts, disallowed content/paint/time
changes, source ownership and namespaced root changes. Targeted browser evidence
is separate from the later complete release acceptance, browser print PDFs,
WKWebView PDFs and actual paper review.

## Remaining boundary

This transaction covers the bounded six-participant, one-frame source shape.
It does not generalize critical-frame movement to arbitrary participant counts,
nested frames, authored HTML breaks or different body dimensions. A refusal
preserves the complete preceding drawing. Broader coverage requires separate
ownership, event-space, physical-type and candidate-selection evidence.
