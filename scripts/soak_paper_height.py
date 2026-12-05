"""Sustain real height changes in the offline comparison page and check every displayed/saved pair."""

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)

sys.path.insert(0, str(ROOT / "tests"))
from inspect_workbench import open_page, settled

CASES = (
    (None, None),
    (220, 168),
    (250.1, 146),
    (142, 180),
    (70, 165),
    (205, 70),
    (195.5, 176.5),
)
URL_METER = """
(() => {
  const create=URL.createObjectURL.bind(URL), revoke=URL.revokeObjectURL.bind(URL);
  const active = new Set();
  URL.createObjectURL=(blob) => {
    const url=create(blob);
    if (blob.type.startsWith('image/svg+xml')) active.add(url);
    return url;
  };
  URL.revokeObjectURL=(url) => {active.delete(url);return revoke(url)};
  window.activeDiagramURLs = () => [...active].sort();
})();
"""
DISPLAY = """
() => {
  const cols=[...document.querySelectorAll('.column')];
  const sheets=cols.map(col => {
    const svg=col.querySelector('.drawing svg'), save=col.querySelector('.save');
    return {paper:col.dataset.size,
      heightPt:svg ? parseFloat(svg.getAttribute('height')) : null,
      heightValue:col.querySelector('.area-spec').textContent,
      url:save.hidden ? null : save.href, filename:save.download,
      edges:col.querySelectorAll('.drawing svg [data-zg-rule="edge"]').length};
  });
  return {sheets,urls:window.activeDiagramURLs()};
}
"""


def run(browser, seconds, minimum, pause):
    count, superseded = 0, 0
    times, errors = [], []
    budgets = {}
    inputs = bundle_hashes()
    ui = comparison_hashes()
    with browser_session(engine=browser, strict=True) as (ctx, env, remote):
        ctx.add_init_script(URL_METER)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_page(
            page, ROOT, "manuscript=field-notes&engine=print&theme=shiokaze&mode=proof"
        )
        page.locator("#open-height").click()
        a4, a5 = page.locator("#height-a4"), page.locator("#height-a5")
        start = time.monotonic()
        while count < minimum or time.monotonic() - start < seconds:
            limits = CASES[count % len(CASES)]
            t = time.monotonic()
            if count % 5 == 0:
                page.evaluate("""() => {
                   document.getElementById('height-a4').value='80';
                   document.getElementById('height-form').requestSubmit();
                   document.getElementById('height-a4').value='190';
                   document.getElementById('height-form').requestSubmit();
                }""")
                superseded += 1
            for field, lim in zip((a4, a5), limits, strict=True):
                field.fill("" if lim is None else str(lim))
            page.locator("#apply-height").click()
            settled(page)
            actual = page.evaluate(DISPLAY)
            assert not errors and not remote, (errors, remote)
            expected_urls = []
            for sheet, cap, default in zip(
                actual["sheets"], limits, (267, 180), strict=True
            ):
                assert (
                    sheet["heightPt"] is not None
                    if cap is None or cap >= 142
                    else sheet["heightPt"] is None
                ), (limits, sheet)
                if cap is not None:
                    assert f"{cap} mm" in sheet["heightValue"]
                if sheet["heightPt"] is None:
                    assert not sheet["url"] and sheet["edges"] == 0
                    continue
                expected_urls.append(sheet["url"])
                assert sheet["url"] and sheet["edges"] == 14
                height = sheet["heightPt"] * 25.4 / 72
                assert height <= (cap or default) + 0.025
                if cap:
                    assert abs(cap - height) < 0.03, (limits, sheet)
                else:
                    assert f"{sheet['paper']}h" not in sheet["filename"]
                previous = budgets.setdefault((sheet["paper"], cap), round(height, 3))
                assert abs(previous - height) < 0.002
            assert sorted(expected_urls) == actual["urls"], (limits, actual)
            times.append((time.monotonic() - t) * 1000)
            count += 1
            if count == 1 or count % 80 == 0:
                print(
                    f"{browser} {count} selections; {(time.monotonic() - start):.1f} seconds",
                    flush=True,
                )
            if pause:
                time.sleep(min(pause, max(0, seconds - (time.monotonic() - start))))
        elapsed = time.monotonic() - start
    assert inputs == bundle_hashes() and ui == comparison_hashes()
    ordered = sorted(times)
    return {
        "browser": browser,
        "bundleSHA256": inputs,
        "comparisonSHA256": ui,
        "environment": env,
        "durationSeconds": round(elapsed, 3),
        "selections": count,
        "supersededPairs": superseded,
        "externalRequests": remote,
        "pageErrors": errors,
        "activeBlobURLsMatchedEverySelection": True,
        "latencyIncludingControlInputMs": {
            "median": round(statistics.median(times), 2),
            "p95": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 2),
            "max": round(max(times), 2),
        },
        "budgetsMm": [
            {"paper": paper, "requested": limit, "actual": h}
            for (paper, limit), h in budgets.items()
        ],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    cli.add_argument("--seconds", type=int, default=0)
    cli.add_argument("--minimum", type=int, default=14)
    cli.add_argument("--interval", type=float, default=0)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.minimum < 1 or args.seconds < 0 or args.interval < 0:
        cli.error("invalid workload")
    report = run(args.browser, args.seconds, args.minimum, args.interval)
    if args.output:
        write_json(args.output, report)
    else:
        print(json.dumps(report, ensure_ascii=False))
