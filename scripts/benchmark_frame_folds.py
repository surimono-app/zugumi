"""Measure the added work for successful frame folds against RC8 using the same A5 API call."""

import argparse
import os
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from benchmark import summarize
from browser_env import ROOT, browser_session, clean_consumer, write_json
from generate_route_manuscripts import cases

SAMPLE = """async a => {
 const request = {source:a.source, engine:"print", mode:"view", allowOverflow:true, paperFold:a.fold,
    theme:Zugumi.builtinThemes[a.theme], paper:Zugumi.paperPreset("A5"), mermaid};
 const start = performance.now();
 const r = await Zugumi.renderDiagram(request);
 const ms = performance.now() - start;
 if (!r.ok || r.source !== a.source || r.placement.totalScale !== 1) throw Error(JSON.stringify(r.diagnostics));
 return {ms, fits:r.fits, nodes:r.layout.nodes.length, edges:r.layout.edges.length};
}"""


def run(args):
    started = datetime.now(timezone.utc).isoformat()
    load_before = os.getloadavg()
    docs = {c.key: c for c in cases()}
    workloads = [
        ("nested-exit-LR-05", "auto"),
        ("nested-exit-RL-11", "auto"),
        ("fork-and-join-TB-01", "off"),
    ]
    samples = {key: [] for key, _ in workloads}
    for batch in range(args.batches):
        with (
            browser_session(engine=args.browser, strict=True) as (
                context,
                env,
                network,
            ),
            clean_consumer(context, dist=args.previous, with_beautiful=False) as before,
            clean_consumer(context, dist=args.dist, with_beautiful=False) as after,
        ):
            pages = (before, after)
            order = len(workloads)
            for key, fold in workloads[batch % order :] + workloads[: batch % order]:
                doc = docs[key]
                req = {"source": doc.source, "theme": doc.theme, "fold": fold}
                # Throw out the first pair in each fresh browser instance.
                for i in range(args.pairs + 1):
                    results = [None, None]
                    for j in (1, 0) if (batch + i) % 2 else (0, 1):
                        results[j] = pages[j].evaluate(SAMPLE, req)
                    assert [(r["nodes"], r["edges"]) for r in results] == [
                        (len(doc.labels), len(doc.edges))
                    ] * 2
                    assert [r["fits"] for r in results] == (
                        [False, True] if fold == "auto" else [True, True]
                    )
                    if i:
                        samples[key].append([r["ms"] for r in results])
            assert not network
    rows = {}
    for key, fold in workloads:
        pairs = samples[key]
        rows[key] = {
            "mode": fold,
            "theme": docs[key].theme,
            "paper": "A5",
            "before": summarize([a for a, _ in pairs]),
            "after": summarize([b for _, b in pairs]),
            "pairedDelta": summarize([b - a for a, b in pairs]),
            "pairsMs": pairs,
        }
    return {
        "environment": env,
        "measurement": {
            "startUTC": started,
            "endUTC": datetime.now(timezone.utc).isoformat(),
            "loadAverageAtStart": load_before,
            "loadAverageAtEnd": os.getloadavg(),
            "sharedRunner": True,
            "method": "Each batch starts one browser process and two isolated pages. Alternate RC8 and RC9 within each pair, rotate workloads by batch, discard the warm-up pair and time only the public renderDiagram call.",
        },
        "pairsPerWorkload": args.batches * args.pairs,
        "previousSHA256": sha256(
            (args.previous / "zugumi.js").read_bytes()
        ).hexdigest(),
        "bundleSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
        "results": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batches", type=int, default=3)
    parser.add_argument("--pairs", type=int, default=8)
    args = parser.parse_args()
    if args.batches < 1 or args.pairs < 1:
        parser.error("バッチ数と組数は正整数で指定してください。")
    report = run(args)
    write_json(args.output, report)
    for key, row in report["results"].items():
        print(key, row["before"], row["after"], row["pairedDelta"])
