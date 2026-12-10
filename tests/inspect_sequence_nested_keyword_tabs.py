"""Check broader sequence keyword clearance against the immutable RC39 build.

The matrix binds native-size alt/opt/par/critical/break and nested/sibling tabs
through final public-API SVGs. Fixed and explicit-padding output remains exact.
This focused producer is not the complete release acceptance plan.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from browser_env import browser_session, clean_consumer, write_json
from inspect_sequence_participant_wrap import capture
from inspect_sequence_self_label_clearance import INSTALL_COUNTER, COUNTER
from inspect_sequence_tab_padding import tab_event_contacts
from sequence_keyword_measurement import KEYWORD_GEOMETRY
from sequence_header_measurement import HEADER_GEOMETRY
from sequence_critical_activation_measurement import CRITICAL_FRAME_GEOMETRY
from sequence_critical_activation_receipts import (normalize_critical_frame_extension,
                                                   same_critical_frame_measurement,
                                                   validate_critical_frame_bevel_pair)
from sequence_header_contract import JOINT_HEADER_OWNERS, validate_joint_header_pair
from sequence_header_controls import JOINT_CONTROLS, JOINT_DIRECT, INITIAL_CONTACT_CONTROLS
from verify_rc24 import compare_sequence_semantics

RC39_CORE = "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"
CASES = (
    ("alt-six", "sequence-caption-cases/seq-caption-alt-six.mmd", True),
    ("critical-wide", "rc40-sequence-tab-cases/critical-wide.mmd", True),
    *((name, "rc40-sequence-tab-cases/" + name + ".mmd", True)
      for name in ("opt-six", "break-six", "par-six", "nested-short", "nested-four", "nested-repeated", "sibling")),
    ("nested-caption-control", "sequence-caption-cases/seq-caption-nested-six.mmd", False),
    ("nested-triple-control", "rc40-sequence-tab-cases/nested-triple.mmd", False),
    ("critical-narrow-control", "sequence-caption-cases/seq-caption-critical-six.mmd", False),
)
JOINT_TARGETS = set(JOINT_HEADER_OWNERS)
CRITICAL_TARGET = "critical-narrow-control-sumikei-A4-auto"
COMPACT_CRITICAL_TARGET = "critical-narrow-control-sumikei-A5-auto"
# The existing tab probe already exports the identical native ink reader.
CRITICAL_GEOMETRY = CRITICAL_FRAME_GEOMETRY.replace("ZugumiCriticalActivationProbe", "ZugumiSequenceKeywordTabProbe")
CONTROLS = (
    "available", "idempotent", "source-message", "source-alias", "source-kind", "source-condition",
    "frame-identity", "duplicate-frame", "swapped-frame-ids", "wrong-tab-owner", "nested-frame-position",
    "event-branch", "unknown-marker", "root-transform", "inner-keyword-transform", "unknown-tab-shape",
    "ordinary-text-size", "mixed-keyword-size", "measurement-failure", "late-measurement-failure",
    "write-failure", "late-caption-contact", "late-frame-border", "late-inner-style", "late-root-attribute",
)
DIRECT = r'''({markup,source,kind})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceKeywordTabProbe;
 const frames=[...svg.querySelectorAll('g[data-et="control-structure"]')];
 const word=svg.querySelector('text.labelText'),tab=svg.querySelector('polygon.labelBox');
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source);
 if(kind==='source-message')source=source.replace('verify','verifyChanged');
 if(kind==='source-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='source-kind')source=source.replace('loop ready','opt ready');
 if(kind==='source-condition')source=source.replace('loop ready','loop pending');
 if(kind==='frame-identity')frames[0].setAttribute('data-id','i999');
 if(kind==='duplicate-frame')frames[0].after(frames[0].cloneNode(true));
 if(kind==='swapped-frame-ids'){
  const first=frames[0].getAttribute('data-id'),last=frames[1].getAttribute('data-id');
  frames[0].setAttribute('data-id',last);frames[1].setAttribute('data-id',first);
 }
 if(kind==='wrong-tab-owner'){
  const points=[...tab.points].map(p=>`${p.x+3},${p.y}`).join(' ');tab.setAttribute('points',points);
 }
 if(kind==='nested-frame-position'){
  for(const line of frames[0].querySelectorAll('line.loopLine'))for(const name of ['y1','y2'])
   line.setAttribute(name,String(Number(line.getAttribute(name))+500));
 }
 if(kind==='event-branch'){
  const event=svg.querySelector('[data-et="message"][data-id="i4"]');
  event.setAttribute('y1','90');event.setAttribute('y2','90');
 }
 if(kind==='unknown-marker')svg.querySelector('[data-et="message"]').setAttribute('marker-end','url(#unknown)');
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='inner-keyword-transform')word.setAttribute('transform','translate(1 0)');
 if(kind==='unknown-tab-shape')tab.setAttribute('points','0 0 50 0 25 20');
 if(kind==='mixed-keyword-size')word.style.fontSize='12px';
 if(kind==='late-root-attribute')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
 const inputSvg=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let writes=0,trips=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||kind==='late-measurement-failure'&&writes>0){trips++;throw Error('controlled nested-tab measurement failure')}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  writes++;
  if(kind==='write-failure'&&writes===4){trips++;throw Error('controlled nested-tab write failure')}
  const result=set.apply(this,args);
  if(this.matches('polygon.labelBox')&&args[0]==='points'){
   const box=bbox.call(this);
   if(kind==='late-caption-contact'){
    const caption=svg.querySelector('text.loopText');
    for(const e of [caption,...caption.querySelectorAll('tspan')])for(const [axis,value] of [['x',box.x+box.width/2],['y',box.y+box.height/2]])
     if(e.hasAttribute(axis))set.call(e,axis,String(value));
    trips++;
   }
   if(kind==='late-frame-border'){
    const line=frames[1].querySelector('line.loopLine');
    set.call(line,'y1',String(box.y+box.height/2));set.call(line,'y2',String(box.y+box.height/2));trips++;
   }
   if(kind==='late-inner-style'){set.call(word,'font-weight','900');trips++;}
   if(kind==='late-root-attribute'){
    set.call(svg,'viewBox','0 0 100 100');set.call(svg,'data-unexpected','changed');
    svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#changed');trips++;
   }
  }
  return result;
 };
 try{applied=probe.repair(svg,source,kind==='ordinary-text-size'?16:kind==='mixed-keyword-size'?12:0)}
 finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 return {kind,source,firstApplied,applied,unchanged:svg.outerHTML===inputSvg,trips,writes,inputSvg,svg:svg.outerHTML,
  tabs:probe.measure(svg,source),frameContacts:probe.frameContacts(svg,source),captionsClear:probe.captions(svg),
  keywordGeometry:['available','idempotent'].includes(kind)?captureKeywordGeometry():undefined};
}'''


def manuscripts():
    for name, relative, positive in CASES:
        source_file = "fixtures/" + relative
        source = (ROOT / source_file).read_text()
        for theme in ("sumikei", "benigara") if positive else ("sumikei",):
            for paper in ("A4", "A5"):
                settings = (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})) if (positive and theme == "sumikei") or name in JOINT_TARGETS else (("auto", None),)
                for fit, appearance in settings:
                    yield dict(id=f"{name}-{theme}-{paper}-" + ("padding" if appearance else fit), name=name,
                        source=source, sourceFile=source_file, positive=positive,
                        request=dict(paper=paper, paperFit=fit, theme=theme, plannedScale=1, appearance=appearance))


def caption_contacts(row):
    return {(item["condition"], item["kind"], item["index"]) for item in row["allCaptionContacts"]}


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    distributions = {"before": args.previous_dist, "after": args.dist}
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}
    if hashes["before"] != RC39_CORE:
        raise ValueError("Expected the immutable RC39 distribution.")
    inputs = [ROOT / name for name in (
        "tests/inspect_sequence_nested_keyword_tabs.py", "tests/browser_sequence_keyword_tabs.ts",
        "tests/browser_native_readability.ts", "tests/browser_sequence_participants.ts",
        "src/native-sequence-tab-clearance.ts", "src/native-sequence-participants.ts", "src/native-sequence-tabs.ts",
        "src/native-sequence-message-clearance.ts", "src/native-sequence-self-clearance.ts", "src/native-sequence-height.ts",
        "src/native-sequence-caption-ink.ts", "src/standard-diagram.ts", "scripts/browser_env.py",
        "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_tab_padding.py",
        "tests/sequence_keyword_measurement.py", "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py",
        "tests/sequence_header_measurement.py", "scripts/sequence_header_contract.py", "src/native-sequence-header-clearance.ts",
        "tests/sequence_header_controls.py",
        "tests/sequence_critical_activation_measurement.py", "scripts/sequence_critical_activation_receipts.py",
        "src/native-sequence-critical-activation.ts", "src/native-print.ts",
        "tests/inspect_sequence_lanes.py", "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
        "tests/inspect_native_label_readability.py", "tests/inspect_sequence_caption_replies.py",
        "tests/inspect_sequence_self_label_clearance.py", "scripts/verify_rc24.py",
    )] + [ROOT / "fixtures" / relative for _, relative, _ in CASES]
    frozen = {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in inputs}
    modules = {name: sha256((path / "index.js").read_bytes()).hexdigest() for name, path in distributions.items()}
    runtime_versions = {}
    cases, controls, joint_controls, failures, errors = {}, {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-nested-tabs-") as temp:
        temporary = Path(temp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_keyword_tabs.ts", "tabs.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser", "--format", "iife",
                            "--outfile", str(temporary / name)], check=True, capture_output=True, text=True)
        compiled_probes = {name: sha256((temporary / name).read_bytes()).hexdigest() for name in ("audit.js", "boxes.js", "tabs.js")}
        (temporary / "host.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="tabs.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            saved = context.new_page()
            saved.on("pageerror", lambda error: errors.append(str(error)))
            saved.goto((temporary / "host.html").as_uri())
            saved.evaluate("() => {globalThis.captureKeywordGeometry = (" + KEYWORD_GEOMETRY + ");}")
            saved.evaluate("() => {globalThis.captureHeaderGeometry = (" + HEADER_GEOMETRY + ");}")
            for phase, dist in distributions.items():
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    live_probe = Path(unquote(urlparse(page.url).path)).parent / "nested-frame-probe.js"
                    live_probe.write_bytes((temporary / "tabs.js").read_bytes())
                    page.add_script_tag(url=live_probe.as_uri())
                    runtime_versions[phase] = page.evaluate("()=>Zugumi.version")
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
                        row["tabFrameContacts"] = saved.evaluate("source=>ZugumiSequenceKeywordTabProbe.frameContacts(document.querySelector('svg'),source)", manuscript["source"])
                        row["keywordSizePt"] = max(item["sizePt"] for item in row["textSizes"] if item["class"] == "labelText")
                        row["keywordGeometry"] = saved.evaluate(KEYWORD_GEOMETRY)
                        row["headerGeometry"] = saved.evaluate(HEADER_GEOMETRY)
                        if key in (CRITICAL_TARGET, COMPACT_CRITICAL_TARGET):
                            row["criticalFrameGeometry"] = page.evaluate(CRITICAL_GEOMETRY)
                            row["reopenedCriticalFrameGeometry"] = saved.evaluate(CRITICAL_GEOMETRY)
                        pair = cases.setdefault(key, {**manuscript, "sourceSHA256": sha256(manuscript["source"].encode()).hexdigest()})
                        pair[phase] = row
                        automatic = request["paperFit"] == "auto" and not request["appearance"]
                        if automatic and manuscript["name"] in ("nested-short", "nested-four", "critical-wide", "sibling"):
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
                        target = automatic and ((manuscript["positive"] and (request["paper"] == "A4" or manuscript["name"] == "nested-four")) or (manuscript["name"] in JOINT_TARGETS and request["paper"] == "A4"))
                        if target:
                            check(before["fragmentTabInsetPt"] < 0, "baseline-keyword-overhang")
                            check(row["fragmentTabInsetPt"] >= row["keywordSizePt"] * .2 - .02, "final-keyword-clearance")
                            check(pair["improved"], "keyword-clearance-not-improved")
                            check(before["eventGeometry"] == row["eventGeometry"], "native-event-geometry")
                            check(abs(row["widthPt"] - before["widthPt"]) < .01 and abs(row["heightPt"] - before["heightPt"]) < .01, "native-paper-dimensions")
                            check(provider["render"] <= before["providerCalls"]["render"], "no-new-native-rerender")
                            check(before["tabFrameContacts"] is not None and row["tabFrameContacts"] is not None and
                                  set(row["tabFrameContacts"]) <= set(before["tabFrameContacts"]), "new-tab-frame-contact")
                            if manuscript["name"] in JOINT_TARGETS:
                                import xml.etree.ElementTree as ET
                                def require(condition, reason):
                                    if not condition:
                                        raise ValueError(reason)
                                try:
                                    old_root = ET.fromstring((args.output / before["svgFile"]).read_text())
                                    new_root = ET.fromstring(svg)
                                    if key == CRITICAL_TARGET:
                                        require(same_critical_frame_measurement(row["criticalFrameGeometry"], row["reopenedCriticalFrameGeometry"]),
                                                "Critical frame live and reopened geometry differ")
                                        new_root, pair["criticalFrameExtension"] = normalize_critical_frame_extension(
                                            old_root, new_root, row["criticalFrameGeometry"], require)
                                    pair["shiftedHeaders"] = validate_joint_header_pair(
                                        old_root, new_root,
                                        before["headerGeometry"], row["headerGeometry"], require)
                                except ValueError as error:
                                    failures.append([key, "joint-header-saved-contract", str(error)])
                        compact_critical = key == COMPACT_CRITICAL_TARGET
                        if compact_critical:
                            import xml.etree.ElementTree as ET
                            def require(condition, reason):
                                if not condition:
                                    raise ValueError(reason)
                            try:
                                for observed in (before, row):
                                    require(same_critical_frame_measurement(observed["criticalFrameGeometry"],
                                        observed["reopenedCriticalFrameGeometry"]), "Compact critical live and reopened geometry differ")
                                pair["criticalFrameExtension"] = validate_critical_frame_bevel_pair(
                                    ET.fromstring((args.output / before["svgFile"]).read_text()), ET.fromstring(svg),
                                    before["criticalFrameGeometry"], row["criticalFrameGeometry"], require)
                            except ValueError as error:
                                failures.append([key, "compact-critical-saved-contract", str(error)])
                            check([list(contact) for contact in before["tabEventContacts"]] == [["i8", 5, "activation", 0], ["i8", 6, "activation", 0]]
                                  and row["tabEventContacts"] == [], "compact-critical-activation-clearance")
                            for field in ("widthPt", "heightPt", "minPaintPt", "fragmentTabInsetPt", "keywordSizePt"):
                                check(abs(before[field]-row[field]) < .001, "compact-critical-unchanged-" + field)
                            for field in ("eventGeometry", "providerCalls"):
                                check(before[field] == row[field], "compact-critical-unchanged-" + field)
                        if not target and not compact_critical:
                            check(before["canonicalSHA256"] == row["canonicalSHA256"], "protected-presentation-control")
            target = cases.get("nested-repeated-sumikei-A4-auto")
            if target:
                for kind in CONTROLS:
                    result = saved.evaluate(DIRECT, dict(markup=(args.output / target["before"]["svgFile"]).read_text(), source=target["source"], kind=kind))
                    expected = kind == "available"
                    if result["applied"] != expected or result["unchanged"] == expected:
                        failures.append([kind, "transaction-acceptance-or-restoration"])
                    if kind == "idempotent" and result["firstApplied"] is not True:
                        failures.append([kind, "idempotent-setup"])
                    if ("failure" in kind or kind.startswith("late-")) and result["trips"] < 1:
                        failures.append([kind, "fault-not-reached"])
                    if expected and (not result.get("tabs") or result["tabs"]["count"] != 2 or result["tabs"]["minimumInsetPx"] < 3.18 or result["captionsClear"] is not True):
                        failures.append([kind, "direct-nested-clearance"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"direct-{kind}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not any(failure[0] == kind for failure in failures)
                    controls[kind] = result
            for target_name in sorted(JOINT_TARGETS):
                target_key = target_name + "-sumikei-A4-auto"
                target = cases.get(target_key)
                if not target:
                    continue
                for kind in JOINT_CONTROLS + (INITIAL_CONTACT_CONTROLS if target_name == "nested-caption-control" else ()):
                    key = target_name + ":" + kind
                    result = saved.evaluate(JOINT_DIRECT, dict(markup=(args.output / target["before"]["svgFile"]).read_text(),
                                                               source=target["source"], kind=kind, owner=JOINT_HEADER_OWNERS[target_name]))
                    expected = kind == "available"
                    if result.get("thrown") or result.get("applied") != expected or result["unchanged"] == expected:
                        failures.append([key, "joint-transaction-acceptance-or-restoration"])
                    if kind == "idempotent" and result.get("firstApplied") is not True:
                        failures.append([key, "joint-idempotent-setup"])
                    if ("failure" in kind or kind.startswith("late-")) and result["trips"] < 1:
                        failures.append([key, "joint-fault-not-reached"])
                    if kind.startswith("late-") and (result["headerWrites"] < 1 or result["tabWrites"] < 1):
                        failures.append([key, "joint-fault-before-live-header-write"])
                    if expected and (not result.get("tabs") or result["tabs"]["minimumInsetPx"] < 3.18 or result["captionsClear"] is not True):
                        failures.append([key, "joint-final-clearance"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"joint-{target_name}-{kind}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["targetCase"] = target_key
                    result["passed"] = not any(failure[0] == key for failure in failures)
                    joint_controls[key] = result
            saved.close()
    failures.extend([["page-error", item] for item in errors] + [["external-request", item] for item in network])
    if frozen != {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in inputs}:
        failures.append(["source-changed-during-comparison"])
    if hashes != {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}:
        failures.append(["distribution-changed-during-comparison"])
    if modules != {name: sha256((path / "index.js").read_bytes()).hexdigest() for name, path in distributions.items()}:
        failures.append(["module-changed-during-comparison"])
    version = json.loads((ROOT / "package.json").read_text())["version"]
    if runtime_versions != {"before": "0.1.0-rc.39", "after": version}:
        failures.append(["runtime-version-mismatch"])
    improved = [key for key, pair in cases.items() if pair["improved"]]
    receipt = dict(version=version, runtimeVersion=runtime_versions.get("after"), baselineRuntimeVersion=runtime_versions.get("before"),
        moduleSHA256=modules["after"], baselineModuleSHA256=modules["before"], kind="sequence-nested-keyword-tabs",
        browser=args.browser, baselineVersion="0.1.0-rc.39", passed=not failures, coreSHA256=hashes["after"],
        beforeSHA256=hashes["before"], producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
        probeSHA256=frozen["tests/browser_sequence_keyword_tabs.ts"], compiledProbeSHA256=compiled_probes,
        measurementSHA256={name: frozen[name] for name in ("tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_lanes.py",
            "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py",
            "tests/sequence_critical_activation_measurement.py")},
        cases=cases, directControls=controls, jointDirectControls=joint_controls, improved=improved, failures=failures, pageErrors=errors,
        externalRequests=network, developmentOnly=bool(args.focus), inputSHA256=frozen)
    write_json(args.output / f"sequence-nested-keyword-tabs-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), directControls=len(controls), jointDirectControls=len(joint_controls), improved=len(improved), failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--focus", help="Development-only substring filter; omit for the full focused matrix.")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
