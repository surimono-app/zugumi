"""Time whole renderDiagram calls for the same cyclic manuscripts on all three engines."""

import argparse
from hashlib import sha256
from pathlib import Path
import platform
import statistics
import time

from browser_env import (
    ROOT,
    browser_session,
    clean_consumer,
    bundle_hashes,
    write_json,
    DIFFERENCES,
)
from benchmark import summarize


def retry_chain(count):
    rows = ["flowchart TD"]
    for n in range(1, count):
        rows.append(f"n{n - 1}[工程 {n - 1:02}] --> n{n}[工程 {n:02}]")
    for n in range(5, count, 7):
        rows.append(f"n{n} -.->|再確認| n{n - 3}")
    for n in range(10, count, 13):
        rows.append(f"n{n} -->|再読| n{n}")
    return "\n".join(rows)


CALL = """async a=>{
  const opts = {source:a.source,engine:a.engine,mermaid:globalThis.mermaid,
    theme:Zugumi.builtinThemes[a.theme],mode:'view',paper:Zugumi.paperPreset('A5'),
    allowOverflow:true,allowThemeDifferences:a.allowed,allowFontFallback:true};
  const durations=[];
  const sizes=[];
  for(let i=0;i<a.count;i++){
    const t=performance.now();
    const r=await Zugumi.renderDiagram(opts);
    durations.push(performance.now()-t);
    if(!r.ok) throw Error(JSON.stringify(r.diagnostics));
    const xml=new DOMParser().parseFromString(r.svg,'image/svg+xml');
    const shape=[xml.querySelectorAll('[data-zg-role="node"]').length,xml.querySelectorAll('[data-zg-rule="edge"]').length];
    if(shape.some((n,j)=>n!==a.expected[j])) throw Error('Graph size changed: '+shape);
    sizes.push(new TextEncoder().encode(r.svg).byteLength);
  }
  return {durations,sizes};
}"""


def profile(browser, samples, sessions, output):
    scenarios = [
        ("proof-loop", (ROOT / "fixtures/corpus/proof-loop.mmd").read_text(), [4, 5]),
        ("retry-16", retry_chain(16), [16, 18]),
        ("retry-48", retry_chain(48), [48, 57]),
    ]
    results = {}
    wall_start = time.monotonic()
    with browser_session(engine=browser, strict=True) as (ctx, meta, network):
        for session in range(sessions):
            with clean_consumer(ctx) as page:
                # Rotate the order to avoid measuring each renderer exclusively first or last.
                engines = ["print", "mermaid", "beautiful"]
                engines = engines[session % 3 :] + engines[: session % 3]
                for name, source, expected in scenarios:
                    for engine in engines:
                        theme = "aizuri"
                        sample = page.evaluate(
                            CALL,
                            {
                                "source": source,
                                "engine": engine,
                                "theme": theme,
                                "expected": expected,
                                "count": samples + 1,
                                "allowed": DIFFERENCES,
                            },
                        )
                        k = (name, engine)
                        row = results.setdefault(
                            k,
                            {
                                "source": name,
                                "sourceSHA256": sha256(source.encode()).hexdigest(),
                                "engine": engine,
                                "theme": theme,
                                "nodes": expected[0],
                                "edges": expected[1],
                                "firstEachSessionMs": [],
                                "samplesMs": [],
                                "bytes": [],
                            },
                        )
                        row["firstEachSessionMs"].append(sample["durations"][0])
                        row["samplesMs"].extend(sample["durations"][1:])
                        row["bytes"].extend(sample["sizes"])
            print(browser, "session", session + 1, "/", sessions, flush=True)
        assert not network
    for row in results.values():
        row["warm"] = summarize(row["samplesMs"])
        row["medianSvgBytes"] = int(statistics.median(row.pop("bytes")))
    report = {
        "browser": meta,
        "bundleSHA256": bundle_hashes(),
        "sessions": sessions,
        "warmSamplesPerCase": samples * sessions,
        "externalRequests": network,
        "elapsedSeconds": round(time.monotonic() - wall_start, 2),
        "architecture": platform.machine(),
        "matrix": list(results.values()),
    }
    write_json(output, report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--samples", type=int, default=12)
    p.add_argument("--sessions", type=int, default=3)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if min(args.samples, args.sessions) < 1:
        p.error("positive samples and sessions required")
    profile(
        args.browser,
        args.samples,
        args.sessions,
        args.output or ROOT / f"evidence/rc3/performance-{args.browser}.json",
    )
