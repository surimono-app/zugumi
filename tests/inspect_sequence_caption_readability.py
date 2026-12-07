"""Verify source-bound sequence headings and self-message text against RC35.

The final saved SVGs retain the manuscript, event and frame identities, arrows,
authored presentation, and physical text sizes. The target readings are checked
independently of whether the result happens to fit its requested paper body.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from browser_env import browser_session, clean_consumer, write_json
from inspect_sequence_participant_wrap import capture
from verify_rc24 import compare_sequence_semantics

RC35_CORE = "5833fc01519af2683ec8b809f08c17dea2cef0fa0fa60a4dbb08af6b6ab43bcd"


DIRECT_CONTROLS = ("available", "idempotent", "source-mismatch", "frame-identity", "root-transform",
                   "caption-transform", "measurement-failure", "late-measurement-failure", "write-failure",
                   "activation-under-caption", "marker-under-caption", "unknown-marker")
DIRECT = r'''({markup,source,kind}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceCaptionReadabilityProbe;
 const wrapper=[...svg.children].find(e=>e.localName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper){const scale=Number(wrapper.getAttribute('transform').slice(6,-1));if(!Number.isFinite(scale)||scale<=0)throw Error('unknown final scale');wrapper.removeAttribute('transform');svg.setAttribute('viewBox',svg.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/scale).join(' '));}
 const make=(tag,attrs)=>{const e=document.createElementNS(svg.namespaceURI,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,String(v));return e;};
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source,'#fff');
 if(kind==='source-mismatch')source=source.replace('Persist order','Different operation');
 if(kind==='frame-identity')svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i999');
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='caption-transform')svg.querySelector('text.loopText').setAttribute('transform','translate(1 0)');
 if(kind==='activation-under-caption')svg.append(make('rect',{x:-100,y:-100,width:2000,height:2000,class:'activation0',fill:'#777'}));
 const event=svg.querySelector('[data-et="message"]');
 if(kind==='unknown-marker')event.setAttribute('marker-end','url(#missing-caption-marker)');
 if(kind==='marker-under-caption'){
   const marker=make('marker',{id:'caption-control-marker',refX:0,refY:0,markerWidth:1000,markerHeight:1000,markerUnits:'userSpaceOnUse',orient:'auto'});
   marker.append(make('path',{d:'M 0 0 L 500 0 L 500 1000 L 0 1000 z',fill:'#777',stroke:'none'}));
   svg.querySelector('defs').append(marker);event.setAttribute('marker-end','url(#caption-control-marker)');
 }
 const inputSvg=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let writes=0,trips=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
   if(kind==='measurement-failure'||kind==='late-measurement-failure'&&writes>0){trips++;throw Error('controlled caption measurement failure');}
   return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){writes++;if(kind==='write-failure'&&writes===4){trips++;throw Error('controlled caption write failure');}return set.apply(this,args);};
 try{applied=probe.repair(svg,source,'#fff');}finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 const after=svg.outerHTML;
 return {kind,source,firstApplied,applied,unchanged:after===inputSvg,trips,writes,inputSvg,svg:after,
    clear:probe.clear(svg),readability:probe.readability(svg,'sequenceDiagram',source),
    borderRepairs:svg.querySelectorAll('[data-zg-sequence-caption-border="cleared"]').length,
    transaction:svg.getAttribute('data-zg-sequence-caption-repair')};
}'''


def manuscripts():
    for name in ("caption-branches", "caption-self-tight"):
        path = ROOT / "fixtures/rc36-sequence-caption-cases" / (name + ".mmd")
        base = dict(id=name, baseId=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix())
        yield {**base, "conditions": [(paper, fit, appearance) for paper in ("A4", "A5")
                                    for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8}))]}
        for name in ("benigara", "shiokaze"):
            theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()) if name == "shiokaze" else name
            yield {**base, "id": base["id"] + "-theme-" + name, "theme": theme,
                   "conditions": [(paper, fit, None) for paper in ("A4", "A5") for fit in ("auto", "fixed")]}
        for scale in (.75, 1.25):
            yield {**base, "id": base["id"] + "-scale-" + str(scale).replace(".", ""), "scale": scale,
                   "conditions": [("A5", fit, None) for fit in ("auto", "fixed")]}


def contacts(row):
    def overlap(a, b):
        return (a["x"] < b["x"] + b["width"] - .01 and a["x"] + a["width"] > b["x"] + .01
                and a["y"] < b["y"] + b["height"] - .01 and a["y"] + a["height"] > b["y"] + .01)
    return [dict(message=t["id"], activation=i) for t in row["messageLabelRows"]
            for i, activation in enumerate(row["activationBoxes"]) if overlap(t["box"], activation)]


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest()
              for name, path in (("before", args.previous_dist), ("after", args.dist))}
    if hashes["before"] != RC35_CORE:
        raise ValueError("Expected the immutable RC35 distribution.")
    cases, controls, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-caption-readability-") as temp:
        temporary = Path(temp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_caption_readability.ts", "caption.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser", "--format", "iife",
                            "--outfile", str(temporary / name)], check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="caption.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            saved = context.new_page()
            saved.on("pageerror", lambda error: errors.append(str(error)))
            saved.goto((temporary / "host.html").as_uri())
            for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for manuscript in manuscripts():
                        for paper, fit, appearance in manuscript["conditions"]:
                            key = f'{manuscript["id"]}-{paper}-' + ("padding" if appearance else fit)
                            source = manuscript["source"]
                            changes = {"appearance": appearance} if appearance else {}
                            path = args.output / "svg" / f"{key}-{phase}.svg"
                            theme, scale = manuscript.get("theme", "sumikei"), manuscript.get("scale", 1)
                            row, svg = capture(page, saved, source, paper, fit, theme, scale, changes, path, args.output)
                            row["messageActivationContacts"] = contacts(row)
                            pair = cases.setdefault(key, {**manuscript, "sourceSHA256": sha256(source.encode()).hexdigest(),
                                "request": dict(paper=paper, paperFit=fit, theme=theme, plannedScale=scale, appearance=appearance),
                                "expected": "improved-conditions" if manuscript["baseId"] == "caption-branches" else "retained-self-caption-limit"})
                            pair[phase] = row
                            if fit == "auto" and appearance is None:
                                png = args.output / f"{key}-{phase}.png"
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase != "after":
                                continue
                            before = pair["before"]
                            def check(condition, reason):
                                if not condition:
                                    failures.append([key, reason])
                            check(row["sourcePreserved"], "source-preservation")
                            check(row["savedAudit"] == row["native"].get("readability"), "saved-readability")
                            for field in ("semanticEvents", "semanticFrames", "frameMembers", "actors", "messages", "activations"):
                                check(before[field] == row[field], field)
                            try:
                                compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                            except ValueError as error:
                                failures.append([key, "saved-semantics", str(error)])
                            check(row["minPaintPt"] >= before["minPaintPt"] - .01, "physical-text-size")
                            check(not before["fits"] or row["fits"], "paper-fit-regression")
                            if fit == "fixed" or appearance:
                                check(before["canonicalSHA256"] == row["canonicalSHA256"], "explicit-presentation-control")
                            elif manuscript["baseId"] == "caption-branches":
                                check(row["savedAudit"]["complete"] and row["savedAudit"]["wordSplits"] == 0, "whole-condition-words")
                                check(not row["allCaptionContacts"], "fragment-caption-ink")
                            else:
                                # Long self captions remain an explicit limitation. The
                                # rejected wrap changed native frame membership, so this
                                # control must not claim their intersections were solved.
                                row["retainedSelfCaptionContacts"] = {
                                    "activation": row["messageActivationContacts"],
                                    "intermediateLifeline": row["messageLabelContacts"],
                                }
                            old_contacts = set(map(tuple, before["messageInkContacts"]))
                            check(set(map(tuple, row["messageInkContacts"])) <= old_contacts, "new-message-ink-contact")
                            old_styles = {(t["class"], tuple(t["appearance"])) for t in before["textSizes"]}
                            new_styles = {(t["class"], tuple(t["appearance"])) for t in row["textSizes"]}
                            check(old_styles == new_styles, "text-appearance")
            for paper in ("A4", "A5"):
                target = cases[f"caption-branches-{paper}-auto"]
                markup = (args.output / target["before"]["svgFile"]).read_text()
                for control in DIRECT_CONTROLS:
                    key = f"{paper}-{control}"
                    row = saved.evaluate(DIRECT, dict(markup=markup, source=target["source"], kind=control))
                    expected = control == "available"
                    if row["applied"] != expected or row["unchanged"] == expected:
                        failures.append([key, "transaction-acceptance-or-restoration"])
                    if control in ("available", "idempotent"):
                        if not row["clear"] or row["readability"]["wordSplits"] != 0:
                            failures.append([key, "direct-caption-proof"])
                    if control == "idempotent" and row["firstApplied"] is not True:
                        failures.append([key, "idempotent-setup"])
                    if "failure" in control and row["trips"] < 1:
                        failures.append([key, "fault-not-reached"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        text = row.pop(field)
                        path = args.output / "svg" / f"direct-{key}-{suffix}.svg"
                        path.write_text(text)
                        row[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        row[suffix + "SVGSHA256"] = sha256(text.encode()).hexdigest()
                    row["sourceSHA256"] = sha256(row["source"].encode()).hexdigest()
                    row["passed"] = not any(failure[0] == key for failure in failures)
                    controls[key] = row
            saved.close()
    failures += [["page-error", item] for item in errors] + [["external-request", item] for item in network]
    receipt = dict(version=json.loads((ROOT / "package.json").read_text())["version"], kind="sequence-caption-readability", browser=args.browser,
        passed=not failures, coreSHA256=hashes["after"], beforeSHA256=hashes["before"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
        cases=cases, controls=controls, failures=failures, pageErrors=errors, externalRequests=network,
        moduleSHA256={name: sha256((ROOT / "src" / name).read_bytes()).hexdigest()
                      for name in ("native-sequence-caption.ts", "native-sequence-caption-border.ts",
                                   "native-sequence-caption-ink.ts", "native-sequence-caption-repair.ts")})
    write_json(args.output / f"sequence-caption-readability-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), controls=len(controls), failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
