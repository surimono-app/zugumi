# Remaining sequence keyword limits

The current Chromium and WebKit measurements establish the same remaining
limit: enlarging the keyword tab in the A4 `nested-triple-control` and
`critical-narrow-control` drawings creates a new overlap with the frame's own
condition text. The production transaction correctly rejects that intermediate
layout and restores its input. No additional event or frame contact was found.

This is a **saved-SVG gate replay**, not a trace of public candidate construction
and not a repaired public rendering. The next task is to place a keyword tab
and its source-owned condition rows together; see
[NEXT-SEQUENCE-TASK.md](NEXT-SEQUENCE-TASK.md). Production guards were not changed
by this diagnosis.

## Measured source and evidence

Both runs used source commit
`4f8e538cbe215810b8a81ba5ce8afa6882fc9b22` and core SHA-256
`29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f`.
Their inputs are the saved after-SVGs from the completed RC40 first-exchange
focus, with Sumikei, A4, automatic paper fit, planned scale 1, and no explicit
appearance. The page body is 510.236220 × 756.850394 pt. Each keyword is 16 px;
the ordinary-text cutoff supplied to the transaction is 12 px.

- [Chromium diagnosis](keyword-final-chromium/diagnosis.json), SHA-256
  `8b6a27e9fd9209873a57bd4ef94357916247db7b3a3d679cf64bc4475287f22f`.
- [WebKit diagnosis](keyword-final-webkit/diagnosis.json), SHA-256
  `5b8f5c47ad0197afa37f63a9c44e9664bea73703cfa193c090abee064d154e09`.

Both records have empty `pageErrors` and `externalRequests`. They bind the
receipt, source inputs, input SVG, probe, intermediate SVG, and transaction
result by hash. The 22-stage implementation focus remains distinct from the
76-stage release acceptance; these additional observations do not authorize
complete acceptance or publication.

## Confirmed rejection

For both target fixtures in both browsers, every recorded gate passes except
`captions clear after tab fitting`. The native viewport fits the page, the
source/frame topology is measurable, the retained-box fitter succeeds, the
keyword inset passes the existing admission threshold, and all non-tab
surroundings remain exact. The enlarged tab nevertheless covers a condition
row, so `applied` is false and `transactionUnchanged` is true.

Inset values below are in SVG root-coordinate pixels. At the recorded scale,
1 root unit is 0.75 pt. Values are rounded to six decimals; the JSON retains
the original precision.

| Browser | Fixture | Original minimum inset | Intermediate minimum inset | Caption/tab pairs after fitting | New event / frame pairs |
|---|---|---:|---:|---:|---:|
| Chromium | nested triple | −9.275000 | 4.000000 | 2 | 0 / 0 |
| WebKit | nested triple | −9.275000 | 4.000000 | 2 | 0 / 0 |
| Chromium | narrow critical | −9.244269 | 3.999992 | 1 | 0 / 0 |
| WebKit | narrow critical | −9.243750 | 4.000000 | 1 | 0 / 0 |

The two triple-frame pairs are the condition glyphs and their paper-colour
background, both against the same enlarged `polygon.labelBox`. They are not
two different source conditions. The narrow critical pair is the first
automatically wrapped condition row; its complete source condition remains
`ReservationService is ready`.

| Browser | Fixture / frame | Caption member | Overlap width × height, root px | Overlap width × height, pt |
|---|---|---|---:|---:|
| Chromium | nested triple / `i7` | Background for `[ready]` | 13.407166 × 26.000000 | 10.055374 × 19.500000 |
| Chromium | nested triple / `i7` | Text `[ready]` | 12.407166 × 24.000000 | 9.305374 × 18.000000 |
| WebKit | nested triple / `i7` | Background for `[ready]` | 13.399994 × 26.000000 | 10.049995 × 19.500000 |
| WebKit | nested triple / `i7` | Text `[ready]` | 12.399994 × 24.000000 | 9.299995 × 18.000000 |
| Chromium | narrow critical / `i8` | Text `[ReservationService` | 12.273102 × 24.000492 | 9.204826 × 18.000369 |
| WebKit | narrow critical / `i8` | Text `[ReservationService` | 12.274994 × 24.031250 | 9.206245 × 18.023438 |

