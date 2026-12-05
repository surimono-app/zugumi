"""Compare the annotated manuscript in the two distributions and their full-size printed pages."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from check_merge_theme_matrix import inspect_result
from field_notes_revision import geometry
from inspect_field_notes_poppler import measure
from inspect_proof_grayscale import grayscale_pixels
from print_layout_specimens import physical_page
from review_print_geometry import NS, box, digest, number, route, stroke

MM = 25.4 / 72
TO_MM = 25.4 / 96
THEMES = {
    "shiokaze": "潮風出版",
    "shoseki": "書籍",
    "sumikei": "墨罫",
    "chohyo": "帳票",
    "aizuri": "藍摺",
    "wakaba": "若葉",
    "benigara": "弁柄",
    "senmei": "鮮明",
}
BASE_SHA = "4f4c5194b87952834db5262c375ad024a1b771912c1ec766f1d2adf6195af3da"
FONT_DATA = ROOT / "comparison/font-data.js"
OUT = ROOT / "evidence/rc9/field-notes"


def primary_shapes(svg):
    root = ET.fromstring(svg)

    def rect(attr, name):
        return root.find(f".//{NS}g[@{attr}='{name}']/{NS}rect")

    return root, {
        name: rect(attr, name)
        for attr, name in (
            ("data-group", "gather"),
            ("data-group", "publish"),
            ("data-node", "outline"),
            ("data-node", "record"),
        )
    }


def measure_svg(page, result):
    base = inspect_result(result)
    root, shape = primary_shapes(result["svg"])
    gx, gy, gw, gh = box(shape["gather"])
    px, py, pw, ph = box(shape["publish"])
    left, _, width, _ = box(shape["outline"])
    titles = page.evaluate(
        """svg => {
        const root = document.body.appendChild(new DOMParser().parseFromString(svg,"image/svg+xml").documentElement);
        try { return Object.fromEntries([...root.querySelectorAll("[data-group]")].map(group => {
          const boundary=group.querySelector("[data-zg-rule=group]");
          const band=[...group.children].find(el => el!==boundary && el.tagName==="rect");
          const title=band || group.querySelector("text");
          const stroke = el => el.getAttribute("stroke") && el.getAttribute("stroke")!=="none" ? Number.parseFloat(el.getAttribute("stroke-width"))||0 : 0;
          const b=boundary.getBBox(), t=title.getBBox(), ink=(stroke(boundary)+stroke(title))/2;
          const mm = px => Math.round(px*25.4/96*10000)/10000;
          return [group.dataset.group,{titleBox:!!band,leftMm:mm(t.x-b.x-ink),topMm:mm(t.y-b.y-ink)}];
        })); } finally { root.remove(); }
    }""",
        result["svg"],
    )
    edges = {}
    for item in root.findall(f".//{NS}g[@data-edge]"):
        path = item.find(f"{NS}path[@data-zg-rule='edge']")
        pts, lengths = route(path)
        edges[item.get("data-edge")] = {
            "bends": len(lengths) - 1,
            "entryMm": round(lengths[-1] * TO_MM, 4),
            "tip": pts[-1],
            "start": pts[0],
            "path": path.get("d"),
        }
    ports = [edges[f"L_{k}_outline_0"]["tip"][0] for k in ("coast", "woods", "excerpt")]
    assert ports[0] < ports[1] < ports[2]
    measurements = {
        **base,
        "widthMm": round(result["placement"]["after"]["widthPt"] * MM, 3),
        "scale": result["placement"]["totalScale"],
        "captionClearance": titles,
        "groupGapMm": round(
            (py - gy - gh - (stroke(shape["publish"]) + stroke(shape["gather"])) / 2)
            * TO_MM,
            4,
        ),
        "woodsBranchBends": edges["L_subject_woods_0"]["bends"],
        "woodsMergeBends": edges["L_woods_outline_0"]["bends"],
        "middleTipErrorMm": round(abs(ports[1] - (left + width / 2)) * TO_MM, 4),
        "threeTipSpacingMm": geometry(result["svg"])["mergeTipSpacingMm"],
        "entryLegMm": {
            k: edges[f"L_{k}_outline_0"]["entryMm"]
            for k in ("coast", "woods", "excerpt")
        },
        "roles": {
            r: sorted(
                {
                    el.get("font-family").strip('"')
                    for el in root.iter(NS + "text")
                    if el.get("data-zg-role") == r
                }
            )
            for r in ("node", "edge", "group")
        },
        "shapeCount": {
            "nodes": len(root.findall(f".//{NS}g[@data-node]")),
            "edges": len(edges),
            "groups": len(titles),
        },
        "paths": {k: v["path"] for k, v in edges.items()},
    }
    assert measurements["woodsBranchBends"] == measurements["woodsMergeBends"] == 0
    assert measurements["middleTipErrorMm"] < 0.01
    assert min(min(v["leftMm"], v["topMm"]) for v in titles.values()) > 0
    assert measurements["groupGapMm"] > 0 and base["terminalWhiteMm"] > 0
    return measurements


def fonts(page, data):
    # Install the exact two shipped faces in the rendering document, independent of OS fonts.
    return page.evaluate(
        """async faces=>{const names=[];for(const f of faces){
      const bytes=Uint8Array.from(atob(f.woff),ch=>ch.charCodeAt(0));
      document.fonts.add(await new FontFace(f.family,bytes).load()); names.push(f.family)
    }return names}""",
        data,
    )


def compare(args):
    assert digest(args.previous / "zugumi.js") == BASE_SHA
    assets = json.loads(FONT_DATA.read_text().split("=", 1)[1].strip().rstrip(";"))
    rules = "".join(
        f'@font-face{{font-family:"{f["family"]}";src:url(data:font/woff;base64,{f["woff"]}) format("woff")}}'
        for f in assets["faces"]
    )
    external = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    rows = []
    drawings = {}
    with browser_session(engine=args.browser) as (ctx, env, requests):
        for rev, dist in (("RC8", args.previous), ("RC9", ROOT / "dist")):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                family_names = fonts(page, assets["faces"])
                for theme in THEMES:
                    for size in ("A5", "A4"):
                        r = render(
                            page,
                            theme=external if theme == "shiokaze" else theme,
                            paper=size,
                            mode="proof",
                            paperFold="auto",
                            additionalFonts=family_names,
                        )
                        assert r["ok"], (theme, size, r["diagnostics"])
                        m = measure_svg(page, r)
                        if rev == "RC8":
                            rows.append({"theme": theme, "paper": size, "before": m})
                        else:
                            row = next(
                                x
                                for x in rows
                                if x["theme"] == theme and x["paper"] == size
                            )
                            row["after"] = m
                            row["changedMetrics"] = [
                                k for k in m if m[k] != row["before"][k]
                            ]
                        if args.browser == "chromium":
                            drawings[rev, theme, size] = r["svg"]
        write_json(
            OUT / f"geometry-{args.browser}.json",
            {
                "browser": env[args.browser],
                "sourceSHA256": digest(ROOT / "fixtures/field-notes.mmd"),
                "beforeSHA256": BASE_SHA,
                "afterSHA256": digest(ROOT / "dist/zugumi.js"),
                "fontDataSHA256": digest(FONT_DATA),
                "fontFamilies": family_names,
                "paperFold": "auto",
                "mode": "proof",
                "cases": rows,
                "externalRequests": requests,
            },
        )
        assert not requests
        if args.browser == "chromium":
            page = ctx.new_page()
            print_proofs(page, drawings, rules)
    print(
        args.browser,
        [
            (r["theme"], r["paper"], r["changedMetrics"])
            for r in rows
            if r["changedMetrics"]
        ],
        flush=True,
    )


def vector_ink(page, svg):
    root, shapes = primary_shapes(svg)
    paths = page.get_drawings()
    # Locate the upper frame from its dimensions, independent of page headers, color or border width.
    _, _, w, h = box(shapes["gather"])
    upper = next(
        p
        for p in paths
        if p["type"] in ("fs", "s")
        and abs(p["rect"].width - w * 0.75) < 0.09
        and abs(p["rect"].height - h * 0.75) < 0.09
    )
    gx, gy, _, _ = box(shapes["gather"])

    def projected(element):
        x, y, w, h = box(element)
        x = upper["rect"].x0 + (x - gx) * 0.75
        y = upper["rect"].y0 + (y - gy) * 0.75
        return fitz.Rect(x, y, x + w * 0.75, y + h * 0.75)

    def rule(key):
        expected = projected(shapes[key])
        return next(
            p
            for p in paths
            if p["type"] in ("fs", "s")
            and max(abs(a - b) for a, b in zip(expected, p["rect"])) < 0.12
        )

    lower, terminal = rule("publish"), rule("record")
    white = (
        lower["rect"].y1
        - terminal["rect"].y1
        - (lower["width"] + terminal["width"]) / 2
    ) * MM
    svg_gap = geometry(svg)["terminalWhiteGapMm"]
    assert abs(white - svg_gap) < 0.04, (white, svg_gap)
    all_text = "".join(page.get_text().split())
    for t in root.iter(NS + "text"):
        label = "".join("".join(t.itertext()).split())
        assert label in all_text, label
    printed_families = sorted(
        {
            s["font"]
            for b in page.get_text("dict")["blocks"]
            for l in b.get("lines", [])
            for s in l["spans"]
        }
    )
    return {
        "terminalWhiteMm": round(white, 4),
        "pdfTextSpanFontLabels": printed_families,
        "allSvgLabelsInPdf": True,
    }


def print_proofs(page, drawings, rules):
    collected = {}
    for size, dims in (("A5", (148, 210)), ("A4", (210, 297))):
        pdf = OUT / f"field-notes-{size.lower()}.pdf"
        pages = []
        toc = []
        with fitz.open() as book:
            for theme, title in THEMES.items():
                for rev in ("RC8", "RC9"):
                    svg = drawings[rev, theme, size]
                    idx = svg.index(">") + 1
                    artwork = svg[:idx] + "<style>" + rules + "</style>" + svg[idx:]
                    raw, margins = physical_page(
                        page,
                        artwork,
                        size,
                        f"{rev}　自然観察通信の編集工程",
                        title + "　印刷向け・校正",
                    )
                    with fitz.open(stream=raw, filetype="pdf") as one:
                        assert len(one) == 1
                        entry = {
                            "page": len(book) + 1,
                            "paper": size,
                            "version": rev,
                            "theme": theme,
                            "marginsMm": [round(x, 2) for x in margins],
                            **vector_ink(one[0], svg),
                        }
                        assert rev in one[0].get_text() and all(
                            abs(a * MM - b) < 0.5 for a, b in zip(one[0].rect[2:], dims)
                        )
                        pages.append(entry)
                        book.insert_pdf(one)
                        toc.append([1, f"{title}　{rev}　{size}", len(book)])
            book.set_toc(toc)
            book.set_metadata(
                {
                    "title": f"自然観察通信の編集工程　{size}原寸　RC8・RC9",
                    "subject": "本文の実寸、折れ角と枠の余白を確認する8テーマの校正刷り",
                }
            )
            book.save(pdf, garbage=4, deflate=True)
        for row in pages:
            number = str(row["page"])
            inventory = subprocess.check_output(
                ["pdffonts", "-f", number, "-l", number, str(pdf)], text=True
            )
            faces = set()
            for line in inventory.splitlines()[2:]:
                data = line.split()
                assert data[-5] == data[-3] == "yes", line
                faces.add(data[0].split("+")[-1])
            assert faces and all(
                name in {"NotoSerifCJKjp-Regular", "NotoSansCJKjp-Regular"}
                for name in faces
            ), faces
            row["embeddedPostScriptNames"] = sorted(faces)
        # Independently measure both versions of the originally marked publication theme in the Poppler raster.
        labels = ET.fromstring(
            subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
        ).findall(".//{*}page")
        assert len(labels) == len(pages) == 16
        with TemporaryDirectory() as tmp:
            for p in pages[:2]:
                bitmap = grayscale_pixels(pdf, p["page"], 300, Path(tmp))
                actual = measure(
                    bitmap, labels[p["page"] - 1].findall(".//{*}word"), 300, 192
                )
                assert (
                    abs(actual["terminalWhiteGapMm"] - p["terminalWhiteMm"]) < 0.11
                    and actual["railDeltaMm"] <= 0.09
                )
                p["poppler300dpi"] = actual
        collected[size] = {"sha256": digest(pdf), "pages": pages}
    write_json(
        OUT / "printed.json",
        {
            "sourceSHA256": digest(ROOT / "fixtures/field-notes.mmd"),
            "fontDataSHA256": digest(FONT_DATA),
            "renderer": "Chromium print, PyMuPDF vectors and text, Poppler 300 dpi for the annotated theme",
            "papers": collected,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--previous", type=Path, required=True)
    cli.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    compare(cli.parse_args())
