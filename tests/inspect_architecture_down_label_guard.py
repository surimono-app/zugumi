"""Pinned actual consumer verification of the stock architecture label and guard."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from browser_env import browser_session, clean_consumer
from verify_rc24 import canonical_svg_signature

CASES = ("stock", "use", "registered-same", "registered", "rounded", "expanded-marker", "descendant-opacity")
RENDER = r"""async ({source,caseName}) => {
 const ns='http://www.w3.org/2000/svg', real=mermaid, trace={xWrites:0,rollbacks:0,opacityDuringWrite:[],mutant:false};
 const bind=Element.prototype.setAttribute,nativeStyle=window.getComputedStyle;
 if(caseName==='css-d'){
   window.getComputedStyle=function(elem,pseudo){
     const css=nativeStyle.call(this,elem,pseudo);
     if(!trace.effectiveD && elem.matches?.('path.edge[id$="-L_primary_replica_0"]') &&
        elem.getRootNode() instanceof ShadowRoot) {
       const n=elem.getTotalLength();
       const [start,quarter,mid,end]=[0,.25,.5,1].map(f=>elem.getPointAtLength(n*f));
       trace.effectiveD={
         syntax:CSS.supports('d','path("M 0 0 L 1 1")'),
         computed:css.getPropertyValue('d').trim(),
         quarterLaterality:Math.abs(quarter.x-start.x),
         midpointLaterality:Math.abs(mid.x-start.x),
         endpointLaterality:Math.abs(end.x-start.x),
         excessLength:n-(end.y-start.y),
       };
     }
     return css;
   };
 }

 const snapshot=node=>{const s=getComputedStyle(node);return [s.fontFamily,s.fillOpacity,s.visibility]};
 const create=(tag,properties={})=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(properties))e.setAttribute(k,String(v));return e};
 // The provider stays genuine; only this named adversarial scenario changes
 // its actual emitted SVG locally. It is never used to emulate stock success.
 const provider={...real,render:async (...args)=>{
   const result=await real.render(...args);
   if(caseName==='stock'||caseName.startsWith('registered'))return result;
   const svg=new DOMParser().parseFromString(result.svg,'image/svg+xml').documentElement;
   const target=svg.querySelector('g.architecture-service[id$="-service-primary"]');
   const outer=target?.querySelector('tspan.text-outer-tspan');
   const inner=outer?.querySelector('tspan.text-inner-tspan');
   const frame=svg.querySelector('rect.node-bkg[id$="-group-data"]');
   const route=svg.querySelector('path.edge[id$="-L_primary_replica_0"]');
   if(!target||!outer||!inner||!frame||!route)throw Error('provider witness missing');
   if(caseName==='use'){
     const def=create('defs'), id=svg.id+'-canary-rectangle';
     def.append(create('rect',{id,x:119,y:8,width:25,height:11,fill:'black'}));
     svg.prepend(def);svg.append(create('use',{id:svg.id+'-canary-use',href:'#'+id}));
     trace.mutant=svg.querySelector("use")?.getAttribute("href")==='#'+id;
   }
   if(caseName==='rounded'){
     frame.setAttribute('rx','25'); frame.setAttribute('ry','25');
     trace.mutant=frame.rx.baseVal.value===25;
   }
   if(caseName==='expanded-marker'){
     const def=create('defs'), id=svg.id+'-canary-marker';
     const marker=create('marker',{id,markerWidth:27,markerHeight:24,refX:2,refY:2,orient:'auto'});
     marker.append(create('path',{d:'M0 0L16 2L0 8 Z',fill:'black'}));
     def.append(marker);svg.prepend(def);
     route.setAttribute('marker-start','url(#'+id+')');
     trace.mutant=route.getAttribute('marker-start').includes(id);
   }
   if(caseName==='css-d'){
     const coords=route.getAttribute('d').match(/-?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?/ig).map(Number);
     const [x,y,u,mid,v,bottom]=coords;
     const half=(mid-y)/3, lower=(bottom-mid)/3, cx=x+0.72;
     if(coords.length!==6||Math.abs(x-u)>0.0001||Math.abs(x-v)>0.0001||!(y<mid&&mid<bottom))
       throw Error('The real provider did not supply the vertical three-point shaft');
     // Same start/mid/end and near-identical length: endpoint sampling is insufficient.
     const effective='M '+x+' '+y+' C '+cx+' '+(y+half)+' '+cx+' '+(mid-half)+' '+x+' '+mid+
         ' C '+cx+' '+(mid+lower)+' '+cx+' '+(bottom-lower)+' '+x+' '+bottom;
     const style=create('style');
     style.textContent='path.edge[id$="-L_primary_replica_0"]{d:path("'+effective+'")!important}';
     svg.append(style);
     trace.mutant=style.textContent.includes('C ');
   }
   if(caseName==='descendant-opacity'){
     const style=create('style');
     style.textContent='g.architecture-service[id$="-service-primary"] tspan.text-outer-tspan[x]:not([x="0"]) > tspan.text-inner-tspan{fill-opacity:0!important}';
     svg.append(style);
     trace.mutant=svg.querySelectorAll('style').length>=2;
   }
   return {...result,svg:new XMLSerializer().serializeToString(svg)};
 }};
 let registered;
 if(caseName.startsWith('registered')){
   const local=caseName==='registered-same'?'Noto Sans CJK JP':'Noto Serif CJK JP';
   registered=new FontFace('Noto Sans CJK JP',"local('"+local+"')");
   // System local() loading differs by environment. Both registering and
   // selecting a loaded face are reflected in the returned witness data.
   try{await registered.load();}catch(e){trace.fontLoadError=String(e);}
   document.fonts.add(registered);
   trace.mutant=document.fonts.has(registered);
   trace.registration=registered.status;
 }
 Element.prototype.setAttribute=function(name,value){
   const observed=name==='x' && this.matches?.('tspan.text-outer-tspan') &&
     this.closest('g.architecture-service[id$="-service-primary"]') &&
     this.getRootNode() instanceof ShadowRoot;
   const prior=observed?this.getAttribute('x'):null;
   bind.call(this,name,value);
   if(observed&&prior==='0'&&Number(value)>15){
     trace.xWrites++;
     trace.opacityDuringWrite.push(getComputedStyle(this.firstElementChild).fillOpacity);
   }
   if(observed&&Number(prior)>15&&String(value)==='0')trace.rollbacks++;
 };
 try {
   const a=await Zugumi.renderDiagram({source,engine:'print',mode:'view',mermaid:provider,theme:Zugumi.builtinThemes.sumikei,
      paper:Zugumi.paperPreset("A5"),allowOverflow:true,availableFonts:['Noto Sans CJK JP'],
      allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt']});
   if(!a.ok)return {ok:false,trace,diagnostics:a.diagnostics};
   const output=new DOMParser().parseFromString(a.svg,'image/svg+xml').documentElement;
   const t=[...output.querySelectorAll('g.architecture-service text')].find(n=>n.textContent==='Primary');
   const row=t?.querySelector('tspan.text-outer-tspan');
   const child=row?.querySelector('tspan.text-inner-tspan');
   const frame=[...output.querySelectorAll('g.architecture-groups > rect')].find(n=>Number(n.getAttribute('x'))>0);
   return {ok:true,trace,sourcePreserved:a.source===source,svg:a.svg,x:row?.getAttribute('x'),
     fillOpacity:child?.getAttribute('fill-opacity')||t?.getAttribute('fill-opacity')||'1',
     hasUse:!!output.querySelector('use'),hasMarker:!!output.querySelector('marker'),
     liveFont:child?.getAttribute('font-family')||t?.getAttribute('font-family'),
     rounded:frame?.getAttribute('rx')==='25',fits:a.fits,diagnostics:a.diagnostics};
 } finally {
   Element.prototype.setAttribute=bind;
   window.getComputedStyle=nativeStyle;
   if(registered)document.fonts.delete(registered);
 }
}"""


def sha(data):
    return sha256(data).hexdigest()


def run(args):
    args.output.mkdir(parents=True,exist_ok=False)
    source=(ROOT/"fixtures/quality-cases/architecture-replica.mmd").read_text()
    report={"sourceSHA256":sha(source.encode()),"cases":{},"environment":{},"coreSHA256":{
        name:sha((d/"zugumi.js").read_bytes()) for name,d in (("prior",args.prior),("candidate",args.dist))
    }}
    if args.css_prior:
        report["coreSHA256"]["cssPrior"]=sha((args.css_prior/"zugumi.js").read_bytes())
    errors=[]
    for engine in ("chromium","webkit"):
        with browser_session(engine=engine,strict=True,dpr=2) as (ctx,env,net):
            report["environment"][engine]=env
            entries={}
            for phase,dist in (("prior",args.prior),("candidate",args.dist)):
                with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    for name in CASES:
                        r=page.evaluate(RENDER,{"source":source,"caseName":name})
                        svg=r.pop("svg",None)
                        if svg:
                            path=args.output/f"{engine}-{phase}-{name}.svg"
                            path.write_text(svg)
                            r["svgSHA256"]=sha(svg.encode())
                            r["svgFile"]=path.name
                        entries[phase,name]=r
                        report["cases"].setdefault(engine+"-"+name,{})[phase]=r
                        print(engine,phase,name,r.get("x"),r["trace"],r.get("diagnostics"),flush=True)
            for name in CASES:
                a,b=[entries[phase,name] for phase in ("prior","candidate")]
                assert a["ok"] and b["ok"] and a["sourcePreserved"] and b["sourcePreserved"], (engine,name,a,b)
                if name=="stock":
                    assert 15<float(a["x"])<40 and 15<float(b["x"])<40
                else:
                    assert a["trace"]["mutant"] and b["trace"]["mutant"] and b["x"]=="0",(engine,name,a,b)
                if name=="use":
                    assert a["hasUse"] and b["hasUse"] and float(a["x"])>15
                if name=="expanded-marker":
                    assert a["hasMarker"] and b["hasMarker"]
                if name=="rounded":
                    assert a["rounded"] and b["rounded"]
                if name.startswith("registered"):
                    assert a["trace"]["registration"]==b["trace"]["registration"]=="loaded"
                if name=="descendant-opacity":
                    assert a["trace"]["xWrites"]==1 and a["trace"]["rollbacks"]==0 and a["trace"]["opacityDuringWrite"]==["0"]
                    assert a["fillOpacity"]=="0"
                    assert b["trace"]["xWrites"]==1 and b["trace"]["rollbacks"]==1 and b["trace"]["opacityDuringWrite"]==["0"]
                    assert b["fillOpacity"]=="1"
                    control=entries["candidate","stock"]
                    raw=(args.output/b["svgFile"]).read_text()
                    stock=(args.output/control["svgFile"]).read_text()
                    # The normalized muted stylesheet is no longer present; the
                    # sole allowed difference against stock is the held x=0.
                    import re
                    undo=re.sub(r'(x=")[0-9.]+(" y="-0\.1em" dy="1\.1em")',r'\g<1>0\2',stock)
                    assert canonical_svg_signature(raw)==canonical_svg_signature(undo)
            if args.css_prior:
                rows={}
                for phase,dist in (("before",args.css_prior),("candidate",args.dist)):
                    with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                        page.on('pageerror',lambda e:errors.append(str(e)))
                        record=page.evaluate(RENDER,{"source":source,"caseName":"css-d"})
                        svg=record.pop("svg",None)
                        assert record["ok"] and record["sourcePreserved"] and svg
                        out=args.output/f"{engine}-effective-d-{phase}.svg"
                        out.write_text(svg)
                        record["svgSHA256"]=sha(svg.encode())
                        rows[phase]=record
                exact=[r["trace"]["effectiveD"] for r in rows.values()]
                assert exact[0]==exact[1] and all(r["trace"]["mutant"] for r in rows.values()),exact
                effect=exact[0]
                if effect["quarterLaterality"] > 0.3:
                    assert effect["syntax"] and " C " in effect["computed"],effect
                    assert effect["midpointLaterality"]<.015 and effect["endpointLaterality"]<.015 and abs(effect["excessLength"])<.04,effect
                    assert float(rows["before"]["x"])>15 and rows["candidate"]["x"]=="0",rows
                    assert rows["candidate"]["trace"]["xWrites"]==0
                    classification="live-curved-override-refused"
                else:
                    assert effect["quarterLaterality"]<.001 and not effect["syntax"] and effect["computed"] in ("","none"),effect
                    assert (float(rows["candidate"]["x"])>15 and float(rows["before"]["x"])>15
                            and rows["candidate"]["trace"]["rollbacks"]==0),rows
                    classification="unsupported-no-effect-not-a-refusal"
                report.setdefault("effectiveD",{})[engine]={"status":classification,**rows}
                print(engine,"css-d",classification,effect,flush=True)
            assert not net and not errors, (net,errors)
    (args.output/"guard-receipt.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("prior","dist","output"):cli.add_argument("--"+key,type=Path,required=True)
    cli.add_argument("--css-prior",type=Path,help="prior bundle that sampled only start, mid, and end")
    run(cli.parse_args())
