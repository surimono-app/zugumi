"""Measure the cost of folding through a single browser's normal public rendering API."""

import argparse
from hashlib import sha256
from pathlib import Path

from benchmark import chain, summarize
from browser_env import ROOT, browser_session, clean_consumer, write_json

JS = """async ({source,paper,control,candidate,nodes,edges,flip,theme}) => {
 const base={source, paper:Zugumi.paperPreset(paper), engine:'print',mode:'view',allowOverflow:true,
   theme:Zugumi.builtinThemes[theme], mermaid};
 const rows=[];
 for (let i=0;i<9;i++) {
   const times=[], folds=[];
   for (const k of ((i+flip)%2 ? [1,0] : [0,1])) {
     const t=performance.now();
     const out=await Zugumi.renderDiagram({...base,...(k ? candidate : control)});
     times[k]=performance.now()-t;
     if (!out.ok || out.layout.nodes.length!==nodes || out.layout.edges.length!==edges) throw Error('Invalid drawing: '+JSON.stringify(out.diagnostics));
     folds[k]=out.layout.fold || null;
   }
   if(i) rows.push({times,folds});
 }
 return rows;
}"""


def scenarios():
    fold = ROOT / "fixtures/folding"
    return [
        (
            "縦26・A5",
            (ROOT / "fixtures/corpus/long-chain.mmd").read_text(),
            "A5",
            "sumikei",
            26,
            25,
            "linear",
            "overflow",
        ),
        (
            "横12・A4",
            (fold / "edition-long-lr.mmd").read_text(),
            "A4",
            "aizuri",
            12,
            11,
            "linear",
            "elongated",
        ),
        (
            "分岐25・A5",
            (fold / "edition-branch-tb.mmd").read_text(),
            "A5",
            "shoseki",
            25,
            25,
            "branches",
            "overflow",
        ),
        (
            "短い3工程・A5",
            "flowchart TB\n A[入稿] --> B[校正] --> C[印刷]",
            "A5",
            "sumikei",
            3,
            2,
            "branches",
            "elongated",
        ),
        (
            "長い120工程・A5",
            chain(120),
            "A5",
            "sumikei",
            120,
            119,
            "linear",
            "overflow",
        ),
    ]


def bench(browser, output, dist, batches):
    if batches < 1:
        raise ValueError("計測バッチ数は1以上で指定してください。")
    cases = scenarios()
    rows = {name: [] for name, *_ in cases}
    for index in range(batches):
        with browser_session(engine=browser, strict=True) as (ctx, env, net):
            with clean_consumer(ctx, dist=dist) as host:
                ordered = cases[index % len(cases) :] + cases[: index % len(cases)]
                for name, source, size, theme, n, e, mode, when in ordered:
                    print(f"{browser} {index + 1}/{batches} {name}", flush=True)
                    params = {
                        "source": source,
                        "paper": size,
                        "theme": theme,
                        "control": {"paperFold": "off"},
                        "candidate": {"paperFold": mode, "paperFoldWhen": when},
                        "nodes": n,
                        "edges": e,
                        "flip": index % 2,
                    }
                    rows[name].extend(host.evaluate(JS, params))
            assert not net
    stats = {}
    for name, source, paper, theme, nodes, edges, mode, when in cases:
        data = rows[name]
        stats[name] = {
            "samples": len(data),
            "sourceSHA256": sha256(source.encode()).hexdigest(),
            "paper": paper,
            "theme": theme,
            "nodes": nodes,
            "edges": edges,
            "paperFold": mode,
            "paperFoldWhen": when,
            "off": summarize([r["times"][0] for r in data]),
            "enabled": summarize([r["times"][1] for r in data]),
            "pairedDelta": summarize([r["times"][1] - r["times"][0] for r in data]),
            "selected": data[0]["folds"][1],
            "pairsMs": [r["times"] for r in data],
        }
        assert all(
            r["folds"][0] is None and r["folds"][1] == stats[name]["selected"]
            for r in data
        )
    write_json(
        output,
        {
            "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "browser": browser,
            "browserProcessPerBatch": True,
            "environment": env,
            "warmPairsPerBatch": 8,
            "batches": batches,
            "results": stats,
            "externalRequests": net,
        },
    )
    print(
        browser,
        {
            name: (v["off"]["medianMs"], v["enabled"]["medianMs"])
            for name, v in stats.items()
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    p.add_argument("--batches", type=int, default=4)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--checkpoint-dir",
        type=Path,
        help="完了済みの8組を原稿・バッチ単位で保存・再利用するディレクトリ",
    )
    a = p.parse_args()
    if a.checkpoint_dir:
        from benchmark_paper_blocks import gather

        write_json(
            a.output,
            gather(
                "mode-cost", a.browser, a.batches, a.checkpoint_dir, current_dist=a.dist
            ),
        )
        raise SystemExit(0)
    bench(a.browser, a.output, a.dist, a.batches)
