"""Native timeline stored SVG compatibility: real output with explicit controls."""
import argparse
from copy import deepcopy
from hashlib import sha256
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as E

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from browser_env import ROOT,PIN,browser_session,clean_consumer,render,write_json
SOURCE=(ROOT/"fixtures/quality-cases/timeline-multiple-events.mmd").read_text()
TWO=(ROOT/"fixtures/development-formats/incident-timeline.mmd").read_text()
CUSTOM=r"""async ([source,fonts,allowFallback,kind])=>{
 const original=globalThis.mermaid;
 const provider=new Proxy(original, {get(target,key) {
  if(key!=="render")return target[key];
  return async (...args)=>{
   const drawing=await target.render(...args);
   const op=new DOMParser().parseFromString(drawing.svg,"image/svg+xml");
   const caption=[...op.querySelectorAll("g.timeline-node > g > text")].find(t=>t.textContent==="通知が遅延");
   if(!caption||caption.children.length!==1||caption.getAttribute("dy")!=="1em")
     throw Error("real stock label did not supply the expected candidate");
   caption.setAttribute("data-timeline-qa-control",kind);
   const run=caption.firstElementChild;
   if(kind==="authored-position")
      run.setAttribute("y","6");
   else if(kind==="single-run-pre-line") {
      caption.setAttribute("style","white-space: pre !important");
      run.setAttribute("style","white-space: pre !important");
      run.textContent="通知が"+String.fromCharCode(10)+"遅延";
   } else if(kind==="shifted-baseline") {
      run.setAttribute("baseline-shift","3px");
   } else {
      const second=run.cloneNode(false);
      second.setAttribute("dy","0.65em");
      second.textContent="補足";
      caption.append(second);
   }
   return {...drawing,svg:new XMLSerializer().serializeToString(op)};
  };
 }});
 return Zugumi.renderDiagram({source,mermaid:provider,engine:"print",mode:"view",allowOverflow:true,
   theme:Zugumi.builtinThemes.sumikei,paper:Zugumi.paperPreset("A5"),
   availableFonts:fonts,allowFontFallback:allowFallback});
}"""
EXTRA=("single-run-pre-line","shifted-baseline")
PROVIDER_CONTROLS=("authored-position","wrapped-caption")+EXTRA

def provider_control(svg,key):
    node=next(n for n in E.fromstring(svg).iter() if n.get("data-timeline-qa-control")==key)
    if key=="authored-position":
        valid=node[0].get("y")=="6"
    elif key=="wrapped-caption":
        valid=len(node)==2 and node[1].text=="補足"
    elif key=="single-run-pre-line":
        valid=len(node)==1 and node[0].text=="通知が"+chr(10)+"遅延"
    else:
        valid=len(node)==1 and node[0].get("baseline-shift")=="3px"
    require(valid,key+": control did not survive native renderer")
    return node
MEASURE=r"""()=>{
 const svg=document.querySelector('svg'), view=svg.viewBox.baseVal;
 const inverse=svg.getScreenCTM().inverse();
 const pt=p=>[p.x,p.y];
 const box=r=>[r.x,r.y,r.width,r.height];
 return {view:[view.x,view.y,view.width,view.height],outer:box(svg.getBoundingClientRect()),
   text:[...svg.querySelectorAll("text")].map(t=>{
    const m=inverse.multiply(t.getScreenCTM()), chars=[];
    for(let i=0;i<t.getNumberOfChars();i++) chars.push([
       pt(t.getStartPositionOfChar(i).matrixTransform(m)),pt(t.getEndPositionOfChar(i).matrixTransform(m)),
       box(t.getExtentOfChar(i)),
    ]);
    return [t.textContent,t.getComputedTextLength(),box(t.getBBox()),chars];
   })
 };
}"""
def require(condition,reason):
    if not condition:raise ValueError(reason)
