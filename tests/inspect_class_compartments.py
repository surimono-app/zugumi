"""Class names, attributes and methods must remain inside their own UML compartments."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

CASES = {
    "version-history": (ROOT / "fixtures/quality-cases/class-version-history.mmd").read_text(),
    "aggregate": (ROOT / "fixtures/system-design/aggregate-order.mmd").read_text(),
    "annotated": """classDiagram
  direction TB
  class Repository~T~ {
    <<interface>>
    +find(id) T
    +save(item) void
  }
  class MemoryStore {
    -Map items
    +find(id) Item
    +save(item) void
  }
  Repository <|.. MemoryStore : implements
""",
    "empty-and-members": """classDiagram
  direction LR
  class Error
  class DomainError {
    +String reason
    +String context
    +retryable() bool
  }
  class RetryPolicy {
    +int maximum
    +int delay
  }
  Error <|-- DomainError
  DomainError --> RetryPolicy
""",
}

MEASURE = r"""async ({source,paper}) => {
  const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
    paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],paperFit:'auto'});
  if(!r.ok) throw Error(JSON.stringify(r.diagnostics));
  document.body.innerHTML=r.svg;
  const svg=document.querySelector('svg');
  const infringements=[];let compartments=0;
  for(const node of svg.querySelectorAll('g.node')) {
    const outer=node.querySelector(':scope > .label-container')?.getBoundingClientRect();
    const rules=[...node.querySelectorAll(':scope > .divider')].map(d=>d.getBoundingClientRect().top).sort((a,b)=>a-b);
    if(!outer || rules.length!==2) continue;
    const limits=[outer.top,...rules,outer.bottom];
    for(const [index,selectors] of [['.annotation-group','.label-group'],['.members-group'],['.methods-group']].entries()) {
      const texts=selectors.flatMap(s=>[...node.querySelectorAll(`:scope > ${s} text`)]).filter(t=>t.textContent.trim());
      if(!texts.length) continue;
      compartments++;
      for(const text of texts) {
        const box=text.getBoundingClientRect();
        if(box.top<limits[index]+0.4 || box.bottom>limits[index+1]-0.4)
          infringements.push({label:text.textContent.trim(),compartment:index,textTop:box.top,textBottom:box.bottom,top:limits[index],bottom:limits[index+1]});
      }
    }
  }
  return {sourcePreserved:r.source===source,fits:r.fits,native:r.nativeLayout,
    compartments,infringements,text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>t.textContent).sort(),
    links:svg.querySelectorAll('path[marker-start],path[marker-end]').length};
}"""


def run(args):
    records = {}
    with browser_session(engine=args.browser, strict=False) as (ctx, env, network):
        for version, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                for name, source in CASES.items():
                    for paper in ("A4", "A5"):
                        row=page.evaluate(MEASURE, {"source": source,"paper": paper})
                        records.setdefault(f"{name}-{paper}", {})[version]=row
                        if version == "after":
                            previous=records[f"{name}-{paper}"]["before"]
                            assert row["sourcePreserved"]
                            assert row["text"] == previous["text"]
                            assert row["links"] == previous["links"]
                            assert row["compartments"] >= 4
                            assert not row["infringements"], (name,paper,row["infringements"])
                            assert row["fits"]
        assert not network
        args.output.mkdir(parents=True,exist_ok=True)
        write_json(args.output / f"class-compartments-{args.browser}.json", {"browser":env[args.browser],"environment":env,"coreSHA256":hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),"beforeSHA256":hashlib.sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(),"cases":records,"externalRequests":network})
        print(f"{args.browser}: {len(records)} class-compartment cases passed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium","webkit"),default="chromium")
    parser.add_argument("--dist",type=Path,default=ROOT / "dist")
    parser.add_argument("--previous-dist",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=ROOT / "evidence/rc13/flow")
    run(parser.parse_args())
