"""Place the two actual SVGs at the same paper width for visual comparison."""

from argparse import ArgumentParser
from pathlib import Path
import json
import re
from PIL import Image, ImageDraw, ImageFont
from browser_env import browser_session


def render(args):
    from io import BytesIO

    report = json.loads((args.input / "chromium.json").read_text())
    release = args.release or next(
        (
            d.name.upper()
            for d in (args.input.resolve(), *args.input.resolve().parents)
            if re.fullmatch(r"rc[0-9]+", d.name)
        ),
        None,
    )
    if not release:
        raise ValueError("An input outside evidence/rcN needs --release RC<N>.")

    rows = report["cases"]
    row = next(
        r
        for r in rows
        if r["source"] == "framed-sections-RL-28"
        and r["paper"] == args.paper
        and r["mode"] == "manual"
    )
    before = row["before"]
    width_mm, height_mm = (180, 267) if args.paper == "A4" else (118, 180)
    w = 610
    h = round(w * height_mm / width_mm)
    fig = Image.new("RGB", (2 * w + 78, h + 193), "#f4f2ec")
    draw = ImageDraw.Draw(fig)

    def font(n):
        return ImageFont.truetype(
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", n, index=0
        )

    draw.text(
        (26, 17), f"{args.paper}　右から左に読む28工程", font=font(33), fill="#203e35"
    )
    draw.text(
        (27, 68),
        f"弁柄　／　本文領域 {width_mm} × {height_mm} mm　／　受付と編集部の2グループ",
        font=font(19),
        fill="#4c594e",
    )
    with browser_session(engine="chromium") as (ctx, _, _):
        page = ctx.new_page()
        page.set_viewport_size({"width": w + 30, "height": h + 40})
        for index, (key, data) in enumerate([("before", before), ("after", row)]):
            x = 26 + index * (w + 26)
            scale = min(1, width_mm / data["widthMm"], height_mm / data["heightMm"])
            label = (
                "RC9　通常配置" if key == "before" else f"{release}　4行・先頭に戻る"
            )
            draw.text((x, 108), label, font=font(23), fill="#203e35")
            draw.text(
                (x, 144),
                f"図幅 {data['widthMm']:.1f} mm　／　全体見本 {scale * 100:.1f}%",
                font=font(17),
                fill="#43564b",
            )
            svg = (
                args.input / f"framed-sections-RL-28-{args.paper}-{key}.svg"
            ).read_text()
            # Observe the physical ratio even when the resulting SVG occupies
            # only part of the paper. The before and after pages share one scale.
            graphic = data["widthMm"] * scale * (w - 2) / width_mm
            page.set_content(
                f"""<html lang="ja"><style>html,body{{margin:0;background:white}}.page{{width:{w}px;height:{h}px;box-sizing:border-box;border:1px solid #bbc1b9;overflow:hidden}}svg{{display:block;width:{graphic}px;height:auto}}</style><div class="page">{svg}</div></html>"""
            )
            page.evaluate("document.fonts.ready")
            shot = page.locator(".page").screenshot()
            fig.paste(Image.open(BytesIO(shot)).convert("RGB"), (x, 181))
    fig.save(args.output)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--paper", choices=["A4", "A5"], default="A5")
    parser.add_argument(
        "--release",
        help="Candidate label, e.g. RC11. In evidence/rcN this is inferred.",
    )
    parser.add_argument("--output", type=Path, required=True)
    render(parser.parse_args())
