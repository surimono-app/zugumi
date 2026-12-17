"""Check native timeline title clearance without moving event or section geometry."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer
from verify_rc24 import canonical_svg_signature
from timeline_portable_receipts import (GLYPHS, PORTABLE_FLAG, PROTOCOL, digest, outside_axis_pixels,
                                        pixel_mask, project_for_legacy, valid_glyph_trace)

RC30_CORE = "d566c38989851120d051a3544757e7cde05324495ed7d88da371f61cc81b8aec"

RENDER = r"""async ({source,paper,options}) => {
 const r=await Zugumi.renderDiagram({source,engine:'print',mode:'view',theme:Zugumi.builtinThemes.sumikei,mermaid,
 paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],allowOverflow:true,allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt'],...options});
 return r.ok?{ok:true,sourcePreserved:r.source===source,svg:r.svg,dimensions:r.placement.after,native:r.nativeLayout,fits:r.fits,diagnostics:r.diagnostics}:{ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics};
}"""

MEASURE = r"""async ({svg:markup,title,widthPt}) => {
 const doc=new DOMParser().parseFromString(markup,'image/svg+xml');if(doc.querySelector('parsererror'))throw Error('Invalid final SVG');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg'),factor=widthPt/svg.getBoundingClientRect().width;
 const axes=[...svg.querySelectorAll('.lineWrapper > line')].filter(l=>l.x1.baseVal.value===l.x2.baseVal.value&&l.y2.baseVal.value>l.y1.baseVal.value);
 const labels=[...svg.querySelectorAll('text')].filter(t=>t.textContent===title),axis=axes.length===1?axes[0]:null,heading=labels.length===1?labels[0]:null;
 const canonical=omit=>{const clone=svg.cloneNode(true),ids=new Map([...clone.querySelectorAll('[id]'),clone].filter(e=>e.id).map((e,i)=>[e.id,'stable-'+i]));for(const e of [clone,...clone.querySelectorAll('*')])for(const a of [...e.attributes]){let value=a.value;for(const [before,after]of ids)value=value.replaceAll(before,after);e.setAttribute(a.name,value);}if(omit){const line=[...clone.querySelectorAll('.lineWrapper > line')].find(l=>l.getAttribute('x1')===l.getAttribute('x2')&&Number(l.getAttribute('y2'))>Number(l.getAttribute('y1')));line?.removeAttribute('y1');}return new XMLSerializer().serializeToString(clone);};
 let clearancePt=null,axisStart=null,axisEnd=null,titleBox=null;
 if(axis&&heading){const m=axis.getScreenCTM(),a=new DOMPoint(axis.x1.baseVal.value,axis.y1.baseVal.value).matrixTransform(m),b=new DOMPoint(axis.x2.baseVal.value,axis.y2.baseVal.value).matrixTransform(m),h=heading.getBoundingClientRect();clearancePt=(a.y-h.bottom)*factor;axisStart={x:a.x*factor,y:a.y*factor};axisEnd={x:b.x*factor,y:b.y*factor};titleBox={x:h.x*factor,y:h.y*factor,width:h.width*factor,height:h.height*factor};}
 window.timelineAuditAxis=axis;window.timelineAuditTitle=heading;
 return {text:[...svg.querySelectorAll('text')].map(t=>t.textContent),clearancePt,axisStart,axisEnd,titleBox,signature:canonical(false),signatureExceptAxisStart:canonical(true),hasAxis:!!axis,hasTitle:!!heading};
}"""

MASK = r"""state => {
 const svg=document.querySelector('svg');for(const e of svg.querySelectorAll('rect,path,line,polyline,polygon,circle,ellipse,text'))e.style.visibility='hidden';
 svg.style.background='white';timelineAuditAxis.style.visibility=state==='title'?'hidden':'visible';timelineAuditTitle.style.visibility=state==='axis'?'hidden':'visible';
}"""

DIRECT = r"""({svg:markup,source}) => {
 const records=[],failures=[];
 const title=s=>[...s.querySelectorAll('text')].find(t=>t.textContent==='通知障害の対応');
 const axis=s=>[...s.querySelectorAll('.lineWrapper > line')].find(l=>l.x1.baseVal.value===l.x2.baseVal.value&&l.y2.baseVal.value>l.y1.baseVal.value);
 function run(name,{input=source,edit,accepted=false}={}){
 document.body.innerHTML=markup;const svg=document.querySelector('svg');if(edit)edit(svg);const before=svg.outerHTML;const line=axis(svg),y1=line?.getAttribute('y1');let changed=false,error=null;
 try{changed=TimelineTitleProbe.protectTimelineTitle(svg,input,Zugumi.paperPreset('A4'));}catch(e){error=String(e);}
 const after=svg.outerHTML,afterY=line?.getAttribute('y1');if(line&&y1!==null&&y1!==undefined)line.setAttribute('y1',y1);
 const onlyAxisStartChanged=before===svg.outerHTML,passed=error===null&&changed===accepted&&(accepted?onlyAxisStartChanged&&afterY!==y1:before===after);
 if(!passed)failures.push(name);records.push({name,passed,changed,onlyAxisStartChanged,unchanged:before===after,error});}
 run('known-title',{accepted:true});
 run('painted-title-and-axis',{accepted:true,edit:s=>{axis(s).style.stroke='#123456';axis(s).style.strokeWidth='5px';title(s).style.fill='#234567';}});
 run('source-title-mismatch',{input:source.replace('通知障害の対応','Different title')});
 run('no-source-title',{input:source.replace(/\s*title[^\n]*/u,'')});
 run('duplicate-title',{edit:s=>title(s).parentElement.append(title(s).cloneNode(true))});
 run('duplicate-axis',{edit:s=>axis(s).parentElement.append(axis(s).cloneNode(true))});
 run('malformed-axis',{edit:s=>axis(s).setAttribute('y1','not-a-number')});
 run('rotated-axis',{edit:s=>axis(s).setAttribute('transform','rotate(5)')});
 run('no-first-section',{edit:s=>{for(const n of s.querySelectorAll('.timeline-node'))n.remove();}});
 run('insufficient-title-space',{edit:s=>s.querySelector('.timeline-node').setAttribute('transform','translate(0,-100)')});
 run('unavailable-title-measurement',{edit:s=>{title(s).getBoundingClientRect=()=>{throw Error('Injected title measurement failure');};}});
 run('unknown-title-markup',{edit:s=>{const t=title(s),span=document.createElementNS('http://www.w3.org/2000/svg','tspan');span.textContent=t.textContent;t.replaceChildren(span);}});
 return {passed:failures.length===0,cases:records,failures};
}"""


def specimens(target_only=False):
    source = (ROOT / "fixtures/quality-cases/timeline-multiple-events.mmd").read_text()
    rows = {"multiple-events": {"source": source, "title": "通知障害の対応", "target": True}}
    if not target_only:
        rows.update({
            "english-title": {"source": source.replace("通知障害の対応", "Notification incident"), "title": "Notification incident", "target": True},
            "no-title": {"source": source.replace("  title 通知障害の対応\n", ""), "title": "", "unchanged": True},
            "fixed-vertical": {"source": source.replace("timeline\n", "timeline TD\n"), "title": "通知障害の対応", "options": {"paperFit": "fixed"}, "unchanged": True},
            "explicit-padding": {"source": source, "title": "通知障害の対応", "options": {"appearance": {"paddingPt": 10}}, "unchanged": True},
        })
    return rows


def same_drawing_signature(before, after, *, omit_axis_start=False):
    """Compare protected timeline geometry from the known Japanese consumer."""
    field = "signatureExceptAxisStart" if omit_axis_start else "signature"
    return (canonical_svg_signature(before[field], inherited_language="ja")
            == canonical_svg_signature(after[field], inherited_language="ja"))


def masks(page, output, key):
    images = {}
    for state in ("axis", "title"):
        page.evaluate(MASK, state)
        path = output / f"{key}-{state}.png"
        page.locator("svg").first.screenshot(path=str(path))
        images[state] = Image.open(path).convert("L").point(lambda value: 255 if value < 128 else 0)
    overlap = ImageChops.multiply(images["axis"], images["title"])
    return {"darkPixelIntersectionCount": overlap.histogram()[255], "intersectionBoxPx": overlap.getbbox()}


def measure_portable_projection(page, folder, key, before, shipped, shown, *, target):
    """Measure one reconstruction without replacing the actual exported SVG."""
    prior = (folder / before["svg"]).read_bytes()
    projection, restored = project_for_legacy(prior, shipped.encode(), target=target)
    (folder / f"{key}-legacy-projection.svg").write_bytes(projection)
    metrics = page.evaluate(MEASURE, {"svg": projection.decode(), "title": "",
                                       "widthPt": before["dimensions"]["widthPt"]})
    glyphs = page.evaluate(GLYPHS)
    if shown != glyphs or not valid_glyph_trace(shown, shipped):
        raise ValueError("Portable SVG and restored parent offset have different glyph geometry")
    png = folder / f"{key}-legacy-projection.png"
    page.locator("svg").first.screenshot(path=str(png))
    with Image.open(folder / f"{key}-after.png") as actual, Image.open(png) as legacy:
        if pixel_mask(actual, legacy).getbbox() is not None:
            raise ValueError("Portable SVG and restored parent offset have different final pixels")
    if outside_axis_pixels(folder, key, target=target):
        raise ValueError("The retained browser image changed outside the removed rule endpoint")
    png_names = ["before.png", "after.png", "legacy-projection.png"]
    if target:
        png_names += [f"{side}-{mask}.png" for side in ("before", "after") for mask in ("axis", "title")]
    witness = {"restoredParentDyOrdinals": restored, "projectionSHA256": digest(projection),
               "shippedGlyphTrace": shown, "projectionGlyphTrace": glyphs,
               "pngSHA256": {name: digest((folder / f"{key}-{name}").read_bytes()) for name in png_names}}
    return metrics, witness


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    corpus = specimens(args.target_only)
    before_hash = sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest()
    if before_hash != RC30_CORE:
        raise ValueError("Use the exact final RC30 distribution for this comparison")
    current_hash = sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    records, failures, errors, direct, portability = {}, [], [], None, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for name, spec in corpus.items():
                    for paper in ("A4", "A5"):
                        key = f"{name}-{paper}"
                        row = page.evaluate(RENDER, {"source": spec["source"], "paper": paper, "options": spec.get("options", {})})
                        pair = records.setdefault(key, {"source": spec["source"], "sourceSHA256": sha256(spec["source"].encode()).hexdigest(), "title": spec["title"], "options": spec.get("options", {})})
                        shown = None
                        if row["ok"]:
                            svg = row.pop("svg")
                            file = args.output / f"{key}-{phase}.svg"
                            file.write_text(svg)
                            measured = page.evaluate(MEASURE, {"svg": svg, "title": spec["title"], "widthPt": row["dimensions"]["widthPt"]})
                            row.update(measured, svg=file.name, svgSHA256=sha256(svg.encode()).hexdigest())
                            page.locator("svg").first.screenshot(path=str(args.output / f"{key}-{phase}.png"))
                            if args.prove_portable_offset and phase == "after":
                                shown = page.evaluate(GLYPHS)
                            if measured["hasAxis"] and measured["hasTitle"]:
                                row["rasterContact"] = masks(page, args.output, f"{key}-{phase}")
                        pair[phase] = row
                        if phase != "after":
                            continue
                        before = pair["before"]
                        def check(value, message):
                            if not value:
                                failures.append(key + ": " + message)
                        check(before["ok"] and row["ok"], "render failed")
                        check(before["sourcePreserved"] and row["sourcePreserved"], "source changed")
                        if not before["ok"] or not row["ok"]:
                            continue
                        for field in ("text", "dimensions", "fits", "diagnostics", "native"):
                            check(before[field] == row[field], field + " changed")
                        legacy_row = row
                        if args.prove_portable_offset:
                            try:
                                legacy_row, portability[key] = measure_portable_projection(
                                    page, args.output, key, before, svg, shown, target=bool(spec.get("target")))
                            except ValueError as problem:
                                failures.append(key + ": " + str(problem))
                        if spec.get("target"):
                            check(row["hasAxis"] and row["hasTitle"], "recognized title or vertical axis missing")
                            check(same_drawing_signature(before, legacy_row, omit_axis_start=True), "geometry or paint beyond the upper axis endpoint changed")
                            check(row["clearancePt"] is not None and row["clearancePt"] >= 1.8, "the upper axis endpoint lacks physical title clearance")
                            check(row.get("rasterContact", {}).get("darkPixelIntersectionCount") == 0, "title glyphs still intersect the axis")
                            if name == "multiple-events":
                                check(before.get("rasterContact", {}).get("darkPixelIntersectionCount", 0) > 0, "the immutable baseline did not reproduce the defect")
                        if spec.get("unchanged"):
                            check(same_drawing_signature(before, legacy_row), "protected control changed")
        if not args.target_only:
            with tempfile.TemporaryDirectory(prefix="zugumi-timeline-title-") as temporary:
                helper = Path(temporary) / "probe.js"
                subprocess.run(["bun", "build", str(ROOT / "tests/browser_timeline_title.ts"), "--target", "browser", "--format", "iife", "--outfile", str(helper)], cwd=ROOT, capture_output=True, text=True, check=True)
                with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
                    page.add_script_tag(url=helper.as_uri())
                    original = (args.output / records["multiple-events-A4"]["before"]["svg"]).read_text()
                    direct = page.evaluate(DIRECT, {"svg": original, "source": corpus["multiple-events"]["source"]})
                    failures.extend("direct: " + failure for failure in direct["failures"])
    if network or errors:
        failures.append("Browser errors or external requests occurred")
    if before_hash != sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest() or current_hash != sha256((args.dist / "zugumi.js").read_bytes()).hexdigest():
        failures.append("A tested build changed during the audit")
    receipt = {"kind": "rc31-timeline-title-clearance", "passed": not failures, "environment": environment,
               "strictEnvironment": True,
               "generatorSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
               "measurementSHA256": sha256((RENDER + MEASURE + MASK + DIRECT).encode()).hexdigest(),
               "previousSHA256": before_hash, "coreSHA256": current_hash, "targetOnly": args.target_only,
               "cases": records, "direct": direct, "failures": failures, "externalRequests": network, "pageErrors": errors,
               "measurement": "Final serialized SVG is reloaded before physical text-box clearance and separate unchanged title/axis raster masks are measured. Only the upper axis endpoint may change."}
    if args.prove_portable_offset:
        receipt["portableOffsetProof"] = {"kind": PROTOCOL, "cases": portability,
                                          "liveGlyphMeasureSHA256": digest(GLYPHS.encode())}
    (args.output / f"timeline-title-clearance-{args.browser}.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"browser": args.browser, "cases": len(records), "passed": not failures, "failures": failures}))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-only", action="store_true")
    parser.add_argument(PORTABLE_FLAG, action="store_true",
                        help="RC41 only: prove the reversible stock parent-dy export change")
    args = parser.parse_args()
    if args.prove_portable_offset and args.target_only:
        parser.error("The portable proof requires all ten A4/A5 conditions")
    run(args)
