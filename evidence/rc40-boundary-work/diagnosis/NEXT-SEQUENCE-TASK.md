# Place keyword tabs and condition rows together

## Problem and intended behavior

Two A4 sequence layouts fit the paper at their existing physical text size but
retain keyword text that extends outside its tab. The tab-only fitter can make
the keyword fit. Its enlarged `critical` tab then covers the frame's own
condition text, so the production transaction correctly rejects the change.

The proposed task is to find a bounded placement for the tab and its owned
condition rows together. A successful result must clear the keyword inset and
the newly occupied condition area while retaining the accepted participant
layout, messages, frame ownership, text size, and paper placement. If no safe
placement exists, the complete original SVG must be restored.

This task has **not** been implemented. Its starting evidence is a saved-SVG
gate replay against the RC40 first-exchange source freeze; it is not a public
candidate trace and does not change release acceptance requirements by itself.

## Reproduction and confirmed measurements

Use source commit `4f8e538cbe215810b8a81ba5ce8afa6882fc9b22` and core
`29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f` as the
starting baseline. Both target requests use Sumikei, A4, automatic fit, planned
scale 1, and no explicit appearance settings.

| Public condition | Source fixture | Conflicting member |
|---|---|---|
| `nested-triple-control-sumikei-A4-auto` | `fixtures/rc40-sequence-tab-cases/nested-triple.mmd` | Inner critical frame `i7`: `[ready]` and its paper background |
| `critical-narrow-control-sumikei-A4-auto` | `fixtures/sequence-caption-cases/seq-caption-critical-six.mmd` | Critical frame `i8`: first row `[ReservationService` of `ReservationService is ready` |

The source SHA-256 values are respectively
`2017809c3b0f0209d994c95e251cc164ef08f85679ceacc155dea64f6bf353e6`
and `824363c9988d9e3bf9ac33b1bc112b49a6bf92850cd6446c652b1944a9189f1e`.

The [Chromium](keyword-final-chromium/diagnosis.json) and
[WebKit](keyword-final-webkit/diagnosis.json) records agree on the following:

- The native viewport fits the page. Keywords are 16 px; the ordinary-size
  cutoff is 12 px. Source and frame topology checks pass.
- Before tab fitting, the condition audit is clear. The tab-only fitter
  succeeds and raises the minimum keyword inset from approximately −9.27 px
  to 4 px. `sequenceTabClearanceAdmitted` passes.
- No additional event or frame contact is introduced, and all non-tab
  surroundings remain exact.
- The first rejected predicate is `captions clear after tab fitting`.
  The real transaction returns `applied: false` and
  `transactionUnchanged: true` in all four target observations.

The exact source-owned pairs and intersections are:

| Browser | Frame | Caption member | Obstacle | Intersection width × height, root px |
|---|---|---|---|---:|
| Chromium | triple `i7` | `[ready]` paper background, caption index 0 | `polygon.labelBox`, obstacle index 4, frame `i7` | 13.407166 × 26.000000 |
| Chromium | triple `i7` | Text `[ready]`, caption index 1 | Same polygon | 12.407166 × 24.000000 |
| WebKit | triple `i7` | `[ready]` paper background, caption index 0 | `polygon.labelBox`, obstacle index 4, frame `i7` | 13.399994 × 26.000000 |
| WebKit | triple `i7` | Text `[ready]`, caption index 1 | Same polygon | 12.399994 × 24.000000 |
| Chromium | narrow `i8` | Text `[ReservationService`, caption index 0 | `polygon.labelBox`, obstacle index 6, frame `i8` | 12.273102 × 24.000492 |
| WebKit | narrow `i8` | Text `[ReservationService`, caption index 0 | `polygon.labelBox`, obstacle index 6, frame `i8` | 12.274994 × 24.031250 |

These values are stroke-aware bounding-box intersections. Each root unit is
0.75 pt in these recorded outputs. The table rounds to six decimals; the JSON
stores full-precision bounds. Array indices identify these particular saved
measurements, not stable production ownership. Production code must use the
source frame and condition identity.

A simple rightward translation cannot fit the existing condition into the
remaining header width. The triple frame's inner right rule is x = 248 px:
its background needs 13.407166 / 13.399994 px of movement but has only
9.022797 / 9.015625 px of room in Chromium / WebKit. The narrow frame's inner
right rule is x = 331.096313 px: its first condition row needs
12.273102 / 12.274994 px but has only 11.410843 / 11.549438 px. These are
zero-additional-clearance bounds. A different measured placement is required.

## Initial implementation scope

Start with the two automatic A4 conditions above. The first candidate should
change only the keyword polygon/coordinates and the source-owned condition
presentation needed to clear it, including that condition's paper background.
The initial scope should retain frame rules, all event coordinates, participant
columns and rows, the viewport, and physical text sizes.

