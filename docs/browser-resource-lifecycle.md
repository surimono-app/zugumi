# Browser resource cleanup after a failed check

A browser check can fail while validating the environment, preparing an offline
context, opening the local host page, or rendering a diagram. The shared helpers
in `scripts/browser_env.py` now own each resource immediately after it is
created, so setup errors receive the same cleanup as errors inside the check.

| Resource | Ownership begins | Cleanup order |
| --- | --- | --- |
| Playwright driver | `sync_playwright().start()` returns | Last, after the browser |
| Browser | The engine's `launch()` returns | After its context |
| Browser context | `new_context()` returns | Before the browser |
| Consumer page | `new_page()` returns | Before its temporary host directory is removed |
| Consumer directory | `TemporaryDirectory()` returns | After its page, before the surrounding browser context |

Cleanup attempts continue when an earlier `close()` fails. The first failure
remains the reported exception, including its original traceback. Later cleanup
failures are attached as Python exception notes, naming the resource and the
cleanup error. When the operation succeeds but cleanup fails, that cleanup
failure is raised; it does not turn into a successful check. Cancellation also
attempts cleanup and keeps the original cancellation exception.

This behavior protects failure evidence. A `Page.evaluate: Target crashed` error
must remain visible even if the disconnected browser also rejects a later
`close()` call. Python's standard traceback includes the attached notes; a caller
that stores only `str(error)` would omit them and should retain the traceback as
well. The helpers use the pinned Python 3.12 environment's exception notes.

The helpers do not retry rendering, change timeout values, alter browser/font
pins, or change offline network controls. They attempt orderly cleanup through
Playwright's public APIs; a failing close operation is still reported. This is
not evidence that cleanup caused a previous native browser crash, nor proof that
all native browser failures have been resolved.

## Focused source checks

`tests/test_browser_resource_lifecycle.py` injects failures at environment
inspection, strict identity validation, context creation/configuration, initial
navigation, operation execution and cleanup. It checks cleanup order, preservation
of the first error and cancellation, reporting of secondary errors, and unchanged
offline/timeout controls. Its fixtures require no historical release inputs and
do not start a browser:

```sh
python -m unittest discover -s tests -p test_browser_resource_lifecycle.py
```

These tests cover Python resource ownership. Actual pinned Chromium and WebKit
checks, saved SVG inspection, and complete release acceptance retain their
separate scopes. See [the RC40 acceptance plan](rc40-acceptance.md) and
[frozen acceptance continuation](acceptance-resume.md).
