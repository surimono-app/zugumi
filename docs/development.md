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

## Reproduce 1.0.0

Use the [1.0.0 acceptance procedure](v1-acceptance.md) to restore comparison
inputs, bind both offline distributions and check the saved evidence. The
first WebKit stage needs a fresh container. Retain the same verified output
volume and the same frozen inputs across the browser boundary.

## Reproduce RC41

Choose the exact [implementation commit](https://github.com/surimono-app/zugumi/tree/989eb600c6cd097138afe40b67ffd8bc7725125a)
for this run. The [RC41 plan](rc41-acceptance.md) lists the pinned predecessor
distributions, environment, runtime and resume procedure. Keep browser output
outside the source tree. Its order covers 45 Chromium stages and 45 WebKit
stages. The same 720 paper conditions per engine are compared twice. Review all
46 pages of each proof book, including every overflow explanation.

Use the [current-source Python selection](python-source-checks.md). Keep the
47 named historical exclusions visible. The [RC41 evidence](../evidence/rc41/README.md)
links source results, individual observations, layout comparisons and restoration
data for the full archived run. RC40 is a historical checkpoint. The recovered
86-stage run belongs to source `5217d5c3ca6ae482d3d95a35e493c04549756190`.

## Archived RC39 acceptance

Use the accepted RC39 checkout for this historical procedure. This
version-bound runner must not be used to accept an RC40 package.

Build the current distribution and retain the exact final RC38 distribution for
new scaled self-message, horizontal ER and native-size keyword-tab comparisons.
Earlier repairs retain their RC37 through RC29 distributions; the catalogue
comparison uses the two final RC38 records.

```sh
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc39.zip
python scripts/reproduce_rc39.py \
  --previous-dist /path/to/rc38/dist \
  --rc37-regression-dist /path/to/rc37/dist \
  --rc36-regression-dist /path/to/rc36/dist \
  --rc35-regression-dist /path/to/rc35/dist \
  --rc34-regression-dist /path/to/rc34/dist \
  --rc33-regression-dist /path/to/rc33/dist \
  --rc32-regression-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --rc29-regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc39.zip \
  --output evidence/rc39/my-acceptance-run
python scripts/make_rc39_report.py \
  --evidence evidence/rc39/my-acceptance-run \
  --output evidence/rc39/my-review --pdf
```

The complete plan has **66 ordered stages**. Every stage must complete with its
positive, source-bound receipt. Both browsers check all 360 catalogue
manuscripts on A4 and A5, for 1,440 browser/paper conditions. The new focused comparisons cover 48 sequence theme/scale conditions, 24 ER conditions and 24 keyword-tab conditions per engine. They distinguish actual clearance improvements from retained controls. ER horizontal and vertical gutters are measured independently; complete identifiers and comment characters must remain intact. Fixed and explicit-padding drawings must retain their preceding presentation.

Choose a new output directory for every attempt and run Python with assertions
enabled. Source, distribution, runtime, fixtures, comparison inputs and every
generated artifact are frozen and rechecked. The shared acceptance reader
rejects partial, stale or incomplete results before reports or handoffs are
created. Fixed layout, explicit padding, source membership, arrowheads,
readable type and failed-transaction recovery remain part of the verification.

The proof books print selected saved SVGs at their measured size. Embedded
Japanese font subsets and 15 mm margins make the digital output inspectable;
a diagram that exceeds its page remains a diagnostic. The current release
notes describe the intended behavior and limits, while the acceptance and
source-check receipts record which checks actually completed.

See [RC39 changes](releases/rc39.md) and [public-source handoff](public-handoff.md).
The same 47 historical Python exclusions remain explicitly recorded by the
[current-source gate](python-source-checks.md). Native macOS WKWebView and
physical-printer checks must be performed separately.

## Archived RC38 acceptance

Use the matching RC38 checkout for this historical procedure.

Build the current distribution and retain the exact final RC37 distribution for
new sequence theme/scale and vertical ER identifier-clearance comparisons.
Earlier repairs retain their RC36 through RC29 distributions; the catalogue
comparison uses the two final RC37 records.

```sh
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc38.zip
python scripts/reproduce_rc38.py \
  --previous-dist /path/to/rc37/dist \
  --rc36-regression-dist /path/to/rc36/dist \
  --rc35-regression-dist /path/to/rc35/dist \
  --rc34-regression-dist /path/to/rc34/dist \
  --rc33-regression-dist /path/to/rc33/dist \
  --rc32-regression-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --rc29-regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc38.zip \
  --output evidence/rc38/my-acceptance-run
python scripts/make_rc38_report.py \
  --evidence evidence/rc38/my-acceptance-run \
  --output evidence/rc38/my-review --pdf
```

The complete plan has **60 ordered stages**. Every stage must complete with its
positive, source-bound receipt. Both browsers check all 360 catalogue
manuscripts on A4 and A5, for 1,440 browser/paper conditions. The new sequence
comparison distinguishes improved contacts from retained theme/scale controls.
The ER comparison measures top/bottom clearance independently of unchanged
horizontal gutters and preserves the complete unbroken identifiers.

Choose a new output directory for every attempt and run Python with assertions
enabled. Source, distribution, runtime, fixtures, comparison inputs and every
generated artifact are frozen and rechecked. The shared acceptance reader
rejects partial, stale or incomplete results before reports or handoffs are
created. Fixed layout, explicit padding, source membership, arrowheads,
readable type and failed-transaction recovery remain part of the verification.

The proof books print selected saved SVGs at their measured size. Embedded
Japanese font subsets and 15 mm margins make the digital output inspectable;
a diagram that exceeds its page remains a diagnostic. The current release
notes describe the intended behavior and limits, while the acceptance and
source-check receipts record which checks actually completed.

See [RC38 changes](releases/rc38.md) and [public-source handoff](public-handoff.md).
The same 47 historical Python exclusions remain explicitly recorded by the
[current-source gate](python-source-checks.md). Native macOS WKWebView and
physical-printer checks must be performed separately.

## Archived RC37 acceptance

Use the matching RC37 checkout for this historical procedure.

Build the current distribution and retain the exact final RC36 distribution
for the new self-message, single-table ER and standalone SVG language comparisons. Earlier
repairs retain their original RC35, RC34, RC33, RC32, RC31, RC30 and RC29 controls. The
two final RC36 catalogues identify the unchanged 360-manuscript cohort.

```sh
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc37.zip
python scripts/reproduce_rc37.py \
  --previous-dist /path/to/rc36/dist \
  --previous-catalogue-dir evidence/rc36/acceptance-5 \
  --rc35-regression-dist /path/to/rc35/dist \
  --rc34-regression-dist /path/to/rc34/dist \
  --rc33-regression-dist /path/to/rc33/dist \
  --rc32-regression-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --rc29-regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc37.zip \
  --output evidence/rc37/my-acceptance-run
python scripts/make_rc37_report.py \
  --evidence evidence/rc37/my-acceptance-run \
  --output evidence/rc37/my-review --pdf
```

Complete acceptance requires **56 ordered stages** across Chromium and WebKit.
Both catalogue comparisons check A4 and A5 for every manuscript: 1,440 browser
and paper conditions in total. The new focused stages check sequence
self-message clearance, single-table width and saved SVG language. Sequence controls
include fixed layout, explicit padding, custom themes, host scales, authored
blank rows, nested activations, frame membership and final saved SVG ink. ER
controls include repeated application, rejected candidates and rollback after
late measurement faults. All preceding provider and request controls remain.

Choose a **new output directory for every attempt**. The runner freezes source,
helpers, fixtures, consumers, distributions and runtime bytes. It detects new
inputs and hashes every generated file, including SVGs, screenshots, probes and
logs. A process exit code is not enough: each stage receipt must contain its
expected positive results and identify the exact current build, comparison
baseline, browser and font files. Earlier output cannot change between stages.

Run Python normally, without `-O`, `-OO` or a nonzero `PYTHONOPTIMIZE` value.
The runner rejects optimization modes because focused producers use assertions
for semantic checks. A partial `--only` or single-browser run can never acquire
complete acceptance. Failed logs remain in their own attempt directory.

The report and continuation packager use the same read-only acceptance
validator. They recheck the complete stage plan, locally available source and
build inputs, every stage receipt and the full generated file inventory.
External baseline and runtime hashes remain bound to the acceptance record;
the packager additionally verifies their actual supplied bytes.

The comparison reader selects five manuscripts from each engine. Each proof
book has ten pages. Chromium prints the accepted SVG at its recorded size with
embedded Japanese font subsets and 15 mm margins. Each page reports whether its exact
drawing fits; remaining overflows receive a diagnostic page. No diagram is
silently reduced to manufacture a fit. PDF generation requires the pinned browser/font environment
and Poppler's `pdffonts` utility.

The public-source continuation kit carries the exact RC36/RC35/RC34/RC33/RC32/RC31/RC30/
RC29 distributions needed by this runner and the final RC36 catalogues. Its
public-history bundle preserves the actual public Git history. It does not
claim to restore the separate original development-history archive. Ordinary
source checks do not require these historical distributions.

Digital proofs do not establish actual macOS WKWebView or physical-printer
acceptance. See [the RC37 release notes](releases/rc37.md) for the behavior and
remaining limits.

The maintained [current-source Python gate](python-source-checks.md) requires a
clean public snapshot and the exact reviewed test selection. Its discovered
counts grow with the source; the 47 historical exclusions remain individually
locked. Regenerate the selection after changing Python tests or the release
version, then commit the reviewed source before running that gate.

## Historical archives

### Archived RC34 acceptance

Use the matching **RC34 source checkout** for this historical procedure.

Build the current distribution and retain the exact final RC33 `dist/` for the
new sequence-tab, state-terminal, C4-occurrence and authored-caption comparisons. The older
regression controls have separate roles: RC32 for four-table and cyclic ER
layouts, RC31 for the ER branch, RC30 for padding and timeline title spacing,
and RC29 for class headings and provider errors.

```sh
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc34.zip
python scripts/reproduce_rc34.py \
  --previous-dist /path/to/rc33/dist \
  --rc32-regression-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --rc29-regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc34.zip \
  --output evidence/rc34/my-acceptance-run
python scripts/make_rc34_report.py \
  --evidence evidence/rc34/my-acceptance-run \
  --output evidence/rc34/my-review --pdf
```

Complete acceptance requires 38 stages across Chromium and WebKit. Both
catalogue comparisons use the same 360 source manuscripts on A4 and A5.
Focused checks reopen saved SVGs and cover source meaning, protected settings,
malformed geometry and rollback. C4 checks also verify provider restoration
after errors, cancellation and queued requests.

Choose a **new output directory for every attempt**. The runner freezes source,
helpers, fixtures, consumers, distributions and runtime bytes, detects newly
added inputs, and preserves failed logs. A partial `--only` or single-browser
run cannot receive complete acceptance. An extracted compact kit can run the
same checks without Git metadata.

The compact handoff can include `baselines/rc33/dist` and the RC32, RC31, RC30,
RC29 and original RC27 controls. A public clone needs the matching distributions
for browser comparisons; ordinary source checks do not require them. The
handoff packager retains its established `--regression-dist` option for RC29;
the new RC34 runner names that role explicitly as `--rc29-regression-dist`.

The report generator requires complete acceptance and revalidates the input,
stage-receipt, manuscript and SVG hashes. It shows a refused C4 baseline as a
diagnostic because there is no baseline SVG. Each current A4/A5 proof book has
14 pages: seven specimens from each engine, printed by Chromium at their
recorded dimensions with 15 mm margins. PDF text remains searchable and its
Japanese font subsets are embedded. The pinned browser/font environment and
Poppler's `pdffonts` utility are required. Digital PDFs do not establish actual
macOS WKWebView or physical-printer acceptance.

<a id="current-rc33-acceptance"></a>

### Archived RC33 acceptance

Use the matching **RC33 source checkout** for the following historical procedure.

Build the current distribution and keep the exact final RC32 `dist/` as the
comparison baseline. Retain RC31 for self-call, authored-row and three-table ER
regressions, RC30 for ER/class padding and timeline regressions, and RC29 for
earlier sequence replies, class headings and provider errors.
These separate defect controls must not be counted as new RC33 improvements.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc33.zip
python scripts/reproduce_rc33.py \
  --previous-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc33.zip \
  --output evidence/rc33/my-acceptance-run
python scripts/make_rc33_report.py \
  --evidence evidence/rc33/my-acceptance-run \
  --output evidence/rc33/my-review --pdf
```

The complete run contains 34 stages. New sequence participant-wrap,
four-table ER and bounded cycle comparisons use the final RC32 distribution. Retained focused
checks use their documented defect controls. The new probes reopen saved SVGs
and exercise fixed layouts, authored settings, malformed inputs and atomic rollback. The two
catalogue comparisons retain the same 360 manuscripts and verify both paper
sizes against the final RC32 records.

The compact handoff includes `baselines/rc32/dist`, `baselines/rc31/dist`,
`baselines/rc30/dist`, `baselines/rc29/dist` and the original RC27 packaging baseline. A public clone
needs these distributions for the browser comparisons; ordinary source checks
do not require them.

Choose **new acceptance and review directories for every attempt**. The report
generator refuses to overwrite an earlier reader or proof book, including the
verified `evidence/rc33/` files supplied in a release checkout. The runner freezes
source files, helpers, fixtures, consumers, distribution and runtime bytes;
adding an input during a run also invalidates that run. It preserves failed
logs, binds the main output records to each completed stage, and distinguishes
partial `--only <stage-name>` runs from complete acceptance. Git metadata is
optional so an extracted compact source kit can use the same runner.

The report generator requires complete acceptance, revalidates its hashes and
checks selected SVGs and source manuscripts before printing. Both browser
engines contribute drawings to each PDF; Chromium performs the print. The
pinned browser/font environment and Poppler's `pdffonts` utility are required.
Digital proofs do not establish actual macOS WKWebView or printer acceptance.

### Archived RC32 acceptance

Use the matching **RC32 source checkout**. Build that distribution and keep the exact final RC31 `dist/` as the
comparison baseline. Retain RC30 for ER/class padding and timeline regressions,
and RC29 for earlier sequence replies, class headings and provider errors.
These separate defect controls must not be counted as new RC32 improvements.

```sh
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime-rc32.zip
python scripts/reproduce_rc32.py \
  --previous-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --regression-dist /path/to/rc29/dist \
  --runtime /tmp/zugumi-runtime-rc32.zip \
  --output evidence/rc32/my-acceptance-run
python scripts/make_rc32_report.py \
  --evidence evidence/rc32/my-acceptance-run \
  --output evidence/rc32/my-review --pdf
```

The complete run contains 28 stages. The timeline title comparison is now part
of that run. New sequence and ER checks reopen saved SVGs and exercise fixed layouts, authored settings, malformed inputs and atomic rollback. The two
catalogue comparisons retain the same 360 manuscripts and verify both paper
sizes against the final RC31 records.

The compact handoff includes `baselines/rc31/dist`, `baselines/rc30/dist`, `baselines/rc29/dist` and the original RC27 packaging baseline. A public clone
needs these distributions for the browser comparisons; ordinary source checks
do not require them.

Choose **new acceptance and review directories for every attempt**. The report
generator refuses to overwrite an earlier reader or proof book, including the
verified `evidence/rc32/` files supplied in a release checkout. The runner freezes
source files, helpers, fixtures, consumers, distribution and runtime bytes;
adding an input during a run also invalidates that run. It preserves failed
logs, binds the main output records to each completed stage, and distinguishes
partial `--only <stage-name>` runs from complete acceptance. Git metadata is
optional so an extracted compact source kit can use the same runner.

The report generator requires complete acceptance, revalidates its hashes and
checks selected SVGs and source manuscripts before printing. Both browser
engines contribute drawings to each PDF; Chromium performs the print. The
pinned browser/font environment and Poppler's `pdffonts` utility are required.
Digital proofs do not establish actual macOS WKWebView or printer acceptance.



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
