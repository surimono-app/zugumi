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
using measured room to its left. A bounded A5 critical repair also lowers the
keyword tab and frame top clear of the first marker while preserving the
condition, its paper background and all event coordinates. A separate
compound-key ER fallback spends height to retain ordinary or requested type on
A5 after the ordinary column layout refuses. The latest candidate adds an
explicit staggered policy for a long plain three-table LR branch on A5 and
source-bound width explanations for refused separate-rank attempts. RC39 remains accepted.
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
| Compound-key LR branch | [Design](er-compound-key-branch.md); fit A5 after column refusal while preserving complete keys and identifiers |
| Explicit staggered LR branch | [Design](er-staggered-branch.md); spend height while preserving LR center order, side ports and physical text floors |
| Refused ER width budget | [Design](er-width-budget.md); bind measured table, word, caption and marker widths to actual refused and restored SVGs |
| Critical frame and activation | [Design](sequence-critical-activation-clearance.md); preserve event positions and the frame's right boundary |
| Authored-LR ER branches | [Design](er-comment-branch-fit.md); reflow only a supported wrapped candidate |
| Focused measurements | [Current exchange-1 record](../evidence/rc40-staggered-20261210/README.md); selected drawings and build identities |
| Earlier A5 measurements | [Previous A5 candidate record](../evidence/rc40-a5-20261210/README.md); retained at its original source identity |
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

When a browser producer stops before writing a receipt, preserve that failed
run and use the [standalone ER density diagnostic](er-density-diagnostics.md)
to collect native stderr, source/input hashes and shared-host observations.
Its passes never resume a terminal failure or contribute to full acceptance.
The shared [browser resource cleanup](browser-resource-lifecycle.md) retains
the original setup/rendering error when a later cleanup operation also fails.

`scripts/reproduce_rc40.py` defines **86 ordered stages**: all 66 inherited RC39
stages plus these ten families in Chromium and WebKit.

The full runner supports [verified interruption recovery](acceptance-resume.md).
`--max-stages N` pauses only at a completed-stage boundary with exit code 75;
`--resume` continues the same committed source, inputs, environment and complete
86-stage plan after rechecking its saved prefix. A pause remains incomplete.
Older receipts and a changed source must start again from stage one.

| New family | Public API conditions per engine | Direct controls per engine |
| --- | ---: | ---: |
| ER comment density | 11 | 32 |
| ER comment branch | 33 | 95 |
| Same-row participant headings | 36 | 141 |
| Nested keyword tabs | 90 | 108 |
| Authored-LR width limits | 12 | 0 |
| Nonuniform ER rank widths | 22 | 56 |
| Plain LR branch width | 24 | 58 |
| Critical frame and activation | 24 | 71 |
| Compound-key ER branch | 32 | 31 |
| Explicit staggered ER branch | 18 | 38 |

The ten families contain 302 public conditions and 630 direct or flow controls
per engine. The two width families retain their original layout controls and
each add 30 diagnostic measurement/rollback controls. The new staggered family
retains three observations per condition: accepted RC39, the current separate
policy and the requested current policy. Those observations do not inflate the
condition count. Its protected settings compare against the current separate
policy so that unrelated improvements since RC39 cannot mask a regression.
The same-row direct total includes 84 heading transactions, 38
post-heading keyword transactions and 19 ordinary-keyword transactions. The
nested-tab total includes 25 tab controls and 83 joint header controls. The
branch total includes 34 two-leaf, 42 three-leaf, eight mixed-record and eleven
mixed-table transactions. The critical family separately verifies 34 A4 and
37 compact A5 transactions. The compound-key family verifies 28 direct
transactions and three full-adapter ordering controls. Older focused receipts
keep their historical counts and cannot authorize this expanded contract.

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
`ZUGUMI_RC40_CHECKPOINT_DIST` to that directory.

The compound-key family additionally compares against public work commit
`65378d1f1452d66067fae2e9f27baa8ddf956345`, with the separate role
`rc40-pre-a5`. Rebuild that exact source with the same pinned toolchain and
verify its four shipping files against `PRE_A5_JS`. Set
`ZUGUMI_RC40_PRE_A5_DIST` to its separate distribution. The complete runner
requires `--pre-a5-dist`; both focused tools require `--pre-a5`. Neither new
input can substitute for the earlier checkpoint, accepted RC39, or RC29–RC38.
The unchanged fixed asset ZIP continues to contain RC29–RC38 only; it does not
need a new upload.

The recovered 82-stage acceptance and 64-page review at `65378d1` remain
historical evidence for that exact source and its recorded build hashes.
Their original runners and receipts are retained under that commit. They do
not authorize this expanded 86-stage source or its 80-page proof review; the
current readers reject the old plan and source identities.

Commit the reviewed source, run lint/type checking/Bun tests, build and audit
the distribution, and execute the maintained
[current-source Python selection](python-source-checks.md). Regenerate that
selection after test changes, retaining the same 47 historical exclusions.
Repeat the selected execution on the final frozen source during exchange 2.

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
  --pre-a5-dist "$ZUGUMI_RC40_PRE_A5_DIST" \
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
The report requires all ten families, including joint nested headers,
nonuniform ER rank widths, the compound-key A5 fallback and the explicit
staggered branch. Its specimen inventory determines the proof-page
count: each paper contains one current page per specimen and drawing engine.
The current twenty specimens produce forty pages per paper and
eighty pages across A4 and A5. The complete 80-page visual review belongs
to exchange 2 and must use the final frozen renderer and current report.
Inspect every generated PDF page before recording visual approval; generation
does not establish inspection.

## First-exchange verification

`scripts/run_rc40_focus.py` selects 36 related stages from the maintained
86-stage plan. It includes the new rank-width, plain-branch, compound-key,
staggered-branch and critical-frame
comparisons plus the affected historical branch and four-table comparisons.
The accepted, historical and unaccepted-checkpoint roles remain distinct.
The catalogue is not selected.
`scripts/verify_rc40_focus.py` independently requires the exact ordered focus,
committed source, frozen build, all ten fixed historical inputs, saved output
hashes, all eight shipping files across both unaccepted checkpoints and the
additional joint header, plain-branch, compound-key, refused-width,
staggered-branch and compact critical-frame controls.
Pass `--pre-a5 "$ZUGUMI_RC40_PRE_A5_DIST"` to both focused tools in
addition to the existing `--checkpoint` input. Neither script authorizes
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

The recovered Site preparation helpers still describe the historical
82-stage / 64-page payload. Before exchange-2 deployment, update their exact
acceptance and report identities, required family and baseline inventories,
proof-page counts and archive route manifests for 86 stages / 80 pages.
Rebuild the compact payload from the newly verified evidence, preserve existing
public route bytes and content types, and rerun preview, production HTTP and
browser checks. An old helper receipt is not current deployment evidence.
