"""Verify every proof page's text, bookmarks and font embedding, and sample printed ink using Poppler."""

import argparse
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from xml.etree import ElementTree as ET

import fitz
from PIL import Image, ImageOps, ImageDraw, ImageFont
from inspect_pdf_fonts import inspect_pdf
from inspect_workbench import ROOT
from browser_env import browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL
from print_layout_specimens import PAPER
from review_print_geometry import box, number, stroke, digest

OUT = ROOT / "evidence/rc6"


def sorted_coord(shape, axis):
    x, y, w, h = box(shape)
    return (x, x + w, y, y + h) if axis == "x" else (y, y + h, x, x + w)


def nearest_dark(im, point, axis, scale):
    x, y = (round(v * scale) for v in point)
    radius = round(1.1 * scale)
    # Measure near expected lines independently on each side using rasterized ink.
    # Each of the two lines is thicker than one device pixel at the tested dpi.
    candidates = []
    for delta in range(-radius, radius + 1):
        pixel = (x + delta, y) if axis == "x" else (x, y + delta)
        if im.getpixel(pixel) < 174:
            candidates.append((x if axis == "x" else y) + delta)
    assert candidates, (axis, point)
    return min(candidates), max(candidates)


def printed_gaps(out, book, records):
    targets = [
        ("archive-handoff", "desk", "stamp", "TB"),
        ("archive-handoff", "vault", "store", "TB"),
        ("eastbound", "gate", "issue", "LR"),
        ("westbound", "ship", "send", "RL"),
    ]
    readings = []
    with (
        TemporaryDirectory() as tmp,
        browser_session(strict=True) as (ctx, _, net),
        clean_consumer(ctx) as consumer,
    ):
        for cid, gid, nid, d in targets:
            record = next(r for r in records if r["id"] == cid)
            page = book[record["page"] - 1]
            src = (ROOT / "fixtures/coverage" / (cid + ".mmd")).read_text()
            res = render(consumer, src, "print", EXTERNAL, record["size"], mode="proof")
            assert res["ok"]
            root = ET.fromstring(res["svg"])
            frame = root.find(f".//*[@data-group='{gid}']/*[@data-zg-rule='group']")
            node = root.find(f".//*[@data-node='{nid}']/*[@data-zg-rule='node']")
            assert frame is not None and node is not None, (cid, gid, nid)
            axis = "y" if d == "TB" else "x"
            scale = number(root, "width") / float(root.get("viewBox").split()[2])
            w, h = PAPER[record["size"]]
            # Place at the offset used for the paper: 15mm top, centered on the sheet.
            start = ((w * 72 / 25.4 - number(root, "width")) / 2, 15 * 72 / 25.4)
            f1, f2, _, _ = sorted_coord(frame, axis)
            n1, n2, s1, s2 = sorted_coord(node, axis)
            if d == "RL":
                low, high = f1, n1
            else:
                low, high = n2, f2
            theoretical = (
                ((high - low) - (stroke(node) + stroke(frame)) / 2) * scale * 25.4 / 72
            )
            for dpi in (300, 600):
                file = Path(tmp) / f"p{record['page']}-{dpi}"
                png = file.with_suffix(".png")
                if not png.is_file():
                    subprocess.run(
                        [
                            "pdftoppm",
                            "-f",
                            str(page.number + 1),
                            "-l",
                            str(page.number + 1),
                            "-r",
                            str(dpi),
                            "-gray",
                            "-png",
                            "-singlefile",
                            str(out / "specimen-book.pdf"),
                            str(file),
                        ],
                        check=True,
                        capture_output=True,
                    )
                with Image.open(png) as img:
                    im = img.convert("L")
                    measured = []
                    for ratio in (0.22, 0.33, 0.72):
                        cross = s1 + (s2 - s1) * ratio

                        def pt(a):
                            x, y = (a, cross) if axis == "x" else (cross, a)
                            return start[0] + x * scale, start[1] + y * scale

                        _, lo = nearest_dark(im, pt(low), axis, dpi / 72)
                        hi, _ = nearest_dark(im, pt(high), axis, dpi / 72)
                        assert hi > lo
                        measured.append(round((hi - lo - 1) * 25.4 / dpi, 3))
                assert all(abs(m - theoretical) <= 0.125 for m in measured), (
                    cid,
                    dpi,
                    measured,
                    theoretical,
                )
                readings.append(
                    {
                        "case": cid,
                        "group": gid,
                        "direction": d,
                        "dpi": dpi,
                        "svgWhiteMm": round(theoretical, 4),
                        "pdfWhiteMm": measured,
                    }
                )
        assert not net
    return readings


