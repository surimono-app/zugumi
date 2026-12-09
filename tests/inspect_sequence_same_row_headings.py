"""Check reduced-scale self labels with aligned, automatically wrapped headings.

This focused producer compares the accepted RC39 source build with a candidate.
It requires complete source names and message words, aligned heading boxes,
unchanged event times, fixed/explicit controls and independently reopened SVGs.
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
from inspect_sequence_scaled_clearance import event_time_coordinates, caption_contacts
from inspect_sequence_self_label_clearance import INSTALL_COUNTER, COUNTER
from inspect_sequence_lanes import INK
from inspect_sequence_caption_replies import message_contacts
from inspect_sequence_tab_padding import tab_event_contacts
from verify_rc24 import compare_sequence_semantics
from sequence_same_row_contract import validate_same_row_pair
from sequence_keyword_measurement import KEYWORD_GEOMETRY

RC39_CORE = "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"
SOURCE_INPUTS = (
    "tests/inspect_sequence_same_row_headings.py",
    "tests/browser_sequence_same_row_headings.ts", "tests/browser_native_readability.ts",
    "tests/browser_sequence_participants.ts", "scripts/sequence_same_row_contract.py",
    "tests/sequence_keyword_measurement.py",
    "scripts/browser_env.py", "scripts/browser-lock.json", "scripts/verify_rc24.py",
    "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_scaled_clearance.py",
    "tests/inspect_sequence_lanes.py", "tests/inspect_sequence_density.py",
    "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
    "tests/inspect_native_label_readability.py", "tests/inspect_sequence_caption_replies.py",
    "tests/inspect_sequence_self_label_clearance.py", "tests/inspect_sequence_message_themes.py",
    "tests/inspect_sequence_tab_padding.py", "src/native-sequence-tab-clearance.ts", "src/native-paper.ts",
    "src/native-sequence-header-clearance.ts",
    "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py",
    "src/native-sequence-self-heading.ts", "src/native-sequence-caption-columns.ts",
    "src/native-sequence-self-label.ts", "src/standard-diagram.ts",
    "src/native-label-readability.ts", "src/native-sequence-activation.ts",
    "src/native-sequence-caption-ink.ts", "src/native-sequence-caption-messages.ts",
    "src/native-sequence-frame-ink.ts", "src/native-sequence-height.ts",
    "src/native-sequence-identifier.ts", "src/native-sequence-message-clearance.ts",
    "src/native-sequence-participants.ts", "src/native-sequence-readability.ts",
    "src/native-sequence-self-clearance.ts", "src/native-sequence-tabs.ts",
    "src/engines/types.ts", "src/layout/measure.ts", "src/layout/types.ts", "src/theme/types.ts",
    "fixtures/rc37-sequence-self-cases/self-tight.mmd",
)

HEADINGS = r'''() => {
 const svg=document.querySelector('svg');
 return {applied:svg.getAttribute('data-zg-sequence-same-row-headings')==='wrapped',
  rows:[...svg.querySelectorAll('g[data-et="participant"]')].map(g=>{
   const r=g.querySelector('rect.actor-top'),text=g.querySelector('text.actor');
   return {id:g.getAttribute('data-id'),y:+r.getAttribute('y'),height:+r.getAttribute('height'),
    text:text.textContent,lines:[...text.querySelectorAll('tspan')].map(t=>t.textContent)};
  }),extensions:svg.querySelectorAll('[data-zg-sequence-header-extension]').length};
}'''

DIRECT_CONTROLS = ("available", "idempotent", "source-mismatch", "actor-alias", "authored-heading-break",
                   "native-configuration", "root-transform", "heading-transform", "staggered-heading",
                   "heading-overflow", "unknown-marker", "activation-owner", "insufficient-height",
                   "oversized-caption-patch", "unknown-heading-child", "measurement-failure",
                   "late-measurement-failure", "write-failure", "namespace-rollback",
                   "late-heading-misalignment", "late-source-change", "callback-refusal", "callback-failure",
                   "early-message-time", "early-lifeline-time", "early-activation-height",
                   "early-heading-paint", "early-message-paint", "late-message-time",
                   "late-lifeline-time", "late-activation-height", "late-heading-paint",
                   "late-root-opacity", "late-root-viewshift", "late-root-height", "late-caption-time",
                   "late-message-paint", "late-message-identity", "late-marker-paint",
                   "late-caption-patch", "late-root-namespace", "nonfinite-paper")
DIRECT = r'''({markup,source,paperWidth,paperHeight,kind})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceSameRowProbe;
 const wrapper=[...svg.children].find(e=>e.localName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper){const scale=+wrapper.getAttribute('transform').slice(6,-1);if(!Number.isFinite(scale)||scale<=0)throw Error('unknown final scale');wrapper.removeAttribute('transform');svg.setAttribute('viewBox',svg.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/scale).join(' '));}
 const repair=()=>probe.repair(svg,source,paperWidth);
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.wrap(svg,source,paperHeight,repair);
 if(kind==='source-mismatch')source=source.replace('InventoryTransactionReady','DifferentTransactionReady');
 if(kind==='actor-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='authored-heading-break')source=source.replace('受付窓口','受付<br/>窓口');
 if(kind==='native-configuration')source=source.replace('sequenceDiagram','%%{init: {sequence: {width: 90}}}%%\nsequenceDiagram');
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='heading-transform')svg.querySelector('text.actor').setAttribute('transform','translate(1 0)');
 if(kind==='staggered-heading')svg.querySelector('rect.actor-top').setAttribute('y','-10');
 if(kind==='heading-overflow')svg.querySelector('rect.actor-top').setAttribute('width','1');
 if(kind==='unknown-marker')svg.querySelector('path[data-et="message"]').setAttribute('marker-end','url(#missing-marker)');
 if(kind==='activation-owner'){const r=svg.querySelector('rect[class^="activation"]');r.setAttribute('x',String(+r.getAttribute('x')+30));}
 if(kind==='insufficient-height')paperHeight=svg.viewBox.baseVal.height;
 if(kind==='oversized-caption-patch')svg.querySelector('[data-zg-sequence-caption-background]').setAttribute('width','2000');
 if(kind==='unknown-heading-child')svg.querySelector('text.actor').append(document.createElementNS(svg.namespaceURI,'textPath'));
 if(kind==='namespace-rollback')svg.setAttributeNS('https://example.invalid/zugumi-test','test:receipt','original');
 if(kind==='nonfinite-paper')svg.querySelector('[data-zg-role="paper"]').setAttribute('y','NaN');
 const serialize=()=>new XMLSerializer().serializeToString(svg);
 const inputSvg=serialize(), bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,writes=0,applied;
 const inject=(phase)=>{
  if(!kind.startsWith(phase+'-'))return;
  const fault=kind.slice(phase.length+1);
  if(fault==='message-time'){
   const event=[...svg.querySelectorAll('line[data-et="message"]')].at(-1),label=event.previousElementSibling;
   for(const axis of ['y1','y2'])set.call(event,axis,String(+event.getAttribute(axis)+1));
   set.call(label,'y',String(+label.getAttribute('y')+1));
  }else if(fault==='lifeline-time'){
   const line=svg.querySelector('line.actor-line');set.call(line,'y2',String(+line.getAttribute('y2')-1));
  }else if(fault==='activation-height'){
   const rect=svg.querySelector('rect[class^="activation"]');set.call(rect,'height',String(+rect.getAttribute('height')-1));
  }else if(fault==='heading-paint')set.call(svg.querySelector('rect.actor-top'),'fill','red');
  else if(fault==='message-paint')set.call(svg.querySelector('text.messageText'),'fill','red');
  else if(fault==='root-opacity')set.call(svg,'opacity','0');
  else if(fault==='root-viewshift'){
   const view=svg.getAttribute('viewBox').split(/\s+/u).map(Number);view[0]+=100;set.call(svg,'viewBox',view.join(' '));
  }else if(fault==='root-height')set.call(svg,'height',String(+svg.getAttribute('height')+1));
  else if(fault==='caption-time'){
   const text=svg.querySelector('text.loopText');set.call(text,'y',String(+text.getAttribute('y')+1));
  }else if(fault==='message-identity')set.call(svg.querySelector('[data-et="message"]'),'data-id','changed-event');
  else if(fault==='marker-paint')set.call(svg.querySelector('marker path'),'fill','red');
  else if(fault==='caption-patch'){
   const rect=svg.querySelector('[data-zg-sequence-caption-background]');set.call(rect,'height',String(+rect.getAttribute('height')-.5));
  }else if(fault==='root-namespace')svg.setAttributeNS('https://example.invalid/zugumi-test','test:late','changed');
  else return;
  trips++;
 };
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||kind==='late-measurement-failure'&&writes>6){trips++;throw Error('controlled heading measurement failure');}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  writes++;
  if(writes===1)inject('early');
  if(kind==='write-failure'&&writes===7){trips++;throw Error('controlled heading write failure');}
  if(kind==='namespace-rollback'&&writes===8){trips++;svg.setAttributeNS('https://example.invalid/zugumi-test','test:receipt','changed');throw Error('controlled namespaced heading rollback');}
  return set.apply(this,args);
 };
 const callback=()=>{
  if(kind==='callback-refusal'){trips++;return false;}
  if(kind==='callback-failure'){trips++;throw Error('controlled heading callback failure');}
  const accepted=repair();
  if(accepted&&kind==='late-heading-misalignment'){trips++;const rect=svg.querySelector('rect.actor-top');set.call(rect,'height',String(+rect.getAttribute('height')+1));}
  if(accepted&&kind==='late-source-change'){trips++;svg.querySelector('text.actor tspan').textContent='別名';}
  if(accepted)inject('late');
  return accepted;
 };
 try {applied=probe.wrap(svg,source,paperHeight,callback);}
 finally {SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 const serialized=serialize();
 return {kind,source,firstApplied,applied,unchanged:serialized===inputSvg,trips,writes,
  inputSvg,svg:serialized,audit:probe.audit(svg,source)};
}'''

TAB_DIRECT_CONTROLS = (
    "available", "idempotent", "missing-heading-marker", "unknown-heading-marker",
    "ordinary-scale", "paper-width", "paper-height", "nonfinite-paper",
    "requested-font-floor", "nonfinite-font-floor",
    "source-mismatch", "actor-alias", "frame-identity", "measurement-failure",
    "write-failure", "namespace-rollback", "late-caption-contact", "late-message-time",
    "late-heading-paint",
)
ORDINARY_TAB_CONTROLS = tuple("wrapped-heading-marker" if kind == "missing-heading-marker" else kind
                              for kind in TAB_DIRECT_CONTROLS)
TAB_DIRECT = r'''({markup,source,paperWidth,paperHeight,kind,ordinary=false})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceSameRowProbe;
 const wrapper=[...svg.children].find(e=>e.localName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper&&!ordinary){const scale=+wrapper.getAttribute('transform').slice(6,-1);if(!Number.isFinite(scale)||scale<=0)throw Error('unknown final scale');wrapper.removeAttribute('transform');svg.setAttribute('viewBox',svg.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/scale).join(' '));}
 const setupApplied=ordinary?!svg.hasAttribute('data-zg-sequence-same-row-headings'):probe.wrap(svg,source,paperHeight,()=>probe.repair(svg,source,paperWidth));
 if(!setupApplied)throw Error('The tab control must match its ordinary or wrapped-heading scope');
 const setupTabInsetPx=probe.measureTabs(svg,source)?.minimumInsetPx;
 const paper={widthPt:paperWidth*.75*.75,heightPt:paperHeight*.75*.75,plannedScale:.75};
 const repair=ordinary?probe.ordinaryTabs:probe.tabs;
 let minimumTextPt=8;
 let firstApplied;
 if(kind==='idempotent')firstApplied=repair(svg,source,paper);
 if(kind==='missing-heading-marker')svg.removeAttribute('data-zg-sequence-same-row-headings');
 if(kind==='wrapped-heading-marker')svg.setAttribute('data-zg-sequence-same-row-headings','wrapped');
 if(kind==='unknown-heading-marker')svg.setAttribute('data-zg-sequence-same-row-headings','unknown');
 if(kind==='ordinary-scale')paper.plannedScale=1;
 if(kind==='paper-width')paper.widthPt=svg.viewBox.baseVal.width*.75*.75/2;
 if(kind==='paper-height')paper.heightPt=svg.viewBox.baseVal.height*.75*.75/2;
 if(kind==='nonfinite-paper')paper.widthPt=NaN;
 if(kind==='requested-font-floor')minimumTextPt=10;
 if(kind==='nonfinite-font-floor')minimumTextPt=NaN;
 if(kind==='source-mismatch')source=source.replace('InventoryTransactionReady','DifferentTransactionReady');
 if(kind==='actor-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='frame-identity')svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i999');
 if(kind==='namespace-rollback')svg.setAttributeNS('https://example.invalid/zugumi-test','test:receipt','original');
 const serialize=()=>new XMLSerializer().serializeToString(svg);
 const inputSvg=serialize(),bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,writes=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'){trips++;throw Error('controlled wrapped-tab measurement failure');}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  writes++;
  if(kind==='write-failure'&&writes===2){trips++;throw Error('controlled wrapped-tab write failure');}
  if(kind==='namespace-rollback'&&writes===2){trips++;svg.setAttributeNS('https://example.invalid/zugumi-test','test:receipt','changed');throw Error('controlled wrapped-tab namespace rollback');}
  const result=set.apply(this,args);
  if(this.matches('polygon.labelBox')&&args[0]==='points'){
   if(kind==='late-caption-contact'){
    const tab=bbox.call(this),caption=svg.querySelector('text.loopText');
    for(const element of [caption,...caption.querySelectorAll('tspan')]){
     if(element.hasAttribute('x'))set.call(element,'x',String(tab.x+tab.width/2));
     if(element.hasAttribute('y'))set.call(element,'y',String(tab.y+tab.height/2));
    }
    trips++;
   }
   if(kind==='late-message-time'){
    const event=svg.querySelector('line[data-et="message"]');
    for(const axis of ['y1','y2'])set.call(event,axis,String(+event.getAttribute(axis)+1));
    trips++;
   }
   if(kind==='late-heading-paint'){set.call(svg.querySelector('rect.actor-top'),'fill','red');trips++;}
  }
  return result;
 };
 try{applied=repair(svg,source,paper,minimumTextPt);}
 finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 const serialized=serialize();
 return {kind,source,setupApplied,setupTabInsetPx,firstApplied,applied,unchanged:serialized===inputSvg,trips,writes,
  inputSvg,svg:serialized,tabs:probe.measureTabs(svg,source),audit:probe.audit(svg,source),keywordGeometry:captureKeywordGeometry()};
}'''


def manuscripts():
    path = ROOT / "fixtures/rc37-sequence-self-cases/self-tight.mmd"
    source = path.read_text()
    for theme in ("sumikei", "benigara"):
        for paper in ("A4", "A5"):
            for scale in (.75, 1, 1.25):
                for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})):
                    yield dict(id=f"{theme}-{paper}-{scale}-" + ("padding" if appearance else fit),
                               source=source, sourceFile=path.relative_to(ROOT).as_posix(),
                               request=dict(theme=theme, paper=paper, plannedScale=scale,
                                            paperFit=fit, appearance=appearance))


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    version = json.loads((ROOT / "package.json").read_text())["version"]
    dist = {"before": args.previous_dist, "after": args.dist}
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in dist.items()}
    modules = {name: sha256((path / "index.js").read_bytes()).hexdigest() for name, path in dist.items()}
    if hashes["before"] != RC39_CORE:
        raise ValueError("Expected the unchanged, reconstructed RC39 core")
    source_inputs = [ROOT / name for name in SOURCE_INPUTS]
    inputs = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in source_inputs}
    cases, controls, tab_controls, ordinary_controls, failures, errors = {}, {}, {}, {}, [], []
    runtime_versions = {}
    with tempfile.TemporaryDirectory(prefix="zugumi-same-row-") as tmp:
        directory = Path(tmp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_same_row_headings.ts", "headings.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser",
                            "--format", "iife", "--outfile", str(directory / name)],
                           check=True, capture_output=True, text=True)
        compiled_probes = {name: sha256((directory / name).read_bytes()).hexdigest()
                           for name in ("audit.js", "boxes.js", "headings.js")}
        (directory / "host.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="headings.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=True) as (context, environment, network):
            saved = context.new_page()
            saved.goto((directory / "host.html").as_uri())
            saved.evaluate("() => {globalThis.captureKeywordGeometry = (" + KEYWORD_GEOMETRY + ");}")
            for phase, current in dist.items():
                with clean_consumer(context, dist=current, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    runtime_versions[phase] = page.evaluate("Zugumi.version")
                    for manuscript in manuscripts():
                        key, request = manuscript["id"], manuscript["request"]
                        if args.focus and args.focus not in key:
                            continue
                        changes = {"appearance": request["appearance"]} if request["appearance"] else {}
                        path = args.output / "svg" / f"{key}-{phase}.svg"
                        page.evaluate(INSTALL_COUNTER)
                        try:
                            row, svg = capture(page, saved, manuscript["source"], request["paper"],
                                               request["paperFit"], request["theme"], request["plannedScale"],
                                               changes, path, args.output)
                        finally:
                            provider = page.evaluate(COUNTER)
                        row["headings"] = page.evaluate(HEADINGS)
                        row["reopenedHeadings"] = saved.evaluate(HEADINGS)
                        row["reopenedMessageContacts"] = message_contacts(saved.evaluate(INK))
                        row["eventTimes"] = event_time_coordinates(row)
                        row["providerCalls"] = provider
                        row["keywordSizePt"] = min(item["sizePt"] for item in row["textSizes"] if item["class"] == "labelText")
                        row["tabEventContacts"] = sorted(tab_event_contacts(row))
                        row["keywordGeometry"] = saved.evaluate(KEYWORD_GEOMETRY)
                        pair = cases.setdefault(key, {**manuscript, "sourceSHA256": sha256(manuscript["source"].encode()).hexdigest()})
                        pair[phase] = row
                        if phase != "after":
                            continue
                        before = pair["before"]
                        def check(value, reason):
                            if not value:
                                failures.append([key, reason])
                        automatic = request["paperFit"] == "auto" and not request["appearance"]
                        target = automatic and request["paper"] == "A5" and request["plannedScale"] == .75
                        check(row["sourcePreserved"], "source")
                        check(row["headings"] == row["reopenedHeadings"], "saved-headings")
                        check(row["messageInkContacts"] == row["reopenedMessageContacts"], "saved-message-contacts")
                        for field in ("semanticEvents", "semanticFrames", "frameMembers", "actors", "messages", "activations", "fragmentRows"):
                            check(before[field] == row[field], field)
                        try:
                            compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                            validate_same_row_pair((args.output / before["svgFile"]).read_text(), svg,
                                                  manuscript["source"], request, before, row)
                        except ValueError as error:
                            failures.append([key, "saved-semantics", str(error)])
                        check(row["minPaintPt"] >= before["minPaintPt"] - .01, "physical-text-size")
                        check(row["minPaintPt"] >= 8 - .01, "body-font-floor")
                        check(not before["fits"] or row["fits"], "paper-fit-regression")
                        check(set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])), "new-message-contact")
                        check(tab_event_contacts(row) <= tab_event_contacts(before), "new-keyword-event-contact")
                        check(abs(row["fragmentTabInsetPt"] - row["savedBoxAudit"]["fragmentTabInsetPt"]) < .01, "saved-keyword-inset")
                        check(caption_contacts(row["allCaptionContacts"]) <= caption_contacts(before["allCaptionContacts"]), "new-caption-contact")
                        check(provider["parse"] == 1 and provider["render"] == row["native"]["considered"] <= 5, "provider-budget")
                        if automatic and request["theme"] == "benigara" and request["paper"] == "A4" and request["plannedScale"] == .75:
                            check(before["fragmentTabInsetPt"] < 0, "ordinary-keyword-overhang-not-reproduced")
                            check(row["fragmentTabInsetPt"] >= row["keywordSizePt"] * .2 - .02, "ordinary-keyword-clearance")
                            check(before["eventTimes"] == row["eventTimes"], "ordinary-keyword-event-time-coordinates")
                            check(before["headings"] == row["headings"], "ordinary-keyword-heading-rows")
                            check(abs(before["widthPt"] - row["widthPt"]) < .001 and abs(before["heightPt"] - row["heightPt"]) < .001, "ordinary-keyword-paper-size")
                        if automatic and request["theme"] == "sumikei" and request["paper"] == "A4" and request["plannedScale"] == .75:
                            check(before["canonicalSHA256"] == row["canonicalSHA256"], "ordinary-keyword-retained-candidate")
                        if target:
                            check(row["headings"]["applied"], "aligned-heading-repair-missing")
                            check(not row["messageInkContacts"], "self-label-contact-remains")
                            check(row["fragmentTabInsetPt"] >= row["keywordSizePt"] * .2 - .02, "same-row-keyword-clearance")
                            check(before["eventTimes"] == row["eventTimes"], "event-time-coordinates")
                            boxes = row["headings"]["rows"]
                            check(bool(boxes) and max(x["y"] for x in boxes) - min(x["y"] for x in boxes) < .001, "heading-top-alignment")
                            check(bool(boxes) and max(x["height"] for x in boxes) - min(x["height"] for x in boxes) < .001, "heading-height-alignment")
                            check(not row["headings"]["extensions"], "unexpected-lifeline-extension")
                            check([x["text"] for x in before["headings"]["rows"]] == [x["text"] for x in boxes], "complete-participant-names")
                            check(all(len(x["lines"]) == 2 for x in boxes), "expected-two-natural-rows")
                            check(abs(before["widthPt"] - row["widthPt"]) < .05, "outer-width")
                            check(row["heightPt"] <= row["paperBounds"]["heightPt"] + .01, "height-budget")
                        elif not row["headings"]["applied"]:
                            check(before["actorRows"] == row["actorRows"], "unchanged-heading-rows")
                        if not automatic:
                            check(before["canonicalSHA256"] == row["canonicalSHA256"], "explicit-control")
                        if automatic and request["plannedScale"] == .75:
                            png = args.output / f"{key}-after.png"
                            page.locator("svg").screenshot(path=str(png))
                            row["pngFile"] = png.name
                            row["pngSHA256"] = sha256(png.read_bytes()).hexdigest()
            for theme in ("sumikei", "benigara"):
                target = cases.get(f"{theme}-A5-0.75-auto")
                if target is None:
                    continue
                for kind in DIRECT_CONTROLS:
                    key = theme + "-" + kind
                    before = target["before"]
                    result = saved.evaluate(DIRECT, dict(markup=(args.output / before["svgFile"]).read_text(),
                        source=target["source"], paperWidth=before["paperBounds"]["widthPt"] / (.75 * .75),
                        paperHeight=before["paperBounds"]["heightPt"] / (.75 * .75), kind=kind))
                    expected = kind == "available"
                    if result["applied"] != expected or result["unchanged"] == expected:
                        failures.append([key, "transaction-decision-or-rollback"])
                    if kind == "idempotent" and result.get("firstApplied") is not True:
                        failures.append([key, "idempotent-setup"])
                    if kind in ("available", "idempotent") and (not result.get("audit") or result["audit"]["contacts"]):
                        failures.append([key, "direct-self-label-contacts"])
                    injected = "failure" in kind or kind.startswith(("early-", "late-")) or kind in ("namespace-rollback", "callback-refusal")
                    if injected and result["trips"] < 1:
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
                for kind in TAB_DIRECT_CONTROLS:
                    key = theme + "-" + kind
                    result = saved.evaluate(TAB_DIRECT, dict(markup=(args.output / before["svgFile"]).read_text(),
                        source=target["source"], paperWidth=before["paperBounds"]["widthPt"] / (.75 * .75),
                        paperHeight=before["paperBounds"]["heightPt"] / (.75 * .75), kind=kind))
                    expected = kind == "available"
                    reasons = []
                    if result["applied"] != expected or result["unchanged"] == expected:
                        reasons.append("transaction-decision-or-rollback")
                    if result.get("setupApplied") is not True or not isinstance(result.get("setupTabInsetPx"), (int, float)) or result["setupTabInsetPx"] >= 0:
                        reasons.append("wrapped-heading-tab-overhang-not-reproduced")
                    if kind == "idempotent" and result.get("firstApplied") is not True:
                        reasons.append("idempotent-setup")
                    if kind in ("available", "idempotent") and (
                        not result.get("tabs") or result["tabs"]["minimumInsetPx"] < 3.18
                        or not result.get("audit") or result["audit"]["contacts"]):
                        reasons.append("clearance-or-self-message-contact")
                    if ("failure" in kind or kind.startswith("late-") or kind == "namespace-rollback") and result["trips"] < 1:
                        reasons.append("fault-not-reached")
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"direct-tab-{key}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not reasons
                    failures.extend([["tab-" + key, reason] for reason in reasons])
                    tab_controls[key] = result
            ordinary_target = cases.get("benigara-A4-0.75-auto")
            if ordinary_target is not None:
                before = ordinary_target["before"]
                for kind in ORDINARY_TAB_CONTROLS:
                    result = saved.evaluate(TAB_DIRECT, dict(markup=(args.output / before["svgFile"]).read_text(),
                        source=ordinary_target["source"], paperWidth=before["paperBounds"]["widthPt"] / (.75 * .75),
                        paperHeight=before["paperBounds"]["heightPt"] / (.75 * .75), kind=kind, ordinary=True))
                    result["setupUnwrapped"] = result.pop("setupApplied")
                    reasons = []
                    if result["applied"] is not (kind == "available") or result["unchanged"] is not (kind != "available"):
                        reasons.append("transaction-decision-or-rollback")
                    if result["setupUnwrapped"] is not True or not isinstance(result.get("setupTabInsetPx"), (int, float)) or result["setupTabInsetPx"] >= 0:
                        reasons.append("ordinary-keyword-overhang-not-reproduced")
                    if kind == "idempotent" and result.get("firstApplied") is not True:
                        reasons.append("idempotent-setup")
                    if kind in ("available", "idempotent") and (
                        not result.get("tabs") or result["tabs"]["minimumInsetPx"] < 3.18
                        or not result.get("audit") or result["audit"]["contacts"]):
                        reasons.append("clearance-or-self-message-contact")
                    if ("failure" in kind or kind.startswith("late-") or kind == "namespace-rollback") and result["trips"] < 1:
                        reasons.append("fault-not-reached")
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        path = args.output / "svg" / f"direct-ordinary-tab-{kind}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not reasons
                    failures.extend([["ordinary-tab-" + kind, reason] for reason in reasons])
                    ordinary_controls[kind] = result
    failures += [["page-error", error] for error in errors] + [["external-request", request] for request in network]
    if hashes != {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in dist.items()}:
        failures.append(["distribution-changed-during-comparison"])
    if modules != {name: sha256((path / "index.js").read_bytes()).hexdigest() for name, path in dist.items()}:
        failures.append(["module-changed-during-comparison"])
    if inputs != {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in source_inputs}:
        failures.append(["source-changed-during-comparison"])
    if runtime_versions != {"before": "0.1.0-rc.39", "after": version}:
        failures.append(["runtime-version-mismatch", runtime_versions])
    receipt = dict(kind="sequence-same-row-headings", version=version,
                   browser=args.browser, passed=not failures, beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
                   producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
                   cases=cases, directControls=controls, tabDirectControls=tab_controls, ordinaryTabDirectControls=ordinary_controls,
                   failures=failures, pageErrors=errors, externalRequests=network,
                   developmentOnly=bool(args.focus), inputSHA256=inputs, runtimeVersions=runtime_versions,
                   probeSHA256=inputs["tests/browser_sequence_same_row_headings.ts"],
                   compiledProbeSHA256=compiled_probes,
                   measurementSHA256=sha256((HEADINGS + DIRECT + TAB_DIRECT + KEYWORD_GEOMETRY).encode()).hexdigest(),
                   moduleSHA256=modules["after"], baselineModuleSHA256=modules["before"],
                   sourceModuleSHA256={key: value for key, value in inputs.items() if key.startswith("src/")})
    write_json(args.output / f"sequence-same-row-headings-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), directControls=len(controls),
                         tabDirectControls=len(tab_controls), ordinaryTabDirectControls=len(ordinary_controls), failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true", help="The environment is always strict")
    parser.add_argument("--focus")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
