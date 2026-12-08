# Passive participant header: an unadopted layout alternative

This public subset contains the explanation, full experimental implementation and replay code, both complete browser JSON reports, and four positive before/after SVG pairs. The complete evidence is in the **RC39 verification ZIP**, under `delivery/next-step-evidence/`. PNGs, fault-control SVGs, the other input SVGs, and the compiled prototype bundle are provided only in that complete evidence.

The two browser JSON reports are copied byte-for-byte. They retain their original references to all measured files, including files intentionally omitted here. Resolve an omitted file by using the same browser-relative path inside `delivery/next-step-evidence/` in the verification ZIP. The public summary points only to SVGs included in this directory. `public-manifest.json` records the subset, its relationship to the complete evidence, and the source-publication verification status.

The RC39 A5 drawing at planned scale 0.75 retains six text/lifeline contacts in the `self-tight` manuscript. This isolated experiment removes those contacts by placing one unused participant heading above the other headings and using the released horizontal space for the complete self-message labels. The experiment preserves the message endpoints, activation intervals, participant order, source text, text line content, paint, physical type size and outer width. It adds approximately 23.4–23.6 pt to the drawing's height.

**This is a different presentation design, not a repair that satisfies the existing aligned-header contract.** The participant names retain their complete text and line breaks, but P4's heading is moved to another vertical row. The current requirement to keep participant headings on the same row is therefore intentionally relaxed. This alternative is not called by the public renderer and is not part of RC39 production acceptance.

The saved event coordinates remain unchanged, including the original lifeline starts. A separate short line connects the raised heading to its existing lifeline. That extra visible line makes P4 appear to start above the other participants. In the reviewed images, a reader could interpret this as an earlier participant start, even though P4 has no messages or activations and no existing event interval moves. The numerical event checks do not establish that readers will interpret the diagram identically. A presentation decision and a separate production review are required before adopting this design.

## Measured result

Each browser generated its own baseline drawing with the exact frozen RC39 core, then applied the separate experiment bundle. The original, normalized input and final SVG were saved, opened from standalone `file:` URLs, measured again, and captured as PNGs.

| Browser | Theme | Contacts | Measured width, before → after | Measured height, before → after | Minimum text size, before → after |
| --- | --- | --- | --- | --- | --- |
| Chromium | Sumikei | 6 → 0 | 331.043 → 331.043 pt | 314.438 → 338.063 pt | 9.000 → 9.000 pt |
| Chromium | Benigara | 6 → 0 | 334.477 → 334.477 pt | 298.770 → 322.160 pt | 9.161 → 9.160 pt |
| WebKit | Sumikei | 6 → 0 | 331.043 → 331.043 pt | 314.438 → 338.063 pt | 9.000 → 9.000 pt |
| WebKit | Benigara | 6 → 0 | 334.477 → 334.477 pt | 298.770 → 322.160 pt | 9.161 → 9.160 pt |

The Benigara text-size difference is approximately 0.000167 pt, below the explicit 0.001 pt comparison tolerance. No font-size setting or glyph scale is reduced to make the label fit. Browser layout rounds physical rectangle sizes; the exact declared widths remain 331.052673 pt and 334.488189 pt. All four drawings remain below the 510.236220 pt A5 body-height limit used by the experiment.

The six original contacts are the two self-message labels, `InventoryTransactionReady` and `InventoryTransactionResult`, each crossing P0's lifeline, P1's lifeline and P1's activation. The resulting drawings have no new text/ink contact pairs, preserve the original frame membership, and keep the source participant order P0, P1, P2, P3, P4, P5 from left to right.

`summary.json` contains full-precision measurements and paths to the four positive before/after SVG pairs included here. The unchanged browser JSON reports contain the complete measurements, source text, requests, hashes and direct controls; their omitted file references resolve in the complete verification ZIP as described above.

## Why the existing horizontal plan refuses

The existing single-row algorithm is constrained by the unchanged participant names, the adjacent `complete` message, activation widths, marker clearance, and minimum header and column spacing. At its smaller 3.25 native-pixel header-padding trial, the measured lower bounds are:

