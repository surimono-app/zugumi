"""Reopen distributed SVG files as documents and images with an isolated host."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image, ImageChops
from browser_env import bundle_hashes, ROOT, browser_session, write_json

DOM_INFO = """() => {
 const svg=document.documentElement;
 const labels=[...svg.querySelectorAll('text[data-zg-role]')];
 const ids=[...svg.querySelectorAll('[id]')].map(x=>x.id);
 const markers=[...svg.querySelectorAll('[marker-start],[marker-end]')].flatMap(e=>
  ['marker-start','marker-end'].map(a=>e.getAttribute(a)).filter(v=>v&&v!=='none'));
 const closure=markers.every(v=>v.startsWith('url(#')&&v.endsWith(')')&&document.getElementById(v.slice(5,-1)));
 return {root:svg.localName,width:svg.width.baseVal.value,height:svg.height.baseVal.value,
  idCount:ids.length,idsUnique:new Set(ids).size===ids.length,markerCount:markers.length,
  markerClosure:closure,labels:labels.map(x=>x.textContent).join(''),fontFamilies:[...new Set(labels.map(e=>getComputedStyle(e).fontFamily))]};
}"""


def audit(evidence, browser, strict):
    catalog = json.loads((evidence / "specimens.json").read_text())
    items = catalog["figures"]
    rows = []
    with (
        browser_session(strict=strict, engine=browser) as (ctx, meta, network),
        tempfile.TemporaryDirectory(prefix="zugumi-only-svg-") as tmp,
    ):
        temp = Path(tmp)
        # Only the generated SVG is visible to this HTML page. Host styles that
        # target text and paths must not affect an SVG viewed as a separate image.
        (
            temp / "image.html"
        ).write_text("""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src 'self' file:;style-src 'unsafe-inline'">
<style>*{margin:0}body{background:white}svg path,svg text{fill:magenta!important;stroke:magenta!important}img{display:block}</style>
<img src="alone.svg" alt="自然観察通信の編集工程">""")
        p = ctx.new_page()
        for item in items:
            source = evidence / "specimens" / (item["key"] + ".svg")
            single = temp / "alone.svg"
            shutil.copyfile(source, single)
            # Unique query strings avoid an old copy with the same basename.
            ident = hashlib.sha256(source.read_bytes()).hexdigest()
            p.goto(single.as_uri() + "?" + ident)
            p.evaluate("document.fonts.ready")
            view = p.evaluate(DOM_INFO)
            assert (
                view["root"] == "svg" and view["idsUnique"] and view["markerClosure"]
            ), (item["key"], view)
            assert (
                view["markerCount"] >= 14 and "配布部数を記録する" in view["labels"]
            ), (item["key"], view)
            for name in ["width", "height"]:
                expected = item["afterPt"][name + "Pt"] * 96 / 72
                assert abs(view[name] - expected) < 0.02, (name, expected, view[name])
            if item["key"].startswith("print-"):
                # Both screenshots are unscaled browser pixels. Restrict the
                # comparison to the diagram itself, outside the page background.
                screen1 = temp / "document.png"
                screen2 = temp / "referenced.png"
                p.locator("svg").screenshot(path=screen1, animations="disabled")
                p.goto((temp / "image.html").as_uri() + "?" + ident)
                p.locator("img").evaluate(
                    "(img,id)=>{img.src='alone.svg?'+id;return img.decode()}", ident
                )
                p.locator("img").screenshot(path=screen2, animations="disabled")
                with Image.open(screen1) as a, Image.open(screen2) as b:
                    # Some engines round the replaced <img> to an integral px.
                    # Record both natural sizes; raster differences are reported
                    # independently of the SVG semantic and marker checks.
                    bbox = (0, 0, min(a.width, b.width), min(a.height, b.height))
                    rgb_a = a.convert("RGB").crop(bbox)
                    rgb_b = b.convert("RGB").crop(bbox)
                    diff = ImageChops.difference(rgb_a, rgb_b)
                    histogram = diff.convert("L").histogram()
                    view["rasterComparison"] = {
                        "documentPx": a.size,
                        "imagePx": b.size,
                        "commonPx": bbox[2:],
                        "meanAbsoluteLumaDifference": round(
                            sum(i * n for i, n in enumerate(histogram))
                            / (bbox[2] * bbox[3]),
                            4,
                        ),
                        "differingPixels": sum(histogram[1:]),
                    }
                    assert sum(histogram[96:]) < bbox[2] * bbox[3] * 0.08, (
                        item["key"],
                        view["rasterComparison"],
                    )
            view.pop("labels")
            rows.append({"key": item["key"], "svgSHA256": ident, **view})
        assert not network, network
    write_json(
        evidence / f"{browser}-standalone.json",
        {
            "bundleSHA256": bundle_hashes(),
            "environment": meta,
            "networkRequests": network,
            "files": rows,
            "rasterScope": "Eight print specimens reopened at natural resolution, comparing standalone SVG document with the same file in an HTML img element.",
        },
    )
    print(f"{len(rows)} standalone SVGs reopened with local resources only.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    p.add_argument("--strict-environment", action="store_true")
    args = p.parse_args()
    audit(args.evidence, args.browser, args.strict_environment)
