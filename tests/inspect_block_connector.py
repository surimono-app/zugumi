"""Collect full sheets and isolated arrow layers in a locked offline browser."""
import argparse
import io
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import block_connector_receipts as receipt
from block_connector_pixels import DPR, difference
from browser_env import browser_session, clean_consumer

RENDER = """async ({source, paper, settings}) => {
  const sheet = Zugumi.paperPreset(paper);
  const {widthPt=sheet.widthPt, plannedScale=1, ...options} = settings;
  const req = {source,engine:'print',theme:Zugumi.builtinThemes.sumikei,mermaid,
    paper:{...sheet,widthPt,plannedScale}, paperFit:'auto',mode:'proof', allowFontFallback:true,
    allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt'],
    ...options};
  const r = await Zugumi.renderDiagram(req);
  if (!r.ok || r.source!==source || r.engine!=='print') throw Error(JSON.stringify(r.diagnostics));
  return {svg:r.svg,source:r.source,settings,paperPt:[widthPt,sheet.heightPt],
    plannedScale:r.placement.plannedScale,totalScale:r.placement.totalScale,
    widthPt:r.placement.after.widthPt,heightPt:r.placement.after.heightPt,
    fits:r.fits,diagnostics:r.diagnostics,version:Zugumi.version};
}"""

# Resolve only the paint primitives in the two manuscript SVGs. The reader
# independently derives route positions and shape dimensions from the XML.
MEASURE = """({labels,edges}) => {
  const root=document.documentElement;
  const paints=[...root.querySelectorAll('path,line,polygon,polyline,circle,ellipse,rect,image,use,text,foreignObject')]
    .filter(el=>!el.closest('marker,defs,clipPath,mask,pattern,symbol'));
  const nodes=[...root.querySelectorAll('g.node')];
  const paths=[...root.querySelectorAll('path[data-edge=true]')];
  const shapes={}, raw={};
  const rect=el=>{const b=el.getBoundingClientRect();return [b.x,b.y,b.width,b.height]};
  const sizes=[];
  for(const [id,label] of Object.entries(labels)){
    const matches=nodes.filter(el=>el.textContent.trim()===label);
    if(matches.length!==1)throw Error('Nonunique node: '+id);
    const el=matches[0], shape=el.querySelector(':scope > .basic'), text=el.querySelector('text');
    shapes[id]=shape;
    raw[id]={shape:rect(shape),text:rect(text)};
    const m=text.getScreenCTM();
    sizes.push(parseFloat(getComputedStyle(text).fontSize)*Math.hypot(m.c,m.d)*.75);
  }
  if(nodes.length!==Object.keys(labels).length || paths.length!==edges.length ||
     !paths.every((p,i)=>p.getAttribute('data-id').endsWith('-'+edges[i].join('-'))))throw Error('Edge or node count/order');
  const orig=paints.map(el=>el.getAttribute('style'));
  window.blockLayer=([mode,key])=>paints.forEach((el,i)=>{
    if(orig[i]===null)el.removeAttribute('style');else el.setAttribute('style',orig[i]);
    const shape=el===shapes[key];
    const edge=el===paths[key];
    const keep=mode==='original'||el.matches('[data-zg-role=paper]')||(mode==='without'&&!edge)||
      (['node','nodePaint'].includes(mode)&&shape)||(['shaft','marker'].includes(mode)&&edge);
    if(!keep)el.style.setProperty('opacity','0','important');
    if(['node','nodePaint'].includes(mode)&&shape){
      el.style.setProperty('fill','black','important');
      if(mode==='node')el.style.setProperty('stroke','none','important');
    }
    if(mode==='marker'&&edge)el.style.setProperty('stroke','transparent','important');
    if(mode==='shaft'&&edge)el.style.setProperty('marker-end','none','important');
  });
  const [x,y,w,h]=rect(root);
  if(x!==0||y!==0||w>innerWidth||h>innerHeight)throw Error('Cannot capture whole intrinsic SVG');
  return {clip:{x,y,width:Math.ceil(w),height:Math.ceil(h)},raw,minPt:Math.min(...sizes)};
}"""


