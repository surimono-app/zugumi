# RC40 A5 repairs: implementation and focused evidence

This record covers two bounded A5 improvements: fitting a three-table ER branch
with compound keys, and clearing a critical-frame keyword tab from an activation
and its preceding arrowhead. It preserves the implemented source, exact-source
check results, selected before/after drawings, and the limits that remain before
release acceptance.

**This is exchange-one evidence. Complete release acceptance remains pending.**
The focused run covers 34 of the 84 planned browser stages. The current candidate
has not completed the full 1,440-condition catalogue comparison or the new
72-page final PDF review. This exchange does not advance `main`, update the
shared Site, or generate the 13-file delivery pack.

## Source and acceptance boundary

| Identity | Value |
| --- | --- |
| Candidate version | `0.1.0-rc.40` |
| Work branch | `work/rc40-er-comment-density` |
| Published implementation source | `8889bc74dd5bc28b7e9450afcea50c90b39f2580` |
| Implementation source tree | `8e5df98f51c138e954c789f6e5cf2b017b2b0f0f` |
| Latest accepted `main` | `bb6333c9852bd8957ac1d1d25a0fa82acd10684c` (RC39) |
| Browser core SHA-256 | `95922f382a667dfacc1d77198f6bae397e4bfc0d16eafbbbabfda8cced005160` |
| Module SHA-256 | `741394f3d0a32275efcefd9d2a3f4282f8fb48dce3b8e57b462d2e43ada42019` |

The source identities above identify the implementation tested by the receipts.
A later commit that adds this evidence directory does not change that test
identity. [summary.json](summary.json) records the branch, accepted baseline,
distribution hashes, completed scope, and pending acceptance work.

Comparisons retain their distinct roles. The existing critical-frame and plain
ER branch families use the unaccepted RC40 checkpoint
`4b1ca871fca5d8a34eb637a7e1d45376a435ac37`. The compound-key family uses the
pre-A5 checkpoint `65378d1f1452d66067fae2e9f27baa8ddf956345`. Neither checkpoint
replaces accepted RC39 or the historical regression builds in the release plan.

## Changed behavior

### Compound-key ER branch

A recognized, comment-free LR graph with one hub, two leaves and two
relationships can spend available height when compound keys make the ordinary
column layout too wide. The fallback places the type and key fields above each
complete identifier within the record. The hub remains on the left, the leaves
retain their order, and table ownership, characters, cardinalities, captions and
marker paint remain intact.

The existing long-hub candidate and ordinary column layout run first. A
successful column result is retained. The new entry runs only after a normal
column refusal and restoration of the original drawing; an exception stops that
attempt after rollback. A complete source-owned key field must contain multiple
comma-separated `PK`, `FK` or `UK` roles. The renamed `PK, UK` fixture verifies
that admission depends on recognized content and geometry.

The public entry retains automatic fitting, preserved orientation, the wrapped
candidate and the existing permission for stacked records. Fixed requests,
automatic orientation, explicit host padding and required theme padding retain
their earlier behavior. The operation does not split an indivisible identifier
or lower the requested physical type floor. The target contract requires the
ordinary approximately 9 pt body, or the requested 10 pt minimum, within the
334.488 pt by 510.236 pt A5 body, with at least 2 pt cell and title gutters
subject to the recorded measurement tolerance.

### Critical-frame tab and activation

The narrow six-participant critical/option drawing already fits the paper, but
its tab and keyword overlap the activation that begins before the frame. The
repair exposes that activation while keeping participant columns, message
coordinates, activation coordinates, complete conditions and their paper
patches fixed.

A4 retains its translation-only operation. A5 uses the available gap on the left
and trims only the two rightmost tab vertices by the minimum required amount.
The keyword's rectangular area and insets remain unchanged, and at least 2.4 px
of bevel remains. The A5 header then moves down by the minimum amount needed to
clear the incoming arrowhead. Only the tab, keyword, upper horizontal rule and
the upper endpoints of the two vertical rules receive that vertical movement.
The divider, lower boundary and right boundary's x coordinate stay fixed.

The measured contract requires 2.25 px between the tab and activation, 2.25 px
below the incoming marker envelope, a 4 px gap from the preceding excluded
lifeline, and a 2 px viewport inset. The moved header must remain before the
first branch's event ink and above the unchanged condition patches. Both the
activation and marker contacts must disappear. A lower activation-overlap count
alone cannot establish success because the older contact counter does not
include marker paint.

The A5 operation is restricted to the already selected `sequence-tab-padding`
candidate, scale 1, the recognized source structure and a 12 px keyword
(approximately 9 pt). It adds no provider render or candidate. Fixed layout,
explicit appearance, explicit minimum type, required theme properties and other
body dimensions retain their existing paths.

