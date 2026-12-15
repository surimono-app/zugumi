"""Matched composite state title proof; not complete release acceptance."""
import argparse
import math
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from browser_env import PIN,browser_session,clean_consumer,render,write_json

POSITIVE=(ROOT/"fixtures/state-refinement-cases/state-compact-nested-control.mmd").read_text()
SECOND=(ROOT/"fixtures/native-refinement-cases/native-state-nested.mmd").read_text()
AUTHOR=POSITIVE+'\n classDef emphasis fill:#fff4dc,stroke:#6c4e16,color:#151403\n class Preparation emphasis\n'
FLAT="stateDiagram-v2\n state Review\n [*] --> Review\n Review --> [*]"
SKIPS={"fixed-a5","authored-a5","flat-a5","healthy-a5","explicit-padding-a5","other-nested-a5"}
CASES=[
 ("nested-a5",POSITIVE,"A5",{}),("nested-a4",POSITIVE,"A4",{}),
 ("other-nested-a5",SECOND,"A5",{}),("fixed-a5",POSITIVE,"A5",{"paperFit":"fixed"}),
 ("authored-a5",AUTHOR,"A5",{}),("flat-a5",FLAT,"A5",{}),
 ("healthy-a5",POSITIVE,"A5",{}),("explicit-padding-a5",POSITIVE,"A5",{"appearance":{"paddingPt":9}}),
]


def require(condition,detail):
    if not condition:
        raise ValueError(detail)


def canonical(raw):
    root=ET.fromstring(raw)
    ids={e.attrib["id"]:f"node-{n}" for n,e in enumerate(root.iter()) if "id" in e.attrib}
    def value(s):
        for old,new in ids.items():
            s=re.sub(r"(?<![\w-])"+re.escape(old)+r"(?![\w-])",new,s)
        return s
    def tree(e):
        return e.tag, sorted((k,value(v)) for k,v in e.attrib.items()), value(e.text or ""), value(e.tail or ""), [tree(item) for item in e]
    return tree(root)


def title_group(root):
    return next(e for e in root.iter() if e.get("class")=="cluster-label")


def proven_delta(before, after):
    a,b=ET.fromstring(before),ET.fromstring(after)
    prior,new=title_group(a),title_group(b)
    x1,y1=map(float,re.findall(r"-?\d+(?:\.\d+)?",prior.get("transform","")))
    x2,y2=map(float,re.findall(r"-?\d+(?:\.\d+)?",new.get("transform","")))
    require(x1==x2 and 0<y2-y1<=8,"expected the single existing title to shift vertically")
    new.set("transform",prior.attrib["transform"])
    require(canonical(before)==canonical(ET.tostring(b,encoding="unicode")),
            "something other than the stock title's vertical translation changed")
    return {"titleShiftCssPx":y2-y1}


INK="""() => {
   const svg=document.querySelector('svg'), m=svg.getScreenCTM().inverse();
   const g=[...svg.querySelectorAll('.statediagram-cluster')].find(e=>e.querySelector('.cluster-label text'));
   const label=g.querySelector('.cluster-label text'), outer=g.querySelector('rect.outer'), inner=g.querySelector('rect.inner');
   const top=outer.getBoundingClientRect(), bottom=inner.getBoundingClientRect();
   const borderTop=new DOMPoint(top.left,top.top).matrixTransform(m).y+parseFloat(getComputedStyle(outer).strokeWidth)/2;
   const borderBottom=new DOMPoint(bottom.left,bottom.top).matrixTransform(m).y-parseFloat(getComputedStyle(inner).strokeWidth)/2;
   const st=getComputedStyle(label);
   const c=document.createElement('canvas').getContext('2d');
   c.font=[st.fontStyle,st.fontWeight,st.fontSize,st.fontFamily].join(' ');
   c.textBaseline="alphabetic";
   const glyph=c.measureText(label.textContent);
   if(Math.abs(glyph.width-label.getComputedTextLength())>.10) throw Error("unverified actual font run");
   const start=label.getStartPositionOfChar(0), matrix=m.multiply(label.getScreenCTM());
   const upper=new DOMPoint(start.x,start.y-glyph.actualBoundingBoxAscent).matrixTransform(matrix).y;
   const lower=new DOMPoint(start.x,start.y+glyph.actualBoundingBoxDescent).matrixTransform(matrix).y;
   const left=new DOMPoint(top.left,top.top).matrixTransform(m).x;
   const right=new DOMPoint(top.right,top.top).matrixTransform(m).x;
   const topEntry=[...svg.querySelectorAll("path[marker-end]")].filter(path=>!path.closest("defs")).some(path=>{
     const end=path.getPointAtLength(path.getTotalLength()).matrixTransform(path.getScreenCTM()).matrixTransform(m);
     return Math.abs(end.y-borderTop)<1 && end.x>left+2 && end.x<right-2;
   });
   return {upper:upper-borderTop, lower:borderBottom-lower, topEntry};
}"""