def capture_layers(page, folder, row, case):
    labels, edges = receipt.CASES[case][2:]
    measured = page.evaluate(MEASURE, dict(labels=labels,edges=edges))
    clip = measured.pop("clip")
    row.update(measured,dpr=DPR,edges=[])

    def capture(mode, key=None):
        page.evaluate("args => window.blockLayer(args)", [mode,key])
        data = page.screenshot(clip=clip,scale="device",animations="disabled")
        return Image.open(io.BytesIO(data)).convert("RGB")

    def save_png(image, path, layer, box, edge=None):
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("blockWitness",json.dumps(receipt.binding(row,layer,box,edge),sort_keys=True))
        image.save(path,pnginfo=metadata)

    original = capture("original")
    save_png(original,folder/"original-4x.png","full",[0,0,*original.size])
    blank = capture("blank")
    shapes = {k:capture("node",k) for k in labels}
    painted = {k:capture("nodePaint",k) for k in labels}
    for i,(a,b) in enumerate(edges):
        layers = dict(original=original,background=blank,without=capture("without",i),
                      shaft=capture("shaft",i),marker=capture("marker",i),start=shapes[a],end=shapes[b])
        third = blank
        for k,img in painted.items():
            if k not in (a,b):
                third = ImageChops.darker(third,img)
        layers["third"] = third
        bounds = [difference(layers[k],blank).getbbox() for k in ("shaft","marker","start","end")]
        receipt.check(all(bounds),"Missing painted layer")
        box = (max(0,min(v[0] for v in bounds)-8),max(0,min(v[1] for v in bounds)-8),
               min(original.width,max(v[2] for v in bounds)+8),min(original.height,max(v[3] for v in bounds)+8))
        dest = folder/(a+"-"+b)
        dest.mkdir()
        for k,img in layers.items():
            save_png(img.crop(box),dest/(k+".png"),k,box,[a,b])
        row["edges"].append(dict(start=a,end=b,cropDevicePx=list(box),sizeDevicePx=[box[2]-box[0],box[3]-box[1]],
                                 dpr=DPR,svgSHA256=row["svgSHA256"]))


