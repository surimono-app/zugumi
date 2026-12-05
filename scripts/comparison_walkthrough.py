"""Walk every selector from the packaged comparison page and time each redraw."""

import argparse
import json
import os
from collections import Counter, deque
from itertools import count as sequence
from itertools import product
from math import ceil
from pathlib import Path
from time import monotonic, sleep

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeout

# Install the observer once. A DOM timestamp distinguishes the renderer's busy
# period from browser automation, which may read the finished page later.
OBSERVER = """() => {
  const papers = document.querySelector('#papers');
  new MutationObserver(() => {
    const current = window.comparisonTiming;
    if (current && current.ready === null && papers.getAttribute('aria-busy') === 'false') {
      current.ready = performance.now();
    }
  }).observe(papers, {attributes: true, attributeFilter: ['aria-busy']});
}"""

SELECT = """values => {
  for (const [id, value] of Object.entries(values)) document.getElementById(id).value = value;
  window.comparisonTiming = {start: performance.now(), ready: null};
  document.getElementById('mode').dispatchEvent(new Event('change', {bubbles:true}));
}"""

SNAPSHOT = """() => {
 const status = document.querySelector('#status').textContent;
 const entry = ZugumiCatalog.manuscripts.find(item => item.id === document.querySelector('#manuscript').value);
 const theme = document.querySelector('#theme').selectedOptions[0].text;
 const engine = document.querySelector('#engine').selectedOptions[0].text;
 return {status, live:window.svgObjectUrls.size, sourceMatches:document.querySelector('#source').textContent === entry.source,
  busyMs: window.comparisonTiming.ready - window.comparisonTiming.start,
  sheets:[...document.querySelectorAll('section.column')].map(s=>{
    const svg=s.querySelector('.drawing svg');
    const link=s.querySelector('a.save');
    return {size:s.dataset.size,svg:!!svg,download: !link.hidden && link.hasAttribute('href'),error:!!s.querySelector('.failure'),
      title:s.querySelector('.sheet-heading h2').textContent,
      headerMatches: s.querySelector('.running span').textContent === entry.name &&
        s.querySelector('.running em').textContent === theme && s.querySelector('.folio span').textContent === engine,
      filename: link.download, dimensions:s.querySelector('.dimensions').textContent};
  })};
}"""

DIAGNOSTICS = """papers => ({busy: papers.getAttribute('aria-busy'),
  status: document.getElementById('status').textContent,
  fontStatus: document.fonts.status, visibility: document.visibilityState,
  timing: window.comparisonTiming, now: performance.now()})"""


def summary(values):
    ordered = sorted(values)

    def at(portion):
        return ordered[max(0, ceil(len(ordered) * portion) - 1)]

    return {"median": at(0.5), "p95": at(0.95), "max": ordered[-1]}


def linux_process_memory():
    """PSS for this test's Playwright driver and browser child processes."""
    proc = Path("/proc")
    if not (proc / "self/smaps_rollup").exists():
        return None
    children = {}
    for item in proc.glob("[0-9]*/stat"):
        try:
            parent = int(item.read_text().rsplit(")", 1)[1].split()[1])
            children.setdefault(parent, []).append(int(item.parent.name))
        except (OSError, IndexError, ValueError):
            continue
    pending = deque(children.get(os.getpid(), []))
    descendants = 0
    totals = []
    while pending:
        pid = pending.popleft()
        descendants += 1
        pending.extend(children.get(pid, []))
        try:
            fields = (proc / str(pid) / "smaps_rollup").read_text().splitlines()
            totals.extend(
                int(line.split()[1]) for line in fields if line.startswith("Pss:")
            )
        except OSError:
            continue
    return {
        "readableChildren": len(totals),
        "descendants": descendants,
        "sumPssKiB": sum(totals),
    }


def inspect_routes_in_loupe(page, engine, sequence):
    """Open a real displayed sheet, change its selected edge and release it."""
    page.locator(".inspect-svg:visible").last.click()
    picker = page.locator("#route-edge")
    count = 0
    if engine == "print":
        assert picker.is_visible() and picker.input_value() == ""
        options = picker.locator("option")
        available = options.count() - 1
        if available:
            selected = str(sequence % available)
            picker.select_option(selected)
            assert page.locator("#route-overlay").is_visible()
            assert "mm" in page.locator("#route-readout").inner_text()
            assert (
                page.locator("#route-endpoints").text_content()
                == picker.locator("option:checked").text_content()
            )
            count = 1
    else:
        assert not picker.is_visible()
    page.keyboard.press("Escape")
    page.locator("#loupe").wait_for(state="hidden")
    assert not page.locator("#route-overlay").is_visible()
    return count


