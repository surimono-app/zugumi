"""Print selected A5 specimens at their actual layout size and check the saved PDF."""

import argparse
import hashlib
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json

PAGES = [
    ("縦の工程を3列で読む", "proof-tb", ["snake", "return"]),
    ("横の工程を3行で読む", "proof-lr", ["snake", "return"]),
    ("右から読む発送票", "reverse-batches", ["auto"]),
    ("下から始まる工程", "proof-bt", ["snake", "return"]),
    ("横長の十二工程を原寸で収める", "port-relay", ["auto"]),
    ("狭い段で判定文を読む", "pocket-decisions", ["auto"]),
    ("海辺と林で分かれる編集工程", "fold-branch", ["auto"]),
    ("差し戻しのある長い編集工程", "revision-loop", ["auto"]),
]
NAMES = {"auto": "自動判定", "return": "先頭へ戻る", "snake": "蛇行", "off": "通常配置"}
STYLE = """
@page{size:148mm 210mm;margin:0}*{box-sizing:border-box}html,body{margin:0;background:#fff;color:#222d26}
body{font:8pt/1.35 'Noto Sans CJK JP',sans-serif}
section{width:148mm;height:210mm;position:relative;break-after:page;overflow:hidden}
section:last-of-type{break-after:auto}header,footer{position:absolute;left:15mm;right:15mm;display:flex;align-items:baseline;justify-content:space-between}
header{top:4.5mm;border-bottom:.45pt solid #97a69c;padding-bottom:1.8mm}
header strong{font:10pt 'Noto Serif CJK JP',serif}footer{bottom:4.5mm;border-top:.45pt solid #97a69c;padding-top:1.5mm;font-size:7pt}
.body{position:absolute;left:15mm;top:15mm;width:118mm;height:180mm;display:flex;flex-direction:column;justify-content:space-evenly;align-items:center}
figure{margin:0;text-align:center;flex:none;max-width:100%}figure svg{display:block;margin:0 auto;flex:none}
figcaption{margin-top:1.5mm;font-size:7.5pt;color:#4d5d54}
"""


def produce(atlas, output, report, *, include_review=False):
    data = json.loads(
        (atlas / "samples.js").read_text().split(" = ", 1)[1].rstrip(";\n")
    )
    docs = {d["id"]: d for d in data["cases"]}
    result = []
    sections = []
    pages = PAGES.copy()
    if include_review:
        for key in ("nested-exit-LR-05", "nested-exit-RL-11", "nested-exit-TB-03"):
            pages.append((docs[key]["title"], key, ["auto"]))
    for index, (title, key, modes) in enumerate(pages, 1):
        doc = docs[key]
        items = []
        actual = []
        for mode in modes:
            row = doc["samples"]["A5"][mode]
            if not row["proof"]:
                raise ValueError((key, mode, "A5 proof failed"))
            w, h = row["size"]
            svg = (atlas / row["file"]).read_text()
            kind = NAMES[row["style"]]
            if row["axis"]:
                kind += f"・{row['lanes']}" + ("行" if row["axis"] == "rows" else "列")
            caption = f"{NAMES[mode]}　{kind}　{w:.1f} × {h:.1f} mm"
            items.append(
                f"<figure>{svg}<figcaption>{html.escape(caption)}</figcaption></figure>"
            )
            actual.append(
                {
                    "mode": mode,
                    "widthMm": w,
                    "heightMm": h,
                    "minimumTextPt": row["textPt"],
                    "file": row["file"],
                }
            )
        assert max(r["widthMm"] for r in actual) <= 118.01
        assert sum(r["heightMm"] + 6 for r in actual) <= 180
        sections.append(
            f'<section><header><strong>{html.escape(title)}</strong><span>図組　折り返し見本帳</span></header><div class="body">{"".join(items)}</div><footer><span>A5　本文 118 × 180 mm　実寸 100%</span><span>{index} / {len(pages)}</span></footer></section>'
        )
        result.append({"page": index, "title": title, "case": key, "figures": actual})
    with (
        tempfile.TemporaryDirectory() as folder,
        browser_session() as (context, env, net),
    ):
        proof = Path(folder) / "book.html"
        proof.write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8"><title>図組　A5折り返し原寸見本帳</title><style>'
            + STYLE
            + "</style>"
            + "".join(sections)
            + "</html>"
        )
        page = context.new_page()
        page.goto(proof.as_uri())
        page.evaluate("document.fonts.ready")
        boxes = page.locator(".body").evaluate_all(
            """bodies=>bodies.map(body=>{const b=body.getBoundingClientRect();return [...body.querySelectorAll("svg")].map(s=>{const r=s.getBoundingClientRect();return {width:r.width*25.4/96,height:r.height*25.4/96,inside:r.left>=b.left-.15&&r.right<=b.right+.15&&r.top>=b.top-.15&&r.bottom<=b.bottom+.15}})})"""
        )
        for sheet, page_boxes in zip(result, boxes, strict=True):
            for fig, box in zip(sheet["figures"], page_boxes, strict=True):
                assert (
                    box["inside"]
                    and abs(box["width"] - fig["widthMm"]) < 0.06
                    and abs(box["height"] - fig["heightMm"]) < 0.06
                ), (fig, box)
        page.pdf(path=str(output), prefer_css_page_size=True, print_background=True)
    with fitz.open(output) as pdf:
        assert len(pdf) == len(result)
        for sheet, page in zip(result, pdf, strict=True):
            w, h = page.rect.width * 25.4 / 72, page.rect.height * 25.4 / 72
            assert abs(w - 148) < 0.25 and abs(h - 210) < 0.25, (w, h)
            text = re.sub(r"\s+", "", page.get_text())
            assert sheet["title"] in text and "100%" in text, (sheet["title"], text)
            for fig in sheet["figures"]:
                root = ET.parse(atlas / fig["file"]).getroot()
                for label in root.iter("{http://www.w3.org/2000/svg}text"):
                    value = re.sub(r"\s+", "", "".join(label.itertext()))
                    assert value in text, (sheet["page"], value, text)
            # Type 3 outlines emitted by Chromium store glyphs in CharProcs.
            # Poppler checks their embedding as well as embedded SFNT/CFF programs.
            font_lines = subprocess.check_output(
                [
                    "pdffonts",
                    "-f",
                    str(sheet["page"]),
                    "-l",
                    str(sheet["page"]),
                    str(output),
                ],
                text=True,
            ).splitlines()[2:]
            fonts = []
            for line in font_lines:
                columns = line.split()
                assert columns[-5] == "yes" and columns[-3] == "yes", line
                fonts.append(columns[0].split("+")[-1])
            assert any("NotoSerifCJKjp" in name for name in fonts), fonts
            sheet["embeddedFonts"] = sorted(set(fonts))
    write_json(
        report,
        {
            "pages": result,
            "size": "A5",
            "bodyMm": [118, 180],
            "scale": 1,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        },
    )
    print(
        len(result),
        "A5 pages,"
        + str(sum(len(p["figures"]) for p in result))
        + " full-size drawings",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas", type=Path, default=ROOT / "evidence/rc8/patterns")
    p.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc8/patterns/a5-reading.pdf"
    )
    p.add_argument("--report", type=Path, default=ROOT / "evidence/rc8/printed.json")
    p.add_argument("--include-review", action="store_true")
    args = p.parse_args()
    produce(args.atlas, args.output, args.report, include_review=args.include_review)