def equivalent(before,after):
    a,b=E.fromstring(before),E.fromstring(after)
    left,right=list(a.iter()),list(b.iter())
    require(len(left)==len(right),"new SVG elements")
    parents={child:node for node in a.iter() for child in node}
    restored=[]
    for prior,new in zip(left,right):
       if prior.tag.endswith("}text") and prior.get("dy")=="1em" and new.get("dy") is None:
          require(prior.get("data-zg-role")=="node" and len(prior)==1 and
                  prior[0].get("dy")=="1em" and prior[0].get("x")=="0" and
                  "timeline-node" in parents[parents[prior]].get("class","").split(),
                  "removal outside the known one-line card")
          new.set("dy","1em")
          restored.append(prior[0].text)
    def normalize(root):
      ids={n.get("id"):f"stable-{i}" for i,n in enumerate(root.iter()) if "id" in n.attrib}
      def rename(s):
        for a,b in ids.items():s=re.sub(r"(?<![\w-])"+re.escape(a)+r"(?![\w-])",b,s)
        return s
      return [(e.tag,sorted((k,rename(v)) for k,v in e.attrib.items()),e.text,e.tail) for e in root.iter()]
    require(normalize(a)==normalize(b),"another SVG attribute/path/label changed")
    return restored
def result_identity(record,svg):
    identifiers={n.get("id"):f"stable-{i}" for i,n in enumerate(E.fromstring(svg).iter()) if "id" in n.attrib}
    result=deepcopy(record)
    for sample in result.get("placement",{}).get("samples",[]):
        match=re.fullmatch(r"(svg\.[a-z]+\.)((?:zg-)[a-z0-9-]+)",sample.get("path",""))
        if match and match[2] in identifiers:sample["path"]=match[1]+identifiers[match[2]]
    return result
def fonts(_page,meta):
    return [meta["fonts"][name]["family"] for name in PIN["fonts"]]
def compare_native_readback(cases,values,check_unsafe_prior):
    receipt={}
    for key in cases:
        a,b=values["before",key],values["after",key]
        if key=="authored-directive" and a[0] is None:
            require(a==b,key+": existing unsupported directive handling changed")
            receipt[key]={"sameUpstreamRejection":True,
                          "diagnosticCodes":[row["code"] for row in a[1].get("diagnostics",[])]}
            continue
        require(a[0] is not None and b[0] is not None,key+": candidate produced no SVG")
        labels=equivalent(a[0],b[0])
        require(a[2]==b[2],key+": current glyph/label geometry moved")
        require(result_identity(a[1],a[0])==result_identity(b[1],b[0]),key+": result metadata differs")
        prior_exact=False
        prior_wrong=False
        controlled_baseline=None
        if key=="authored-directive":
            require(not labels,key+": source-directed styling was rewritten")
        elif key in PROVIDER_CONTROLS:
            for svg in (a[0],b[0]):
                require(provider_control(svg,key).get("dy")=="1em",
                        key+": complex row had its outer offset rewritten")
            require(labels,key+": no unaffected card was exercised")
            if key in EXTRA:
                leaf=provider_control(b[0],key)[0]
                metric=next(value for value in b[2]["text"] if value[0]==leaf.text)
                first,last=metric[-1][0][0][1],metric[-1][-1][1][1]
                controlled_baseline={"firstCssPx":first,"lastCssPx":last,
                  "measuredDeltaCssPx":last-first,"runText":leaf.text,
                  "frozenWhiteSpace":leaf.get("white-space") or
                      provider_control(b[0],key).get("white-space"),
                  "explicitBaselineShift":leaf.get("baseline-shift")}
            if check_unsafe_prior and key in EXTRA:
                prior=values["unsafe-one-run-prior",key]
                node=provider_control(prior[0],key)
                require(node.get("dy") is None,key+": previous bug did not reproduce")
                require(equivalent(b[0],prior[0])==[node[0].text] and
                        result_identity(b[1],b[0])==result_identity(prior[1],prior[0]) and
                        b[2]==prior[2],key+": unexpected effects in old/new exact SVG pair")
                prior_wrong=True
        else:
            require(labels,key+": no stock output was exercised")
            if check_unsafe_prior and key=="multiple-A5":
                prior=values["unsafe-one-run-prior",key]
                require(equivalent(prior[0],b[0])==[] and
                        result_identity(prior[1],prior[0])==result_identity(b[1],b[0]) and
                        prior[2]==b[2],
                        key+": ordinary stock SVG differs from its earlier verified candidate")
                prior_exact=True
        receipt[key]={"onlyRemovedOuterOffset":labels,"exactLiveTextAndViewport":True,
                      "sameRuntimeMetadata":True,"fits":a[1].get("fits"),
                      "stockExactToPreviousCandidate":prior_exact,"unsafePriorReproduced":prior_wrong,
                      **({"controlledBaseline":controlled_baseline} if controlled_baseline else {})}
    return receipt