def walk(
    project,
    browser,
    strict,
    report,
    min_seconds=0,
    wait_ms=30000,
    trace=None,
    offset=0,
    recovery_ms=0,
    retained_memory=False,
    pause_ms=0,
    inspect_routes=False,
):
    counts = Counter()
    opened_loupes = measured_routes = 0
    measurements = []
    slowest = []
    slow_waits = []
    initial_bundle, initial_ui = bundle_hashes(project), comparison_hashes(project)
    retained = None
    memory_samples = []

    def trace_record(row):
        if trace:
            print(json.dumps(row, ensure_ascii=False), file=trace, flush=True)

    with browser_session(strict=strict, engine=browser) as (ctx, meta, network):
        page = ctx.new_page()
        page.add_init_script("""(() => {
          const active = new Set(); window.svgObjectUrls=active;
          const create=URL.createObjectURL.bind(URL), revoke=URL.revokeObjectURL.bind(URL);
          URL.createObjectURL=file=>{const url=create(file);if(file.type.startsWith('image/svg+xml'))active.add(url);return url};
          URL.revokeObjectURL=url=>{active.delete(url);revoke(url)};
        })()""")
        errors = []
        progress = {"stage": "local-navigation", "completedSelections": 0}

        def crashed(_page=None):
            failure = {
                "browser": meta,
                "failedStage": "browser-crash",
                "lastProgress": dict(progress),
                "lastMemorySample": memory_samples[-1] if memory_samples else None,
                "pageErrors": list(errors),
                "externalRequests": list(network),
            }
            trace_record(failure)
            if report:
                write_json(report, failure)

        page.on("crash", crashed)
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        def wait_for_completed_sheets(timeout):
            # Playwright Python 1.62's Locator.wait_for discards the element handle.
            # The same page is used for thousands of waits; release every handle.
            ready = page.wait_for_selector(
                '#papers[aria-busy="false"]',
                strict=True,
                state="attached",
                timeout=timeout,
            )
            ready.dispose()

        phase = "local-navigation"
        boot = monotonic()
        try:
            page.goto(
                (project / "comparison/index.html").resolve().as_uri(), timeout=30000
            )
            phase = "initial-render"
            progress["stage"] = phase
            wait_for_completed_sheets(30000)
        except BrowserTimeout as exc:
            failure = {
                "browser": meta,
                "failedStage": phase,
                "waitLimitMs": 30000,
                "elapsedMs": round((monotonic() - boot) * 1000),
                "error": str(exc),
                "pageErrors": errors,
                "externalRequests": network,
            }
            trace_record(failure)
            if report:
                write_json(report, failure)
            if not recovery_ms:
                raise
            wait_for_completed_sheets(recovery_ms)
            slow_waits.append(
                {
                    "stage": phase,
                    "observedLimitMs": 30000,
                    "eventualReadinessMs": round((monotonic() - boot) * 1000),
                }
            )
        page.evaluate(OBSERVER)
        menus = {
            k: page.locator("#" + k)
            .locator("option")
            .evaluate_all("opts=>opts.map(o=>o.value)")
            for k in ("manuscript", "engine", "theme", "mode")
        }
        assert [len(menus[k]) for k in menus] == [10, 3, 8, 2], menus
        combinations = list(product(*menus.values()))
        offset %= len(combinations)
        combinations = combinations[offset:] + combinations[:offset]
        cdp = (
            ctx.new_cdp_session(page)
            if browser == "chromium" and (min_seconds or retained_memory)
            else None
        )
        if retained_memory and cdp is None:
            raise ValueError("Retained DOM and heap inspection requires Chromium.")

        def retained_sample():
            return {
                "linuxProcessMemory": linux_process_memory(),
                "heap": cdp.send("Runtime.getHeapUsage"),
                "dom": cdp.send("Memory.getDOMCounters"),
            }

        if retained_memory:
            cdp.send("HeapProfiler.collectGarbage")
            retained = {"initialAfterGC": retained_sample()}
        started = monotonic()
        for index in sequence():
            if min_seconds and index % len(combinations) == 0:
                snapshot = {
                    "completedSelections": index,
                    "seconds": round(monotonic() - started, 1),
                    "linuxLoad1": round(os.getloadavg()[0], 2),
                }
                memory_info = Path("/proc/meminfo")
                if memory_info.exists():
                    line = next(
                        (
                            v
                            for v in memory_info.read_text().splitlines()
                            if v.startswith("MemAvailable:")
                        ),
                        None,
                    )
                    if line:
                        snapshot["hostAvailableKiB"] = int(line.split()[1])
                if cdp:
                    snapshot["linuxProcessMemory"] = linux_process_memory()
                    snapshot["heapBytesWithoutForcedGC"] = cdp.send(
                        "Runtime.getHeapUsage"
                    )
                    snapshot["domCounters"] = cdp.send("Memory.getDOMCounters")
                memory_samples.append(snapshot)
                trace_record({"resourceSample": snapshot})
            if index and index % len(combinations) == 0:
                elapsed = monotonic() - started
                if min_seconds:
                    print(
                        f"{browser}: {index} selections completed, {elapsed:.1f} seconds",
                        flush=True,
                    )
                if elapsed >= min_seconds:
                    break
            source, engine, theme, mode = combinations[index % len(combinations)]
            choices = {
                "manuscript": source,
                "engine": engine,
                "theme": theme,
                "mode": mode,
            }
            start_choice = monotonic()
            progress.update(
                stage="selected-paper-pair",
                index=index,
                choices=choices,
                completedSelections=index,
            )
            trace_record({"index": index, "selected": choices})
            page.evaluate(SELECT, choices)
            try:
                wait_for_completed_sheets(wait_ms)
            except BrowserTimeout:
                failure = {
                    "browser": meta,
                    "failedStage": "selected-paper-pair",
                    "failedSelection": choices,
                    "index": index,
                    "waitLimitMs": wait_ms,
                    "elapsedMs": round((monotonic() - start_choice) * 1000),
                    "pageErrors": errors,
                    "externalRequests": network,
                }
                # Record the selection before asking an unresponsive page for more context.
                trace_record(failure)
                if report:
                    write_json(report, failure)
                try:
                    failure["pageStateAfterTimeout"] = page.locator("#papers").evaluate(
                        DIAGNOSTICS, timeout=2000
                    )
                except BrowserError as exc:
                    failure["pageStateReadError"] = str(exc)
                trace_record(failure)
                if report:
                    write_json(report, failure)
                if not recovery_ms:
                    raise
                wait_for_completed_sheets(recovery_ms)
                slow_waits.append(
                    {
                        "index": index,
                        "selection": choices,
                        "observedLimitMs": wait_ms,
                        "readyAfterMs": round((monotonic() - start_choice) * 1000),
                        "stateAtLimit": failure.get(
                            "pageStateAfterTimeout", failure.get("pageStateReadError")
                        ),
                    }
                )
            observed = page.evaluate(SNAPSHOT)
            wall_ms = round((monotonic() - start_choice) * 1000, 1)
            busy_ms = round(observed["busyMs"], 1)
            assert busy_ms >= 0, (choices, observed)
            measurements.append((wall_ms, busy_ms))
            trace_record({"index": index, "elapsedMs": wall_ms, "busyMs": busy_ms})
            slowest.append(
                {"choices": choices, "elapsedMs": wall_ms, "busyMs": busy_ms}
            )
            slowest.sort(key=lambda row: row["elapsedMs"], reverse=True)
            del slowest[5:]
            sheets = observed["sheets"]
            assert observed["sourceMatches"] and [s["size"] for s in sheets] == [
                "A4",
                "A5",
            ], (choices, observed)
            drawn = sum(s["svg"] for s in sheets)
            assert (
                observed["live"] == drawn
                and f"{drawn} 枚のSVGを生成" in observed["status"]
            ), (choices, observed)
            for sheet in sheets:
                assert (
                    sheet["svg"] == sheet["download"]
                    and sheet["svg"] != sheet["error"]
                    and sheet["size"] == sheet["title"]
                    and sheet["dimensions"]
                    and sheet["headerMatches"]
                ), (choices, sheet)
                if sheet["svg"]:
                    assert (
                        sheet["filename"]
                        == f"{source}-{engine}-{theme}-{sheet['size']}.svg"
                    ), (choices, sheet)
            if inspect_routes and drawn and index % 17 == 0:
                measured_routes += inspect_routes_in_loupe(page, engine, opened_loupes)
                opened_loupes += 1
            if engine == "beautiful" and source == "semicolon":
                assert drawn == 0, (choices, observed)
            if engine == "print" and source in ("field-notes", "cycle", "proof-loop"):
                assert drawn == 2, (choices, observed)
            counts[(mode, drawn)] += 1
            if pause_ms:
                sleep(pause_ms / 1000)
        duration = monotonic() - started
        if retained_memory:
            retained["finalBeforeGC"] = retained_sample()
            cdp.send("HeapProfiler.collectGarbage")
            retained["finalAfterGC"] = retained_sample()
        assert not errors and not network, (errors, network)
    if initial_bundle != bundle_hashes(project) or initial_ui != comparison_hashes(
        project
    ):
        raise RuntimeError("Comparison assets changed during the walkthrough")
    result = {
        "comparisonSHA256": initial_ui,
        "bundleSHA256": bundle_hashes(project),
        "browser": meta,
        "selectorCombinations": len(combinations),
        "startOffset": offset,
        "pauseBetweenSelectionsMs": pause_ms,
        "routeInspection": {
            "enabled": inspect_routes,
            "openedSheets": opened_loupes,
            "measuredEdges": measured_routes,
        },
        "completedSelections": sum(counts.values()),
        "seconds": round(duration, 2),
        "waitLimitMs": wait_ms,
        "recoveryObservationMs": recovery_ms,
        "recoveredWaitTimeouts": slow_waits,
        "resourceSamples": memory_samples,
        "retainedMemoryCheck": retained,
        "selectionsOverWaitLimitByWallClock": sum(
            wall > wait_ms for wall, _ in measurements
        ),
        "selectionElapsedMs": summary([wall for wall, _ in measurements]),
        "inPageBusyMs": summary([busy for _, busy in measurements]),
        "slowestSelections": slowest,
        "blobURLMatchesDisplayedSheets": True,
        "sourceHeadingAndDownloadMatch": True,
        "sheetResults": 2 * sum(counts.values()),
        "observed": {f"{k[0]}-{k[1]}-svg": v for k, v in counts.items()},
        "pageErrors": errors,
        "externalRequests": network,
    }
    if report:
        write_json(report, result)
    print(
        f"{browser}: {result['completedSelections']} selections in {duration:.2f} s, "
        f"longest selection {result['selectionElapsedMs']['max']} ms"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--browser", choices=["webkit", "chromium"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--trace",
        type=argparse.FileType("w", encoding="utf-8"),
        help="Write each selected condition and outcome as JSON lines.",
    )
    parser.add_argument("--min-seconds", type=int, default=0)
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=30000,
        help="Maximum wait for one selected pair of paper sheets.",
    )
    parser.add_argument(
        "--start-offset",
        type=int,
        default=0,
        help="Rotate the exhaustive order when comparing concurrent runs.",
    )
    parser.add_argument(
        "--recovery-ms",
        type=int,
        default=0,
        help="After recording an expired wait, observe this same request for recovery. Zero stops at the first expired wait.",
    )
    parser.add_argument(
        "--measure-retained-memory",
        action="store_true",
        help="Sample retained heap and DOM after garbage collection before and after an independent Chromium run.",
    )
    parser.add_argument(
        "--pause-ms",
        type=int,
        default=0,
        help="Pause after each completed pair, independently of redraw timing.",
    )
    parser.add_argument(
        "--inspect-routes",
        action="store_true",
        help="Exercise the edge inspector periodically during repeated sheet changes.",
    )
    args = parser.parse_args()
    if args.pause_ms < 0:
        parser.error("--pause-ms must be nonnegative")
    walk(
        args.project,
        args.browser,
        args.strict_environment,
        args.report,
        args.min_seconds,
        args.wait_ms,
        args.trace,
        args.start_offset,
        args.recovery_ms,
        args.measure_retained_memory,
        args.pause_ms,
        args.inspect_routes,
    )
