"""Measure printed group heading clearance on the standalone SVG in a real browser."""

import argparse
from base64 import b64encode
import sys
from hashlib import sha256
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render, write_json  # noqa: E402

SOURCE = """flowchart {direction}
    subgraph desk [取材と資料集め]
        notes[観察記録を募る]
    end
    subgraph press [編集と配布]
        proof[校正する]
    end
    notes --> proof
    style desk stroke-width:{frame}px
    style press stroke-width:{frame}px"""
STYLES = {"band": "sumikei", "tab": "aizuri", "outline": "shoseki"}


def inspect(page, result):
    """Include the visible rule widths and measure the text with this browser's font."""
    actual = page.evaluate(
        """async svg => {
          const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
          document.body.replaceChildren(document.importNode(root, true));
          await document.fonts.ready;
          const groups = Array.from(document.querySelectorAll("[data-group]"));
          const group = document.querySelector("[data-group='desk']");
          const [frame, heading, text] = group.children;
          const [f, h, t] = [frame, heading, text].map(el => el.getBBox());
          const radius = el => el.getAttribute("stroke") === "none" ? 0 : parseFloat(getComputedStyle(el).strokeWidth) / 2;
          const fr = radius(frame), hr = radius(heading);
          const side = h.height === 0 && getComputedStyle(heading).strokeLinecap === "butt" ? 0 : hr;
          const bodyGaps = [];
          const frames = groups.map(group => {
            const el = group.firstElementChild, box = el.getBBox(), r = radius(el);
            const child = document.querySelector("[data-parent='" + group.dataset.group + "'] [data-zg-rule='node']");
            const n = child.getBBox(), nr = radius(child);
            bodyGaps.push(n.x - nr - (box.x + r), n.y - nr - (box.y + r),
              box.x + box.width - r - (n.x + n.width + nr),
              box.y + box.height - r - (n.y + n.height + nr));
            return { left: box.x - r, top: box.y - r, right: box.x + box.width + r, bottom: box.y + box.height + r };
          });
          const [a, b] = frames, vb = document.querySelector("svg").viewBox.baseVal;
          return {
            left: Math.min(h.x - side, t.x) - (f.x + fr),
            top: Math.min(h.y - hr, t.y) - (f.y + fr),
            right: f.x + f.width - fr - Math.max(h.x + h.width + side, t.x + t.width),
            fontSize: parseFloat(getComputedStyle(text).fontSize),
            groupGap: Math.max(b.left - a.right, a.left - b.right, b.top - a.bottom, a.top - b.bottom),
            frameMargin: Math.min(...frames.flatMap(f => [f.left, f.top, vb.width - f.right, vb.height - f.bottom])),
            bodyClearance: Math.min(...bodyGaps),
            viewWidth: vb.width
          };
        }""",
        result["svg"],
    )
    mm_per_unit = (
        result["placement"]["after"]["widthPt"] / actual["viewWidth"] * 25.4 / 72
    )
    return {
        **{
            key + "Mm": round(actual[key] * mm_per_unit, 4)
            for key in (
                "left",
                "top",
                "right",
                "groupGap",
                "frameMargin",
                "bodyClearance",
            )
        },
        "minEm": min(actual[k] for k in ("left", "top", "right")) / actual["fontSize"],
    }


