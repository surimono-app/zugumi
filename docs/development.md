# Development and verification

Use the source checks for normal implementation work, then run the browser and print checks that address the behavior being changed. A geometry fix needs evidence from the final built SVG; a successful TypeScript test alone does not establish printed quality.

## Toolchain

The JavaScript toolchain is pinned in [package.json](../package.json) and [bun.lock](../bun.lock): Bun 1.3.14, TypeScript, Biome, and Beautiful Mermaid. The official Mermaid 12.2.0 comparison bundle is vendored and has a separate license inventory.

```sh
bun install --frozen-lockfile
bun run check
bun run build
```

`check` runs lint, type checking, and Bun tests. `build` produces the distribution assets and declarations and refreshes the engineering catalog. Use `bun test tests/path-to-test.test.ts` for a focused Bun regression while developing.

The repository intentionally does not define mandatory hosted CI. A change report should identify the local commands and actual outcomes relevant to the change.

## Python tools

Browser, PDF, archive, and source-provenance tools live under `scripts/` and `tests/`. The maintained [development requirements](../requirements-dev.txt) cover the principal browser and PDF tools, including Playwright, Pillow, fontTools, and PyMuPDF. Install them in a dedicated environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

The complete Python historical acceptance suite requires the full-history handoff: it reads immutable SVGs, PDFs, and measurements from earlier releases. A public source clone contains the normal source fixtures and can run individual self-contained tests, for example `python3 -m unittest discover -s tests -p test_runtime_package.py`. From the full handoff, run all Python checks with:

```sh
python -m unittest discover -s tests -p 'test_*.py'
```

Some historical plotting and pixel-analysis scripts additionally require Matplotlib or NumPy; install those only when running the relevant tool. Integration scripts may also need Fontconfig, the matching Japanese fonts, Poppler tools, or a macOS environment. These are development tools and are not required by the shipped browser renderer.

## Browser checks

Build first. Browser tests load the product assets from local files and record external requests. Keep newly generated reports separate from earlier release receipts:

```sh
python scripts/browser_checks.py \
  --browser chromium --report /tmp/zugumi-chromium-checks.json
python scripts/browser_checks.py \
  --browser webkit --report /tmp/zugumi-webkit-checks.json
```

Install suitable Playwright browsers for ordinary functional checks with `python -m playwright install chromium webkit`. Linux WebKit may also require system libraries. An executable override is available through `ZUGUMI_CHROMIUM` or `ZUGUMI_WEBKIT`; these variables must point to actual executables, not a package directory.

### Reproducing a pinned visual environment

[The browser lock](../scripts/browser-lock.json) records the original baseline: Chromium 158.0.8127.0, Linux WebKit 26.5, Playwright Python 1.62.0, Pillow 13.0.0, and the exact Noto Japanese font files and faces. Its Chromium distribution is separately pinned; installing the default Playwright Chromium does not necessarily reproduce that baseline.

`--strict-environment` verifies the browser, Python package, and font identities. Use it only with the matching inputs. Non-strict functional success must not be described as a byte-identical visual replay. Fontconfig must resolve the Japanese face, rather than another language face from the same collection.

The comparison workbench includes separate preview font subsets for interactive use. Those do not automatically replace the installed fonts expected by every strict browser test.

## A useful layout regression

Start with a small synthetic manuscript and the page/font settings that make the defect visible. Record the baseline bundle used to reproduce it. Add controls for semantics and any fixed-layout or explicit author settings that must stay unchanged.

For the changed path, verify the final saved SVG's labels, relationships, coordinates or clearance, and physical text size. Open representative images and inspect them. If the problem involves page fitting, make both A4 and A5 examples; an A4 success does not imply A5 quality.

A test should measure the behavior it protects. For example, a message-clearance regression should check the actual label and activation-bar bounds while also preserving sender, receiver, and message order. A mere count of newly added SVG attributes is insufficient.

## Evidence directories

The full-history handoff contains a large `evidence/` corpus of SVGs, images, PDFs, traces, and receipts. The public source repository retains only required source fixtures, provenance records, and selected release summaries. The archived corpus is not part of the browser runtime. Keep original release records intact and write current results into the new release's directory.

A receipt should identify the source or bundle hashes, browser and fonts, inputs, executed checks, and remaining limitations. Reusing an old receipt as a baseline does not count as executing it again. A report containing `physicalPrinterChecked: false` must remain explicit about that boundary.

Separate:

| Evidence | What it establishes |
| --- | --- |
| Unit and type checks | The asserted source-level behavior and type contract |
| Browser SVG measurements | The inspected browser output under the recorded environment |
| Opened screenshots | The visual features someone actually inspected |
| Browser print PDF | That browser's print conversion, page dimensions, and embedded output |
| macOS WKWebView/AppKit PDF | The actual macOS host path |
| Physical print | Readability and output on the printer and paper actually used |