def inspect(out, contact_folder=None):
    cases = json.loads((ROOT / "fixtures/coverage/manifest.json").read_text())["cases"]
    records = json.loads((out / "book.json").read_text())["pages"]
    doc = out / "specimen-book.pdf"
    fonts = inspect_pdf(doc, None)
    counts = {
        "diagrams": 0,
        "diagnostics": 0,
        "nodeLabels": 0,
        "groupLabels": 0,
        "edgeLabels": 0,
    }
    with fitz.open(doc) as book:
        assert len(book) == len(cases) == len(records)
        assert book.get_toc() == [[1, c["title"], i] for i, c in enumerate(cases, 1)]
        images = []
        for p, c, r in zip(book, cases, records, strict=True):
            assert r["id"] == c["id"] and p.number + 1 == r["page"]
            assert (
                max(
                    abs(pt * 25.4 / 72 - mm)
                    for pt, mm in zip(p.rect[2:], PAPER[r["size"]])
                )
                < 0.65
            )
            text = "".join(p.get_text().split())
            if r["diagnostic"]:
                assert r["diagnostic"] in text and "原稿" in text
                counts["diagnostics"] += 1
            else:
                for name, label in (
                    ("nodes", "nodeLabels"),
                    ("groups", "groupLabels"),
                    ("edges", "edgeLabels"),
                ):
                    for item in c[name]:
                        if item["label"]:
                            assert "".join(item["label"].split()) in text, (
                                c["id"],
                                item,
                            )
                            counts[label] += 1
                counts["diagrams"] += 1
            for block in p.get_text("blocks"):
                rect = fitz.Rect(block[:4])
                assert p.rect.contains(rect), (p.number, rect)
            if contact_folder:
                pix = p.get_pixmap(matrix=fitz.Matrix(0.55, 0.55), alpha=False)
                images.append(Image.open(BytesIO(pix.tobytes("png"))).convert("RGB"))
        measures = printed_gaps(out, book, records)
        if contact_folder:
            contact_folder.mkdir(parents=True, exist_ok=True)
            font_path = subprocess.check_output(
                ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
            )
            font = ImageFont.truetype(font_path, 15)
            for offset in range(0, len(images), 8):
                chunk = images[offset : offset + 8]
                canvas = Image.new(
                    "RGB", (4 * 254, ((len(chunk) + 3) // 4) * 360), (231, 234, 224)
                )
                draw = ImageDraw.Draw(canvas)
                for i, img in enumerate(chunk):
                    col = i % 4 * 254
                    row = i // 4 * 360
                    size = ImageOps.contain(img, (238, 316))
                    canvas.paste(size, (col + (254 - size.width) // 2, row + 5))
                    draw.text(
                        (col + 7, row + 325),
                        str(offset + i + 1) + "　" + cases[offset + i]["title"],
                        font=font,
                        fill="#173f35",
                    )
                canvas.save(contact_folder / f"pages-{offset + 1:02d}.png")
    write_json(
        out / "pdf-inspection.json",
        {
            "pdfSHA256": digest(doc),
            "coreSHA256": digest(ROOT / "dist/zugumi.js"),
            "pages": len(records),
            "checkedText": counts,
            "paperInkSamples": measures,
            "embeddedFonts": fonts["fonts"],
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", type=Path, default=OUT)
    p.add_argument("--contacts", type=Path)
    opt = p.parse_args()
    inspect(opt.output_dir, opt.contacts)
