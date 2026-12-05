"""Time a complete in-browser render with the same A5 manuscript under four fold policies."""

import argparse
import hashlib
import math
import random
from pathlib import Path
from statistics import median

from browser_env import ROOT, browser_session, clean_consumer, write_json
from make_reading_atlas import manuscripts

SCENARIOS = ("port-relay", "revision-loop", "pocket-decisions", "fold-branch")
MODES = {
    "off": {"paperFold": "off"},
    "auto": {"paperFold": "auto"},
    "snake": {"paperFold": "branches", "paperFoldStyle": "snake", "paperFoldLanes": 3},
    "return": {
        "paperFold": "branches",
        "paperFoldStyle": "return",
        "paperFoldLanes": 3,
    },
}
RENDER = """async ({source, options}) => {
    const api = globalThis.Zugumi;
    const start = performance.now();
    const result = await api.renderDiagram({source, mermaid: globalThis.mermaid, engine:"print",
      theme:api.builtinThemes.shoseki, mode:"view", allowOverflow:true, paper:api.paperPreset("A5"), ...options});
    const ms = performance.now() - start;
    return {ms, ok: result.ok, fits: result.fits, bytes: result.svg?.length ?? 0,
      nodes: result.layout?.nodes.length, edges:result.layout?.edges.length};
}"""


def measure(browser, repeats):
    records = {}
    rng = random.Random(73251)
    docs = {d["id"]: d for d in manuscripts()}
    with (
        browser_session(engine=browser) as (context, environment, requests),
        clean_consumer(context) as page,
    ):
        for name in SCENARIOS:
            source = (ROOT / "fixtures" / docs[name]["path"]).read_text()
            samples = {key: [] for key in MODES}
            geometry = {}
            for index in range(repeats + 1):
                order = list(MODES)
                rng.shuffle(order)
                for key in order:
                    observed = page.evaluate(
                        RENDER, {"source": source, "options": MODES[key]}
                    )
                    assert observed["ok"] and observed["bytes"] > 0, (
                        name,
                        key,
                        observed,
                    )
                    if index:
                        samples[key].append(observed["ms"])
                    geometry[key] = (observed["nodes"], observed["edges"])
            assert len(set(geometry.values())) == 1
            records[name] = {
                key: {
                    "medianMs": round(median(times), 2),
                    "p95Ms": round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 2),
                    "samplesMs": [round(t, 2) for t in times],
                }
                for key, times in samples.items()
            }
    assert not requests
    return {
        "browser": environment[browser],
        "coreSHA256": hashlib.sha256(
            (ROOT / "dist/zugumi.js").read_bytes()
        ).hexdigest(),
        "paper": "A5",
        "mode": "view",
        "samplesPerPolicy": repeats,
        "warmupsPerPolicy": 1,
        "measurement": "From public renderDiagram call through SVG serialization, on the same page; shuffled order; local fonts and bundled parser already loaded.",
        "externalRequests": len(requests),
        "results": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=("chromium", "webkit"))
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("at least two measured renders are required")
    write_json(args.output, measure(args.browser, args.repeats))
