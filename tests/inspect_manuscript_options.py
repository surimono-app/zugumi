"""Exercise author print comments and host overrides through the shipped UI, SDK and print bridge."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_workbench import download, edit, open_page, settled

HINTS = "%% zugumi: lanes=3 style=return theme=benigara\n%% zugumi: paddingPt=6 rulePt=0.8 nodeFill=#eee edgeFinish=round"
BODY = "flowchart LR\n" + " --> ".join(chr(65 + i) for i in range(12))
SOURCE = BODY.replace("flowchart LR", "flowchart LR\n" + HINTS)
BAD = SOURCE.replace("lanes=3", "lanes=1")


def read_workbench(page, folder):
    open_page(
        page,
        ROOT,
        "manuscript=proof-lr&theme=shoseki&mode=view&engine=print&paperFold=off",
    )
    assert page.locator("#fold-style").input_value() == "return"
    page.locator("#open-editor").click()
    edit(page, SOURCE)
    expect(page.locator("#status")).to_contain_text("A4 3行、A5 3行")
    assert "弁柄" in page.locator("#status").inner_text()
    expect(page.locator("#theme-authored")).to_contain_text("弁柄")
    expect(page.locator("#fold-lanes-authored")).to_contain_text("3")
    original_url = page.url
    original = download(page, "#download-draft", folder).read_text()
    assert original == SOURCE
    recipe_path = download(page, "#download-recipe", folder)
    enabled = json.loads(recipe_path.read_text())
    assert (
        enabled["source"] == SOURCE
        and enabled["useManuscriptOptions"]
        and enabled["version"] == 5
    )
    page.locator("#manuscript-options").uncheck()
    settled(page)
    assert "書籍" in page.locator("#status").inner_text()
    assert "折り返し" not in page.locator('[data-size="A5"] .dimensions').inner_text()
    disabled_path = download(page, "#download-recipe", folder)
    disabled = json.loads(disabled_path.read_text())
    assert disabled["version"] == 5 and disabled["useManuscriptOptions"] is False
    page.reload()
    settled(page)
    expect(page.locator("#manuscript-options")).not_to_be_checked()
    expect(page.locator("#theme")).to_be_enabled()
    page.locator("#open-editor").click()
    incoming = folder / "enabled.zugumi.json"
    incoming.write_text(json.dumps(enabled))
    page.locator("#import-file").set_input_files(incoming)
    expect(page.locator("#status")).to_contain_text("A4 3行、A5 3行")
    expect(page.locator("#manuscript-options")).to_be_checked()
    legacy = dict(enabled)
    legacy.pop("useManuscriptOptions")
    legacy.pop("paperFit")
    legacy["version"] = 4
    incoming.write_text(json.dumps(legacy))
    page.locator("#import-file").set_input_files(incoming)
    expect(page.locator("#manuscript-options")).not_to_be_checked()
    settled(page)
    assert "書籍" in page.locator("#status").inner_text()
    assert page.locator("#paper-fit").input_value() == "fixed"
    page.locator("#manuscript-options").check()
    edit(page, BAD)
    expect(page.locator(".save:visible")).to_have_count(0)
    expect(page.locator(".failure").first).to_contain_text("2行目")
    page.locator("#manuscript-options").uncheck()
    settled(page)
    expect(page.locator(".save:visible")).to_have_count(2)
    assert page.url == original_url and "zugumi:" not in page.url
    return {
        "sheets": ["A4", "A5"],
        "lanes": 3,
        "theme": "benigara",
        "sourceRoundTrip": True,
        "v5BothModes": True,
        "v4HonorsSavedControls": True,
        "restoresPolicyOnReload": True,
        "invalidLine": 2,
        "hiddenStaleExports": True,
    }


async_stub = """async ({source,body})=>{
  const fonts=await ZugumiPreviewFonts.ready;
  const base={source,mermaid,paper:Zugumi.paperPreset("A5"),mode:"view",allowFontFallback:true,
    allowOverflow:true,additionalFonts:fonts,allowThemeDifferences:["groupHeader","sizes.paddingPt","sizes.edgePaddingPt","colors.band","colors.accent"]};
  const records=[];
  for(const [name,opts] of Object.entries({
    author:{}, explicit:{theme:Zugumi.builtinThemes.aizuri,paperFoldLanes:2,paperFoldStyle:"snake",appearance:{nodeFill:"#abc"}},
    off:{paperFold:"off"},ignored:{useManuscriptOptions:false},beautiful:{engine:"beautiful"},official:{engine:"mermaid"}
  })){
    const r=await Zugumi.renderDiagram({...base,...opts});
    if(!r.ok) throw Error(name+" "+JSON.stringify(r.diagnostics));
    const svg=new DOMParser().parseFromString(r.svg,"image/svg+xml");
    records.push({name,source:r.source===source,theme:r.theme.id,lanes:r.layout?.fold?.lanes??null,style:r.layout?.fold?.style??null,
      size:r.paper,ink:[...svg.querySelectorAll("[data-node] rect")].map(e=>e.getAttribute("fill"))[0]??null,
      labels:[...svg.querySelectorAll("text")].map(t=>t.textContent)});
  }
  // Actual unmodified Mermaid receives the original source, including metadata.
  mermaid.initialize({startOnLoad:false,securityLevel:"strict",flowchart:{htmlLabels:false}});
  const signature=async (s,id)=>{
    const {svg}=await mermaid.render(id,s);const doc=new DOMParser().parseFromString(svg,"image/svg+xml");
    return {labels:[...doc.querySelectorAll("g.node")].map(n=>n.textContent.trim()).sort(),edges:doc.querySelectorAll("path.flowchart-link").length};
  };
  return {sdk:records,raw:[await signature(source,"authored"),await signature(body,"plain")]};
}"""


def inspect(engine):
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-hints-") as tmp,
        browser_session(engine=engine) as (ctx, meta, requests),
    ):
        folder = Path(tmp)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        workbench = read_workbench(page, folder)
        checked = page.evaluate(async_stub, {"source": SOURCE, "body": BODY})
        by_name = {r["name"]: r for r in checked["sdk"]}
        assert all(
            r["source"]
            and sorted(r["labels"]) == sorted(chr(65 + i) for i in range(12))
            for r in by_name.values()
        ), by_name
        assert (
            by_name["author"]["theme"],
            by_name["author"]["lanes"],
            by_name["author"]["style"],
        ) == ("benigara", 3, "return")
        assert (
            by_name["explicit"]["theme"],
            by_name["explicit"]["lanes"],
            by_name["explicit"]["style"],
        ) == ("aizuri", 2, "snake")
        assert (
            by_name["off"]["lanes"] is None and by_name["ignored"]["theme"] == "sumikei"
        )
        assert (
            checked["raw"][0] == checked["raw"][1]
            and len(checked["raw"][0]["labels"]) == 12
            and checked["raw"][0]["edges"] == 11
        )
        # The print bridge owns width/height and keeps the complete original manuscript.
        page.evaluate((ROOT / "dist/surimono-bridge.js").read_text())
        render_host = """async ({source,scale})=>{
          const block=document.body.appendChild(document.createElement("div"));block.className="mermaid-block";
          block.style.width="360px";
          const pre=block.appendChild(document.createElement("pre"));pre.className="mermaid-source";pre.textContent=source;
          const r=await ZugumiSurimono.renderBlock(pre,{widthPx:418,heightPx:620,plannedScale:scale,request:{
             mermaid,mode:"view",allowOverflow:true,allowFontFallback:true,additionalFonts:await ZugumiPreviewFonts.ready}});
          if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
          const {result}=r;return {source:result.source===source,theme:result.theme.id,lanes:result.layout.fold?.lanes,
            style:result.layout.fold?.style,paper:result.paper,effectiveScale:result.placement.totalScale,nodes:r.svg.querySelectorAll("[data-node]").length};
        }"""
        host = page.evaluate(render_host, {"source": SOURCE, "scale": 1})
        enlarged = page.evaluate(render_host, {"source": SOURCE, "scale": 1.25})
        assert enlarged["effectiveScale"] == enlarged["paper"]["plannedScale"] == 1.25
        assert (
            enlarged["paper"]["widthPt"] == host["paper"]["widthPt"]
            and enlarged["nodes"] == host["nodes"]
        )
        assert (
            host["source"]
            and host["theme"] == "benigara"
            and host["lanes"] == 3
            and host["nodes"] == 12
        ), host
        assert (
            abs(host["paper"]["widthPt"] - 360 / 1.25) < 0.01
            and host["paper"]["heightPt"] <= 620 / 1.25
        )
        timings = page.evaluate("""() => {
          const body="flowchart LR\\n"+Array.from({length:760},(_,i)=>"s"+i+"[レビュー] --> s"+(i+1)).join("\\n");
          const texts={plain:body,preamble:body.replace("flowchart LR","flowchart LR\\n%% zugumi: lanes=3 fit=auto minFontPt=8"),inLabel:body+'\\nz["%% zugumi: lanes=32"]'};
          const report={};
          for(const [kind,source] of Object.entries(texts)){
            const samples=[];
            for(let batch=0;batch<21;batch++){
              const t=performance.now();
              for(let i=0;i<256;i++){
                const r=Zugumi.readManuscriptOptions(source);
                if(!r.ok || (r.value.options.paperFoldLanes===3)!==(kind==="preamble")) throw Error(kind);
              }
              if(batch) samples.push((performance.now()-t)/256);
            }
            samples.sort((a,b)=>a-b);
            report[kind]={utf16:source.length,samples:20,batch:256,medianMs:samples[10],p95Ms:samples[18]};
          }
          return report;
        }""")
        assert not requests and not errors, (requests, errors)
        return {
            "engine": meta[engine],
            "sourceSHA256": hashlib.sha256(SOURCE.encode()).hexdigest(),
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "editor": workbench,
            **checked,
            "surimono": host,
            "surimono125Percent": enlarged,
            "parseTimings": timings,
            "pageErrors": errors,
            "externalRequests": requests,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engine", choices=("chromium", "webkit"), required=True)
    cli.add_argument("--out", type=Path, required=True)
    a = cli.parse_args()
    write_json(a.out, inspect(a.engine))
