"""Compare branch port geometry across Mermaid shapes and nested frames."""

import argparse
import base64
import hashlib
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from proof_branch_alignment import font_assets
from record_fit_examples import signature
from theme_gallery import standalone_svg


SHAPES = {
    "rounded": ('("', '")'),
    "stadium": ('(["', '"])'),
    "circle": ('(("', '"))'),
    "cylinder": ('[("', '")]'),
    "subroutine": ('[["', '"]]'),
    "diamond": ('{"', '"}'),
    "rectangle": ('["', '"]'),
}
NODES = [
    ("api", "HTTP受付"),
    ("service", "注文サービス"),
    ("batch", "バッチ受付"),
    ("repository", "注文保存契約"),
    ("payment", "決済契約"),
    ("sql", "SQL実装"),
    ("adapter", "決済アダプター"),
]


def manuscript(shape, direction, depth):
    left, right = SHAPES[shape]
    lines = [f"flowchart {direction}"]
    for index in range(depth):
        title = "販売システム" if index == 0 else "注文処理"
        lines.append(f'subgraph group{index}["{title}"]')
    lines.extend(f"{node}{left}{label}{right}" for node, label in NODES)
    lines.extend(
        [
            "api --> service",
            "batch --> service",
            "service --> repository",
            "service --> payment",
            "sql -. 実装 .-> repository",
            "adapter -. 実装 .-> payment",
        ]
    )
    lines.extend(["end"] * depth)
    return "\n".join(lines) + "\n"


def capture(ctx, output, records, before_label="rc12", after_label="rc13"):
    page = ctx.new_page()
    cards = []
    for title, name in [("角丸と接続点", "rounded-TB-0"), ("二重の境界と依存関係", "rectangle-TB-2")]:
        pair = []
        for version in (before_label, after_label):
            record = records[f"{name}-A5"][version]
            svg = (output / f"{name}-A5-{version}.svg").read_bytes()
            src = "data:image/svg+xml;base64," + base64.b64encode(svg).decode()
            pair.append(
                f'<section><h3>{version.upper()}</h3><img src="{src}">'
                f'<p>曲がり {record["bends"]}箇所　交差 {record["crossings"]}箇所</p></section>'
            )
        cards.append(f"<article><h2>{title}</h2><div>{''.join(pair)}</div></article>")
    page.set_content(
        '<!doctype html><html lang="ja"><meta charset="utf-8"><style>'
        '*{box-sizing:border-box}body{margin:0;font-family:"Noto Sans CJK JP",sans-serif;color:#263b33;background:#f3f4ef}'
        'main{width:1040px;padding:28px}h1{font-size:24px;margin:0 0 10px}h2{font-size:19px;margin:24px 0 12px}'
        'h3{font-size:16px;margin:0 0 12px}div{display:flex;gap:20px}section{background:white;border-top:2px solid #365d4a;width:482px;padding:18px}'
        'img{display:block;max-width:100%;margin:auto}p{font-size:14px;margin:16px 0 0}</style>'
        '<main><h1>形状と入れ子を含む分岐の整列</h1><p>A5本文の実寸出力を比較。両版とも同じ縮尺で表示。</p>'
        + "".join(cards) + "</main>"
    )
    page.evaluate("async () => {await Promise.all([...document.images].map(i=>i.decode()));await document.fonts.ready}")
    page.locator("main").screenshot(path=output / "branch-shapes-comparison.png")
    page.close()


def collect(args):
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    all_records = {}
    bundles = {}
    cases = [(shape, direction, depth) for shape in SHAPES for direction in ("TB", "BT", "LR", "RL") for depth in (0, 2)]
    with browser_session(strict=False, engine=args.browser, dpr=1.5) as (ctx, env, network):
        for version, dist in [(args.before_label, args.previous_dist), (args.after_label, args.dist)]:
            bundles[version] = hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest()
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for shape, direction, depth in cases:
                    source = manuscript(shape, direction, depth)
                    name = f"{shape}-{direction}-{depth}"
                    for paper in ("A4", "A5"):
                        result = render(page, source, paper=paper, mode="view", allowOverflow=True, paperFit="auto", paperFold="auto", paperFoldStyle="return")
                        if not result["ok"]:
                            raise AssertionError((name, paper, version, result["diagnostics"]))
                        layout = result["layout"]
                        rank = layout["printFit"]
                        record = {
                            "fits": result["fits"],
                            "diagnostics": result["diagnostics"],
                            "widthMm": result["placement"]["after"]["widthPt"] * 25.4 / 72,
                            "heightMm": result["placement"]["after"]["heightPt"] * 25.4 / 72,
                            "bodyPt": rank["bodyPt"], "smallestTextPt": rank["smallestTextPt"],
                            "bends": rank["bends"], "crossings": rank["crossings"], "contacts": rank["contacts"],
                            "candidates": rank["candidates"], "strategy": rank["strategy"],
                            "nodes": len(layout["nodes"]), "edges": len(layout["edges"]), "groups": len(layout["groups"]),
                            "signature": signature(layout),
                            "shapes": sorted((n["id"], n["shape"]) for n in layout["nodes"]),
                        }
                        all_records.setdefault(f"{name}-{paper}", {})[version] = record
                        if args.browser == "chromium" and paper == "A5" and name in ("rounded-TB-0", "rectangle-TB-2"):
                            svg = standalone_svg(result["svg"], font_assets(result["svg"]))[0]
                            (output / f"{name}-{paper}-{version}.svg").write_text(svg)
                        if version == args.after_label:
                            previous = all_records[f"{name}-{paper}"][args.before_label]
                            assert record["signature"] == previous["signature"], (name, paper, "semantics")
                            assert record["shapes"] == previous["shapes"], (name, paper, "shapes")
                            assert record["crossings"] <= previous["crossings"], (name, paper, "crossings")
                            assert record["contacts"] <= previous["contacts"], (name, paper, "contacts")
                            if previous["fits"]:
                                assert record["fits"], (name, paper, "new overflow")
        if args.browser == "chromium":
            capture(ctx, output, all_records, args.before_label, args.after_label)
        assert not network
        summary = {
            "cases": len(all_records),
            "bendsBefore": sum(pair[args.before_label]["bends"] for pair in all_records.values()),
            "bendsAfter": sum(pair[args.after_label]["bends"] for pair in all_records.values()),
            "improved": sum(pair[args.after_label]["bends"] < pair[args.before_label]["bends"] for pair in all_records.values()),
            "fitsBefore": sum(pair[args.before_label]["fits"] for pair in all_records.values()),
            "fitsAfter": sum(pair[args.after_label]["fits"] for pair in all_records.values()),
        }
        write_json(output / f"branch-shapes-{args.browser}.json", {"browser": env[args.browser], "environment": env, "bundles": bundles, "externalRequests": network, "summary": summary, "cases": all_records})
        print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--before-label", default="rc12")
    parser.add_argument("--after-label", default="rc13")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13/flow")
    collect(parser.parse_args())
