"""Time A5 renderDiagram calls for the submitted 28 steps and longer fixed input sizes."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from statistics import median
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_large_manuscripts import documents


SAMPLE = """async ({source, options}) => {
    const start = performance.now();
    const result = await Zugumi.renderDiagram({ source, ...options,
      engine:'print', mode:'view', allowOverflow:true, mermaid,
      theme:Zugumi.builtinThemes.benigara, paper:Zugumi.paperPreset('A5')});
    const elapsed=performance.now()-start;
    if (!result.ok) throw Error(JSON.stringify(result.diagnostics));
    return {ms:Math.round(elapsed*10)/10, fits:result.fits, nodes:result.layout.nodes.length,
        edges:result.layout.edges.length, foldLanes:result.layout.fold?.lanes ?? 0,
        diagnosticCodes:result.diagnostics.map(d=>d.code)};
}"""


def workload(count):
    lines = ["flowchart RL"]
    for i in range(count):
        lines.append(f'  n{i}["{i + 1:03} 処理を確認"]')
    lines.extend(f"  n{i} --> n{i+1}" for i in range(count - 1))
    lines.extend(f"  n{i} -.->|検査| n{i+5}" for i in range(0, count - 5, 12))
    return "\n".join(lines)


def run(args):
    manual = {"paperFold": "branches", "paperFoldLanes": 4, "paperFoldStyle": "return"}
    actual = next(d for d in documents() if d.key == "framed-sections-RL-28")
    cases = [(actual.key, actual.source, manual, len(actual.labels))]
    cases += [(f"shortcut-{n}", workload(n), {"paperFold": "auto"}, n) for n in args.sizes]
    previous = args.previous.resolve()
    dist = args.dist.resolve()
    rows = []
    with browser_session(engine=args.browser) as (ctx, env, external):
        # One active Mermaid page at a time keeps browser memory comparable.
        for revision, build in [("previous", previous), ("current", dist)]:
            with clean_consumer(ctx, dist=build, with_beautiful=False) as page:
                for name, source, options, count in cases:
                    times = []
                    for i in range(args.samples + 1):
                        measured = page.evaluate(SAMPLE, {"source": source, "options": options})
                        assert measured["nodes"] == count, measured
                        if i:
                            times.append(measured["ms"])
                    measured.pop("ms")
                    rows.append({"case": name, "revision": revision, **measured,
                                 "samplesMs": times, "medianMs": round(median(times), 1),
                                 "maximumMs": max(times)})
                    print(name, revision, rows[-1]["medianMs"], "ms", flush=True)
        assert not external
        version = env[args.browser]
    write_json(args.output, {"browser": args.browser, "version": version,
               "warmupCallsPerCase": 1, "timedCallsPerCase": args.samples,
               "previousSHA256": sha256((previous / "zugumi.js").read_bytes()).hexdigest(),
               "bundleSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
               "rows": rows})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--sizes", nargs="+", type=int, default=[96, 192])
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if min(args.sizes) < 6 or max(args.sizes) > 300 or args.samples < 1:
        parser.error("The sample count must be positive and graph sizes must be between 6 and 300.")
    run(args)
