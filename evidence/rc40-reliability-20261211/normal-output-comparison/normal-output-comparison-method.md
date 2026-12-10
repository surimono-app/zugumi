# Comparing normal ER drawings across the RC40 path guard change

The question is whether adding validation after relation-path writes and during
the final geometry audit changes ordinary drawings without injected corruption. This analysis
uses saved outputs from the original `0c68ecfe05fd88a81358f30d7db78bda581e309e`
source and the published candidate `1b03ebc851294c26ebe2e6ef7e059ce52c4a52ec`.
It launches no browser, changes no source, and contributes zero acceptance stages.

## Evidence and scope

`compare_normal_render_outputs.py` accepts two completed producer receipts. It
compares only their `cases` objects. Fault injection, direct controls, and other
test groups remain separate evidence and do not increase the normal-case count.
Every declared SVG and PNG hash is verified against the saved file before use.
The output retains both receipt hashes, candidate and baseline bundle hashes,
strict browser metadata, measurement helper hash, and analysis-tool hash.

The receipt kind, release and baseline versions, baseline bundle hashes,
measurement hash, strict browser metadata, condition count, case ordering,
fixture text and hash, source file, and request must match. Both producers must
have passed with no page errors or external requests. Producer source files
must match their receipts. The `cases()` and `run()` function ASTs must be exact
matches; function locations and source formatting do not affect that check.

The `after` phase compares the old and new RC40 candidates. The `before` phase
compares repeated executions of the identical RC39 baseline and serves as a
control for native rendering nondeterminism. Neither is a replacement for the
second-exchange full acceptance run.

## Comparison order and the meaning of equality

1. **Raw SVG bytes.** This includes generated identifiers and all serialization.
2. **SVG bytes after generated-ID correspondence.** Only unique IDs matching
   `zg-[A-Za-z0-9]+-digits-digits` are mapped to their SVG element ordinal.
   References to the same full token receive the same mapping. Authored IDs,
   whitespace, element order, language, path commands, numbers, styles, markers,
   text, and all other bytes remain unchanged. A distinct XML comparison retains
   element order, attributes, text, tails, comments, and processing instructions.
3. **Measurement values.** Remove only top-level `elapsedMs`, `svgFile`,
   `svgSHA256`, `pngFile`, and `pngSHA256`. Apply the same generated-ID mapping
   rather than dropping owner identities. Compare all remaining values exactly.
   Record every numeric difference, its JSON path, the total difference count,
   and the largest absolute difference. The separate `0.0001` tolerance result
   never turns an inexact comparison into an exact one. All nonnumeric fields
   remain strict, including diagnostics, fixture identities, and requests.
4. **PNG bytes and pixels.** Compare raw PNG bytes, then dimensions and decoded
   RGBA arrays exactly. No pixel threshold, resizing, or color resampling is
   applied. Only cases for which both producers saved PNG files receive this
   evidence; SVG-only cases do not inherit a pixel-equality claim.

## Explicit explanation of differing native straight curves

Some saved native table rules use cubic Bézier commands with randomly selected
collinear control points. The tool does not remove, round, or replace these
commands when deciding SVG equality. Each differing `d` attribute is retained as
a difference with old and new hashes and its element ordinal.

A separate proof accepts only explicit absolute `M` and `C` commands. Using
`Decimal` and no tolerance, it requires the same command sequence, move points,
and cubic endpoints. Both control points of every old and new cubic must lie on
the same horizontal or vertical line and be strictly ordered between the same
start and endpoint. The Bézier convex-combination formula then keeps the entire
curve on that segment; strict control ordering makes its traversal monotone.
Thus the geometric locus and endpoint tangent directions agree even though the
parameterization and SVG strings differ. All other XML content must remain
exact for a phase to receive `onlyProvedStraightCubicDifferences`.

This proof does not claim identical browser rasterization. Changed endpoints,
off-line control points, overshooting or reordered controls, relative commands,
unsupported commands, marker differences, or other XML changes remain visible
and cannot receive that classification. Failure controls in
`test_compare_normal_render_outputs.py` exercise these boundaries, numeric
tolerance reporting, authored IDs, artifact integrity, and PNG differences.

## Density WebKit comparison already available

Input receipts:

- `original-webkit-density-all/er-comment-density-webkit.json`
- `focus-1b03ebc/er-comment-density/webkit/er-comment-density-webkit.json`

