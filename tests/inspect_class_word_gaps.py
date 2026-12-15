"""Compare saved native class word spacing in a real offline document."""
import argparse
import math
import re
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as E

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from browser_env import ROOT,PIN,browser_session,clean_consumer,render,write_json

XML="{http://www.w3.org/XML/1998/namespace}space"
POLICY=(ROOT/"fixtures/quality-cases/class-policy-adapters.mmd").read_text()
MIXED=(ROOT/"fixtures/readability-cases/class-readable-mixed.mmd").read_text()
WIDTH=(ROOT/"fixtures/readability-cases/class-readable-widths.mmd").read_text()
AUTHORED="""classDiagram
direction TB
class Policy {
  +String teamId
  +allows(action) bool
}
class Service {
  +calls() Result
}
Service --> Policy : depends  on
classDef caution fill:#fff4dc,color:#151403
class Policy caution
"""
MIXED_PROVIDER=r"""async ([source,faces,allowFontFallback]) => {
    const standard=globalThis.mermaid;
    const owner=new Proxy(standard,{
      get(target,key) {
        if(key!=="render") return target[key];
        return async (...args)=>{
          const rendering=await target.render(...args);
          const doc=new DOMParser().parseFromString(rendering.svg,"image/svg+xml");
          const row=[...doc.querySelectorAll("tspan.text-outer-tspan.row")]
            .find(el=>el.textContent==="depends on");
          if(!row || row.children.length!==2 || row.children[0].textContent!=="depends" ||
             row.children[0].nextSibling!==row.children[1])
            throw Error("stock adjacent dependency caption unavailable");
          const next=row.children[1];
          row.insertBefore(doc.createComment("zg-qa-mixed-boundary"),next);
          row.insertBefore(doc.createTextNode("(via)"),next);
          row.setAttribute("data-qa-boundary","mixed-content");
          return {...rendering,svg:new XMLSerializer().serializeToString(doc)};
        };
      }
    });
    return Zugumi.renderDiagram({source,mermaid:owner,engine:"print",mode:"view",
      paper:Zugumi.paperPreset("A5"),theme:Zugumi.builtinThemes.sumikei,allowOverflow:true,
      availableFonts:faces,allowFontFallback});
}"""
def mixed_boundary(raw):
    tree=E.fromstring(raw,parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True)))
    row=next(n for n in tree.iter() if n.get("data-qa-boundary")=="mixed-content")
    require(len(row)==3 and row[0].text=="depends" and row[0].tail in (None,"") and
            row[1].tag is E.Comment and row[1].text=="zg-qa-mixed-boundary" and
            row[1].tail=="(via)" and row[2].text==" on",
            "the comment plus literal intervening SVG text did not survive")
    return row[2].get(XML)
MEASURE=r"""()=>{
 const svg=document.querySelector('svg');
 const inverse=svg.getScreenCTM().inverse();
 const pt=p=>[p.x,p.y];
 const b=r=>[r.x,r.y,r.width,r.height];
 const row=t=>{
   const m=inverse.multiply(t.getScreenCTM());
   const chars=[];
   for(let i=0;i<t.getNumberOfChars();i++) chars.push([
     pt(t.getStartPositionOfChar(i).matrixTransform(m)),pt(t.getEndPositionOfChar(i).matrixTransform(m)),b(t.getExtentOfChar(i)),
   ]);
   return [t.textContent,t.getComputedTextLength(),b(t.getBBox()),chars];
 };
 return [...svg.querySelectorAll("text")].filter(t=>!t.closest("defs")).map(row);
}"""
def require(ok, message):
    if not ok: raise ValueError(message)
def ids_for(tree):
    return {n.attrib["id"]:f"canonical-{i}" for i,n in enumerate(tree.iter()) if "id" in n.attrib}
def norm(value,ids):
    for old,new in ids.items():
        value=re.sub(r"(?<![\w-])"+re.escape(old)+r"(?![\w-])",new,value)
    return value
def visual_form(raw, strip_owned=False):
    tree=E.fromstring(raw)
    ids=ids_for(tree)
    changes=[]
    for n in tree.iter():
        if n.get(XML)=="preserve" and strip_owned:
            value=n.text or ""
            require(n.tag.endswith("}tspan") and n.get("class")=="text-inner-tspan" and
                    bool(re.fullmatch(r" [^\s]+(?: [^\s]+)*",value)), "unexpected whitespace insertion")
            del n.attrib[XML]
            changes.append(value)
    def in_order(n):
        return (n.tag,tuple(sorted((k,norm(v,ids)) for k,v in n.attrib.items())),
            n.text,n.tail,tuple(in_order(item) for item in n))
    return in_order(tree),changes
