"""Check long sequence and Gantt labels plus multi-event timeline visibility."""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,paper,checkMilestones=false,shiftMilestone=0}) => {
 const result=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
   paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!result.ok) throw Error(JSON.stringify(result.diagnostics));
 document.body.innerHTML=result.svg;
 if(checkMilestones) await document.fonts.ready;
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
 const gantt=svg.getAttribute('aria-roledescription')==='gantt';
 const milestones=[];
 const dateTicks=[];
 if(checkMilestones){
   if(!gantt || !tasks.length || !(end>origin)) throw Error('Missing native Gantt timeline');
   const marks=[...svg.querySelectorAll('rect.task.milestone')];
   if(shiftMilestone){
     if(marks.length!==1) throw Error('Expected exactly one real milestone for the negative');
     const carrier=document.createElementNS(svg.namespaceURI,'g');
     carrier.setAttribute('transform','translate('+shiftMilestone+' 0)');
     marks[0].replaceWith(carrier);
     carrier.append(marks[0]);
   }
   // Use the painted center, including Mermaid's rotation and transform origin.
   const root=svg.getScreenCTM().inverse();
   const point=(el,x,y)=>new DOMPoint(x,y).matrixTransform(el.getScreenCTM()).matrixTransform(root);
   for(const mark of marks){
     const b=mark.getBBox(), center=point(mark,b.x+b.width/2,b.y+b.height/2);
     milestones.push({x:center.x,y:center.y,position:(center.x-origin)/(end-origin)});
   }
   for(const tick of svg.querySelectorAll('.grid .tick')){
     const title=tick.querySelector('text'), guide=tick.querySelector(':scope > line');
     if(title&&guide)dateTicks.push({date:title.textContent.trim(),x:point(guide,0,0).x});
   }
 }
 const dateProof=checkMilestones?{
   sourcePreserved:result.source===source,milestones,dateTicks,
   labelLayout:[...svg.querySelectorAll('text')].map(t=>{
     const measured=t.getBoundingClientRect();
     return [t.textContent,measured.x,measured.y,measured.width,measured.height];
   })
 }:{};
 return {fits:result.fits,diagnostics:result.diagnostics,native:result.nativeLayout,dimensions:result.placement.after,text,actorBoxes,messageLines,obscuredEvents,dates, ...dateProof,svg:result.svg};
}"""


# Existing fixture's last task ends 04/14; its after-checked milestone is on
# that date. Link it to the actual rendered calendar tick, not a label box or
# bar identity. The long migration is an existing no-milestone control.
GANTT_MILESTONE_DATES = {"gantt-parallel-migration": ["04/14"], "gantt-long-migration": []}
VENDORED_MERMAID_SHA256 = "a8a6a6f805b074a8261a2825c86f99c8054acb3b35f50bb7e24a4f9f2c3c3b9f"


def compare_gantt_dates(before, after, key, milestone_dates=None):
    assert len(after["dates"]) == len(before["dates"]), key
    for old, new in zip(before["dates"], after["dates"], strict=True):
        assert abs(old["start"] - new["start"]) < 0.025, (key, old, new)
        assert abs(old["end"] - new["end"]) < 0.025, (key, old, new)
    if milestone_dates is None:
        return  # Historical RC readers do not supply a fixed calendar oracle.
    assert [tick["date"] for tick in before["dateTicks"]] == [tick["date"] for tick in after["dateTicks"]], (key, "calendar tick order")
    for row in (before, after):
        assert len(row["milestones"]) == len(milestone_dates), (key, "milestone count")
        for mark, date in zip(row["milestones"], milestone_dates, strict=True):
            ticks = [tick["x"] for tick in row["dateTicks"] if tick["date"] == date]
            assert len(ticks) == 1 and math.isfinite(mark["x"]), (key, "milestone calendar anchor", date, ticks)
            # D3's stock tick places a 1 px guide on its half-pixel center.
            assert abs(mark["x"] - ticks[0]) <= 0.51, (key, "milestone calendar anchor", date, mark["x"], ticks[0])
    for old, new in zip(before["milestones"], after["milestones"], strict=True):
        assert abs(old["position"] - new["position"]) < 0.025, (key, "milestone proportional date", old, new)


def run_gantt_milestones(args):
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    vendor = digest(ROOT / "comparison/vendor/mermaid-12.2.0.min.js")
    assert vendor == VENDORED_MERMAID_SHA256
    args.output.mkdir(parents=True, exist_ok=False)
    records = {}
    inputs = [("before", args.previous_dist), ("after", args.dist)]
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        errors = []
        for phase, dist in inputs:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for fixture, expected in GANTT_MILESTONE_DATES.items():
                    path = ROOT / "fixtures/quality-cases" / (fixture + ".mmd")
                    for paper in ("A4", "A5"):
                        key = fixture + "-" + paper
                        options = {"source": path.read_text(), "paper": paper, "checkMilestones": True}
                        measured = page.evaluate(MEASURE, options)
                        assert measured["fits"] and measured["sourcePreserved"], (key, measured["diagnostics"])
                        measured["svgSHA256"] = hashlib.sha256(measured.pop("svg").encode()).hexdigest()
                        row = records.setdefault(key, {"sourceSHA256": digest(path), "expectedMilestoneDates": expected})
                        row[phase] = measured
                        if phase == "after":
                            compare_gantt_dates(row["before"], measured, key, expected)
                            assert measured["text"] == row["before"]["text"], key
                            if fixture == "gantt-parallel-migration" and paper == "A5":
                                shifted = page.evaluate(MEASURE, {**options, "shiftMilestone": 12})
                                assert all(shifted[field] == measured[field] for field in ("dates", "dateTicks", "labelLayout", "text", "dimensions", "sourcePreserved"))
                                assert abs(shifted["milestones"][0]["x"] - measured["milestones"][0]["x"] - 12) < 0.001
                                try:
                                    compare_gantt_dates(row["before"], shifted, key, expected)
                                except AssertionError as red:
                                    assert red.args[0][:3] == (key, "milestone calendar anchor", "04/14")
                                else:
                                    raise AssertionError("A moved native milestone passed the calendar test")
                                row["negative"] = {"shiftCSSPx": 12, "measuredMilestones": shifted["milestones"], "otherDatesTicksAndLabelsUnchanged": True}
        assert not network and not errors, (network, errors)
    write_json(args.output / f"gantt-milestones-{args.browser}.json", {
        "kind": "gantt-milestone-calendar-preservation", "browser": env, "vendorSHA256": vendor,
        "coreSHA256": {phase: digest(dist/"zugumi.js") for phase,dist in inputs},
        "cases": records, "externalRequests": network, "pageErrors": errors,
    })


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
                            compare_gantt_dates(previous, row, key)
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
    parser.add_argument("--gantt-milestones-only", action="store_true")
    args = parser.parse_args()
    (run_gantt_milestones if args.gantt_milestones_only else run)(args)
