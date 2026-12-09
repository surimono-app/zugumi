# Keep a sequence condition clear of its enlarged keyword tab

Two automatic A4 layouts had enough room on the page but kept `critical`
outside its tab. A third nested-caption layout retained negative keyword
insets and a pre-existing contact between its first condition and its own
`opt` text. Enlarging only the tab covered its own condition, so the
existing transaction correctly restored the preceding drawing. The joint
repair places the entire first condition below the enlarged tab within its
existing header interval. The condition's paper patches move with its rows.

This is an unaccepted RC40 implementation. RC39 remains the accepted release;
the complete release gate still belongs to the acceptance exchange.

## Scope and retained behavior

The initial public targets are Sumikei automatic A4 renderings of
`fixtures/rc40-sequence-tab-cases/nested-triple.mmd` and
`fixtures/sequence-caption-cases/seq-caption-critical-six.mmd`, followed by
`fixtures/sequence-caption-cases/seq-caption-nested-six.mmd`. They keep the
same participant rows, event times, frame rules, page dimensions, source text
and approximately 12 pt physical type. No extra Mermaid render is required.

The repair runs inside the existing automatic keyword transaction. A caption
may move when the enlarged tab introduces a contact with that caption. A
pre-existing contact is admitted only after every intersecting member is
confirmed to be part of a source-owned first condition and that same frame's
keyword text. Other captions, borders, events, markers and painted elements
remain refusal conditions. An already-clear tab does not move a condition. Existing paper-fit and
ordinary-size guards still apply. Fixed layout, explicit padding, the accepted
A5 alternatives and the established same-row self-call candidates remain
protected controls.

The `nested-caption-control` A4 contact was first preserved as an exact
control, then reproduced with the preceding core through both public browser
paths before extending the transaction. Its A5, fixed and explicit-padding
counterparts remain unchanged. The initial complete SVG snapshot is retained
through the same final audit and rollback as the other joint repairs.

## One bounded placement, inside the original header

`prepareSequenceHeaderClearance` records each source-owned first condition
before changing a tab. It verifies frame IDs, condition order and complete
characters, including authored line breaks. Repeated words do not identify
an owner. Rows with unsupported descendants or transforms are refused.

After fitting the tabs, the planner measures the whole condition and its
existing paper patches. It proposes one downward translation: place their
upper ink edge 2.25 native pixels below the tab's lower ink edge. For a
classified pre-existing owned contact only, the planner may retry the existing
2 px caption/border floor when the unchanged side gutters cannot retain the
2.25 px preference. That floor already bounds `planSequenceCaptionBorderShift` and
the independent saved-header interval. The final reader includes the saved
frame and tab stroke in the 2 px check; a narrower gutter is rejected. The union
must stay inside the original frame and before its first event, first divider
or nested frame. It must also clear every measured non-lifeline obstacle,
including message labels, activations, other captions and markers. It never
searches beyond an event for a later empty region.

Only the existing condition rows and their associated paper patches can
change their `y` coordinate. The transaction retains their `x`, width, height,
characters, row breaks and computed paint. It checks the entire surrounding
serialization, event and frame contact sets, final glyph insets and caption
clearance before accepting. A missing measurement, refused placement, failed
write or unexpected mutation restores the complete SVG and root attributes.

## Reproduction and focused checks

The preceding RC40 core was freshly rendered through the public API in both
pinned browsers. Both target A4 layouts reproduced their negative keyword
insets. The candidate uses the same renderer entry point and retained paper
settings. The measured final insets are:

| Target | Chromium, before → after | WebKit, before → after |
| --- | ---: | ---: |
| Nested triple A4 | −6.956245 → 3.000000 pt | −6.956245 → 3.000000 pt |
| Narrow critical A4 | −6.933049 → 2.482014 pt | −6.932782 → 2.472646 pt |
| Nested caption A4 | −2.132813 → 3.000000 pt | −2.144531 → 3.000000 pt |

These exceed the maintained 20% keyword-size threshold. Width and height are
unchanged: the triple remains 451.5 × 432.75 pt; the narrow case remains
491.322235 × 457.650009 pt in Chromium and 491.322235 × 457.6875 pt in WebKit.
The nested-caption case keeps 451.5 × 442.5 pt in Chromium and
451.5 × 424.5 pt in WebKit, with 12 pt type. Its complete condition moves by
15 px / 15.265625 px, retaining the first message and frame coordinates.
Condition and tab contacts remain clear. The A5 alternatives retain canonical
SVG identity, as do the fixed and explicit-padding counterparts.

The maintained nested-keyword family now has 90 public requests, 25 existing
tab controls and 83 joint-header controls per browser. The latter cover three
source owners with 25 cases each: successful application, idempotence,
changed source/ownership, unknown shape, blocked header, failed measurements,
failed or ineffective writes, late text/paint/geometry changes and namespaced
root-attribute rollback. Fault counters confirm that the intended live write
was reached before a failure was counted. Eight further controls protect the pre-existing-contact path:
other keywords, other captions, messages, frame rules, foreign paint, wrong
ownership, inadequate side gutters and inadequate header height. The last two
reach tab fitting but perform no condition write and restore the exact input.

Run it with a freshly built candidate and the pinned accepted RC39 reference:

```sh
python tests/inspect_sequence_nested_keyword_tabs.py \
  --browser chromium --dist "$ZUGUMI_CANDIDATE_DIST" \
  --previous-dist "$ZUGUMI_RC39_DIST" \
  --output "$ZUGUMI_RESULTS/nested-keyword-chromium" --strict-environment
python tests/inspect_sequence_same_row_headings.py \
  --browser chromium --dist "$ZUGUMI_CANDIDATE_DIST" \
  --previous-dist "$ZUGUMI_RC39_DIST" \
  --output "$ZUGUMI_RESULTS/same-row-chromium" --strict-environment
```

Repeat with `--browser webkit` and separate output paths. The same-row family
retains 36 public requests and 141 direct controls per browser, including the
unchanged Sumikei A4 scale-0.75 selection and the existing Benigara repair.

## Independent saved-evidence checks

The RC40 receipt reader declares the three intended joint targets explicitly.
It requires all fixed and explicit-padding counterparts and the complete
joint control inventory. `sequence_header_contract.py` binds measured glyph
and patch bounds, paint, ownership and ancestor attributes to each saved SVG.
Only the complete first condition can translate; other rows and members stay
exact apart from the separately checked keyword geometry.

The reader also derives the retained header interval from saved frame rules
and event coordinates. Freshly changing a caption and its measurements cannot
authorize a move across the first event or nested frame. Existing negative
time-only translations from empty-band compaction are recognized; unknown
transforms, positive shifts and horizontal shifts are rejected. Unit cases
exercise stale or nonfinite geometry, changed owners and paint, missing
members, later conditions, the source-owned initial contact, stroke-aware side
gutters and event-boundary crossings.

Glyph bounds remain browser evidence, not an independent font rasterizer.
Final A4/A5 images and the complete frozen-source release gate remain separate
from the receipt reader and the focused implementation checks.