| Theme | Required sum of center gaps | Available center span, including right-edge donation | Shortfall |
| --- | --- | --- | --- |
| Sumikei | 530.772541 SVG px | 487.254276 SVG px | 43.518265 SVG px |
| Benigara | 544.590583 SVG px | 498.134373 SVG px | 46.456210 SVG px |

These exploratory measurements are retained in `initial-horizontal-budget.json`. They describe the current algorithm's bounds on the retained drawing; they are not a proof that every possible same-row layout is impossible. This experiment does not establish a solution while retaining the original header alignment requirement.

## What changes in the alternative

The eligible participant is the only interior member of three consecutive passive participants. In this manuscript, P3, P4 and P5 have no messages or activations, so P4 is selected. P4's unchanged heading moves up by 42 native SVG pixels: the 38 px header height plus a 4 px separation. The other headings keep their vertical positions.

The original lifeline is retained with its original time coordinates. A separately identified line joins the raised header to that lifeline. Adjacent headers may overlap horizontally only when their vertical boxes are separated. Their measured widths still keep each neighbouring lifeline outside the other header's painted bounds. Non-adjacent participant order and all final text/ink contacts remain checked.

The existing self-message column repair then redistributes the released width. It keeps complete identifiers, event endpoints, activation ownership and frame membership, and applies its usual final geometry checks. Its two bounded padding trials remain the only layout search; the experiment tries one eligible passive heading.

Some retained native caption background rectangles extend up to 2.5 SVG px beyond their measured text. Before the existing column helper runs, the experiment may shrink such an existing rectangle to at most 1 px around that text. It does not enlarge a background, add covered ink, delete a caption, or change text rows. The complete original-to-final ink comparison is performed after both operations.

The root viewBox and paper rectangle grow upward, and the declared height is adjusted to retain physical type size. The bottom of the existing event region and the outer width remain fixed in native coordinates. Failure at any point restores the original body and all root attributes, including namespaced attributes.

## Admission and refusal

The separate helper admits only automatic A5 requests at planned scale 0.75, with Sumikei or Benigara and no explicit appearance settings. It requires six source-bound native participants, one source-bound loop frame, exactly one eligible passive heading, recognizable measured geometry, complete source/marker binding, and enough paper height. Existing raised-header or extension markers are refused.

The browser matrix contains 12 real public-renderer inputs per engine: two themes multiplied by the positive A5/0.75 case and five refusal conditions. A4, scale 1, scale 1.25, fixed layout and explicit padding are each rendered and then refused without modifying the helper's input SVG.

Each browser also runs 14 direct controls per theme, for 28 controls per engine:

- Successful application and a second-call idempotence refusal.
- Changed source message, changed participant alias, or a source that gives the donor a message.
- Root or heading transforms, an oversized caption background, an unmeasured theme, or insufficient remaining page height.
- Initial measurement failure, failure after writing starts, write failure, and late failure after a namespaced root attribute is changed.

All 24 browser input conditions and all 56 direct controls pass. Every negative control restores or retains byte-identical serialized input. Fault controls must actually reach their injected failure. This is experimental acceptance under the changed heading-layout contract, not production acceptance.

## Checks performed and limits

The final saved drawings independently preserve source parser signatures, participant order, sender/receiver identities, activation ownership, event endpoint times, activation intervals, participant text rows, fragment text rows, text appearance, physical type within 0.001 pt, and outer width. They remove all six targeted contacts without introducing another text/ink pair. The initial uniform-wrapper normalization is separately checked to preserve source, contacts, text appearance, event times, physical dimensions and type.

The TypeScript check passes. Biome passes for the two changed implementation files and the browser probe with no warnings. Both engines use the strict pinned browser/font environment recorded in their reports. No external browser request occurs.

The experiment is not integrated into public candidate selection, exported API, proof mode, native renderer budgets, or release packaging. It has not been accepted across the complete production catalogue. Human actors, other participant counts, additional or nested frames, active donors, custom themes, other font families, arbitrary scales and other papers are outside the demonstrated positive scope. The initial experiment explores one manuscript with two themes, not a general sequence layout capability.

Browser print PDFs, macOS WKWebView PDFs and physical print samples have not been produced for this alternative. Its heading alignment and perceived time origin require design review before any production adoption.

