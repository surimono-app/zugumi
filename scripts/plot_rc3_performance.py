"""Plot the measured renderDiagram medians and 95th percentiles on a common time scale."""

from pathlib import Path
import json
import math

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/rc3"
FONT_ROOT = Path("/usr/share/fonts/opentype/noto")


def font(size, bold=False):
    weight = "Bold" if bold else "Regular"
    return ImageFont.truetype(
        str(FONT_ROOT / f"NotoSansCJK-{weight}.ttc"), size, index=0
    )


def generate():
    reports = {
        br: json.loads((EVIDENCE / f"performance-{br}.json").read_text())
        for br in ("chromium", "webkit")
    }
    times = [
        r["warm"][stat]
        for report in reports.values()
        for r in report["matrix"]
        for stat in ("medianMs", "p95Ms")
    ]
    low = min(1, 10 ** math.floor(math.log10(min(times))))
    high = max(1000, 10 ** math.ceil(math.log10(max(times))))
    img = Image.new("RGB", (1180, 642), "#f7f6f0")
    pen = ImageDraw.Draw(img)
    ink, muted = "#20332f", "#53675f"

    def label(x, y, value, size, color=ink, bold=False, anchor="la"):
        pen.text((x, y), value, fill=color, font=font(size, bold), anchor=anchor)

    label(38, 20, "循環図の描画時間", 40, bold=True)
    label(
        39, 85, "同じ原稿をA5・藍摺・閲覧モードで描画。各条件36回、Linuxでの実測。", 20
    )
    for column, (br, report) in enumerate(reports.items()):
        x = 38 + 575 * column
        pen.rounded_rectangle(
            [x, 140, x + 553, 585], radius=10, fill="#ffffff", outline="#bac4ba"
        )
        label(x + 20, 153, "Chromium" if br == "chromium" else "WebKit", 27, bold=True)
        label(x + 523, 164, "中央値 / 95%点（ms）", 15, muted, anchor="ra")
        start, end = x + 138, x + 377

        def axis(ms):
            return start + (end - start) * math.log(ms / low) / math.log(high / low)

        for power in range(round(math.log10(low)), round(math.log10(high)) + 1):
            ms = 10**power
            pos = axis(ms)
            pen.line((pos, 225, pos, 548), fill="#e6ebe6", width=1)
            label(pos, 552, f"{ms:g}", 14, muted, anchor="ma")
        rows = {(r["source"], r["engine"]): r for r in report["matrix"]}
        for group, (key, name) in enumerate(
            (
                ("proof-loop", "4工程・5辺"),
                ("retry-16", "16工程・18辺"),
                ("retry-48", "48工程・57辺"),
            )
        ):
            y0 = 205 + group * 117
            label(x + 20, y0, name, 18, bold=True)
            for j, (engine, title, color) in enumerate(
                (
                    ("print", "印刷向け", "#235f54"),
                    ("mermaid", "標準", "#2f5c89"),
                    ("beautiful", "Beautiful", "#8d4b31"),
                )
            ):
                warm = rows[key, engine]["warm"]
                mid, p95 = warm["medianMs"], warm["p95Ms"]
                y = y0 + 35 + j * 25
                label(x + 29, y, title, 15, anchor="lm")
                a, b = axis(mid), axis(p95)
                pen.line((a, y, b, y), fill=color, width=3)
                pen.ellipse((a - 5, y - 5, a + 5, y + 5), fill=color)
                pen.line((b, y - 5, b, y + 5), fill=color, width=2)
                label(x + 525, y, f"{mid:.1f} / {p95:.1f}", 16, anchor="rm")
    label(
        39,
        600,
        "横軸は対数目盛（ms）。丸は中央値、線の右端は95%点。各セッションの初回を除く。",
        16,
        muted,
    )
    img.save(EVIDENCE / "render-times.png", optimize=True)


if __name__ == "__main__":
    generate()
