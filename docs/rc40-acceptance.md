# RC40 candidate and acceptance plan

RC40 integrates ER comment-width allocation with vertical layout, repairs
eligible self-calls at placement scale 0.75 without staggering headings,
extends keyword-tab clearance to supported nested frames, and fits bounded
authored-LR ER branches with two or three leaves at the requested type floor.
The resumed implementation also protects row-dependent character paint,
clears ordinary-size keywords on eligible reduced-scale self-call drawings,
and admits LR branches with optional attribute comments. Saved nested-tab
measurements are bound to the actual keyword coordinates and physical scale.
The latest implementation additionally places an existing condition and its
paper background below an enlarged keyword tab when the unchanged header has
room, and tries nonuniform widths for a bounded comment-free four-table LR
continuation. An additional two-rank, three-table branch can keep its ordinary
A4 type, and an eligible critical frame can clear its unchanged activation by
using measured room to its left. RC39 remains accepted.
Exchange-1 focused results are not complete release acceptance.

## Candidate behavior

| Area | Implementation and evidence |
| --- | --- |
| ER comment rows and page height | [Design](er-comment-density.md); allocate width before height expansion |
| Same-row self-call clearance | [Design](sequence-self-label-clearance.md); grow headings above their existing bottom |
| Broader and nested keyword tabs | [Design](sequence-keyword-tab-clearance.md); retain source and frame membership |
| Joint condition and keyword placement | [Design](sequence-joint-header-clearance.md); stay before the first event and nested frame |
| Nonuniform ER rank widths | [Design](er-rank-width.md); retain A4 body type and authored LR direction |
| Plain LR branch allocation | [Design](er-plain-branch-width.md); retain ordinary or requested type and the original relationship corridor |
| Critical frame and activation | [Design](sequence-critical-activation-clearance.md); preserve event positions and the frame's right boundary |
| Authored-LR ER branches | [Design](er-comment-branch-fit.md); reflow only a supported wrapped candidate |
| Focused measurements | [Current exchange-1 record](../evidence/rc40-implementation-20261210/README.md); selected drawings and build identities |
| Earlier focused measurements | [Historical resumed-work record](../evidence/rc40-resumed-work/README.md); retained under its original source and verification scope |

Unknown geometry or an unexpected change to text, ownership, time coordinates,
marker paint or the surrounding drawing makes the repair decline and restore
its input. Fixed layout and explicit settings remain controls. A long indivisible
identifier can still exceed paper width. The public `paper.overflow` diagnostic
reports the physical drawing size and overflow. The focused width-limit receipt
and report additionally state the retained font floor and nonoverlapping
LR-rank model used for the measured bound. That bound does not prove that every
alternative presentation is impossible.

## Full gate prepared for exchange 2

`scripts/reproduce_rc40.py` defines **82 ordered stages**: all 66 inherited RC39
stages plus these eight families in Chromium and WebKit.

| New family | Public API conditions per engine | Direct controls per engine |
| --- | ---: | ---: |
| ER comment density | 11 | 32 |
| ER comment branch | 33 | 91 |
| Same-row participant headings | 36 | 141 |
| Nested keyword tabs | 90 | 108 |
| Authored-LR width limits | 12 | 0 |
| Nonuniform ER rank widths | 22 | 26 |
| Plain LR branch width | 24 | 28 |
| Critical frame and activation | 19 | 34 |

The eight families contain 247 public requests and 460 direct controls per
engine. The original six retain 204 public requests and 398 direct controls;
the two incremental families add 43 public requests and 62 direct controls.
The same-row direct total includes 84 heading transactions, 38
post-heading keyword transactions and 19 ordinary-keyword transactions. The
nested-tab total includes 25 tab controls and 83 joint header controls. The
branch total includes 32 two-leaf, 40 three-leaf, eight mixed-record and eleven
mixed-table transactions. Older focused receipts keep their historical counts
and cannot authorize this expanded contract.

The inherited catalogue stages each render 360 manuscripts on A4 and A5:
**1,440 total browser/paper conditions**. They use the accepted RC39 catalogue
receipts. Every inherited focused stage keeps its original RC29–RC38
comparison distribution. Replacing all baselines with RC39 loses coverage.

The two incremental families compare against public work commit
`4b1ca871fca5d8a34eb637a7e1d45376a435ac37`. This is an explicitly unaccepted
RC40 checkpoint, not a replacement for RC39 or any historical baseline. It
preserves the earlier joint-header and four-table improvements while testing
the additional changes. Rebuild it in a separate clean checkout with Bun
1.3.14 and its frozen dependency lock. Copy its four shipping JavaScript files
to a separate read-only distribution and verify every hash against
`CHECKPOINT_JS` in `scripts/reproduce_rc40.py`. Set
`ZUGUMI_RC40_CHECKPOINT_DIST` to that directory. The unchanged fixed asset ZIP
continues to contain RC29–RC38 only; it does not need a new upload.

