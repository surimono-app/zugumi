"""Measure the bounded native candidates with warm equivalent public SDK calls."""
import argparse
import hashlib
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, write_json

CASE_IDS = ("sequence-long-checkout", "sequence-long-note", "gantt-long-migration", "timeline-multiple-events", "er-long-comments", "c4-search-containers", "c4-long-description", "c4-zone-deployment")

MEASURE = r"""async source => {
 const run=()=>Zugumi.renderDiagram({source,engine:'print',mermaid,mode:'view',allowOverflow:true,
   paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP']});
 await run();
 const elapsed=[];let last;
 for(let i=0;i<7;i++) { const start=performance.now();last=await run();elapsed.push(performance.now()-start); }
 if(!last.ok) throw Error(JSON.stringify(last.diagnostics));
 const sorted=[...elapsed].sort((a,b)=>a-b);
 return {elapsedMs:elapsed,medianMs:sorted[3],maxMs:sorted[6],considered:last.nativeLayout.considered,smallestTextPt:last.nativeLayout.smallestTextPt,fits:last.fits};
}"""


def run(args):
    cases = CASE_IDS
    rows = {}
    with browser_session(engine=args.browser, strict=False) as (ctx, env, network):
        for version, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for name in cases:
                    source = (ROOT / "fixtures/quality-cases" / (name + ".mmd")).read_text()
                    row = page.evaluate(MEASURE, source)
                    rows.setdefault(name, {})[version] = row
        assert not network
    write_json(args.output, {"browser": env, "paper": "A5", "marginMm": 15, "mode": "view", "plannedScale": 1, "warmups": 1, "samples": 7,
        "sourceSHA256": {name: hashlib.sha256((ROOT / "fixtures/quality-cases" / (name + ".mmd")).read_bytes()).hexdigest() for name in cases},
        "bundleSHA256": {"before": hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(), "after": hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()}, "cases": rows, "externalRequests": network})
    for name, values in rows.items():
        print(name, f"{values['before']['medianMs']:.1f} -> {values['after']['medianMs']:.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