def metadata(meta,raw):
    ids=ids_for(E.fromstring(raw))
    revised=deepcopy(meta)
    for s in revised.get("placement",{}).get("samples",[]):
        path=s.get("path","")
        match=re.fullmatch(r"(svg\.[a-z]+\.)((?:zg-)[a-z0-9-]+)",path)
        if match and match.group(2) in ids:
            s["path"]=match.group(1)+ids[match.group(2)]
    return revised
def delta(a,b):
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return abs(a-b) if math.isfinite(a) and math.isfinite(b) else math.inf
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        return max((delta(x,y) for x,y in zip(a,b)),default=0)
    return 0 if a==b else math.inf
def resolve_fonts(_page,env):
    return [env["fonts"][name]["family"] for name in PIN["fonts"]]
DIRECT_PDF_PHRASES = {
    "policy-A5": "depends on",
    "tight-mixed-A5": "String deliveryRegionIdentifier",
}


def pdf_vector_content(path):
    # Inspect the export, not the live SVG; do not compare volatile PDF metadata.
    import fitz

    with fitz.open(path) as document:
        require(document.is_pdf and len(document) == 1 and not document.needs_pass,
                "expected one reopenable class PDF")
        page = document[0]
        require(not page.get_image_info(), "native class PDF contains a raster image")
        glyphs = [
            (char["c"], char["origin"], char["bbox"], span["font"], span["size"])
            for block in page.get_text("rawdict")["blocks"] if block["type"] == 0
            for line in block["lines"] for span in line["spans"] for char in span["chars"]
        ]
        vectors = page.get_cdrawings()
        require(glyphs and vectors, "native class PDF lacks text or vector paths")
        return tuple(page.rect), page.get_text(), glyphs, vectors