# A provider may return valid but non-stock SVG. Exercise the live sanitizer
# path with both benign and adversarial input, not a layout planner mock.
PROVIDER=r"""async ([source,fonts,allowFallback,variant]) => {
   const real=globalThis.mermaid;
   const provider=new Proxy(real,{
     get(target,key) {
       if(key!=="render") return target[key];
       return async (...args)=>{
         const diagram=await target.render(...args);
         const op=new DOMParser().parseFromString(diagram.svg,"image/svg+xml");
         const title=op.querySelector("g.cluster-label");
         const ns="http://www.w3.org/2000/svg";
         const make=(name,attrs)=> {
           const item=op.createElementNS(ns,name);
           for(const [k,v] of Object.entries(attrs)) item.setAttribute(k,v);
           return item;
         };
         if(variant==="healthy-a5") {
           const raw=title.getAttribute("transform");
           const parts=raw.match(/translate\(([^,]+),\s*([^\)]+)\)/);
           title.setAttribute("transform","translate("+parts[1]+", "+(Number(parts[2])+3)+")");
         } else if(variant==="painted-title-a5") {
           title.querySelector("text").after(make("circle",{
             "cx":65,"cy":6,"r":3,"fill":"#e21b54","data-state-canary":"painted-title"
           }));
         } else if(variant==="thick-obstacle-a5") {
           // The center line is three pixels below the moved ink. Its actual
           // twelve-pixel paint starts at y=25 and would cover that ink.
           op.documentElement.append(make("path",{
             d:"M100 31 H177",fill:"none",stroke:"#445566","stroke-width":"12",
             "data-state-canary":"thick-obstacle"
           }));
         } else if(variant==="unmeasurable-use-a5") {
           const prototype=make("path",{id:"proof-used-obstacle",
             d:"M100 36 H177",fill:"none",stroke:"#445566","stroke-width":"22"});
           op.querySelector("defs").append(prototype);
           op.documentElement.append(make("use",{
             href:"#proof-used-obstacle","data-state-canary":"opaque-use"
           }));
         } else if(variant==="transformed-divider-a5") {
           const divider=op.querySelector(".statediagram-cluster > rect.inner");
           for(const attr of ["y","height"]) {
             divider.setAttribute(attr,String(Number(divider.getAttribute(attr))/12));
           }
           divider.setAttribute("transform","scale(1 12)");
           divider.setAttribute("data-state-canary","scaled-divider");
         } else if(variant==="filtered-obstacle-a5") {
           // The isolated filter has only local SVG content. Its shadow
           // extends past the source path's own geometric rectangle.
           const filter=make("filter",{id:"proof-filtered-obstacle",
             filterUnits:"userSpaceOnUse",x:82,y:20,width:110,height:60});
           filter.append(make("feDropShadow",{
             dx:0,dy:-10,stdDeviation:1,"flood-color":"#445566"
           }));
           op.querySelector("defs").append(filter);
           op.documentElement.append(make("path",{
             d:"M100 37 H177",fill:"none",stroke:"#445566","stroke-width":"2",
             filter:"url(#proof-filtered-obstacle)","data-state-canary":"filtered"
           }));
         } else {
           const svg=op.documentElement;
           const id="proof-oversize-marker";
           const stock=svg.querySelector("marker[id]");
           const marker=make("marker",{
             id,refX:10,refY:65,markerWidth:22,markerHeight:85,
             markerUnits:"userSpaceOnUse",orient:0,"data-state-canary":"oversize-definition"
           });
           marker.append(make("path",{d:"M9,0 L14,0 L14,80 L9,80 Z",fill:"#e21b54"}));
           const carrier=make("path",{
             d:"M127,100 L127,66 L147,75",id:"proof-marker-carrier",
             fill:"none",stroke:"#445566","data-state-canary":variant
           });
           if (variant==="css-marker-end-a5") {
             // This deliberately has no XML marker attribute at all.
             carrier.setAttribute("style","marker-end: url(#"+id+")");
           } else if (variant==="midpoint-marker-a5") {
             carrier.setAttribute("marker-mid","url(#"+id+")");
           } else if (variant==="css-midpoint-marker-a5") {
             carrier.setAttribute("style","marker-mid: url(#"+id+")");
           } else if (variant==="computed-marker-override-a5") {
             carrier.setAttribute("marker-end","url(#"+stock.id+")");
             carrier.setAttribute("style","marker-end: url(#"+id+")");
           } else {
             carrier.setAttribute("marker-end","url(#"+id+")");
           }
           stock.parentElement.append(marker);
           svg.append(carrier);
         }
         return {...diagram,svg:new XMLSerializer().serializeToString(op)};
       };
     }
   });
   return Zugumi.renderDiagram({
     mermaid:provider, source, theme:Zugumi.builtinThemes.sumikei, engine:"print",
     mode:"proof", paper:Zugumi.paperPreset("A5"), availableFonts:fonts,
     allowFontFallback:allowFallback
   });
}"""


