"""Compare source-bound, whole-word self-message geometry with immutable RC36."""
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

RC36_CORE = "3b8a685623ad9e2cae3b91ff49ed2460013e70b9ec5a58205dd64784b9d528b8"


def manuscripts():
    for name in ("self-tight", "self-markers", "self-authored-frame", "self-authored-message-control"):
        path = ROOT / "fixtures/rc37-sequence-self-cases" / (name + ".mmd")
        base = dict(id=name, baseId=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix())
        yield {**base, "conditions": [(paper, fit, appearance) for paper in ("A4", "A5")
                                    for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8}))]}
        if name != "self-tight":
            continue
        for theme_name in ("benigara", "shiokaze"):
            theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()) if theme_name == "shiokaze" else theme_name
            yield {**base, "id": name + "-theme-" + theme_name, "theme": theme,
                   "conditions": [(paper, fit, None) for paper in ("A4", "A5") for fit in ("auto", "fixed")]}
        for scale in (.75, 1.25):
            yield {**base, "id": name + "-scale-" + str(scale).replace(".", ""), "scale": scale,
                   "conditions": [("A5", fit, None) for fit in ("auto", "fixed")]}


INSTALL_COUNTER = r'''() => {
 const state={parse:0,render:0},parse=mermaid.parse,render=mermaid.render;
 window.selfLabelProvider=state;
 mermaid.parse=function(...args){state.parse++;return parse.apply(this,args)};
 mermaid.render=function(...args){state.render++;return render.apply(this,args)};
 state.restore=()=>{mermaid.parse=parse;mermaid.render=render};
}'''
COUNTER = r'''() => {const s=window.selfLabelProvider;s.restore();return {parse:s.parse,render:s.render};}'''

DIRECT_CONTROLS = ("available", "idempotent", "source-mismatch", "actor-alias", "frame-identity",
                   "root-transform", "actor-transform", "unknown-curve", "unknown-marker", "activation-owner",
                   "actor-box-overflow", "oversized-caption-patch", "invalid-paper-width", "measurement-failure", "late-measurement-failure", "write-failure")
