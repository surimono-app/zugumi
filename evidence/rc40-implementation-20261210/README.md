# RC40 implementation with interrupted focused verification

The candidate improves bounded A4 ER layouts and sequence headers while
preserving complete source text, authored direction, connection ownership and
readable type. The implementation and source checks are recorded, but the
planned browser focus is **incomplete: 15 of 32 stages completed in Chromium**.
The final source has no completed WebKit stages from this execution. RC39 remains
accepted on `main`; this work is an unaccepted candidate.

The verified implementation source is
[`58d38bc497c5c0bbe0c8b8b29f603e545eb9cde4`](https://github.com/surimono-app/zugumi/commit/58d38bc497c5c0bbe0c8b8b29f603e545eb9cde4),
tree `1bc74a9675675ec8fc290a3231a65d4d557cc5e7`, on
`work/rc40-er-comment-density`. The later records commit adds these records and
clarifies documentation; it does not change the renderer or maintained checks.
Accepted `main` remains `bb6333c9852bd8957ac1d1d25a0fa82acd10684c`.

## Resulting behavior

### Keep ER identifiers and body type on A4

The recovered four-table LR continuation now distributes width according to
each rank's measured content. A long indivisible ACCOUNT identifier remains
complete, while shorter ranks release unused width. The ordinary A4 request
retains approximately 9 pt body type; the separate 10 pt request also fits.

An additional three-table branch stacks type/key content above each record name
and gives the long OPERATOR record more width. OPERATOR stays to the left of
AUDIT_EVENT and DOCUMENT, their vertical order is retained, and the relationship
corridor remains clear. The ordinary request keeps approximately 9 pt body type
instead of shrinking to about 8.15 pt. Both allocations require measured table
gutters, clear captions and preserved cardinality markers before adoption.

### Give sequence keywords room without moving events

Eligible nested-triple, nested-caption and narrow-critical A4 headers can move
their existing condition and background below an enlarged keyword tab, within
the available space before the first event or nested frame. Events and physical
type stay unchanged.

For the narrow critical specimen, a further bounded operation extends the
frame's left boundary into its unused gap and moves the tab and keyword with
it. The right boundary, activation, participant columns, messages and conditions
stay in place. The preceding lifeline remains outside the frame. The measured
tab/activation contacts decrease from two to zero on A4.

Unknown geometry, altered source ownership, changed paint, insufficient space
or a failed write makes the transaction restore its original SVG. Fixed layouts,
explicit settings and unsupported structures retain their protected behavior.
The earlier comment-density and same-row-heading repairs remain integrated.

## Measurements from completed stages

All values in this table are from the final source's completed **Chromium**
stages. Width, height and type are physical points. Four-table and joint-header
comparisons use accepted RC39. The incremental three-table and activation-only
comparisons use the explicitly unaccepted RC40 checkpoint
[`4b1ca871fca5d8a34eb637a7e1d45376a435ac37`](https://github.com/surimono-app/zugumi/commit/4b1ca871fca5d8a34eb637a7e1d45376a435ac37).
That checkpoint supplements the accepted and historical comparisons.

| Representative condition | Completed Chromium measurement |
| --- | --- |
| Four-table A4, ordinary type | Width 630.01 → 509.49 pt; body 8.00 → 9.00 pt |
| Four-table A4, 10 pt minimum | Width 763.52 → 509.49 pt; body 10.00 → 10.00 pt |
| Plain three-table A4, ordinary type | Width 510.24 → 492.08 pt; body 8.15 → 9.00 pt |
| Plain three-table A4, 10 pt minimum | Width 612.12 → 509.49 pt; body 10.00 → 10.00 pt |
| Nested-triple A4 keyword inset | -6.956 → 3.000 pt |
| Nested-caption A4 keyword inset | -2.133 → 3.000 pt |
| Reduced-scale A4 keyword inset | -1.700 → 2.119 pt |
| Critical A4 activation clearance | Contacts 2 → 0; drawing dimensions and type unchanged |
| Retained A5 comment-density improvement | Height 335.91 → 235.10 pt; maximum comment rows 8 → 5 |

[Selected measurements](selected-measurements.json) preserve thirteen
representative before/after pairs, their 26 exact SVG files, requests, source
identities, type and gutter measurements, fit outcomes and diagnostics. These
selected drawings are not a complete release proof set.

## Verification status

| Check | Recorded result |
| --- | --- |
| Lint and TypeScript checking | Passed; inherited 26 warnings and 22 informational diagnostics remain |
| Bun source tests | 939 passed; 21,232 assertions; no failures |
| Build and shipping-byte audit | Four shipping JavaScript files verified |
| Focused Python methods | 144 passed; no failures, errors or skips |
| Planned browser focus | **Interrupted; 15 / 32 stages completed** |
| Completed-stage observations | 504 public conditions and 608 direct controls, Chromium only |
| Independent audit of completed stages | Passed for the 15 completed stages and their saved bytes; no whole-focus approval |
| Saved-image inspection | 11 actual Chromium PNGs inspected and hash-bound |
| Final-source WebKit focus | Pending |
| Full 82-stage release gate, catalogue and proof PDFs | Pending exchange 2 |

The maintained full-focus reader was not run to a successful result, and its
32-stage requirement was not weakened. A separate
[completed-stage audit](completed-stage-audit.json) uses the maintained source,
input and family readers to check only the finished prefix. It records
`plannedFocusComplete: false` and `completeAcceptance: false`. The unfinished
sixteenth stage is excluded; an interrupted stage has neither a recorded pass
nor an established assertion failure.

| Completed Chromium family | Public conditions | Direct controls |
| --- | ---: | ---: |
| er-comment-density | 11 | 32 |
| er-comment-branch | 33 | 91 |
| sequence-same-row-headings | 36 | 141 |
| sequence-nested-keyword-tabs | 90 | 108 |
| er-authored-width-limits | 12 | 0 |
| er-rank-width | 22 | 26 |
| er-plain-branch-width | 24 | 28 |
| sequence-critical-activation-clearance | 19 | 34 |
| sequence-scaled-clearance | 48 | 21 |
| er-horizontal-clearance | 24 | 21 |
| sequence-keyword-tab-clearance | 24 | 20 |
| sequence-self-label-variants | 48 | 17 |
| er-identifier-clearance | 24 | 19 |
| er-unbroken-padding | 24 | 13 |
| er-four-table-fit | 65 | 37 |
| **Completed-stage total** | **504** | **608** |

The [source checks](source-checks.json) and [focused Python record](focused-python.json)
belong to the same final implementation source. The maintained current Python
selection contains 1,057 methods out of 1,104 discovered methods, with the same
47 historical exclusions. Only the 144 relevant methods were executed here.

## Representative images

The [visual review](visual-review.json) identifies each actually viewed image
and its observation. These are saved digital drawings, not proof PDFs or
physical-print acceptance.

### Plain three-table A4 layout

![Plain three-table A4 layout retaining ordinary body type](selected/plain-branch-rank-width/chromium-A4-after.png)

### Four-table A4 layout at a 10 pt floor

![Four-table A4 layout at the requested 10 pt floor](selected/nonuniform-rank-width-floor10/chromium-A4-after.png)

### Critical tab clear of the activation

![Critical tab and unchanged activation separated on A4](selected/critical-activation-clearance/chromium-A4-after.png)

## Remaining limits

The three-table and four-table A5 cases still overflow when the complete
identifiers, rank widths, marker corridors and retained type cannot fit the
paper body. The narrow-critical A5 case still has two tab/activation contacts.
Those controls remain visible; A4 success does not establish A5 feasibility.

Very long indivisible LR identifiers can still exceed paper width. The public
`paper.overflow` diagnostic reports physical size and overflow. The focused
width-limit receipt additionally records the retained font floor and the
nonoverlapping LR-rank model used for its measured bound. This does not establish
that every possible alternative presentation is impossible.

## Recovery and interrupted execution

The original remote work head and interrupted local implementation were
inspected before integration. The original checkout and its thirteen pending
files remain preserved. A separate 26-stage run passed at the intermediate
source `4b1ca871...`; those results are not counted as final-source results.

On the final source, the first browser attempt stopped on a saved-SVG navigation
timeout, and the second stopped when a Chromium page crashed. The exact SVG
subsequently reopened and the second affected family passed a separate
diagnostic run, but the original causes remain unestablished. Those failed and
diagnostic counts are excluded. Their details are retained in
[attempt 1](interrupted-focus-1.json), [navigation diagnosis](navigation-diagnosis.json)
and [attempt 2](interrupted-focus-2.json).

Identical Zugumi dependency caches were consolidated only after byte, mode and
source-state comparisons. Intermediate evidence was moved to disk after every
byte was checked. These were storage mitigations, not proof of a browser-crash
cause. The third run then completed fifteen stages. Its wait tool was aborted
and the process was no longer available; the original receipt was left unchanged.
[Attempt 3](interrupted-focus-3.json) records that interruption separately.

The unchanged project-reference ZIP and all 1,518 members were verified. No new
fixed-asset upload is required. Earlier `rc40-work`, `rc40-resumed-work` and
`rc40-boundary-work` evidence retains its original source and scope.

This directory preserves selected evidence in Git. The
[origin record](record-origin.json) identifies the complete raw output in the
transient workspace; it is not presented as a durable public archive. No
thirteen-file delivery pack was generated.

## Next exchange

1. Check the recorded work-branch head and available disk and memory. Freeze the
   selected source, rebuild and pass the maintained source gates, including all
   1,057 current Python methods. Refresh the private Site preparation's source
   linkage when the selected commit differs from `58d38bc...`, even if renderer
   bytes are unchanged.
2. Run all 82 stages on that frozen candidate, including the incomplete focus
   coverage and all 66 inherited stages. The 360 manuscripts on two papers and
   two engines total 1,440 catalogue conditions already included in the plan.
   A separate repeated 32-stage run is unnecessary if the full gate completes.
3. Independently validate the complete receipts and inspect all 64 proof pages
   for sixteen specimens, two papers and two drawing engines.
4. Complete compact Site preparation, immutable archive delivery and historical
   route checks. Verify response bodies, MIME types, range behavior, redirects,
   links and expanded size before publication. The private preparation currently
   has 17 offline unit methods and source-plan linkage checked; actual accepted
   preparation and publication remain pending.
5. Advance `main` and update the shared Site only after the complete gate passes,
   then record both repositories' exact remote heads.

One further exchange is the planning estimate for the current bounded repairs'
acceptance and publication, conditional on a stable execution environment and
the full regression results. Extending the residual A5 layouts is estimated at
another two to four exchanges, for approximately three to five exchanges in
the near-term scope. Broader layout changes may alter that estimate.

The resumed exchange has 125.7 minutes of measured work at record
preparation, starting at `2026-12-09T14:55:20Z`. Earlier sessions are excluded.
