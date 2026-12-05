"""Image of a verified PDF with the measured edge-label bounds as an overlay."""

import argparse
import subprocess
from pathlib import Path

import fitz
from mac_proof import ROOT
from mac_proof_audit import measure
from PIL import Image, ImageDraw, ImageFont


def font(points):
    family = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    return ImageFont.truetype(family, points, index=0)


def render(page, rect, scale):
    image = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=rect, alpha=False)
    return Image.frombytes("RGB", (image.width, image.height), image.samples)


def draw(pdf, output):
    audit = measure(pdf, "A5")
    with fitz.open(pdf) as document:
        page = document[0]
        words = {
            s["text"]: fitz.Rect(s["bbox"])
            for b in page.get_text("dict")["blocks"]
            for ln in b.get("lines", ())
            for s in ln["spans"]
        }
        labels = [words["海辺"], words["林"]]
        spread = labels[0] | labels[1]
        crop = fitz.Rect(spread.x0 - 25, spread.y0 - 30, spread.x1 + 27, spread.y1 + 31)
        canvas = Image.new("RGB", (1100, 660), "#f5f3ec")
        screen = ImageDraw.Draw(canvas)
        ink, accent = "#23342f", "#167764"
        screen.text(
            (32, 19), "A5のPDFで、文字と罫の仕上がりを測る", fill=ink, font=font(31)
        )
        screen.text(
            (32, 70),
            "Linux Chromiumで出力した実PDF　｜　辺ラベル7.55 pt・通常罫0.51 ptを指定",
            fill="#4e6058",
            font=font(17),
        )
        full_scale = 0.87
        full = render(page, page.rect, full_scale)
        fx, fy = 32, 115
        canvas.paste(full, (fx, fy))
        screen.rectangle(
            (fx - 1, fy - 1, fx + full.width, fy + full.height), outline="#b6c1b8"
        )
        screen.rectangle(
            (
                fx + crop.x0 * full_scale,
                fy + crop.y0 * full_scale,
                fx + crop.x1 * full_scale,
                fy + crop.y1 * full_scale,
            ),
            outline=accent,
            width=2,
        )
        rx = 432
        screen.text((rx, 119), "辺ラベルの文字枠", font=font(22), fill=ink)
        zoom = min(3.7, 630 / crop.width)
        detail = render(page, crop, zoom)
        dx, dy = rx, 163
        canvas.paste(detail, (dx, dy))
        screen.rectangle(
            (dx - 1, dy - 1, dx + detail.width, dy + detail.height), outline="#b6c1b8"
        )
        for label in labels:
            screen.rectangle(
                (
                    dx + (label.x0 - crop.x0) * zoom,
                    dy + (label.y0 - crop.y0) * zoom,
                    dx + (label.x1 - crop.x0) * zoom,
                    dy + (label.y1 - crop.y0) * zoom,
                ),
                outline=accent,
                width=2,
            )
        y = dy + detail.height + 25
        screen.text(
            (rx, y),
            "PDFから抽出した文字枠を、実際の描画と照合",
            font=font(17),
            fill=ink,
        )
        y += 43
        for text in [
            f"文字枠にインクあり　{audit['inkedGlyphs']} / {audit['glyphsMeasured']} 文字",
            f"本文領域外の文字　{audit['glyphsOutsideMargins']} 文字",
            f"最小の文字　{audit['minimumTextPt']:.3f} pt　　最小の罫　{audit['minimumStrokePt']:.5f} pt",
        ]:
            screen.text((rx, y), text, font=font(18), fill=accent)
            y += 34
        output.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--pdf", type=Path, default=ROOT / "evidence/print-margin-example.pdf"
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evidence/mac-proof-audit.png"
    )
    a = parser.parse_args()
    draw(a.pdf, a.output)
