"""Print the exact A4/A5 decision specimens and inspect their embedded node text in points."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from coverage_geometry import NS, shape_rect

SHEETS = {"A4": (210, 297), "A5": (148, 210)}
CASES = [
    ("三つの窓口で受付を判定する", ROOT / "fixtures/complex/pocket-decisions.mmd"),
    ("七つの判定を一つの段に並べる", ROOT / "fixtures/typesetting/two-kanji.mmd"),
]


def details(result):
    size = result["placement"]["after"]
    return f"{size['widthPt'] * 25.4 / 72:.1f} × {size['heightPt'] * 25.4 / 72:.1f} mm"


def paper_html(results, size, index):
    w, h = SHEETS[size]
    blocks = []
    for (title, _), result in zip(CASES, results, strict=True):
        blocks.append(
            f'<section><header><h2>{title}</h2><span>{details(result)}</span></header><div class="drawing">{result["svg"]}</div></section>'
        )
    return f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
    @page {{size:{w}mm {h}mm; margin:15mm}}
    *{{box-sizing:border-box}}html,body{{margin:0;padding:0}}body{{width:{w - 30}mm;color:#233c32;font-family:"Noto Sans CJK JP",sans-serif}}
    .top,header,footer{{display:flex;justify-content:space-between;align-items:baseline}}
    .top{{font-size:8pt;margin:0 0 2mm}}h1{{font-size:17pt;line-height:1.15;font-weight:600;letter-spacing:.02em;margin:0 0 2mm}}
    .sub{{font-size:8pt;line-height:1.45;margin:0 0 3.5mm}}
    section{{margin:0 0 3mm;break-inside:avoid}}header{{border-top:1.1pt solid #385446;padding:1.2mm 0 .8mm;gap:2mm;color:#344b3f}}
    h2{{margin:0;font-size:10pt}}header span{{font-size:7.3pt;white-space:nowrap}}.drawing svg{{display:block;margin:0 auto}}
    footer{{position:fixed;bottom:0;left:0;right:0;font-size:7pt;color:#455549;border-top:.4pt solid #9da594;padding-top:1.2mm}}
    </style><div class="top"><span>図組　紙面校正</span><span>{size}　本文幅 {w - 30} mm</span></div>
    <h1>判定文を菱形に組む</h1><p class="sub">書籍テーマ　ノード 9 pt ／ 条件ラベル 7.5 pt ／ 四辺余白 15 mm</p>
    {"".join(blocks)}<footer><span>原寸校正　印刷倍率 100%</span><span>{index} / 2</span></footer></html>"""


def crop(result):
    # Restrict the source SVG to the actual node, its two shafts and marker
    # definitions. Identical viewBox dimensions keep both crops at one scale.
    root = ET.fromstring(result["svg"])
    wrapper = root.find(f".//{NS}g[@data-zugumi-print]")
    node = wrapper.find(f'{NS}g[@data-node="q0"]')
    shape = node.find(f"{NS}polygon")
    x, y, r, b = shape_rect(shape)
    keep = [node] + [
        e
        for e in wrapper
        if e.tag == NS + "defs" or "q0" in (e.get("data-start"), e.get("data-end"))
    ]
    for element in list(wrapper):
        if element not in keep:
            wrapper.remove(element)
    root.set("viewBox", f"{(x + r) / 2 - 58} {(y + b) / 2 - 61} 116 122")
    root.set("width", "232")
    root.set("height", "244")
    ET.register_namespace("", NS[1:-1])
    return ET.tostring(root, encoding="unicode")


def compare(host, results, path):
    cards = []
    for size in SHEETS:
        width = SHEETS[size][0] - 30
        node = next(n for n in results[size][1]["layout"]["nodes"] if n["id"] == "q0")
        text = "一行に収める" if len(node["label"]["lines"]) == 1 else "二行に分ける"
        cards.append(
            f"<section><h2>{size}<span>本文幅 {width} mm</span></h2>{crop(results[size][1])}<p>{text}</p></section>"
        )
    host.set_viewport_size({"width": 780, "height": 520})
    host.set_content(
        """<!doctype html><html lang="ja"><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{margin:0;background:#f2f1ea;color:#18392d;font-family:"Noto Sans CJK JP",sans-serif}
    main{padding:23px 27px;width:780px}header,h2{display:flex;align-items:baseline;justify-content:space-between}
    header{border-bottom:2px solid #335442;padding-bottom:11px;margin-bottom:14px}h1{margin:0;font:600 26px "Noto Serif CJK JP",serif}
    header span,h2 span{font:14px "Noto Sans CJK JP",sans-serif;color:#4c6254}article{display:flex;gap:15px}section{flex:1;background:white;border:1px solid #bdc7bd}
    h2{font:600 21px "Noto Serif CJK JP",serif;margin:10px 16px 0;padding-bottom:7px;border-bottom:1px solid #e1e6df}
    svg{display:block;width:190px!important;height:200px!important;margin:0 auto}p{margin:4px 15px 10px;font-size:15px}
    </style><main><header><h1>同じ「例示」を二つの紙幅で組む</h1><span>書籍 · 9 pt · 同一倍率</span></header><article>"""
        + "".join(cards)
        + "</article></main>"
    )
    host.locator("main").screenshot(path=path)


