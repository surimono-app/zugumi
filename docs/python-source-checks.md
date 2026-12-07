# Running the public-source Python checks

`scripts/check_python_source.py` runs every discovered current-source Python
test except 47 explicitly identified historical evidence tests. Those excluded
tests require browser or PDF records that are outside the self-contained public
source. Their exact IDs and reasons are locked in
`scripts/python-source-exclusions.json`; adding a test does not add an exclusion.

The gate requires a clean Git checkout, a rebuilt `dist/` directory, Bun 1.3.14
on `PATH`, and Python with `requirements-dev.txt` installed. The printed-manuscript
oracle tests also require the pinned Chromium and font environment described in
`docs/development.md`. If the pinned browser is not Playwright's default, set
`ZUGUMI_CHROMIUM` to the matching executable before running the gate.

## Select the current test set

After changing Python test files or the package version, prepare a new selection:

```sh
python scripts/check_python_source.py \
  --source /path/to/zugumi \
  --write-selection /path/to/new-python-source-selection.json
```

Selection generation discovers the test IDs and subtracts only the locked 47
historical IDs. It writes the complete selected ID list, the explicit exclusions,
the current release version, and hashes of every `test_*.py` source file. It does
not run the tests or declare them passed. Review the manifest and replace the
maintained `scripts/python-source-selection.json` as part of the source change.
Commit that source before performing the execution gate.

## Execute the reviewed selection

Run the gate against a clean checkout with the selected source version:

```sh
python scripts/check_python_source.py \
  --source /path/to/zugumi \
  --selection /path/to/zugumi/scripts/python-source-selection.json \
  --output /path/to/new-results/python-source-checks.json
```

The result directory must be outside the checkout. The JSON receipt, text log,
and source/distribution inventory must be new files; existing files are never
overwritten. The runner does not install dependencies, recover historical
evidence, change source files, or publish results.

The selection must exactly partition the discovered tests: every discovered ID
is either selected or one of the 47 locked historical exclusions. An added test,
renamed ID, changed Python test file, changed release version, or altered exclusion
reason makes an old selection invalid. Test counts are derived from the current
source instead of retaining an older release's totals.

## What a passing receipt establishes

Every selected test must execute in the manifest's order and report success.
Skipped tests, expected failures, and unexpected successes cannot count as a
complete run. Python optimization is rejected so that assertion-based checks
remain active. A failed or missing test cannot be hidden by preserving the same
total count.

Before execution, tracked bytes and executable modes must match the checkout's
Git objects. The runner rejects symlinked source or distribution paths, extra
untracked source files, and historical evidence outside the public Git snapshot.
After execution, it checks the same source and distribution inventory, clean
tracked state, and unchanged Git HEAD. A test that succeeds while modifying the
source or distribution still produces a failed receipt.

The receipt lists the excluded historical tests individually as
`excluded-not-run`. A passing current-source gate does not claim that those tests
passed, that the original full history was recovered, or that a physical printer
or macOS WKWebView was tested. The immutable RC35 portable recipe remains under
`evidence/rc35/python-source-checks/` for its original verification record.