def save_comparison(context, baseline, current, path):
    specimen = SOURCE.format(direction="TD", frame=4)
    columns = []
    for directory in (baseline, current):
        column = []
        with clean_consumer(context, dist=directory) as page:
            for theme in STYLES.values():
                result = render(page, specimen, theme=theme, mode="proof")
                assert result["ok"], result["diagnostics"]
                measured = inspect(page, result)
                gap = min(measured["leftMm"], measured["topMm"])
                caption = (
                    f"{gap:.2f} mm の空き" if gap >= 0 else f"{-gap:.2f} mm の重なり"
                )
                # Isolate the existing group frame and heading; use the same
                # 145 x 41 viewport around the frame corner for every specimen.
                root = ET.fromstring(result["svg"])
                layer = root.find(".//*[@data-zugumi-print]")
                for child in list(layer):
                    if child.get("data-group") != "desk":
                        layer.remove(child)
                rect = root.find(".//*[@data-group='desk']/*[@data-zg-rule='group']")
                x, y = float(rect.get("x")), float(rect.get("y"))
                root.set("viewBox", f"{x - 7} {y - 6} 145 41")
                root.set("width", "377")
                root.set("height", "106.6")
                # Use an image so the six independent SVG ID spaces stay isolated.
                data = b64encode(ET.tostring(root)).decode()
                column.append(
                    f'<figure><img src="data:image/svg+xml;base64,{data}"><figcaption>{escape(caption)}</figcaption></figure>'
                )
        columns.append(column)
    page = context.new_page()
    page.set_viewport_size({"width": 1024, "height": 950})
    rows = []
    for i, title in enumerate(("帯見出し", "枠付きタブ", "下罫付き見出し")):
        rows.append(f'<div class="style">{title}</div>{columns[0][i]}{columns[1][i]}')
    page.set_content(
        """<!doctype html><html lang="ja"><meta charset="utf-8">
      <style>
      *{box-sizing:border-box}body{margin:0;color:#1d332c;background:white;font-family:"Noto Sans CJK JP",sans-serif}
      main{width:1024px;padding:32px 40px 26px;background:#f5f5ef}h1{font:600 33px "Noto Serif CJK JP",serif;margin:0}
      p{font-size:16px;line-height:1.6;margin:8px 0 24px}.grid{display:grid;grid-template-columns:132px 1fr 1fr;gap:10px}
      .heading,.style{font-weight:600}.heading{border-bottom:2px solid #507063;padding:4px 8px;color:#385e4c}
      .style{align-self:center;font-size:17px}.heading:first-child{border:0}figure{background:white;margin:0;padding:10px}
      img{width:100%;height:auto;display:block}figcaption{margin:5px 8px 0;font-size:15px}footer{margin-top:18px;color:#42564c;font-size:14px}
      </style><main><h1>見出しと外枠の間隔</h1><p>A5の保存SVGから外枠と見出しを同じ倍率で抜粋。原稿は外枠に4 pxの罫を指定。</p>
      <div class="grid"><div class="heading"></div><div class="heading">RC3</div><div class="heading">RC4</div>"""
        + "".join(rows)
        + """</div><footer>数値は外枠の内縁から、見出しの文字または装飾までの上・左の短い方を示す。</footer></main>"""
    )
    page.wait_for_function(
        "Array.from(document.images).every(img => img.complete && img.naturalWidth > 0)"
    )
    page.evaluate("document.fonts.ready")
    path.parent.mkdir(parents=True, exist_ok=True)
    page.locator("main").screenshot(path=path)
    page.close()


def run(browser, dist, output, baseline, capture):
    with (
        browser_session(engine=browser, strict=True) as (context, env, network),
        clean_consumer(context, dist=dist) as page,
    ):
        rows = []
        for style, theme in STYLES.items():
            for scale in (1, 0.8):
                paper = page.evaluate('s => Zugumi.paperPreset("A5", 15, s)', scale)
                result = render(
                    page,
                    SOURCE.format(direction="TD", frame=4),
                    theme=theme,
                    paper=paper,
                    mode="proof",
                )
                assert result["ok"] and result["fits"], (theme, result["diagnostics"])
                measured = inspect(page, result)
                assert measured["minEm"] >= 0.395, (style, scale, measured)
                rows.append(
                    {
                        "style": style,
                        "scale": scale,
                        "direction": "TD",
                        "authorFramePx": 4,
                        **measured,
                    }
                )
            actual_size, reduced = rows[-2:]
            # The proof host compensates typography before placement. Outer
            # padding therefore keeps the same physical distance at both scales.
            assert abs(actual_size["leftMm"] - reduced["leftMm"]) < 0.03, rows[-2:]
        for direction in ("TD", "BT", "LR", "RL"):
            source = SOURCE.format(direction=direction, frame=24)
            result = render(page, source, theme="aizuri", paper="A4", mode="proof")
            assert result["ok"] and result["fits"], (direction, result["diagnostics"])
            measured = inspect(page, result)
            assert measured["minEm"] >= 0.395, (direction, measured)
            assert measured["frameMarginMm"] >= -0.0005, (direction, measured)
            assert measured["bodyClearanceMm"] >= 0.7, (direction, measured)
            assert measured["groupGapMm"] >= 7.3, (direction, measured)
            rows.append(
                {
                    "style": "tab",
                    "scale": 1,
                    "direction": direction,
                    "authorFramePx": 24,
                    **measured,
                }
            )
        if capture:
            save_comparison(context, baseline, dist, capture)
        assert not network, network
    report = {
        "browser": browser,
        "version": env[browser],
        "bundleSha256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "source": SOURCE,
        "cases": rows,
        "externalRequests": network,
    }
    if output is not None:
        write_json(output, report)
    print(
        f"{browser}: {len(rows)} printed heading specimens, including four directions with thick frames"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--browser", default="chromium", choices=("chromium", "webkit"))
    cli.add_argument("--dist", type=Path, default=ROOT / "dist")
    cli.add_argument("--out", type=Path)
    cli.add_argument(
        "--capture", type=Path, help="Save a same-scale, three-style comparison PNG."
    )
    cli.add_argument(
        "--baseline-dist",
        type=Path,
        help="Extracted RC3 dist directory for the comparison.",
    )
    args = cli.parse_args()
    if args.capture and not args.baseline_dist:
        cli.error("--capture requires --baseline-dist")
    run(args.browser, args.dist, args.out, args.baseline_dist, args.capture)
