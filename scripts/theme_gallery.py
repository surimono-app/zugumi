"""Create an offline catalogue and an A5 print proof from production SVGs."""

import hashlib
from xml.etree import ElementTree as ET
from html import escape
from pathlib import Path
import json
import tempfile

import fitz

from browser_env import (
    ROOT,
    browser_session,
    clean_consumer,
    render,
    bundle_hashes,
    write_json,
)

OUT = ROOT / "evidence/rc3/gallery"
SOURCE = ROOT / "fixtures/corpus/proof-loop.mmd"
THEMES = [
    ("sumikei", "墨罫", "白地と細い罫。分岐と戻り線を墨一色で追う。"),
    ("shoseki", "書籍", "明朝の本文ラベル。見出しと接続の文字を見分ける。"),
    ("chohyo", "帳票", "太めの罫とタブ見出し。工程や確認欄の境界を強調する。"),
    ("shiokaze", "潮風出版", "外部JSONの例。深い青緑の罫と明朝のグループ見出し。"),
    ("aizuri", "藍摺", "藍色の輪郭と薄青の箱。タブが編集部の範囲を示す。"),
    ("wakaba", "若葉", "薄緑の箱と見出し帯。広めの内余白と丸い線端を使う。"),
    ("benigara", "弁柄", "赤褐色の輪郭と明朝の本文。見出しには下罫を引く。"),
    ("senmei", "鮮明", "黒の太罫と大きめの文字。白黒で分岐や戻り線を追える。"),
]
VARIANTS = [
    (
        "wide",
        "広い余白と丸い線端",
        "若葉を基に、箱の内余白を8 pt、罫を0.85 ptに設定。",
        "wakaba",
        {"paddingPt": 8, "rulePt": 0.85, "edgeFinish": "round", "nodeFill": "#f1f5e8"},
    ),
    (
        "compact",
        "小さな余白と角を落とした線",
        "藍摺を基に、箱の内余白を3 pt、罫を1 ptに設定。",
        "aizuri",
        {"paddingPt": 3, "rulePt": 1, "edgeFinish": "bevel", "nodeFill": "#fff4d9"},
    ),
]
PAPER_CSS = """
@page{size:148mm 210mm;margin:0}*{box-sizing:border-box}
html,body{margin:0;color:#192d29;background:white;font-family:'Noto Sans CJK JP',sans-serif}
main{width:148mm;height:210mm;padding:15mm;display:flex;flex-direction:column}
header,footer,.meta{display:flex;align-items:baseline;justify-content:space-between;gap:8pt}
header,footer{font-size:8pt;letter-spacing:.035em;color:#38534b;border-bottom:.6pt solid #a4b2a8;padding-bottom:5pt}
footer{border-top:.6pt solid #a4b2a8;border-bottom:0;padding:5pt 0 0;margin-top:auto}
h1{font:600 23pt/1.5 'Noto Serif CJK JP',serif;margin:10pt 0 0;color:var(--ink)}
.sub{font-size:9pt;color:#496057;margin:0}
.figure{min-height:84mm;display:grid;place-items:center;margin:4mm 0}
#art{display:block;width:max-content;height:max-content}#art svg{display:block}
h2{font-size:10pt;font-weight:600;line-height:1.5;margin:0 0 5pt}
.notes{border-top:.8pt solid var(--ink);padding-top:7pt}
.notes p{font-size:9pt;line-height:1.65;margin:0 0 7pt}
.meta{justify-content:flex-start;gap:13pt;flex-wrap:wrap;font-size:8pt;color:#49594e}
@media print{*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""
WEB_CSS = """
:root{color-scheme:light;font:16px/1.65 'Zugumi Reader Sans',system-ui,'Hiragino Sans','Yu Gothic',sans-serif;color:#19332a;background:#f5f5ef}
*{box-sizing:border-box}body{margin:0 auto;padding:clamp(18px,4vw,55px);max-width:1260px}
header,footer,.actions{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap}
header{border-bottom:1px solid #a9b6ac;padding-bottom:10px}.brand{font:600 24px 'Zugumi Reader Serif','Hiragino Mincho ProN',serif}
h1{font:600 clamp(34px,5vw,62px)/1.3 'Zugumi Reader Serif','Hiragino Mincho ProN',serif;margin:1.5rem 0 .25rem}h2{font:600 25px 'Zugumi Reader Serif','Hiragino Mincho ProN',serif;margin:0}
a{color:#1b5946;text-underline-offset:.22em}a:focus-visible{outline:3px solid #977331;outline-offset:3px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:16px}
article{display:flex;flex-direction:column;background:white;border:1px solid #b5c1b8;padding:18px;min-width:0}
article p{font-size:14px;margin:.6rem 0;min-height:3.4em}article figure{display:grid;place-items:center;margin:0 0 12px;background:#fff;height:250px;border-block:1px solid #e5e9e3}
article img{max-width:100%;height:235px;object-fit:contain}.actions{font-size:14px;margin-top:auto}
footer{border-top:1px solid #b8c2ba;margin-top:20px;padding-top:12px;font-size:14px}
"""


def standalone_svg(svg, assets):
    """Keep exactly the shipped faces used by the drawing, including their OFL."""
    root = ET.fromstring(svg)
    names = {
        text.attrib["font-family"].strip('"')
        for text in root.iter("{http://www.w3.org/2000/svg}text")
        if "".join(text.itertext()).strip()
    }
    faces = [entry for entry in assets["faces"] if entry["family"] in names]
    if names != {entry["family"] for entry in faces} or not names:
        raise ValueError(f"単独SVGに必要な書体をすべて収録できません: {sorted(names)}")
    rules = [
        f'@font-face{{font-family:"{entry["family"]}";src:url(data:font/woff;base64,{entry["woff"]}) format("woff");font-weight:normal;font-style:normal}}'
        for entry in faces
    ]
    # Preserve the exporter's namespaces, IDs and geometry verbatim. Its root
    # opening tag is followed immediately by the SVG's children.
    end = svg.index(">") + 1
    license_text = escape(assets["license"], quote=False)
    extra = f"<metadata>{license_text}</metadata><style>{''.join(rules)}</style>"
    return svg[:end] + extra + svg[end:], sorted(names)


def catalogue(rows, out):
    cards = []
    for row in rows:
        key, title = row["id"], escape(row["name"])
        theme = row["theme"]
        # The live link represents a theme selection. Example sheets with custom
        # settings link directly to their matching SVG, not a different live view.
        live = f"../../../comparison/index.html?manuscript=proof-loop&amp;engine=print&amp;mode=proof&amp;theme={theme}"
        actions = f'<a href="{key}.svg">単独SVGを開く（{row["svgBytes"] / 1024:.0f} KiB）</a>'
        if not row["appearance"]:
            actions += f'<a href="{live}">このテーマで編集</a>'
        cards.append(
            f'<article><h2>{title}</h2><p>{escape(row["note"])}</p><figure><img src="{key}.png" alt="{title}で組んだ再読と差し戻しの図"></figure><div class="actions">{actions}</div></article>'
        )
    html = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>図組｜テーマ見本帳</title><script defer src="../../../comparison/font-data.js"></script><script defer src="../../../distribution/reader-fonts.js"></script><style>{WEB_CSS}</style><header><span class="brand">図組 Zugumi</span><a href="../../../comparison/index.html">紙面比較へ</a></header>
<main><h1>テーマ見本帳</h1><p>同じ「再読と差し戻し」の原稿を印刷向け方式で組みました。全8テーマと線・箱の調整例をA5の原寸で確認できます。 <a href="themes-a5.pdf">A5の見本帳を開く（PDF・10ページ）</a>。各SVGは使用した和文書体を収録しています。</p>
<section aria-label="テーマと調整例" class="cards">{"".join(cards)}</section></main>
<footer><span>本文領域 118 × 180 mm　｜　四辺 15 mm</span><a href="../../../fixtures/corpus/proof-loop.mmd">元のMermaid原稿</a></footer></html>"""
    (out / "index.html").write_text(html, encoding="utf-8")


def generate(out):
    source = SOURCE.read_text()
    ext = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    rows = []
    specimens = [(key, name, note, key, {}) for key, name, note in THEMES] + VARIANTS
    with (
        browser_session(strict=True, dpr=2) as (ctx, meta, requests),
        clean_consumer(ctx) as consumer,
        fitz.open() as book,
    ):
        consumer.add_script_tag(url=(ROOT / "comparison/font-data.js").as_uri())
        assets = consumer.evaluate("globalThis.ZugumiPreviewFontData")
        if assets["license"] != (ROOT / "licenses/preview-fonts-OFL.txt").read_text():
            raise ValueError("比較用の書体と同梱の許諾文が一致しません。")
        page = ctx.new_page()
        for index, (key, name, note, theme_id, appearance) in enumerate(specimens, 1):
            theme = ext if theme_id == "shiokaze" else theme_id
            r = render(
                consumer,
                source,
                "print",
                theme,
                "A5",
                mode="proof",
                appearance=appearance,
            )
            if not r["ok"] or not r["fits"]:
                raise ValueError((key, r["diagnostics"]))
            palette = consumer.evaluate(
                """([id,external]) => Zugumi.resolveTheme(
                id==='shiokaze' ? external : Zugumi.builtinThemes[id]).value""",
                [theme_id, ext],
            )
            colors = palette["colors"]
            sizes = {
                **palette["sizes"],
                **{k: v for k, v in appearance.items() if k in ("rulePt", "paddingPt")},
            }
            widths = [
                rule["widthPt"]
                for rule in r["appearance"]["rules"]
                if rule["widthPt"] > 0
            ]
            assert any(abs(w - sizes["rulePt"]) < 0.01 for w in widths), (
                key,
                widths,
                sizes,
            )
            label = f"通常罫 {sizes['rulePt']} pt　／　箱余白 {sizes['paddingPt']} pt"
            svg, embedded_fonts = standalone_svg(r["svg"], assets)
            (out / f"{key}.svg").write_text(svg, encoding="utf-8")
            page.set_content(f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>{PAPER_CSS}</style>
            <main style="--ink:{colors["rule"]}"><header><b>図組　テーマ見本帳</b><span>A5 ／ 印刷向け校正</span></header>
            <h1>{escape(name)}</h1><p class="sub">再読と差し戻し</p><section class="figure"><div id="art">{svg}</div></section>
            <section class="notes"><h2>紙面の見どころ</h2><p>{escape(note)}</p><p>「差し戻す」は校正から原稿へ戻る破線です。「再読」は最終確認に戻る自己ループです。</p>
            <div class="meta">{label}<br>本文 {escape(r["fonts"]["node"])}</div></section>
            <footer><span>原図を100%で配置</span><span>{index} / {len(specimens)}</span></footer></main>""")
            page.evaluate("document.fonts.ready")
            boxes = page.evaluate("""() => {
              const box = s => {const r=document.querySelector(s).getBoundingClientRect(); return [r.left,r.top,r.right,r.bottom]};
              return ['main','#art','.notes','footer'].map(box);
            }""")
            main, art, notes, footer = boxes
            assert (
                art[0] >= main[0]
                and art[2] <= main[2]
                and art[3] <= notes[1]
                and notes[3] <= footer[1] + 1
                and footer[3] <= main[3]
            ), (key, boxes)
            page.locator("#art").screenshot(path=out / f"{key}.png", timeout=90_000)
            pdf = page.pdf(print_background=True, prefer_css_page_size=True)
            with fitz.open(stream=pdf, filetype="pdf") as one:
                assert len(one) == 1
                printable = "".join(one[0].get_text().split())
                for word in (
                    name,
                    "編集部",
                    "原稿を整える",
                    "差し戻す",
                    "確認済み",
                    "最終確認",
                    "再読",
                    "校了",
                    "出稿",
                    "100%",
                ):
                    assert word in printable, (key, word)
                assert all(
                    abs(a * 25.4 / 72 - b) < 0.7
                    for a, b in zip(one[0].rect[2:], (148, 210))
                )
                clip = fitz.Rect(*(value * 72 / 96 for value in art))
                runs = [
                    span
                    for block in one[0].get_text("dict", clip=clip)["blocks"]
                    for line in block.get("lines", [])
                    for span in line["spans"]
                    if span["text"].strip()
                ]
                actual_labels = "".join(span["text"] for span in runs)
                assert all(
                    word in actual_labels for word in ("校正", "再読", "出稿")
                ), (key, actual_labels)
                strokes = [
                    path["width"]
                    for path in one[0].get_drawings()
                    if path.get("width") and clip.contains(path["rect"])
                ]
                assert strokes and min(strokes) > 0, key
                printed = {
                    "minimumLabelPt": round(min(s["size"] for s in runs), 4),
                    "minimumRulePt": round(min(strokes), 4),
                    "labelRuns": len(runs),
                }
                # The PDF device rounds font sizes. Record the physical value
                # independently from the renderer's intrinsic sizes.
                assert abs(printed["minimumLabelPt"] - sizes["edgePt"]) <= 0.04, (
                    key,
                    printed,
                    sizes,
                )
                assert abs(printed["minimumRulePt"] - sizes["rulePt"]) <= 0.015, (
                    key,
                    printed,
                    sizes,
                )
                book.insert_pdf(one)
            rows.append(
                {
                    "page": index,
                    "id": key,
                    "name": name,
                    "note": note,
                    "theme": theme_id,
                    "measuredPDF": printed,
                    "appearance": appearance,
                    "embeddedFonts": embedded_fonts,
                    "svgBytes": len(svg.encode()),
                    "svgSHA256": hashlib.sha256(svg.encode()).hexdigest(),
                    "fonts": r["fonts"],
                    "rulePt": sizes["rulePt"],
                    "paddingPt": sizes["paddingPt"],
                    "diagramWidthPt": r["placement"]["after"]["widthPt"],
                    "diagramHeightPt": r["placement"]["after"]["heightPt"],
                }
            )
        book.set_toc([[1, row["name"], row["page"]] for row in rows])
        book.set_metadata(
            {
                "title": "図組 テーマ見本帳・A5",
                "author": "Zugumi",
                "subject": "8テーマと線・箱の調整例",
            }
        )
        book.save(out / "themes-a5.pdf", garbage=4, deflate=True, no_new_id=True)
        assert not requests
    catalogue(rows, out)
    write_json(
        out / "manifest.json",
        {
            "bundleSHA256": bundle_hashes(),
            "browser": meta,
            "externalRequests": requests,
            "sourceSHA256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "pdfSHA256": hashlib.sha256(
                (out / "themes-a5.pdf").read_bytes()
            ).hexdigest(),
            "pages": rows,
        },
    )
    return len(rows)


def make():
    OUT.mkdir(exist_ok=True, parents=True)
    # A timeout on the ninth plate must leave the last complete catalogue intact.
    with tempfile.TemporaryDirectory(dir=OUT.parent) as draft:
        staging = Path(draft)
        count = generate(staging)
        manifest = staging / "manifest.json"
        for source in sorted(staging.iterdir()):
            if source != manifest:
                source.replace(OUT / source.name)
        manifest.replace(OUT / manifest.name)
    print(f"{count} A5 proof pages written to {OUT}")


if __name__ == "__main__":
    make()
