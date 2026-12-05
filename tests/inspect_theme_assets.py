"""Inspect themed standalone SVGs and actual Chromium print PDF; run after bun run build."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render, write_json

SOURCE = """flowchart TD
subgraph notes [編集部]
A[観察記録] -->|初校| B[配布]
end
classDef mark stroke:#b33055,fill:#fdf2d1,color:#743a11
class B mark
style B stroke:#b52d31"""
FIELDS = {
    "node": '[data-node="A"] [data-zg-role="node"]',
    "group": 'text[data-zg-role="group"]',
    "edge": 'text[data-zg-role="edge"]',
    "author": '[data-node="B"] [data-zg-role="node"]',
}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hex_color(s):
    values = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", s)
    return "#" + "".join(f"{int(c):02x}" for c in values.groups()) if values else s


def css_info(page, selector):
    return page.locator(selector).evaluate("""e=>{
      const l = [...e.querySelectorAll("tspan")].find(t => !t.querySelector('tspan')) || e;
      const s = getComputedStyle(l);
      return {text:e.textContent, font:s.fontFamily, fontPx:parseFloat(s.fontSize), fill:s.fill};
    }""")


def platform_faces(cdp, root, selector):
    node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})[
        "nodeId"
    ]
    return cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]


def collect_svg(ctx, svg, theme, name, engine):
    assert "ZugumiGlyphProbe" not in svg and "@font-face" not in svg.lower()
    page = ctx.new_page()
    try:
        page.set_content("<meta charset=utf-8><body lang=ja>" + svg)
        cdp = ctx.new_cdp_session(page)
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        root = cdp.send("DOM.getDocument")["root"]["nodeId"]
        labels = {}
        for role, selector in FIELDS.items():
            row = css_info(page, selector)
            leaf = selector + " tspan:not(:has(tspan))"
            row["platformFonts"] = platform_faces(
                cdp, root, leaf if page.locator(leaf).count() else selector
            )
            family = theme["fonts"]["node" if role == "author" else role][0]
            size = theme["sizes"]["nodePt" if role == "author" else role + "Pt"]
            assert any(
                f["familyName"] == family and f["glyphCount"] > 0
                for f in row["platformFonts"]
            ), (name, engine, role, row)
            assert hex_color(row["fill"]) == (
                "#743a11" if role == "author" else theme["colors"]["ink"]
            ), (name, engine, role, row)
            assert abs(row["fontPx"] * 0.75 - size) < 0.0001, (
                name,
                engine,
                role,
                row,
                size,
            )
            labels[role] = row
        outlines = {}
        for target in ["A", "B"]:
            row = page.locator(
                f'[data-node="{target}"] [data-zg-rule="node"]'
            ).first.evaluate(
                "e=>{const s=getComputedStyle(e);return {fill:s.fill,stroke:s.stroke,widthPt:parseFloat(s.strokeWidth)*0.75}}"
            )
            assert abs(row["widthPt"] - theme["sizes"]["rulePt"]) < 0.0001, (
                name,
                engine,
                row,
            )
            assert hex_color(row["stroke"]) == (
                theme["colors"]["rule"] if target == "A" else "#b52d31"
            ), (name, engine, row)
            assert hex_color(row["fill"]) == (
                theme["colors"]["paper"] if target == "A" else "#fdf2d1"
            ), (name, engine, row)
            outlines[target] = row
        heading = page.locator("g.cluster").first.evaluate("""g=>[...g.children].filter(e=>["rect","path"].includes(e.localName)).map(e=>{
          const s=getComputedStyle(e);return {type:e.localName,fill:s.fill,stroke:s.stroke}
        })""")
        if engine == "print":
            mode = theme["groupHeader"]
            assert len(heading) >= 2, (name, heading)
            if mode == "outline":
                assert (
                    heading[1]["type"] == "path"
                    and hex_color(heading[1]["stroke"]) == theme["colors"]["rule"]
                ), heading
            else:
                assert hex_color(heading[1]["fill"]) == theme["colors"]["band"], heading
                if mode == "tab":
                    assert (
                        hex_color(heading[1]["stroke"]) == theme["colors"]["accent"]
                    ), heading
        markers = page.locator("marker path, marker polygon").evaluate_all(
            "items=>items.map(e=>{const s=getComputedStyle(e);return {fill:s.fill,stroke:s.stroke}})"
        )
        assert any(
            hex_color(m["fill"]) == theme["colors"]["accent"]
            or hex_color(m["stroke"]) == theme["colors"]["accent"]
            for m in markers
        ), (name, engine, markers)
        return {
            "labels": labels,
            "outlines": outlines,
            "groupGeometry": heading,
            "markerPaint": markers,
        }
    finally:
        page.close()


def pdf_color(c):
    if c is None or len(c) != 3:
        return None
    return "#" + "".join(f"{round(x * 255):02x}" for x in c)


