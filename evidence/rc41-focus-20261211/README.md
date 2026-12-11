# RC41 first-exchange focused records

RC41 adds an explicit four-table upper-continuation layout while preserving the
authored LR direction, complete records, physical type and the separate-layout
controls. This reading copy records the focused candidate at source `4b6fc7437783950cd97d1006aa7e2996714a8acc`,
tree `9d623ed9a65eca87c99ddd8473de17ff096ed434`. The work remains unaccepted. `completeAcceptance` is false:
the full ninety-stage plan and the ninety-two-page final proof review are pending.
Public main remains accepted RC39 (`bb6333c9852bd8957ac1d1d25a0fa82acd10684c`).

## Confirmed checks

The final source gates passed 982 Bun tests / 21,460 assertions and 1,339 current
Python methods. The 47 locked historical exclusions remain exclusions. Both
Chromium and WebKit passed the new 26-request / 45-direct-control continuation
matrix and the inherited 18-request / 38-direct-control staggered matrix.
Independent saved-evidence readbacks are in `independent-readback/`.

`source-gates/` retains the successful final gate, its actual logs, the Python
selection and source-input inventory. The driver is in `driver/` and is hash-bound
by the gate. Original execution paths remain in these receipts as provenance;
they are not required restoration destinations.

## Representative drawings

`figures/` contains the exact A5 / requested 10 pt control and after SVG/PNG from
each drawing engine, plus the original manuscript. Both control and after were
rendered by the same RC41 candidate; the control uses the separate policy, and
the after drawing uses the explicit continuation policy. The separate frozen
RC40 previous phase remains in the raw matrices. Do not relabel the RC41 control
as an RC40 rendering.

The summary retains actual dimensions, minimum measured type and diagnostics.
Both nominated after results fit; a fitting result does not establish complete
release acceptance or the absence of every possible visual contact. The visual
receipt records the three PNGs actually opened by the reviewer. No formal proof
book was generated, and no physical-printer or native macOS check is claimed.
The runtime review is a timestamped focused review; later source-gate results
do not turn its earlier intermediate checks into new executions.

## Recover the complete raw evidence

Immutable archive branch: `archive/rc41-focus-4b6fc743-20261211`. Always retrieve the exact commit
`6f4a0d294880b9e39e60ac5d84aceaccbc76a277`, rather than trusting a later branch resolution.
Its [scope](https://raw.githubusercontent.com/surimono-app/zugumi/6f4a0d294880b9e39e60ac5d84aceaccbc76a277/SCOPE.md),
[manifest](https://raw.githubusercontent.com/surimono-app/zugumi/6f4a0d294880b9e39e60ac5d84aceaccbc76a277/manifest.json),
[object inventory](https://raw.githubusercontent.com/surimono-app/zugumi/6f4a0d294880b9e39e60ac5d84aceaccbc76a277/publication.json) and
[restorer](https://raw.githubusercontent.com/surimono-app/zugumi/6f4a0d294880b9e39e60ac5d84aceaccbc76a277/restore.py) are public.

Download every archive object listed by `publication.json`, plus that inventory
itself, under the same relative paths. Compare the identities recorded there
and pin the manifest SHA256 below from `raw-evidence/publication-reference.json`:

```text
ed71cb9481bb806ac9647fcc8d8bf3e73a309c7ecbd536e4ce57887a26099e40
```

Then run the downloaded standard-library restorer in a fresh directory:

```sh
python -B <download>/restore.py --archive <download> \
  --manifest-sha256 ed71cb9481bb806ac9647fcc8d8bf3e73a309c7ecbd536e4ce57887a26099e40 \
  --output <fresh-restored-directory> --receipt <external-receipt.json>
```

The archive restores 2,286 files / 354,123,587
original bytes across 90 selected input namespaces. Final
drawings and matrices are under `final/`, four shipping files under `runtime/`,
and failed/superseded attempts under `history/`. Failed and historical passes
are not combined with final checks. The first source gate's single stale test
expectation failure remains visible there.

All 19 public objects were downloaded and reread. The HTTP
receipt records 31 GET/HEAD/Range checks; the physical restoration receipt records
all files restored, reread and compared with the originals. These integrity
checks preserve evidence; they do not accept a release. The embedded generic
raw-archive README has RC40 release examples: apply its integrity/restoration
instructions with the focused scope above, not its RC40 acceptance assumptions.

The `preparation/` namespace contains an undeployed RC40 compact Site candidate
and RC41 adapter plans. It is separate from the status-only Site update and does
not establish managed preview, production delivery or capacity recovery.

## Next acceptance

Use the immutable source's `docs/rc41-acceptance.md` and `scripts/reproduce_rc41.py`.
Freeze the source and all report/reader inputs before the full run, keep all
ninety stages and both catalogue baselines, and inspect the ninety-two physical
proof pages at their saved sizes. An overflow receives a diagnostic page; it
must not be made to fit by shrinking. Only that complete acceptance can support
promotion to main and a renderer update on the shared Site.
