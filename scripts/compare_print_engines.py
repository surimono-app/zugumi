"""A physical-size A5 comparison of the two rendering engines on one manuscript."""

import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import fitz

from browser_env import (
    FIELD,
    ROOT,
    browser_session,
    bundle_hashes,
    clean_consumer,
    render,
    write_json,
)
from review_print_geometry import EVIDENCE, EXPECTED, NS

ENGINES = {"beautiful": "Beautiful Mermaid 1.1.3", "print": "図組 印刷向け"}
MM_PER_PT = 25.4 / 72
SOURCE = ROOT / "fixtures/field-notes.mmd"
THEME = ROOT / "fixtures/themes/shiokaze.json"
CANVAS = (118, 180)
PAPER = (148, 210)
EDGE_LABELS = {
    ("subject", "coast"): "海辺",
    ("subject", "woods"): "林",
    ("excerpt", "outline"): "比較できる過去記事がある場合",
}
NODES = {
    "invite": "観察記録を募る",
    "collect": "届いた記録を整理する",
    "subject": "観察した場所は？",
    "coast": "海辺の記録を選ぶ",
    "woods": "林の記録を選ぶ",
    "archive": "過去の通信を開く",
    "excerpt": "季節の比較記事を探す",
    "outline": "特集の構成を決める",
    "layout": "誌面を組む",
    "proof": "図と本文を校正する",
    "cover": "表紙を添える",
    "bind": "冊子を綴じる",
    "deliver": "観察会で配る",
    "record": "配布部数を記録する",
}
GATHER_MEMBERS = {
    "invite",
    "collect",
    "subject",
    "coast",
    "woods",
    "archive",
    "excerpt",
}
GROUPS = {"gather": "取材と資料集め", "publish": "編集と配布"}
CSS = """
@page{size:148mm 210mm;margin:0}*{box-sizing:border-box}html,body{margin:0}
body{font-family:"Noto Sans CJK JP",sans-serif;color:#193b39;background:#edf1ed}
main{width:max-content;padding:24px 26px 20px}.title{margin:0;font:600 27px/1.3 "Noto Serif CJK JP",serif}
.deck{font-size:15px;margin:8px 0 15px;color:#486057}.row{display:flex;gap:16px}
article{position:relative;width:148mm;height:210mm;background:#fff;outline:1px solid #aebcb4;overflow:hidden;break-after:page}
header,footer{position:absolute;left:15mm;width:118mm;display:flex;justify-content:space-between;align-items:baseline;gap:1mm}
header{top:4mm;color:#153e44}header strong{font-size:12pt}header small{font-size:8pt;color:#465f5a}
footer{bottom:4mm;font-size:7.9pt;color:#25453f}.field{position:absolute;left:15mm;top:15mm;width:118mm;height:180mm;
outline:.3pt dashed #9aaea5;display:flex;align-items:flex-start;justify-content:center}
.drawing{flex-shrink:0;transform:scale(var(--fit));transform-origin:top center}.drawing svg{display:block}
.print-context{display:none}.note{font-size:13px;color:#415a51;margin:12px 0 0}
@media print{body{background:white}main{padding:0}.title,.deck,.note{display:none}.row{display:block}
.field{outline:0}.field::after{content:"";position:absolute;inset:-.3pt;border:.3pt dashed #9aaea5}
.print-context{display:block;position:absolute;left:15mm;top:4.7mm;color:#486057;font-size:6.4pt}.body-legend{top:auto;bottom:4.9mm}
header{top:7.3mm}footer{bottom:7.5mm}article{outline:none}article:last-child{break-after:auto}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_page_edges(page):
    width, height = page.rect.width, page.rect.height
    strips = {
        "top": (0, 0, width, 2),
        "bottom": (0, height - 2, width, height),
        "left": (0, 0, 2, height),
        "right": (width - 2, 0, width, height),
    }
    for side, strip in strips.items():
        pixels = page.get_pixmap(
            matrix=fitz.Matrix(3, 3), colorspace=fitz.csGRAY, clip=fitz.Rect(strip)
        )
        assert min(pixels.samples) >= 254, (page.number + 1, side, "ink at page edge")


def caption(element):
    return "".join(element.find(NS + "text").itertext()).replace(" ", "")


def semantics(svg):
    root = ET.fromstring(svg)
    nodes, groups, labels, paths = {}, {}, {}, {}
    expected_id = {f"L_{a}_{b}_0": (a, b) for a, b in EXPECTED}
    for el in root.iter():
        if nid := el.get("data-node"):
            assert nid not in nodes
            nodes[nid] = (caption(el), el.get("data-parent"))
            if nid == "subject":
                decision = el.find(f".//{NS}polygon")
                assert decision is not None and len(decision.get("points").split()) == 4
        if gid := el.get("data-group"):
            assert gid not in groups
            groups[gid] = caption(el)
        if eid := el.get("data-edge-label"):
            pair = expected_id[eid]
            assert pair not in labels
            labels[pair] = caption(el)
        elif el.get("class") == "edge-label":
            pair = (el.get("data-from"), el.get("data-to"))
            assert pair not in labels
            labels[pair] = caption(el)
        if el.get("data-edge"):
            pair = (el.get("data-start"), el.get("data-end"))
            line = el.find(f"{NS}path[@data-zg-rule='edge']")
        elif el.get("data-zg-rule") == "edge" and el.get("data-from"):
            pair = (el.get("data-from"), el.get("data-to"))
            line = el
        else:
            continue
        assert line is not None and pair not in paths
        paths[pair] = {
            "arrowEnd": line.get("marker-end", "none") != "none",
            "arrowStart": line.get("marker-start", "none") != "none",
            "dashed": line.get("stroke-dasharray", "none") != "none",
        }
    assert {k: v[0] for k, v in nodes.items()} == NODES
    assert all(
        parent == ("gather" if name in GATHER_MEMBERS else "publish")
        for name, (_, parent) in nodes.items()
    )
    assert groups == GROUPS and labels == EDGE_LABELS and set(paths) == set(EXPECTED)
    assert all(
        p["arrowEnd"]
        and not p["arrowStart"]
        and p["dashed"] == (k == ("excerpt", "outline"))
        for k, p in paths.items()
    )
    return {
        "nodes": len(nodes),
        "groups": len(groups),
        "directedEdges": len(paths),
        "edgeCaptions": len(labels),
        "groupMemberships": len(nodes),
        "decisionDiamonds": 1,
        "dashedEdges": sum(p["dashed"] for p in paths.values()),
    }


def collect(page, key):
    result = render(
        page,
        FIELD,
        key,
        json.loads(THEME.read_text()),
        "A5",
        mode="view",
        allowOverflow=True,
    )
    assert result["ok"] and result["engine"] == key, result.get("diagnostics")
    after = result["placement"]["after"]
    actual_mm = [after[k] * MM_PER_PT for k in ("widthPt", "heightPt")]
    factor = min(1, *(budget / value for value, budget in zip(actual_mm, CANVAS)))
    assert bool(result["fits"]) == (factor > 0.99999)
    sizes = defaultdict(set)
    svg = ET.fromstring(result["svg"])
    view = [float(x) for x in svg.get("viewBox").split()]
    sf = after["widthPt"] / view[2]
    assert math.isclose(sf, after["heightPt"] / view[3], abs_tol=0.0001)
    for txt in svg.iter(NS + "text"):
        kind = txt.get("data-zg-role")
        if kind in ("node", "edge", "group"):
            sizes[kind].add(float(txt.get("font-size").removesuffix("px")) * sf)
    nominal = {k: min(v) for k, v in sizes.items()}
    assert all(len(v) == 1 for v in sizes.values()) and set(nominal) == {
        "node",
        "edge",
        "group",
    }
    assert all(
        abs(nominal[k] - value) < 0.001
        for k, value in {"node": 9, "edge": 7.5, "group": 9.5}.items()
    )
    record = {
        "engine": key,
        "naturalSizeMm": actual_mm,
        "fitsAtNominalScale": result["fits"],
        "paperScale": factor,
        "paperSizeMm": [d * factor for d in actual_mm],
        "bodyOccupiedPercent": [
            100 * d * factor / b for d, b in zip(actual_mm, CANVAS)
        ],
        "nominalPt": nominal,
        "onPaperPt": {k: v * factor for k, v in nominal.items()},
        "fonts": result["fonts"],
        "semantics": semantics(result["svg"]),
        "themeDifferences": [
            d["path"] for d in result["diagnostics"] if d["code"] == "theme-unapplied"
        ],
    }
    return result["svg"], record


def sheet(svg, record):
    fonts = record["onPaperPt"]
    return f"""<article data-engine="{record["engine"]}"><div class="print-context">自然観察通信の編集工程　｜　潮風出版</div><header><strong>{escape(ENGINES[record["engine"]])}</strong>
    <small>原寸の{record["paperScale"] * 100:.1f}%で配置</small></header>
    <div class="field"><div class="drawing" style="--fit:{record["paperScale"]}">{svg}</div></div>
    <footer><span>ノード {fonts["node"]:.2f} pt　条件 {fonts["edge"]:.2f} pt</span><span>見出し {fonts["group"]:.2f} pt</span></footer><div class="print-context body-legend">破線は本文領域 118 × 180 mm　｜　用紙 A5</div></article>"""


def compare(out):
    out.mkdir(parents=True, exist_ok=True)
    with (
        browser_session(strict=True, dpr=1.5) as (ctx, environment, network),
        clean_consumer(ctx) as host,
    ):
        records = []
        sheets = []
        for key in ENGINES:
            svg, record = collect(host, key)
            records.append(record)
            sheets.append(sheet(svg, record))
        page = ctx.new_page()
        page.set_content(f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>{CSS}</style>
        <title>A5　自然観察通信の編集工程</title><main><h1 class="title">自然観察通信の編集工程　A5で比較</h1>
        <p class="deck">潮風出版　｜　設定はノード 9 pt、条件ラベル 7.5 pt、見出し 9.5 pt</p><div class="row">{"".join(sheets)}</div>
        <p class="note">破線の枠は本文領域 118 × 180 mm。全体が収まる倍率で上端から配置。各用紙の下に印刷時の文字サイズを示す。</p></main></html>""")
        page.evaluate("document.fonts.ready")
        for record in records:
            area = page.locator(f"article[data-engine='{record['engine']}']")
            measured = area.evaluate("""article=>{
                const svg=article.querySelector('svg'),field=article.querySelector('.field');
                const b=svg.getBoundingClientRect(),f=field.getBoundingClientRect();
                const sizes={};for(const text of svg.querySelectorAll('text[data-zg-role]')){
                    const m=text.getScreenCTM(),key=text.getAttribute('data-zg-role');
                    (sizes[key]??=[]).push(parseFloat(getComputedStyle(text).fontSize)*Math.hypot(m.c,m.d)*72/96);
                }
                return {width:b.width*25.4/96,height:b.height*25.4/96,
                    margins:[b.left-f.left,b.top-f.top,f.right-b.right,f.bottom-b.bottom],sizes};
            }""")
            assert min(measured["margins"]) >= -0.08, measured
            assert all(
                abs(a - b) < 0.04
                for a, b in zip(
                    (measured["width"], measured["height"]), record["paperSizeMm"]
                )
            )
            for role, values in measured["sizes"].items():
                assert all(abs(v - record["onPaperPt"][role]) < 0.015 for v in values)
            record["screenVerifiedPt"] = {
                k: round(min(v), 4) for k, v in measured["sizes"].items()
            }
        page.locator("main").screenshot(
            path=out / "engine-comparison-a5.png", timeout=90_000
        )
        pdf = out / "engine-comparison-a5.pdf"
        page.pdf(path=pdf, print_background=True, prefer_css_page_size=True)
        assert not network, network
    with fitz.open(pdf) as doc:
        assert len(doc) == len(records)
        for record, p in zip(records, doc):
            verify_page_edges(p)
            assert all(
                abs(value * MM_PER_PT - expected) < 0.6
                for value, expected in zip(p.rect[2:], PAPER)
            )
            complete = re.sub(r"\s", "", p.get_text())
            for label in [*NODES.values(), *GROUPS.values(), *EDGE_LABELS.values()]:
                assert label in complete, (record["engine"], label)
            spans = [
                span
                for block in p.get_text("dict")["blocks"]
                for ln in block.get("lines", [])
                for span in ln["spans"]
            ]
            pdf_sizes = {}
            for role, label in {
                "node": "誌面を組む",
                "edge": "海辺",
                "group": "編集と配布",
            }.items():
                hits = [s["size"] for s in spans if s["text"].strip() == label]
                assert (
                    len(hits) == 1 and abs(hits[0] - record["onPaperPt"][role]) < 0.04
                ), (record, role, hits)
                pdf_sizes[role] = round(hits[0], 4)
            record["pdfVerifiedPt"] = pdf_sizes
    write_json(
        out / "engine-comparison-a5.json",
        {
            "source": "fixtures/field-notes.mmd",
            "sourceSHA256": digest(SOURCE),
            "theme": "fixtures/themes/shiokaze.json",
            "themeSHA256": digest(THEME),
            "bundleSHA256": bundle_hashes(),
            "browser": environment,
            "a5Mm": list(PAPER),
            "textBodyMm": list(CANVAS),
            "method": "Use each SVG returned by the packaged rendering API at nominal type sizes, then uniformly scale down only enough to fit both body dimensions. Compare actual text sizes in the transformed SVG and printed PDF.",
            "records": records,
            "externalRequests": network,
            "outputSHA256": {
                name: digest(out / name)
                for name in ("engine-comparison-a5.png", "engine-comparison-a5.pdf")
            },
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=EVIDENCE)
    compare(cli.parse_args().out)
