"""Locate the native/subset difference in an upstream Mermaid node and its printed width."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from contextlib import nullcontext
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.ttLib import TTFont
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    open_page,
    settled,
    write_json,
)

OBSERVE = """() => {
  window.zgGeometry={labels:[], raw:[]};
  const measure=SVGGraphicsElement.prototype.getBBox;
  SVGGraphicsElement.prototype.getBBox=function(...args) {
    const b=measure.apply(this,args);
    if (this.tagName==='text' && this.textContent==='季節の比較記事を探す' && this.isConnected)
      zgGeometry.labels.push({width:b.width,height:b.height, font:getComputedStyle(this).font});
    return b;
  };
  const official=mermaid.render.bind(mermaid);
  mermaid.render=async(...args)=>{ const out=await official(...args); zgGeometry.raw.push(out.svg); return out; };
  document.querySelector('#mode').dispatchEvent(new Event('change',{bubbles:true}));
}"""

MEASURE = """family=>{
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.style.cssText='position:fixed;top:0;left:0;overflow:visible';
  document.body.append(svg);
  const ctx=document.createElement('canvas').getContext('2d');
  const values={};
  for (const txt of ['探','季節の比較記事を探']) {
    const elem=document.createElementNS(ns,'text');
    elem.setAttribute('font-family', family);elem.setAttribute('font-size','13.3334px');
    elem.textContent=txt;svg.append(elem);
    ctx.font='13.3334px '+JSON.stringify(family);
    const measure=ctx.measureText(txt);
    values[txt]={svgWidth:elem.getBBox().width, advance:measure.width, inkRight:measure.actualBoundingBoxRight};
  }
  svg.remove();return values;
}"""


def one_case(project, no_fonts, plain_face):
    with (
        tempfile.TemporaryDirectory() as folder,
        without_japanese_fonts(Path(folder)) if no_fonts else nullcontext(),
        browser_session() as (ctx, metadata, network),
    ):
        page = ctx.new_page()
        open_page(
            page,
            project,
            "manuscript=field-notes&theme=senmei&engine=mermaid&mode=view",
        )
        page.evaluate(OBSERVE)
        settled(page)
        measurements = page.evaluate("() => zgGeometry")
        assert len(measurements["raw"]) == 2 and measurements["labels"]
        root = ET.fromstring(measurements["raw"][-1])
        ns = "{http://www.w3.org/2000/svg}"
        nodes = [g for g in root.iter(ns + "g") if "node" in g.get("class", "").split()]
        target = next(
            g for g in nodes if "".join(g.itertext()) == "季節の比較記事を探す"
        )
        lines = [
            "".join(t.itertext())
            for t in target.iter(ns + "tspan")
            if "row" in t.get("class", "").split()
        ]
        rect = target.find(ns + "rect")
        assert rect is not None and lines == ["季節の比較記事を探", "す"]
        vb = [float(v) for v in root.get("viewBox").split()]
        svg = page.locator('[data-size="A5"] .drawing svg')
        final = [float(v) for v in svg.get_attribute("viewBox").split()]
        assert vb == final and not network
        source = page.evaluate(MEASURE, "Noto Sans CJK JP")
        variants = {}
        if not no_fonts:
            # A fixed original Japanese face and the actual shipped subset are also
            # loaded as web faces in the SAME browser/Fontconfig environment.
            page.evaluate(
                """() => {const i=document.createElement('input');i.id='zugumi-probe-font';i.type='file';document.body.append(i);}"""
            )
            page.locator("#zugumi-probe-font").set_input_files(str(plain_face))
            page.evaluate("""async ()=>{
              const src=document.querySelector('#zugumi-probe-font');
              const subset=ZugumiPreviewFontData.faces.find(f=>f.family==='Noto Sans CJK JP');
              for (const [name,bytes] of [
                ['ZugumiFullRegular', await src.files[0].arrayBuffer()],
                ['ZugumiSubsetRegular',Uint8Array.from(atob(subset.woff),c=>c.charCodeAt(0))]
              ]) document.fonts.add(await new FontFace(name,bytes).load());
              src.remove();
            }""")
            for name in ("ZugumiFullRegular", "ZugumiSubsetRegular"):
                variants[name] = page.evaluate(MEASURE, name)
        return {
            "browser": metadata["chromium"],
            "localSystemJapaneseFonts": not no_fonts,
            "fontFamily": "Noto Sans CJK JP",
            "fontSizePx": 13.3334,
            "wrappedLines": lines,
            "upstreamTextBBox": measurements["labels"][0],
            "upstreamNodeWidthPx": float(rect.get("width")),
            "upstreamViewBox": vb,
            "finalViewBox": final,
            "placedWidthPt": float(svg.get_attribute("width").removesuffix("pt")),
            "text": source,
            "webFaceControlsWithSystemFontsInstalled": variants,
            "externalRequests": network,
        }


def inspect(project):
    family = "Noto Sans CJK JP"
    path = Path(
        subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
    )
    with tempfile.TemporaryDirectory() as tmp:
        plain = Path(tmp) / "full-japanese.otf"
        with TTFont(path, fontNumber=0, recalcTimestamp=False) as face:
            face.save(plain)
        installed = one_case(project, False, plain)
        portable = one_case(project, True, plain)
    assert installed["text"]["探"]["advance"] == portable["text"]["探"]["advance"]
    delta = portable["placedWidthPt"] - installed["placedWidthPt"]
    # Preserve the observed dimensions. The tolerance here covers SVG's numeric
    # serialization when converting CSS px into pt, not the environment difference.
    assert (
        abs(
            delta
            - (portable["upstreamViewBox"][2] - installed["upstreamViewBox"][2]) * 0.75
        )
        < 1e-6
    )
    return {
        "case": "field-notes / Mermaid 12.2.0 / senmei / A5",
        "nativeCollectionSHA256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "installed": installed,
        "bundled": portable,
        "deltaPt": delta,
        "deltaMm": delta * 25.4 / 72,
        "bundleSHA256": bundle_hashes(project),
        "comparisonSHA256": comparison_hashes(project),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.project.resolve())
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