## Reproduce in an isolated RC39 checkout

Use the RC39 source-publication commit `6c7ccfb0dd962f0cf78210da69df93ec1a88e26a` for reproduction. The supplied executions used local commit `f3b85a93c10a3c7a8e3c64882da81c38b5c4276d`. Publication metadata binds both commits to tree `48a2f3ff16a257f40d27c879cef82e32c15fce99`; the published commit was created with parent `7cbd979cd32dec4cb196ad6fe985c7c408f0169b`. The commit identities differ because a commit also identifies its history and metadata. The file-tree identity and the runtime hash are the relevant source checks; these reports are not described as a new execution from the publication commit.

`public-manifest.json` records the completed fresh-fetch verification of the published source and the public main reference. The release receipt at `../../rc39/public-source-equivalence.json` proves the matching complete Git tree and modes. The original experiment reports retain their actual local execution identities; this publication check is not another experiment run.

The baseline runtime must have SHA-256:

```text
9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2
```

Install Bun 1.3.14 and the Python packages in RC39's `requirements-dev.txt`. Follow `docs/development.md` and `scripts/browser-lock.json` for the exact browser and Japanese font files. This evidence uses Chromium 158.0.8127.0, Linux WebKit 26.5, Playwright Python 1.62.0 and Pillow 13.0.0. Set `ZUGUMI_CHROMIUM` and `ZUGUMI_WEBKIT` to the matching executables when the default installations differ. The verification script always requests the strict environment; it does not silently substitute versions or fonts.

The following commands run from the isolated project checkout. Set `ZUGUMI_HEADER_EVIDENCE` to this evidence directory. Build the frozen baseline before applying the experiment.

```sh
bun install --frozen-lockfile
bun run scripts/build.ts --output baseline-dist
python -c 'from hashlib import sha256; from pathlib import Path; assert sha256(Path("baseline-dist/zugumi.js").read_bytes()).hexdigest() == "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"'

git apply "$ZUGUMI_HEADER_EVIDENCE/implementation.diff"
cp "$ZUGUMI_HEADER_EVIDENCE/implementation/src/native-sequence-passive-header-experiment.ts" src/
cp "$ZUGUMI_HEADER_EVIDENCE/implementation/tests/browser_sequence_passive_header_experiment.ts" tests/
cp "$ZUGUMI_HEADER_EVIDENCE/implementation/tests/sequence_passive_header_audit.js" tests/
cp "$ZUGUMI_HEADER_EVIDENCE/implementation/verify-passive-header-experiment.py" .

node_modules/.bin/tsc --noEmit
node_modules/.bin/biome check src/native-sequence-caption-columns.ts src/native-sequence-passive-header-experiment.ts tests/browser_sequence_passive_header_experiment.ts
bun build tests/browser_sequence_passive_header_experiment.ts --target browser --format iife --outfile passive-header-probe.js
python verify-passive-header-experiment.py --browser chromium --output /tmp/zugumi-header-chromium-new
python verify-passive-header-experiment.py --browser webkit --output /tmp/zugumi-header-webkit-new
```

The output directories must not already exist. The source fixture is `fixtures/rc37-sequence-self-cases/self-tight.mmd`; its exact text and hash are present in each report. The probe is a separate browser bundle. It does not replace `baseline-dist/zugumi.js`, and the public renderer never calls the experimental helper.

## Public subset contents

- `chromium/` and `webkit/`: each engine's complete, unchanged JSON report and its two positive before/after SVG pairs.
- `implementation/`: the full modified column helper, new transactional experiment helper, browser probe, independent audit and replay script.
- `implementation.diff`: the limited change to the existing column helper; the new files are supplied separately under `implementation/`.
- `summary.json`: full-precision positive results and scope flags, with file paths limited to the included SVGs.
- `initial-horizontal-budget.json`: the original measured bounds of the aligned-header plan.
- `public-manifest.json`: this subset's file identities, original full-evidence identities, intentional omissions and source-publication status.
- `SHA256SUMS.txt`: hashes for every other file in this public subset.

The verification ZIP's `delivery/next-step-evidence/` retains all original files and the original full-evidence hash list. Creating this public subset does not modify or replace that evidence.