Some historical verification scripts are intentionally bound to an exact previous ZIP, candidate tree, or distribution hash. Use them to reproduce that historical candidate, not as generic tests against arbitrary newer source.

## Current RC31 acceptance

Build the current distribution and retain the exact final RC30 `dist/` as the
comparison baseline. Also retain the final RC29 `dist/` for the inherited RC30
repair tests. These inputs have distinct roles: new padding and catalogue
comparisons measure changes since RC30; the older tests still demonstrate the
specific defects repaired in RC30. They must not be counted as new improvements.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc31.zip
python scripts/reproduce_rc31.py \
  --previous-dist /path/to/rc30/dist \
  --regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc31.zip \
  --output evidence/rc31/my-acceptance-run
python scripts/make_rc31_report.py \
  --evidence evidence/rc31/my-acceptance-run \
  --output evidence/rc31 --pdf
```

The additional timeline title comparison is separate from the 22-stage run.
Use the same final distribution and repeat this command with `--browser webkit`
and a different output directory for the second engine:

```sh
python tests/inspect_timeline_title_clearance.py \
  --previous-dist /path/to/rc30/dist --dist dist \
  --browser chromium --output evidence/rc31/my-timeline-chromium
```

This inspection reloads each standalone SVG, isolates the title and main axis
into separate raster masks, and checks their painted contact. It also verifies
that only the recognized axis's start changed, with fixed layouts, explicit
padding, missing titles and uncertain geometry retained as controls.

The compact handoff includes `baselines/rc30/dist` and `baselines/rc29/dist`.
The original RC27 distribution remains separate for historical packaging
checks. The public source retains the final RC30 catalogue records with their
original SHA-256 identities. A public clone needs the baseline distributions
from the handoff for the browser comparisons; ordinary source checks do not.

Choose a **new acceptance directory for every attempt**. The runner binds each
stage to frozen source, tools, manuscripts, browser settings, distribution and
runtime bytes. It preserves failed logs and stops when an input changes.
Git metadata is optional. A `--only <stage-name>` run is explicitly partial
and cannot receive `completeAcceptance: true`.

The 22 serial stages cover ER cell clearance, explicit class padding and
cross-family controls, the inherited sequence/class/provider regressions,
request isolation and cancellation, ESM and playground consumers, the extracted
runtime, and all 360 catalogue manuscripts at A4 and A5 in Chromium and Linux
WebKit. Each stage records whether its baseline is RC30 or the RC29 defect
control. Catalogue comparisons check source identity, missing text, geometry,
diagnostics, page fit and measured text size against RC30.

The proof generator uses the frozen browser measurements and exact saved SVGs.
It checks source hashes and physical dimensions before presenting comparisons
or printing the selected A4/A5 specimens. The matching browser/font environment
and Poppler's `pdffonts` utility are required. Browser and digital PDF checks
remain separate from actual macOS WKWebView and physical-printer acceptance.

## Historical archives

### Archived RC30 acceptance

Run this section from the matching **RC30 source checkout**. Build that
distribution and retain the exact final RC29 `dist/` as a
separate baseline. The compact handoff includes it at `baselines/rc29/dist`.
The public source retains both final RC29 catalogue records with their original
SHA-256 identities. A public clone needs the baseline distribution from the
handoff for browser comparisons; ordinary source checks do not require it.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc30.zip
python scripts/reproduce_rc30.py \
  --previous-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc30.zip \
  --output evidence/rc30/my-acceptance-run
python scripts/make_rc30_report.py \
  --evidence evidence/rc30/my-acceptance-run \
  --output evidence/rc30 --pdf
```

Choose a **new acceptance directory for every attempt**. The runner preserves
failed logs and binds every stage to the frozen distribution, runtime archive,
source, fixtures, tools, browser lock, and comparison consumer. An edit during
acceptance stops the run. Git metadata is optional, so the compact archive can
run these checks without its original repository.

The 18 serial stages cover sequence captions with distant replies, class
headings, provider error classification and fallback, request isolation and
cancellation, ESM and playground consumers, the extracted runtime, and all 360
catalogue manuscripts at A4 and A5 in Chromium and Linux WebKit. The catalogue
comparison checks source identity, missing text, geometry, diagnostics, page
fit, and measured text size against the retained final RC29 observations.
A single-stage run with `--only <stage-name>` is explicitly partial and cannot
receive `completeAcceptance: true`.

Use the matching browser and font environment described above. The proof
generator also requires Poppler's `pdffonts` utility. An accepted browser run
and browser-printed PDF do not establish macOS host or physical-printer
acceptance. Historical observations remain comparison inputs; they are not
counted as newly executed measurements.

The [offline exporter](public-source.md) produces and verifies the exact public
source tree without network access, credentials, or the full recovered history.
The handoff packager keeps the original RC27 history baseline separately from
the RC29 comparison baseline used by this release.

