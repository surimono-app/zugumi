# Loop keyword clearance

A sequence loop keyword may cross the lower border of its tab even when the
diagram's events and participant labels have adequate space. RC39 adds a
bounded repair that expands the tab around the measured keyword and preserves
the surrounding drawing.

## Accepted changes

The renderer must recognize exactly one loop frame and match the source
participants, messages, activation ownership and frame identity. The keyword
must currently overlap its tab edge. Its font size and measured ink must be
finite, and the preceding captions must already avoid the event ink.

The repair reuses the existing retained-text-box fitting operation for the tab.
The final minimum inset must be at least 20% of the keyword's font size, within
measurement tolerance. Apart from the keyword coordinates and tab outline,
the serialized drawing must retain its surrounding geometry and style.
Root dimensions, authored line breaks, message and activation positions,
participant rows and frame membership remain authoritative.

The operation is limited to automatic native layouts whose retained keyword
is larger than the ordinary theme text. At ordinary theme size the existing
tab-padding candidate keeps its role, preserving its participant wrapping
and candidate selection at smaller host scales.
Fixed layout and explicit padding retain their existing contract. Other frame
types, multiple frames, transformed or unrecognized tab geometry, unknown
markers and mismatched source decline the repair.

## Final checks and rollback

The final measurement must prove the same tab identity and the same event-ink
signature. No new event or caption contact is allowed. A measurement failure,
failed write or changed surrounding drawing restores the original SVG and
root attributes, including their namespaces.
Applying the accepted repair a second time leaves it unchanged.

The focused browser comparison covers two manuscripts, two themes, A4 and A5,
and automatic, fixed and explicit-padding requests: 24 conditions per engine.
The A4 automatic examples must remove the existing keyword overhang while
retaining their dimensions, physical type and native event geometry without
adding another Mermaid render. Saved SVGs and direct transaction controls
provide the evidence; successful source-level checks alone do not prove
visible clearance.
