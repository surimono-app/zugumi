"""Check native-size fragment keyword clearance against immutable RC38.

Twenty-four cases per browser cover two manuscripts, two font themes, A4/A5,
and automatic, fixed and explicit-padding requests. Direct controls exercise
source matching, event ink, idempotence and complete transaction restoration.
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
from inspect_sequence_self_label_clearance import INSTALL_COUNTER, COUNTER
from inspect_sequence_tab_padding import tab_event_contacts
from verify_rc24 import compare_sequence_semantics


RC38_CORE = "6ab9ef5677f90ace1e32d8ab81b63f8265d28294c6df2b1fee6635df9a2b4411"
DIRECT_CONTROLS = (
    "available", "idempotent", "source-mismatch", "actor-alias", "frame-identity",
    "root-transform", "keyword-transform", "unknown-shape", "unknown-marker", "activation-owner",
    "non-loop", "multiple-frames",
    "measurement-failure", "late-measurement-failure", "write-failure",
    "late-event-contact", "late-caption-contact", "late-message-style", "late-root-attribute",
    "ordinary-text-size",
)
DIRECT = r'''({markup,source,kind}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceKeywordTabProbe;
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source);
 if(kind==='late-root-attribute')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
 if(kind==='source-mismatch')source=source.replace('InventoryTransactionReady','DifferentTransactionReady');
 if(kind==='actor-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='frame-identity')svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i999');
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='keyword-transform')svg.querySelector('text.labelText').setAttribute('transform','translate(1 0)');
 if(kind==='unknown-shape')svg.querySelector('polygon.labelBox').setAttribute('points','0 0 50 0 25 20');
 if(kind==='non-loop'){
  source=source.replace('loop OrderService','opt OrderService');
  // Source and drawn frame kind must still agree after supporting other kinds.
 }
 if(kind==='multiple-frames'){
  const frame=svg.querySelector('g[data-et="control-structure"]');frame.after(frame.cloneNode(true));
 }
 if(kind==='unknown-marker')svg.querySelector('[data-et="message"]').setAttribute('marker-end','url(#unknown-marker)');
 if(kind==='activation-owner'){
  const activation=svg.querySelector('rect[class^="activation"]');
  activation.setAttribute('x',String(Number(activation.getAttribute('x'))+30));
 }
 const inputSvg=svg.outerHTML,before=probe.measure(svg,source);
 const bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let writes=0,trips=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||kind==='late-measurement-failure'&&writes>0){
   trips++;throw Error('controlled keyword-tab measurement failure');
  }
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  writes++;
  if(kind==='write-failure'&&writes===2){trips++;throw Error('controlled keyword-tab write failure');}
  const result=set.apply(this,args);
  if(this.matches('polygon.labelBox')&&args[0]==='points'){
   const tab=bbox.call(this);
   if(kind==='late-event-contact'){
    const event=svg.querySelector('line[data-et="message"]');
    set.call(event,'x1',String(tab.x+2));set.call(event,'x2',String(tab.x+tab.width-2));
    set.call(event,'y1',String(tab.y+tab.height/2));set.call(event,'y2',String(tab.y+tab.height/2));trips++;
   }
   if(kind==='late-caption-contact'){
    const caption=svg.querySelector('text.loopText');
    for(const element of [caption,...caption.querySelectorAll('tspan')]){
     if(element.hasAttribute('x'))set.call(element,'x',String(tab.x+tab.width/2));
     if(element.hasAttribute('y'))set.call(element,'y',String(tab.y+tab.height/2));
    }
    trips++;
   }
   if(kind==='late-message-style'){
    set.call(svg.querySelector('text.messageText'),'font-weight','900');trips++;
   }
   if(kind==='late-root-attribute'){
    set.call(svg,'viewBox','0 0 100 100');set.call(svg,'data-unexpected','changed');
    svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#changed');trips++;
   }
  }
  return result;
 };
 try{applied=probe.repair(svg,source,kind==='ordinary-text-size'?16:0);}finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 const result=svg.outerHTML;
 return {kind,source,firstApplied,applied,unchanged:result===inputSvg,trips,writes,
  before,after:probe.measure(svg,source),captionsClear:probe.captions(svg),inputSvg,svg:result};
}'''


def manuscripts():
    for name in ("self-tight", "self-authored-frame"):
        path = ROOT / "fixtures/rc37-sequence-self-cases" / (name + ".mmd")
        for theme in ("sumikei", "benigara"):
            for paper in ("A4", "A5"):
                for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})):
                    yield dict(id=f"{name}-{theme}-scale-100-{paper}-" + ("padding" if appearance else fit),
                        source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(),
                        request=dict(paper=paper, paperFit=fit, theme=theme, plannedScale=1, appearance=appearance))


def caption_contacts(row):
    return {(item["condition"], item["kind"], item["index"]) for item in row["allCaptionContacts"]}


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    distributions = {"before": args.previous_dist, "after": args.dist}
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}
    if hashes["before"] != RC38_CORE:
        raise ValueError("Expected the immutable RC38 distribution.")
    source_names = (
        "tests/inspect_sequence_keyword_tab_clearance.py", "tests/browser_sequence_keyword_tabs.ts",
        "src/native-sequence-tab-clearance.ts", "src/native-sequence-participants.ts", "src/native-sequence-tabs.ts",
        "src/native-sequence-caption-ink.ts", "src/standard-diagram.ts", "scripts/browser_env.py",
        "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_tab_padding.py",
        "tests/inspect_sequence_self_label_clearance.py",
    )
    inputs = [*(ROOT / name for name in source_names),
              *sorted((ROOT / "fixtures/rc37-sequence-self-cases").glob("*.mmd"))]
    input_hashes = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in inputs}
    cases, controls, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-keyword-tabs-") as temp:
        temporary = Path(temp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_keyword_tabs.ts", "tabs.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser", "--format", "iife",
                            "--outfile", str(temporary / name)], check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="tabs.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            saved = context.new_page()
            saved.on("pageerror", lambda error: errors.append(str(error)))
            saved.goto((temporary / "host.html").as_uri())
            for phase, dist in distributions.items():
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for manuscript in manuscripts():
                        key, request = manuscript["id"], manuscript["request"]
                        if args.focus and args.focus not in key:
                            continue
                        path = args.output / "svg" / f"{key}-{phase}.svg"
                        changes = {"appearance": request["appearance"]} if request["appearance"] else {}
                        page.evaluate(INSTALL_COUNTER)
                        try:
                            row, svg = capture(page, saved, manuscript["source"], request["paper"], request["paperFit"],
                                request["theme"], 1, changes, path, args.output)
                        finally:
                            provider = page.evaluate(COUNTER)
                        row["providerCalls"] = provider
                        row["tabEventContacts"] = sorted(tab_event_contacts(row))
                        row["keywordSizePt"] = min(item["sizePt"] for item in row["textSizes"] if item["class"] == "labelText")
                        pair = cases.setdefault(key, {**manuscript, "sourceSHA256": sha256(manuscript["source"].encode()).hexdigest()})
                        pair[phase] = row
                        automatic = request["paperFit"] == "auto" and not request["appearance"]
                        if automatic:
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
                        check(abs(row["savedBoxAudit"]["fragmentTabInsetPt"] - row["fragmentTabInsetPt"]) < .01, "saved-tab-inset")
                        for field in ("semanticEvents", "semanticFrames", "frameMembers", "actors", "messages", "activations", "actorRows", "fragmentRows", "blankRows"):
                            check(before[field] == row[field], field)
                        try:
                            compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                        except ValueError as error:
                            failures.append([key, "saved-semantics", str(error)])
                        check(row["minPaintPt"] >= before["minPaintPt"] - .01, "physical-text-size")
                        check(not before["fits"] or row["fits"], "paper-fit-regression")
                        check(provider["parse"] == 1 and provider["render"] == row["native"]["considered"] <= 5, "provider-budget")
                        check(row["savedAudit"]["wordSplits"] <= before["savedAudit"]["wordSplits"], "whole-word-preservation")
                        check(set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])), "new-message-contact")
                        check(caption_contacts(row) <= caption_contacts(before), "new-caption-contact")
                        check(tab_event_contacts(row) <= tab_event_contacts(before), "new-tab-event-contact")
                        check({(item["class"], tuple(item["appearance"])) for item in row["textSizes"]} ==
                              {(item["class"], tuple(item["appearance"])) for item in before["textSizes"]}, "authored-appearance")
                        for field in ("outsideLabels", "overlappingLabels", "overfullLabels"):
                            check(row["native"][field] is not None and before["native"][field] is not None and row["native"][field] <= before["native"][field], field)
                        pair["improved"] = row["fragmentTabInsetPt"] > before["fragmentTabInsetPt"] + .5
                        if automatic and request["paper"] == "A4":
                            check(before["fragmentTabInsetPt"] < 0, "baseline-keyword-overhang")
                            check(row["fragmentTabInsetPt"] >= row["keywordSizePt"] * .2 - .02, "final-keyword-clearance")
                            check(pair["improved"], "keyword-clearance-not-improved")
                            check(before["eventGeometry"] == row["eventGeometry"], "native-event-geometry")
                            check(abs(row["widthPt"] - before["widthPt"]) < .01 and abs(row["heightPt"] - before["heightPt"]) < .01, "native-paper-dimensions")
                            check(provider["render"] <= before["providerCalls"]["render"], "no-new-native-rerender")
                        if not automatic:
                            check(before["canonicalSHA256"] == row["canonicalSHA256"], "explicit-presentation-control")
            target = cases.get("self-tight-benigara-scale-100-A4-auto")
            if target:
                for kind in DIRECT_CONTROLS:
                    result = saved.evaluate(DIRECT, dict(markup=(args.output / target["before"]["svgFile"]).read_text(), source=target["source"], kind=kind))
                    expected = kind == "available"
                    if result["applied"] != expected or result["unchanged"] == expected:
                        failures.append([kind, "transaction-acceptance-or-restoration"])
                    if kind == "idempotent" and result["firstApplied"] is not True:
                        failures.append([kind, "idempotent-setup"])
                    if ("failure" in kind or kind.startswith("late-")) and result["trips"] < 1:
                        failures.append([kind, "fault-not-reached"])
                    if expected and (not result.get("after") or result["after"]["minimumInsetPx"] < 3.2 - .02 or result["captionsClear"] is not True):
                        failures.append([kind, "direct-keyword-clearance"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"direct-{kind}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not any(failure[0] == kind for failure in failures)
                    controls[kind] = result
            saved.close()
    improved = [key for key, pair in cases.items() if pair["improved"]]
    if not improved:
        failures.append(["no-improved-keyword-tab"])
    failures.extend([["page-error", item] for item in errors] + [["external-request", item] for item in network])
    if input_hashes != {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in inputs}:
        failures.append(["source-changed-during-comparison"])
    if hashes != {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}:
        failures.append(["distribution-changed-during-comparison"])
    receipt = dict(version=json.loads((ROOT / "package.json").read_text())["version"],
        kind="sequence-keyword-tab-clearance", browser=args.browser, baselineVersion="0.1.0-rc.38",
        passed=not failures, coreSHA256=hashes["after"], beforeSHA256=hashes["before"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
        cases=cases, directControls=controls, improved=improved, failures=failures,
        pageErrors=errors, externalRequests=network, developmentOnly=bool(args.focus), inputSHA256=input_hashes)
    write_json(args.output / f"sequence-keyword-tab-clearance-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), directControls=len(controls), improved=improved, failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--focus", help="Development-only substring filter; omit for acceptance.")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