### Failure recovery and evidence protection

Both changes retain complete rollback when geometry is unsupported, space is
insufficient, a write fails, or a final source, paint or geometry audit fails.
The sequence transaction constructs its permitted final tree before changing
live nodes. Unexpected condition, event, marker, paint or root-attribute changes
cannot become part of that tree. Restoration includes namespaced root
attributes.

The controls verify reached faults, complete saved-byte restoration and
idempotence. The strengthened ER flow reader also binds the original fixed
drawing and probe, reads the saved flow-script literal without executing it,
and compares declared stacked-table and namespace-restoration results with the
actual saved XML. [independent-review.json](independent-review.json) records the
production and evidence review outcome; it does not grant release acceptance.

## Verification and measurements

The source gates completed on the published implementation source. Browser
counts below refer to the complete focused run after independent verification;
they do not add exploratory or historical executions to the current totals.

| Check | Result |
| --- | --- |
| Source checks, build and bundle inspection | Passed |
| Bun tests | 945 passed; 21,253 assertions |
| Selected Python source checks | 1,100 passed; 47 historical exclusions retained |
| Planned focused scope | 34 stages; 17 per engine |
| Independently verified focused stages | 34 of 34 |
| Independent focused verification | Passed |
| Focused public conditions | 1,188 |
| Direct and flow controls | 1,384 |
| Raw focused files independently verified | 5,505 |
| Raw focused bytes independently verified | 505,740,495 |
| Selected PNGs individually inspected | 10 |
| Complete release gate | Pending: 84 stages, including 1,440 catalogue conditions |
| Final report and PDF review | Pending: 18 specimens and 72 final PDF pages |

The following measurements come from the selected final-run files. The A5
body width is 334.488 pt. Values are rounded for reading; the JSON retains
the measured precision.

| A5 condition | Chromium | WebKit |
| --- | --- | --- |
| Compound keys, 8 pt requested floor | 363.153 → 333.738 pt width; approximately 9 pt smallest type | 359.948 → 333.738 pt width; approximately 9 pt smallest type |
| Compound keys, 10 pt requested floor | 440.168 → 333.738 pt width; approximately 10 pt smallest type | 436.756 → 333.738 pt width; approximately 10 pt smallest type |
| Critical frame | 278.251 × 327.000 pt, unchanged; activation contacts 2 → 0; remaining marker contacts 0 | 277.501 × 327.000 pt, unchanged; activation contacts 2 → 0; remaining marker contacts 0 |

The compound-key family declares 32 public conditions, 28 direct controls and
three flow controls per engine. The critical-frame family declares 24 public
conditions and 71 direct controls per engine: 34 for A4 and 37 for A5. The other
focused stages retain the related regressions and their original comparison
roles. These family counts are part of the focused totals, not additional runs.

[selected-measurements.json](selected-measurements.json) contains fourteen
representative before/after pairs. Each record identifies its original source
and hash, request, comparison core, producing receipt hash, exact SVG/PNG hashes,
physical dimensions and relevant measured outcome. ER records include physical
type, layout marks, fit and glyph/title gutters. Sequence records include
physical type and keyword inset, activation contacts, left displacement, bevel
trim, retained marker contacts and header displacement. Browser-specific values
remain separate; a fit or visual similarity does not imply equal dimensions.

[visual-review.json](visual-review.json) records the exact selected images that
were opened and their observations. SVG measurements, opened digital images,
final PDF inspection and physical printing are separate evidence categories.
No final PDF pages were reviewed for this changed candidate in exchange one.

The supplemental [required-type-controls.json](required-type-controls.json)
preserves A5 required-group-type behavior: 9 pt requests remain successful,
while unsupported 10 pt and 12 pt requests retain `theme-unapplied` refusals.
It records 12 renders across baseline/candidate and both engines, with four
positive controls and eight required-property refusals. This focused supplement
is separate from the 34-stage totals.

## What this directory preserves

This directory is a selected, reviewable evidence record. The independent
focused reader verified the complete raw-run inventory before selection. The
full raw focused output remains transient; the selected directory cannot be
substituted for the runner's complete output when replaying that verification.

