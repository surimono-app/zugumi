"""Compare the released and current decision layouts at the public print API, measured in the browser."""

import argparse
from hashlib import sha256
from pathlib import Path

from benchmark import summarize
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_decision_ink import LABELS, manuscript
from generate_route_manuscripts import cases as generated_manuscripts

MEASURE = """async ({source, width, theme, preset}) => {
  const request={source, engine:"print",mode:"view",allowOverflow:true,paperFold:preset ? "auto" : "off",
    theme:Zugumi.builtinThemes[theme], paper:preset ? Zugumi.paperPreset(preset) : {widthPt:width*72/25.4,heightPt:180*72/25.4,plannedScale:1},mermaid};
  const start=performance.now();
  const result=await Zugumi.renderDiagram(request);
  const elapsed=performance.now()-start;
  if(!result.ok || result.source!==source) throw Error(JSON.stringify(result.diagnostics));
  return {ms:elapsed, fits:result.fits,nodes:result.layout.nodes.length,edges:result.layout.edges.length};
}"""


def run(args):
    rect = (ROOT / "fixtures/complex/pocket-decisions.mmd").read_text()
    cases = {
        "A5の受付票": (rect, 118, "shoseki"),
        "A4幅の受付票": (rect, 180, "shoseki"),
        "85mmの括弧を含む判定": (manuscript(LABELS["punctuation"], "TB"), 85, "senmei"),
        "60mmの和欧混植": (manuscript(LABELS["mixed-text"], "TB"), 60, "shoseki"),
    }
    if args.nested:
        item = next(c for c in generated_manuscripts() if c.key == "nested-exit-LR-11")
        cases = {"A5の入れ子の編集工程": (item.source, 118, item.theme)}
    presets = {}
    if args.elbows:
        routed = [
            c
            for c in generated_manuscripts()
            if c.key in ("nested-exit-TB-03", "cross-frames-RL-01", "returns-TB-00")
        ]
        cases = {
            c.key: (c.source, 118 if c.paper == "A5" else 180, c.theme) for c in routed
        }
        presets = {c.key: c.paper for c in routed}
    trace = {name: [] for name in cases}
    for batch in range(args.batches):
        with (
            browser_session(engine=args.browser, strict=True) as (ctx, env, network),
            clean_consumer(ctx, dist=args.previous) as before,
            clean_consumer(ctx, dist=args.dist) as after,
        ):
            versions = [x.evaluate("Zugumi.version") for x in [before, after]]
            ordered = list(cases)
            ordered = ordered[batch % len(ordered) :] + ordered[: batch % len(ordered)]
            for name in ordered:
                source, width, theme = cases[name]
                params = {
                    "source": source,
                    "width": width,
                    "theme": theme,
                    "preset": presets.get(name),
                }
                for i in range(args.pairs + 1):
                    pair = [None, None]
                    for k in [1, 0] if (batch + i) % 2 else [0, 1]:
                        pair[k] = [before, after][k].evaluate(MEASURE, params)
                    assert (pair[0]["nodes"], pair[0]["edges"]) == (
                        pair[1]["nodes"],
                        pair[1]["edges"],
                    )
                    if i:
                        trace[name].append(pair)
            assert not network
    rows = {}
    for name, pairs in trace.items():
        before = [p[0]["ms"] for p in pairs]
        after = [p[1]["ms"] for p in pairs]
        rows[name] = {
            "paperWidthMm": cases[name][1],
            "paperFold": "auto" if name in presets else "off",
            "theme": cases[name][2],
            "sourceSHA256": sha256(cases[name][0].encode()).hexdigest(),
            "before": summarize(before),
            "after": summarize(after),
            "pairedDelta": summarize([b - a for a, b in zip(before, after)]),
            "beforeFits": pairs[0][0]["fits"],
            "afterFits": pairs[0][1]["fits"],
            "pairsMs": [[a, b] for a, b in zip(before, after)],
        }
        assert all(
            p[0]["fits"] == rows[name]["beforeFits"]
            and p[1]["fits"] == rows[name]["afterFits"]
            for p in pairs
        )
    write_json(
        args.output,
        {
            "versions": versions,
            "coreSHA256": [
                sha256((d / "zugumi.js").read_bytes()).hexdigest()
                for d in [args.previous, args.dist]
            ],
            "environment": env,
            "batches": args.batches,
            "pairsPerBatch": args.pairs,
            "results": rows,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument(
        "--elbows", action="store_true", help="自動配置での折れ点の修復と通常原稿を比較"
    )
    modes.add_argument(
        "--nested",
        action="store_true",
        help="横組みの枠で候補を追加探索するA5原稿を測定",
    )
    p.add_argument("--batches", type=int, default=3)
    p.add_argument("--pairs", type=int, default=8)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.batches < 1 or args.pairs < 1:
        p.error("バッチ数と測定組数は1以上で指定してください。")
    run(args)
