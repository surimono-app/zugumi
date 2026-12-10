# Diagnose a stopped ER density check

A native browser crash or navigation timeout can end a check before its producer
writes a final JSON receipt. `scripts/diagnose_er_density.py` runs the existing
ER comment-density producer once and keeps the process logs, measured inputs
and host observations together. It is a diagnostic tool; a successful result
never supplies a stage to release acceptance.

Use the pinned browser, Python, Bun and Japanese fonts from the normal
development environment. Build the current source first, and keep the exact
accepted RC39 distribution in a separate directory. The tool checks all four
RC39 shipping JavaScript hashes. It also records the actual source files,
candidate distribution and producer measurement dependencies. A dirty checkout
is allowed for diagnosis, but its HEAD is explicitly not presented as the exact
source identity; the file hashes identify what was measured.

## Run one bounded diagnostic

Start with the producer's existing reduced-A5 case:

```sh
python scripts/diagnose_er_density.py \
  --browser webkit \
  --previous-dist "$ZUGUMI_RC39_DIST" \
  --output "$ZUGUMI_RESULTS/density-target-diagnostic" \
  --target-only
```

Omit `--target-only` to run the complete density family: 11 public conditions
and 32 direct controls. Chromium can be selected with `--browser chromium`.
Always choose a new output directory outside the source checkout. Existing
evidence is never overwritten or adopted as a successful previous attempt.

The default producer process deadline is 600 seconds. `--max-seconds` changes
that diagnostic deadline only. The tool leaves `ZUGUMI_BROWSER_TIMEOUT_MS` and
rendering settings unchanged and records the actual environment. It does not
retry a failed render or automatically increase a deadline.

## Read the result

| File | Meaning |
| --- | --- |
| `diagnostic.json` | Source identity, each phase's real exit result, input checks and explicit diagnostic-only status |
| `inputs-before.json`, `inputs-after.json` | Hashes of source and JavaScript inputs; the final check is attempted after producer failure as well |
| `environment-before.json`, `environment-after.json` | The existing strict environment fingerprint, including both pinned browser distributions and Japanese font faces |
| `producer.log` | Producer output and native browser stderr with `DEBUG=pw:browser` enabled |
| `*-resources.jsonl` | Approximately one shared-host capacity sample per second while the corresponding subprocess runs |
| `diagnostic-error.log` | Wrapper exception traceback, including secondary cleanup notes when available |
| `producer/` | The producer's saved SVGs, measurements and images, including any partial output before failure |

Environment measurement uses the same two-browser fingerprint as resumable
acceptance. These startup checks do not run the release plan. The second
environment measurement runs only after a successful producer. A failed
producer keeps its existing evidence and does not launch another browser to
attempt recovery. An unmeasured final environment is recorded as unknown.

The resource samples describe the shared host. They are not a measurement of
memory owned exclusively by Zugumi. Missing cgroup counters are `null`, not
zero. Low available memory, filesystem capacity or a browser stderr message
may guide further investigation, but none alone establishes the cause of a
native crash. On POSIX, deadline cleanup sends SIGTERM and then SIGKILL to the new process
group created for the diagnostic producer. Playwright can start browsers in
separate process groups. Their shutdown depends on Playwright's driver
shutdown handling or pipe closure; this wrapper does not independently track
and verify termination of those separate groups.

`passed: true` requires successful producer execution, a receipt matching the
requested conditions and pinned environment, and unchanged input identities.
Every result retains `completeAcceptance: false` and
`acceptedStageContribution: 0`. A terminally failed release run remains failed
even if this separate diagnostic later passes. See the
[full RC40 gate](rc40-acceptance.md) for the required fresh acceptance and
[browser cleanup contract](browser-resource-lifecycle.md) for error handling.

## Source regression checks

```sh
python -m unittest discover -s tests -p test_diagnose_er_density.py
```

The tests exercise normal and failing child processes, deadlines, cancellation,
input and receipt mismatches, and preservation of evidence. They do not stand
in for a pinned-browser diagnostic or final SVG inspection.
