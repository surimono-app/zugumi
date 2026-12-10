# Resume a frozen RC40 acceptance run

A long browser acceptance run can outlive its execution session. The RC40 full
runner can continue an interrupted run after independently checking every
completed stage. This changes how the 86 stages are scheduled; it does not
reduce the plan or treat partial execution as release acceptance.

## Start and continue

Start from a clean, committed source checkout with the audited distribution,
runtime ZIP, all pinned comparison distributions and strict browser/font
environment. Use the complete command documented in
[the RC40 acceptance plan](rc40-acceptance.md). The first invocation needs a new
evidence directory. Add `--max-stages 10` to pause after at most ten newly
completed stages in that invocation. The limit is optional; it never changes
`requiredStages` or `selectedStages`.

Run the same command again with `--resume`, the same `--output`, and the same
source and input paths. `--max-stages` may be changed or omitted between
invocations because it controls scheduling only. The exact source commit and
tree, complete commands, baseline roles, input names and bytes, and measured
execution environment must remain identical.

| Process exit | Receipt | Meaning |
| --- | --- | --- |
| `75` | `status: "paused"`, `passed: false`, `completeAcceptance: false` | A requested boundary pause; continue with `--resume` |
| `0` | `status: "passed"`, `passed: true`, `completeAcceptance: true` | All 86 stages completed; run the original independent acceptance reader before publication |
| `130` | `status: "interrupted"` | An interrupted invocation; the unfinished stage may be preserved and retried |
| Other nonzero exit | Failure or refused preflight | Inspect the error; a recorded failed check requires a new run |

`--resume` and `--max-stages` require the complete two-browser RC40 plan. They
cannot be combined with `--only` or a single browser. Older receipts without the
new protocol cannot be resumed. A change to source, dependencies, runtime,
baselines or environment requires a fresh directory and a full run from stage
one. Historical completed stages are never copied into a new source's result.

## What continuation verifies

Before a resumed producer starts, the executor compares the recorded Git
commit and tree with the clean checkout. It rehashes the complete source/build,
runtime and baseline input inventory and reconstructs the same ordered
commands. It also measures the actual strict Chromium and WebKit versions,
Japanese font faces and font bytes, browser distribution bytes, Python,
Playwright, Pillow, Bun, font matching tool, explicit dynamic-library overrides,
and relevant execution settings such as the browser timeout and locale.
Process IDs, timestamps and transient browser profiles are not environment
identities.

Completed stages must be a contiguous prefix. Every saved receipt, SVG,
measurement and log is checked against its recorded hash. The original generic
receipt check and the release's original semantic stage validator both run
again. A missing, changed, undeclared or linked file refuses continuation.
Completed stages are not executed again when these checks succeed.

An unfinished stage is rerun with its original command. Its declared output
files and log are first copied outside the accepted evidence directory and
read back by hash. A small external transaction journal permits recovery if the
continuation itself is interrupted. Only those preserved bytes are removed;
completed files in shared directories remain. Empty directories owned by the
unfinished stage are removed so producers requiring a fresh directory can run.
Unknown files are not silently assigned to the unfinished stage.

A stable sibling lock uses a kernel `flock`, and the producer process inherits
the same open file descriptor. A surviving producer prevents another executor
from taking ownership even when process IDs are not visible across execution
sessions. The lock inode is retained after use. The protocol requires a POSIX
host supporting this lock and the same local filesystem for atomic receipt
replacement.

## Evidence and interruption history

The final accepted directory retains the existing exact inventory contract:
`acceptance.json` plus the union of every successful stage's `filesSHA256`.
Execution history is recorded inside `acceptance.json`; lock files, preserved
unfinished outputs, recovery journals and interrupted receipt-write candidates
remain beside that directory. Keep those sibling records as interruption
history when preserving a raw run. They are not additional successful stages.

The completed-evidence reader reconstructs the recorded commands from the
current stage builder, checks the resume history against the actual completed
prefixes, and still requires all 86 original semantic stage checks and exact
saved-file inventory. Browser acceptance remains separate from native macOS
WKWebView and physical-printer validation.
