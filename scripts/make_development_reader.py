"""Publish printable development diagrams and a reader built from measured public API results."""

import argparse
from base64 import b64decode, b64encode
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
from shutil import copy2
from xml.etree import ElementTree

import fitz
from fontTools.ttLib import TTFont

from browser_env import ROOT, browser_session, write_json
from make_systems_fonts import cut_font
from print_layout_specimens import PAPER, physical_page

TITLES = {
    "flowchart": "フローチャート",
    "sequenceDiagram": "シーケンス図",
    "classDiagram": "クラス図",
    "stateDiagram-v2": "状態遷移図",
    "erDiagram": "ER図",
    "architecture-beta": "アーキテクチャ図",
    "C4Context": "C4コンテキスト図",
    "C4Container": "C4コンテナ図",
    "C4Component": "C4コンポーネント図",
    "C4Dynamic": "C4動的図",
    "C4Deployment": "C4デプロイ図",
    "gitGraph": "Gitグラフ",
    "gantt": "ガントチャート",
    "timeline": "タイムライン",
    "pie": "円グラフ",
    "journey": "ユーザージャーニー",
    "mindmap": "マインドマップ",
    "requirementDiagram": "要求図",
    "quadrantChart": "四象限図",
    "block-beta": "ブロック図",
    "xychart-beta": "XYチャート",
    "sankey-beta": "サンキー図",
    "packet-beta": "パケット図",
    "kanban": "カンバン図",
    "radar-beta": "レーダーチャート",
    "treemap-beta": "ツリーマップ",
}
PICKS = [
    "ports-adapters",
    "payment-idempotency",
    "aggregate-order",
    "order-lifecycle",
    "stock-ledger",
    "site-topology",
    "invoice-context",
    "order-containers",
    "order-components",
    "invoice-dynamic",
    "store-deployment",
    "stacked-changes",
    "release-window",
    "incident-timeline",
    "pr-test-mix",
    "review-journey",
    "design-review-map",
    "recovery-requirements",
    "review-priorities",
    "queue-blocks",
]
XML = "{http://www.w3.org/2000/svg}"


@lru_cache(maxsize=1)
def preview_faces():
    js = (ROOT / "comparison/font-data.js").read_text()
    return json.loads(js.partition("=")[2].strip().removesuffix(";"))


@lru_cache(maxsize=256)
def family_subset(name, chars):
    face = next(f for f in preview_faces()["faces"] if f["family"] == name)
    with TTFont(BytesIO(b64decode(face["woff"])), recalcTimestamp=False) as font:
        return b64encode(cut_font(font, chars)).decode()


def portable(svg):
    xml = ElementTree.fromstring(svg)
    chars = "".join(
        sorted(
            {
                c
                for text in xml.iter(XML + "text")
                for c in "".join(text.itertext())
                if c.isprintable()
            }
        )
    )
    styles = []
    for face in preview_faces()["faces"]:
        name = face["family"]
        if name in svg:
            data = family_subset(name, chars)
            styles.append(
                f"""@font-face{{font-family:"{name}";src:url(data:font/woff;base64,{data}) format("woff")}}"""
            )
    if not styles:
        raise ValueError("Unable to identify the resolved Japanese face")
    pos = svg.index(">") + 1
    return (
        svg[:pos]
        + "<metadata>"
        + escape(preview_faces()["license"])
        + "</metadata><style>"
        + "".join(styles)
        + "</style>"
        + svg[pos:]
    )


def link(id_):
    return (
        "../../comparison/index.html?sample="
        + id_
        + "&amp;engine=print&amp;theme=sumikei&amp;mode=view&amp;focusPaper=A5&amp;view=figure"
    )


