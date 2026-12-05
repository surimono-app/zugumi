"""Locate real SVG marker ink and compare it against the host's A5 page cuts."""

import argparse
import base64
import json
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from host_roundtrip_driver import UPSTREAM, chain, one_case, read_upstream
from inspect_host_font_names import FAMILY, REGISTER, host_theme
from inspect_mobile_font_choices import bundled_face
from inspect_portable_preview import without_japanese_fonts

# Rasterize the complete saved diagram with and without its marker paint.
# SVG path bounds and the new page-break guards are deliberately not used.
MARKER_INK = r"""async source => {
  const drawing = new DOMParser().parseFromString(source, "image/svg+xml").documentElement;
  const box = drawing.viewBox.baseVal;
  const width = Math.ceil(box.width * 2), height = Math.ceil(box.height * 2);
  drawing.setAttribute("width", width);
  drawing.setAttribute("height", height);
  drawing.setAttribute("preserveAspectRatio","none");
  const cuts = Array.from(document.querySelectorAll(".mermaid-block > svg")).slice(1)
    .map(s => s.viewBox.baseVal.y);
  async function pixels() {
    const svg = new XMLSerializer().serializeToString(drawing);
    const url = URL.createObjectURL(new Blob([svg], {type:"image/svg+xml"}));
    try {
      const picture = new Image();
      picture.src = url;
      await picture.decode();
      const canvas = document.createElement("canvas");
      canvas.width = width; canvas.height = height;
      const context = canvas.getContext("2d", {willReadFrequently:true});
      context.fillStyle = "white";
      context.fillRect(0,0,width,height);
      context.drawImage(picture,0,0,width,height);
      return context.getImageData(0,0,width,height).data;
    } finally { URL.revokeObjectURL(url); }
  }
  const original = await pixels();
  const endpoints = [...drawing.querySelectorAll('[data-zg-rule="edge"]')];
  let arrows = 0;
  for (const path of endpoints) for (const attr of ["marker-start","marker-end"])
    if (path.getAttribute(attr)?.startsWith("url(")) { path.setAttribute(attr,"none"); arrows++; }
  const erased = await pixels();
  const bands = [];
  const toSVG = row => box.y + row * box.height / height;
  let start;
  for (let y=0; y<=height; y++) {
    let difference = false;
    for (let x=0;y<height && x<width;x++) {
      const offset = 4*(y*width+x);
      if (Math.abs(original[offset] - erased[offset]) > 24) { difference = true; break; }
    }
    if (difference && start === undefined) start=y;
    if (!difference && start !== undefined) {
      bands.push([toSVG(start),toSVG(y)]);
      start=undefined;
    }
  }
  const crossed = cuts.flatMap((y, i) => bands.filter(([a,b]) => a+0.25 < y && y < b-0.25)
    .map(ink => ({afterPage:i+1, y, ink})));
  return {arrows, visibleInkBands:bands.length, cuts, crossed};
}"""


def run_version(ctx, dist, encoded):
    cases = {}
    scripts = read_upstream()
    with clean_consumer(ctx, dist=dist) as page:
        page.emulate_media(media="print")
        page.add_style_tag(content=(UPSTREAM / "common.css").read_text() + (UPSTREAM / "paper.css").read_text())
        page.evaluate((dist / "surimono-bridge.js").read_text())
        page.evaluate(REGISTER, [FAMILY, encoded])
        for engine, mixed in (("print", False), ("mermaid", False), ("beautiful", False), ("print", True)):
            source = chain(48)
            if mixed:
                records = source.splitlines()
                for i in range(1, len(records)):
                    records[i] = records[i].replace("-->", ("o--o", "x--x", "<-->")[i % 3])
                source = "\n".join(records)
            key = "mixed-terminals" if mixed else engine

            def inspect(page, svg, paper, case, labels):
                assert "data-zugumi-marker-guard" not in svg
                cases[key] = page.evaluate(MARKER_INK, svg)

            report = one_case(
                page, scripts, key, source, engine=engine, theme=host_theme(FAMILY),
                request={"additionalFonts": [FAMILY]}, expect="split", visual=inspect,
            )
            row = cases[key]
            assert row["arrows"] == (94 if mixed else 47), (key, row)
            assert row["visibleInkBands"] >= row["arrows"], (key, row)
            row["pages"] = report["strips"]
            row["labels"] = sum(report["labelsPerStrip"])
            assert row["labels"] == 95 and report["scaleAfterFit"] == 1, (key, report)
        page.evaluate("hostFace.dispose()")
    return {
        "bridgeSHA256": sha256((dist / "surimono-bridge.js").read_bytes()).hexdigest(),
        "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "cases": cases,
    }


def check(engine, previous, dist):
    with tempfile.TemporaryDirectory(prefix="zugumi-page-marker-") as tmp:
        with without_japanese_fonts(Path(tmp)), browser_session(engine=engine) as (ctx, env, network):
            data = base64.b64encode(bundled_face(ROOT)).decode()
            before = run_version(ctx, previous, data)
            after = run_version(ctx, dist, data)
            assert before["cases"]["print"]["crossed"], before
            assert all(not r["crossed"] for r in after["cases"].values()), after
            assert not network
    return {"browser": engine, "version": env[engine], "before": before, "after": after}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check(args.browser, args.previous.resolve(), args.dist.resolve())
    write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
