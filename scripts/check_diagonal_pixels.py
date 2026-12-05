"""Compare how much of each marker is visible beside a sloping diamond."""

import argparse
import hashlib
import subprocess
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_terminal_pixels import snapshot
from PIL import Image, ImageChops, ImageDraw, ImageFont

SCALE = 6
SOURCE = """flowchart LR
  A[窓口] --> C{受付を閉じる}
  B[帳簿] --x C"""
MARKERS = {"arrow_point": "<-->", "arrow_circle": "o--o", "arrow_cross": "x--x"}


def inspect(host, page, source, side, *, image=False):
    result = render(host, source=source, theme="benigara", paper="A4", mode="proof")
    assert result["ok"], result
    page.set_content("<style>body{margin:0}svg{display:block}</style>" + result["svg"])
    selector = (
        '[data-start="C"][data-end="B"]'
        if side == "start"
        else '[data-start="B"][data-end="C"]'
    )
    path = page.locator(selector + ' [data-zg-rule="edge"]')
    node = page.locator('[data-node="C"]')
    attr = "marker-" + side
    value = path.get_attribute(attr)
    assert value, source

    def paint_only():
        shown = snapshot(page)
        path.evaluate("(p,a)=>p.removeAttribute(a)", attr)
        hidden = snapshot(page)
        path.evaluate("(p,[k,v])=>p.setAttribute(k,v)", [attr, value])
        mask = (
            ImageChops.difference(shown, hidden)
            .convert("L")
            .point(lambda x: 255 if x >= 8 else 0)
        )
        return sum(mask.histogram()[1:]), shown

    visible, actual = paint_only()
    node.evaluate('n=>n.style.visibility="hidden"')
    reference, _ = paint_only()
    node.evaluate('n=>n.style.removeProperty("visibility")')
    assert reference > 0

    geometry = path.evaluate(
        """(p,{side,id})=>{
        const length=p.getTotalLength(), at=side==="start"?0:length;
        const q=p.getPointAtLength(at);
        const marker=document.getElementById(id.slice(5,-1));
        const refX=Number(marker.getAttribute("refX")), w=Number(marker.getAttribute("markerWidth"));
        return {x:q.x,y:q.y,insetCssPx:(refX-8)*w/8,markerWidthCssPx:w,
                shaftTouchesOutline:document.querySelector('[data-node="C"] [data-zg-rule="node"]').isPointInStroke(q)};
    }""",
        {"side": side, "id": value},
    )
    assert geometry["shaftTouchesOutline"], (source, geometry)
    stats = {
        "visiblePixels": visible,
        "uncoveredPixels": reference,
        "visibleFraction": visible / reference,
        **geometry,
    }
    if not image:
        return stats
    x, y = [round(geometry[key] * SCALE) for key in ("x", "y")]
    crop = actual.crop((x - 120, y - 70, x + 120, y + 70))
    return result["svg"], actual, crop, stats


def panel(path, images, crops, counts):
    font_path = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )

    def font(n):
        return ImageFont.truetype(font_path, n, index=0)

    sheet = Image.new("RGB", (1080, 530), "#f6f4ee")
    draw = ImageDraw.Draw(sheet)
    draw.text((32, 16), "ひし形に接続する×印", font=font(32), fill="#1e3330")
    draw.text(
        (32, 71),
        "斜辺と交わる接続部。下段は同じ位置を6倍で表示しています。",
        font=font(19),
        fill="#3b5451",
    )
    for i, (version, im) in enumerate(images.items()):
        x = 32 + i * 516
        draw.rectangle((x, 116, x + 500, 470), fill="white", outline="#bfcac4", width=2)
        draw.text(
            (x + 18, 126),
            ("RC5　修正前", "RC6　修正後")[i],
            font=font(21),
            fill="#1b342d",
        )
        overview = im.resize(
            (int(im.width / SCALE * 1.7), int(im.height / SCALE * 1.7)),
            Image.Resampling.LANCZOS,
        )
        sheet.paste(overview, (x + (500 - overview.width) // 2, 162))
        draw.line((x + 18, 305, x + 482, 305), fill="#d4dad4")
        sheet.paste(crops[version], (x + 130, 316))
        draw.text(
            (x + 4, 478),
            f"表示された×印　{counts[version]['visibleFraction']:.0%}",
            font=font(21),
            fill="#1e3330",
        )
    sheet.save(path)


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    counts, images, crops, bundles, rows = {}, {}, {}, {}, []
    with browser_session(strict=True, dpr=SCALE) as (ctx, env, network):
        page = ctx.new_page()
        for v, dist in (("rc5", args.baseline_dist), ("rc6", args.candidate_dist)):
            bundles[v] = hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest()
            with clean_consumer(ctx, dist=dist) as host:
                svg, images[v], crops[v], counts[v] = inspect(
                    host, page, SOURCE, "end", image=True
                )
                (args.output / f"diagonal-marker-{v}.svg").write_text(svg)
                for direction in ("LR", "RL", "TB", "BT"):
                    # The transverse edge of a tall diamond is just as steep
                    # for a vertical connection as the side of a wide one.
                    label = (
                        "受付を閉じる"
                        if direction in ("LR", "RL")
                        else "受<br/>付<br/>を<br/>閉<br/>じ<br/>る"
                    )
                    for side in ("start", "end"):
                        for marker, operator in MARKERS.items():
                            pairs = (
                                (("C", "A"), ("C", "B"))
                                if side == "start"
                                else (("A", "C"), ("B", "C"))
                            )
                            source = f'flowchart {direction}\n  A[窓口]\n  B[帳簿]\n  C{{"{label}"}}\n'
                            source += "\n".join(
                                f"  {a} {operator} {b}" for a, b in pairs
                            )
                            stats = inspect(host, page, source, side)
                            rows.append(
                                dict(
                                    version=v,
                                    direction=direction,
                                    side=side,
                                    marker=marker,
                                    **stats,
                                )
                            )
        page.close()
        assert not network
    panel(args.output / "diagonal-marker-before-after.png", images, crops, counts)
    write_json(
        args.output / "diagonal-marker-pixels.json",
        {
            "source": SOURCE,
            "environment": env,
            "bundleSHA256": bundles,
            "cssPixelToDevicePixels": SCALE,
            "method": "同じSVGから端点記号一つだけを外した差分を取り、輝度が8階調以上変化した画素を数えた。ひし形を表示した結果を、ひし形だけを隠した参照値で割った。接続線はどちらも表示した。値は画素の丸めにより1をわずかに上回る場合がある。",
            "example": counts,
            "matrix": rows,
        },
    )
    assert (
        counts["rc5"]["visibleFraction"] < 0.65
        and counts["rc6"]["visibleFraction"] > 0.98
    ), counts
    candidate = [r for r in rows if r["version"] == "rc6"]
    assert len(candidate) == 24 and all(
        r["visibleFraction"] >= 0.90 for r in candidate
    ), candidate
    print(
        f"Example {counts['rc5']['visibleFraction']:.1%} → {counts['rc6']['visibleFraction']:.1%}; {len(candidate)} endpoint combinations."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_dist", type=Path)
    parser.add_argument("--candidate-dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc6")
    run(parser.parse_args())
