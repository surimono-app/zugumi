"""Read the physical PDF paths and reopen both delivered SVGs with system Japanese fonts removed."""

import argparse
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import browser_session, write_json
from inspect_gallery_fonts import RASTER, inspect_fonts
from inspect_portable_preview import without_japanese_fonts
from review_print_geometry import EVIDENCE, EXPECTED, NS, box, digest, route

MM_PER_PT = 25.4 / 72


def pdf_paths(page, case):
    # The PDF backend emits dashed edges as small filled shapes. Read those
    # from pixels below; solid shafts remain vector paths in SVG painting order.
    solids = [
        row
        for row in page.get_drawings()
        if row["type"] == "s"
        and row["items"]
        and all(item[0] == "l" for item in row["items"])
    ]
    ids = [f"{a}-{b}" for a, b in EXPECTED if (a, b) != ("excerpt", "outline")]
    measured = {}
    for key, row in zip(ids, solids, strict=True):
        assert abs(row["width"] - case["minimumRulePt"]) < 0.02
        items = row["items"]
        lengths = [abs(p2 - p1) * MM_PER_PT for _, p1, p2 in items]
        expected = case["edges"][key]
        assert abs(sum(lengths) - expected["lengthMm"]) < 0.025, (
            key,
            lengths,
            expected,
        )
        assert abs(lengths[-1] - expected["entryMm"]) < 0.02
        assert len(lengths) - 1 == expected["bends"], (key, lengths)
        measured[key] = dict(
            bends=len(lengths) - 1,
            entryMm=round(lengths[-1], 3),
            lengthMm=round(sum(lengths), 3),
        )
    return measured


def printed_dash(page, svg):
    frame = svg.find(f".//{NS}g[@data-group='gather']/{NS}rect[@data-zg-rule='group']")
    gx, gy, gw, gh = box(frame)
    outer = next(
        row["rect"]
        for row in page.get_drawings()
        if row["type"] == "fs" and row["items"][0][0] == "re" and row["width"] > 0.6
    )
    sx, sy = outer.width / gw, outer.height / gh
    assert abs(sx - sy) < 0.0001 and abs(sx - 0.75) < 0.0005, (sx, sy)
    edge = svg.find(
        f".//{NS}g[@data-edge='L_excerpt_outline_0']/{NS}path[@data-zg-rule='edge']"
    )
    points, _ = route(edge)
    (x0, y0), (x1, y1) = points[-2:]
    assert x0 == x1 and y0 < y1
    # Take pixels on the final shaft, leaving the elbow and arrowhead out.
    scale = 5
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    x = round((outer.x0 + (x1 - gx) * sx) * scale)
    y0 = round((outer.y0 + (y0 - gy) * sy + 0.7) * scale)
    y1 = round((outer.y0 + (y1 - gy) * sy - 4.8) * scale)
    sample = rgb[y0:y1, x - 1 : x + 2]
    ink = sample.min(axis=1).max(axis=1) < 180
    lines = int(ink[0]) + int(np.count_nonzero(ink[1:] & ~ink[:-1]))
    gaps = int(not ink[0]) + int(np.count_nonzero(~ink[1:] & ink[:-1]))
    assert lines >= 2 and gaps >= 2, (lines, gaps, len(ink))
    return dict(
        darkRuns=lines,
        clearRuns=gaps,
        sampledShaftMm=round(len(ink) / scale * MM_PER_PT, 3),
    )


def examine(engine, output):
    files = EVIDENCE / "specimens"
    geometry = json.loads((EVIDENCE / "review-chromium.json").read_text())
    pdf = files / "field-notes-proof.pdf"
    pages = []
    with fitz.open(pdf) as book:
        assert len(book) == 4 and len(book.get_toc()) == 4
        for index, (size, version) in enumerate(
            (("A5", "rc4"), ("A5", "rc3"), ("A4", "rc4"), ("A4", "rc3"))
        ):
            page = book[index]
            case = geometry["cases"][f"{version}-{size}"]
            solids = pdf_paths(page, case)
            labels = page.get_text("dict")["blocks"]
            spans = [s for b in labels for l in b.get("lines", []) for s in l["spans"]]
            for term, size_pt in (
                ("配布部数を記録する", 9),
                ("編集と配布", 9.5),
                ("海辺", 7.5),
            ):
                assert any(
                    s["text"] == term and abs(s["size"] - size_pt) < 0.025
                    for s in spans
                ), (index, term)
            entry = dict(page=index + 1, paper=size, version=version, solidPaths=solids)
            if version == "rc4":
                svg = ET.parse(files / f"field-notes-{size.lower()}.svg").getroot()
                entry["dottedEntryRaster"] = printed_dash(page, svg)
            pages.append(entry)
    records = []
    with (
        TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=engine) as (context, env, requests),
    ):
        page = context.new_page()
        for size in ("a4", "a5"):
            path = files / f"field-notes-{size}.svg"
            faces = inspect_fonts(path)
            page.goto(path.as_uri(), wait_until="load")
            raster = page.evaluate(RASTER)
            assert {r["family"] for r in raster} == set(faces)
            assert all(
                r["loaded"] and r["distinct"] == r["sampled"] >= 2 for r in raster
            ), (engine, raster)
            records.append(
                dict(
                    paper=size.upper(),
                    sha256=digest(path),
                    fonts=faces,
                    paintedGlyphs=raster,
                )
            )
        assert not requests
    write_json(
        output,
        dict(
            browser=engine,
            pdfSHA256=digest(pdf),
            coreSHA256=geometry["coreSHA256"],
            environment=env,
            pages=pages,
            standalone=records,
            localJapaneseFonts=0,
            externalRequests=requests,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    examine(
        args.browser, args.report or EVIDENCE / f"editorial-proof-{args.browser}.json"
    )