These are intersections of the measured, stroke-aware rectangular bounds used
by the caption audit, not an estimate of visible raster pixel area. Existing
event contacts are preserved; “0 new” does not assert that every pre-existing
contact was absent.

`nested-four-sumikei-A4-auto` is the positive-layout/idempotence control. It
already has a 4 px minimum inset in both browsers, so the transaction stops at
`at least one keyword has negative inset`, leaves the drawing unchanged, and
introduces no caption, event, or frame contact. It is not another failed repair.

`transactionUnchanged` compares the connected SVG's complete `outerHTML`
before and after the transaction. Initial HTML parsing can normalize the
serialization of the input SVG file; the saved transaction file therefore need
not have the same byte hash as that input file to demonstrate full DOM rollback.

## Implementation implication

Moving the existing condition row horizontally to the right is insufficient
within the unchanged frame. In the triple fixture, the condition background
needs approximately 13.40 px of movement to clear the tab but has only about
9.02 px before reaching the right frame's inner stroke. In the narrow critical
fixture, the first condition row needs about 12.27 px while the available right
space is 11.41 px in Chromium and 11.55 px in WebKit. These comparisons allow no
extra clearance, so adding one cannot make the translation fit.

A joint placement must therefore measure another usable header region or a
bounded automatic row layout while retaining source characters, authored row
breaks, physical type, frame/event ownership, and paper fit. Whether a safe
placement exists without moving frame rules or messages is not established by
this replay. A candidate with no such placement must retain the original SVG.

## Diagnostic tool scope

The tool imports production helpers without changing the source tree. Original
SVGs and receipts are read only; diagnostic counterfactuals are written to a new
directory.

- `diagnose_keyword_gate.py` checks a completed, passing final nested-keyword
  receipt, the distribution SHA, every bound source input, both manuscript and
  SVG hashes, and the browser engine before compiling its external probe.
- Default mode compiles and records preparation only. It cannot launch a browser
  unless `--run-browser` is explicitly provided after the shared browser slot is
  available.
- Keep the Python script and TypeScript probe together when moving them into an
  evidence directory. `--source` explicitly selects the matching checkout; their
  own location is never used to infer a source directory. The script verifies the
  six `zugumi-source/` imports, resolves them against that checkout in a temporary
  build entry, and records each resolved source file and hash. No path alias or
  additional dependency must be installed.
- The probe replays the real tab fitter and transaction against the saved SVG.
  It records every ordered gate, the first rejection, new event/frame contacts,
  the exact before/after caption obstacle pairs, and transaction restoration.
- The positive `nested-four` A4 case is included as a sanity control. It already
  has positive insets, so an unchanged refusal at the negative-inset gate is the
  expected idempotent result for the public after-SVG.
- This is a **saved-SVG gate replay**, not a trace of the public candidate
  construction. Public compact selection and source-bound helper calls are
  retained as contextual evidence. A gate replay establishes a concrete reason
  the retained-box operation is unsafe on the selected output; a change to the
  renderer still needs a public API regression and existing controls.
- `diagnostic-candidate.svg` is an intentionally unaccepted intermediate result
  and must never be presented as a corrected public rendering.

## Repeating the recorded diagnosis

Activate the checkout's pinned Bun and Python toolchain, then pass the final
nested-keyword receipt and final distribution paths. The command can run from
any working directory. Replace the path placeholders below and select a new
output directory for each invocation. No existing directory is overwritten.

```sh
python PATH_TO_DIAGNOSTIC_TOOLS/diagnose_keyword_gate.py \
  --source PATH_TO_CHECKOUT \
  --receipt FINAL_NESTED_RECEIPT \
  --dist FINAL_DIST \
  --browser chromium \
  --output NEW_PREPARATION_DIRECTORY
```

After the browser slot is released, repeat with a new output directory and
`--run-browser`. Run WebKit serially with its own final receipt. The script fixes
ordinary text to Sumikei scale 1 (12 px), exactly as `settings` derives from 9 pt
node/group text at that scale; other themes/scales are rejected.

The recorded rejection and contact pairs are current measurements. The next
task still needs a public API regression before implementation, because replay
of an already selected SVG does not prove where a new operation belongs in the
renderer or whether it changes which candidate wins.
