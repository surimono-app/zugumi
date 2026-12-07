# Sequence condition readability

Automatic paper fitting can retain a readable native text size while a sequence
condition still splits an ordinary word or crosses the top edge of its fragment.
Those contacts also prevent safe removal of unused vertical space. RC36 repairs
measurable condition text before deciding whether a smaller native candidate is
needed. The requested paper body, participant order, source events, arrowheads,
activation intervals and authored presentation remain constraints.

## Resulting behavior

The standard candidate may use the established condition reflow when the current
source and SVG can be matched completely. It preserves whole words and natural
identifier boundaries, moves a condition within measured space, and widens a
fragment only while retaining its original participant membership. A single
heading already beside its tab can move just below its own top border without
changing its horizontal lane. The available space must hold the actual glyph
boxes and keep activation bodies, message paths, other captions and arrowheads
clear.

When those repairs make all condition ink clear, the existing height compactor
can remove unused space from an overflowing standard candidate. This preserves
occupied event bands and uses the caller's original paper body and planned
scale. No paper margin or minimum text setting changes to make the result fit.

The new behavior is limited to automatic fitting without explicit padding.
Fixed layout and explicit padding retain their previous output. Theme colors and
fonts remain active: any paper patch uses the effective paper color, and the
same measured-ink checks apply to built-in and custom themes.

## Admission and recovery

The optional standard repair is transactional. It first binds participant IDs,
message IDs and endpoints, fragment IDs and condition text to the original
source. Its final proof requires the same source-reading signature, unchanged
non-condition SVG ink and marker definitions, unchanged fragment membership, no
additional word splits or stacked labels, and clear condition ink. Unknown source
or geometry leaves the candidate unchanged.

A failed measurement, DOM write, or final proof restores the complete prior SVG
contents and root attributes. Existing paper patches belonging to replaced rows
are ignored only during that replacement's measurements and removed only after
adoption. An unrelated patch, activation or arrow is never treated as disposable
space. Arrowhead bounds are measured separately because a marker can extend
beyond its owning line's bounding box.

A repaired candidate also needs a source-bound comparison of message text against
participant lifelines and activation rectangles. This includes self-message
endpoints. A condition improvement cannot justify introducing a new message/ink
contact in another part of the diagram.

Declining that optional repair does not discard an established native profile.
If the additional audit cannot bind the source, or finds a new contact, the
renderer normalizes the original, immutable SVG of the same compact, wrapped,
fragment, or tab profile with the RC36 additions disabled. The source and native
configuration must match exactly. It compares that fresh result under the existing
paper, text, source and geometry rules. This retains useful layouts for sources
such as `actor` or `Note`, and for narrow profiles with already recorded message
contacts. It does not relabel the repaired SVG as safe or claim that those
historical contacts have disappeared.

Repairing the standard caption also preserves the ordinary compact search when
the existing comparison can still improve physical type or readability. The
type-improvement bound applies even when the standard drawing needs less than
two percent uniform reduction. Recovery does not call Mermaid's renderer or
parser again. Its trial records `sequenceCaptionRepairRejected: true`, while the
trial list and `considered` continue to count actual native renders. Recovery
does not skip the later wrapped profile or consume another native render slot.

The implementation is in [the transactional adapter](../src/native-sequence-caption-repair.ts),
[the border planner](../src/native-sequence-caption-border.ts), and
[the existing condition adapter](../src/native-sequence-caption.ts).

## Verification and retained limits

The [focused browser producer](../tests/inspect_sequence_caption_readability.py)
compares the final saved SVGs against the immutable RC35 distribution. Each engine
runs 36 public request conditions and 24 direct controls. Coverage includes A4/A5,
fixed layout, explicit padding, built-in and custom themes, planned scales,
source and frame identity mismatches, unsupported transforms, activation and
marker obstacles, idempotence, and early or late measurement/write failures.
The reopened SVG audit must agree with the renderer's reported readability.

The [candidate-retention producer](../tests/inspect_sequence_candidate_retention.py)
replays nine existing catalogue manuscripts on A4 and A5 against RC35. It checks
that declining an optional repair preserves paper fit, physical type, source
events, frame membership, retained contacts and complete trial accounting. The
same manuscripts remain part of the unchanged full catalogue acceptance.

The representative branch manuscript improves from two split words to zero on
A4. Its A5 result fits the default body with larger physical text than RC35. These
are measured fixture results, not a claim that every sequence caption can be
repaired or every collision can be eliminated.

Long self-message identifiers remain a separate limitation. The retained control
contains complete identifiers that intersect an activation body and a participant
lifeline. A display-only wrapping experiment preserved the characters and arrows
but made native Mermaid narrow the surrounding loop, changing which participants
were enclosed. That candidate failed the saved semantic comparison and was not
included in the product. A future repair must preserve original fragment
membership as well as word boundaries, event order, physical text and explicit
presentation settings.

Opened browser images, browser print PDFs, native macOS output and physical paper
checks are separate forms of evidence. The focused producer itself certifies the
saved SVG and machine checks; it does not imply that a physical print was examined.