def comparison_bundle_sha256(versions):
    keys = {
        "before": "baselineSHA256",
        "after": "candidateSHA256",
        "unsafe-one-run-prior": "unsafeOneRunPriorSHA256",
    }
    return {keys[label]: sha256((dist / "zugumi.js").read_bytes()).hexdigest()
            for label, dist in versions}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--unsafe-one-run-prior",type=Path)
    p.add_argument("--one-run-focus",action="store_true")
    p.add_argument("--pre-canary-only",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--strict",action="store_true")
    p.add_argument("--browser",choices=("chromium","webkit"),default="chromium")
    p.add_argument("--pdf",action="store_true")
    args=p.parse_args()
    args.output.mkdir(exist_ok=False,parents=True)
    cases={"multiple-A5":(SOURCE,"A5"),"multiple-A4":(SOURCE,"A4"),"incident-A5":(TWO,"A5"),
           "authored-directive":('%%{init: {"theme": "base"}}%%\n'+SOURCE,"A5"),
           "authored-position":(SOURCE,"A5"),"wrapped-caption":(SOURCE,"A5"),
           **{key:(SOURCE,"A5") for key in EXTRA}}
    if args.pre_canary_only:
        cases={"single-run-pre-line":cases["single-run-pre-line"]}
    elif args.one_run_focus:
        cases={key:cases[key] for key in ("multiple-A5",)+EXTRA}
    versions=[("before",args.baseline),("after",args.candidate)]
    if args.unsafe_one_run_prior:
        versions.append(("unsafe-one-run-prior",args.unsafe_one_run_prior))
    bundle_hashes=comparison_bundle_sha256(versions)
    values={}
    with browser_session(strict=args.strict,engine=args.browser) as (context,environment,network):
      context.add_init_script("""(() => {
        let n=0x81ac725d;
        Math.random=()=>{n^=n<<13;n^=n>>>17;n^=n<<5;return (n>>>0)/4294967296;};
      })();""")
      for variant,dist in versions:
        with clean_consumer(context,dist=dist,with_beautiful=False) as page:
          faces=fonts(page,environment)
          for key,(source,paper) in cases.items():
            if key in PROVIDER_CONTROLS:
               result=page.evaluate(CUSTOM,[source,faces,not args.strict,key])
            else:
               result=render(page,source,paper=paper,mode="view",allowOverflow=True,
                             availableFonts=faces,allowFontFallback=not args.strict)
            name=key+"-"+variant
            if not result["ok"]:
                require(key=="authored-directive",key+": no native result: "+str(result))
                write_json(args.output/(name+"-metadata.json"),result)
                values[variant,key]=(None,result,None)
                continue
            require(result["source"]==source,key+": native manuscript changed")
            svg=result.pop("svg")
            (args.output/(name+".svg")).write_text(svg)
            page.evaluate("(svg)=>{document.body.style.margin='0';document.body.innerHTML=svg;}",svg)
            page.evaluate("document.fonts.ready")
            metrics=page.evaluate(MEASURE)
            write_json(args.output/(name+"-positions.json"),metrics)
            write_json(args.output/(name+"-metadata.json"),result)
            if args.pdf and key=="multiple-A5" and variant in ("before","after"):
                require(args.browser=="chromium","native PDF through Playwright requires Chromium")
                page.pdf(path=args.output/(name+".pdf"),format="A5",print_background=True)
            values[variant,key]=(svg,result,metrics)
      require(not network,"unexpected external resource")
    receipt=compare_native_readback(cases,values,bool(args.unsafe_one_run_prior))
    require(bundle_hashes==comparison_bundle_sha256(versions),
            "a compared timeline bundle changed during the run")
    write_json(args.output/"receipt.json",{"completeReleaseAcceptance":False,"cases":receipt,
       "environment":environment,**bundle_hashes})
    print(args.browser,len(receipt),"timeline single-line export checks passed")

if __name__=="__main__":
    main()
