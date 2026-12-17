# RC41 acceptance and promotion

The [RC41 implementation](https://github.com/surimono-app/zugumi/tree/989eb600c6cd097138afe40b67ffd8bc7725125a)
and its four shipping JavaScript files are the subject of this procedure.
The [evidence index](../evidence/rc41/README.md) identifies the original run,
independent checks, A4 and A5 books and additional Journey and class comparisons.
A later records commit carries the documentation and verified files. For a
reproduction, select the implementation commit and put all new results in a
fresh directory.

## Required comparison inputs

| Role | Required identity |
| --- | --- |
| Accepted baseline | RC39, core `9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2` |
| Historical regressions | All exact RC29 through RC38 distributions from the immutable project reference |
| Inherited RC40 checkpoints | Source `4b1ca871fca5d8a34eb637a7e1d45376a435ac37` and pre-A5 source `65378d1f1452d66067fae2e9f27baa8ddf956345` |
| New frozen RC40 comparison | Source `5217d5c3ca6ae482d3d95a35e493c04549756190`, core `a154852bfff740a615efaf53291e77acec2057dfd9d250204b81d63b5f16ef3d` |
| Recovered RC40 records | `evidence/rc40/acceptance-2` with both catalogue hashes pinned by the runner |
| Browser/font environment | The checked-in browser lock, complete Japanese Noto font files and the [supplemental DejaVu setup](../evidence/rc41/supplement/environment.json) |

The new checkpoint pins all four shipping files, including the ESM entry. Its
catalogue records come from the completed RC40 run, not from a reconstruction of
individual passed stages. The receipt identifies RC39 as the accepted
baseline. RC40 is explicitly identified as `unaccepted-checkpoint`.

## Ninety-stage plan

`scripts/reproduce_rc41.py` retains all 86 RC40 stages, including their original
comparison distributions and all 66 earlier stages. It adds the complete
four-table continuation matrix in Chromium and WebKit, plus one additional
RC40 catalogue comparison per engine.

The catalogue contains 360 manuscripts on two papers in each of two engines,
giving 1,440 distinct conditions. Compare each engine's results against both
RC39 and frozen RC40. This uses the same output for both comparisons and
retains diagnostics for refused requests. The reader recomputes the full
comparison from each pinned baseline and the saved current record. Require
360 manuscripts and 720 shared paper conditions per engine, with matching
counts of retained diagnostics and new clean passes. Each successful primary
A4/A5 proof must come from the print engine and name its own saved SVG. The
reader checks the file bytes against the recorded SHA-256, checks that the file
is a static SVG, and rejects missing or unclaimed artwork. Refused proofs
carry diagnostics without a saved proof SVG. Any separate view-mode
measurements remain outside the proof count.

The new continuation stage contains 26 public requests and 45 direct controls
per engine. The nominated A5/10 pt upper-continuation case must fit with four
complete tables. Measure other upper cases independently and keep safe
refusals visible. Lower continuation, fixed fitting, explicit
padding, the default and three-table policies, unsupported scales and source or
paint mismatches retain the preceding drawing.

The independent reader reconstructs saved XML rectangles, full six-point
routes, actual endpoints, ownership and marker clipping. It retains raw visible
and masked samples separately from the continuous numerical clipping contract.
A filled relationship path is refused because rerouting would also change its
implicit closing polygon. Later geometry or identity changes must restore the
complete serialized input and namespaced root attributes.

### Retained timeline clearance and portable export

The two inherited timeline stages still use the immutable RC30 renderer, ten
A4/A5 conditions, and the original clearance thresholds and direct controls.
RC41 preserves the portable SVG export fix. A stock single-line card
once stored both a parent and a child `dy="1em"`. An alternate vector PDF importer
adds both and lowers the card label, while the pinned browsers use the child's
position without the duplicate parent offset.

The stage keeps the real exported SVG and restores only the known duplicate
parent attribute in a separately saved comparison SVG. The original timeline
guard compares that reconstruction with RC30. Independently, the pinned
browser reopens both current SVGs and requires identical glyph coordinates,
bounds, and pixels. The reader rebuilds the reconstruction from the retained
raw SVGs, rehashes the image witnesses, and rechecks the isolated rule/title
masks. Arbitrary text offsets, changed child offsets, authored positioning,
and other geometry or paint changes are not ignored. A failure in either leg
stops the stage. The 90-stage plan includes these two checks. Native PDF
conversion and physical printing have separate acceptance procedures.

## Execute from a frozen source

Before starting the full run, confirm the representative selection in
`scripts/make_rc41_report.py`, commit all source and verification files, rebuild,
and refresh the bundle audit. Report code added after the freeze requires a new full run.
Keep evidence outside the source checkout and prepare a new RC41 runtime ZIP.
The runtime ZIP supplies an input for these tests. Release packaging is separate.

### Reproduce the Linux font setup

Run `b09f5b69` stopped at Stage 46 after 45 passes. Run `cd8c15a1` stopped
at Stage 72 after 71 passes when Mermaid raised `svg element not in render tree`
in the direct WebKit C4 check. A later diagnostic measured the string
`global` as 0 × 0. The accepted run restarted at Stage 1 with source
`989eb600` and the same Linux image. Neither earlier attempt contributed stages.

Use the image digest and package URLs in the
[environment record](../evidence/rc41/supplement/environment.json).
Verify the recorded hashes for Debian's `fonts-dejavu-core` and
`fonts-dejavu-mono` packages (version `2.37-8`) and their eight TTF files.
Extract the TTFs to `$HOME/.local/share/fonts/truetype/dejavu/` with
`HOME=/tmp/zugumi-home` inside each container. Leave the Debian packages
uninstalled and their fontconfig configuration inactive. Use this setup
throughout all 19 intervals covering all 90 stages in both browsers.

The strict fingerprint measures the recorded Noto Sans CJK JP and Noto Serif
CJK JP faces in both engines. The supplement records the additional fonts and
the matching start and end reports from each process. Generic fallback can
change text widths, line breaks, pagination and raster output. The historical
comparisons have no complete generic font inventory. The recorded Linux setup
covers browser acceptance. Surimono, native macOS WKWebView and physical
print output require separate checks.

Pass every baseline explicitly. The ten historical options have the form
`--rc29-regression-dist`, through `--rc38-regression-dist`. Supply the remaining
options as shown below.

```text
python -B scripts/reproduce_rc41.py
  --previous-dist <exact-RC39-dist>
  --checkpoint-dist <exact-4b1ca87-dist>
  --pre-a5-dist <exact-65378d1-dist>
  --frozen-rc40-dist <exact-5217d5c-dist>
  --runtime <fresh-RC41-runtime.zip>
  --output <new-evidence-directory>
  <all-ten-historical-distribution-options>
```

The unmodified full plan can pause at a stage boundary using `--max-stages N`.
Exit 75 and `status: paused` mean incomplete. Resume the same directory with
`--resume` and exactly the same source, paths, inputs, environment and plan.
The executor rechecks every completed prefix and preserves any unfinished files
before rerunning their original stage. RC40 and RC41 receipts and recovery
journals cannot be used interchangeably. `--only` and a single-engine request
remain focused execution and cannot authorize complete acceptance.

## Promotion gate

Run lint, type checks, Bun tests, build and the bundle audit on the final source.
Generate the current Python selection from that source and execute it using
`scripts/check_python_source.py`. All 47 locked historical exclusions must stay
explicit exclusions. A skipped test does not count as a pass.

Read the full output again with `verify_frozen_acceptance.verify_acceptance`,
passing `release=reproduce_rc41`. Require the exact ordered 90-stage plan,
unchanged source and bundles, both catalogue comparisons, and a complete saved
artifact inventory. Preserve failed attempts separately.

The final report must retain all 20 RC40 representative specimens and add the
upper continuation at 10 pt, an ordinary 8 pt case showing engine differences,
and the refusal of a lower branch by the upper policy. The separate
[experimental lower policy](er-staggered-lower-continuation-experiment.md)
has its own request value. Inspect every A4/A5 proof page from both
engines. Keep physical dimensions and minimum type. When the drawing exceeds
the page, retain the diagnostic page at its original size. Native macOS
WKWebView and physical printing remain separate checks.

Publish the accepted source with its verified evidence after checking the
expected remote head and source ancestry. Check the shared Site separately.
Verify the original paths, response bodies, statuses, MIME types and redirects
in the preview and after deployment. Preserve both the earlier development
status pages and the previous published renderer under their historical paths.