def run(engine, previous, current, output, check_controls=False, *, candidate_version=receipt.VERSION):
    output = output.absolute()
    observing = current is None
    prefix = "control-observation-" if check_controls else "baseline-observation-"
    name = (prefix if observing else receipt.FAMILY+"-")+engine
    receipt.check(output.name == name,"Unexpected output directory")
    if not observing:
        receipt.require_pins(engine,receipt.BASELINE_CORE,receipt.BASELINE_FAILURES)
    baseline = receipt.digest(previous/"zugumi.js")
    receipt.check(baseline == receipt.BASELINE_CORE, "Accepted baseline core differs")
    output.mkdir(parents=True,exist_ok=True)
    receipt.check(not any(output.iterdir()),"Expected an empty family directory")
    controls = receipt.conditions() if check_controls or not observing else {}
    data = dict(version=candidate_version,baselineVersion=receipt.BASELINE_VERSION,
                baselineCoreSHA256=baseline,
                strictEnvironment=True,passed=False,failures=[],externalRequests=[],pageErrors=[],
                cases=[dict(id=case,paper=paper,sourcePath=definition[0],sourceSHA256=definition[1])
                       for case,definition in receipt.CASES.items() for paper in receipt.PAPERS],
                controls=[dict(id=key) for key in controls])
    if check_controls:
        data["cases"] = []
    phases = [("before",previous)]
    if not observing:
        data.update(coreSHA256=receipt.digest(current/"zugumi.js"),moduleSHA256=receipt.digest(current/"index.js"))
        phases.append(("after",current))
    for side,dist in phases:
        version = receipt.BASELINE_VERSION if side == "before" else candidate_version
        with browser_session(engine=engine,strict=True,dpr=DPR) as (ctx,env,network):
            data["browser"] = env
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as host:
                host.on("pageerror",lambda error:data["pageErrors"].append(str(error)))
                receipt.check(host.evaluate("Zugumi.version")==version,"Wrong executed release")
                for item in data["cases"]+data["controls"]:
                    case=item["id"]
                    positive = case in receipt.CASES
                    paper=item.get("paper","A5")
                    if positive:
                        path = receipt.ROOT/item["sourcePath"]
                        receipt.check(receipt.digest(path) == item["sourceSHA256"],"Manuscript changed")
                        source,settings=path.read_text(),{}
                        prefix=f"{case}/{paper}/{side}"
                    else:
                        source,settings=controls[case]
                        prefix=f"controls/{case}/{side}"
                    row = host.evaluate(RENDER,dict(source=source,settings=settings,paper=paper))
                    xml = row.pop("svg")
                    folder = output/prefix
                    folder.mkdir(parents=True)
                    svg = folder/"diagram.svg"
                    svg.write_text(xml)
                    row.update(id=case,paper=paper,side=side,engine=engine,coreSHA256=receipt.digest(dist/"zugumi.js"),
                               svg=f"{name}/{prefix}/diagram.svg",svgSHA256=receipt.digest(svg))
                    item[side]=row
                    if check_controls:
                        receipt.control_routes(xml,case)
                    if positive:
                        with ctx.new_page() as page:
                            page.on("pageerror",lambda error:data["pageErrors"].append(str(error)))
                            page.goto(svg.as_uri(),wait_until="load")
                            page.evaluate("() => document.fonts.ready.then(() => true)")
                            capture_layers(page,folder,row,case)
            data["externalRequests"].extend(network)
    data["files"] = {p.relative_to(output).as_posix():receipt.digest(p) for p in sorted(output.rglob("*")) if p.is_file()}
    receipt.check(not data["externalRequests"] and not data["pageErrors"],"Browser errors or external requests")
    if check_controls:
        observation = dict(kind="control-observation",browser=data["browser"],version=receipt.BASELINE_VERSION,
                           coreSHA256=baseline,controls=data["controls"],files=data["files"])
        (output/"controls.json").write_text(json.dumps(observation,ensure_ascii=False,indent=2)+"\n")
        return
    if observing:
        files = receipt.Files(output,data["files"])
        measured = {}
        for item in data["cases"]:
            case,paper = item["id"],item["paper"]
            source = (receipt.ROOT/item["sourcePath"]).read_text()
            _,reasons,_,_ = receipt.positive(files,item["before"],case,paper,"before",engine,baseline,source,candidate_version)
            measured[f"{case}/{paper}"] = reasons
        files.finish("observation.json")
        observation = dict(kind="baseline-observation",browser=data["browser"],version=receipt.BASELINE_VERSION,
                           coreSHA256=baseline,cases=data["cases"],files=data["files"],reasons=measured)
        (output/"observation.json").write_text(json.dumps(observation,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
        return
    path = output/(name+".json")
    def save():
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    save()
    stage = receipt.build_stage({"previous":previous},output.parent,engine,candidate_version=candidate_version)
    identities={"dist/zugumi.js":data["coreSHA256"],"dist/index.js":data["moduleSHA256"],
                "baseline-previous/zugumi.js":baseline}
    receipt.read_stage(stage,output.parent,identities,dict(version=receipt.BASELINE_VERSION,coreSHA256=baseline),
                       candidate_version,{})
    data["passed"]=True
    save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",choices=("chromium","webkit"),required=True)
    parser.add_argument("--previous-dist",type=Path,required=True)
    parser.add_argument("--candidate-version", choices=receipt.CANDIDATE_VERSIONS, default=receipt.VERSION)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dist",type=Path)
    mode.add_argument("--observe-baseline",action="store_true",help="Write a separate baseline observation directory")
    mode.add_argument("--check-controls",action="store_true",help="Render and read the baseline controls only")
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    run(args.browser,args.previous_dist,args.dist,args.output,args.check_controls,candidate_version=args.candidate_version)
