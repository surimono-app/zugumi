# Reproduce the Zugumi 1.0.0 release checks

A renderer can look correct in the host page and change when a reader opens the saved diagram. The stable plan repeats the [RC42 checks](rc42-acceptance.md), reopens standalone Gantt and requirement SVGs, tests two offline recipients and adds an explicit comparison with RC42. The 102 stages run in order, with 51 per browser.

## Prepare a single build

Use a clean checkout of the implementation commit identified in the release record. Release records added later have their own commit. Keep new evidence and shipping archives outside the checkout. Provision the [pinned browser, Python, font and Bun environment](development.md) before going offline. Use Bun 1.3.14 with the locked dependencies, both engines from the [browser lock](../scripts/browser-lock.json) and Python with assertions enabled.

```sh
bun install --frozen-lockfile
bun run lint
bun run typecheck
bun run test
bun run build
python3 -B tests/inspect_bundle.py
```

Compare a fresh [Python test selection](python-source-checks.md) with the committed selection and execute the committed one. Keep both the execution log and its receipt. The 47 named historical exclusions require separate inputs. A pass covers only the selected tests. Check that the rebuilt audit and the rest of the checkout are clean before freezing the source.

## Restore the inputs

Set `REFS` to an absolute directory of restored distributions. Each distribution directory must contain the exact archived JavaScript entries for its role.

| Directory under `REFS` | Reference |
| --- | --- |
| `previous` | Accepted RC42. Check the [release record](../evidence/rc42/verification.json) and [archive](../evidence/rc42/raw-archive.json). |
| `baselines/rc41/dist` | Accepted RC41 for the retained comparisons. See the [RC41 archive](../evidence/rc41/raw-archive.json). |
| `rc40-checkpoint`, `rc40-pre-a5`, `rc40-frozen` | Three distinct RC40 inputs from the [previous procedure](rc42-acceptance.md#supply-the-comparison-inputs). |
| `baselines/rc29/dist` through `baselines/rc39/dist` | Original distribution for each of the eleven historical roles. |

Retain the checked-in reference receipts and catalogues. All comparisons must use the expected bytes. The [runner](../scripts/reproduce_v1.py) checks the four accepted RC42 JavaScript identities, both RC42 catalogue hashes and the earlier roles recorded in that release. Never regenerate a reference from the new renderer.

Use a fresh directory `OUT` outside the checkout. Produce both archives from the same build. Verify their filenames, versions, contents, checksums, provider roles, license notices and corresponding source. Keep both ZIPs and their checksums for every invocation.

```sh
python3 -B scripts/package_runtime.py "$OUT/zugumi-1.0.0-runtime.zip"
python3 -B scripts/package_runtime.py "$OUT/zugumi-1.0.0-runtime-host.zip" \
  --host-mermaid comparison/vendor/mermaid-12.2.0.min.js
```

## Run in separate processes

The following Bash command starts a bounded first interval. Keep all input paths, runtime bytes, environment and the output volume fixed. Mount the source and comparisons read-only. Give the runner exclusive access to its evidence directory.

```bash
args=(
  --previous-dist "$REFS/previous"
  --checkpoint-dist "$REFS/rc40-checkpoint"
  --pre-a5-dist "$REFS/rc40-pre-a5"
  --frozen-rc40-dist "$REFS/rc40-frozen"
  --runtime "$OUT/zugumi-1.0.0-runtime.zip"
  --host-runtime "$OUT/zugumi-1.0.0-runtime-host.zip"
  --output "$OUT/acceptance"
)
for release in {29..39} 41
do
  args+=("--rc${release}-regression-dist" "$REFS/baselines/rc${release}/dist")
done
python3 -B scripts/reproduce_v1.py "${args[@]}" --max-stages 3
```

An intentional pause returns 75. Verify the checkpoint, completed artifacts and lock, confirm the previous process has exited, then recreate the same arguments in a new container and append `--resume --max-stages N` in place of the first interval's `--max-stages 3`. Set `N` to the number of stages until the next boundary. The release schedule ends each interval at the following cumulative counts.

- Chromium ends at 3, 6, 11, 16, 21, 26, 31, 36, 41, 46 and 51.
- WebKit starts in a fresh container at 52 and pauses after 54, 57, 62, 67, 72, 77, 82, 87, 92 and 97. It completes at 102.

Keep failed runs separately. Never combine partial attempts or substitute a focused run for a full plan. A different source, accepted reference, command plan or environment needs independent evidence.

## Inspect the saved results

```sh
python3 -B scripts/v1_receipts.py "$OUT/acceptance"
```

Require a complete successful receipt, every stage and its files, and zero regressions. The two engines render 360 manuscripts at A4 and A5, for 1,440 conditions in total. Reusing this output for the retained and new comparisons does not increase that count. Review continuing diagnostics and any newly fitting pages.

- Check the date, row, rotation and outline of the [Gantt milestones](../scripts/gantt_milestones_receipts.py). Preserve explicit settings and fixed-layout controls.
- Inspect the [requirement fields](../scripts/requirement_fields_receipts.py) in a standalone reader as well as in the browser. The same browser pixels can conceal a lost word space in a different SVG consumer.
- Check [offline recipients](../scripts/offline_recipient_receipts.py) for the two archive roles at both sizes, the provider's actual source text, the reopened SVG and the missing-provider response.
- Exercise the [local SDK](package.md) outside the project. Include ES module and classic clients, NodeNext and Bundler type checks, the local installation, license files and notices.

Record opened images, vector conversions, browser print PDFs, [macOS WKWebView](../integration/macos/README.md) and physical print observations separately. Check the [documented limits](compatibility.md#current-limitations) before attributing a diagnostic to a regression.