DIRECT = r'''({markup,source,paperWidth,kind}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceSelfLabelProbe;
 const wrapper=[...svg.children].find(e=>e.localName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper){const scale=Number(wrapper.getAttribute('transform').slice(6,-1));if(!Number.isFinite(scale)||scale<=0)throw Error('unknown final scale');wrapper.removeAttribute('transform');svg.setAttribute('viewBox',svg.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/scale).join(' '));}
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source,paperWidth);
 if(kind==='source-mismatch')source=source.replace('InventoryTransactionReady','DifferentTransactionReady');
 if(kind==='actor-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='frame-identity')svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i999');
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='actor-transform')svg.querySelector('text.actor').setAttribute('transform','translate(1 0)');
 const event=svg.querySelector('path[data-et="message"]');
 if(kind==='unknown-curve')event.setAttribute('d','M 100 100 L 120 120 L 100 140');
 if(kind==='unknown-marker')event.setAttribute('marker-end','url(#unknown-self-marker)');
 if(kind==='activation-owner'){const rect=svg.querySelector('rect[class^="activation"]');rect.setAttribute('x',String(Number(rect.getAttribute('x'))+30));}
 if(kind==='actor-box-overflow'){const rect=svg.querySelector('rect.actor-top'),center=Number(rect.getAttribute('x'))+Number(rect.getAttribute('width'))/2;rect.setAttribute('x',String(center-.5));rect.setAttribute('width','1');}
 if(kind==='oversized-caption-patch'){
  const row=svg.querySelector('text.loopText'),previous=row.previousElementSibling;
  const patch=previous?.matches('rect[data-zg-sequence-caption-background]')?previous:document.createElementNS(svg.namespaceURI,'rect');
  for(const[k,v]of Object.entries({'data-zg-sequence-caption-background':'paper',x:-100,y:-100,width:2000,height:2000,fill:'#fff'}))patch.setAttribute(k,String(v));
  row.before(patch);
 }
 if(kind==='invalid-paper-width')paperWidth=0;
 const inputSvg=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let writes=0,trips=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||kind==='late-measurement-failure'&&writes>0){trips++;throw Error('controlled self-label measurement failure');}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){writes++;if(kind==='write-failure'&&writes>=4){trips++;throw Error('controlled self-label write failure');}return set.apply(this,args);};
 try{applied=probe.repair(svg,source,paperWidth);}finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 const after=svg.outerHTML;
 return {kind,source,firstApplied,applied,unchanged:after===inputSvg,trips,writes,inputSvg,svg:after,audit:probe.audit(svg,source)};
}'''


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest()
              for name, path in (("before", args.previous_dist), ("after", args.dist))}
    if hashes["before"] != RC36_CORE:
        raise ValueError("Expected the immutable RC36 distribution.")
    inputs = [Path(__file__), ROOT / "tests/browser_sequence_self_label_clearance.ts",
              ROOT / "src/native-sequence-self-label.ts", ROOT / "src/native-sequence-caption-columns.ts",
              *sorted((ROOT / "fixtures/rc37-sequence-self-cases").glob("*.mmd"))]
    input_hashes = {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in inputs}
    cases, controls, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-self-label-") as temp:
        temporary = Path(temp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_self_label_clearance.ts", "self.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser", "--format", "iife",
                            "--outfile", str(temporary / name)], check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="self.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            saved = context.new_page()
            saved.on("pageerror", lambda error: errors.append(str(error)))
            saved.goto((temporary / "host.html").as_uri())
            for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for manuscript in manuscripts():
                        if args.focus and manuscript["id"] != args.focus:
                            continue
                        for paper, fit, appearance in manuscript["conditions"]:
                            key = f'{manuscript["id"]}-{paper}-' + ("padding" if appearance else fit)
                            source = manuscript["source"]
                            changes = {"appearance": appearance} if appearance else {}
                            path = args.output / "svg" / f"{key}-{phase}.svg"
                            theme, scale = manuscript.get("theme", "sumikei"), manuscript.get("scale", 1)
                            page.evaluate(INSTALL_COUNTER)
                            try:
                                row, svg = capture(page, saved, source, paper, fit, theme, scale, changes, path, args.output)
                            finally:
                                provider = page.evaluate(COUNTER)
                            row["providerCalls"] = provider
                            row["selfLabelRepairApplied"] = 'data-zg-sequence-self-label="whole-word-lane"' in svg
                            pair = cases.setdefault(key, {**manuscript, "sourceSHA256": sha256(source.encode()).hexdigest(),
                                "request": dict(paper=paper, paperFit=fit, theme=theme, plannedScale=scale, appearance=appearance),
                                "expected": "retained-authored-message" if manuscript["baseId"] == "self-authored-message-control" else
                                    "bounded-automatic-control" if manuscript["id"] != manuscript["baseId"] else "whole-self-labels"})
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
                            for field in ("semanticEvents", "semanticFrames", "frameMembers", "actors", "messages", "activations", "actorRows", "fragmentRows"):
                                check(before[field] == row[field], field)
                            try:
                                compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                            except ValueError as error:
                                failures.append([key, "saved-semantics", str(error)])
                            check(row["minPaintPt"] >= before["minPaintPt"] - .01, "physical-text-size")
                            check(not before["fits"] or row["fits"], "paper-fit-regression")
                            check(provider["parse"] == 1 and provider["render"] == row["native"]["considered"] <= 5, "provider-budget")
                            check(row["savedAudit"]["wordSplits"] <= before["savedAudit"]["wordSplits"], "whole-word-preservation")
                            if fit == "fixed" or appearance or manuscript["baseId"] == "self-authored-message-control":
                                check(before["canonicalSHA256"] == row["canonicalSHA256"], "explicit-presentation-control")
                            else:
                                if manuscript["id"] == manuscript["baseId"] or row["selfLabelRepairApplied"]:
                                    check(not row["messageInkContacts"], "self-label-ink-clearance")
                                else:
                                    check(before["canonicalSHA256"] == row["canonicalSHA256"], "declined-candidate-preservation")
                                check(not row["allCaptionContacts"], "condition-caption-ink")
            for paper in ("A4", "A5"):
                target = cases.get(f"self-tight-{paper}-auto")
                if target is None:
                    continue
                for control in DIRECT_CONTROLS:
                    key = f"{control}-{paper}"
                    result = saved.evaluate(DIRECT, dict(markup=(args.output / target["before"]["svgFile"]).read_text(),
                        source=target["source"], paperWidth=target["before"]["paperBounds"]["widthPt"] / .75, kind=control))
                    expected = control == "available"
                    if result["applied"] != expected or result["unchanged"] == expected:
                        failures.append([key, "transaction-acceptance-or-restoration"])
                    if control in ("available", "idempotent") and (not result.get("audit") or result["audit"]["contacts"]):
                        failures.append([key, "direct-message-ink-proof"])
                    if control == "idempotent" and result["firstApplied"] is not True:
                        failures.append([key, "idempotent-setup"])
                    if "failure" in control and result["trips"] < 1:
                        failures.append([key, "fault-not-reached"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"direct-{key}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not any(failure[0] == key for failure in failures)
                    controls[key] = result
            saved.close()
    failures += [["page-error", item] for item in errors] + [["external-request", item] for item in network]
    if input_hashes != {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in inputs}:
        failures.append(["source-changed-during-comparison"])
    if any(sha256((path / "zugumi.js").read_bytes()).hexdigest() != hashes[name]
           for name, path in (("before", args.previous_dist), ("after", args.dist))):
        failures.append(["distribution-changed-during-comparison"])
    receipt = dict(version=json.loads((ROOT / "package.json").read_text())["version"], kind="sequence-self-label-clearance", browser=args.browser,
        passed=not failures, coreSHA256=hashes["after"], beforeSHA256=hashes["before"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
        cases=cases, directControls=controls, failures=failures, pageErrors=errors, externalRequests=network,
        developmentOnly=bool(args.focus), inputSHA256=input_hashes,
        moduleSHA256={name: sha256((ROOT / "src" / name).read_bytes()).hexdigest()
                      for name in ("native-sequence-self-label.ts", "native-sequence-caption-columns.ts")})
    write_json(args.output / f"sequence-self-label-clearance-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), directControls=len(controls), failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--focus", help="Optional development-only manuscript filter; omit for acceptance.")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
