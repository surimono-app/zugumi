# RC35 isolated Python verification

The current-source subset passed all 776 selected tests with no failures, errors or skips. The complete historical suite remains incomplete because ten original evidence inputs were unavailable. No product/source change was made.

- Source commit: `ef314ee92b114d6ad29dbbd0adc933bbb17f5b31`.
- Isolated source: `/workspace/scratch/d277936a2e07/python-source-check-rc35-ef314ee`; git archive SHA256 `a657edfc6b9207d337d14e3c4f1973b3ee0d3ff0922ff98cbb3dda9318415faf`.
- Every one of 1654 archived regular source files was rechecked after execution and remained unchanged.
- Current distribution was copied; each file hash is in `python-source-check-rc35-provenance.json`.
- Bun PATH, the pinned Chromium executable and the local WebKit dependency library path were supplied.
- 159 exact historical fixture files were recovered from the already available Site snapshot: 154 referenced RC10 SVGs, one font and four JSON receipts. Each file and its archive origin have recorded SHA256 identities. This does not recover or reconstruct the unavailable original full Git history.

## Outcomes

| Run | Tests executed | Result |
| --- | ---: | --- |
| Complete discovery, first recovery | 789 | 15 errors from unavailable historical inputs; no assertion failures |
| Complete discovery, dependency recovery | 789 | 13 errors from unavailable historical inputs; no assertion failures |
| Explicit current-source subset | 776 | All passed; zero errors, failures or skips |

Discovery enumerates 823 test methods. Four historical classes could not run their setup in complete discovery, so its executed-test count is lower. The subset explicitly excludes 47 historical methods, including four checks that passed only after fixture recovery. Their complete IDs and reasons are in `python-source-check-rc35-subset.json`; no tests were silently skipped. An audit hook recorded no reads of recovered historical fixtures during the subset run.

## Unavailable original inputs

- `evidence/rc10/systems/printed.json`
- `evidence/rc16/routing/routing-readability-chromium.json`
- `evidence/rc19/development-chromium.json`
- `evidence/rc19/native-trials-chromium.json`
- `evidence/rc19/printed.json`
- `evidence/rc19/sequence/sequence-typography-chromium.json`
- `evidence/rc20/state/state-identifier-fit-chromium.json`
- `evidence/rc21/sequence/clearance-controls-chromium.json`
- `evidence/rc21/state/label-background-chromium.json`
- `evidence/rc26/height-controls/height-preservation-chromium.json`

## Records

- `python-source-check-rc35-provenance.json`: immutable source, distribution, recovery provenance and full-run outcomes.
- `python-source-check-rc35-full.log` and `python-source-check-rc35-full-2.log`: complete discovery logs, including the exact missing-file errors.
- `python-source-check-rc35-subset.json` and `python-source-check-rc35-subset.log`: explicit selection and passing current-source result.
- `run_rc35_python_source_subset.py`: the recorded subset runner; it does not modify product code or test definitions.

These checks do not establish macOS WKWebView or physical-printer acceptance.
