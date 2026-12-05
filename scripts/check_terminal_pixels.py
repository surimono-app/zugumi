"""Measure visible endpoint ink in standalone SVGs produced by the public API."""

import argparse
import hashlib
import io
import subprocess
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from PIL import Image, ImageChops, ImageDraw, ImageFont

SCALE = 4
SOURCE = """flowchart TB
  A[受け付ける] --> B[確定する]
  style B fill:#ffffff,stroke:#cc241a,stroke-width:16px"""
SIGNS = {"arrow_point": "<-->", "arrow_circle": "o--o", "arrow_cross": "x--x"}


def snapshot(page):
    return Image.open(io.BytesIO(page.locator("svg").screenshot())).convert("RGB")


def compare_marker(page, visible, attr):
    path = page.locator('[data-zg-rule="edge"]')
    marker = path.get_attribute(attr)
    assert marker, attr
    path.evaluate("(p,a)=>p.removeAttribute(a)", attr)
    hidden = snapshot(page)
    path.evaluate("(p,[k,v])=>p.setAttribute(k,v)", [attr, marker])
    # Only change the presentation of one endpoint. The arrow shaft remains in
    # both images; any difference is direct evidence of visible marker paint.
    diff = ImageChops.difference(visible, hidden)
    return sum(
        diff.convert("RGB")
        .point(lambda x: 255 if x >= 8 else 0)
        .convert("L")
        .point(lambda x: 255 if x else 0)
        .histogram()[1:]
    )


def text_on_border(page, visible):
    target = page.locator('[data-node="B"] text')
    target.evaluate("n=>n.style.visibility='hidden'")
    hidden = snapshot(page)
    target.evaluate("n=>n.style.removeProperty('visibility')")
    return sum(
        background == (204, 36, 26)
        and max(abs(a - b) for a, b in zip(glyph, background)) >= 8
        for glyph, background in zip(
            visible.get_flattened_data(), hidden.get_flattened_data()
        )
    )


def public_case(host, page, source, attrs):
    result = render(host, source=source, mode="proof", theme="sumikei")
    assert result["ok"], result
    page.set_content("<style>body{margin:0}svg{display:block}</style>" + result["svg"])
    visible = snapshot(page)
    return (
        result["svg"],
        visible,
        {attr: compare_marker(page, visible, attr) for attr in attrs},
    )


def specimen(output, pictures, counts, overprints):
    body_top = 170
    foot = body_top + max(im.height for im in pictures.values()) + 20
    canvas = Image.new("RGB", (1024, foot + 107), "#f6f4ee")
    draw = ImageDraw.Draw(canvas)
    font_path = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )

    def font(px):
        return ImageFont.truetype(font_path, px, index=0)

    draw.text((36, 20), "太い枠に入る矢印", font=font(30), fill="#1c2927")
    draw.text(
        (36, 68),
        "同じ原稿を4倍で表示。受け側の赤い枠はどちらも16pxです。",
        font=font(18),
        fill="#465957",
    )
    for index, (version, pic) in enumerate(pictures.items()):
        left = 36 + index * 490
        draw.rectangle(
            (left, 115, left + 459, foot), fill="white", outline="#cbd4ce", width=2
        )
        draw.text(
            (left + 16, 123),
            "RC5　修正前" if version == "rc5" else "RC6　修正後",
            font=font(20),
            fill="#1e3d34",
        )
        canvas.paste(pic, (left + (460 - pic.width) // 2, body_top))
        draw.text(
            (left + 2, foot + 12),
            f"見えている矢印の画素　{counts[version]} px",
            font=font(20),
            fill="#1c2927",
        )
        draw.text(
            (left + 2, foot + 44),
            f"枠に重なった文字の画素　{overprints[version]} px",
            font=font(18),
            fill="#465957",
        )
    canvas.save(output / "terminal-marker-before-after.png")


def run(baseline, candidate, output):
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    pictures, counts, bundles, overprints = {}, {}, {}, {}
    with browser_session(strict=True, dpr=SCALE, engine="chromium") as (
        ctx,
        env,
        network,
    ):
        page = ctx.new_page()
        for version, dist in (("rc5", baseline), ("rc6", candidate)):
            bundles[version] = hashlib.sha256(
                (dist / "zugumi.js").read_bytes()
            ).hexdigest()
            with clean_consumer(ctx, dist=dist) as host:
                svg, pictures[version], stats = public_case(
                    host, page, SOURCE, ["marker-end"]
                )
                counts[version] = stats["marker-end"]
                overprints[version] = text_on_border(page, pictures[version])
                (output / f"terminal-marker-{version}.svg").write_text(svg)
                for direction in ("TB", "BT", "LR", "RL"):
                    for marker, operator in SIGNS.items():
                        source = (
                            f"flowchart {direction}\n  A[受け付ける] {operator} B[確定する]\n"
                            "  style A stroke-width:16px\n  style B stroke-width:16px"
                        )
                        _, _, pixels = public_case(
                            host, page, source, ["marker-start", "marker-end"]
                        )
                        rows.append(
                            {
                                "version": version,
                                "direction": direction,
                                "marker": marker,
                                "visiblePixels": pixels,
                            }
                        )
        page.close()
        assert not network, network
    specimen(output, pictures, counts, overprints)
    write_json(
        output / "terminal-marker-pixels.json",
        {
            "source": SOURCE,
            "cssPixelToDevicePixels": SCALE,
            "environment": env,
            "bundleSHA256": bundles,
            "exampleVisiblePixels": counts,
            "exampleGlyphPixelsOverRedStroke": overprints,
            "glyphMethod": "文字だけを非表示にして赤い罫の色が現れた画素のうち、表示時とRGBが8階調以上異なる画素を数えた。",
            "method": "公開APIの出力を単独で描画し、端点記号一つだけを外した場合と比較した。RGBのいずれかが8階調以上変化した画素数。線と文字は両画像に含む。",
            "matrixNodeStrokeWidthPx": 16,
            "matrix": rows,
        },
    )
    assert counts["rc5"] == 0 and counts["rc6"] >= 40, counts
    assert overprints["rc5"] > 0 and overprints["rc6"] == 0, overprints
    for row in rows:
        values = list(row["visiblePixels"].values())
        if row["version"] == "rc5":
            assert max(values) == 0, row
        else:
            assert min(values) >= 40, row
    print(f"Example {counts}; checked {len(rows) * 2} marker ends.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_dist", type=Path)
    parser.add_argument("--candidate-dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc6")
    args = parser.parse_args()
    run(args.baseline_dist, args.candidate_dist, args.output)