Commit the reviewed source, run lint/type checking/Bun tests, build and audit
the distribution, and execute the maintained
[current-source Python selection](python-source-checks.md). Regenerate that
selection after test changes, retaining the same 47 historical exclusions.
The complete selected Python execution belongs to exchange 2.

Use fresh output directories outside the source checkout, including after
resolving symlinked parents. Configure absolute source, asset, accepted
reference and result paths, then run:

```sh
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/check_python_source.py \
  --source "$ZUGUMI_SOURCE" \
  --selection "$ZUGUMI_SOURCE/scripts/python-source-selection.json" \
  --output "$ZUGUMI_RESULTS/python-source-checks.json"
python scripts/package_runtime.py "$ZUGUMI_RESULTS/zugumi-runtime-rc40.zip"
python scripts/reproduce_rc40.py \
  --previous-dist "$ZUGUMI_RC39_DIST" \
  --checkpoint-dist "$ZUGUMI_RC40_CHECKPOINT_DIST" \
  --previous-catalogue-dir "$ZUGUMI_SOURCE/evidence/rc39/acceptance-2" \
  --rc38-regression-dist "$ZUGUMI_ASSETS/baselines/rc38/dist" \
  --rc37-regression-dist "$ZUGUMI_ASSETS/baselines/rc37/dist" \
  --rc36-regression-dist "$ZUGUMI_ASSETS/baselines/rc36/dist" \
  --rc35-regression-dist "$ZUGUMI_ASSETS/baselines/rc35/dist" \
  --rc34-regression-dist "$ZUGUMI_ASSETS/baselines/rc34/dist" \
  --rc33-regression-dist "$ZUGUMI_ASSETS/baselines/rc33/dist" \
  --rc32-regression-dist "$ZUGUMI_ASSETS/baselines/rc32/dist" \
  --rc31-regression-dist "$ZUGUMI_ASSETS/baselines/rc31/dist" \
  --rc30-regression-dist "$ZUGUMI_ASSETS/baselines/rc30/dist" \
  --rc29-regression-dist "$ZUGUMI_ASSETS/baselines/rc29/dist" \
  --runtime "$ZUGUMI_RESULTS/zugumi-runtime-rc40.zip" \
  --output "$ZUGUMI_RESULTS/acceptance-rc40"
python scripts/make_rc40_report.py \
  --evidence "$ZUGUMI_RESULTS/acceptance-rc40" \
  --output "$ZUGUMI_RESULTS/review-rc40" --pdf
```

The order of repeated `--browser` options does not change the maintained plan:
requesting both engines always uses Chromium followed by WebKit, with duplicate
options removed. A complete run therefore retains the exact required stage
order regardless of CLI option order.

The runtime archive is a temporary regression input, not a recurring delivery
pack. One engine or `--only` can aid development but cannot produce complete
acceptance. The report reader rejects incomplete or stale source-bound receipts.
The report requires all eight families, including joint nested headers and
nonuniform ER rank widths. Its specimen inventory determines the proof-page
count: each paper contains one current page per specimen and drawing engine.
The current sixteen specimens produce thirty-two pages per paper and
sixty-four pages across A4 and A5.
Inspect every generated PDF page before recording visual approval; generation
does not establish inspection.

## First-exchange verification

`scripts/run_rc40_focus.py` selects 32 related stages from the maintained
82-stage plan. It includes the new rank-width, plain-branch and critical-frame
comparisons plus the affected historical branch and four-table comparisons.
The accepted, historical and unaccepted-checkpoint roles remain distinct.
The catalogue is not selected.
`scripts/verify_rc40_focus.py` independently requires the exact ordered focus,
committed source, frozen build, all ten fixed historical inputs, saved output
hashes, all four checkpoint shipping files and the additional joint header,
plain-branch and critical-frame controls. Neither script authorizes
complete release acceptance. Historical evidence and its earlier runners are
retained unchanged.

## Publication boundary

Exchange 1 publishes an unaccepted work branch and concise evidence. Exchange 2
may advance `main` only after the entire frozen-source gate passes without
regressions. Site publication additionally needs a measured compact payload and
a verified route migration. Preserve original bytes and required content types
before removing deployment files. The thirteen-file delivery pack is not part
of this cycle. This first exchange does not update the shared Site; its current
accepted renderer remains RC39. Native macOS and physical printing remain
separate checks.
