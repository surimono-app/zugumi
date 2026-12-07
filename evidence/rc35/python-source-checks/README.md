# RC35 current-source Python checks

The successful current-source run is recorded in
[`python-source-checks-pinned.json`](python-source-checks-pinned.json). It ran all
776 selected tests on the independently fetched public source, with the pinned
Chromium environment enabled. All 823 discovered test IDs were accounted for:
776 ran successfully and 47 historical methods were explicitly excluded.
The source and distribution files remained unchanged.

[`python-source-checks.json`](python-source-checks.json) records the initial
unsuccessful environment attempt. Its Chromium executable was not configured,
so five printed-manuscript oracle tests could not start. This attempt is kept
as provenance and is not counted as a successful run.

The wrong-test-ID rejection control is intentional: it changes one selected ID
while retaining the manifest counts and confirms rejection before any test runs.
Neither the initial environment attempt nor this rejection control is counted
as acceptance. The 47 excluded historical methods are not claimed as passing.

The portable runner, exact selection, command logs, inventories and checksums
identify the inputs and results. These source checks are separate from the
44-stage browser acceptance and do not establish physical-printer or native
macOS WKWebView acceptance.
