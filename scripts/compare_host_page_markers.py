"""Show the same A5 page boundary in the RC8 and current Chromium printouts."""

import argparse
import subprocess
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def font(size):
    path = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    return ImageFont.truetype(path, size)


def crops(file):
    with fitz.open(file) as document:
        assert len(document) == 5
        items = []
        for i, label, above, below in [(0, "校正11", 2, 13), (1, "第12工程の確認", 14, 5)]:
            target, = document[i].search_for(label)
            x = (target.x0 + target.x1) / 2
            rect = fitz.Rect(x - 41, target.y0 - above, x + 41, target.y1 + below)
            pix = document[i].get_pixmap(matrix=fitz.Matrix(5, 5), clip=rect, alpha=False)
            items.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        return items


def compare(previous, current, output):
    board = Image.new("RGB", (1080, 520), "#f3f3ed")
    draw = ImageDraw.Draw(board)
    ink, muted = "#20342e", "#52635b"
    draw.text((32, 17), "改ページで矢印の先端を分断しない", fill=ink, font=font(32))
    draw.text((33, 71), "A5・48工程の印刷用PDF。第11工程から第12工程への接続を拡大。", fill=muted, font=font(18))
    draw.text((32, 211), "1ページ目", fill=ink, font=font(22))
    draw.text((32, 250), "ページ下端", fill=muted, font=font(17))
    draw.text((32, 359), "2ページ目", fill=ink, font=font(22))
    draw.text((32, 398), "ページ上端", fill=muted, font=font(17))
    for x, name, file in [(173, "RC8", previous), (620, "RC9", current)]:
        draw.text((x, 119), name, fill=ink, font=font(24))
        y = 165
        for crop in crops(file):
            draw.rectangle((x, y, x + 425, y + 148), fill="white", outline="#ced3c8")
            board.paste(crop, (x + (426 - crop.width)//2, y + (149 - crop.height)//2))
            y += 155
    draw.text((32, 478), "同じ矢印が、RC8では上下のページに分かれ、RC9では第12工程の上に収まる。", fill=muted, font=font(18))
    board.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, default=ROOT / "evidence/rc8/fonts/surimono-font-a5.pdf")
    parser.add_argument("--current", type=Path, default=ROOT / "evidence/rc9/host-font/surimono-font-a5.pdf")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc9/host-font/page-marker-comparison.png")
    args = parser.parse_args()
    compare(args.previous, args.current, args.output)
