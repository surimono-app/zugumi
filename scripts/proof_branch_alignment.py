"""Render the published order-dependency source at both paper sizes, using release bundles."""

import argparse
import base64
import hashlib
from pathlib import Path
from subprocess import check_output
from xml.etree import ElementTree as ET

from benchmark_fit_releases import stats
from browser_env import PIN, ROOT, browser_session, clean_consumer, render, write_json
from fontTools.ttLib import TTFont
from inspect_page_fit import MEASURE
from make_systems_fonts import FAMILY, LICENSE, cut_font
from record_fit_examples import signature
from theme_gallery import standalone_svg


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(result):
    layout = result["layout"]
    drawn = result["placement"]
    labels = ET.fromstring(result["svg"]).findall(".//{http://www.w3.org/2000/svg}text")
    quality = layout["printFit"]

    def points(role):
        runs = []
        for label in labels:
            if label.get("data-zg-role") != role:
                continue
            for span in label.findall("{http://www.w3.org/2000/svg}tspan"):
                size = span.get("font-size", label.get("font-size"))
                assert size.endswith("px") and span.text
                runs.append(float(size[:-2]) * 0.75)
        return min(runs)

    paths = [
        {
            "start": edge["start"],
            "end": edge["end"],
            "points": edge["points"],
            "stroke": edge["stroke"],
            "arrow": edge["arrowEnd"],
        }
        for edge in layout["edges"]
    ]
    return {
        "fits": result["fits"],
        "widthMm": drawn["after"]["widthPt"] * 25.4 / 72,
        "heightMm": drawn["after"]["heightPt"] * 25.4 / 72,
        "nodePt": points("node") * drawn["totalScale"],
        "edgePt": points("edge") * drawn["totalScale"],
        "paths": paths,
        "signature": signature(layout),
        "candidates": quality["candidates"],
        "strategy": quality["strategy"],
        "bends": quality["bends"],
        "crossings": quality["crossings"],
        "contacts": quality["contacts"],
        "diagnostics": result["diagnostics"],
    }


def font_assets(svg):
    face = Path(check_output(["fc-match", "-f", "%{file}", FAMILY], text=True))
    assert digest(face) == PIN["fonts"][FAMILY]
    labels = ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")
    glyphs = "".join(sorted({c for label in labels for c in "".join(label.itertext())}))
    with TTFont(
        face, fontNumber=PIN["fontFaces"][FAMILY]["index"], recalcTimestamp=False
    ) as font:
        woff = base64.b64encode(cut_font(font, glyphs)).decode()
    return {"license": LICENSE, "faces": [{"family": FAMILY, "woff": woff}]}


def capture_pair(ctx, output, versions):
    cards = []
    for version, desc in [("rc11", "修正前"), ("rc12", "修正後")]:
        record = versions[version]
        svg = (output / f"ports-adapters-A5-{version}.svg").read_bytes()
        image = "data:image/svg+xml;base64," + base64.b64encode(svg).decode()
        cards.append(
            f"<section><h2>{desc}<small>{version.upper()}</small></h2>"
            f'<img src="{image}" alt="注文システムの依存方向">'
            f"<p>曲がり {record['bends']}箇所　工程名 {record['nodePt']:.1f} pt　辺ラベル {record['edgePt']:.1f} pt</p></section>"
        )
    page = ctx.new_page()
    page.set_content(
        """<!doctype html><html lang="ja"><meta charset="utf-8">
<style>*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:#24352d;font-family:"Noto Sans CJK JP",sans-serif}
main{width:420px;padding:20px 18px}h1{font:600 20px/1.5 "Noto Serif CJK JP";margin:0}header p{margin:4px 0 14px;font-size:11px}
section{background:white;border-top:2px solid #40564b;padding:12px;margin-top:10px}
h2{font:600 15px/1.4 "Noto Sans CJK JP";margin:0 0 10px}small{margin-left:8px;font:11px monospace}img{display:block;margin:auto}
section p{border-top:1px solid #dfe1d8;margin:10px 0 0;padding:6px 0 0;font-size:11px}</style>
<main><header><h1>注文システムの依存方向</h1><p>A5本文での出力を同じ縮尺で比較　／　墨罫</p></header>"""
        + "".join(cards)
        + "</main></html>"
    )
    page.evaluate(
        "async () => {await Promise.all([...document.images].map(i=>i.decode()));await document.fonts.ready;}"
    )
    page.locator("main").screenshot(path=output / "ports-adapters-comparison.png")
    page.close()


