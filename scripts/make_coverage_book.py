"""Build a searchable offline gallery and a full-scale PDF from the shipped print renderer."""

from html import escape
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import argparse

import fitz
from PIL import Image, ImageOps

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from print_layout_specimens import PAPER, physical_page
from review_print_geometry import digest

OUT = ROOT / "evidence/rc6"
SOURCE = ROOT / "fixtures/coverage"
LABEL = {
    "ok": "校正図",
    "paper.overflow": "紙面超過",
    "source-unsupported": "図種の対象外",
    "unsupported-edge": "接続の対象外",
    "unsupported-shape": "図形の対象外",
    "syntax-error": "構文エラー",
}
CSS = """
*{box-sizing:border-box}html{color-scheme:light}body{margin:0;background:#f5f4ed;color:#1a3931;font:16px/1.65 "Zugumi Reader Sans","Noto Sans CJK JP",sans-serif}main{max-width:1300px;margin:auto;padding:clamp(16px,3vw,44px)}header{border-bottom:2px solid #27584d;padding:8px 0 24px}h1,h2{font-family:"Zugumi Reader Serif","Noto Serif CJK JP",serif;line-height:1.35}h1{font-size:clamp(32px,5vw,58px);margin:.2em 0}header p{max-width:49em}a{color:#0d5847;text-underline-offset:3px}nav{display:flex;gap:24px;flex-wrap:wrap}.filters{display:flex;align-items:flex-end;flex-wrap:wrap;gap:10px 20px;margin:22px 0}.filters label{display:grid;font-size:13px;gap:3px}input,select{font:inherit;font-size:16px;padding:7px 10px;background:white;color:inherit;border:1px solid #919f95;border-radius:4px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:18px}article{background:#fff;display:flex;flex-direction:column;border:1px solid #c8cfc5;min-width:0}article img{width:100%;aspect-ratio:2/1;object-fit:contain;border-bottom:1px solid #d8ddd4}article section{padding:16px 18px;display:flex;flex:1;flex-direction:column}.meta{font-size:13px;color:#43645b}h2{font-size:23px;margin:.28em 0 .2em}article p{margin:.2em 0 .7em;font-size:15px}details{font-size:14px}summary{cursor:pointer}pre{overflow:auto;background:#f4f5ef;max-height:19em;padding:10px;line-height:1.4;tab-size:4}.actions{display:flex;align-items:end;gap:18px;margin-top:auto;padding-top:14px;font-size:15px}.actions a:first-child{font-weight:700}label:focus-within,summary:focus-visible,a:focus-visible{outline:2px solid #a6572c;outline-offset:2px}[hidden]{display:none!important}
"""
FILTER_JS = """
const cards=[...document.querySelectorAll('.grid article')];
const query=document.querySelector('#query'), statusFilter=document.querySelector('#status');
function filter(){
 const word=query.value.trim().toLocaleLowerCase();
 const chosen=cards.filter(card=>{
   const found=(!statusFilter.value||card.dataset.status.split(" ").includes(statusFilter.value))&&card.dataset.key.includes(word);
   card.hidden=!found;return found;
 });
 document.querySelector('#count').textContent=chosen.length+' / '+cards.length+' 件';
 document.querySelector('#empty').hidden=chosen.length!==0;
}
query.addEventListener('input',filter);statusFilter.addEventListener('change',filter);filter();
"""