def verify_direct_pdf(output, available_cases):
    records = {}
    for key, phrase in DIRECT_PDF_PHRASES.items():
        if key not in available_cases:
            continue
        before, after = (output / f"{key}-{phase}.pdf" for phase in ("before", "after"))
        expected = pdf_vector_content(before)
        observed = pdf_vector_content(after)
        require(expected == observed, key + ": direct PDF text, glyphs, sheet or vector paths changed")
        require(phrase in observed[1], key + ": expected spaced phrase not selectable in the PDF")
        records[key] = {
            "nativePdfVectorGeometryAndTextExact": True,
            "searchablePhrase": phrase,
            "glyphs": len(observed[2]),
            "vectorPaths": len(observed[3]),
            "baselinePDFSHA256": sha256(before.read_bytes()).hexdigest(),
            "candidatePDFSHA256": sha256(after.read_bytes()).hexdigest(),
        }
    require(records, "no direct class PDF evidence reopened")
    return records


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--unsafe-adjacency-prior",type=Path,
                   help="also reproduce the crossed mixed-content gap on the old candidate")
    p.add_argument("--adjacency-focus",action="store_true",
                   help="run the ordinary stock A5 and the mixed-content negative only")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--browser",choices=("chromium","webkit"),default="chromium")
    p.add_argument("--strict",action="store_true")
    p.add_argument("--direct-pdf",action="store_true")
    args=p.parse_args()
    args.output.mkdir(exist_ok=False,parents=True)
    cases={"policy-A4":(POLICY,"A4",{}),"policy-A5":(POLICY,"A5",{}),
           "tight-mixed-A5":(MIXED,"A5",{}),"explicit-layout-A5":(POLICY,"A5",{"paperFit":"fixed"}),
           "authored-A5":(AUTHORED,"A5",{}),"no-spaces-control-A5":(WIDTH,"A5",{}),
           "mixed-boundary-A5":(POLICY,"A5",{})}
    if args.adjacency_focus:
        cases={key:cases[key] for key in ("policy-A5","mixed-boundary-A5")}
    rows={}
    with browser_session(strict=args.strict,engine=args.browser) as (context,env,network):
      # RoughJS samples positions on ordinary straight segments when drawing
      # class compartments. Seed rendering in the disposable test page only.
      context.add_init_script(r"""(() => {
        let value=0x6a7e3cfd;
        Math.random=()=>{
          value^=value<<13; value^=value>>>17; value^=value<<5;
          return (value>>>0)/4294967296;
        };
        globalThis.__zgWordGapSeedProof=Math.random();
      })();""")
      variants=[("before",args.baseline),("before-repeat",args.baseline),
                ("after",args.candidate)]
      if args.unsafe_adjacency_prior:
        variants.append(("unsafe-adjacency-prior",args.unsafe_adjacency_prior))
      for version,dist in variants:
        with clean_consumer(context,dist=dist,with_beautiful=False) as page:
          require(page.evaluate("globalThis.__zgWordGapSeedProof") == 0.06971047376282513,
                  "deterministic test seed was not initialized before the native provider")
          faces=resolve_fonts(page,env)
          for key,(source,paper,other) in cases.items():
            if key=="mixed-boundary-A5":
              result=page.evaluate(MIXED_PROVIDER,[source,faces,not args.strict])
            else:
              result=render(page,source,paper=paper,mode="view",allowOverflow=True,
                            availableFonts=faces,allowFontFallback=not args.strict,**other)
            require(result["ok"],key+": native output unavailable")
            require(result["source"]==source,key+": manuscript changed")
            svg=result.pop("svg")
            before_after=f"{key}-{version}"
            (args.output/(before_after+".svg")).write_text(svg)
            page.evaluate("(svg)=>{document.body.style.margin='0';document.body.innerHTML=svg;}",svg)
            page.evaluate("document.fonts.ready")
            geometry=page.evaluate(MEASURE)
            write_json(args.output/(before_after+"-positions.json"),geometry)
            write_json(args.output/(before_after+"-metadata.json"),result)
            if args.direct_pdf and version in ("before","after") and key in DIRECT_PDF_PHRASES:
              require(args.browser=="chromium","only Chromium supports native PDF through this driver")
              page.pdf(path=args.output/(before_after+".pdf"),format=paper,print_background=True)
            rows[version,key]=(svg,result,geometry)
      require(not network,"proof contacted the network")
    results={}
    for key in cases:
      a,repeat,b=rows["before",key],rows["before-repeat",key],rows["after",key]
      base,_=visual_form(a[0])
      require(base==visual_form(repeat[0])[0] and delta(a[2],repeat[2])==0 and
              metadata(a[1],a[0])==metadata(repeat[1],repeat[0]),
              key+": deterministic baseline control is not repeatable")
      candidate,spaces=visual_form(b[0],strip_owned=True)
      require(base==candidate,key+": another SVG effect changed")
      require(metadata(a[1],a[0])==metadata(b[1],b[0]),key+": other runtime metadata changed")
      difference=delta(a[2],b[2])
      require(difference<=0.00005,key+": character advances or painted bounds changed ("+str(difference)+")")
      if key in ("policy-A4","policy-A5","tight-mixed-A5"):
          require(spaces,key+": candidate was not active")
      unchanged_prior=False
      if key=="policy-A5" and args.unsafe_adjacency_prior:
          prior=rows["unsafe-adjacency-prior",key]
          require(visual_form(prior[0])[0]==visual_form(b[0])[0] and
                  metadata(prior[1],prior[0])==metadata(b[1],b[0]) and
                  delta(prior[2],b[2])==0,
                  key+": adjacent-only guard changed normal stock output")
          unchanged_prior=True
      if key=="mixed-boundary-A5":
          require(mixed_boundary(a[0]) is None and mixed_boundary(b[0]) is None,
                  key+": ambiguous inter-run literal text received a marker")
          if args.unsafe_adjacency_prior:
              prior=rows["unsafe-adjacency-prior",key]
              require(mixed_boundary(prior[0])=="preserve",
                      key+": the prior defect did not reproduce")
              require(base==visual_form(prior[0],strip_owned=True)[0],
                      key+": the prior changed more than the exported XML hint")
      results[key]={"insertedWordGapMarkers":len(spaces),"maxAdvanceOrBoxDeltaCssPx":difference,
                    "baseReplayedWholeSvg":True,"stockExactToPreGuard":unchanged_prior,
                    "prospective":spaces,"paperFit":a[1].get("fits"),
                    **({"mixedLiteralSurvived":True,"crossedGapProtected":True,
                        "unsafePriorReproduced":bool(args.unsafe_adjacency_prior)}
                       if key=="mixed-boundary-A5" else {})}
    direct_pdfs = verify_direct_pdf(args.output, cases) if args.direct_pdf else None
    write_json(args.output/"receipt.json",{"environment":env,"results":results,
      "baseSha256":sha256((args.baseline/"zugumi.js").read_bytes()).hexdigest(),
      "candidateSha256":sha256((args.candidate/"zugumi.js").read_bytes()).hexdigest(),
      "completeAcceptance":False,
      **({"nativePdfReadback":direct_pdfs} if direct_pdfs is not None else {})})
    print(args.browser,len(results),"class SVG word gap/advance cases passed")
if __name__=="__main__":
    main()