ADVERSARIAL={
    "painted-title-a5": None,
    "css-marker-end-a5": "marker-end",
    "midpoint-marker-a5": "marker-mid",
    "css-midpoint-marker-a5": "marker-mid",
    "computed-marker-override-a5": "marker-end",
    "unknown-marker-end-a5": "marker-end",
}

EFFECTS={
    "thick-obstacle-a5": "thick-obstacle",
    "unmeasurable-use-a5": "opaque-use",
    "filtered-obstacle-a5": "filtered",
}


TRANSFORMS={
    "transformed-divider-a5": "scaled-divider",
}


def paint_canary(raw,name):
    root=ET.fromstring(raw)
    probe=next(e for e in root.iter() if e.get("data-state-canary")==
               (EFFECTS|TRANSFORMS)[name])
    if name=="transformed-divider-a5":
        return (probe.tag.endswith("}rect") and probe.get("class")=="inner" and
                probe.get("stroke-width")=="1px" and
                probe.get("transform")=="scale(1 12)" and
                abs(float(probe.get("y"))*12-31)<0.000001 and
                abs(float(probe.get("height"))*12-301)<0.000001)
    if name=="thick-obstacle-a5":
        return (probe.get("d")=="M100 31 H177" and
                probe.get("stroke-width") in ("12","12px"))
    refs={e.get("id"):e for e in root.iter() if "id" in e.attrib}
    if name=="unmeasurable-use-a5":
        prototype=refs[probe.get("href").removeprefix("#")]
        return (probe.tag.endswith("}use") and prototype.get("d")=="M100 36 H177" and
                prototype.get("stroke-width") in ("22","22px"))
    filtered=refs[probe.get("filter").removeprefix("url(#").removesuffix(")")]
    shadow=next(iter(filtered))
    return (probe.get("d")=="M100 37 H177" and filtered.tag.endswith("}filter") and
            shadow.tag.endswith("}feDropShadow") and shadow.get("dy")=="-10")


