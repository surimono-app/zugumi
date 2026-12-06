"""Check larger sequence text with wrapped participant names against RC32.

The three A4 regressions must clear their condition text and ink while retaining
their selected physical text size. A5, fixed layout and explicit presentation
remain controls. Every saved SVG is reread independently; source events, frame
membership, activation intervals, markers and authored blank rows stay intact.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature, compare_sequence_semantics
from inspect_sequence_lanes import MEASURE as BASE_MEASURE, INK, pair_checks
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_native_label_readability import inspect as audit_saved
from inspect_sequence_caption_replies import message_contacts
from inspect_sequence_message_themes import THEMES


RC32_CORE = "30a878f5e06ce1c8593f4b920da868c2afbb699e2f706f6162ac01ea3291b140"
TARGETS = (
    ("sequence-clearance-cases", "seq-clearance-critical-long-six"),
    ("sequence-identifier-cases", "seq-identifier-unbroken-control"),
    ("sequence-recovery-cases", "seq-height-authored-branches"),
)
MEASURE = BASE_MEASURE.replace("theme='sumikei'", "theme='sumikei',scale=1").replace(
    "Zugumi.paperPreset(paper)", "Zugumi.paperPreset(paper,15,scale)")
INSTALL_FAULT = r'''kind => {
 const state={kind,trips:0,retained:false,measure:false};
 const initialize=mermaid.initialize,render=mermaid.render,bbox=SVGGraphicsElement.prototype.getBBox;
 state.restore=()=>{mermaid.initialize=initialize;mermaid.render=render;SVGGraphicsElement.prototype.getBBox=bbox};
 window.participantFault=state;
 mermaid.initialize=function(config){state.retained=config.fontSize>=16;return initialize.call(this,config)};
 mermaid.render=async function(...args){
  if(state.retained&&kind==='render-failure'){state.trips++;throw Error('controlled retained-type render failure')}
  const result=await render.apply(this,args);
  if(state.retained&&kind==='post-render-failure'){state.trips++;throw Error('controlled retained-type post-render failure')}
  if(state.retained&&kind==='measurement-failure'){
   state.measure=true;state.measureId=new DOMParser().parseFromString(result.svg,'image/svg+xml').documentElement.id;
  }
  return result;
 };
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(state.measure&&this.closest('svg')?.id===state.measureId&&this.matches('text.actor')){state.trips++;throw Error('controlled retained-type measurement failure')}
  return bbox.apply(this,args);
 };
}'''
TEXT_ROWS = r'''() => {
 const svg=document.querySelector('svg');
 const boxes=[...svg.querySelectorAll('g[data-et="participant"]')].map(g=>{
  const rect=g.querySelector('rect.actor-top'),texts=[...g.querySelectorAll('text.actor')];
  const b=rect?.getBoundingClientRect(),rows=texts.map(t=>t.getBoundingClientRect());
  const stroke=rect?parseFloat(getComputedStyle(rect).strokeWidth)*Math.hypot(rect.getScreenCTM().a,rect.getScreenCTM().b)/2:0;
  const t=rows.length?{left:Math.min(...rows.map(b=>b.left)),right:Math.max(...rows.map(b=>b.right)),top:Math.min(...rows.map(b=>b.top)),bottom:Math.max(...rows.map(b=>b.bottom))}:null;
  return {id:g.getAttribute('data-id'),text:texts.map(t=>t.textContent).join(''),lines:texts.flatMap(t=>[...t.querySelectorAll('tspan')].map(t=>t.textContent)),
   padding:b&&t?{left:t.left-b.left-stroke,right:b.right-t.right-stroke,top:t.top-b.top-stroke,bottom:b.bottom-t.bottom-stroke}:null};
 });
 const sizes=[...svg.querySelectorAll('text')].filter(t=>t.textContent?.trim()&&t.textContent!=='\u200b').map(t=>{
  const m=t.getScreenCTM(),cs=getComputedStyle(t);return {appearance:[cs.fontFamily,cs.fontWeight,cs.fontStyle,cs.fill,cs.stroke],class:t.getAttribute('class'),text:t.textContent,sizePt:parseFloat(getComputedStyle(t).fontSize)*Math.hypot(m.a,m.b)*.75};
 });
 const tabs=[...svg.querySelectorAll('g[data-et="control-structure"]')].map(g=>{
  const own=e=>e.closest('g[data-et="control-structure"]')===g;
  const shape=[...g.querySelectorAll('polygon.labelBox')].find(own),text=[...g.querySelectorAll('text.labelText')].find(own);
  if(!shape||!text)return {id:g.getAttribute('data-id'),padding:null};
  const points=[...shape.points],notch=points[2].x-points[3].x,m=shape.getScreenCTM(),scale=Math.hypot(m.a,m.b);
  const b=shape.getBoundingClientRect(),t=text.getBoundingClientRect(),stroke=parseFloat(getComputedStyle(shape).strokeWidth)*scale/2;
  return {id:g.getAttribute('data-id'),text:text.textContent,padding:{left:t.left-b.left-stroke,right:b.right-notch*scale-t.right-stroke,top:t.top-b.top-stroke,bottom:b.bottom-t.bottom-stroke}};
 });
 return {participantBoxes:boxes,fragmentTabs:tabs,textSizes:sizes};
}'''


DIRECT_BOXES = r'''({svg:markup,source,kind}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),fit=window.ZugumiSequenceParticipantProbe.fit;
 const first=svg.querySelector('g[data-et="participant"]');
 const actorTexts=[...first.querySelectorAll('text.actor')];
 for(const text of actorTexts)text.setAttribute('y',String(Number(text.getAttribute('y'))-7));
 for(const frame of svg.querySelectorAll('g[data-et="control-structure"]')){
  const owned=e=>e.closest('g[data-et="control-structure"]')===frame;
  const tab=[...frame.querySelectorAll('polygon.labelBox')].find(owned),text=[...frame.querySelectorAll('text.labelText')].find(owned);
  const left=tab.points[0].x,top=tab.points[0].y;
  tab.setAttribute('points',[left,top,left+50,top,left+50,top+13,left+41.6,top+20,left,top+20].join(' '));
  text.setAttribute('x',String(left+25));text.setAttribute('y',String(top+13));
 }
 if(kind.includes('idempotent')&&!fit(svg,source))throw Error('idempotent setup failed');
 if(kind==='native-source-mismatch')source=source.replace('受付窓口','受付端末');
 if(kind==='native-root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='native-tab-shape')svg.querySelector('polygon.labelBox').setAttribute('points','0 0 50 0 25 20');
 if(kind==='native-tab-text')svg.querySelector('text.labelText').textContent='unknown';
 if(kind==='native-duplicate-tab'){const tab=svg.querySelector('polygon.labelBox');tab.parentElement.append(tab.cloneNode(true));}
 if(kind==='native-frame-id')svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i999');
 if(kind==='native-actor-overflow')first.querySelector('rect.actor-top').setAttribute('width','1');
 if(kind==='native-text-transform')svg.querySelector('text.labelText').setAttribute('transform','translate(1 0)');
 const original=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,writes=0;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if((kind==='native-measurement-failure'&&this.matches('text.labelText'))||
     (kind==='native-late-measurement-failure'&&writes>0)){trips++;throw Error('controlled text box measurement failure')}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  writes++;
  if(kind==='native-write-failure'&&writes===4){trips++;throw Error('controlled late text box write failure')}
  return set.apply(this,args);
 };
 let applied;
 try {applied=fit(svg,source)} finally {SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 return {applied,unchanged:svg.outerHTML===original,trips,inputSvg:original,svg:svg.outerHTML};
}'''


def manuscripts():
    rows = []
    for folder, name in TARGETS:
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        rows.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(), target=True))
    for folder, name in (("sequence-lane-cases", "seq-lane-self-control"),
                         ("sequence-lane-cases", "seq-lane-middle-both")):
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        rows.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(), target=False))
    for name in ("participant-authored-break", "participant-human-actor"):
        path = ROOT / "fixtures/rc33-sequence-cases" / (name + ".mmd")
        rows.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(), target=False))
    base = rows[0]
    for name in THEMES:
        if name == "sumikei":
            continue
        theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()) if name == "shiokaze" else name
        rows.append(dict(id="theme-" + name, source=base["source"], sourceFile=base["sourceFile"],
                         theme=theme, target=True,
                         conditions=[("A4", "auto", None), ("A4", "fixed", None)]))
    for base in rows[:3]:
        for scale in (.75, 1.25):
            rows.append(dict(id=base["id"] + "-scale-" + str(scale).replace(".", ""), source=base["source"],
                             sourceFile=base["sourceFile"], target=scale > 1, scale=scale,
                             conditions=[("A4", "auto", None), ("A4", "fixed", None)]))
    return rows


def box_margins(row):
    def minimum(field):
        boxes = row[field]
        return min(value for box in boxes for value in box["padding"].values()) * .75 if boxes and all(box["padding"] for box in boxes) else None
    return dict(participantInsetPt=minimum("participantBoxes"), fragmentTabInsetPt=minimum("fragmentTabs"))


def capture(page, saved_page, source, paper, fit, theme, scale, changes, path, output):
    row = page.evaluate(MEASURE, dict(source=source, paper=paper, fit=fit, theme=theme, scale=scale, changes=changes))
    row.update(page.evaluate(EXTRA))
    row.update(page.evaluate(STRUCTURE))
    row.update(page.evaluate(INK))
    row.update(page.evaluate(TEXT_ROWS))
    row.update(box_margins(row))
    row["paperBounds"] = page.evaluate("({paper,scale})=>Zugumi.paperPreset(paper,15,scale)", dict(paper=paper, scale=scale))
    svg = row.pop("svg")
    path.write_text(svg)
    row.update(svgFile=path.relative_to(output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest(),
               canonicalSHA256=sha256(json.dumps(canonical_svg_signature(svg), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
               widthPt=row["dimensions"]["widthPt"], heightPt=row["dimensions"]["heightPt"], minTextPt=row["minPaintPt"],
               captionContactCount=len(row["allCaptionContacts"]), contactedCaptionCount=len(row["contactConditions"]),
               messageInkContacts=message_contacts(row))
    row["savedAudit"] = audit_saved(saved_page, source, path.read_text(), "sequenceDiagram")
    row["savedBoxAudit"] = box_margins(saved_page.evaluate(TEXT_ROWS))
    return row, svg


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    records, direct, errors, failures = {}, {}, [], []
    bundles = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}
    assert hashes["before"] == RC32_CORE, "Expected the immutable RC32 bundle."
    with tempfile.TemporaryDirectory(prefix="zugumi-participant-wrap-") as tmp:
        temporary = Path(tmp)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_native_readability.ts"), "--target", "browser",
                        "--outfile", str(temporary / "audit.js")], check=True, capture_output=True, text=True)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_sequence_participants.ts"), "--target", "browser",
                        "--outfile", str(temporary / "boxes.js")], check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.on("pageerror", lambda error: errors.append(str(error)))
            saved_page.goto((temporary / "host.html").as_uri())
            for phase, dist in bundles.items():
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for case in manuscripts():
                        conditions = case.get("conditions", [("A4", "auto", None), ("A5", "auto", None)])
                        if case["target"] and "conditions" not in case:
                            conditions += [(paper, fit, padding) for paper in ("A4", "A5")
                                           for fit, padding in (("fixed", None), ("auto", 8))]
                        for paper, fit, padding in conditions:
                            suffix = "padding" if padding is not None else fit
                            key = case["id"] + "-" + paper + "-" + suffix
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            theme, scale = case.get("theme", "sumikei"), case.get("scale", 1)
                            path = args.output / "svg" / (key + "-" + phase + ".svg")
                            row, svg = capture(page, saved_page, case["source"], paper, fit, theme, scale, changes, path, args.output)
                            if any((row[name] is None) != (value is None) or value is not None and abs(row[name] - value) > .01 for name, value in row["savedBoxAudit"].items()):
                                failures.append([key, phase, "saved-box-audit"])
                            if row["savedAudit"] != row["native"].get("readability"):
                                failures.append([key, phase, "saved-file-audit"])
                            pair = records.setdefault(key, dict(source=case["source"], sourceFile=case["sourceFile"],
                                sourceSHA256=sha256(case["source"].encode()).hexdigest(),
                                request=dict(mode="view", paper=paper, plannedScale=scale, paperFit=fit, theme=theme, appearance=changes.get("appearance")),
                                allowChange=case.get("allowChange", False) and suffix == "auto",
                                improved=case["target"] and suffix == "auto" and paper == "A4"))
                            pair[phase] = row
                            if case["target"] and suffix == "auto" and paper == "A4":
                                png = args.output / (key + "-" + phase + ".png")
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase == "after":
                                before = pair["before"]
                                pair_checks(before, row, key, failures, fixed=fit == "fixed")
                                compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                                if not set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])):
                                    failures.append([key, "new-message-ink-contact"])
                                changed = before["canonicalSHA256"] != row["canonicalSHA256"]
                                pair["changed"] = changed
                                if not pair["improved"] and not pair["allowChange"] and changed:
                                    failures.append([key, "protected-final-svg"])
                                if changed:
                                    old_roles = {role: min(t["sizePt"] for t in before["textSizes"] if t["class"] == role)
                                                 for role in {t["class"] for t in before["textSizes"]}}
                                    new_roles = {role: min(t["sizePt"] for t in row["textSizes"] if t["class"] == role)
                                                 for role in {t["class"] for t in row["textSizes"]}}
                                    old_appearance = {(t["class"], tuple(t["appearance"])) for t in before["textSizes"]}
                                    new_appearance = {(t["class"], tuple(t["appearance"])) for t in row["textSizes"]}
                                    if old_appearance != new_appearance:
                                        failures.append([key, "role-specific-style-regression"])
                                    if any(role not in new_roles or new_roles[role] < size - .01 for role, size in old_roles.items()):
                                        failures.append([key, "role-specific-type-regression", old_roles, new_roles])
                            print(args.browser, phase, key, "captured", flush=True)
                    if phase == "after":
                        base = manuscripts()[0]
                        original = records[base["id"] + "-A4-auto"]["before"]
                        for kind in ("render-failure", "post-render-failure", "measurement-failure"):
                            page.evaluate(INSTALL_FAULT, kind)
                            try:
                                path = args.output / "svg" / ("direct-" + kind + ".svg")
                                row, svg = capture(page, saved_page, base["source"], "A4", "auto", "sumikei", 1, {}, path, args.output)
                            finally:
                                trips = page.evaluate("()=>{const s=window.participantFault;s.restore();return s.trips}")
                            unchanged = row["canonicalSHA256"] == original["canonicalSHA256"]
                            direct[kind] = dict(kind="candidate-failure", trips=trips, unchanged=unchanged,
                                                sourceFile=base["sourceFile"], sourceSHA256=sha256(base["source"].encode()).hexdigest(),
                                                fallbackCase=base["id"] + "-A4-auto", result=row)
                            if not trips or not unchanged or not row["sourcePreserved"]:
                                failures.append(["direct", kind, "original-not-retained"])
                            compare_sequence_semantics((args.output / original["svgFile"]).read_text(), svg, "direct-" + kind)
                        init_path = ROOT / "fixtures/rc33-sequence-cases/participant-authored-init.mmd"
                        source = init_path.read_text()
                        refusal = page.evaluate("""async source=>{const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'proof',theme:Zugumi.builtinThemes.sumikei,paper:Zugumi.paperPreset('A4'),availableFonts:['Noto Sans CJK JP']});return {ok:r.ok,sourcePreserved:r.source===source,diagnostics:r.diagnostics}}""", source)
                        direct["authored-init"] = dict(kind="source-refusal", source=source, sourceFile=init_path.relative_to(ROOT).as_posix(),
                                                       sourceSHA256=sha256(source.encode()).hexdigest(), **refusal)
                        if refusal["ok"] or not refusal["sourcePreserved"] or [d["code"] for d in refusal["diagnostics"]] != ["unsupported-directive"]:
                            failures.append(["direct", "authored-init", "unsupported-directive"])
            for kind in ("native-positive", "native-idempotent", "native-authored-positive", "native-authored-idempotent",
                         "native-source-mismatch", "native-root-transform", "native-tab-shape", "native-tab-text",
                         "native-duplicate-tab", "native-frame-id", "native-actor-overflow", "native-text-transform",
                         "native-measurement-failure", "native-late-measurement-failure", "native-write-failure"):
                case_id = TARGETS[2 if "authored" in kind else 0][1] + "-A4-auto"
                pair = records[case_id]
                result = saved_page.evaluate(DIRECT_BOXES, dict(svg=(args.output / pair["after"]["svgFile"]).read_text(), source=pair["source"], kind=kind))
                for name, key in (("inputSvg", "inputSvg"), ("svg", "svg")):
                    markup = result.pop(name)
                    path = args.output / "svg" / (kind + "-" + key + ".svg")
                    path.write_text(markup)
                    result[key + "File"] = path.relative_to(args.output).as_posix()
                    result[key + "SHA256"] = sha256(markup.encode()).hexdigest()
                expected_applied = kind.endswith(("positive", "idempotent"))
                expected_unchanged = not kind.endswith("positive")
                direct[kind] = dict(kind="native-boxes", sourceFile=pair["sourceFile"], sourceSHA256=pair["sourceSHA256"],
                                    fallbackCase=case_id, **result)
                if result["applied"] != expected_applied or result["unchanged"] != expected_unchanged or result["trips"] != int(kind.endswith("failure")):
                    failures.append(["direct", kind, "native-box-contract", result])
                if expected_applied:
                    compare_sequence_semantics((args.output / result["inputSvgFile"]).read_text(),
                                               (args.output / result["svgFile"]).read_text(), "direct-" + kind)
            for key, pair in records.items():
                if not pair["improved"] and not pair.get("changed"):
                    continue
                before, after = pair["before"], pair["after"]
                if not (after["captionContactCount"] == 0 and after["savedAudit"]["wordSplits"] == 0
                        and after["native"]["overlappingLabels"] == 0 and not after["messageInkContacts"]
                        and after["fits"] and after["minTextPt"] >= before["minTextPt"] - .01
                        and after["widthPt"] <= after["paperBounds"]["widthPt"] + .01
                        and after["heightPt"] <= after["paperBounds"]["heightPt"] + .01
                        and before["blankRows"] == after["blankRows"]):
                    failures.append([key, "font-preserving-caption-space"])
                if not all(box["padding"] and min(box["padding"].values()) * .75 >= after["minTextPt"] * .2 for box in after["participantBoxes"]):
                    failures.append([key, "participant-text-padding"])
                if not all(tab["padding"] and min(tab["padding"].values()) * .75 >= after["minTextPt"] * .2 for tab in after["fragmentTabs"]):
                    failures.append([key, "fragment-tab-padding"])
                for condition in re.findall(r"^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$", pair["source"], re.M):
                    if re.search(r"<br\b", condition, re.I):
                        expected = [line.strip() for line in re.split(r"<br\s*/?\s*>", condition, flags=re.I)]
                        actual = [detail["lines"] for detail in after["savedAudit"]["details"] if detail["label"] == condition]
                        if actual != [expected]:
                            failures.append([key, "authored-condition-lines", expected, actual])
    if network or errors:
        failures.append(["environment", network, errors])
    if hashes != {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}:
        failures.append(["bundle-changed-during-comparison"])
    modules = ("scripts/browser_env.py", "scripts/verify_rc24.py", "tests/inspect_sequence_lanes.py",
               "tests/inspect_sequence_density.py", "tests/inspect_sequence_columns.py", "tests/inspect_native_refinements.py",
               "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py", "tests/browser_native_readability.ts",
               "tests/inspect_sequence_caption_replies.py", "tests/inspect_sequence_message_themes.py",
               "tests/browser_sequence_participants.ts", "src/native-sequence-participants.ts", "src/native-sequence.ts", "src/native-sequence-caption.ts",
               "src/native-sequence-caption-columns.ts", "src/native-sequence-caption-ink.ts", "src/standard-diagram.ts")
    write_json(args.output / ("sequence-participant-wrap-" + args.browser + ".json"), dict(
        environment=environment, baseline="RC32", beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), measurementSHA256=sha256((MEASURE + INK + EXTRA + STRUCTURE + TEXT_ROWS + INSTALL_FAULT + DIRECT_BOXES).encode()).hexdigest(),
        modulesSHA256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in modules},
        cases=records, directControls=direct, externalRequests=network, pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "participant-wrap comparisons passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc33/sequence-participant-wrap")
    run(parser.parse_args())
