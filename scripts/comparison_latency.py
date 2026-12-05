"""Diagnose slow UI selections without changing the browser's 30-second acceptance limit."""

import argparse
import json
import os
import threading
from collections import deque
from itertools import product
from pathlib import Path
from time import monotonic

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeout

INSTRUMENT = """() => {
  const mark = (what, phase) => console.debug('zugumi-latency ' + JSON.stringify({
    what, phase, index: window.selectionIndex, ms: Math.round(performance.now())
  }));
  // Preserve the original promise and method receiver while reporting completion.
  const trace = (target, name) => {
    const original = target[name];
    const wrapper = function(...args) {
      mark(name, 'start');
      try {
        const work = original.apply(this,args);
        Promise.resolve(work).then(()=>mark(name,'fulfilled'),()=>mark(name,'rejected'));
        return work;
      } catch (e) { mark(name, 'threw'); throw e; }
    };
    Object.defineProperty(target, name, {value: wrapper, configurable:true});
  };
  trace(Zugumi, 'renderDiagram');
  trace(mermaid, 'parse');
  trace(mermaid, 'render');
  let last=performance.now();
  setInterval(()=>{const now=performance.now(); if(now-last>1500)mark('timerDelay',Math.round(now-last));last=now;},250);
}"""

CHOOSE = """([index,values]) => {
  window.selectionIndex = index;
  for (const [id, value] of Object.entries(values)) document.getElementById(id).value=value;
  document.getElementById('mode').dispatchEvent(new Event('change',{bubbles:true}));
}"""


def check(project, engine, strict, seconds, order, report):
    # This host-side sampler runs independently of the browser and Playwright's
    # selector polling. A stall in the whole environment also delays this thread.
    stop = threading.Event()
    host_samples = deque(maxlen=140)
    longest_host_gap = [0.0]

    def sample_host():
        last = monotonic()
        while not stop.wait(0.5):
            now = monotonic()
            gap = round((now - last) * 1000)
            longest_host_gap[0] = max(longest_host_gap[0], gap)
            host_samples.append(
                {
                    "time": round(now, 2),
                    "intervalMs": gap,
                    "linuxLoad1": round(os.getloadavg()[0], 2),
                }
            )
            last = now

    thread = threading.Thread(target=sample_host, daemon=True)
    cases = []
    timeouts = []
    slowest = []
    trace = deque(maxlen=150)
    long_browser_intervals = []
    thread.start()
    try:
        with browser_session(strict=strict, engine=engine) as (ctx, meta, network):
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))

            def console(message):
                if message.text.startswith("zugumi-latency "):
                    record = json.loads(message.text.removeprefix("zugumi-latency "))
                    record["receivedAt"] = round(monotonic(), 2)
                    trace.append(record)
                    if record["what"] == "timerDelay":
                        long_browser_intervals.append(record)

            page.on("console", console)
            page.goto((project / "comparison/index.html").resolve().as_uri())
            page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
            page.evaluate(INSTRUMENT)
            menus = page.evaluate(
                "()=>['manuscript','engine','theme','mode'].map(id=>[...document.getElementById(id).options].map(x=>x.value))"
            )
            if order == "suspect":
                combinations = [
                    ("newline", "mermaid", theme, mode)
                    for theme in ("sumikei", "shoseki")
                    for mode in ("view", "proof")
                ]
            else:
                all_choices = list(product(*menus))
                combinations = (
                    all_choices
                    if order == "catalog"
                    else all_choices[93:] + all_choices[:93]
                )
            start = monotonic()
            while not cases or monotonic() - start < seconds:
                index = len(cases)
                values = dict(
                    zip(
                        ("manuscript", "engine", "theme", "mode"),
                        combinations[index % len(combinations)],
                        strict=True,
                    )
                )
                before = monotonic()
                page.evaluate(CHOOSE, [index, values])
                try:
                    page.locator('#papers[aria-busy="false"]').wait_for(
                        state="attached", timeout=30000
                    )
                except BrowserTimeout:
                    note = {
                        "selection": index,
                        "values": values,
                        "seconds": round(monotonic() - before, 2),
                        "recentBrowserEvents": list(trace)[-24:],
                        "hostSamples": list(host_samples)[-64:],
                    }
                    try:
                        note["stateAfterLimit"] = page.locator("#papers").evaluate(
                            "p=>({busy:p.getAttribute('aria-busy'),fonts:document.fonts.status,visibility:document.visibilityState})",
                            timeout=2000,
                        )
                    except BrowserError as err:
                        note["stateAfterLimitError"] = str(err)
                    timeouts.append(note)
                    # Report the original timeout even if a delayed page eventually
                    # recovers. This diagnostic phase does not mark it as a pass.
                    try:
                        page.locator('#papers[aria-busy="false"]').wait_for(
                            state="attached", timeout=60000
                        )
                        note["eventualCompletionSec"] = round(monotonic() - before, 2)
                    except BrowserTimeout:
                        note["stillPendingAfterSecondWait"] = True
                        break
                elapsed = round((monotonic() - before) * 1000, 1)
                cases.append(elapsed)
                slowest.append(
                    {"selection": index, "values": values, "elapsedMs": elapsed}
                )
                slowest.sort(key=lambda row: row["elapsedMs"], reverse=True)
                del slowest[4:]
            duration = round(monotonic() - start, 2)
    finally:
        stop.set()
        thread.join()
    out = {
        "browser": meta,
        "comparisonSHA256": comparison_hashes(project),
        "bundleSHA256": bundle_hashes(project),
        "order": order,
        "seconds": duration,
        "completedSelections": len(cases),
        "maxElapsedMs": max(cases, default=None),
        "slowest": slowest,
        "hostSamplerNominalIntervalMs": 500,
        "maxObservedHostIntervalMs": longest_host_gap[0],
        "observedBrowserTimerGapsOver1500Ms": long_browser_intervals,
        "timeoutsAt30Seconds": timeouts,
        "pageErrors": errors,
        "externalRequests": network,
    }
    write_json(report, out)
    print(engine, order, len(cases), duration, len(timeouts), "timeout(s)")


if __name__ == "__main__":
    pa = argparse.ArgumentParser()
    pa.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    pa.add_argument("--project", type=Path, default=ROOT)
    pa.add_argument("--strict-environment", action="store_true")
    pa.add_argument("--seconds", type=int, default=90)
    pa.add_argument(
        "--order", choices=("suspect", "catalog", "rotated"), default="suspect"
    )
    pa.add_argument("--report", type=Path, required=True)
    a = pa.parse_args()
    check(a.project, a.browser, a.strict_environment, a.seconds, a.order, a.report)