def observed_canary(raw, name):
    if name in EFFECTS or name in TRANSFORMS:
        return paint_canary(raw,name)
    root=ET.fromstring(raw)
    if name=="painted-title-a5":
        return any(e.tag.endswith("}circle") and e.get("r")=="3" and
                   e.get("data-state-canary")=="painted-title" for e in title_group(root).iter())
    carrier=next(e for e in root.iter() if e.get("data-state-canary")==name)
    marker=next(e for e in root.iter() if e.get("data-state-canary")=="oversize-definition")
    box=next(iter(marker))
    # The cited endpoints lie below the shifted title body and are missed
    # by its shaft envelope. The 65px painted protrusion enters the band.
    return (carrier.get(ADVERSARIAL[name])==f"url(#{marker.get('id')})" and
            carrier.get("d")=="M127,100 L127,66 L147,75" and
            box.get("d")=="M9,0 L14,0 L14,80 L9,80 Z" and
            marker.get("markerUnits")=="userSpaceOnUse" and
            marker.get("refY")=="65" and marker.get("orient")=="0")


def normalize_carrier_sample(result, raw, name):
    """Only the known synthetic carrier's post-render measurement path varies."""
    import copy

    if name not in ADVERSARIAL or ADVERSARIAL[name] is None:
        return result
    nodes=list(ET.fromstring(raw).iter())
    carriers=[e for e in nodes if e.get("data-state-canary")==name]
    require(len(carriers)==1,name+": synthetic carrier is missing or ambiguous")
    marker_carrier_id=carriers[0].get("id","")
    require(re.fullmatch(r"zg-[a-z0-9]+-\d+-\d+",marker_carrier_id) and
            sum(e.get("id")==marker_carrier_id for e in nodes)==1,
            name+": synthetic SVG carrier ID is not unique and renderer generated")
    value=copy.deepcopy(result)
    samples=[s for s in value.get("placement",{}).get("samples",[])
             if s.get("path")=="svg.rule."+marker_carrier_id]
    require(len(samples)==1,name+": result path does not uniquely refer to its own live SVG carrier")
    samples[0]["path"]="svg.rule.synthetic-marker-carrier"
    return value


def adversarial_result(name, before, after, prior=None):
    require(all(row["svg"] and observed_canary(row["svg"],name)
                for row in [before, after]+([prior] if prior else [])),
            name+": canary was not painted by the native SVG")
    result=normalize_carrier_sample(before["result"],before["svg"],name)
    require(result==normalize_carrier_sample(after["result"],after["svg"],name),
            name+": custom visual metadata changed")
    require(canonical(before["svg"])==canonical(after["svg"]),
            name+": repair moved non-stock paint")
    proof={"same":True,"observedAdversarialInk":True,
           "generatedSampleReferenceBoundToSvgCarrier":ADVERSARIAL.get(name) is not None}
    if prior:
        require(result==normalize_carrier_sample(prior["result"],prior["svg"],name),
                name+": unhardened candidate metadata differed")
        proof["priorIncorrectShift"]=proven_delta(before["svg"],prior["svg"])
    return proof


