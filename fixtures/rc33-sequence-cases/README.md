# Explicit participant presentation controls

These manuscripts keep the source presentation outside the automatic
retained-type participant wrapping candidate. They are intentionally derived
from the same six-participant critical-region example as the positive A4 case,
so a changed actor declaration is the only reason the new candidate is refused.

- `participant-authored-break.mmd` contains an explicit break in the first
  participant name. Both A4 and A5 retain the RC32 final SVG, including that
  author-supplied break.
- `participant-human-actor.mmd` uses a human actor instead of a rectangular
  participant. Both A4 and A5 retain the RC32 final SVG and the human actor.
- `participant-authored-init.mmd` contains a source `init` directive requesting
  an actor font size. The print renderer preserves the complete source and
  returns its established `unsupported-directive` diagnostic; it does not
  silently replace the requested configuration.

`tests/inspect_sequence_participant_wrap.py` hashes these files and compares the
first two controls with the immutable RC32 bundle in Chromium and WebKit. The
same probe checks all three positive A4 manuscripts, their A5/fixed/padding
controls, the built-in themes, the role-specific `shiokaze` theme, and host
scales of 0.75 and 1.25. Its source-bound SVG controls separately verify measured
participant/tab insets, complete rollback after late writes or measurements,
and refusal of unknown source identities, tab shapes, text, and transforms.
