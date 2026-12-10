"""Compare independent sequence-tab candidates with the immutable RC33 bundle.

The original fragment candidate remains available. A prepared variant must
increase final tab padding while retaining text size, complete source labels,
authored rows, message/activation semantics, and fitting A4/A5 output. Fixed
layout, explicit padding and authored participant presentation remain controls.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import compare_sequence_semantics
from inspect_sequence_participant_wrap import TARGETS, capture, TEXT_ROWS, DIRECT_BOXES
from inspect_sequence_message_themes import THEMES
from sequence_header_measurement import HEADER_GEOMETRY
from sequence_keyword_measurement import KEYWORD_GEOMETRY
from sequence_tab_legacy_contract import NATIVE_HEADER_CASES, validate_native_header_pair

TAB_HEADER_GEOMETRY = HEADER_GEOMETRY.replace(
    "ZugumiSequenceKeywordTabProbe", "ZugumiSequenceTabProbe"
)


RC33_CORE = "0b99a61b840257b20966d8cbe95cfe7ad238dcd9270113808a56eeaefdfd4598"
DIRECT_TABS = DIRECT_BOXES.replace(
    "window.ZugumiSequenceParticipantProbe.fit", "window.ZugumiSequenceTabProbe.fit"
).replace(
    "writes===4", "writes===2"
).replace(
    "let applied;",
    "const actorsBefore=[...svg.querySelectorAll('g[data-et=\"participant\"]')].map(g=>g.outerHTML);let applied;",
).replace(
    "return {applied,unchanged:",
    "return {actorsUnchanged:JSON.stringify(actorsBefore)===JSON.stringify([...svg.querySelectorAll('g[data-et=\"participant\"]')].map(g=>g.outerHTML)),applied,unchanged:",
)
INSTALL_FAULT = r'''kind => {
 const state={kind,calls:0,trips:0};
 const render=mermaid.render,bbox=SVGGraphicsElement.prototype.getBBox;
 state.restore=()=>{mermaid.render=render;SVGGraphicsElement.prototype.getBBox=bbox};
 window.tabFault=state;
 mermaid.render=async function(...args){
  state.calls++;
  if(state.calls===5&&kind==='render-failure'){state.trips++;throw Error('controlled tab render failure')}
  const result=await render.apply(this,args);
  if(state.calls===5&&kind==='post-render-failure'){state.trips++;throw Error('controlled tab post-render failure')}
  if(state.calls===5&&kind==='measurement-failure'){
   state.id=new DOMParser().parseFromString(result.svg,'image/svg+xml').documentElement.id;
  }
  return result;
 };
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(state.id&&this.closest('svg')?.id===state.id&&this.matches('text.labelText')){
   state.trips++;throw Error('controlled tab measurement failure');
  }
  return bbox.apply(this,args);
 };
}'''

DIRECT_TAB_INK = r'''({svg:markup,source,kind})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceTabProbe;
 const polygon=svg.querySelector('polygon.labelBox'),word=polygon.parentElement.querySelector('text.labelText');
 const left=polygon.points[0].x,tabTop=polygon.points[0].y;
 polygon.setAttribute('points',[left,tabTop,left+50,tabTop,left+50,tabTop+13,left+41.6,tabTop+20,left,tabTop+20].join(' '));
 word.setAttribute('x',String(left+25));word.setAttribute('y',String(tabTop+13));
 const measured=probe.ink(svg);
 if(!measured)throw Error('The admitted baseline must have measurable ink');
 const old=polygon.getBBox(),active=svg.querySelector('rect[class^="activation"]');
 let right,top=old.y;
 if(kind==='tab-event-new-activation'||kind==='tab-event-existing-contact'){
  const b=measured.ink.get(active);
  right=kind==='tab-event-new-activation'?b.left-3:b.right+1;
 }else if(kind==='tab-event-new-message'){
  const event=svg.querySelector('[data-et="message"]'),b=measured.ink.get(event);
  right=b.left-3;top=(b.top+b.bottom)/2-8;
 }else if(kind==='tab-event-new-marker'){
  const b=measured.markerOwners[0].box;
  right=b.left-3;top=(b.top+b.bottom)/2-8;
 }
 if(right!==undefined){
  const dx=right-old.x-old.width,dy=top-old.y;
  polygon.setAttribute('points',[...polygon.points].map(p=>`${p.x+dx},${p.y+dy}`).join(' '));
  for(const element of [word,...word.querySelectorAll('tspan')])for(const [name,delta] of [['x',dx],['y',dy]]){
   if(element.hasAttribute(name))element.setAttribute(name,String(Number(element.getAttribute(name))+delta));
  }
 }
 if(kind==='tab-event-unknown-owner')active.setAttribute('x',String(Number(active.getAttribute('x'))+19));
 if(kind==='tab-event-unmeasured-marker'){
  const owner=measured.markerOwners[0],id=/^url\(#(.+)\)$/.exec(owner.element.getAttribute(owner.end))[1];
  [...svg.querySelectorAll('marker')].find(marker=>marker.id===id).setAttribute('orient','37');
 }
 const inputSvg=new XMLSerializer().serializeToString(svg);
 const before=probe.measure(svg,source);
 const measureUnchanged=inputSvg===new XMLSerializer().serializeToString(svg);
 const applied=probe.fit(svg,source),after=probe.measure(svg,source);
 const afterSvg=new XMLSerializer().serializeToString(svg);
 const candidate=tabs=>({textKey:source,textCount:20,outsideLabels:0,overfullLabels:0,overlappingLabels:0,
  readability:{complete:true,signature:source,wordSplits:0,stackedLabels:0},smallestTextPt:9,scale:1,tabs});
 const accepted=probe.prefer(candidate(before),candidate(after));
 const added=after?.ink?.contacts.filter(key=>!before?.ink?.contacts.includes(key))??[];
 return {applied,accepted,measureUnchanged,before,after,added,
  originalRetained:(accepted?afterSvg:inputSvg)===inputSvg,inputSvg,svg:afterSvg};
}'''


SOURCE_INPUTS = ("tests/inspect_sequence_tab_padding.py", "scripts/browser_env.py", "scripts/verify_rc24.py", "tests/inspect_sequence_participant_wrap.py",
           "tests/inspect_sequence_lanes.py", "tests/inspect_sequence_density.py", "tests/inspect_sequence_columns.py",
           "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py",
           "tests/browser_native_readability.ts", "tests/browser_sequence_tabs.ts", "src/native-sequence-tabs.ts",
           "src/native-sequence-participants.ts", "src/native-sequence-message-clearance.ts",
           "src/native-sequence-self-clearance.ts", "src/native-sequence-height.ts",
           "src/native-trials.ts", "src/standard-diagram.ts",
           "tests/sequence_header_measurement.py", "tests/sequence_keyword_measurement.py",
           "scripts/sequence_tab_legacy_contract.py", "scripts/sequence_header_contract.py",
           "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py",
           "scripts/sequence_same_row_contract.py")

def manuscripts():
    cases = []
    for folder, name in TARGETS:
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        cases.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(),
                          target=True, conditions=[(paper, fit, padding) for paper in ("A4", "A5")
                                                   for fit, padding in (("auto", None), ("fixed", None), ("auto", 8))]))
    for folder, name in (("rc33-sequence-cases", "participant-authored-break"),
                         ("rc33-sequence-cases", "participant-human-actor"),
                         ("sequence-lane-cases", "seq-lane-self-control"),
                         ("sequence-lane-cases", "seq-lane-middle-both")):
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        cases.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(),
                          protected="rc33" in folder))
    for name in THEMES:
        if name == "sumikei":
            continue
        theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()) if name == "shiokaze" else name
        cases.append(dict(id="theme-" + name, source=cases[2]["source"], sourceFile=cases[2]["sourceFile"],
                          theme=theme, conditions=[("A5", "auto", None), ("A5", "fixed", None)]))
    for base in cases[:3]:
        for scale in (.75, 1.25):
            cases.append(dict(id=base["id"] + "-scale-" + str(scale).replace(".", ""), source=base["source"],
                              sourceFile=base["sourceFile"], scale=scale,
                              conditions=[("A5", "auto", None), ("A5", "fixed", None)]))
    return cases


def tab_event_contacts(row):
    """Compare conservative tab/text boxes with ordered event-ink boxes.

    A tab can already cover its own participant activation at a frame header.
    Preserve those existing pairs, while rejecting contacts with a new event.
    """
    result = set()
    for index, tab in enumerate(row["frameInk"]):
        if tab["kind"] != "tab":
            continue
        a = tab["box"]
        for kind, boxes in (("message", row["messageBoxes"]), ("activation", row["activationBoxes"])):
            for event, b in enumerate(boxes):
                if (a["x"] < b["x"] + b["width"] - .01 and a["x"] + a["width"] > b["x"] + .01 and
                        a["y"] < b["y"] + b["height"] - .01 and a["y"] + a["height"] > b["y"] + .01):
                    result.add((tab["frame"], index, kind, event))
    return result


def compare_pair(pair, key, output, failures):
    before, after = pair["before"], pair["after"]
    def check(value, reason):
        if not value:
            failures.append([key, reason])
    check(after["sourcePreserved"], "source-preserved")
    compare_sequence_semantics((output / before["svgFile"]).read_text(),
                              (output / after["svgFile"]).read_text(), key)
    for field in ("text", "messages", "actors", "fragments", "activations", "actorNames", "frameMembers", "blankRows"):
        check(before[field] == after[field], field)
    check(not before["fits"] or after["fits"], "paper-fit")
    check(after["minPaintPt"] >= before["minPaintPt"] - .01, "physical-type-size")
    for field in ("outsideLabels", "overfullLabels", "overlappingLabels"):
        check(after["native"][field] <= before["native"][field], field)
    for field in ("wordSplits", "stackedLabels"):
        check(after["savedAudit"][field] <= before["savedAudit"][field], field)
    check(after["savedAudit"]["complete"] and after["savedAudit"]["signature"] == before["savedAudit"]["signature"], "complete-source-audit")
    check(set(map(tuple, after["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])), "message-ink")
    check(after["captionContactCount"] <= before["captionContactCount"], "caption-ink")
    pair["tabEventContacts"] = {phase: sorted(tab_event_contacts(pair[phase])) for phase in ("before", "after")}
    check(tab_event_contacts(after) <= tab_event_contacts(before), "new-tab-event-contact")
    fixed = pair["request"]["paperFit"] == "fixed"
    check(after["native"]["considered"] <= (1 if fixed else 5), "bounded-candidates")
    changed = before["canonicalSHA256"] != after["canonicalSHA256"]
    pair["changed"] = changed
    if key in NATIVE_HEADER_CASES:
        check(changed, "native-header-clearance-improved")
    if pair["protected"]:
        check(not changed, "protected-final-svg")
    if pair["target"]:
        check(changed, "expected-a5-improvement")
    if changed:
        check(after["fits"], "changed-output-fits")
        check(after["fragmentTabInsetPt"] >= after["minTextPt"] * .2 - .02, "final-tab-padding")
        check(after["fragmentTabInsetPt"] > before["fragmentTabInsetPt"] + .5, "padding-improved")
        check(after["captionContactCount"] == 0 and not after["messageInkContacts"], "changed-output-clear")
        check(after["widthPt"] <= after["paperBounds"]["widthPt"] + .01 and
              after["heightPt"] <= after["paperBounds"]["heightPt"] + .01, "physical-page-bounds")
        old_roles = {role: min(t["sizePt"] for t in before["textSizes"] if t["class"] == role)
                     for role in {t["class"] for t in before["textSizes"]}}
        new_roles = {role: min(t["sizePt"] for t in after["textSizes"] if t["class"] == role)
                     for role in {t["class"] for t in after["textSizes"]}}
        check(all(role in new_roles and new_roles[role] >= size - .01 for role, size in old_roles.items()), "role-type-sizes")
        check({(t["class"], tuple(t["appearance"])) for t in before["textSizes"]} ==
              {(t["class"], tuple(t["appearance"])) for t in after["textSizes"]}, "role-styles")
        if key in NATIVE_HEADER_CASES:
            # These already-fitting native controls keep their compact trial.
            # Bind the joint tab/condition repair to the saved SVG instead of
            # requiring a fragment trial that neither version generated.
            import xml.etree.ElementTree as ET
            def require(condition, reason):
                if not condition:
                    raise ValueError(reason)
            try:
                pair["nativeHeaderRepair"] = validate_native_header_pair(
                    pair, key, ET.fromstring((output / before["svgFile"]).read_text()),
                    ET.fromstring((output / after["svgFile"]).read_text()), require)
            except (ValueError, KeyError, TypeError) as error:
                failures.append([key, "native-header-saved-contract", str(error)])
        else:
            # Fragment repairs still need an independent, recoverable trial.
            trials = after["native"]["trials"]
            check(any(t["strategy"] == "sequence-fragments" and t["rendered"] and not t["selected"] for t in trials), "original-fragment-retained")
            check(any(t["strategy"] == "sequence-tab-padding" and t["selected"] for t in trials), "separate-tab-candidate")


def run(args):
    if args.output.exists():
        raise RuntimeError("Choose a new output directory; previous evidence is immutable.")
    (args.output / "svg").mkdir(parents=True)
    records, direct, failures, errors = {}, {}, [], []
    frozen_inputs = {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCE_INPUTS}
    bundles = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}
    assert hashes["before"] == RC33_CORE, "Expected the immutable RC33 bundle."
    with tempfile.TemporaryDirectory(prefix="zugumi-tab-padding-") as tmp:
        temporary = Path(tmp)
        for source, output in (("browser_native_readability.ts", "audit.js"), ("browser_sequence_tabs.ts", "tabs.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / source), "--target", "browser",
                            "--outfile", str(temporary / output)], check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><script src="tabs.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.on("pageerror", lambda error: errors.append(str(error)))
            saved_page.goto((temporary / "host.html").as_uri())
            for phase, dist in bundles.items():
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for case in manuscripts():
                        for paper, fit, padding in case.get("conditions", [("A4", "auto", None), ("A5", "auto", None)]):
                            suffix = "padding" if padding is not None else fit
                            key = case["id"] + "-" + paper + "-" + suffix
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            theme, scale = case.get("theme", "sumikei"), case.get("scale", 1)
                            path = args.output / "svg" / (key + "-" + phase + ".svg")
                            row, svg = capture(page, saved_page, case["source"], paper, fit, theme, scale, changes, path, args.output)
                            if key in NATIVE_HEADER_CASES:
                                row["headerGeometry"] = saved_page.evaluate(TAB_HEADER_GEOMETRY)
                                row["keywordGeometry"] = saved_page.evaluate(KEYWORD_GEOMETRY)
                            if row["savedAudit"] != row["native"].get("readability"):
                                failures.append([key, phase, "saved-file-audit"])
                            if any((row[name] is None) != (value is None) or value is not None and abs(row[name] - value) > .01 for name, value in row["savedBoxAudit"].items()):
                                failures.append([key, phase, "saved-box-audit"])
                            pair = records.setdefault(key, dict(source=case["source"], sourceFile=case["sourceFile"],
                                sourceSHA256=sha256(case["source"].encode()).hexdigest(),
                                request=dict(mode="view", paper=paper, paperFit=fit, appearance=changes.get("appearance"), theme=theme, plannedScale=scale),
                                target=bool(case.get("target") and paper == "A5" and suffix == "auto"),
                                protected=bool(case.get("protected") or suffix != "auto" or case.get("target") and paper == "A4")))
                            pair[phase] = row
                            if case.get("target") and suffix == "auto":
                                png = args.output / (key + "-" + phase + ".png")
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase == "after":
                                compare_pair(pair, key, args.output, failures)
                            print(args.browser, phase, key, "captured", flush=True)
                    if phase == "after":
                        base = manuscripts()[2]
                        original = records[base["id"] + "-A5-auto"]["before"]
                        for kind in ("render-failure", "post-render-failure", "measurement-failure"):
                            page.evaluate(INSTALL_FAULT, kind)
                            try:
                                path = args.output / "svg" / ("direct-" + kind + ".svg")
                                row, svg = capture(page, saved_page, base["source"], "A5", "auto", "sumikei", 1, {}, path, args.output)
                            finally:
                                fault = page.evaluate("()=>{const s=window.tabFault;s.restore();return {trips:s.trips,calls:s.calls}}")
                            unchanged = row["canonicalSHA256"] == original["canonicalSHA256"]
                            direct[kind] = dict(kind="candidate-failure", **fault, unchanged=unchanged,
                                                sourceFile=base["sourceFile"], result=row)
                            if fault["calls"] != 5 or not fault["trips"] or not unchanged or not row["sourcePreserved"]:
                                failures.append(["direct", kind, "original-fragment-not-retained"])
                            compare_sequence_semantics((args.output / original["svgFile"]).read_text(), svg, "direct-" + kind)
            for kind in ("native-positive", "native-idempotent", "native-authored-positive", "native-authored-idempotent",
                         "native-source-mismatch", "native-root-transform", "native-tab-shape", "native-tab-text",
                         "native-duplicate-tab", "native-frame-id", "native-text-transform", "native-measurement-failure",
                         "native-late-measurement-failure", "native-write-failure"):
                case_id = TARGETS[2 if "authored" in kind else 0][1] + "-A4-auto"
                pair = records[case_id]
                result = saved_page.evaluate(DIRECT_TABS, dict(svg=(args.output / pair["before"]["svgFile"]).read_text(), source=pair["source"], kind=kind))
                for name in ("inputSvg", "svg"):
                    markup = result.pop(name)
                    path = args.output / "svg" / (kind + "-" + name + ".svg")
                    path.write_text(markup)
                    result[name + "File"] = path.relative_to(args.output).as_posix()
                    result[name + "SHA256"] = sha256(markup.encode()).hexdigest()
                expected_applied = kind.endswith(("positive", "idempotent"))
                expected_unchanged = not kind.endswith("positive")
                direct[kind] = dict(kind="native-tabs", sourceFile=pair["sourceFile"], **result)
                if result["applied"] != expected_applied or result["unchanged"] != expected_unchanged or not result["actorsUnchanged"] or result["trips"] != int(kind.endswith("failure")):
                    failures.append(["direct", kind, "atomic-tab-contract", result])
            pair = records[TARGETS[0][1] + "-A4-auto"]
            for kind in ("tab-event-new-activation", "tab-event-new-message", "tab-event-new-marker",
                         "tab-event-existing-contact", "tab-event-unknown-owner", "tab-event-unmeasured-marker"):
                result = saved_page.evaluate(DIRECT_TAB_INK, dict(svg=(args.output / pair["before"]["svgFile"]).read_text(), source=pair["source"], kind=kind))
                for name in ("inputSvg", "svg"):
                    markup = result.pop(name)
                    path = args.output / "svg" / (kind + "-" + name + ".svg")
                    path.write_text(markup)
                    result[name + "File"] = path.relative_to(args.output).as_posix()
                    result[name + "SHA256"] = sha256(markup.encode()).hexdigest()
                direct[kind] = dict(kind="tab-event-admission", sourceFile=pair["sourceFile"], **result)
                if kind == "tab-event-existing-contact":
                    good = result["applied"] and result["accepted"] and not result["originalRetained"] and not result["added"]
                elif "-new-" in kind:
                    event = kind.removeprefix("tab-event-new-")
                    good = (result["applied"] and not result["accepted"] and result["originalRetained"]
                            and result.get("before") and result.get("after") and any(event in key for key in result["added"]))
                else:
                    good = not result["accepted"] and result["originalRetained"] and result.get("before") is None
                if not good or not result["measureUnchanged"]:
                    failures.append(["direct", kind, "tab-event-admission", result])
    if network or errors:
        failures.append(["environment", network, errors])
    if hashes != {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}:
        failures.append(["bundle-changed-during-comparison"])
    if frozen_inputs != {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCE_INPUTS}:
        failures.append(["source-changed-during-comparison"])

    write_json(args.output / ("sequence-tab-padding-" + args.browser + ".json"), dict(
        environment=environment, baseline="RC33", beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        measurementSHA256=sha256((TEXT_ROWS + DIRECT_TABS + INSTALL_FAULT + DIRECT_TAB_INK + TAB_HEADER_GEOMETRY + KEYWORD_GEOMETRY).encode()).hexdigest(),
        modulesSHA256=frozen_inputs,
        cases=records, directControls=direct, externalRequests=network, pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "tab-padding comparisons and", len(direct), "direct controls passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
