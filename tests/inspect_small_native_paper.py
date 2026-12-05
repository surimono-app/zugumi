"""Fit compact class and journey diagrams within A5 while preserving their text and markers."""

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
  const markerShape=value=>{
    const id=value?.match(/#([^)]*)/u)?.[1];
    return id ? [...svg.querySelectorAll(`#${CSS.escape(id)} path`)].map(path=>path.getAttribute('d')) : [];
  };
  return {fits:r.fits,diagnostics:r.diagnostics,
    text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>t.textContent.replace(/\s+/g,'')).sort(),
    markers:[...svg.querySelectorAll('marker path')].map(p=>p.getAttribute('d')).sort(),
    connections:svg.querySelectorAll('path[marker-start],path[marker-end]').length,
    relations:[...svg.querySelectorAll('path[data-edge][data-id]')].map(path=>[
      path.getAttribute('data-id'),path.getAttribute('class'),
      markerShape(path.getAttribute('marker-start')),markerShape(path.getAttribute('marker-end'))
    ]).sort((a,b)=>a[0].localeCompare(b[0])),
    isolatedTaskGlyphs:[...svg.querySelectorAll('text.task > tspan')].filter(t=>Array.from(t.textContent.trim()).length===1).length,
    widthMm:r.placement.after.widthPt*25.4/72,heightMm:r.placement.after.heightPt*25.4/72,
    originalSource:r.source===source,native:r.nativeLayout,svg:r.svg};
}"""


def run(args):
    cases = {
        "class-version-history": ROOT / "fixtures/quality-cases/class-version-history.mmd",
        "journey-oncall-handoff": ROOT / "fixtures/quality-cases/journey-oncall-handoff.mmd",
        "aggregate-order": ROOT / "fixtures/system-design/aggregate-order.mmd",
        "review-journey": ROOT / "fixtures/development-formats/review-journey.mmd",
    }
    records = {}
    args.output.mkdir(parents=True, exist_ok=True)
    with browser_session(engine=args.browser, strict=False) as (ctx, env, network):
        for version, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for name, path in cases.items():
                    for paper in ("A4", "A5"):
                        row = page.evaluate(MEASURE, {"source": path.read_text(), "paper": paper})
                        svg = row.pop("svg")
                        records.setdefault(f"{name}-{paper}", {})[version] = row
                        if version == "after":
                            original = records[f"{name}-{paper}"]["before"]
                            assert row["originalSource"]
                            assert row["text"] == original["text"], (name, "text")
                            assert row["markers"] == original["markers"], (name, "markers")
                            assert row["connections"] == original["connections"], (name, "connections")
                            assert row["relations"] == original["relations"], (name, "relations")
                            assert row["fits"], (name, paper, row["diagnostics"])
                            assert row["native"]["overlappingLabels"] == 0, (name, row["native"])
                            assert row["native"]["smallestTextPt"] >= original["native"]["smallestTextPt"] - .001
                            if name == "journey-oncall-handoff":
                                assert row["isolatedTaskGlyphs"] == 0
                            if paper == "A5" and name in ("class-version-history", "journey-oncall-handoff"):
                                (args.output / f"{name}-{args.browser}.svg").write_text(svg)
                                page.locator("svg").screenshot(path=args.output / f"{name}-{args.browser}.png")
        assert not network
        write_json(args.output / f"small-native-paper-{args.browser}.json", {"browser": env[args.browser], "environment": env, "coreSHA256": hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(), "beforeSHA256": hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(), "cases": records, "externalRequests": network})
        print(f"{args.browser}: {len(records)} small-paper cases passed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13/flow")
    run(parser.parse_args())
