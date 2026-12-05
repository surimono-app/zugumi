"""Exercise folding, paper budgets, real file imports and stale responses in one long session."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_manuscript_session import CHECK, WATCH
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import open_page

SCRIPT = (Path(__file__).parent / "browser/folding-session.mjs").read_text()
SELECTIONS = [
    ("fold-horizontal", "linear", "overflow", "proof", None, "rows"),
    ("fold-reverse", "linear", "elongated", "proof", None, "rows"),
    ("fold-branch", "branches", "overflow", "proof", "normal", "columns"),
    ("fold-branch", "branches", "elongated", "proof", "columns", "columns"),
    ("fold-branch", "linear", "overflow", "proof", "normal", "rejected"),
    ("fold-branch", "off", "elongated", "view", "normal", "normal"),
    ("cycle", "branches", "elongated", "proof", "normal", "normal"),
    ("field-notes", "branches", "overflow", "view", "normal", "normal"),
    ("decision", "off", "overflow", "proof", "normal", "normal"),
]


def state(id_, policy, trigger, mode, a4, a5, theme="sumikei", height=None):
    return {
        "id": id_,
        "policy": policy,
        "trigger": trigger,
        "mode": mode,
        "theme": theme,
        "height": height or {},
        "expected": {"A4": a4, "A5": a5},
    }


def settled(page):
    page.wait_for_function(
        "() => document.getElementById('papers').getAttribute('aria-busy') === 'false'",
        polling=25,
    )


def run(browser, project, report, minutes, pause_seconds=0):
    times, errors, tally = [], [], Counter()
    count, late, imports, peak_nodes = 0, 0, 0, 0
    with (
        TemporaryDirectory() as directory,
        without_japanese_fonts(Path(directory)),
        browser_session(engine=browser) as (ctx, env, network),
    ):
        page = ctx.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("crash", lambda _: print("Browser page crashed", flush=True))
        page.add_init_script(WATCH)
        open_page(page, project, "manuscript=fold-branch&engine=print&mode=proof")
        page.evaluate(SCRIPT)
        began = monotonic()
        while not count or monotonic() - began < minutes * 60:
            page.set_viewport_size({"width": 390 if count % 2 else 1200, "height": 844})
            cycle = [state(*spec) for spec in SELECTIONS]
            cycle += [
                state(
                    "fold-branch",
                    "branches",
                    "elongated",
                    "proof",
                    None,
                    "rejected",
                    height={"A5": 12},
                ),
                state(
                    "fold-horizontal",
                    "linear",
                    "overflow",
                    "view",
                    None,
                    None,
                    theme=("aizuri" if count % 2 else "wakaba"),
                    height={"A4": 90, "A5": 60},
                ),
            ]
            if count % 2:
                cycle.reverse()
            # Simulate overlapping UI selections. Both old SVGs are fully rendered,
            # then intentionally held until the new choice is visible.
            page.evaluate("flag=>foldRun.defer(flag)", count % 2 == 1)
            old = state(
                "decision", "branches", "elongated", "proof", "normal", "normal"
            )
            page.evaluate("s=>foldRun.select(s)", old)
            page.wait_for_function("() => foldRun.started === 2", polling=25)
            for i, choice in enumerate(cycle):
                t = monotonic()
                if i == 0:
                    page.evaluate(
                        "s=>{foldRun.releaseOld=foldRun.supersede(s)}", choice
                    )
                else:
                    page.evaluate("s=>foldRun.select(s)", choice)
                try:
                    settled(page)
                except Exception:
                    print(f"Drawing timed out in loop {count + 1}, selection {choice}, "
                          f"after {tally.total()} verified sheets", flush=True)
                    raise
                if i == 0:
                    page.evaluate("() => foldRun.release()")
                    late += 2
                    page.wait_for_function(
                        "n=>foldRun.finishedOld===n", arg=late, polling=25
                    )
                kinds = page.evaluate("s=>foldRun.check(s)", choice)
                live = page.evaluate(CHECK)
                tally.update(kinds)
                peak_nodes = max(peak_nodes, live["nodes"])
                times.append(1000 * (monotonic() - t))
                if pause_seconds:
                    sleep(pause_seconds)
            # Each loop uses a unique actual upload to make stale file completions observable.
            imported = state(
                "semicolon", "linear", "elongated", "proof", "normal", "normal"
            )
            imported["source"] = f"flowchart LR\nA[校正] --> B[出稿]\n%% {count}"
            recipe = {
                "format": "zugumi-comparison",
                "version": 3,
                "source": imported["source"],
                "manuscript": imported["id"],
                "engine": "print",
                "theme": imported["theme"],
                "mode": "proof",
                "heightMm": {},
                "appearance": {},
                "paperFold": "linear",
                "paperFoldWhen": "elongated",
            }
            n = page.evaluate("foldRun.completed")
            page.locator("#import-file").set_input_files(
                {
                    "name": "session.zugumi.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(recipe).encode(),
                }
            )
            page.wait_for_function(
                "([n,s])=>foldRun.completed>n&&document.getElementById('source').textContent===s",
                arg=[n, imported["source"]],
                polling=25,
            )
            tally.update(page.evaluate("s=>foldRun.check(s)", imported))
            imports += 1
            live = page.evaluate(CHECK)
            page.evaluate("() => document.getElementById('undo-import').click()")
            settled(page)
            tally.update(page.evaluate("s=>foldRun.check(s)", cycle[-1]))
            live = page.evaluate(CHECK)
            assert not errors and not network, (errors, network)
            count += 1
            if count == 1 or count % (5 if pause_seconds else 30) == 0:
                print(
                    f"{count} loops, {tally.total()} sheets checked, {monotonic() - began:.1f}s, "
                    f"{live['nodes']} elements, {live['live']} live / {live['created']} allocated SVG URLs",
                    flush=True,
                )
        rows = {
            "browser": env[browser],
            "minutes": round((monotonic() - began) / 60, 3),
            "pauseBetweenSelectionsSeconds": pause_seconds,
            "loops": count,
            "paperStates": tally.total(),
            "results": dict(tally),
            "staleCompletedOrFailedCallsIgnored": late,
            "recipesImportedAndUndone": imports,
            "svgURLsCreated": live["created"],
            "svgURLsRevoked": live["revoked"],
            "liveSVGs": live["live"],
            "peakDOMElements": peak_nodes,
            "medianSwitchAndValidationMs": round(median(times), 2),
            "switchAndValidationP95Ms": round(sorted(times)[int(len(times) * 0.95)], 2),
            "bundleSHA256": bundle_hashes(project),
            "comparisonSHA256": comparison_hashes(project),
            "externalRequests": network,
            "pageErrors": errors,
        }
        assert page.evaluate("foldRun.deferredStarts") == late
        assert live["created"] - live["revoked"] == live["live"] <= 2
        write_json(report, rows)
        print(
            json.dumps(
                {
                    k: v
                    for k, v in rows.items()
                    if k not in {"bundleSHA256", "comparisonSHA256"}
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", required=True, choices=("chromium", "webkit"))
    p.add_argument("--project", type=Path, default=ROOT)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--minutes", type=float, default=15)
    p.add_argument("--pause-seconds", type=float, default=0,
                   help="Pause between verified paper-setting changes, outside the latency measurement")
    opts = p.parse_args()
    run(opts.browser, opts.project.resolve(), opts.output, opts.minutes, opts.pause_seconds)
