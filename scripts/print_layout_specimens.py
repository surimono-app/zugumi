"""Produce the physical-size A4/A5 proofs and equal-scale PNG comparison for the redlined manuscript."""

import argparse
from html import escape
import json
from pathlib import Path

import fitz

from browser_env import ROOT, browser_session, clean_consumer, write_json
from review_print_geometry import EVIDENCE, digest
from theme_gallery import standalone_svg

PAPER = {"A5": (148, 210), "A4": (210, 297)}
STYLE = """
*{box-sizing:border-box}html,body{margin:0}body{background:#f3f4ee;color:#213732;font-family:"Noto Sans CJK JP",sans-serif}
main{width:max-content;padding:26px 30px 23px}header{display:flex;justify-content:space-between;align-items:baseline;border-bottom:2px solid #31574f;padding-bottom:12px;gap:15px}
h1{font:600 27px "Noto Serif CJK JP",serif;margin:0}header p{margin:0;color:#52625a;font-size:14px}.pair{display:flex;gap:20px;margin-top:16px}
article{background:white;border:1px solid #c7d0c7;padding:14px 16px 20px}article h2{margin:0;color:#204e47;font-size:19px}article p{margin:5px 0 12px;font-size:14px;color:#4a5a54}
.figure{display:grid;justify-items:center;align-content:start}.figure svg{display:block}
"""
DETAIL = """([svg, key, width, height]) => {
  const doc=new DOMParser().parseFromString(svg,'image/svg+xml');
  const wrapper=document.createElement('div');document.body.append(wrapper);
  const root=document.importNode(doc.documentElement,true);
  wrapper.append(root);
  const get=(q)=>root.querySelector(q);
  let rect;
  if(key==='branch'){
    const shape=get('[data-node="subject"] [data-zg-rule="node"]').getBBox();
    const a=get('[data-node="woods"] [data-zg-rule="node"]').getBBox();
    rect={left:(shape.x+a.x+a.width)/2-width/2, top:(shape.y+a.y+a.height)/2-height/2};
  }else if(key==='merge'){
    const box=get('[data-node="outline"] [data-zg-rule="node"]').getBBox();
    rect={left:box.x+box.width/2-width/2,top:box.y-height*.70};
  }else{
    const box=get('[data-group="gather"] [data-zg-rule="group"]').getBBox();
    rect={left:box.x-9,top:box.y-7};
  }
  root.setAttribute('viewBox',[rect.left,rect.top,width,height].join(' '));
  root.setAttribute('width',width*1.35+'px');root.setAttribute('height',height*1.35+'px');
  const source=root.outerHTML;wrapper.remove();return source;
}"""


def comparison(page, out, data, drawings):
    before, after = (data["cases"][f"{v}-A5"] for v in ("rc3", "rc4"))
    cards = []
    for label, row, version in (
        ("修正前　RC3", before, "rc3"),
        ("修正後　RC4", after, "rc4"),
    ):
        cards.append(
            f"<article><h2>{label}</h2><p>折れ {row['totalBends']} 回　／　図の高さ {row['heightMm']:.1f} mm</p>"
            f'<div class="figure" style="width:455px">{drawings[f"{version}-A5"]}</div></article>'
        )
    frame = (
        '<!doctype html><html lang="ja"><meta charset="utf-8"><style>'
        + STYLE
        + "</style><main>"
    )
    page.set_content(
        frame
        + '<header><h1>自然観察通信の編集工程</h1><p>A5・潮風出版　同じ文字サイズで比較</p></header><div class="pair">'
        + "".join(cards)
        + "</div></main>"
    )
    page.evaluate("document.fonts.ready")
    page.locator("main").screenshot(path=out / "comparison-a5.png")
    pairs = []
    for key, title, w, h in [
        ("heading", "見出しと外罫", 171, 45),
        ("branch", "菱形の分岐と「林」", 296, 120),
        ("merge", "3本の合流と矢先", 243, 117),
    ]:
        svgs = [
            page.evaluate(DETAIL, [drawings[f"{v}-A5"], key, w, h])
            for v in ("rc3", "rc4")
        ]
        pairs.append(
            '<div class="sample"><h2>'
            + escape(title)
            + "</h2>"
            + "".join('<div class="panel">' + svg + "</div>" for svg in svgs)
            + "</div>"
        )
    page.set_content(
        frame
        + """<style>.sample,.keys{display:grid;grid-template-columns:155px 405px 405px;gap:12px;align-items:center}
    .sample{margin-top:10px}.panel{display:flex;align-items:center;justify-content:center;background:white;border:1px solid #c7d0c7;overflow:hidden;min-height:75px}
    .sample h2,.keys b{font-size:16px}.keys{margin-top:14px}.keys b{text-align:center;color:#285550}
    </style><header><h1>分岐・合流を同じ倍率で見る</h1><p>A5・書き出したSVGの拡大</p></header>
    <div class="keys"><span></span><b>修正前　RC3</b><b>修正後　RC4</b></div>"""
        + "".join(pairs)
        + "</main>"
    )
    page.evaluate("document.fonts.ready")
    page.locator("main").screenshot(path=out / "routing-detail.png")