def folded_coordinates(page, paper):
    source = (ROOT / "fixtures/page-fit/long-framed-sections-RL-28.mmd").read_text()
    result = render(
        page,
        source,
        paper=paper,
        theme="benigara",
        mode="view",
        allowOverflow=True,
        paperFit="auto",
        paperFold="branches",
        paperFoldLanes=4,
        paperFoldStyle="return",
    )
    assert result["ok"] and result["fits"], result["diagnostics"]
    chart = result["layout"]
    assert chart["fold"]["lanes"] == 4 and chart["fold"]["style"] == "return"
    return {
        key: chart[key]
        for key in ("nodes", "edges", "groups", "fold", "width", "height")
    }


def time_sample(page, source):
    request = {
        "paper": "A5",
        "source": source,
        "theme": "sumikei",
        "mode": "auto",
        "fit": "auto",
    }
    runs = []
    for i in range(8):
        record = page.evaluate(MEASURE, request)
        assert record["ok"] and record["fits"]
        if i:
            runs.append(record["elapsedMs"])
    return stats(runs)


def collect(args):
    dest = args.output
    dest.mkdir(parents=True, exist_ok=True)
    source_file = ROOT / "fixtures/system-design/ports-adapters.mmd"
    source = source_file.read_text()
    data = {
        "source": str(source_file.relative_to(ROOT)),
        "sourceSHA256": digest(source_file),
        "papers": {"A4": {}, "A5": {}},
        "a5TimingAfterOneWarmup": {},
        "timingOrder": ["rc11", "rc12"],
        "bundles": {},
    }
    folds = {}
    # Each release gets an isolated consumer document and its own official
    # renderer registry. Close the first before creating the second on WebKit.
    with browser_session(strict=True, engine=args.browser, dpr=2) as (
        ctx,
        env,
        network,
    ):
        for version, dist in (("rc11", args.previous_dist), ("rc12", args.dist)):
            data["bundles"][version] = digest(dist / "zugumi.js")
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for size, versions in data["papers"].items():
                    result = render(
                        page,
                        source,
                        paper=size,
                        mode="view",
                        allowOverflow=True,
                        paperFit="auto",
                        paperFold="auto",
                        paperFoldStyle="return",
                    )
                    assert result["ok"] and result["fits"], result["diagnostics"]
                    record = measure(result)
                    assert (
                        record["diagnostics"] == []
                        and record["crossings"] == record["contacts"] == 0
                    )
                    versions[version] = record
                    if args.browser == "chromium":
                        svg = standalone_svg(result["svg"], font_assets(result["svg"]))[
                            0
                        ]
                        (dest / f"ports-adapters-{size}-{version}.svg").write_text(svg)
                    chart = folded_coordinates(page, size)
                    if version == "rc11":
                        folds[size] = chart
                    else:
                        assert folds[size] == chart
                data["a5TimingAfterOneWarmup"][version] = time_sample(page, source)
        for versions in data["papers"].values():
            a, b = versions["rc11"], versions["rc12"]
            assert a["signature"] == b["signature"] and len(b["paths"]) == 6
            assert a["bends"] == 14 and b["bends"] == 0
            assert abs(b["nodePt"] - 10.8) < 0.01 and abs(b["edgePt"] - 9) < 0.01
            assert all(
                len(e["points"]) == 2 and e["points"][0]["y"] < e["points"][1]["y"]
                for e in b["paths"]
            )
        data["foldedRegression"] = {
            size: {
                "direction": "RL",
                "nodes": len(chart["nodes"]),
                "edges": len(chart["edges"]),
                "fold": chart["fold"],
                "sameCoordinates": True,
                "signature": signature(chart),
            }
            for size, chart in folds.items()
        }
        if args.browser == "chromium":
            capture_pair(ctx, dest, data["papers"]["A5"])
        data["browser"] = env[args.browser]
        data["externalRequests"] = network
        assert not network
    write_json(dest / f"ports-adapters-{args.browser}.json", data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc12/flow")
    collect(parser.parse_args())
