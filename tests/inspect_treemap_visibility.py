"""Keep hidden authored treemap values in the candidate's meaning comparison."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r"""async ({source,removeCandidateValue})=>{
 let calls=0,removed=null;
 const proxy={initialize:c=>mermaid.initialize(c),parse:s=>mermaid.parse(s),
  mermaidAPI:{getSiteConfig:()=>mermaid.mermaidAPI.getSiteConfig()},render:async(...args)=>{
   const result=await mermaid.render(...args);calls++;
   if(calls!==2||!removeCandidateValue)return result;
   const xml=new DOMParser().parseFromString(result.svg,'image/svg+xml');
   const value=xml.querySelector('.treemapValue');
   if(!value)throw Error('Fault injection could not find a leaf value');
   removed=value.textContent;value.remove();
   return {...result,svg:new XMLSerializer().serializeToString(xml.documentElement)};
  }};
 const r=await Zugumi.renderDiagram({source,mermaid:proxy,engine:'print',
  paper:{...Zugumi.paperPreset('A5'),plannedScale:1.25},paperFit:'auto',minFontSizePt:8,
  mode:'view',allowOverflow:true,availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 document.body.innerHTML=r.svg;
 const visible=e=>getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'&&e.getBBox().width>0;
 const values=[...document.querySelectorAll('.treemapValue')];
 return {sourcePreserved:r.source===source,calls,removed,native:r.nativeLayout,diagnostics:r.diagnostics,
  values:values.map(e=>e.textContent),visibleValues:values.filter(visible).map(e=>e.textContent),
  labels:[...document.querySelectorAll('.treemapLabel')].map(e=>e.textContent),fits:r.fits};
}"""


def run(args):
    core = sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    source = (ROOT / "fixtures/chart-cases/treemap-bundle-size.mmd").read_text()
    records, errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: errors.append(str(error)))
            for remove in (False, True):
                key = "drops-hidden-value" if remove else "restores-four-values"
                row = page.evaluate(MEASURE, {"source": source, "removeCandidateValue": remove})
                records[key] = row
                assert row["sourcePreserved"] and row["fits"], (key, row)
                assert row["calls"] == 2 and row["native"]["considered"] == 2, (key, row)
                assert sorted(row["values"]) == ["30", "40", "50", "60"], (key, row)
                assert sorted(row["labels"]) == ["API", "Jobs", "State", "UI"], (key, row)
                if remove:
                    assert row["removed"] and row["removed"] in row["values"], row
                    assert row["native"]["profile"] == "standard", row
                    assert row["native"]["overfullLabels"] == 4, row
                    assert not row["visibleValues"], row
                    assert any(d["code"] == "native-label-overflow" for d in row["diagnostics"]), row
                else:
                    assert len(row["visibleValues"]) == 4 and not row["diagnostics"], row
                    assert row["native"]["overfullLabels"] == 0, row
        assert not network and not errors, (network, errors)
    assert core == sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    write_json(args.output, {"coreSHA256": core, "environment": environment, "cases": records,
                            "sourceSHA256": sha256(source.encode()).hexdigest(),
                            "pageErrors": errors, "externalRequests": network})
    print(args.browser, "restored all four values and rejected one-value deletion")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
