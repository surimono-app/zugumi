"""Check long sequence and Gantt labels plus multi-event timeline visibility."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,paper}) => {
 const result=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
   paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!result.ok) throw Error(JSON.stringify(result.diagnostics));
 document.body.innerHTML=result.svg;
 const svg=document.querySelector('svg');
 const text=[...svg.querySelectorAll('text')].map(t=>t.textContent.replace(/\s/gu,'')).join('');
 const actorBoxes=[...svg.querySelectorAll('rect.actor')].length;
 const messageLines=[...svg.querySelectorAll('line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1')].length;
 const sections=[...svg.querySelectorAll('.timeline-node')].filter(n=>!n.closest('.eventWrapper,.taskWrapper')).map(n=>n.getBoundingClientRect());
 let obscuredEvents=0;
 for(const label of svg.querySelectorAll('.eventWrapper text')) {
   const b=label.getBoundingClientRect();
   if(sections.some(s=>Math.min(b.right,s.right)-Math.max(b.left,s.left)>1 && Math.min(b.bottom,s.bottom)-Math.max(b.top,s.top)>1)) obscuredEvents++;
 }
 const tasks=[...svg.querySelectorAll('rect.task')].filter(t=>!t.classList.contains('milestone')).map(t=>({x:+t.getAttribute('x'),w:+t.getAttribute('width')}));
 const origin=Math.min(...tasks.map(t=>t.x)),end=Math.max(...tasks.map(t=>t.x+t.w));
 const dates=tasks.map(t=>({start:(t.x-origin)/(end-origin),end:(t.x+t.w-origin)/(end-origin)}));
 return {fits:result.fits,diagnostics:result.diagnostics,native:result.nativeLayout,dimensions:result.placement.after,text,actorBoxes,messageLines,obscuredEvents,dates,svg:result.svg};
}"""


def run(args):
    manifest = json.loads((ROOT / "fixtures/quality-cases/manifest.json").read_text())["cases"]
    cases = [item for item in manifest if item["type"] in ("sequenceDiagram", "gantt", "timeline")]
    records = {}
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with browser_session(engine=args.browser, strict=False) as (ctx, env, network):
        for version, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for doc in cases:
                    source = (ROOT / "fixtures/quality-cases" / (doc["id"] + ".mmd")).read_text()
                    for paper in ("A4", "A5"):
                        row = page.evaluate(MEASURE, {"source": source, "paper": paper})
                        svg = row.pop("svg")
                        key = doc["id"] + "-" + paper
                        records.setdefault(key, {})[version] = row
                        if version == "after":
                            previous = records[key]["before"]
                            assert row["fits"], (key, row["diagnostics"])
                            assert row["native"]["smallestTextPt"] >= 8 - 0.001, key
                            assert row["native"]["overlappingLabels"] == 0, (key, row["native"])
                            assert row["native"]["outsideLabels"] == 0, key
                            assert row["obscuredEvents"] == 0, (key, row["obscuredEvents"])
                            for label in doc["anchors"]:
                                assert re.sub(r"\s", "", label) in row["text"], (key, label, row["text"])
                            assert row["actorBoxes"] == previous["actorBoxes"], key
                            assert row["messageLines"] == previous["messageLines"], key
                            assert len(row["dates"]) == len(previous["dates"]), key
                            for old, new in zip(previous["dates"], row["dates"]):
                                assert abs(old["start"] - new["start"]) < 0.025, (key, old, new)
                                assert abs(old["end"] - new["end"]) < 0.025, (key, old, new)
                            if paper == "A5" and doc["id"] in ("sequence-long-checkout", "gantt-long-migration", "timeline-three-phase-incident"):
                                (output / f"{key}-{args.browser}.svg").write_text(svg)
                                page.locator("svg").screenshot(path=output / f"{key}-{args.browser}.png")
        assert not network
        data = {"browser": env, "coreSHA256": hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(), "beforeSHA256": hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(), "cases": records, "externalRequests": network}
        write_json(output / f"readability-{args.browser}.json", data)
        print(f"{args.browser}: {len(records)} native readability cases passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13/native")
    run(parser.parse_args())