def actual_fonts(_page,meta):
    return [meta["fonts"][name]["family"] for name in PIN["fonts"]]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",required=True,type=Path)
    parser.add_argument("--candidate",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--unsafe-prior",type=Path,help="Record the old bug with the original title-only fix")
    parser.add_argument("--marker-only-prior",type=Path,help="Record the obstacle-ink bug after just the marker guard")
    parser.add_argument("--no-band-prior",type=Path,help="Record the unprojected band border on a custom divider")
    parser.add_argument("--browser",default="chromium",choices=("chromium","webkit"))
    parser.add_argument("--strict",action="store_true")
    args=parser.parse_args()
    args.output.mkdir(exist_ok=False,parents=True)
    rows={}
    with browser_session(strict=args.strict,engine=args.browser) as (context,meta,network):
      versions=[("before",args.baseline),("after",args.candidate)]
      if args.unsafe_prior:
          versions.append(("unsafe-prior",args.unsafe_prior))
      if args.marker_only_prior:
          versions.append(("marker-only-prior",args.marker_only_prior))
      if args.no_band_prior:
          versions.append(("no-band-prior",args.no_band_prior))
      for version,dist in versions:
       with clean_consumer(context,dist=dist) as page:
        available=actual_fonts(page,meta)
        cases=[(name,POSITIVE,"A5",{}) for name in ADVERSARIAL]
        if version=="marker-only-prior":
            cases=[(name,POSITIVE,"A5",{}) for name in EFFECTS]
        elif version=="no-band-prior":
            cases=[(name,POSITIVE,"A5",{}) for name in TRANSFORMS]
        elif version!="unsafe-prior":
            cases=CASES+cases+[(name,POSITIVE,"A5",{}) for name in EFFECTS|TRANSFORMS]
        for name,source,paper,options in cases:
            result=page.evaluate(PROVIDER,[source,available,not args.strict,name]) if name=="healthy-a5" or name in ADVERSARIAL or name in EFFECTS or name in TRANSFORMS else render(
              page,source,paper=paper,mode="proof",availableFonts=available,allowFontFallback=not args.strict,**options)
            svg=result.pop("svg",None)
            row={"result":result,"svg":svg}
            write_json(args.output/f"{name}-{version}.json",result)
            if svg:
                (args.output/f"{name}-{version}.svg").write_text(svg)
            if name in ADVERSARIAL or name in EFFECTS or name in TRANSFORMS:
                require(result["ok"] and result["fits"] and result["source"]==source,"custom native proof did not fit: "+name)
                require(svg and observed_canary(svg,name),"adversarial ink did not reach serialized SVG: "+name)
            elif name not in SKIPS or name in ("healthy-a5","other-nested-a5"):
                require(result["ok"] and result["fits"] and result["source"]==source,"proof did not fit: "+name)
                page.evaluate("(svg)=>{document.body.innerHTML=svg;}",svg)
                page.evaluate("document.fonts.ready")
                row["ink"]=page.evaluate(INK)
                if name=="nested-a5":
                    page.locator("svg").screenshot(path=args.output/f"{name}-{version}.png")
            rows[version,name]=row
      require(not network, "external browser requests")
    out={}
    for name,*_ in CASES:
        a,b=rows["before",name],rows["after",name]
        require(a["result"]==b["result"],name+": physical or native metadata changed")
        if name not in SKIPS:
            require(a["ink"]["upper"]<0 and min(b["ink"]["upper"],b["ink"]["lower"])>3,name+": measured before/after clearance is not proved")
            out[name]=proven_delta(a["svg"],b["svg"])
            out[name].update({"before":a["ink"],"after":b["ink"]})
        else:
            require((a["svg"] is None)==(b["svg"] is None),name+": rendering success changed")
            if a["svg"]:
                require(canonical(a["svg"])==canonical(b["svg"]),name+": protected SVG changed")
            if name=="healthy-a5":
                require(a["ink"]==b["ink"] and a["ink"]["upper"]>2,name+": not a healthy source control")
            if name=="other-nested-a5":
                require(a["ink"]==b["ink"] and a["ink"]["upper"]<0,name+": occupied control did not demonstrate a guarded overlap")
                require(a["ink"]["topEntry"],name+": protected top entry not reproduced")
            out[name]={"same":True,**({"ink":a["ink"]} if "ink" in a else {})}
    for name in ADVERSARIAL:
        out[name]=adversarial_result(name,rows["before",name],rows["after",name],
                                     rows.get(("unsafe-prior",name)))
    for name in EFFECTS:
        out[name]=adversarial_result(name,rows["before",name],rows["after",name],
                                     rows.get(("marker-only-prior",name)))
    for name in TRANSFORMS:
        out[name]=adversarial_result(name,rows["before",name],rows["after",name],
                                     rows.get(("no-band-prior",name)))
    write_json(args.output/"receipt.json",{"environment":meta,"areas":out,"completeReleaseAcceptance":False})


if __name__=="__main__":
    main()
