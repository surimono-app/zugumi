"""Ensure adjacent release tags remain legible and refer to their original commits."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,paper}) => {
  const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
    paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],paperFit:'auto'});
  if(!r.ok) throw Error(JSON.stringify(r.diagnostics));
  document.body.innerHTML=r.svg;
  const svg=document.querySelector('svg');
  const tags=[...svg.querySelectorAll('polygon.tag-label-bkg')];
  const boxes=tags.map(e=>e.getBoundingClientRect());
  const polygons=tags.map(tag=>[...tag.points].map(p=>{
    const q=new DOMPoint(p.x,p.y).matrixTransform(tag.getScreenCTM());
    return [q.x,q.y];
  }));
  // A rotated tag's axis-aligned bounding rectangle includes empty corners.
  // Project the actual convex tag polygons onto each edge normal instead.
  const intersects=(a,b)=>{
    for(const polygon of [a,b])for(let i=0;i<polygon.length;i++){
      const p=polygon[i],q=polygon[(i+1)%polygon.length];
      const dx=q[0]-p[0],dy=q[1]-p[1],length=Math.hypot(dx,dy);
      if(!length)continue;
      const projection=points=>points.map(point=>(-dy*point[0]+dx*point[1])/length);
      const first=projection(a),second=projection(b);
      if(Math.min(Math.max(...first),Math.max(...second))-Math.max(Math.min(...first),Math.min(...second))<=1)return false;
    }
    return true;
  };
  let overlaps=0,boundingBoxOverlaps=0;
  for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
    const a=boxes[i],b=boxes[j];
    if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)boundingBoxOverlaps++;
    if(intersects(polygons[i],polygons[j]))overlaps++;
  }
  const leaders=[...svg.querySelectorAll('[data-zg-git-leader]')].map(p=>({
    d:p.getAttribute('d'),commit:p.getAttribute('data-zg-git-commit'),
  }));
  return {fits:r.fits,diagnostics:r.diagnostics,overlaps,boundingBoxOverlaps,polygons,leaders,
    text:[...svg.querySelectorAll('text')].map(t=>t.textContent).sort(),
    graph:[...svg.querySelectorAll('.commit-arrows path,.commit-bullets circle,.commit-bullets rect')].map(e=>
      [e.tagName,...['d','cx','cy','r','x','y','width','height'].map(a=>e.getAttribute(a))]),
    native:r.nativeLayout,svg:r.svg};
}"""


def run(args):
    fixture = (ROOT / "fixtures/quality-cases/git-two-release-fixes.mmd").read_text()
    cases = {
        "adjacent-release-tags": fixture,
        "long-release-tags": fixture.replace("release-1", "release-candidate-1").replace("release-2", "release-candidate-2"),
        "japanese-release-tags": fixture.replace("release-1", "先行公開版").replace("release-2", "一般公開版"),
        "separated-tags": 'gitGraph\ncommit id: "base" tag: "v1"\ncommit id: "step"\ncommit id: "last" tag: "v2"',
        "one-tag": 'gitGraph\ncommit id: "base"\ncommit id: "publish" tag: "v1"',
        "vertical-tags": fixture.replace("gitGraph", "gitGraph TB:"),
    }
    records = {}
    with browser_session(engine=args.browser, strict=False) as (ctx, env, network):
        for version, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for name, source in cases.items():
                    for paper in ("A4", "A5"):
                        row = page.evaluate(MEASURE, {"source": source, "paper": paper})
                        svg = row.pop("svg")
                        records.setdefault(f"{name}-{paper}", {})[version] = row
                        if version == "after":
                            original = records[f"{name}-{paper}"]["before"]
                            assert row["graph"] == original["graph"], (name, "commit geometry changed")
                            assert row["text"] == original["text"], (name, "text changed")
                            assert row["overlaps"] == 0, (name, row["overlaps"])
                            assert row["fits"], (name, paper, row["diagnostics"])
                            if name == "vertical-tags":
                                assert row["polygons"] == original["polygons"], (name, "rotated tags changed")
                            if name in ("one-tag", "separated-tags", "vertical-tags"):
                                assert row["leaders"] == [], (name, "unneeded new leaders")
                            else:
                                assert len(row["leaders"]) == 2, (name, row["leaders"])
                            if paper == "A5" and name == "adjacent-release-tags":
                                args.output.mkdir(parents=True, exist_ok=True)
                                (args.output / f"git-release-tags-{args.browser}.svg").write_text(svg)
                                page.locator("svg").screenshot(path=args.output / f"git-release-tags-{args.browser}.png")
        assert not network
        result = {"browser": env[args.browser], "environment": env, "coreSHA256": hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(), "beforeSHA256": hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(), "overlapMetric": "transformed convex polygons, separating-axis test, 1px tolerance", "cases": records, "externalRequests": network}
        write_json(args.output / f"git-release-tags-{args.browser}.json", result)
        print(f"{args.browser}: {len(records)} cases passed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13/flow")
    run(parser.parse_args())