### Archived RC29 acceptance

Run this section from the matching **RC29 source checkout**. Build that
distribution and retain the actual MIT-amended RC28 `dist/`
as a separate baseline. The compact handoff includes it at `baselines/rc28/dist`.
A public clone needs this baseline from the handoff before running the focused
before/after comparisons; its normal source checks do not need that archive.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc29.zip
python scripts/reproduce_rc29.py \
  --previous-dist /path/to/rc28/dist \
  --runtime /tmp/zugumi-runtime-rc29.zip \
  --output evidence/rc29/my-acceptance-run
python scripts/make_rc29_report.py \
  --evidence evidence/rc29/my-acceptance-run \
  --output evidence/rc29 --pdf
```

Use a **new acceptance directory for every attempt**. The runner refuses an
existing directory, preserves failed logs, and hashes the tested assets, source,
measurement tools, manuscripts, manifests, browser lock, and playground inputs
throughout the run. An edit during acceptance stops the run. Git metadata is
optional, so an extracted compact source archive can run the same checks.

The serial stages cover ER headings, compact flowchart connectors, natural
sequence-caption columns, request isolation and cancellation, module and
playground consumers, the extracted runtime, and all 360 catalogue manuscripts
at A4 and A5 in both browsers. `--only <stage-name>` is an explicitly partial
run and cannot be reported as full acceptance. The pinned browser and font
environment is required.

These strict comparison commands target the recorded Linux environment. The
connector comparison additionally needs the **Liberation Mono** regular font
resolved by Fontconfig. The PDF generator embeds those original font bytes and
reads their copyright notice from
`/usr/share/doc/fonts-liberation/copyright`, the path supplied by the matching
Debian/Ubuntu font package. It also uses Poppler's `pdffonts` utility. Install
these inputs before the full run; merely installing Playwright does not supply
the fonts, notices, or PDF inspection tools. The corresponding font identity is
recorded in the focused comparison and checked again when generating proofs.

The retained RC28 catalogue was measured before the MIT amendment. It remains
unchanged. The runner verifies the separate byte comparison proving that the
amendment only changed the original-code license banner and left executable
content identical. Focused comparisons execute the actual MIT-amended bundle.
New measurements always identify the current build; historical observations
are never presented as freshly executed tests.

The [offline exporter](public-source.md) can produce and verify the exact public
source tree without network access, credentials, or the full recovered history.


### Archived RC28 acceptance

Run this section from the matching **RC28 source checkout restored from its
handoff**. The archived runner intentionally rejects another
package version. Build that RC28 distribution and keep the actual RC27 `dist/`
directory separately. The runner checks the baseline SHA-256 before executing
and binds every stage to that RC28 core bundle. It runs browser work in
sequence so that parallel browser processes do not exhaust a small host.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc28.zip
python scripts/reproduce_rc28.py \
  --previous-dist /path/to/rc27/dist \
  --runtime /tmp/zugumi-runtime-rc28.zip
```

The runner covers focused message spacing, caption whitespace, legacy sequence
columns, the browser module entry, the English example, the extracted runtime, and all 360 catalog
manuscripts at A4 and A5 in Chromium and WebKit. It then compares the new catalog
to the preserved RC27 record. A failed stage stops the run; its log and exit code
remain in `evidence/rc28/`. `--only <stage-name>` permits an explicit targeted
retry without silently skipping the failure. The browser/font lock must be
available for the strict catalog and package stages.

The comparison checks identical manuscript hashes and environments, source
preservation, new failures, lost fits, missing labels, out-of-bounds text, broken
references, new diagnostics, and smaller measured text. It preserves known
diagnostics as known limitations. It does not replace visual inspection of the
changed drawings or certify arbitrary Mermaid input.

### Archived candidates

From an extracted historical kit:

```sh
python scripts/check_archive.py /path/to/zugumi-0.1.0-rc.27.zip
```

The verifier checks its manifest and patch identity. `--baseline-repo /path/to/repo` enables the matching baseline reconstruction; `--previous-candidate /path/to/previous.zip` checks the independent incremental patch. `--rebuild` additionally needs the pinned Bun toolchain and dependency cache and compares built assets with the archived distribution.

For limited temporary storage, `--previous-temp-root /path/to/other-volume` places the previous-kit extraction on another volume. This is not a way to skip provenance checks. The original `.docs/handoff.md` and each release's acceptance report in the full-history handoff identify the matching inputs.

## macOS and host validation

The Linux browser suite is useful for the shared JavaScript paths, but Linux WebKit is not macOS WKWebView. Use [the macOS procedure](../integration/macos/README.md) for actual host PDF checks, final scale, fonts, pagination, and print acceptance. A host integration change should also verify that the complete source SVG remains recoverable after slicing.

Before distribution, follow [package verification](package.md) and [the license guide](licensing.md). Regenerate notices and source inventories together with any changed third-party dependency.
