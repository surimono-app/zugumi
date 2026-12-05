"""Check that heading clearance and dotted arrow approaches survive PDF rasterization."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import write_json
from review_print_geometry import EVIDENCE, NS, box, digest, route


def frame_and_band(page):
    drawings = page.get_drawings()
    index = next(
        i
        for i, item in enumerate(drawings)
        if item["type"] == "fs" and item["items"][0][0] == "re"
    )
    outer = drawings[index]
    band = drawings[index + 1]
    assert (
        band["type"] == "f"
        and band["items"][0][0] == "re"
        and band["fill"] != (1, 1, 1)
    )
    return outer["rect"], band["rect"]


def grayscale_pixels(pdf, index, dpi, workspace):
    prefix = workspace / f"page-{index}-{dpi}"
    subprocess.run(
        [
            "pdftoppm",
            "-f",
            str(index),
            "-l",
            str(index),
            "-singlefile",
            "-r",
            str(dpi),
            "-gray",
            "-png",
            str(pdf),
            str(prefix),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    with Image.open(prefix.with_suffix(".png")) as image:
        return np.asarray(image.convert("L"))


def runs(bits):
    return int(bits[0]) + int(np.count_nonzero(bits[1:] & ~bits[:-1]))


def inspect_page(pixels, outer, band, dpi, svg=None):
    scale = dpi / 72
    l = round((band.x0 + band.width * 0.15) * scale)
    r = round((band.x0 + band.width * 0.70) * scale)
    top = round(outer.y0 * scale)
    bottom = round((band.y0 + 1) * scale)
    strip = np.median(pixels[top : bottom + 1, l:r], axis=1)
    assert min(strip) < 200 and strip[-1] < 245, (dpi, strip)
    result = {"whitePixelRowsBetweenFrameAndTitle": int(np.count_nonzero(strip >= 248))}
    if svg is None:
        return result
    frame = svg.find(f".//{NS}g[@data-group='gather']/{NS}rect[@data-zg-rule='group']")
    gx, gy, gw, gh = box(frame)
    edge = svg.find(
        f".//{NS}g[@data-edge='L_excerpt_outline_0']/{NS}path[@data-zg-rule='edge']"
    )
    points, _ = route(edge)
    (x0, y0), (x1, y1) = points[-2:]
    assert x0 == x1 and y1 > y0
    x = round((outer.x0 + (x1 - gx) * outer.width / gw) * scale)
    a = round((outer.y0 + (y0 - gy) * outer.height / gh + 0.7) * scale)
    b = round((outer.y0 + (y1 - gy) * outer.height / gh - 4.8) * scale)
    # The labelled edge's full-width shaft can cover two adjacent pixels.
    column = pixels[a:b, x - 1 : x + 2].min(axis=1)
    ink = column < 180
    assert runs(ink) >= 2 and runs(~ink) >= 2, (dpi, column.tolist())
    result.update(
        darkDashRuns=runs(ink), clearDashRuns=runs(~ink), sampledPixelRows=len(column)
    )
    return result


def main():
    pdf = EVIDENCE / "specimens/field-notes-proof.pdf"
    rows = []
    with TemporaryDirectory() as temp, fitz.open(pdf) as doc:
        for dpi in (150, 300):
            for index, (size, version) in enumerate(
                (("a5", "rc4"), ("a5", "rc3"), ("a4", "rc4"), ("a4", "rc3")), 1
            ):
                svg = (
                    ET.parse(EVIDENCE / f"specimens/field-notes-{size}.svg").getroot()
                    if version == "rc4"
                    else None
                )
                outer, band = frame_and_band(doc[index - 1])
                pixels = grayscale_pixels(pdf, index, dpi, Path(temp))
                metrics = inspect_page(pixels, outer, band, dpi, svg)
                rows.append(
                    dict(paper=size.upper(), version=version, dpi=dpi, **metrics)
                )
            for paper in ("A5", "A4"):
                latest, old = [
                    r["whitePixelRowsBetweenFrameAndTitle"]
                    for r in rows
                    if r["dpi"] == dpi and r["paper"] == paper
                ]
                assert latest - old >= dpi * 0.8 / 25.4, (dpi, paper, latest, old)
    write_json(
        EVIDENCE / "proof-grayscale.json",
        dict(
            pdfSHA256=digest(pdf),
            method="Poppler で原寸PDFをグレースケールに変換。見出しと上罫の間で濃度248/255以上の行、破線の終端でインクと紙が交互に現れる区間を数える。",
            rows=rows,
        ),
    )


if __name__ == "__main__":
    main()
