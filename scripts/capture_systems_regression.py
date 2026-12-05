"""Capture the folded-line tradeoff in the fixed corpus from both release bundles."""

import argparse
import base64
import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer
from check_crossing_changes import intersect
from generate_route_manuscripts import cases

ID = "nested-exit-BT-03"
STYLE = """
*{box-sizing:border-box}body{margin:0;color:#20392e;background:#f3f3ed;font:16px/1.5 'Noto Sans CJK JP',sans-serif}
main{width:985px;padding:24px 28px 19px}h1,h2,p{margin:0}h1{font-family:'Noto Serif CJK JP';font-size:30px}
p{margin:4px 0 12px;color:#3d5749}.pair{display:grid;grid-template-columns:1fr 1fr;gap:17px}
article{display:flex;flex-direction:column;align-items:center;background:white;border:1px solid #bdcac0;border-top:3px solid #365b45;padding:8px 12px 15px}
h2,article p{align-self:stretch}h2{font-size:19px}article p{font-size:15px;border-bottom:1px solid #d6ddd4;margin:3px 0 14px;padding-bottom:6px}
small{display:block;margin-top:10px;color:#4d5f52}
"""


def capture(previous):
    receipt = json.loads((ROOT / "evidence/rc10/generated-chromium.json").read_text())
    row = next(r for r in receipt["rows"] if r["id"] == ID)
    case = next(c for c in cases() if c.key == ID)
    spec = {
        **asdict(case),
        "paperFold": "auto",
        "paperFoldStyle": "auto",
        "inspectOutput": True,
    }
    code = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    panels = []
    with browser_session(
        engine="chromium", viewport={"width": 1000, "height": 1100}
    ) as (ctx, _, requests):
        for title, key, dist, checksum in (
            ("RC9", "before", previous, receipt["previous"]["coreSHA256"]),
            ("RC10", "after", ROOT / "dist", receipt["coreSHA256"]),
        ):
            assert sha256((dist / "zugumi.js").read_bytes()).hexdigest() == checksum
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                data = page.evaluate(code, spec)
            assert data["ok"] and not data["issues"]
            svg = data["svg"]
            corners = intersect(svg)
            metrics = row[key]
            assert (
                len(corners) == metrics["crossings"] == data["crossings"]
                and metrics["bends"] == data["bends"]
            )
            # Overlay a fine ring at the measured point, preserving both paths underneath.
            if corners:
                marks = "".join(
                    f'<circle cx="{p["point"][0]}" cy="{p["point"][1]}" r="9" fill="none" stroke="#b34a32" stroke-width="1.6"/>'
                    for p in corners
                )
                svg = svg.replace("</svg>", marks + "</svg>")
            view = [float(k) for k in ET.fromstring(svg).get("viewBox").split()]
            encoded = base64.b64encode(svg.encode()).decode()
            panels.append(
                f'<article><h2>{title}</h2><p>交差 {len(corners)}か所　曲がり {metrics["bends"]}回　幅 {metrics["widthMm"]:.1f} mm</p><img alt="入れ子の外枠を出る経路" width="{view[2] * 1.12:.2f}" height="{view[3] * 1.12:.2f}" src="data:image/svg+xml;base64,{encoded}"></article>'
            )
        page = ctx.new_page()
        page.set_content(
            f'<!doctype html><html lang="ja"><meta charset="utf-8"><style>{STYLE}</style><main><h1>外枠を抜ける線の交差</h1><p>下から上に進む6工程を同じ倍率で比較。赤い丸は書き出したSVGで測った交差点です。</p><div class="pair">{"".join(panels)}</div><small>原稿 {ID}　／　Chromium・自動折り返し</small></main></html>'
        )
        page.evaluate("document.fonts.ready")
        for image in page.locator("img").all():
            image.evaluate("e=>e.decode()")
        page.locator("main").screenshot(
            path=str(ROOT / "evidence/rc10/systems/screens/routing-comparison.png")
        )
        assert not requests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True)
    capture(parser.parse_args().previous_dist)
