"""Verify A5 authored C4 caption clearance against the final RC34 distribution.

Both source columns and the native caption offset must survive the narrower
node candidate. Saved SVGs are re-opened and compared with the raw provider
drawing; protected settings, physical floors, failure and cancellation retain
the preceding complete result.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_c4_authored_captions import DIRECT, REOPEN, canonical
from inspect_c4_occurrences import install_probe

BASELINE = "bc9f30ba9a27162600997cba304b6e76cf78aa182bf240e839a4057f3beb83b0"

MEASURE = r'''async ({source,paper='A5',fit='auto',padding,scale=1,minFontSizePt,fault})=>{
 const probe=ZugumiC4AuthoredProbe,plan=probe.plan(source),originals=[];
 const initialize=mermaid.initialize,render=mermaid.render,set=Element.prototype.setAttribute;
 let margin,width,active=false,lateMutationPending=false,trips=0;
 mermaid.initialize=function(config){margin=config.c4?.c4ShapeMargin;width=config.c4?.width;return initialize.call(this,config)};
 mermaid.render=async function(...args){
  active=!!plan&&margin===60&&[120,132].includes(width)&&args[1]===plan.displaySource;
  lateMutationPending=active;
  if(active&&fault==='render-failure'){trips++;throw Error('Controlled narrow authored C4 candidate failure')}
  const r=await render.apply(this,args);
  originals.push({source:args[1],svg:r.svg,margin,width});
  if(active&&fault==='post-render-failure'){trips++;throw Error('Controlled narrow C4 post-render failure')}
  if(active&&fault==='unknown-marker'){trips++;r.svg=r.svg.replace(/refX="9"/u,'refX="8"')}
  return r;
 };
 Element.prototype.setAttribute=function(name,value){
  const result=set.call(this,name,value);
  if(active&&fault==='late-anchor-change'&&lateMutationPending&&name==='data-zg-c4-authored-relation'&&value===String(plan.locked.index)){
   const label=this.nextElementSibling;
   if(label?.localName==='text'){lateMutationPending=false;trips++;set.call(label,'x',String(Number(label.getAttribute('x'))+2))}
  }
  return result;
 };
 let r;
 try{r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset(paper,15,scale),paperFit:fit,minFontSizePt,
   ...(padding===undefined?{}:{appearance:{paddingPt:padding}}),availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']})}
 finally{mermaid.initialize=initialize;mermaid.render=render;Element.prototype.setAttribute=set}
 if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics,trips};
 document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg'),inverse=svg.getScreenCTM().inverse();
 const box=e=>{const b=e.getBoundingClientRect(),a=new DOMPoint(b.left,b.top).matrixTransform(inverse),z=new DOMPoint(b.right,b.bottom).matrixTransform(inverse);return {left:a.x,top:a.y,right:z.x,bottom:z.y}};
 const texts=[...svg.querySelectorAll('text')].filter(e=>!e.closest('defs')&&e.textContent?.trim());
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].filter(e=>!e.closest('defs,marker'));
 const selected=r.nativeLayout.trials.findIndex(t=>t.selected),trial=r.nativeLayout.trials[selected],raw=originals[selected];
 const caption=plan&&links[plan.locked.index]?.nextElementSibling;
 const shapes=[...svg.querySelectorAll('.c4-shape')].map(shape=>({name:shape.querySelector('.c4-name')?.textContent,box:box(shape)}));
 const captionBox=caption?.localName==='text'?box(caption):undefined;
 const clearance=captionBox&&Math.min(...shapes.map(({box:b})=>Math.max(b.left-captionBox.right,captionBox.left-b.right,b.top-captionBox.bottom,captionBox.top-b.bottom)));
 return {ok:true,sourcePreserved:r.source===source,diagnostics:r.diagnostics,fits:r.fits,native:r.nativeLayout,
   widthPt:r.placement.after.widthPt,heightPt:r.placement.after.heightPt,
   actualSmallestTextPt:Math.min(...texts.map(t=>parseFloat(getComputedStyle(t).fontSize)*Math.min(t.getScreenCTM().a,t.getScreenCTM().d)*.75)),
   text:texts.map(t=>t.textContent.replace(/\s/gu,'')),shapes,captionBox,captionNodeClearancePx:clearance,
   selectedAuthored:trial.strategy==='c4-authored-captions',selectedNarrow:trial.strategy==='c4-authored-captions'&&[120,132].includes(raw?.width),
   trips,raw:raw?.svg,rawSource:raw?.source,rawMargin:raw?.margin,rawWidth:raw?.width,svg:r.svg};
}'''

ISOLATION = r'''async source=>{
 const initialize=mermaid.initialize,render=mermaid.render;
 const unique='C4Container\nContainer(a,"First","Web","Accept")\nContainer(b,"Second","Web","Save")\nRel(a,b,"Send")';
 const request=(text,extra={})=>Zugumi.renderDiagram({source:text,mermaid,engine:'print',mode:'proof',paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP'],...extra});
 let margin,width,release,started,nextStarted=false,delayed=false;
 const gate=new Promise(resolve=>release=resolve),ready=new Promise(resolve=>started=resolve);
 const saved=JSON.stringify(mermaid.mermaidAPI.getSiteConfig());
 mermaid.initialize=function(config){margin=config.c4?.c4ShapeMargin;width=config.c4?.width;return initialize.call(this,config)};
 mermaid.render=async function(...args){
  if(args[1]===unique)nextStarted=true;
  const result=await render.apply(this,args);
  if(!delayed&&margin===60&&[120,132].includes(width)&&args[1]===source){delayed=true;started();await gate}
  return result;
 };
 const controller=new AbortController();
 try{
  const first=request(source,{signal:controller.signal});
  await Promise.race([ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('Narrow candidate delay not reached')),10000))]);
  controller.abort();const aborted=await first;
  const next=request(unique);await new Promise(resolve=>setTimeout(resolve,20));const queued=!nextStarted;
  release();const following=await next;
  return {delayed,aborted:!aborted.ok&&aborted.diagnostics.some(d=>d.code==='aborted'),abortSource:aborted.source===source,queued,
    nextOk:following.ok,nextSource:following.source===unique,nextHasAuthored:following.ok&&following.svg.includes('data-zg-c4-authored'),siteRestored:JSON.stringify(mermaid.mermaidAPI.getSiteConfig())===saved};
 }finally{release();mermaid.initialize=initialize;mermaid.render=render}
}'''

READING = r'''({markup,source,control})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiC4AuthoredProbe;
 const plan=ZugumiC4AuthoredPaperProbe.candidates(source).find(p=>p.widthPx===132);
 const before=probe.capture(svg,plan);
 if(!before)throw Error('A source-bound narrow candidate is required');
 const label=svg.querySelector('.c4-shape .c4-type text');
 if(control==='word-fracture'){
  const value=label.textContent.replace(/\s/gu,'');
  label.replaceChildren(...[value.slice(0,5),value.slice(5)].map(text=>{
   const row=document.createElementNS('http://www.w3.org/2000/svg','tspan');row.textContent=text;return row;
  }));
 }
 if(control==='heading-outside'){
  const frame=[...svg.querySelectorAll('g>rect[width]')].find(e=>!e.closest('.c4-shape,defs'));
  frame.parentElement.querySelector(':scope>text[x][y]').setAttribute('transform','translate(-500 0)');
 }
 const changed=svg.outerHTML,after=probe.capture(svg,plan);
 return {accepted:!!after,sourceText:label.textContent.replace(/\s/gu,''),unmodifiedByAudit:changed===svg.outerHTML};
}'''


def manuscripts():
    paths = {
        "grouped": "fixtures/c4-refinement-cases/c4-one-authored-caption.mmd",
        "pair": "fixtures/paper-cases/c4-author-position.mmd",
        "clean": "fixtures/c4-refinement-cases/c4-safe-authored-caption.mmd",
        "coloured": "fixtures/c4-refinement-cases/c4-colour-with-auto-caption.mmd",
        "wide-heading": "fixtures/c4-refinement-cases/c4-authored-wide-heading.mmd",
    }
    return {name: dict(sourceFile=path, source=(ROOT / path).read_text()) for name, path in paths.items()}


def run(args):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Choose a fresh output directory; earlier evidence is immutable")
    (args.output / "svg").mkdir(parents=True)
    before_hash = sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest()
    assert before_hash == BASELINE, "Expected the exact final RC34 distribution"
    after_hash = sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    probe = args.output / "c4-authored-paper-probe.js"
    subprocess.run(["bun", "build", str(ROOT / "tests/browser_c4_authored_paper.ts"), "--target=browser", "--format=iife", "--outfile=" + str(probe)], check=True, capture_output=True)
    sources, records, controls, failures, errors = manuscripts(), {}, {}, [], []

    def check(value, *reason):
        if not value:
            failures.append(list(reason))

    with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
        saved = context.new_page()
        saved.on("pageerror", lambda error: errors.append(str(error)))
        saved.set_content("<!doctype html><body></body>")
        saved.add_script_tag(path=str(probe))
        for phase, dist in [("before", args.previous_dist), ("after", args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                install_probe(page, probe)
                page.on("pageerror", lambda error: errors.append(str(error)))

                def capture(name, key, request, *, audit=True, image=False):
                    spec = sources[name]
                    row = page.evaluate(MEASURE, dict(source=spec["source"], **request))
                    row.update(sourceFile=spec["sourceFile"], sourceSHA256=sha256(spec["source"].encode()).hexdigest())
                    check(row["ok"] and row["sourcePreserved"], key, phase, "source-preserved")
                    if not row["ok"]:
                        return row
                    check(abs(row["actualSmallestTextPt"] - row["native"]["smallestTextPt"]) <= .01, key, phase, "physical-text")
                    svg = row.pop("svg")
                    path = args.output / "svg" / (key + "-" + phase + ".svg")
                    path.write_text(svg)
                    row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest(), canonicalSHA256=canonical(svg))
                    raw = row.pop("raw", None)
                    if raw:
                        raw_path = args.output / "svg" / (key + "-" + phase + "-native.svg")
                        raw_path.write_text(raw)
                        row.update(nativeSvgFile=raw_path.relative_to(args.output).as_posix(), nativeSvgSHA256=sha256(raw.encode()).hexdigest())
                    if audit:
                        saved.set_content("<!doctype html><body>" + path.read_text())
                        saved.evaluate(probe.read_text())
                        row["reopened"] = saved.evaluate(REOPEN, dict(source=spec["source"], raw=raw, selectedAuthored=row["selectedAuthored"], layoutScale=row["native"]["layoutScale"]))
                        check(row["reopened"]["complete"] and row["reopened"]["lockedNativeAnchor"] and row["reopened"]["lockedStyle"], key, phase, "saved-native-source-offset-style")
                    if image:
                        png = args.output / (key + "-" + phase + ".png")
                        page.locator("svg").screenshot(path=str(png))
                        row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                    return row

                for paper in ["A4", "A5"]:
                    key = "grouped-" + paper
                    row = capture("grouped", key, dict(paper=paper), image=True)
                    pair = records.setdefault(key, dict(request=dict(paper=paper)))
                    pair[phase] = row
                    if phase == "after":
                        before = pair["before"]
                        check(row["fits"] and not row["diagnostics"], key, "clean-paper-fit")
                        check(row["actualSmallestTextPt"] >= before["actualSmallestTextPt"] - .01, key, "no-smaller-type")
                        check(row["text"] == before["text"], key, "all-source-text")
                        check(row["reopened"]["rows"] == [["db", "worker"], ["index", "api"]], key, "authored-row-order")
                        check(row["native"]["c4Geometry"]["complete"], key, "complete-geometry")
                        for field, value in before["native"]["c4Geometry"].items():
                            if field != "complete":
                                check(row["native"]["c4Geometry"][field] <= value, key, field)
                        if paper == "A5":
                            check(before["native"]["c4Geometry"]["captionNodeContacts"] == 1, key, "baseline-has-caption-contact")
                            check(row["selectedNarrow"] and row["native"]["c4Geometry"]["captionNodeContacts"] == 0, key, "narrow-clears-caption")
                            check(row["captionNodeClearancePx"] >= 2, key, "measured-caption-room")
                            check(row["native"]["layoutScale"] == 1 and row["actualSmallestTextPt"] >= 8, key, "unscaled-readable-type")
                        else:
                            check(not row["selectedNarrow"] and row["canonicalSHA256"] == before["canonicalSHA256"], key, "clean-A4-remains-identical")
                        check(row["rawSource"] == sources["grouped"]["source"], key, "literal-source-controls")

                protected = [("grouped", paper, {"paper": paper, "fit": "fixed"}, "fixed") for paper in ["A4", "A5"]]
                protected += [("grouped", paper, {"paper": paper, "padding": 8}, "padding") for paper in ["A4", "A5"]]
                protected += [(name, paper, {"paper": paper}, "clean") for name in ["pair", "clean", "coloured"] for paper in ["A4", "A5"]]
                protected += [("grouped", "A5", {"paper": "A5", "scale": .75}, "below-floor")]
                protected += [("grouped", "A5", {"paper": "A5", "scale": 1.25}, "enlarged-host-scale")]
                protected += [("grouped", "A5", {"paper": "A5", "minFontSizePt": 9}, "higher-type-floor")]
                protected += [("wide-heading", "A5", {"paper": "A5"}, "heading-containment")]
                for name, paper, request, kind in protected:
                    key = f"{name}-{paper}-{kind}"
                    row = capture(name, key, request, audit=name in ["grouped", "pair"])
                    pair = controls.setdefault(key, dict(kind="protected", request=request))
                    pair[phase] = row
                    if phase == "after":
                        check(not row["selectedNarrow"] and row["canonicalSHA256"] == pair["before"]["canonicalSHA256"], key, "protected-final-svg")
                        if kind == "below-floor":
                            check(any(item["code"] == "paper.below-minimum" for item in row["diagnostics"]), key, "physical-floor-remains-visible")

                if phase == "after":
                    for fault in ["render-failure", "post-render-failure", "unknown-marker", "late-anchor-change"]:
                        row = capture("grouped", "fault-" + fault, dict(fault=fault), audit=False)
                        controls[fault] = dict(kind="candidate-failure", result=row)
                        check(row["trips"] == 2 and row["canonicalSHA256"] == records["grouped-A5"]["before"]["canonicalSHA256"], fault, "preceding-result-retained")
                    isolation = page.evaluate(ISOLATION, sources["grouped"]["source"])
                    controls["cancellation"] = isolation
                    check(all(value for key, value in isolation.items() if key != "nextHasAuthored") and not isolation["nextHasAuthored"], "cancelled-candidate-isolation")

        sample = records["grouped-A5"]["after"]
        markup = (args.output / sample["svgFile"]).read_text()
        for control in ["positive", "locked-x", "locked-y", "locked-style", "locked-text", "wrong-shape", "wrong-node-owner", "missing-relation", "unknown-marker", "marker-transform", "marker-paint", "reverse-arrow", "row-order"]:
            result = saved.evaluate(DIRECT, dict(svg=markup, source=sources["grouped"]["source"], control=control))
            controls["native-" + control] = dict(kind="final-svg-preservation", **result)
            check(result["accepted"] == (control == "positive") and result["unmodifiedByAudit"], control, "final-preservation")
        for control in ["positive", "word-fracture", "heading-outside"]:
            result = saved.evaluate(READING, dict(markup=markup, source=sources["grouped"]["source"], control=control))
            controls["reading-" + control] = dict(kind="node-word-preservation", **result)
            check(result["accepted"] == (control == "positive") and result["unmodifiedByAudit"], control, "node-word-preservation")
        check(not network and not errors, "offline-runtime", network, errors)

    check(after_hash == sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(), "current-distribution-changed")
    check(before_hash == sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(), "comparison-distribution-changed")
    report = dict(kind="c4-authored-paper", baselineVersion="0.1.0-rc.34", baselineCoreSHA256=before_hash, coreSHA256=after_hash,
                  browser=environment, strictEnvironment=args.strict_environment, cases=records, controls=controls,
                  externalRequests=network, pageErrors=errors, failures=failures, passed=not failures,
                  producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  physicalPrinterChecked=False, macOSWKWebViewChecked=False)
    write_json(args.output / f"c4-authored-paper-{args.browser}.json", report)
    print(json.dumps(dict(passed=not failures, cases=len(records), controls=len(controls), failures=failures), ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args()))
