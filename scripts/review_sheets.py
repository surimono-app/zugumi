"""Create reference sheets from the real screenshots without redrawing any diagram."""

import json
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageOps

from browser_env import ROOT

EVIDENCE = ROOT / "evidence"
FAMILY = subprocess.check_output(
    ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
)
INK = "#24312d"
SUB = "#4b5d55"
BG = "#f2f2eb"
THEMES = {
    "sumikei": "墨罫",
    "shoseki": "書籍",
    "chohyo": "帳票",
    "shiokaze": "潮風出版（外部）",
}
ENGINES = {
    "print": "図組 印刷向け",
    "mermaid": "Mermaid 標準",
    "beautiful": "Beautiful Mermaid",
}


def font(pt):
    return ImageFont.truetype(FAMILY, size=pt, index=0)


def text(draw, at, msg, size, color=INK):
    draw.text(at, msg, font=font(size), fill=color, anchor="lt")


def panel(canvas, path, xy, w, h):
    with Image.open(path) as src:
        shot = ImageOps.contain(
            src.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS
        )
        x, y = xy
        canvas.paste(shot, (x, y))
        ImageDraw.Draw(canvas).rectangle(
            (x - 1, y - 1, x + shot.width, y + shot.height), outline="#c7cec5"
        )


def build():
    target = EVIDENCE / "review"
    target.mkdir(exist_ok=True)
    figures = EVIDENCE / "specimens"
    specs = json.loads((EVIDENCE / "specimens.json").read_text())["figures"]
    records = {s["key"]: s for s in specs}
    for engine, name in ENGINES.items():
        canvas = Image.new("RGB", (915, 2615), BG)
        d = ImageDraw.Draw(canvas)
        text(d, (32, 26), name + "　紙面一覧", 32)
        text(
            d,
            (34, 76),
            "自然観察通信の編集工程　　四辺15 mm　　A4とA5を同じ紙面縮尺で表示",
            16,
            SUB,
        )
        for row, (theme, label) in enumerate(THEMES.items()):
            y = 125 + row * 623
            text(d, (35, y), label, 25)
            for size, x, maxw, maxh in [("a4", 35, 382, 540), ("a5", 503, 270, 382)]:
                key = f"{engine}-{theme}-{size}"
                ratio = records[key]["paperPreviewScale"]
                text(
                    d,
                    (x, y + 42),
                    f"{size.upper()}　図を紙枠に置いた倍率 {ratio * 100:.1f}%",
                    15,
                    SUB,
                )
                panel(canvas, figures / (key + ".png"), (x, y + 71), maxw, maxh)
        canvas.save(target / f"paper-gallery-{engine}.png", optimize=True)
    canvas = Image.new("RGB", (1232, 765), BG)
    d = ImageDraw.Draw(canvas)
    text(d, (29, 22), "A5で同じ原稿を組む", 36)
    text(
        d,
        (32, 75),
        "墨罫　｜　本文 118 × 180 mm　｜　14ノード・14辺・2グループ",
        18,
        SUB,
    )
    for col, (engine, label) in enumerate(ENGINES.items()):
        x = 32 + col * 402
        key = f"{engine}-sumikei-a5"
        text(d, (x, 128), label, 24)
        ratio = records[key]["paperPreviewScale"]
        text(
            d,
            (x, 173),
            "原寸で収まる" if ratio >= 1 else f"全体表示の追加縮小　{ratio * 100:.1f}%",
            17,
            SUB,
        )
        panel(canvas, figures / (key + ".png"), (x, 216), 367, 521)
    canvas.save(target / "three-engines-a5.png", optimize=True)
    canvas = Image.new("RGB", (1090, 1150), BG)
    d = ImageDraw.Draw(canvas)
    text(d, (24, 20), "合流部と辺ラベルの原寸比較", 34)
    text(
        d,
        (26, 68),
        "印刷向け　｜　同じ幅388 × 高さ154 CSS pxを切り出し、すべて同じ縮尺で表示",
        17,
        SUB,
    )
    for row, (theme, label) in enumerate(THEMES.items()):
        y = 114 + row * 260
        for col, size in enumerate(["a4", "a5"]):
            x = 26 + col * 530
            key = f"print-{theme}-{size}-merge"
            text(d, (x, y), label + "　" + size.upper(), 21)
            panel(canvas, figures / (key + ".png"), (x, y + 37), 502, 199)
    canvas.save(target / "theme-merge-sheet.png", optimize=True)


if __name__ == "__main__":
    build()
