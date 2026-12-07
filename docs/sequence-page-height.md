# Sequence page height at the requested margins

Automatic paper layout can recover a supported sequence diagram that is only
slightly too tall for the page. The repair keeps the requested paper margins,
physical type floor and source text. It first clears fragment captions that
touch their frame, then removes measured empty horizontal strips when that is
enough to meet the available page height.

This matters for nested `par` and `critical` sequences with inline activations.
In the RC35 branch fixture, a caption touching the outer frame prevented the
existing height pass from running. The A5 drawing consequently exceeded the
default 15 mm page margins even at its 8 pt floor. Repairing the caption makes
the existing bounded height adjustment available; a smaller margin or font is
not required for that fixture.

## Placement and preservation

The source is still passed to Mermaid and returned by the public API unchanged.
The repair operates on the measured drawing, after matching its participants,
messages, activations and control frames to the source. Inline and explicit
activation notation retain their own native arrow geometry and event
identifiers. They do not need to serialize to the same SVG to express the same
events.

The vertical adjustment removes only unoccupied bands between known shapes.
Text rows, marker shapes and self-message curves move without being scaled.
Lifelines, activation spans and frame edges use the same monotonic vertical
map, so their endpoints remain aligned. Authored condition rows, including
explicit blank rows, remain a single protected block. The height planner
retains a minimum measured gap between adjacent occupied bands.

The standard-size candidate now receives the existing fit-only height pass
after message and self-message clearance. A standard drawing that already
fits is not shortened by this pass. The established compact candidate retains
its separate option to remove excessive caption whitespace. Caption repairs
may still improve a fitting drawing by clearing a word split or ink contact;
that is independent of reducing its height.

All of these optional adjustments require a paper target, automatic layout
and no explicit padding. `paperFit: "fixed"` and `appearance.paddingPt` retain
their established output. Theme fonts, weights, colors and styles remain in
effect. The ordinary final candidate selection still enforces physical text
size, page bounds and source-bound geometry.

## Limits and failures

The height planner is deliberately conservative. It declines an unknown shape,
unsupported transform, unmatched source event or unmeasurable drawing. It also
declines a drawing whose fragment captions still touch sequence ink. A failed
write or unexpected geometry change restores the preceding SVG.

Removing empty space does not guarantee that an arbitrary sequence will fit.
Long text, explicit rows, notes, unsupported sequence syntax or insufficient
free space can leave an overflow. The existing `paper.overflow` diagnostic and
strict-proof refusal remain applicable. This repair does not lower the
requested text floor, reduce margins or change authored line breaks to force
a successful proof.

## Reproducing the focused comparison

`tests/inspect_sequence_page_height.py` compares the exact final RC35 core with
the candidate distribution. It renders 36 conditions per browser, covering
inline and explicit activations, nested branches, authored blank rows,
Japanese captions, a built-in alternate theme, a custom theme, planned scales
0.75 and 1.25, fixed layout and explicit padding.

```sh
python tests/inspect_sequence_page_height.py \
  --browser chromium \
  --previous-dist /path/to/rc35/dist \
  --dist dist \
  --output /path/to/new/sequence-page-height-chromium

python tests/inspect_sequence_page_height.py \
  --browser webkit \
  --previous-dist /path/to/rc35/dist \
  --dist dist \
  --output /path/to/new/sequence-page-height-webkit
```

Use a fresh output directory for each execution. The producer checks the
baseline bundle hash, source identity, provider events, final arrow ownership,
activation counts, control-frame membership, authored blank rows, physical
type and role-specific styles. Saved SVGs are reopened for an independent
readability audit. Explicit layout controls must remain canonically identical.
Message and caption ink contacts may not increase.

The required A5 cases must recover their recorded overflow without diagnostics,
word splits or caption ink contacts. The main manuscript must also succeed in
strict proof mode at the default margins. Receipts record the exact producer,
bundle hashes and browser environment, together with before and after SVGs.
These browser checks do not establish native macOS WKWebView or physical
printer acceptance; any browser PDF proof has its own separate evidence.

See [Sequence activation shorthand](sequence-inline-activation.md) for the
supported source subset and [Sequence message spacing](sequence-message-columns.md)
for the source-bound horizontal geometry rules.