def html(out, docs, changes):
    cards = []
    bytype = defaultdict(list)
    for doc in docs.values():
        bytype[doc["type"]].append(doc)
    for id_ in PICKS:
        row = docs[id_]
        size = "A5"
        metrics = row["papers"][size]
        if not metrics["ok"]:
            size = "A4"
            metrics = row["papers"][size]
        if metrics["ok"]:
            art = f'<a class="art" href="{link(id_)}"><img loading="lazy" src="figures/{id_}-{size}.svg" alt="{escape(row["title"])}"></a>'
            subtitle = f"{size}・最小文字 {metrics['minPt']:.1f} pt"
        else:
            art = f'<a class="art" href="{link(id_)}">紙面の診断を開く</a>'
            subtitle = "この条件では校正診断を表示"
        boundary_link = (
            '<a href="c4/container-heading-comparison.png">境界見出しの修正前後</a>'
            if id_ == "order-containers"
            else ""
        )
        cards.append(
            f'<article class="card">{art}<div class="copy"><h3>{TITLES[row["type"]]}</h3><p>{escape(row["title"])}</p><small>{subtitle}</small><p class="links"><a href="{link(id_)}">図を読む・編集する</a><a href="../../{row["path"]}" download>原稿</a>{boundary_link}</p></div></article>'
        )
    groups = []
    for token, label in TITLES.items():
        links = "".join(
            f'<li><a href="{link(row["id"])}">{escape(row["title"])}</a></li>'
            for row in bytype[token]
        )
        groups.append(
            f"<details><summary>{label}（{len(bytype[token])}原稿）</summary><ul>{links}</ul></details>"
        )
    a, b = changes["rc11"], changes["rc12"]
    stats = "".join(
        f"<tr><th>{k}</th><td>{v}</td><td>{w}</td></tr>"
        for k, v, w in [
            ("線の曲がり", f"{a['bends']}か所", f"{b['bends']}か所"),
            ("線の交差", str(a["crossings"]), str(b["crossings"])),
            ("工程名", f"{a['nodePt']:.1f} pt", f"{b['nodePt']:.1f} pt"),
            ("「実装」の文字", f"{a['edgePt']:.1f} pt", f"{b['edgePt']:.1f} pt"),
            ("図の幅", f"{a['widthMm']:.1f} mm", f"{b['widthMm']:.1f} mm"),
        ]
    )
    (
        out / "index.html"
    ).write_text(f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>開発図の紙面校正｜図組</title><link rel="stylesheet" href="reader.css"><script defer src="../../comparison/font-data.js"></script><script defer src="../../distribution/reader-fonts.js"></script></head><body>
<header><nav aria-label="見本帳"><a href="../../comparison/index.html">図組</a><a href="#changes">依存図の修正前後</a><a href="#formats">図種を選ぶ</a><a href="#manuscripts">原稿一覧</a></nav></header>
<main><h1>開発図の紙面校正</h1><p class="intro">システム設計や変更レビューで使う{len(docs)}原稿を、{len(bytype)}の書式で試せます。見本を選ぶと、A4・A5の紙面、原文、印刷したときの最小文字を確認できます。</p>
<p class="actions"><a class="primary" href="{link("ports-adapters")}">注文システムの依存図を開く</a><a href="development-A5.pdf">A5の原寸見本 PDF</a><a href="development-A4.pdf">A4の原寸見本 PDF</a></p>
<section class="section" id="changes"><h2>注文サービスから契約への矢印</h2><div class="change"><a href="flow/ports-adapters-comparison.png"><img src="flow/ports-adapters-comparison.png" alt="上下を同じ縮尺で比較。修正後は外周を回る配線が消え、6本の矢印が上から下へまっすぐ進む。"></a><aside><p>注文サービスを中央に置き、左右にSQL実装と決済アダプターを配置しました。実装を示す破線とサービスからの実線が、それぞれ対応する契約に直接届きます。</p><table><thead><tr><th>墨罫・A5</th><th>RC11</th><th>RC12</th></tr></thead><tbody>{stats}</tbody></table><p><a href="{link("ports-adapters")}">原稿と組版候補を比較する</a></p></aside></div></section>
<section class="section" id="formats"><h2>図種を選ぶ</h2><p>各図のサムネイルは見やすい幅で表示しています。原寸はPDFで確認できます。</p><div class="formats">{"".join(cards)}</div></section>
<section class="section" id="manuscripts"><h2>全{len(docs)}原稿</h2><div class="sources">{"".join(groups)}</div></section>
</main><footer>図組 0.1.0-rc.12　<a href="print-chromium.json">A4・A5の測定結果</a>　<a href="verification.json">検証記録</a></footer></body></html>""")
    copy2(ROOT / "scripts/development_reader/reader.css", out / "reader.css")


def check_pdf(ctx, out, size, docs):
    page = ctx.new_page()
    entries = []
    with fitz.open() as book:
        for id_ in PICKS:
            row = docs[id_]
            rec = row["papers"][size]
            if not rec["ok"]:
                continue
            file = out / "figures" / (id_ + "-" + size + ".svg")
            markup = file.read_text()
            title = row["title"]
            raw, margins = physical_page(
                page,
                markup,
                size,
                title,
                TITLES[row["type"]] + f"　最小文字 {rec['minPt']:.1f} pt",
            )
            with fitz.open(stream=raw, filetype="pdf") as one:
                assert len(one) == 1, (id_, len(one))
                sheet = one[0]
                body = sheet.rect + (0, 14.5 * 72 / 25.4, 0, -13 * 72 / 25.4)
                joined = "".join(sheet.get_text(clip=body).split())
                missing = [
                    a for a in row["anchors"] if "".join(a.split()) not in joined
                ]
                assert not missing, (id_, size, missing, joined)
                spans = [
                    s
                    for block in sheet.get_text("dict", clip=body)["blocks"]
                    if "lines" in block
                    for ln in block["lines"]
                    for s in ln["spans"]
                    if s["text"].strip()
                ]
                assert spans, (id_, size)
                assert min(margins) > 14.7, (id_, margins)
                points = min(s["size"] for s in spans)
                assert abs(points - rec["minPt"]) < 0.3, (id_, points, rec["minPt"])
                assert len(sheet.get_drawings()) >= 2
                book.insert_pdf(one)
                entries.append(
                    {
                        "page": len(entries) + 1,
                        "id": id_,
                        "type": row["type"],
                        "minTextPt": round(points, 3),
                        "marginsMm": [round(i, 2) for i in margins],
                        "anchors": row["anchors"],
                        "svgSHA256": sha256(file.read_bytes()).hexdigest(),
                    }
                )
        book.set_toc([[1, docs[e["id"]]["title"], e["page"]] for e in entries])
        book.set_metadata({"title": "開発図の紙面校正 " + size, "author": "図組"})
        destination = out / ("development-" + size + ".pdf")
        book.save(destination, garbage=4, deflate=True, no_new_id=True)
    page.close()
    return {"sha256": sha256(destination.read_bytes()).hexdigest(), "pages": entries}


def build(measure, src, out):
    data = json.loads(measure.read_text())
    docs = {r["id"]: r for r in data["cases"]}
    flow = json.loads((out / "flow/ports-adapters-chromium.json").read_text())[
        "papers"
    ]["A5"]
    figures = out / "figures"
    figures.mkdir(exist_ok=True, parents=True)
    for id_ in PICKS:
        for size, rec in docs[id_]["papers"].items():
            if not rec["ok"]:
                continue
            path = src / rec["svgFile"]
            assert sha256(path.read_bytes()).hexdigest() == rec["svgSHA256"]
            (figures / path.name).write_text(portable(path.read_text()))
    with browser_session(engine="chromium", strict=True) as (ctx, env, network):
        books = {s: check_pdf(ctx, out, s, docs) for s in PAPER}
        assert not network
    write_json(
        out / "printed.json",
        {
            "coreSHA256": data["coreSHA256"],
            "measurementsSHA256": sha256(measure.read_bytes()).hexdigest(),
            "papers": books,
        },
    )
    html(out, docs, flow)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measure", type=Path, required=True)
    p.add_argument("--artwork", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "evidence/rc12")
    args = p.parse_args()
    build(args.measure, args.artwork, args.out)
