"""Render the same manuscript with both upstream engines before and after the print layout change."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from corpus import CASES, EXTERNAL, THEMES, verify_svg
from review_print_geometry import EVIDENCE, RC3_ZIP_SHA256, baseline_dist, digest


def image(sheet, svg, width, height):
    sheet.set_content(
        '<!doctype html><html lang="ja"><meta charset="utf-8"><style>'
        "*{margin:0}#paper{background:white;display:flex;justify-content:center;align-items:flex-start}"
        'svg{display:block;flex:none}</style><div id="paper"></div>'
    )
    sheet.evaluate(
        """([svg,w,h])=>{
           const paper=document.getElementById('paper');
           paper.style.width=w+'mm';paper.style.height=h+'mm';
           const node=new DOMParser().parseFromString(svg,'image/svg+xml').documentElement;
           const drawing=document.importNode(node,true);
           paper.append(drawing);
           const p=paper.getBoundingClientRect(),s=drawing.getBoundingClientRect();
           const fit=Math.min(1,p.width/s.width,p.height/s.height);
           drawing.style.transform='scale('+fit+')';
           drawing.style.transformOrigin='center top';
        }""",
        [svg, width, height],
    )
    sheet.evaluate("document.fonts.ready")
    return Image.open(BytesIO(sheet.locator("#paper").screenshot())).convert("RGB")


def compare(archive, browser, *, expected_sha=RC3_ZIP_SHA256):
    rows = []
    with (
        TemporaryDirectory() as tmp,
        browser_session(
            engine=browser, strict=True, viewport={"width": 1024, "height": 1250}
        ) as (ctx, env, network),
        ExitStack() as session,
    ):
        base = Path(tmp)
        baseline_dist(archive, base, expected_sha)
        clients = [
            session.enter_context(clean_consumer(ctx, dist=path))
            for path in (base, ROOT / "dist")
        ]
        sheet = ctx.new_page()
        for engine in ("mermaid", "beautiful"):
            for theme in THEMES:
                for size, width, height in (("A4", 180, 267), ("A5", 118, 180)):
                    rendered = [
                        render(
                            p,
                            engine=engine,
                            theme=EXTERNAL if theme == "shiokaze" else theme,
                            paper=size,
                            mode="view",
                            allowOverflow=True,
                        )
                        for p in clients
                    ]
                    for r in rendered:
                        assert r["ok"] and r["engine"] == engine, (engine, theme, size)
                        verify_svg(r, CASES["field-notes"])
                    for key in (
                        "source",
                        "paper",
                        "theme",
                        "placement",
                        "viewBox",
                        "diagnostics",
                        "fits",
                    ):
                        assert rendered[0][key] == rendered[1][key], (
                            engine,
                            theme,
                            size,
                            key,
                        )
                    before, after = [
                        image(sheet, r["svg"], width, height) for r in rendered
                    ]
                    assert before.size == after.size
                    bounds = ImageChops.difference(before, after).getbbox()
                    assert bounds is None, (engine, theme, size, bounds)
                    rows.append(
                        dict(
                            engine=engine,
                            theme=theme,
                            paper=size,
                            rasterSize=after.size,
                            rgbSHA256=sha256(after.tobytes()).hexdigest(),
                            differentPixels=0,
                        )
                    )
        assert not network
    return dict(
        browser=browser,
        environment=env,
        coreSHA256=digest(ROOT / "dist/zugumi.js"),
        previousArchiveSHA256=expected_sha,
        externalRequests=network,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    write_json(
        args.report or EVIDENCE / f"upstream-pixels-{args.browser}.json",
        compare(args.previous, args.browser),
    )