def font_rows(page):
    return [
        s
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for s in line["spans"]
    ]


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    with (
        browser_session(strict=True, dpr=2) as (ctx, env, net),
        clean_consumer(ctx, dist=args.dist) as host,
        TemporaryDirectory() as tmp,
        fitz.open() as joined,
    ):
        results = {}
        for i, (size, (w, h)) in enumerate(SHEETS.items(), 1):
            results[size] = [
                render(
                    host,
                    source.read_text(),
                    paper=size,
                    theme="shoseki",
                    mode="proof",
                    paperFold="off",
                )
                for _, source in CASES
            ]
            assert all(
                r["ok"]
                and r["fits"]
                and not r["diagnostics"]
                and r["placement"]["totalScale"] == 1
                for r in results[size]
            )
            page = ctx.new_page()
            page.set_content(paper_html(results[size], size, i))
            page.evaluate("document.fonts.ready")
            local = Path(tmp) / f"{size}.pdf"
            page.pdf(path=local, prefer_css_page_size=True, print_background=True)
            page.close()
            with fitz.open(local) as single:
                assert len(single) == 1
                sheet = single[0]
                assert (
                    max(
                        abs(got * 25.4 / 72 - want)
                        for got, want in zip(
                            [sheet.rect.width, sheet.rect.height], [w, h]
                        )
                    )
                    < 0.5
                )
                spans = font_rows(sheet)
                node_text = [s for s in spans if abs(s["size"] - 9) < 0.04]
                authored = "".join(
                    line
                    for r in results[size]
                    for n in r["layout"]["nodes"]
                    for line in n["label"]["lines"]
                )
                assert Counter("".join(authored.split())) == Counter(
                    "".join("".join(s["text"] for s in node_text).split())
                ), spans
                edge_text = [s for s in spans if abs(s["size"] - 7.5) < 0.04]
                assert Counter("".join(s["text"] for s in edge_text)) == Counter(
                    "来場郵送当日"
                )
                families = [f[3] for f in sheet.get_fonts()]
                assert families
                assert all(
                    r["fonts"]["node"] == "Noto Serif CJK JP" for r in results[size]
                )
                joined.insert_pdf(single)
                rows.append(
                    {
                        "paper": size,
                        "pageSizePt": [
                            round(sheet.rect.width, 2),
                            round(sheet.rect.height, 2),
                        ],
                        "nodePt": round(min(s["size"] for s in node_text), 3),
                        "edgePt": round(min(s["size"] for s in edge_text), 3),
                        "verifiedNodeCharacters": len(authored),
                        "fonts": families,
                    }
                )
        joined.set_metadata({"title": "A4・A5 菱形の原寸校正", "author": "図組"})
        joined.set_toc(
            [[1, p + "　菱形の原寸校正", i] for i, p in enumerate(SHEETS, 1)]
        )
        pdf = args.output / "decision-proofs.pdf"
        joined.save(pdf, garbage=4, deflate=True, no_new_id=True)
        compare(host, results, args.output / "two-kanji.png")
        assert not net
    # pdffonts checks that every used CJK subset travels with the PDF.
    lines = check_output(["pdffonts", str(pdf)], text=True).splitlines()[2:]
    assert lines and all(
        line.split()[-5] == "yes" and line.split()[-3] == "yes" for line in lines
    ), lines
    write_json(
        args.output / "decision-proofs.json",
        {
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "pdfSHA256": sha256(pdf.read_bytes()).hexdigest(),
            "environment": env,
            "pages": rows,
            "embeddedFontTable": lines,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "evidence/rc8/complex")
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    run(p.parse_args())
