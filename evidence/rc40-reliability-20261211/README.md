# RC40 relationship rollback and browser failure evidence

This implementation keeps an ER drawing recoverable when a relationship path
changes during a write or later geometry measurement. It also preserves the
original browser-check failure when setup or cleanup fails, and adds a bounded
standalone diagnostic for the earlier WebKit stop.

The tested implementation is **`1b03ebc851294c26ebe2e6ef7e059ce52c4a52ec`**,
tree **`77ca4744b5861126e82857155be0e3c014e2824f`**. Its current-source gates and
one fresh 36-stage implementation focus passed. **RC40 remains unaccepted:**
the complete 86-stage run, 1,440 catalogue conditions, 80 final PDF pages,
main integration and shared Site publication remain pending.

The commit containing these records also clarifies the diagnostic deadline's
process-group scope in its guide. That clarification changes documentation
only. Runtime code, maintained tests, fixtures and shipping JavaScript remain
those of the tested implementation. Do not relabel the earlier execution with
the later records/documentation commit SHA.

## Resulting behavior

- **ER transactions:** fault injection demonstrated that the preceding code
  could accept an in-bounds relationship shortened during its `d` write or a
  later record measurement. The renderer now checks the written path and
  retains its intended geometry snapshot through contact checks and the final
  viewBox write. Either corruption restores the preceding SVG and root
  attributes. The normal layout algorithm, typography and supported topology
  are unchanged.
- **Browser resource ownership:** each acquired driver, browser, context,
  consumer page and temporary directory receives cleanup from that point.
  Later cleanup errors cannot replace the original operation failure or skip
  enclosing cleanup. The original traceback remains visible, with secondary
  cleanup failures recorded as exception notes. A cleanup-only failure still
  fails the check.
- **Failure diagnosis:** `scripts/diagnose_er_density.py` invokes the existing
  density producer once. It retains native browser stderr, exact inputs,
  strict environment identity and shared-host resource observations. Failed
  runs retain their traceback and final input inventory. It does not retry or
  supply stages to release acceptance.

See the maintained [cleanup guide](../../docs/browser-resource-lifecycle.md),
[diagnostic guide](../../docs/er-density-diagnostics.md) and
[ER comment-branch contract](../../docs/er-comment-branch-fit.md).

## Executed checks

| Check | Actual result | Scope |
| --- | --- | --- |
| Lint and TypeScript | Passed | Existing lint notices remain: 26 warnings and 22 infos; no fixes were applied by the check |
| Bun | 972 tests, 21,357 assertions, 0 failures | Tested implementation |
| Current-source Python | 1,265 successful methods from 1,312 discovered | Includes the 19 new lifecycle and 40 new diagnostic methods; do not add those 59 again |
| Build and bundle audit | Four shipping hashes matched; audited shipping bytes identical | Built from the identical prepublication tree and verified against the published implementation |
| Frozen browser focus | 36/36 stages, 1,224 public conditions, 1,588 direct/flow controls | 18 stages, 612 conditions and 794 controls in each pinned engine |
| Independent focus readback | 1,707 frozen inputs and 6,245 saved files verified | 1,644 source inputs; all ten historical builds, accepted RC39 and both unaccepted checkpoints retained |
| Representative images | 44 PNGs actually opened and inspected | 36 producer PNGs and 8 supplementary reopens of saved joint-sequence SVGs |
| Normal-output comparison | 77 candidate-after measurements exact; 26 PNG pairs byte/pixel exact | Old source0c68 versus source1b03; documented metadata exclusions and generated-ID correspondence |
| Intentional WebKit deadline | One producer stopped at 5.008 seconds, wrapper exit 124; failure evidence retained | Expected failure path; owned live processes were absent at exit and over the following five-second observation window |

The 47 declared historical Python methods still require ten unavailable
original inputs. They were excluded, not passed. The normal source gate keeps
their identifiers and reasons intact. The six component browser smoke cases
use the new resource helper with the earlier renderer; their report preserves
that qualification. The 36-stage focus provides the separate current-renderer
browser result.

The successful focus started at `2026-12-10T22:48:05.706674+00:00` and finished
at `2026-12-10T23:14:37.932082+00:00`, without automatic retry or any passing
prefix imported from an earlier attempt. Independent readback completed at
`2026-12-10T23:16:29.972408+00:00`. Read
[summary.json](summary.json), [focused-verification.json](focused-verification.json)
and [source-gates-summary.json](source-gates-summary.json) for exact identities.

