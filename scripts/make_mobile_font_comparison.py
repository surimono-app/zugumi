"""Place the two actual phone-viewport screenshots at the same scale."""

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "evidence/rc8/fonts"


def build(directory):
    result = json.loads((directory / "mobile-chromium.json").read_text())
    before = result["before"]["glyphErrors"][1]
    after = result["after"]["glyphErrors"]
    font = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    frame = Image.new("RGB", (1184, 1448), "#f4f3ee")
    draw = ImageDraw.Draw(frame)
    title, heading, note = [ImageFont.truetype(font, size) for size in (45, 30, 24)]
    draw.text((46, 29), "スマートフォン幅での書体検証", font=title, fill="#172b25")
    draw.text((48, 100), "同じ編集工程の原稿を、書籍テーマとA5の本文幅で校正", font=note, fill="#43554e")
    draw.line((48, 164, 1136, 164), fill="#bdc6bf", width=2)
    for x, kind, caption in [
        (48, "before", f"旧版　字形の診断 {before} 件"),
        (609, "proof", f"修正版　字形の診断 {after} 件"),
    ]:
        draw.text((x, 190), caption, font=heading, fill="#203d33")
        with Image.open(directory / f"mobile-{kind}-chromium.png") as screenshot:
            screenshot = screenshot.convert("RGB")
            screenshot.thumbnail((523, 1135), Image.Resampling.LANCZOS)
            frame.paste(screenshot, (x, 251))
            draw.rectangle(
                (x - 1, 250, x + screenshot.width, 251 + screenshot.height),
                outline="#c1c6be",
            )
    draw.text((48, 1400), "表示幅 393 CSS px ・ タッチ設定 ・ Chromium ・ 日本語字形を欠く同名の端末書体", font=note, fill="#46584f")
    frame.save(directory / "mobile-comparison.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    build(parser.parse_args().directory)
