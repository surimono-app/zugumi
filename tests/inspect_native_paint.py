"""Check actual text and legend paint in saved print diagrams under light and dark source colours."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,theme})=>{
 const r=await Zugumi.renderDiagram({source,engine:'print',theme:Zugumi.builtinThemes[theme],paper:Zugumi.paperPreset('A5'),mode:'view',allowOverflow:true,allowFontFallback:true,mermaid});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 const s=document.importNode(new DOMParser().parseFromString(r.svg,'image/svg+xml').documentElement,true);
 document.body.append(s);
 const lum=rgb=>{const c=rgb.match(/[\d.]+/g).slice(0,3).map(Number).map(n=>n/255).map(n=>n<=.04045?n/12.92:((n+.055)/1.055)**2.4);return .2126*c[0]+.7152*c[1]+.0722*c[2]};
 const ratio=(a,b)=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05);
 const fill=el=>getComputedStyle(el).fill;
 try {
  if(s.getAttribute('aria-roledescription')==='pie'){
   const slices=[...s.querySelectorAll('path.pieCircle')];
   const legend=[...s.querySelectorAll('g.legend rect')];
   const labels=[...s.querySelectorAll('text.slice')];
   return {sliceFills:slices.map(fill),swatches:legend.map(fill),swatchStrokes:legend.map(el=>getComputedStyle(el).stroke),ratios:slices.map((el,i)=>ratio(fill(el),fill(labels[i]))),opacity:slices.map(el=>+getComputedStyle(el).opacity)};
  }
  const labels=[];
  for(const node of s.querySelectorAll('.c4-shape')){
   const surface=node.querySelector(':scope > .label-container');
   if(!surface)continue;
   const face=surface.localName==='g'?surface.querySelector('rect,path,polygon,ellipse,circle'):surface;
   const runs=[...node.querySelectorAll('text,tspan')].filter(el=>[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()));
   for(const run of runs) labels.push({text:run.textContent,ink:fill(run),paper:fill(face),contrast:ratio(fill(run),fill(face))});
  }
  return {labels};
 } finally{s.remove()}
}"""


def run(engine, dist, out):
    rows = []
    with (
        browser_session(engine=engine, strict=True) as (ctx, env, net),
        clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
    ):
        docs = [
            ("development-formats", "pr-test-mix"),
            ("architecture-levels", "order-components"),
            ("architecture-levels", "order-containers"),
            ("system-design", "invoice-context"),
        ]
        for theme in ("sumikei", "aizuri", "benigara"):
            for folder, id_ in docs:
                result = page.evaluate(
                    MEASURE,
                    dict(
                        source=(
                            ROOT / "fixtures" / folder / (id_ + ".mmd")
                        ).read_text(),
                        theme=theme,
                    ),
                )
                rows.append({"id": id_, "theme": theme, **result})
        assert not net
    write_json(
        out,
        {
            "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "browser": env,
            "cases": rows,
        },
    )
    for row in rows:
        if "labels" in row:
            assert row["labels"] and all(
                l["contrast"] >= 4.49 for l in row["labels"]
            ), row
        else:
            assert (
                len(set(row["sliceFills"])) == len(row["ratios"]) == 3
                and row["sliceFills"] == row["swatches"]
            ), row
            assert all(v >= 4.49 for v in row["ratios"]) and all(
                v == 1 for v in row["opacity"]
            ), row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", default="chromium", choices=("chromium", "webkit"))
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    run(a.browser, a.dist, a.out)