## Existing geometry remains intact

The comparison separates unchanged RC39 `before` controls from the old/new
RC40 `after` results. All 77 candidate-after measurement records are exact after
excluding only declared execution/file metadata and corresponding generated
node IDs. Their numeric difference count is zero. All 26 saved after PNG pairs
have identical bytes and decoded RGBA.

SVG bytes are not universally identical. After generated-ID correspondence,
49 after SVGs are exact; 28 retain separately documented, mathematically proved
axis-aligned straight-cubic control-point differences. The comparison does not
call those bytes identical. No unexplained XML difference was found. Two
WebKit RC39 before controls retain 20 small divider-bound differences, with
maximum absolute difference `0.00000678168362355791`; those baseline values are
not folded into the exact after result. See the
[comparison summary](normal-output-comparison/normal-output-comparison-summary.json)
and [method](normal-output-comparison/normal-output-comparison-method.md).

The representative A5 comment-height reduction below is existing RC40 behavior
retained by this patch, not a new reduction introduced by the path guard.
Chromium keeps the width and physical type while the saved SVG height changes
from 335.90625 pt in RC39 to 235.1015625 pt in RC40, about 30.01%. Both engines'
A4 before/after PNGs are identical for this example.

| Accepted RC39, A5 | Current RC40, A5 |
| --- | --- |
| ![RC39 A5 comment example](selected-images/er-comment-density/chromium/reduced-A5-before.png) | ![RC40 A5 comment example](selected-images/er-comment-density/chromium/reduced-A5-after.png) |

The sequence reviews cover scale-0.75 self calls, same-row participant headings,
nested tabs and saved joint triple/caption cases in both engines and papers.
They found no new blocking visual problem in the selected images. Small type,
multiline comments and browser-specific spacing remain visible. Representative
PNG review does not substitute for the 80-page final PDF review.

## What the earlier crash and deadline observation establish

The previous full acceptance at source0c68 stopped after 43 passed / 44 recorded
stages with `Page.evaluate: Target crashed`. Its terminal failure remains failed
and cannot resume. Its original transient raw directory was absent on this
host. No result here supplies that run with missing stages or establishes its
crash cause.

On the restored host, the unchanged old source passed a standalone WebKit
density target and all 11 density conditions / 32 direct controls. The new
source passed its separate target diagnostic and the full implementation focus.
Those successes do not prove that the resource helper fixed the old native
crash or establish an out-of-memory cause.

A separate intentional five-second deadline used the unmodified tested
implementation once. It retained `status: failed`, `passed: false` and exit 124,
along with stderr, resource samples, traceback and unchanged final inputs.
The observer recorded a native browser in a different process group from the
producer. Playwright's driver performed its shutdown; the observer sent no
cleanup signals. No owned live process remained in the observed exit/five-second
window. This is one measured path, not a guarantee covering every detached
browser, timeout timing or driver failure. The diagnostic directly signals its
producer group and does not itself track every separate browser group.

[The deadline review](deadline-observation/deadline-contract-review.json) and
[unaltered observation](deadline-observation/observed-run/observation.json)
preserve that distinction. The saved `plan.json` describes preflight and reports
zero executions at that earlier point; the observation records the actual one
wrapper and one producer execution, plus the wrapper's environment-before probe.

## Preserved records and next acceptance

`selected-images.json` identifies the 44 inspected PNGs and their 44 source SVGs.
`manifest.json` binds the selected files in this directory. Reliability records
retain their original timestamps and input scope. The small intentional-deadline
observation directory is included as captured. The full 594,973,178-byte focus
and detailed comparison outputs remain external workspace artifacts; this
selected record does not claim their complete durable publication. Original
absolute paths in observations describe that execution, not portable checkout
instructions.

No complete release run, proof book, main advance, Site update or thirteen-file
delivery set was performed. The temporary runtime ZIP was only a regression
input. Exchange 2 must freeze the final source, run the complete maintained gate,
inspect all 80 final pages, preserve successful raw acceptance durably, and only
then integrate main and publish the compact Site with verified historical routes.
The bounded upper-child four-table continuation remains subsequent work.