def diagnosis_page(page, case, code, source, outcomes):
    lines = source.splitlines()
    excerpt = lines if len(lines) <= 12 else [*lines[:6], "　…", *lines[-4:]]
    sizes = []
    if code == "paper.overflow":
        for size, result in outcomes.items():
            reason = next(d for d in result["diagnostics"] if d["code"] == code)
            if isinstance(reason.get("actual"), (int, float)) and isinstance(
                reason.get("expected"), (int, float)
            ):
                axis = "高さ" if "height" in reason.get("path", "") else "幅"
                sizes.append(
                    f"{size}　必要な{axis} {reason['actual'] * 25.4 / 72:.1f} mm、使える{axis} {reason['expected'] * 25.4 / 72:.1f} mm"
                )
    measurements = "".join("<div>" + escape(s) + "</div>" for s in sizes)
    page.set_content(f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
    @page{{size:A5;margin:0}}*{{box-sizing:border-box}}body{{margin:0;color:#243a33;font:10pt/1.75 "Noto Sans CJK JP",sans-serif}}
    article{{width:148mm;height:210mm;padding:15mm}}header{{font-size:8pt;border-bottom:.5pt solid #a9b9ae;padding-bottom:3mm}}
    h1{{font:18pt "Noto Serif CJK JP";margin:12mm 0 5mm}}.code{{border-left:2pt solid #a35c32;padding:3mm;background:#f5efe9;overflow-wrap:anywhere}}
    pre{{font:8pt/1.65 "Noto Sans CJK JP",monospace;white-space:pre-wrap;overflow-wrap:anywhere}}*{{print-color-adjust:exact}}</style>
    <article><header>図組　検証原稿集　／　校正時の診断</header><h1>{escape(case["title"])}</h1>
    <div class="code">{escape(LABEL[code])}　{escape(code)}</div><p>{escape(case["purpose"])}</p>{measurements}<p>原稿{"（抜粋）" if lines != excerpt else ""}</p><pre>{escape(chr(10).join(excerpt))}</pre></article>""")
    page.evaluate("document.fonts.ready")
    return page.pdf(prefer_css_page_size=True, print_background=True)


def paper_note(page, case, gaps, size):
    # The proof stays at physical size. Only place reading notes in unused body space.
    if gaps[3] < 50:
        return None
    topology = f"{len(case['nodes'])}工程　{len(case['edges'])}接続　{len(case['groups'])}グループ"
    fits = page.evaluate(
        """([purpose,topology,name,height,bottom])=>{
        const sheet=document.querySelector('article');
        const aside=document.createElement('aside');
        aside.style.cssText='position:absolute;left:15mm;right:15mm;border-top:.45pt solid #b0bfb6;padding-top:3mm;font-size:8.8pt;line-height:1.65';
        aside.style.top=(height-bottom+6)+'mm';
        const heading=document.createElement('strong');heading.textContent='確認する点';aside.append(heading);
        const body=document.createElement('p');body.textContent=purpose;body.style.margin='1mm 0 2mm';aside.append(body);
        const meta=document.createElement('div');meta.style.cssText='color:#49635b;font-size:7.5pt';meta.textContent=topology+'　／　'+name+'.mmd';aside.append(meta);
        sheet.append(aside);
        const ok=aside.getBoundingClientRect().bottom+8<sheet.querySelector('footer').getBoundingClientRect().top;
        if(!ok)aside.remove();return ok;
    }""",
        [case["purpose"], topology, case["id"], PAPER[size][1], gaps[3]],
    )
    return page.pdf(prefer_css_page_size=True, print_background=True) if fits else None


def thumbnail(docpage, clip, path):
    rect = (clip & docpage.rect) if clip else docpage.rect
    factor = min(960 / rect.width, 500 / rect.height, 2.5)
    pix = docpage.get_pixmap(matrix=fitz.Matrix(factor, factor), clip=rect, alpha=False)
    img = Image.open(BytesIO(pix.tobytes("png"))).convert("RGB")
    canvas = Image.new("RGB", (640, 320), "white")
    scaled = ImageOps.contain(img, (620, 300), Image.Resampling.LANCZOS)
    canvas.paste(scaled, ((640 - scaled.width) // 2, (320 - scaled.height) // 2))
    canvas.save(path, optimize=True)


def gallery(rows):
    cards = []
    for case, row, source in rows:
        code = row["diagnostic"] or "ok"
        filters = " ".join(
            sorted(
                {
                    "ok" if value == "ok" else "diagnostic"
                    for value in row["papers"].values()
                }
            )
        )
        name = escape(case["id"])
        url = (
            "../../comparison/index.html?manuscript=case-"
            + name
            + "&amp;engine=print&amp;theme=shiokaze&amp;mode=proof"
        )
        tags = "・".join(case["tags"])
        status = LABEL[code]
        if any(value == "ok" for value in row["papers"].values()) and any(
            value != "ok" for value in row["papers"].values()
        ):
            status = "／".join(
                p
                + " "
                + ("校正図" if value == "ok" else LABEL.get(value[-1], value[-1]))
                for p, value in row["papers"].items()
            )
        key = escape(
            " ".join(
                [
                    case["id"],
                    case["title"],
                    case["purpose"],
                    tags,
                    status,
                    case.get("direction", ""),
                    source,
                ]
            ).lower(),
            quote=True,
        )
        cards.append(
            f"""<article data-status="{filters}" data-key="{key}"><img loading="lazy" src="previews/{name}.png" width="640" height="320" alt="{escape(case["title"])}の{"校正図" if code == "ok" else "診断ページ"}"><section><span class="meta">{escape(status)}　／　{escape(tags)}</span><h2>{escape(case["title"])}</h2><p>{escape(case["purpose"])}</p><details><summary>Mermaid原稿を見る</summary><pre>{escape(source)}</pre></details><div class="actions"><a data-case="{name}" href="{url}">比較画面で開く</a><a href="../../fixtures/coverage/{name}.mmd" download>原稿を保存</a></div></section></article>"""
        )
    return f"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>図組 | 検証原稿集</title><style>{CSS}</style><script defer src="../../comparison/font-data.js"></script><script defer src="../../distribution/reader-fonts.js"></script><main><header><h1>検証原稿集</h1><p>各原稿を印刷向け方式と「潮風出版」で校正しました。途中の枠、循環、合流など、確認したい条件から図を探せます。比較画面ではA4とA5を並べてテーマや高さを変更できます。</p><nav><a href="specimen-book.pdf">原寸の見本帳を開く（PDF）</a><a href="../../comparison/index.html">紙面比較へ</a></nav></header><div class="filters"><label>原稿・工程名・条件を検索<input type="search" id="query"></label><label>結果<select id="status"><option value="">すべて</option><option value="ok">校正図</option><option value="diagnostic">診断</option></select></label><span id="count" aria-live="polite">{len(rows)} 件</span></div><p id="empty" hidden>一致する原稿がありません。検索語や結果の条件を変えてください。</p><div class="grid">{"".join(cards)}</div></main><script>{FILTER_JS}</script></html>"""


def overview(page, rows, out):
    from base64 import b64encode

    by_id = {c["id"]: c for c, _, _ in rows}
    selected = [
        ("three-envelopes", "三重の枠"),
        ("westbound", "右から左へ読む"),
        ("repair-loop", "差し戻し"),
        ("wide-terminal-rule", "太い終点罫"),
        ("large-type-handoff", "30pxの決裁欄"),
        ("museum-seal-review", "長い条件文の分岐"),
    ]
    cards = []
    for cid, purpose in selected:
        png = b64encode((out / "previews" / (cid + ".png")).read_bytes()).decode(
            "ascii"
        )
        cards.append(
            f'<article><img src="data:image/png;base64,{png}"><div><b>{escape(purpose)}</b><span>{escape(by_id[cid]["title"])}</span></div></article>'
        )
    page.set_content(
        """<html lang="ja"><meta charset="utf-8"><style>
      *{box-sizing:border-box}body{margin:0;font:16px "Noto Sans CJK JP",sans-serif;color:#203e34}
      main{width:1040px;background:#f4f4ed;padding:22px 28px 26px}header{display:flex;align-items:baseline;justify-content:space-between;border-bottom:2px solid #345d50;margin-bottom:13px}
      h1{font:30px "Noto Serif CJK JP",serif;margin:0 0 8px}p{color:#4e665b;font-size:15px}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px}
      article{background:white;border:1px solid #c1cec3}img{display:block;width:100%;border-bottom:1px solid #e2e6df}
      article div{padding:9px 12px;display:flex;align-items:baseline;justify-content:space-between;gap:5px}b{font-size:15px}span{color:#53655c;font-size:12px}
      </style><main><header><h1>検証原稿から見る6つの配置</h1><p>潮風出版　／　実寸PDFから抜粋</p></header><div class="grid">"""
        + "".join(cards)
        + "</div></main>"
    )
    page.evaluate("document.fonts.ready")
    page.locator("main").screenshot(path=out / "examples.png")


def make(out):
    cases = json.loads((SOURCE / "manifest.json").read_text())["cases"]
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    (out / "previews").mkdir(parents=True, exist_ok=True)
    rows = []
    with (
        browser_session(strict=True) as (ctx, env, net),
        clean_consumer(ctx) as consumer,
        fitz.open() as book,
    ):
        paper_page = ctx.new_page()
        for case in cases:
            src = SOURCE / (case["id"] + ".mmd")
            source = src.read_text()
            results = {
                p: render(consumer, source, "print", theme, p, mode="proof")
                for p in ("A5", "A4")
            }
            success = next((p for p, r in results.items() if r["ok"]), None)
            diagnostic = case.get("expectDiagnostic")
            assert bool(success) != bool(diagnostic), (
                case["id"],
                [(p, r["diagnostics"]) for p, r in results.items()],
            )
            codes = {
                p: [d["code"] for d in r["diagnostics"] if d.get("severity") == "error"]
                for p, r in results.items()
            }
            for paper, result in results.items():
                expected = case.get("expectDiagnosticByPaper", {}).get(
                    paper, diagnostic
                )
                assert result["ok"] == (expected is None), (
                    case["id"],
                    paper,
                    expected,
                    result["diagnostics"],
                )
                if expected:
                    assert expected in [d["code"] for d in result["diagnostics"]], (
                        case["id"],
                        paper,
                        codes,
                    )
            size = success or "A5"
            clip = None
            if success:
                pdf, margins = physical_page(
                    paper_page,
                    results[size]["svg"],
                    size,
                    case["title"],
                    "図組　検証原稿集　／　潮風出版",
                )
                annotated = paper_note(paper_page, case, margins, size)
                if annotated:
                    pdf = annotated
                w, h = PAPER[size]
                clip = fitz.Rect(
                    *[
                        v * 72 / 25.4
                        for v in (
                            margins[0] - 1,
                            margins[1] - 1,
                            w - margins[2] + 1,
                            h - margins[3] + 1,
                        )
                    ]
                )
            else:
                pdf = diagnosis_page(paper_page, case, diagnostic, source, results)
                clip = fitz.Rect(35, 53, 390, 270)
            with fitz.open(stream=pdf, filetype="pdf") as one:
                assert len(one) == 1 and case["title"] in one[0].get_text(), (
                    case["id"],
                    len(one),
                )
                img = out / "previews" / (case["id"] + ".png")
                thumbnail(one[0], clip, img)
                book.insert_pdf(one)
            rows.append(
                (
                    case,
                    {
                        "id": case["id"],
                        "page": len(book),
                        "size": size,
                        "diagnostic": diagnostic,
                        "papers": {
                            p: "ok"
                            if r["ok"]
                            else [d["code"] for d in r["diagnostics"]]
                            for p, r in results.items()
                        },
                        "sourceSHA256": digest(src),
                        "previewSHA256": digest(img),
                    },
                    source,
                )
            )
        overview(paper_page, rows, out)
        book.set_toc([[1, c["title"], r["page"]] for c, r, _ in rows])
        book.set_metadata(
            {
                "title": "図組　検証原稿集",
                "author": "図組",
                "subject": "Mermaid原稿の実寸校正図と診断",
            }
        )
        book.save(out / "specimen-book.pdf", garbage=4, deflate=True)
        assert not net
    (out / "gallery.html").write_text(gallery(rows))
    write_json(
        out / "book.json",
        {
            "coreSHA256": digest(ROOT / "dist/zugumi.js"),
            "manifestSHA256": digest(SOURCE / "manifest.json"),
            "gallerySHA256": digest(out / "gallery.html"),
            "pdfSHA256": digest(out / "specimen-book.pdf"),
            "pages": [r for _, r, _ in rows],
            "externalRequests": net,
        },
    )


def manuscripts_zip(path):
    from generate_route_manuscripts import write_sources

    with TemporaryDirectory() as folder, ZipFile(path, "w") as bundle:
        generated = Path(folder) / "generated"
        write_sources(generated)

        def add(name, data):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            bundle.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=7)

        for p in sorted(SOURCE.iterdir()):
            if p.is_file():
                add("authored/" + p.name, p.read_bytes())
        for p in sorted(generated.rglob("*")):
            if p.is_file():
                add("generated/" + p.relative_to(generated).as_posix(), p.read_bytes())
        guide = (
            (ROOT / "fixtures/coverage-manuscripts.md")
            .read_text()
            .replace("](coverage/", "](authored/")
        )
        add(
            "README.md",
            (
                "# Mermaid検証原稿集\n\n"
                "authored/ は個別に期待結果を定義した原稿、generated/ は工程の構造・文字・罫線・向きを組み合わせた再現用原稿です。"
                "各 .mmd はUTF-8です。図組の比較画面で「原稿を編集」からファイルを読み込み、「紙面に反映」を押すと対象の図を校正できます。"
                "生成原稿の検証に使った判型とテーマは generated/manifest.json に記録しています。\n\n"
                + guide.split("## 再現", 1)[0]
            ).encode(),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--manuscripts-zip", type=Path)
    args = parser.parse_args()
    make(args.output)
    if args.manuscripts_zip:
        manuscripts_zip(args.manuscripts_zip)
