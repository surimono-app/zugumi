"""Two C4 proofs and four protected cases through the public rendering API.

This narrow positive/negative comparison is not the complete release matrix.
Pass an exact baseline dist and save both engines in different fresh folders.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render
from verify_rc24 import canonical_svg_signature

STOCK = "rgb(67, 141, 213)"
LIGHT = "rgb(194, 222, 247)"
NS = "{http://www.w3.org/2000/svg}"
NIGHT = {"schemaVersion": 1, "id": "night-control", "version": "1.0.0",
         "colors": {"paper": "#121920", "ink": "#eef4fa", "nodeFill": "#263441",
                    "rule": "#a7bccf", "accent": "#8bbbf3", "band": "#293141"}}


def cases():
    nested = (ROOT / "fixtures/paper-cases/c4-nested-boundaries.mmd").read_text()
    monitor = (ROOT / "fixtures/paper-cases/c4-directional-monitoring.mmd").read_text()
    return [
        ("deployment", nested, "sumikei", 2),
        ("monitoring", monitor, "sumikei", 3),
        ("author-same-rgb", nested + '\nUpdateElementStyle(collector, $bgColor="#438dd5")\n', "sumikei", 0),
        ("author-mixed-rgb", nested + '\nUpdateElementStyle(collector, $bgColor="#e6b979")\n', "sumikei", 0),
        ("white", nested, "senmei", 0),
        ("night", nested, NIGHT, 0),
    ]


def color_only(before, after, expected):
    base, current = ET.fromstring(before), ET.fromstring(after)
    expected_nodes, observed_nodes = list(base.iter()), list(current.iter())
    if len(expected_nodes) != len(observed_nodes):
        raise ValueError("Shape inventory changed")
    changed = 0
    parents = {child: parent for parent in current.iter() for child in parent}
    for original, node in zip(expected_nodes, observed_nodes):
        if node.get("fill") != LIGHT or original.get("fill") != STOCK:
            continue
        group = parents.get(node)
        classes = (group.get("class") or "").split() if group is not None else []
        shape = node.tag == NS + "rect" and "c4-container" in classes or node.tag == NS + "path" and "c4-container_db" in classes
        if not shape or "c4-shape" not in classes or "label-container" not in node.get("class", "").split():
            raise ValueError("A nonstock C4 element changed paint")
        node.set("fill", STOCK)
        changed += 1
    if changed != expected:
        raise ValueError(f"Expected {expected} palette-only changes, got {changed}")
    if canonical_svg_signature(before) != canonical_svg_signature(ET.tostring(current, encoding="unicode")):
        raise ValueError("Source text, geometry, font, style, markers, or unrelated paint changed")
    return changed


def verify_controls(raw, case):
    root = ET.fromstring(raw)
    if case == "author-mixed-rgb":
        colors = {node.get("fill") for node in root.iter() if "label-container" in node.get("class", "").split()}
        if not {STOCK, "rgb(230, 185, 121)"} <= colors:
            raise ValueError("Mixed-color control did not actually render one author-colored and one stock node")
    if case in ("white", "night"):
        paper = [node.get("fill") for node in root.iter() if node.get("data-zg-role") == "paper"]
        expected = "rgb(255, 255, 255)" if case == "white" else "rgb(18, 25, 32)"
        if paper != [expected]:
            raise ValueError(f"Custom paper controls did not reproduce the expected appearance: {case}: {paper}")


def snapshot(context, distribution, variant, output, fonts, paper, allow_fallback):
    rows = {}
    for name, source, theme, _expected in cases():
        with clean_consumer(context, dist=distribution) as page:
            errs = []
            page.on("pageerror", lambda error: errs.append(str(error)))
            data = render(page, source, theme=theme, paper=paper, mode="proof",
                          availableFonts=fonts, allowFontFallback=allow_fallback)
            if data.get("ok") is not True or data.get("source") != source or errs:
                raise ValueError(f"{variant}/{name} did not render or preserve source: {data.get('diagnostics')} {errs}")
            svg = data["svg"]
            verify_controls(svg, name)
            page.evaluate("(svg) => { document.body.innerHTML = svg; }", svg)
            page.evaluate("document.fonts.ready")
            page.locator("svg").first.screenshot(path=output / f"{name}-{variant}.png")
            (output / f"{name}-{variant}.svg").write_text(svg)
            rows[name] = data
    return rows


def metadata(before, after):
    for key in ("fits", "diagnostics", "placement", "nativeLayout"):
        if before.get(key) != after.get(key):
            raise ValueError("Physical, candidate or diagnostic metadata changed: " + key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--paper", choices=("A4", "A5"), default="A5")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Keep the targeted comparison outside the source checkout")
    output.mkdir(parents=True)
    with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
        fonts = [environment["fonts"][name]["family"] for name in environment["fonts"]]
        before = snapshot(context, args.previous_dist, "before", output, fonts, args.paper, not args.strict_environment)
        after = snapshot(context, args.dist, "after", output, fonts, args.paper, not args.strict_environment)
        if network:
            raise ValueError(f"Unexpected browser requests: {network}")
    results = {}
    for name, _source, _theme, expected in cases():
        metadata(before[name], after[name])
        changed = color_only(before[name]["svg"], after[name]["svg"], expected)
        with Image.open(output / f"{name}-before.png") as base, Image.open(output / f"{name}-after.png") as current:
            if base.size != current.size:
                raise ValueError("Browser raster dimensions changed")
            same_raster = ImageChops.difference(base.convert("RGB"), current.convert("RGB")).getbbox() is None
            if same_raster != (expected == 0):
                raise ValueError("Unexpected browser raster difference: " + name)
        results[name] = dict(changedStockSurfaces=changed, sameBrowserPixels=same_raster, fits=after[name]["fits"],
                             placement=after[name]["placement"]["after"], diagnostics=after[name]["diagnostics"])
    result = dict(kind="bounded-c4-stock-palette-comparison", browser=environment,
        paper=args.paper, strictEnvironment=args.strict_environment, passed=True, completeReleaseAcceptance=False,
        previousCoreSHA256=sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(),
        currentCoreSHA256=sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
        cases=results)
    (output / "observations.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
