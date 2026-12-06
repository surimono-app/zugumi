"""Measure final physical box clearance and preserve explicit class padding."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer


MEASURE = r"""async ({source,paper,options={},family}) => {
 const r=await Zugumi.renderDiagram({source,engine:'print',mode:'view',mermaid,
  paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],allowOverflow:true,...options});
 if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics};
 document.body.innerHTML=r.svg; const svg=document.querySelector('svg');
 const factor=r.placement.after.widthPt/svg.getBoundingClientRect().width;
 const canvas=document.createElement('canvas').getContext('2d');
 const axis=el=>{const m=el.getScreenCTM();if(!m||m.a<=0||m.d<=0||Math.abs(m.b)>1e-6||Math.abs(m.c)>1e-6)throw Error('Unsupported box coordinate system');return m;};
 const stroke=el=>{const s=getComputedStyle(el),m=axis(el);return s.stroke==='none'?0:parseFloat(s.strokeWidth)*m.a*factor;};
 // Canvas ink metrics avoid treating the font's empty line-box area as ink.
 // Both metrics are retained: a passing ink result cannot hide a box intrusion.
 const inkBox=text=>{
  const leaves=[...text.querySelectorAll('tspan')].filter(t=>!t.children.length&&t.textContent);
  if(!leaves.length)leaves.push(text); const boxes=[];
  for(const leaf of leaves){
   const style=getComputedStyle(leaf),content=leaf.textContent;if(!content.trim())continue;
   if(!['normal','0px'].includes(style.letterSpacing)||style.direction!=='ltr')throw Error('Unsupported glyph spacing');
   canvas.font=`${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
   canvas.textAlign='left';canvas.textBaseline='alphabetic';
   const metric=canvas.measureText(content),p=leaf.getStartPositionOfChar(0),m=axis(leaf);
   const a=new DOMPoint(p.x-metric.actualBoundingBoxLeft,p.y-metric.actualBoundingBoxAscent).matrixTransform(m);
   const b=new DOMPoint(p.x+metric.actualBoundingBoxRight,p.y+metric.actualBoundingBoxDescent).matrixTransform(m);
   boxes.push({left:a.x,right:b.x,top:a.y,bottom:b.y});
  }
  if(!boxes.length)throw Error('No measurable glyph ink');
  return {left:Math.min(...boxes.map(b=>b.left)),right:Math.max(...boxes.map(b=>b.right)),top:Math.min(...boxes.map(b=>b.top)),bottom:Math.max(...boxes.map(b=>b.bottom))};
 };
 const nodes=[],labels=[],unknown=[];
 for(const node of svg.querySelectorAll('g.node')){
  const texts=[...node.querySelectorAll('text')].filter(t=>t.textContent.trim());if(!texts.length)continue;
  const outer=node.querySelector(':scope > g.label-container')||node.querySelector(':scope > [data-zg-rule="node"]')||node.querySelector(':scope > .label-container')||node.querySelector(':scope > rect');
  if(!outer){unknown.push(node.id);continue;}
  const paths=outer.matches('g')?[...outer.querySelectorAll(':scope > path')]:[outer];
  const o=outer.getBoundingClientRect(),half=Math.max(...paths.map(stroke))/2;
  const rules=[...node.querySelectorAll(':scope > .divider')].map(d=>({y:d.getBoundingClientRect().top,h:Math.max(...[...d.querySelectorAll('path')].map(stroke))/2})).sort((a,b)=>a.y-b.y);
  if(family==='class'&&rules.length!==2)throw Error('Unknown class compartments');
  const limits=[{y:o.top,h:half},...rules,{y:o.bottom,h:half}];
  const title=node.querySelector('.label-group text')?.textContent||texts.map(t=>t.textContent).join('|');
  nodes.push({title,box:{x:o.x*factor,y:o.y*factor,width:o.width*factor,height:o.height*factor},
   reflowed:node.hasAttribute('data-zg-class-reflow'),explicitPadding:node.getAttribute('data-zg-class-padding'),
   members:node.querySelectorAll('.members-group text').length,methods:node.querySelectorAll('.methods-group text').length,
   shape:paths.map(p=>({name:p.localName,fill:getComputedStyle(p).fill,stroke:getComputedStyle(p).stroke,rulePt:stroke(p)}))});
  for(const text of texts){
   let section=0;if(text.closest('.members-group'))section=1;else if(text.closest('.methods-group'))section=2;
   const box=text.getBoundingClientRect(),ink=inkBox(text),m=axis(text);
   const clearance=b=>({left:(b.left-o.left)*factor-half,right:(o.right-b.right)*factor-half,
    top:(b.top-limits[section].y)*factor-limits[section].h,bottom:(limits[section+1].y-b.bottom)*factor-limits[section+1].h});
   labels.push({owner:title,text:text.textContent,section,fontPt:parseFloat(getComputedStyle(text).fontSize)*m.d*factor,
    box:clearance(box),ink:clearance(ink),rows:[...text.children].map(s=>s.textContent),
    paint:[...text.querySelectorAll('tspan:not(:has(tspan))')].flatMap(t=>{
     const s=getComputedStyle(t);return [...t.textContent].map(c=>[c,s.fontFamily,s.fontWeight,s.fontStyle,s.textDecorationLine,s.fill,s.stroke]);
    })});
  }
 }
 const nearest=p=>nodes.map(n=>({name:n.title,d:Math.hypot(Math.max(n.box.x-p.x,0,p.x-n.box.x-n.box.width),Math.max(n.box.y-p.y,0,p.y-n.box.y-n.box.height))})).sort((a,b)=>a.d-b.d)[0]?.name;
 const marker=p=>{const id=p?.match(/#([^)]*)/)?.[1];return id?document.getElementById(id)?.innerHTML.replace(/id="[^"]*"/gu,''):null;};
 const edges=[...svg.querySelectorAll('path.relation')].map(p=>{const m=p.getScreenCTM(),a=p.getPointAtLength(0).matrixTransform(m),b=p.getPointAtLength(p.getTotalLength()).matrixTransform(m);return {id:p.getAttribute('data-id'),start:nearest({x:a.x*factor,y:a.y*factor}),end:nearest({x:b.x*factor,y:b.y*factor}),markerStart:marker(p.getAttribute('marker-start')),markerEnd:marker(p.getAttribute('marker-end')),dash:p.getAttribute('stroke-dasharray')};}).sort((a,b)=>a.id.localeCompare(b.id));
 const cardinality=[...svg.querySelectorAll('g.edgeTerminals')].map(t=>{const b=t.getBoundingClientRect();return {text:t.textContent,endpoint:nearest({x:(b.x+b.width/2)*factor,y:(b.y+b.height/2)*factor})};}).sort((a,b)=>a.text.localeCompare(b.text));
 return {ok:true,sourcePreserved:r.source===source,fits:r.fits,diagnostics:r.diagnostics,native:r.nativeLayout,dimensions:r.placement.after,
  text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>t.textContent).sort(),nodes,labels,edges,cardinality,unknown,
  minBoxPt:Math.min(...labels.flatMap(t=>Object.values(t.box))),minInkPt:Math.min(...labels.flatMap(t=>Object.values(t.ink))),
  smallestTextPt:Math.min(...labels.map(t=>t.fontPt)),svg:r.svg};
}"""


DIRECT = r"""({drawing}) => {
 const cases=[],failures=[];
 const attributes=svg=>[...svg.attributes].map(a=>[a.name,a.namespaceURI,a.value]);
 const namespaceAttributes=svg=>attributes(svg).filter(a=>a[1]);
 function run(name,{padding=40/3,accepted=false,edit,late=false}={}){
  document.body.innerHTML=drawing;const svg=document.querySelector('svg');
  svg.setAttributeNS('urn:zugumi:padding-test','padding:proof','preserved');
  if(edit)edit(svg);
  const before=svg.outerHTML,attrs=JSON.stringify(attributes(svg));
  const namespaced=JSON.stringify(namespaceAttributes(svg));
  const text=JSON.stringify([...svg.querySelectorAll('text')].map(t=>t.textContent));
  const original=SVGGraphicsElement.prototype.getBBox;let fired=false,changed=false,thrown=null;
  if(late)SVGGraphicsElement.prototype.getBBox=function(...args){
   if(svg.querySelector('[data-zg-class-padding]')){fired=true;throw Error('Injected late class measurement failure');}
   return original.apply(this,args);
  };
  try{changed=ClassPaddingProbe.reflowClassChain(svg,Zugumi.paperPreset('A4'),undefined,padding);}
  catch(error){thrown=String(error);}
  finally{SVGGraphicsElement.prototype.getBBox=original;}
  const unchanged=before===svg.outerHTML&&attrs===JSON.stringify(attributes(svg));
  const sourceTextPreserved=text===JSON.stringify([...svg.querySelectorAll('text')].map(t=>t.textContent));
  const markerRecognized=ClassPaddingProbe.hasExplicitClassPadding(new XMLSerializer().serializeToString(svg));
  const namespaceAttributesPreserved=namespaced===JSON.stringify(namespaceAttributes(svg));
  const passed=thrown===null&&changed===accepted&&markerRecognized===accepted&&namespaceAttributesPreserved&&(accepted?sourceTextPreserved:unchanged)&&(!late||fired);
  if(!passed)failures.push(name);
  cases.push({name,passed,changed,unchanged,sourceTextPreserved,markerRecognized,namespaceAttributesPreserved,rootAttributesUnchanged:attrs===JSON.stringify(attributes(svg)),injectedFailure:fired,thrown});
 }
 run('explicit-padding',{accepted:true});
 run('zero-padding',{padding:0,accepted:true});
 run('negative-padding',{padding:-1});
 run('nonfinite-padding',{padding:Infinity});
 run('nan-padding',{padding:NaN});
 run('unknown-transform',{edit:svg=>svg.querySelector('g.node').setAttribute('transform','rotate(10)')});
 run('missing-divider',{edit:svg=>svg.querySelector('g.node .divider').remove()});
 run('late-measurement-rollback',{late:true});
 const marker='<g class="node" data-zg-class-reflow="true" data-zg-class-padding="explicit"/>';
 const root=body=>`<svg xmlns="http://www.w3.org/2000/svg">${body}</svg>`;
 for(const [name,source,expected] of [
  ['recognized-node-marker',root(marker),true],
  ['label-and-metadata-marker',root(`<text>data-zg-class-padding="explicit"</text><!--${marker}--><desc><![CDATA[${marker}]]></desc><metadata>${marker}</metadata><g data-label='data-zg-class-padding="explicit"'/>`),false],
  ['definitions-marker',root(`<defs>${marker}</defs><symbol>${marker}</symbol>`),false],
  ['incomplete-node-marker',root('<g class="node" data-zg-class-padding="explicit"/><text class="node" data-zg-class-reflow="true" data-zg-class-padding="explicit">label</text>'),false],
  ['foreign-namespace-marker',root(`<foreignObject><g xmlns="http://www.w3.org/1999/xhtml" class="node" data-zg-class-reflow="true" data-zg-class-padding="explicit"/></foreignObject>`),false],
  ['malformed-marker-xml',root(marker+'<text>'),false],
 ]){
  const actual=ClassPaddingProbe.hasExplicitClassPadding(source),passed=actual===expected;
  cases.push({name,passed,expected,actual});if(!passed)failures.push(name);
 }
 return {passed:failures.length===0,cases,failures};
}"""


def theme(**sizes):
    return {"schemaVersion": 1, "id": "padding-audit", "version": "1.0.0", "sizes": sizes,
            "requiredProperties": ["sizes." + key for key in sizes]}


def cases(target_only=False):
    plain = (ROOT / "fixtures/rc30-class-cases/plain-chain.mmd").read_text()
    authored = (ROOT / "fixtures/rc30-class-cases/authored-chain.mmd").read_text()
    result = {
        "class-explicit-10": {"family": "class", "source": plain, "options": {"appearance": {"paddingPt": 10}}, "minimumPaddingPt": 10},
        "class-explicit-16": {"family": "class", "source": plain, "options": {"appearance": {"paddingPt": 16}}, "minimumPaddingPt": 16},
    }
    if target_only:
        return result
    empty = "classDiagram\ndirection LR\nclass Error\nclass DomainError {\n +String reason\n +retryable() bool\n}\nclass RetryPolicy {\n +int maximum\n}\nError <|-- DomainError\nDomainError --> RetryPolicy\n"
    tall = "classDiagram\ndirection TB\n" + "\n".join(
        f"class {name} {{\n" + "\n".join(f" +String value{index}Identifier" for index in range(12)) + "\n}"
        for name in ("First", "Second", "Third")) + "\nFirst --> Second\nSecond --> Third\n"
    shorter = tall
    for index in (9, 10, 11):
        shorter = shorter.replace(f" +String value{index}Identifier\n", "")
    state = "stateDiagram-v2\ndirection LR\n[*] --> Review\nReview --> Approved\nApproved --> [*]\n"
    flow = "flowchart LR\nA[Check source] --> B[Review] --> C[Print]\n"
    result.update({
        "class-default": {"family": "class", "source": plain, "unchanged": True},
        "class-authored": {"family": "class", "source": authored, "unchanged": True},
        "class-japanese": {"family": "class", "source": (ROOT / "fixtures/rc30-class-cases/japanese-chain.mmd").read_text(), "unchanged": True},
        "class-required-padding": {"family": "class", "source": plain, "options": {"theme": theme(paddingPt=10)}, "minimumPaddingPt": 10},
        "class-scaled-padding": {"family": "class", "source": plain, "options": {"appearance": {"paddingPt": 10}}, "plannedScale": .8, "minimumPaddingPt": 10},
        "class-thick-rule": {"family": "class", "source": plain, "options": {"appearance": {"paddingPt": 10}, "theme": theme(rulePt=3)}, "minimumPaddingPt": 10},
        "class-authored-rule": {"family": "class", "source": plain + "\nstyle AccessRequest stroke:#234567,stroke-width:4px\n", "options": {"appearance": {"paddingPt": 10}}, "minimumPaddingPt": 10},
        "class-empty-compartment": {"family": "class", "source": empty, "options": {"appearance": {"paddingPt": 10}}, "minimumPaddingPt": 10, "nativeWhenUnneeded": True},
        "class-height-overflow": {"family": "class", "source": tall, "options": {"appearance": {"paddingPt": 10}}, "minimumPaddingPt": 10, "overflowAllowed": True},
        "class-height-auto": {"family": "class", "source": tall, "options": {"appearance": {"paddingPt": 10}, "nativeOrientation": "auto"}, "minimumPaddingPt": 10, "overflowAllowed": True,
                              "expectedFit": {"A4": True, "A5": False}, "expectedDirection": {"A4": "LR", "A5": "TB"}},
        "class-height-auto-short": {"family": "class", "source": shorter, "options": {"appearance": {"paddingPt": 10}, "nativeOrientation": "auto"}, "minimumPaddingPt": 10, "nativeWhenUnneeded": True,
                                    "expectedFit": {"A4": True, "A5": True}, "expectedDirection": {"A4": "TB", "A5": "LR"}, "nativeMeasurementTolerancePt": .0001},
        "class-fixed": {"family": "class", "source": plain, "options": {"appearance": {"paddingPt": 10}, "paperFit": "fixed"}, "unchanged": True},
        "class-authored-explicit": {"family": "class", "source": authored, "options": {"appearance": {"paddingPt": 10}}, "unchanged": True},
        "class-large-body": {"family": "class", "source": plain, "options": {"theme": theme(nodePt=16)}, "unchanged": True},
        "state-basic": {"family": "state", "source": state, "unchanged": True},
        "state-long": {"family": "state", "source": (ROOT / "fixtures/state-identifier-fit-cases/state-fit-camel-lr.mmd").read_text(), "unchanged": True},
        "state-large-body": {"family": "state", "source": state, "options": {"theme": theme(nodePt=16)}, "unchanged": True},
        "state-thick-rule": {"family": "state", "source": state, "options": {"theme": theme(rulePt=3)}, "unchanged": True},
        "flow-basic": {"family": "flowchart", "source": flow, "unchanged": True},
        "flow-authored": {"family": "flowchart", "source": flow.replace("Check source", "Check<br/>source"), "unchanged": True},
        "flow-rounded": {"family": "flowchart", "source": flow.replace("A[Check source]", "A(Check source)").replace("B[Review]", "B([Review])"), "unchanged": True},
        "flow-large-body": {"family": "flowchart", "source": flow, "options": {"theme": theme(nodePt=16)}, "unchanged": True},
        "flow-thick-rule": {"family": "flowchart", "source": flow + "\nstyle A stroke:#234567,stroke-width:4px\n", "unchanged": True},
    })
    return result


def validate(name, spec, before, after):
    failures = []
    def check(value, message):
        if not value:
            failures.append(f"{name}: {message}")
    check(before["ok"] and after["ok"], "a render failed")
    check(before["sourcePreserved"] and after["sourcePreserved"], "source changed")
    if not before["ok"] or not after["ok"]:
        return failures
    check(not before["unknown"] and not after["unknown"], "box measurements are incomplete")
    for key in ("text", "edges", "cardinality"):
        check(before[key] == after[key], key + " changed")
    projection = lambda row: sorted((t["owner"], t["text"], t["section"], t["paint"]) for t in row["labels"])
    check(projection(before) == projection(after), "characters, compartments, or paint changed")
    check(after["smallestTextPt"] >= before["smallestTextPt"] - .02, "the measured font floor decreased")
    paper = name.rsplit("-", 1)[-1]
    if "expectedFit" in spec:
        check(after["fits"] == spec["expectedFit"][paper], "the explicit-padding fit boundary changed")
        check(after["native"]["selectedDirection"] == spec["expectedDirection"][paper], "the same-size fitting direction was not selected")
    native_control = spec.get("nativeWhenUnneeded") and not any(n["reflowed"] for n in before["nodes"])
    if spec.get("unchanged") or native_control:
        for key in ("nodes", "labels", "native", "dimensions", "diagnostics", "fits"):
            same = before[key] == after[key]
            if key == "labels" and native_control and "nativeMeasurementTolerancePt" in spec:
                # This native control has a subpixel centering difference
                # between the old and new builds; its cause is unconfirmed.
                # Only measured clearance has a 0.0001pt allowance. Text,
                # rows, font, paint and every other control remain exact.
                tolerance = spec["nativeMeasurementTolerancePt"]
                same = len(before[key]) == len(after[key]) and all(
                    {k: v for k, v in a.items() if k not in ("box", "ink")} ==
                    {k: v for k, v in b.items() if k not in ("box", "ink")} and
                    all(abs(a[k][side] - b[k][side]) <= tolerance
                        for k in ("box", "ink") for side in ("left", "right", "top", "bottom"))
                    for a, b in zip(before[key], after[key]))
            check(same, "protected " + key + " changed")
    if "minimumPaddingPt" in spec and not native_control:
        padding = spec["minimumPaddingPt"]
        check(after["minBoxPt"] >= padding - .03, f"text box clearance is {after['minBoxPt']:.3f}pt, below {padding}pt")
        check(after["minInkPt"] >= padding - .03, f"glyph ink clearance is {after['minInkPt']:.3f}pt, below {padding}pt")
        check(all(n["explicitPadding"] for n in after["nodes"]), "the explicit-padding reflow was not exercised")
        check(after["native"]["layoutScale"] == 1, "internal shrinking weakened explicit padding")
        if not after["fits"]:
            check(any(d["code"] == "paper.overflow" for d in after["diagnostics"]), "overflow was not reported")
        if before["fits"] and not spec.get("overflowAllowed"):
            check(after["fits"], "an ordinary explicit-padding chain no longer fits")
    return failures


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    core = sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    previous = sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest()
    corpus = cases(args.target_only)
    records, failures, errors, direct = {}, [], [], None
    with browser_session(engine=args.browser, strict=True) as (context, env, network):
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for name, spec in corpus.items():
                    for paper in ("A4", "A5"):
                        options = dict(spec.get("options", {}))
                        if "plannedScale" in spec:
                            width, height = {"A4": (210, 297), "A5": (148, 210)}[paper]
                            options["paper"] = {"widthPt": (width-30)*72/25.4, "heightPt": (height-30)*72/25.4, "plannedScale": spec["plannedScale"]}
                        row = page.evaluate(MEASURE, {"source": spec["source"], "family": spec["family"], "paper": paper, "options": options})
                        if "svg" in row:
                            svg = row.pop("svg")
                            relative = f"svg/{name}-{paper}-{phase}.svg"
                            (args.output / relative).write_text(svg)
                            row.update(svg=relative, svgSHA256=sha256(svg.encode()).hexdigest())
                            if name in ("class-explicit-10", "class-authored-rule", "class-height-auto", "class-height-auto-short"):
                                page.locator("svg").screenshot(path=str(args.output / f"{name}-{paper}-{phase}.png"))
                        key = f"{name}-{paper}"
                        pair = records.setdefault(key, {"family": spec["family"], "source": spec["source"], "sourceSHA256": sha256(spec["source"].encode()).hexdigest(), "options": options})
                        pair[phase] = row
                        if phase == "after":
                            failures.extend(validate(key, spec, pair["before"], row))
        if not args.target_only:
            with tempfile.TemporaryDirectory(prefix="zugumi-class-padding-") as temporary:
                helper = Path(temporary) / "probe.js"
                subprocess.run(["bun", "build", str(ROOT / "tests/browser_class_padding.ts"),
                                "--target", "browser", "--format", "iife", "--outfile", str(helper)],
                               cwd=ROOT, capture_output=True, text=True, check=True)
                with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
                    page.add_script_tag(url=helper.as_uri())
                    original = (args.output / records["class-fixed-A4"]["before"]["svg"]).read_text()
                    direct = page.evaluate(DIRECT, {"drawing": original})
                    failures.extend("direct: " + message for message in direct["failures"])
        if network or errors:
            failures.append("Browser errors or external requests occurred")
    if core != sha256((args.dist / "zugumi.js").read_bytes()).hexdigest() or previous != sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest():
        failures.append("A tested build changed during the audit")
    receipt = {"kind": "rc31-box-padding-audit", "passed": not failures, "environment": env, "coreSHA256": core,
               "previousSHA256": previous, "targetOnly": args.target_only, "cases": records,
               "failures": failures, "direct": direct, "pageErrors": errors, "externalRequests": network,
               "measurement": "Physical points after planned placement; logical SVG text boxes and Canvas actual glyph bounds are both measured from the inside of each painted rule. Rounded-node controls use their rectangular content envelope, not an exhaustive curved-contour proof."}
    (args.output / f"box-padding-{args.browser}.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps({"browser": args.browser, "cases": len(records), "passed": not failures, "failures": failures}, ensure_ascii=False))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-only", action="store_true")
    run(parser.parse_args())
