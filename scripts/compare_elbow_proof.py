"""Render the two published SVGs at equal scale, with a detail of their crossing."""

import argparse
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

STEM = "nested-exit-TB-03"


def crop(src, vw, rect, target):
    factor = src.width / vw
    return src.crop(tuple(round(c * factor) for c in rect)).resize(
        target, Image.Resampling.LANCZOS
    )


def build(directory, output):
    face = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    main, label, note = (ImageFont.truetype(face, size) for size in (36, 26, 20))
    canvas = Image.new("RGB", (1200, 700), "#f9f9f5")
    pen = ImageDraw.Draw(canvas)
    pen.text(
        (30, 20), "曲がり角で接続先が変わって見える箇所", font=main, fill="#173c34"
    )
    pen.text(
        (32, 83),
        "「写真を選ぶ」から先の配線を同じ倍率で比較。下段は中央部分の拡大。",
        font=note,
        fill="#394e47",
    )
    for index, rev in enumerate(("before", "after")):
        svg = directory / f"{STEM}-{rev}.svg"
        vw = float(ET.parse(svg).getroot().attrib["viewBox"].split()[2])
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "export.png"
            subprocess.run(
                [
                    "inkscape",
                    str(svg),
                    f"--export-filename={png}",
                    f"--export-width={round(vw * 6)}",
                ],
                check=True,
                capture_output=True,
            )
            src = Image.open(png).convert("RGB")
        x = 32 + index * 585
        pen.text(
            (x, 131),
            ("RC8　折れ点が同じ位置で接触", "RC9　白地を挟んで分離")[index],
            font=label,
            fill="#223a32",
        )

        # The same crop is used for both revisions. The two node labels above
        # and below the section show where the arrows actually terminate.
        full = crop(src, vw, (27, 123, 207, 253), (546, 394))
        canvas.paste(full, (x, 182))
        pen.rectangle((x, 182, x + 545, 575), outline="#abb9b0", width=1)
        zoom = crop(src, vw, (78, 170, 160, 187), (546, 113))
        canvas.paste(zoom, (x, 580))
        pen.rectangle((x, 580, x + 545, 692), outline="#abb9b0", width=1)
    canvas.save(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    build(args.directory, args.output)