| Preserved record | Purpose |
| --- | --- |
| [summary.json](summary.json) | Exact tested identity, aggregate result and explicit pending work |
| [source-gates-summary.json](source-gates-summary.json), `check.log`, `build.log`, `bundle-audit.log`, `python-source.log` | Source-gate results and the logs named by their receipts |
| [python-source-checks.json](python-source-checks.json), `python-source-checks.log`, [python-source-checks.inventory.json](python-source-checks.inventory.json) | Selected Python results and the exact source/distribution inventory |
| [run_exchange1_source_gates.py](run_exchange1_source_gates.py) | The executed source-gate wrapper whose hash is recorded in the summary |
| [focused-verification.json](focused-verification.json) | Independent verification of the complete focused inventory and input bindings |
| [selected-measurements.json](selected-measurements.json), `selected/` | Fourteen pairs: 28 exact SVGs and 28 PNGs |
| [visual-review.json](visual-review.json), [independent-review.json](independent-review.json) | Image observations and scoped code/evidence review |
| [required-type-controls.json](required-type-controls.json), [verify_required_type_refusal.py](verify_required_type_refusal.py) | Supplemental required-property results, their driver and four exact positive-control SVGs in `svg/` |
| [remaining-width-analysis/](remaining-width-analysis/) | Measured current-model width budget, probe sources and historical input SVGs |
| [recovered-prior-candidate.json](recovered-prior-candidate.json) | Recovery-only findings for the preceding candidate |

The source/distribution inventory is stored once as
`python-source-checks.inventory.json`. Its bytes are identical to the inventory
otherwise named `source-distribution-inventory.json`; its SHA-256 must equal
`sourceInventorySHA256` in the source-gate summary. The assembler also checks
the preserved wrapper against `wrapperSHA256` and each retained stage log
against its recorded hash. Duplicate inventory files add no independent proof.

## Recovered predecessor evidence

The previous checkpoint at `65378d1f1452d66067fae2e9f27baa8ddf956345` had completed
an 82-stage browser run, 1,440 catalogue conditions with zero regressions, and
review of all 64 pages of its final PDF books. The handoff checkpoint predated
those completed review receipts. Recovery verified the referenced file hashes;
it did not repeat the old browser run or page inspection.

Those results belong only to the old renderer. They do not satisfy any new
candidate acceptance stage or any of the new 72-page proof obligation. Recovery
also did not establish a completed public upload of the old raw archive, a
`main` advance or a Site deployment. The historical findings and their hashes
remain useful provenance, with those boundaries stated in
[recovered-prior-candidate.json](recovered-prior-candidate.json).

## Remaining A5 width limits

The long-word three-table branch and the four-table continuation still retain
their `paper.overflow` diagnostics. The new compound-key fallback does not
establish a layout for those different constraints.

The [width analysis](remaining-width-analysis/er-a5-next-work.md) measures the
current rank model using saved inputs from `65378d1`. At an optimistic 8 pt
placement, the three-table model requires approximately 381.787–382.044 pt,
47.298–47.556 pt beyond the A5 body. The four-table model requires approximately
394.615–403.107 pt, 60.127–68.618 pt beyond it. Even replacing the conservative
caption corridor with the existing marker-only requirement does not produce a
fit. WebKit's exploratory 8 pt bottom gutter also fell below the retained
tolerance. These measurements are a failed-boundary analysis, not a delivered
8 pt candidate or proof that every LR arrangement is impossible.

The next implementation decision is whether to expose the measured limit of
the current model, or separately prototype a compact LR policy with vertically
staggered ranks and explicitly bounded detours. That alternative changes the
current nonoverlapping-rank and monotone-route policy and needs its own source,
ownership, marker, type, contact and height proof. Start with three tables; the
four-table continuation adds another rank and ordering constraint. An extreme
identifier that individually exceeds A5 at the allowed floor requires a
separate presentation decision under unchanged words, face and horizontal text.

## Exchange two

1. Freeze the intended acceptance source and rebuild its distribution. Run all
   84 maintained browser stages (42 per pinned engine), including the inherited
   66 stages, all current focused families, and the 1,440-condition catalogue
   comparison. Require zero catalogue regressions and independently verify the
   exact source, builds, baselines and complete saved inventory.
2. Generate the 18-specimen report and final PDF books from that same accepted
   evidence. Inspect every one of the planned 72 final PDF pages, record any
   retained diagnostic pages, and verify final PDF/readback/image bindings.
   Earlier PNG observations and the old 64-page review cannot replace this step.
3. Preserve the complete new raw acceptance evidence once and verify its
   recovery. Keep the release records, exact source and distribution identities
   consistent. The 13-file delivery pack is reserved for a formal release or an
   explicit owner request; it is not required for every acceptance exchange.
4. Integrate the accepted candidate into `main`. Prepare the compact shared-Site
   update, preserving the existing Site archive and required routes, then verify
   the deployed artifacts and update both public and private handoff state with
   their final branch and commit identities.

The remaining long-word branches can remain explicit limitations if their
diagnostics and protected output pass that gate. They require separately scoped
implementation work; they are not silently completed by acceptance of these two
bounded A5 repairs.