def physical_page(page, svg, size, title, subtitle):
    width, height = PAPER[size]
    page.set_content(f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
    @page{{size:{width}mm {height}mm;margin:0}}*{{box-sizing:border-box}}
    html,body{{margin:0;background:white}}article{{position:relative;width:{width}mm;height:{height}mm;overflow:hidden;color:#29483f;font-family:'Noto Sans CJK JP',sans-serif}}
    header,footer{{position:absolute;left:15mm;right:15mm;display:flex;justify-content:space-between;font-size:7.5pt}}
    header{{top:6mm;border-bottom:.4pt solid #b7c3bc;padding-bottom:1.2mm}}footer{{bottom:5mm}}
    .art{{position:absolute;top:15mm;left:15mm;right:15mm;display:flex;justify-content:center}}
    .art svg{{display:block;flex:none}}*{{print-color-adjust:exact}}
    </style><article><header><span>{escape(title)}</span><span>{size}</span></header><div class="art">{svg}</div>
    <footer><span>{escape(subtitle)}</span><span>原寸 100%</span></footer></article>""")
    page.evaluate("document.fonts.ready")
    geometry = page.locator(".art > svg").evaluate("""e=>{
      const p=e.closest('article').getBoundingClientRect(),s=e.getBoundingClientRect(), mm=x=>x*25.4/96;
      return [mm(s.left-p.left),mm(s.top-p.top),mm(p.right-s.right),mm(p.bottom-s.bottom)]
    }""")
    assert min(geometry) >= 14.95, (title, size, geometry)
    return page.pdf(prefer_css_page_size=True, print_background=True), geometry


def make(directory, geometry_report, out):
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(geometry_report.read_text())
    assert data["coreSHA256"] == digest(ROOT / "dist/zugumi.js")
    drawings = {
        f"{v}-{p}": (directory / f"{v}-{p}.svg").read_text()
        for v in ("rc3", "rc4")
        for p in PAPER
    }
    manifest = []
    with (
        browser_session(strict=True, dpr=1.6) as (ctx, meta, network),
        clean_consumer(ctx) as consumer,
        fitz.open() as book,
    ):
        consumer.add_script_tag(url=(ROOT / "comparison/font-data.js").as_uri())
        assets = consumer.evaluate("ZugumiPreviewFontData")
        page = ctx.new_page()
        comparison(page, out, data, drawings)
        bookmarks = []
        for size in PAPER:
            for version, label in [("rc4", "修正後"), ("rc3", "修正前")]:
                key = f"{version}-{size}"
                title = f"自然観察通信の編集工程　{label}"
                svg = drawings[key]
                if version == "rc4":
                    portable, faces = standalone_svg(svg, assets)
                    (out / f"field-notes-{size.lower()}.svg").write_text(portable)
                pdf, gaps = physical_page(
                    page, svg, size, title, "潮風出版　印刷向け・校正"
                )
                with fitz.open(stream=pdf, filetype="pdf") as one:
                    assert len(one) == 1
                    heavy = one[0]
                    assert all(
                        abs(pt * 25.4 / 72 - mm) < 0.65
                        for pt, mm in zip(heavy.rect[2:], PAPER[size])
                    )
                    content = "".join(heavy.get_text().split())
                    assert all(
                        s in content
                        for s in (
                            "取材と資料集め",
                            "編集と配布",
                            "林の記録を選ぶ",
                            "比較できる過去記事がある場合",
                            "配布部数を記録する",
                        )
                    )
                    manifest.append(
                        {
                            "version": version,
                            "size": size,
                            "page": len(book) + 1,
                            "svgMarginMm": gaps,
                        }
                    )
                    bookmarks.append([1, f"{label}　{size}", len(book) + 1])
                    book.insert_pdf(one)
        book.set_toc(bookmarks)
        book.save(out / "field-notes-proof.pdf", garbage=4, deflate=True)
        assert not network
    write_json(
        out / "specimens.json",
        {
            "coreSHA256": data["coreSHA256"],
            "sourceSHA256": data["sourceSHA256"],
            "pages": manifest,
            "files": {
                p.name: digest(p)
                for p in sorted(out.iterdir())
                if p.is_file() and p.suffix in (".pdf", ".png", ".svg")
            },
            "externalRequests": network,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "directory",
        type=Path,
        help="SVG directory produced by review_print_geometry.py",
    )
    cli.add_argument("--geometry", type=Path, default=EVIDENCE / "review-chromium.json")
    cli.add_argument("--output", type=Path, default=EVIDENCE / "specimens")
    a = cli.parse_args()
    make(a.directory, a.geometry, a.output)
