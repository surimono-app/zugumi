# RC41 acceptance and promotion

RC41 adds an explicit four-table upper-continuation policy. It remains a
work-branch candidate until the complete checks below pass for one committed
source and its exact four shipping JavaScript files. RC39 remains the accepted
release; RC40's recovered full run is an additional unaccepted checkpoint.
Neither the RC40 pass nor an RC41 focused pass substitutes for a new RC41 run.

## Required comparison inputs

| Role | Required identity |
| --- | --- |
| Accepted baseline | RC39, core `9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2` |
| Historical regressions | All exact RC29 through RC38 distributions from the immutable project reference |
| Inherited RC40 checkpoints | Source `4b1ca871fca5d8a34eb637a7e1d45376a435ac37` and pre-A5 source `65378d1f1452d66067fae2e9f27baa8ddf956345` |
| New frozen RC40 comparison | Source `5217d5c3ca6ae482d3d95a35e493c04549756190`, core `a154852bfff740a615efaf53291e77acec2057dfd9d250204b81d63b5f16ef3d` |
| Recovered RC40 records | `evidence/rc40/acceptance-2`; both catalogue hashes are pinned by the runner |
| Browser/font environment | The checked-in browser lock and complete Japanese Noto font files |

The new checkpoint pins all four shipping files, including the ESM entry. Its
catalogue records come from the completed RC40 run, not from a reconstruction of
individual passed stages. The accepted baseline is still RC39 in the receipt;
RC40 is explicitly identified as `unaccepted-checkpoint`.

## Ninety-stage plan

`scripts/reproduce_rc41.py` retains all 86 RC40 stages, including their original
comparison distributions and all 66 earlier stages. It adds the complete
four-table continuation matrix in Chromium and WebKit, plus one additional
RC40 catalogue comparison per engine.

The catalogue is rendered once per engine: 360 manuscripts × A4/A5 × two
engines = 1,440 current drawings. Each resulting catalogue is compared with
both accepted RC39 and the recovered frozen RC40 catalogue. This does not claim
2,880 rendered drawings. The reader recomputes **both** comparisons from the
pinned baseline records and the same saved current record. Each requires exactly
360 manuscripts and 720 shared paper conditions per engine. Matching hashes and
a reported zero regressions are not enough: the complete comparison must agree,
including retained diagnostics and new clean passes. Each successful primary
A4/A5 proof must come from the print engine and name its own saved SVG. The
reader checks the file bytes against the recorded SHA-256, checks that the file
is a static SVG, and rejects missing or unclaimed artwork. A refused proof
does not own an SVG; optional view-mode measurements on such a row do not
count as saved proofs.

The new continuation stage contains 26 public requests and 45 direct controls
per engine. The nominated A5/10 pt upper-continuation case must fit with four
complete tables. Other upper cases are measured independently; a safe refusal
is not relabeled an improvement. Lower continuation, fixed fitting, explicit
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
RC41 preserves the portable SVG export fix: the same stock single-line card
once stored a parent and a child `dy="1em"`. An alternate vector PDF importer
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
stops the stage. This remains part of the same 90 stages, not an additional
browser catalogue run or native PDF/printing acceptance.

## Execute from a frozen source

Before starting the full run, confirm the representative selection in
`scripts/make_rc41_report.py`, commit all source and verification files, rebuild,
and refresh the bundle audit. Report code added after the freeze requires a new full run.
Keep evidence outside the source checkout and prepare a new RC41 runtime ZIP.
The runtime ZIP is a test input; it is not the thirteen-file distribution pack.

Pass every baseline explicitly. The ten historical options have the form
`--rc29-regression-dist`, through `--rc38-regression-dist`. The remaining
required options are:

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
and the lower-continuation refusal. Inspect every A4/A5 proof page from both
engines. Keep physical dimensions and minimum type; an overflow needs an honest
diagnostic page. It must not be made to fit by scaling the proof. Native macOS
WKWebView and physical printing remain separate checks.

Only then publish the exact evidence and promote the accepted source to `main`.
The shared Site must distinguish its accepted renderer from a development
status update. The first-exchange static status update does not complete the
compact Worker migration. That migration still needs its official preview and
production delivery checks, including original paths, bodies, status, MIME and
redirects; offline restoration alone does not establish production behavior.
