"""C4 print candidates keep every label and relation while fitting small paper."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,paper}) => {
  const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
    paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],paperFit:'auto'});
  if(!r.ok) return {ok:false,diagnostics:r.diagnostics,originalSource:r.source===source};
  document.body.innerHTML=r.svg;
  const svg=document.querySelector('svg');
  const texts=[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs'));
  const matrix=svg.getScreenCTM().inverse(), v=svg.viewBox.baseVal;
  const outside=texts.filter(t=>{const b=t.getBBox(),m=matrix.multiply(t.getScreenCTM());
    return [[b.x,b.y],[b.x+b.width,b.y+b.height]].some(([x,y])=>{
      const p=new DOMPoint(x,y).matrixTransform(m);
      return p.x<v.x-.5||p.y<v.y-.5||p.x>v.x+v.width+.5||p.y>v.y+v.height+.5;
    });}).length;
  return {ok:true,fits:r.fits,diagnostics:r.diagnostics,
    text:texts.map(t=>t.textContent.replace(/\s+/g,'')).sort(),
    markers:[...svg.querySelectorAll('marker path')].map(p=>p.getAttribute('d')).sort(),
    connections:svg.querySelectorAll('line[marker-start],line[marker-end],path[marker-start],path[marker-end]').length,
    shapes:svg.querySelectorAll('.c4-shape').length,outside,
    widthMm:r.placement.after.widthPt*25.4/72,heightMm:r.placement.after.heightPt*25.4/72,
    originalSource:r.source===source,native:r.nativeLayout,svg:r.svg};
}"""


def run(args):
    names = ["c4-calendar-context", "c4-search-containers", "c4-validation-components",
             "c4-zone-deployment", "c4-long-description"]
    cases = {name: (ROOT / f"fixtures/quality-cases/{name}.mmd").read_text() for name in names}
    for path in sorted((ROOT / "fixtures/development-formats").glob("*.mmd")):
        if path.read_text().startswith("C4"):
            cases[path.stem] = path.read_text()
    records = {}
    failures = []
    source_diagnostics = []
    args.output.mkdir(parents=True, exist_ok=True)
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for version, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for name, source in cases.items():
                    for paper in ("A4", "A5"):
                        key = f"{name}-{paper}"
                        row = page.evaluate(MEASURE, {"source": source, "paper": paper})
                        svg = row.pop("svg", None)
                        records.setdefault(key, {})[version] = row
                        if version == "after":
                            original = records[key]["before"]
                            for condition, message in [
                                (row.get("ok"), "render"),
                                (row.get("originalSource"), "source"),
                                (row.get("text") == original.get("text"), "all labels"),
                                (row.get("markers") == original.get("markers"), "marker forms"),
                                (row.get("connections") == original.get("connections"), "relation count"),
                                (row.get("shapes") == original.get("shapes"), "shape count"),
                                (row.get("outside") == 0, "outside text"),
                                (row.get("fits"), "paper fit"),
                                (row.get("native", {}).get("overlappingLabels") == 0, "label overlap"),
                                (row.get("native", {}).get("smallestTextPt", 0) >= 8 - .001, "minimum font"),
                            ]:
                                if not condition:
                                    failures.append(f"{key}: {message}")
                            if svg and paper == "A5" and name in names:
                                (args.output / f"{name}-{args.browser}.svg").write_text(svg)
                                page.locator("svg").screenshot(path=args.output / f"{name}-{args.browser}.png")
                for source in [
                    'C4Dynamic\nContainer(a,"A")\nContainer(b,"B")\nRel(a,b,"request")\nRel(a,b,"retry")',
                    'C4Dynamic\nContainer(a,"A")\nContainer(b,"B")\nRelIndex(1,a,b,"request")\nRelIndex(2,a,b,"retry")',
                    'C4Context\nSystem(注文,"A")\nSystem(在庫,"B")\nRel(注文,在庫,"request")\nRel(注文,在庫,"retry")',
                    'C4Context\nSystem(a,"A")\nSystem(b,"B")\nRel(a,b,"request")\nRel("a","b","retry")',
                    'C4Context\nSystem(a,"A")\nSystem(b,"B")\nRel(a,b,"request")\nRel(\n%% ids\na,b,"retry")',
                ]:
                    row = page.evaluate(MEASURE, {"source": source, "paper": "A5"})
                    if version == "after":
                        assert not row["ok"] and row["diagnostics"][0]["code"] == "c4-repeated-relation"
                        assert row["originalSource"]
                        source_diagnostics.append({"source": source, "sourceSHA256": hashlib.sha256(source.encode()).hexdigest(), **row})
        assert not network
        record = {"environment": env, "coreSHA256": hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
                  "beforeSHA256": hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(),
                  "cases": records, "sourceDiagnostics": source_diagnostics, "failures": failures, "externalRequests": network}
        write_json(args.output / f"c4-paper-{args.browser}.json", record)
        print(f"{args.browser}: {len(records)} C4 outputs; failures={failures}")
        assert not failures, failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13/c4")
    run(parser.parse_args())
