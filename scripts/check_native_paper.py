"""Compare fixed and page-aware native Mermaid geometry on both physical page sizes."""

import argparse
import hashlib
import json
from pathlib import Path

from browser_env import ROOT, browser_session, bundle_hashes, clean_consumer, write_json

RENDER = """async ({source,paper,name,family})=>{
  const fixed = await Zugumi.renderStandardDiagram({source,mermaid,fontFamily:family,paper:Zugumi.paperPreset(paper),paperFit:'fixed'});
  const start=performance.now();
  const adapted = await Zugumi.renderStandardDiagram({source,mermaid,fontFamily:family,paper:Zugumi.paperPreset(paper)});
  const elapsedMs=performance.now()-start;
  if(!fixed.ok || !adapted.ok) throw Error(name+': '+JSON.stringify(fixed.diagnostics || adapted.diagnostics));
  function labelText(svg){
    const xml=new DOMParser().parseFromString(svg,'image/svg+xml');
    return [...xml.querySelectorAll('text')].map(x=>x.textContent.replace(/\\s+/gu,'')).sort();
  }
  if(JSON.stringify(labelText(fixed.svg))!==JSON.stringify(labelText(adapted.svg))) throw Error('Labels changed '+name);
  const before=fixed.paperLayout, after=adapted.paperLayout;
  if(after.smallestTextPt+1e-5<before.smallestTextPt||after.overlappingLabels>before.overlappingLabels||after.outsideLabels>before.outsideLabels || !(after.smallestTextPt>0)) throw Error('Worse layout '+name);
  return {name,paper,fixed:before,auto:after,elapsedMs:Math.round(elapsedMs)};
}"""


def run(engine, output):
    fixtures = ROOT / "fixtures/system-design"
    cases = json.loads((fixtures / "manifest.json").read_text())["cases"]
    rows = []
    network = []
    family = "Noto Sans CJK JP"
    # Long native Mermaid runs retain per-document font and SVG objects.
    # Isolate batches so a delayed collection cannot distort the geometry test.
    for offset in range(0, len(cases), 10):
        with (
            browser_session(engine=engine, strict=True) as (ctx, env, requests),
            clean_consumer(ctx, with_beautiful=False) as page,
        ):
            page.evaluate(
                "async f=>{await document.fonts.load('16px '+JSON.stringify(f),'工程');await document.fonts.ready}",
                family,
            )
            for doc in cases[offset : offset + 10]:
                source = (fixtures / (doc["id"] + ".mmd")).read_text()
                for size in ("A4", "A5"):
                    row = page.evaluate(
                        RENDER,
                        {
                            "source": source,
                            "paper": size,
                            "name": doc["id"],
                            "family": family,
                        },
                    )
                    row.update(
                        type=doc["type"],
                        sourceSHA256=hashlib.sha256(source.encode()).hexdigest(),
                    )
                    rows.append(row)
            network.extend(requests)
        print(engine, len(rows), "page pairs", flush=True)
    if network:
        raise RuntimeError(network)
    chosen = [r for r in rows if r["auto"]["profile"] == "compact"]
    assert any(r["type"] != "flowchart" for r in chosen)
    assert all(
        r["auto"]["considered"] <= (4 if r["type"] == "erDiagram" else 3 if r["type"] in ("sequenceDiagram", "classDiagram") or r["type"].startswith("C4") else 2)
        and r["fixed"]["considered"] == 1 for r in rows
    )
    write_json(
        output,
        {
            "browser": env,
            "bundleSHA256": bundle_hashes(),
            "externalRequests": network,
            "cases": rows,
        },
    )
    for r in chosen:
        print(
            f"{r['name']} {r['paper']} {r['fixed']['smallestTextPt']:.2f} -> {r['auto']['smallestTextPt']:.2f} pt"
        )
    print(f"{len(rows)} page pairs, {len(chosen)} compact layouts")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.browser, a.output)
