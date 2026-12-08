# RC40: optional ER comments and reduced-scale keyword boundaries

This first-exchange implementation lets supported authored-LR ER branches retain
attributes and tables whose comments are empty, and clears the remaining A4
Benigara keyword at scale 0.75 without replacing participant rows. It also makes
retry failures and saved keyword measurements independently checkable.

The source is `4f8e538cbe215810b8a81ba5ce8afa6882fc9b22`, tree
`3ee00e69d8b8f051a887e0f1b063e39285527496`. Its browser core is
`29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f`.
These are **focused implementation results**. Complete RC40 release acceptance
remains pending; accepted public `main` and the shared Site remain on RC39.

## Behavior and reasons

- Optional ER comments remain owned by their original attribute records. A
  bounded three-table branch and four-table star can stack records while
  preserving authored LR, identifiers, markers, paint and physical type.
  A table without any comments is allowed when another wrapped comment makes
  this layout necessary. Fixed and explicit-padding controls retain their
  preceding drawing.
- A close relationship caption can request at most three hub-padding trials.
  Only that measured contact is retryable. Each trial restores immutable copies
  of root attributes, and source, ownership and paint are checked before a
  contact can request another trial. An injected mutation is refused and fully
  restored, even if a later geometric trial could otherwise succeed.
- The ordinary-size keyword repair runs only on an existing wrapped candidate
  at scale 0.75 whose native viewport and text floor already fit. It preserves
  the A4 Benigara width, height, type, participant rows and event positions.
  The A4 Sumikei SVG remains canonically identical to RC39, retaining its
  established separate padding candidate.
- Saved nested-keyword receipts bind measured glyph boxes to the actual saved
  keyword/polygon coordinates, ancestors, paint and physical scale. Moving a
  saved keyword and retaining its old positive measurement is rejected.
  The independent focus reader also counts only each family's validated control
  collections; an invented collection cannot inflate the result.
- Complete-run browser options now use the canonical Chromium/WebKit order,
  including reversed or repeated CLI options. The later report includes eight
  representative specimens and derives its proof-page description from that
  actual selection.

## Measured results

All comparisons below use the accepted RC39 baseline. ER branch measurements
refer to A5 automatic requests; the keyword row uses A4 at scale 0.75.

| Measurement | Chromium: before → after | WebKit: before → after |
| --- | --- | --- |
| Existing comment-density target height | 335.906 → 235.102 pt | 336.949 → 235.805 pt |
| Mixed-comment three-table width | 421.556 → 334.451 pt | 420.198 → 334.451 pt |
| Mixed-comment four-table width | 431.113 → 334.451 pt | 429.760 → 334.451 pt |
| Benigara keyword minimum inset | −1.700 → 2.119 pt | −1.709 → 2.124 pt |

The density target retains its outer width. Both mixed ER branches change from
overflow to fitting; their final heights are about 202.8 and 283.8 pt. Their
records use the available vertical space without shrinking the text to obtain
the narrower width. The ordinary keyword retains its approximately 9.25 pt
minimum physical type. Twenty supported nested-tab conditions improve in each
engine; retained limits remain separate controls.

[Exact measurements and source hashes](selected-measurements.json) contain all
32 selected before/after pairs from eight specimens, both engines and both
papers. The selected files preserve 64 raw SVGs and 32 existing screenshots.

| A5 mixed four-table branch | RC39 | Current RC40 work |
| --- | --- | --- |
| Chromium | ![Prior mixed ER branch](figures/authored-lr-mixed-tables-chromium-A5-before.png) | ![Current mixed ER branch](figures/authored-lr-mixed-tables-chromium-A5-after.png) |

## Validation on the frozen source

| Scope | Result |
| --- | --- |
| Selected browser plan | 22 / 22 stages passed |
| Public API conditions | 724 total: 362 per engine |
| Direct semantic, geometry and rollback controls | 800 total: 400 per engine |
| Independent focus revalidation | 3,279 saved files and 1,625 frozen inputs matched; 1,570 inputs are source files |
| Bun | 919 tests, 21,140 assertions, zero failures |
| Related Python | 107 methods passed |
| Lint / type checking | Both passed; existing 26 warnings and 22 informational diagnostics remain |
| Build | Full build passed; all four shipping JavaScript files reproduced exactly |
| Representative image review | 26 PNGs opened: all 24 selected after-images plus two ER before-images |

The selected current-source Python manifest contains 989 methods and preserves
47 explicit historical exclusions. The complete 989-method execution was not
run in this first exchange. PNG review is recorded separately from proof PDFs;
no new proof-PDF review is claimed here.

The focus contains the five RC40 families and six related inherited families.
Each stage keeps its required comparison baseline. All ten historical
comparison builds and the rebuilt RC39 reference were hash-checked; this does
not claim that the omitted release stages were executed.

[Independent verification](focused-verification.json), [source-check commands
and results](source-check-summary.json), [opened images](visual-review.json),
and [summary](summary.json) define the scope. The full raw focus had 3,279 files;
this directory retains a reviewable selection, its input identities and
reproduction tools, rather than duplicating all raw files.

Two earlier focused attempts found real defects: an ER retry concealed a
source mutation, and early keyword correction replaced the Sumikei candidate.
Both were reproduced and fixed. Each repaired source restarted the entire
22-stage focus. [Attempt history](attempt-history.json) preserves their failed
status; none of their passed stages was merged into the current result.

## Remaining layout work

The additional observations in `diagnosis/` use the same frozen core and remain
separate from the 724-condition focus. Two saved-SVG keyword replays per engine
confirm that tab expansion would create a condition-caption contact. The real
transaction refuses the change and restores its input. A positive nested-four
case confirms the idempotent retained output. This is helper replay, not a trace
of the public candidate-construction path.

The supplementary ER observations reproduce the shorter long-word three-table
and four-table limits in both engines. A long LR chain has a measured
identifier-width lower bound around 854–855 pt at an 8 pt floor, exceeding the
510.236 pt A4 body under the retained nonoverlapping-rank model. These are
measured constraints, not a claim that every alternative representation is
impossible. The next-task documents separate those limits from proposed
nonuniform rank allocation and joint condition/tab layout.

## Reproduce and accept later

Use a clean checkout of the exact source commit, the pinned toolchain and the
unchanged immutable assets. Rebuild RC39 separately and verify its four expected
JavaScript hashes. `run_focused.py` runs the maintained 22 stages with
`fullAcceptanceRequested=false`; `verify_focus.py` independently reads the
complete saved focus and requires the exact source HEAD. Both accept explicit
source, assets, reference, runtime and evidence/output paths. Keep output outside
the source checkout. Run the verifier before advancing HEAD to a records commit.

The second exchange must run the complete maintained source gate and all 76
browser stages, including the existing 1,440 catalogue conditions. Generate and
open the eight-specimen proof books: sixteen pages per paper, thirty-two total.
Only a complete fresh acceptance can advance `main` and supply the shared Site.
The Site additionally needs its compact payload and verified historical-route
migration. A thirteen-file delivery pack is not part of this exchange.
