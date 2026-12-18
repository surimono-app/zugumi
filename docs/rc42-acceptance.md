# Reproduce the RC42 browser acceptance checks

RC42 tests whether a print layout can separate short block connectors while
keeping the authored grid and protecting fixed layouts. The browser plan has
94 ordered stages. Compared with the [RC41 plan](rc41-acceptance.md), it adds
one block-connector comparison and one catalogue comparison against accepted
RC41 in each browser. The 90 inherited stages retain their original references.

## Start with the tested implementation

Find the implementation commit, source tree and classic bundle SHA-256 in the
[RC42 verification record](../evidence/rc42/verification.json). Check out that
implementation in a clean directory. The release documentation and selected
records may be carried by a later commit. Keep new evidence outside the
checkout.

With Bun 1.3.14 and the project's pinned dependencies available, run the source
checks and rebuild the distribution before testing the shipping JavaScript.

```sh
bun install --frozen-lockfile
bun run check
bun run build
python3 tests/inspect_bundle.py
```

The [development guide](development.md) covers Python dependencies, browser
executables and fonts. Run the [current-source Python selection](python-source-checks.md)
with its checked-in manifest and a fresh output path. It lists the historical
evidence tests excluded from that source-only selection. Keep the execution
receipt as well as the selection. A clean checkout can supply the source,
fixtures, test programs and selection. The first dependency installation and
the pinned browser and font environment need to be provisioned separately.

## Supply the comparison inputs

| Runner argument | Required input |
| --- | --- |
| `--previous-dist` | The four exact shipping JavaScript files from accepted RC41. The [RC41 archive record](../evidence/rc41/raw-archive.json) identifies the archived release evidence. |
| `--rc29-regression-dist` through `--rc39-regression-dist` | Each release's exact historical distribution. RC39 remains the reference for inherited stages that used it in RC41. |
| `--checkpoint-dist`, `--pre-a5-dist`, `--frozen-rc40-dist` | Three distinct RC40 distribution directories, from source revisions `4b1ca87`, `65378d1` and `5217d5c`, respectively. The last is the unaccepted RC40 checkpoint for the catalogue comparison. |
| `--runtime` | An RC42 runtime ZIP prepared from the same frozen build with the [runtime packaging procedure](package.md#check-the-package-as-a-recipient). |
| `--output` | A fresh evidence directory outside the checkout. |

The runner reads the RC41 catalogue records in
`evidence/rc41/acceptance-2/` by default. An override supplied with
`--previous-catalogue-dir` must reproduce both pinned files. Restore the
matching historical distributions and records before starting a full run.
Building only RC42 cannot recreate the historical inputs. Use the
[runner](../scripts/reproduce_rc42.py) for the complete list of role names
and SHA-256 checks.

Run `python3 -B scripts/reproduce_rc42.py --help` to see the invocation.
Pass every required argument above, including all eleven historical
distribution options. Omit `--only` and `--browser` for the full plan.
Keep the source, output paths, comparison inputs and browser/font environment
fixed throughout. An intentional pause with `--max-stages N` exits with status
75. Continue the same output with `--resume` and matching inputs. Preserve a
failed attempt separately. A focused stage or single-engine run provides
diagnostic evidence only.

## Read the saved results

1. Run `python3 -B scripts/rc42_receipts.py "$EVIDENCE"` on the complete
   output. Require 47 ordered stages for Chromium followed by 47 for WebKit.
   Each browser renders 360 manuscripts on A4 and A5. Each of those 720
   conditions is compared with RC39, frozen RC40 and accepted RC41. The
   six comparisons cover 1,440 distinct current conditions. Inspect retained
   diagnostics alongside regressions and new clean passes.
2. For the queue and batch fan-out examples, the
   [block-connector reader](../scripts/block_connector_receipts.py) reopens
   final SVGs and raster witnesses from both papers and browsers. It checks
   exposed shafts and arrowheads, the authored endpoints and grid order, and
   the preceding results for fixed layout, explicit padding, restricted
   width, reduced scale, an already spaced grid and a labeled edge.
3. Generate the review set with
   `python3 -B scripts/make_rc42_report.py --evidence "$EVIDENCE" --output "$NEW_REVIEW" --pdf`.
   It retains RC41's 23 specimens and adds the two block manuscripts, which
   compare accepted RC41 with RC42. Each book contains both browsers' drawings
   for 25 specimens, giving 50 pages on each paper size. Reopen each page at
   the stated size and record whether it shows a drawing or a diagnostic.
   In this run, 86 pages showed drawings. All 14 diagnostic pages
   reported excess width (`paper.overflow` on `paper.widthPt`). The measured
   layout exceeded the available text width on two A4 and twelve A5 pages.
   The table in the [evidence index](../evidence/rc42/README.md) highlights
   three ER and two block specimens. The linked observations cover all 25.

## Check SDKs and evidence delivery separately

Run the [dual SDK check](../tests/inspect_dual_sdk.py) from the clean frozen
checkout after building. Pass the exact restored RC41 tarball to
`--predecessor-archive`, `evidence/rc41/supplement` to `--supplement`, and
a fresh external directory to `--output`. The checker packs RC42 locally and
runs the same consumer against both archives, including runtime imports and
TypeScript resolution. The [SDK receipt](../evidence/rc42/sdk/package-check.json)
identifies the input bytes and tool versions.

The [supplemental Journey and class checks](../evidence/rc42/focus/focus.json)
have their own scope outside the 94 stages. Use the
[archive record](../evidence/rc42/raw-archive.json) to locate the full saved
outputs and the [restoration receipt](../evidence/rc42/raw-archive-restoration.json)
to check their provenance. A downloaded restore verifies saved bytes. A fresh
browser run and a live Site check each need their own observations. Native
WKWebView output, Surimono integration and a physical print also require
separate checks in their target environments.