The result is `normal-output-comparison-density-webkit.json`. For each candidate
there are 11 normal cases. Including the unchanged RC39 control gives 22 SVG
pairs and four saved PNG pairs.

| Evidence | Old/new agreement |
|---|---:|
| Raw SVG bytes | 0 of 22 |
| SVG bytes after generated-ID correspondence | 14 of 22 |
| Remaining SVGs differing only in proved straight cubic controls | 8 of 22 |
| Unexplained XML differences | 0 |
| Measurement values after declared metadata exclusions and ID correspondence | 22 of 22 exact |
| Numeric differences / largest absolute difference | 0 / 0 |
| Raw PNG bytes | 4 of 4 exact |
| Decoded PNG RGBA pixels | 4 of 4 exact |

The eight inexact SVGs are `fixed-A5`, `padding-A5`, `required-padding-A5`, and
`authored-comment-A5`, in both before and after phases. Across them, 176 changed
path attributes contain 1,408 cubic segments satisfying the exact proof. The
same kind of difference is present in repeated RC39 baseline runs. The evidence
supports unchanged normal drawing geometry in this WebKit density subset;
it does not establish byte identity of those SVGs or resolve the historical
native crash.

## ER comment branch results

After the focused run finished, the original producer was executed once per
engine, sequentially, using the fixed environment, original four shipped JS
files, and RC39 baseline. Both completed with exit 0: Chromium in 42.67 seconds
and WebKit in 70.23 seconds. Each original run passed 33 ordinary cases and 91
existing injected controls. The controls are excluded from this drawing
comparison. The tracked source and candidate/baseline four-file inventories
were unchanged before and after each execution. Native browser stderr,
inventories, commands, commit/tree identity, durations, and receipt hashes are
retained in `original-er-comment-branch-{chromium,webkit}*`.

The results are `normal-output-comparison-branch-chromium.json` and
`normal-output-comparison-branch-webkit.json`. Each compares the original receipt
with `focus-1b03ebc/er-comment-branch/<engine>/er-comment-branch-<engine>.json`.
The two source versions declare the same 33 ordinary cases, and their `cases()`
and `run()` ASTs agree. Actual counts were verified as 33 after SVGs and 12
after PNGs per engine, with another 33 SVGs and 12 PNGs in the RC39 control.

| Engine / phase | Measurements exact | Numeric differences / maximum | ID-corresponded SVG bytes exact | Only proved straight cubic differences | PNG bytes and RGBA exact |
|---|---:|---:|---:|---:|---:|
| Chromium / after | 33 / 33 | 0 / 0 | 21 / 33 | 12 / 33 | 12 / 12 |
| WebKit / after | 33 / 33 | 0 / 0 | 21 / 33 | 12 / 33 | 12 / 12 |
| Chromium / RC39 before | 33 / 33 | 0 / 0 | 12 / 33 | 21 / 33 | 12 / 12 |
| WebKit / RC39 before | 31 / 33 | 20 / 0.00000678168362355791 | 12 / 33 | 21 / 33 | 12 / 12 |

Raw SVG bytes differ in every pair because of generated IDs. No pair has an
unexplained XML difference after the separately reported cubic-locus proof.
All nonnumeric measurements are exact. The WebKit RC39 differences occur only
in reopened table-divider bounds for `lr-padding-A5` (eight numbers) and
`lr-mixed-rows-padding-A5` (12 numbers). They are below the separately recorded
0.0001 tolerance but remain inexact. These repeated baseline measurements do
not change the strict equality result for either candidate's after phase.

The after evidence supports unchanged ordinary branch drawing geometry for
these 33 conditions in both pinned engines. It makes no claim about unmeasured
cases, historical crash causes, or full acceptance.

## Reusing the method

Example from the workspace root:

```sh
PYTHONDONTWRITEBYTECODE=1 python results/compare_normal_render_outputs.py \
  --old-receipt results/original-er-comment-branch-webkit/er-comment-branch-webkit.json \
  --new-receipt results/focus-1b03ebc/er-comment-branch/webkit/er-comment-branch-webkit.json \
  --old-source diagnostic-rc40-source \
  --new-source zugumi-source \
  --producer tests/inspect_er_comment_branch.py \
  --output results/normal-output-comparison-branch-webkit.json
```

Use the pinned Python environment from `toolchain/env.sh`, which includes the
same Pillow version as the producer. Preserve the source receipts and all
declared relative artifact paths. The script records discrepancies for review;
its successful exit means the
comparison completed and its input contract held, not that every output matched.
