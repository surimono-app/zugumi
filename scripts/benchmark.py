"""Measure actual renderDiagram calls in the browser; no network or IPC in timed section."""

from pathlib import Path
import argparse
import statistics
import os
import platform
import math
from browser_env import (
    bundle_hashes,
    ROOT,
    FIELD,
    DIFFERENCES,
    browser_session,
    clean_consumer,
    write_json,
)


def summarize(ms):
    ordered = sorted(ms)
    return {
        "medianMs": round(statistics.median(ms), 2),
        "p95Ms": round(ordered[math.ceil(0.95 * len(ms)) - 1], 2),
        "minMs": round(ordered[0], 2),
        "maxMs": round(ordered[-1], 2),
    }


def chain(count):
    return "flowchart TD\n" + "\n".join(
        f"n{i}[採録 {i:03d}] --> n{i + 1}[採録 {i + 1:03d}]" for i in range(count - 1)
    )


def sample(page, source, engine, n):
    return page.evaluate(
        """async a=>{
      const options={source:a.source,engine:a.engine,mermaid,mode:'view',allowOverflow:true,
        allowThemeDifferences:a.allowed,paper:Zugumi.paperPreset('A5'),
        availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']};
      const times=[];let svgBytes=0;
      for(let i=0;i<a.n;i++){
        const t=performance.now();const r=await Zugumi.renderDiagram(options);
        times.push(performance.now()-t);
        if(!r.ok) throw new Error(JSON.stringify(r.diagnostics));
        svgBytes=new TextEncoder().encode(r.svg).length;
      }
      return {times,svgBytes};
    }""",
        {"source": source, "engine": engine, "n": n, "allowed": DIFFERENCES},
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    ap.add_argument("--repeats", type=int, default=30)
    ap.add_argument("--large-repeats", type=int, default=10)
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--strict-environment", action="store_true")
    a = ap.parse_args()
    if a.repeats < 1 or a.large_repeats < 1 or a.sessions < 1:
        ap.error("positive repeats required")
    initial_load = os.getloadavg() if hasattr(os, "getloadavg") else None
    rows = []
    with browser_session(strict=a.strict_environment, engine=a.browser) as (
        ctx,
        meta,
        net,
    ):
        cases = [
            ("field-notes", eng, 14, 14, FIELD, a.repeats)
            for eng in ("print", "mermaid", "beautiful")
        ]
        cases.extend(
            ("chain", "print", n, n - 1, chain(n), a.large_repeats)
            for n in (50, 100, 300)
        )
        for name, engine, nodes, edges, source, repetitions in cases:
            sessions = []
            for index in range(a.sessions):
                with clean_consumer(ctx) as page:
                    data = sample(page, source, engine, repetitions + 1)
                first, *warm = data["times"]
                sessions.append(
                    {
                        "session": index + 1,
                        "firstMs": round(first, 2),
                        "svgBytesAtLastSample": data["svgBytes"],
                        "warmMs": warm,
                    }
                )
                print(
                    name,
                    engine,
                    nodes,
                    "session",
                    index + 1,
                    round(statistics.median(warm), 2),
                    flush=True,
                )
            pooled = [value for session in sessions for value in session["warmMs"]]
            rows.append(
                {
                    "case": name,
                    "engine": engine,
                    "nodes": nodes,
                    "edges": edges,
                    "sessions": sessions,
                    "samples": len(pooled),
                    "medianFirstMs": round(
                        statistics.median(s["firstMs"] for s in sessions), 2
                    ),
                    **summarize(pooled),
                }
            )
        assert not net, net
    output = {
        "bundleSHA256": bundle_hashes(),
        "environment": meta,
        "platform": platform.platform(),
        "loadAverage": {
            "start": initial_load,
            "end": os.getloadavg() if initial_load is not None else None,
            "logicalCPUs": os.cpu_count(),
        },
        "networkRequests": net,
        "clock": "performance.now() around renderDiagram; first render after scripts have loaded in each fresh page reported separately; warm samples pooled across sessions, p95 nearest rank.",
        "input": "A5, viewing at natural size, host-provided available fonts, approved preview styling differences",
        "measurements": rows,
        "bundleBytes": {
            p.name: p.stat().st_size
            for p in [
                *(ROOT / "dist").glob("*.js"),
                ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
            ]
        },
    }
    target = a.out or ROOT / (
        "evidence/performance.json"
        if a.browser == "chromium"
        else "evidence/performance-webkit.json"
    )
    write_json(target, output)