Condition layout may use a different free header region or automatic line
layout if it preserves complete words and authored breaks. This is a proposed
scope, not a proven placement. If the existing header cannot contain the tab,
condition text, and background without new ink contacts, refuse the candidate.
Moving frame rules, shifting events, or changing the selected paper candidate
would require a separate, explicit design and regression contract.

Do not relax the caption intersection test, disregard the background patch,
lower the type size, hide overflow, or suppress a diagnostic to admit a result.

## Behavior that must remain unchanged

- Preserve the complete source and condition characters, authored line breaks,
  indivisible identifiers, source condition order, frame IDs, nesting, and branch
  membership. Repeated condition words must not be used as an ownership key.
- Preserve participant aliases, actor rows, aligned heading geometry,
  lifelines, messages, marker geometry and paint, event times, activation
  intervals, frame borders, and unrelated captions.
- Preserve the selected diagram dimensions, page fit, physical type, and all
  explicit/fixed presentation settings. The current automatic A4 source-bound
  size is 451.5 × 432.75 pt for triple and 491.322235 × 457.650009 pt for narrow
  in Chromium; WebKit narrow height is 457.6875 pt.
- Preserve the existing successful `nested-four` layout and its idempotence:
  it already has 4 px keyword insets and must remain unchanged.
- Preserve the complete original connected SVG and root attributes on an
  unsupported shape, ambiguous owner, missing measurement, late mutation,
  exception, failed write, or unsuccessful final audit.

## Acceptance conditions for the task

1. **Public API regression first.** Reproduce both unchanged A4 outputs through
   the actual renderer in Chromium and WebKit before editing production code.
   Capture each candidate's strategy/selection, participant rows, event geometry,
   physical size, type, condition rows, and contacts. The saved-SVG replay is the
   starting diagnostic, not a substitute for this public-path baseline.
2. **Successful target geometry.** Both target conditions must attain the
   existing keyword inset threshold: at least 20% of the measured keyword size
   under the maintained tolerance. At 16 px, that threshold is 3.2 px; the current
   retained-box fitter aims for 4 px. Final condition text and its background
   must clear the enlarged tab and all checked ink. New event and frame contact
   sets must be empty relative to the baseline, not merely equal in count.
3. **Source and layout preservation.** Verify the protected properties above
   against source-bound identities and saved SVGs. A repeated call must be
   idempotent. Updated measurements must be bound to the exact saved glyph and
   polygon geometry; changing coordinates while retaining old measurements must
   be rejected by the receipt reader.
4. **Protected public conditions.** Retain A5 paper-fit refusals, fixed layout,
   explicit appearance/required padding, text floors, existing nested/sibling
   positives, and the existing nested-caption-contact control. Add fixed and
   explicit-setting counterparts for the new targets where the present public
   matrix lacks them. The two intended A4 changes must be declared explicitly in
   the producer and independent reader; other retained controls stay exact.
5. **Joint transaction controls.** Exercise changed source/condition/frame
   identity, repeated captions with different owners, transforms and unknown
   tab shapes, no usable header band, late caption/event/frame contact,
   paper-background mutation, glyph-paint change, final measurement failure,
   late write failure, and namespaced root-attribute rollback. Failures must
   reach their intended fault and restore the entire input.
6. **Candidate-selection regression.** Run the complete nested-keyword family
   and same-row family in both browsers. Retain the Sumikei A4 scale-0.75
   canonical candidate and the Benigara A4 improvement. A successful local
   helper must not suppress an established later candidate or change unrelated
   participant rows. Record the final source/core and inspect the final SVGs.

These focused conditions establish this repair only. The complete release plan,
catalogue, proof review, main integration, and Site delivery remain separate
acceptance work; this task does not authorize omitting them.

## Design options to resolve during implementation

The first option to measure is a whole-condition placement below the enlarged
tab inside the existing header interval, with its background moving together.
Another option is a bounded automatic condition-row arrangement using the
remaining measured regions. Neither option has been tested. Automatic wrapping
must preserve whole words and source-authored row boundaries; it must not split
`ready` or `ReservationService` to manufacture a fit.

The transaction boundary also needs a decision. The current
`clearSequenceKeywordTab` deliberately requires all non-tab surroundings to
remain exact, so moving a condition needs a distinct audited operation or a
joint transaction with an explicit owner-scoped mutation set. Adding arbitrary
caption attributes to an ignored-serialization list is insufficient. The new
operation must verify source ownership, condition text/paint, final header
geometry, all event/frame contacts, and every unowned element before commit.

Finally, choose where that operation runs only after the public candidate trace
is understood. The current selected A4 profile is compact. This replay does not
prove that applying a repair earlier during candidate construction would retain
the same winner. The previous Sumikei same-row regression demonstrates why this
decision needs public API coverage in addition to direct helper controls.