def inspect_pdf(file, names, designs):
    results = []
    with fitz.open(file) as doc:
        assert len(doc) == len(names), len(doc)
        for i, (page, name) in enumerate(zip(doc, names), 1):
            text = subprocess.check_output(
                ["pdftotext", "-f", str(i), "-l", str(i), "-layout", str(file), "-"],
                text=True,
            )
            assert all(
                word in text for word in ["編集部", "観察記録", "初校", "配布"]
            ), text
            fonts = subprocess.check_output(
                ["pdffonts", "-f", str(i), "-l", str(i), str(file)], text=True
            ).splitlines()[2:]
            assert fonts and all(
                re.search(r"yes\s+yes\s+yes\s+\d+\s+\d+\s*$", s) for s in fonts
            ), fonts
            assert all("Zugumi" not in line for line in fonts), fonts
            colors = designs[name]["colors"]
            draw = page.get_drawings()
            edges = [
                q.get("width")
                for q in draw
                if pdf_color(q.get("color")) == colors["rule"]
            ]
            assert edges, (name, colors, draw[:2])
            # PDF stores Type 3 text drawing operations differently from SVG.
            # Verify the authored paint against PDF graphics operators themselves.
            assert any(
                pdf_color(q.get("color")) == "#b52d31"
                and pdf_color(q.get("fill")) == "#fdf2d1"
                for q in draw
            ), name
            assert any(pdf_color(q.get("fill")) == "#743a11" for q in draw), name
            sizes = {
                span["text"]: span["size"]
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
                for span in line["spans"]
            }
            assert "初校" in sizes, sizes
            for family in set(f[0] for f in designs[name]["fonts"].values()):
                ps = family.replace(" ", "").replace("CJKJP", "CJKjp")
                assert any(ps in f for f in fonts), (name, family, fonts)
            results.append(
                {
                    "page": i,
                    "theme": name,
                    "formatPt": [page.rect.width, page.rect.height],
                    "fonts": sorted({re.split(r"\s{2,}", s.strip())[0] for s in fonts}),
                    "fontEncodings": sorted(
                        {re.split(r"\s{2,}", s.strip())[1] for s in fonts}
                    ),
                    "allEmbeddedSubsetWithUnicode": True,
                    "extractedText": " ".join(text.split()),
                    "pdfTextSizePt": sizes,
                    "svgTargetEdgePt": designs[name]["sizes"]["edgePt"],
                    "observedRuleWidthsPt": sorted(set(edges)),
                    "svgTargetRulePt": designs[name]["sizes"]["rulePt"],
                }
            )
    return results


def main():
    external = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    themes = {
        "sumikei": "sumikei",
        "shoseki": "shoseki",
        "chohyo": "chohyo",
        "shiokaze": external,
    }
    out = ROOT / "evidence"
    out.mkdir(exist_ok=True)
    print_pdf = out / "theme-ink-proof.pdf"
    outputs, designs, print_svgs = {}, {}, []
    with (
        browser_session(strict=True) as (ctx, metadata, network),
        clean_consumer(ctx) as host,
    ):
        for name, data in themes.items():
            design = host.evaluate(
                "t=>Zugumi.resolveTheme(typeof t==='string'?Zugumi.builtinThemes[t]:t).value",
                data,
            )
            designs[name] = design
            for engine in ["print", "mermaid", "beautiful"]:
                view = render(
                    host,
                    source=SOURCE,
                    engine=engine,
                    theme=data,
                    mode="view",
                    allowOverflow=True,
                )
                assert view["ok"], (name, engine, view.get("diagnostics"))
                row = collect_svg(ctx, view["svg"], design, name, engine)
                row["diagnostics"] = view["diagnostics"]
                if name == "shiokaze":
                    proof = render(
                        host, source=SOURCE, engine=engine, theme=data, mode="proof"
                    )
                    assert not proof["ok"] and {
                        x["path"]
                        for x in proof["diagnostics"]
                        if x["code"] == "theme.source-conflict"
                    } == {"colors.rule", "colors.ink"}, proof
                    row["proofBlocked"] = True
                outputs[name + "/" + engine] = row
                if engine == "print":
                    print_svgs.append(view["svg"])
        page = ctx.new_page()
        page.set_content(
            "<!doctype html><html lang=ja><meta charset=utf-8><style>@page{size:A5;margin:15mm}body{margin:0}.sheet{break-after:page}.sheet:last-child{break-after:auto}svg{display:block}</style>"
            + "".join(
                '<section class="sheet">' + svg + "</section>" for svg in print_svgs
            )
        )
        page.pdf(path=print_pdf, prefer_css_page_size=True, print_background=True)
        page.close()
        assert not network, network
    report = {
        "environment": metadata,
        "source": SOURCE,
        "files": {
            p: checksum(ROOT / p)
            for p in [
                "dist/zugumi.js",
                "dist/beautiful-1.1.3.js",
                "comparison/vendor/mermaid-12.2.0.min.js",
                "evidence/theme-ink-proof.pdf",
            ]
        },
        "svg": outputs,
        "printPdf": inspect_pdf(print_pdf, list(themes), designs),
        "pdfObservation": "Chromium generates Type 3 glyph subsets. The source SVG checks finished pt separately. PDF values below the nominal size are reported without treating them as a physical pass.",
        "networkRequests": network,
    }
    write_json(out / "theme-ink-audit.json", report)
    print(
        "Inspected colors, applied glyph faces and geometry on",
        len(outputs),
        "SVG renderings and",
        len(print_svgs),
        "Chromium PDF pages.",
    )


if __name__ == "__main__":
    main()
