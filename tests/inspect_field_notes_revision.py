"""Verify the actual ink positions, fonts and text of the four RC5 proof pages."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import browser_session, write_json
from field_notes_revision import OUT, OLD, MM
from inspect_editorial_proof import pdf_paths, printed_dash
from inspect_gallery_fonts import RASTER, inspect_fonts
from inspect_pdf_fonts import inspect_pdf
from inspect_portable_preview import without_japanese_fonts
from review_print_geometry import NS, box, digest, route


def ink_metrics(page, svg):
    groups = page.get_drawings()
    frame = next(
        d
        for d in groups
        if d["type"] == "fs" and d["items"][0][0] == "re" and d["width"] > 0.6
    )
    ref = frame["rect"]
    gx, gy, gw, gh = box(svg.find(f".//*[@data-group='gather']/{NS}rect"))
    scale = ref.width / gw
    assert abs(scale - 0.75) < 0.0005 and abs(scale - ref.height / gh) < 0.0001

    def transform(x, y):
        return ref.x0 + (x - gx) * scale, ref.y0 + (y - gy) * scale

    def printed(element):
        x, y, w, h = box(element)
        target = fitz.Rect(*transform(x, y), *transform(x + w, y + h))
        candidates = [
            d
            for d in groups
            if d["type"] == "fs"
            and max(abs(a - b) for a, b in zip(d["rect"], target)) < 0.1
        ]
        assert len(candidates) == 1
        return candidates[0]

    terminal = printed(svg.find(f".//*[@data-node='record']/{NS}rect"))
    end = printed(svg.find(f".//*[@data-group='publish']/{NS}rect"))
    gap = (
        end["rect"].y1 - terminal["rect"].y1 - (terminal["width"] + end["width"]) / 2
    ) * MM
    dpi = 600

    def horizontal_ink(name):
        pts = route(svg.find(f".//*[@data-edge='L_{name}_outline_0']/{NS}path"))[0]
        (x1, y), (x2, _) = map(lambda p: transform(*p), pts[1:3])
        x1, x2 = sorted([x1, x2])
        inset = (x2 - x1) * 0.19
        pix = page.get_pixmap(
            dpi=dpi, clip=fitz.Rect(x1 + inset, y - 2, x2 - inset, y + 2), alpha=False
        )
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, 3
        )
        count = (img.max(axis=2) < 190).sum(axis=1)
        rows = np.flatnonzero(count > pix.width * (0.7 if name == "coast" else 0.28))
        assert len(rows) >= 2 and rows[-1] - rows[0] < 10, (name, count)
        return (pix.y + (rows[0] + rows[-1] + 1) / 2) * 72 / dpi

    rails = [horizontal_ink(k) for k in ("coast", "excerpt")]
    return {
        "terminalWhiteGapMm": round(gap, 3),
        "railDeltaMm": round(abs(rails[0] - rails[1]) * MM, 3),
        "railPageYmm": [round(y * MM, 3) for y in rails],
        "rasterDpi": dpi,
    }


def examine(engine):
    meta = json.loads((OUT / "proof-chromium.json").read_text())
    old_report = json.loads((OLD.parent / "review-chromium.json").read_text())["cases"]
    pdf = OUT / "specimens/field-notes-proof.pdf"
    font_inventory = inspect_pdf(pdf, None)
    assert all(
        "CJKjp" in f["postScriptName"]
        and all(g["properties"]["unicodeMap"] for g in f["resourceGroups"])
        for f in font_inventory["fonts"]
    )
    pages = []
    with fitz.open(pdf) as doc:
        assert len(doc) == len(doc.get_toc()) == 4
        for i, page in enumerate(doc):
            size, version = ("A5" if i < 2 else "A4"), ("rc5" if i % 2 == 0 else "rc4")
            dims = (148, 210) if size == "A5" else (210, 297)
            assert all(abs(a * MM - b) < 0.5 for a, b in zip(page.rect[2:], dims))
            folder = OUT / "specimens" if version == "rc5" else OLD
            svg = ET.parse(folder / f"field-notes-{size.lower()}.svg").getroot()
            case = (
                meta["paper"][size]["printedLayout"]
                if version == "rc5"
                else old_report[f"rc4-{size}"]
            )
            assert len(pdf_paths(page, case)) == 13
            dashes = printed_dash(page, svg)
            ink = ink_metrics(page, svg)
            expected = meta["paper"][size]["new" if version == "rc5" else "old"]
            assert (
                abs(ink["terminalWhiteGapMm"] - expected["terminalWhiteGapMm"]) < 0.03
            )
            assert abs(ink["railDeltaMm"] - expected["railDeltaMm"]) < 0.09, (
                i,
                ink,
                expected,
            )
            spans = [
                s
                for b in page.get_text("dict")["blocks"]
                for l in b.get("lines", [])
                for s in l["spans"]
            ]
            for phrase, pt in (
                ("配布部数を記録する", 9),
                ("編集と配布", 9.5),
                ("海辺", 7.5),
            ):
                assert any(
                    s["text"] == phrase and abs(s["size"] - pt) < 0.025 for s in spans
                )
            text = "".join(page.get_text().split())
            for member in svg.iter(NS + "text"):
                assert "".join("".join(member.itertext()).split()) in text
            pages.append(
                {
                    "page": i + 1,
                    "paper": size,
                    "version": version,
                    "dashes": dashes,
                    **ink,
                }
            )
    standalones = {}
    with (
        TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=engine) as (ctx, env, remote),
    ):
        page = ctx.new_page()
        for size in ("a4", "a5"):
            file = OUT / "specimens" / f"field-notes-{size}.svg"
            faces = inspect_fonts(file)
            page.goto(file.as_uri(), wait_until="load")
            raster = page.evaluate(RASTER)
            assert set(faces) == {r["family"] for r in raster}
            assert all(
                r["loaded"] and r["distinct"] == r["sampled"] >= 2 for r in raster
            )
            standalones[size] = {
                "sha256": digest(file),
                "fonts": faces,
                "paintedGlyphs": raster,
            }
        assert not remote
    write_json(
        OUT / f"printed-ink-{engine}.json",
        {
            "coreSHA256": meta["bundleSHA256"],
            "pdfSHA256": digest(pdf),
            "pdfFonts": font_inventory,
            "environment": env,
            "externalRequests": remote,
            "pages": pages,
            "standalone": standalones,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    examine(cli.parse_args().browser)
