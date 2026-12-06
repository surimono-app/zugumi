"""Measure caption space around self calls and authored nested frames.

Compare the public rendering API with an immutable RC31 bundle, then reread
the saved SVG in an independent browser document. Self-call curves and arrow
markers must retain their meaning while nearby captions gain space. Authored
lines and blank rows remain intact in nested frames. Explicit padding, fixed
layout and unsupported crowded conditions remain controls. Direct input and fault checks prove
that a rejected column plan leaves the entire SVG unchanged.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature, compare_sequence_semantics, validate_height_observation
from inspect_sequence_lanes import MEASURE, INK, pair_checks
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_native_label_readability import inspect as audit_saved
from inspect_sequence_message_columns import OBSERVE
from inspect_sequence_caption_replies import message_contacts


RC31_CORE = "b4971b98c36e6949b4483c02de763eae2687c5648736b2b6ebe27e8560debb96"
REFUSALS = (
    "source-body", "source-endpoint", "source-activation", "source-frame",
    "source-note", "source-message-break", "wrong-message-id", "wrong-frame-id",
    "wrong-curve-owner", "unknown-curve", "unknown-shape", "unknown-actor-outline", "unknown-marker",
    "transformed-root", "transformed-container", "translated-shape",
    "nonfinite-width", "oversized-source", "measurement-failure",
    "late-write-rollback", "late-curve-rollback", "late-mark-rollback",
    "late-existing-mark-rollback",
)
FAULTS = ("measurement-failure", "late-write-rollback", "late-curve-rollback",
          "late-mark-rollback", "late-existing-mark-rollback")
NESTED_CHECKS = ("positive", "source-body", "source-endpoint", "source-frame",
                 "wrong-frame-id", "unknown-shape", "transformed-root",
                 "measurement-failure", "late-write-rollback", "late-mark-rollback",
                 "late-existing-mark-rollback")

DIRECT = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg');
 const first=svg.querySelector('text.messageText'),events=[...svg.querySelectorAll('[data-et="message"]')];
 const self=events.find(e=>e.getAttribute('data-from')===e.getAttribute('data-to'));
 const frame=svg.querySelector('g[data-et="control-structure"]');
 const actor=svg.querySelector('g[data-et="participant"][data-id="P1"] rect.actor-top');
''' + OBSERVE + r'''
 const ink=''' + INK + r''';
 let source=originalSource,trips=0,width=svg.viewBox.baseVal.width;
 const mutations={
  'source-body':()=>source=source.replace('P1->>P1: reserve','P1->>P1: different'),
  'source-endpoint':()=>source=source.replace('P1->>P1: reserve','P1->>P2: reserve'),
  'source-activation':()=>source=source.replace('activate P1\n','').replace('deactivate P1\n',''),
  'source-frame':()=>source=source.replace('critical ReservationService','alt ReservationService'),
  'source-note':()=>source+='Note over P0,P1: external note\n',
  'source-message-break':()=>source=source.replace('P1->>P1: reserve','P1->>P1: reserve<br/>again'),
  'wrong-message-id':()=>self.setAttribute('data-id','i999'),
  'wrong-frame-id':()=>frame.setAttribute('data-id','i999'),
  'wrong-curve-owner':()=>{let index=0;self.setAttribute('d',self.getAttribute('d').replace(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu,value=>String(Number(value)+(index++%2===0?7:0))))},
  'unknown-curve':()=>self.setAttribute('d',self.getAttribute('d')+' L 0 0'),
  'unknown-shape':()=>{const e=document.createElementNS(svg.namespaceURI,'circle');e.setAttribute('cx','10');e.setAttribute('cy','10');e.setAttribute('r','2');svg.append(e)},
  'unknown-actor-outline':()=>{const rect=actor.cloneNode(true);rect.setAttribute('class','unrecognized-actor-outline');rect.setAttribute('fill','none');rect.setAttribute('stroke','red');actor.parentElement.append(rect)},
  'unknown-marker':()=>self.setAttribute('marker-end','url(#unknown-marker)'),
  'transformed-root':()=>svg.setAttribute('transform','translate(20,0)'),
  'transformed-container':()=>{const group=actor.parentElement,link=document.createElementNS(svg.namespaceURI,'a');link.setAttribute('transform','translate(20,0)');group.replaceWith(link);link.append(group)},
  'translated-shape':()=>first.setAttribute('transform','translate(0,1)'),
  'nonfinite-width':()=>width=NaN,
  'oversized-source':()=>source+='%%'+'.'.repeat(8192),
  'late-existing-mark-rollback':()=>svg.setAttribute('data-zg-sequence-columns','caption-lanes'),
 };
 if(mutations[alteration])mutations[alteration]();
 const before=svg.outerHTML,beforeGeometry=observe(),beforeInk=ink();
 if(alteration==='measurement-failure')first.getBBox=()=>{trips++;throw Error('controlled measurement failure')};
 if(alteration==='late-write-rollback'){
  const native=actor.setAttribute.bind(actor);actor.setAttribute=(name,value)=>{native(name,value);if(name==='x'){trips++;throw Error('controlled actor relocation failure')}};}
 if(alteration==='late-curve-rollback'){
  const native=self.setAttribute.bind(self);self.setAttribute=(name,value)=>{native(name,value);if(name==='d'){trips++;throw Error('controlled curve relocation failure')}};}
 if(alteration==='late-mark-rollback'||alteration==='late-existing-mark-rollback'){
  const native=svg.setAttribute.bind(svg);svg.setAttribute=(name,value)=>{native(name,value);if(name==='data-zg-sequence-columns'){trips++;throw Error('controlled column mark failure')}};}
 const applied=SequenceLaneProbe.redistributeSequenceCaptionColumns(svg,source,width);
 const after=svg.outerHTML,afterGeometry=observe(),afterInk=ink();
 let idempotent=null;
 if(applied){const once=svg.outerHTML;idempotent=!SequenceLaneProbe.redistributeSequenceCaptionColumns(svg,source,width)&&svg.outerHTML===once}
 return{applied,trips,alteration,source,unchanged:before===after,idempotent,before,after,beforeGeometry,afterGeometry,beforeInk,afterInk};
}'''

# Use the untouched RC31 fixed drawing to exercise the adapter before any
# automatic caption pass. The public fixed request is separately required to
# stay byte-equivalent; direct adapter calls deliberately test its own contract.
NESTED_DIRECT = DIRECT.replace(
    "const self=events.find(e=>e.getAttribute('data-from')===e.getAttribute('data-to'));",
    "const self=events[0];",
).replace("P1->>P1: reserve", "P1->>P2: reserve").replace(
    "P1->>P1: different", "P1->>P2: different"
).replace(
    "source.replace('P1->>P2: reserve','P1->>P2: reserve')",
    "source.replace('P1->>P2: reserve','P1->>P3: reserve')",
).replace("critical ReservationService", "critical HTTPRequestReady").replace(
    "alt ReservationService", "alt HTTPRequestReady"
)


def verify_direct(row, label, require_self=True):
    """Bind platform geometry to saved paint and permit horizontal moves only."""
    before, after = row["beforeGeometry"], row["afterGeometry"]
    left, old_nodes = validate_height_observation(before, row["before"], label + " before", numeric=row["applied"])
    right, new_nodes = validate_height_observation(after, row["after"], label + " after", numeric=row["applied"])
    if not row["applied"]:
        assert row["unchanged"] and row["before"] == row["after"], (label, "non-atomic refusal")
        return
    assert row["idempotent"], (label, "non-idempotent column plan")
    assert set(message_contacts(row["afterInk"])) <= set(message_contacts(row["beforeInk"])), (label, "new message contact")
    assert len(row["afterInk"]["allCaptionContacts"]) < len(row["beforeInk"]["allCaptionContacts"])
    assert before["markers"] == after["markers"]
    assert len(old_nodes) == len(new_nodes)
    assert max(abs(a - b) for a, b in zip(map(float, before["viewBox"].split()),
                                        map(float, after["viewBox"].split()))) < .0002
    self_paths = 0
    for index, (old, new) in enumerate(zip(before["shapes"], after["shapes"])):
        attrs, tag = old["attributes"], old["tag"]
        assert old["text"] == new["text"] and old["style"] == new["style"], (label, "appearance", index)
        assert old["matrix"] == new["matrix"], (label, "transform", index)
        assert abs(old["box"]["y"] - new["box"]["y"]) < .04
        assert abs(old["box"]["height"] - new["box"]["height"]) < .04
        if tag != "line":
            assert abs(old["box"]["width"] - new["box"]["width"]) < .04, (label, "rigid width", index)
        allowed = {"x1", "x2"} if tag == "line" else {"d"} if tag == "path" else {"points"} if tag == "polygon" else {"x"}
        assert {k: v for k, v in attrs.items() if k not in allowed} == {
            k: v for k, v in new["attributes"].items() if k not in allowed
        }, (label, "unrelated attribute", index)
        if tag == "path":
            numbers = lambda value: list(map(float, re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", value, re.I)))
            previous, current = numbers(attrs["d"]), numbers(new["attributes"]["d"])
            assert len(previous) == len(current) == 8
            assert previous[1::2] == current[1::2], (label, "self call time changed")
            dx = current[0] - previous[0]
            assert max(abs(b - a - dx) for a, b in zip(previous[::2], current[::2])) < .0002
            self_paths += 1
        for key in allowed:
            old_nodes[index].attrib.pop(key, None)
            new_nodes[index].attrib.pop(key, None)
        if tag == "text":
            for node in (old_nodes[index], new_nodes[index]):
                for descendant in node.iter():
                    if descendant.tag.endswith("}tspan"):
                        descendant.attrib.pop("x", None)
    if require_self:
        assert self_paths, (label, "self curve not observed")
    for key in ("viewBox", "data-zg-sequence-columns"):
        left.attrib.pop(key, None)
        right.attrib.pop(key, None)
    assert canonical_svg_signature(ET.tostring(left).decode()) == canonical_svg_signature(ET.tostring(right).decode())
    compare_sequence_semantics(row["before"], row["after"], label)


def cases():
    path = ROOT / "fixtures/sequence-lane-cases/seq-lane-self-control.mmd"
    source = path.read_text()
    result = [dict(id="seq-lane-self-control", source=source, sourcePath=path.relative_to(ROOT).as_posix(), improved=True, repair="self-caption")]
    for name, arrow in (("self-dashed", "-->>"), ("self-cross", "--x"), ("self-async", "-)")):
        result.append(dict(id=name, source=source.replace("P1->>P1: reserve", "P1" + arrow + "P1: reserve"),
                           sourcePath=path.relative_to(ROOT).as_posix(), replacements={"selfArrow": arrow}, improved=True, repair="self-caption"))
    for folder, name in (("sequence-lane-cases", "seq-lane-middle-both"),
                         ("sequence-self-cases", "seq-self-tight-control")):
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        result.append(dict(id=name, source=path.read_text(), sourcePath=path.relative_to(ROOT).as_posix(), improved=False))
    for folder, name, papers, repair in (
        # RC33 preserves the selected 12 pt A4 type while wrapping participant
        # names, so both papers now clear the authored nested condition.
        ("sequence-recovery-cases", "seq-height-authored-branches", ["A4", "A5"], "nested-overlap"),
        ("sequence-height-cases", "seq-height-authored-blank", ["A4", "A5"], "nested-spacing"),
        ("sequence-recovery-cases", "seq-height-authored-two-blanks", ["A4", "A5"], "nested-spacing"),
    ):
        path = ROOT / "fixtures" / folder / (name + ".mmd")
        result.append(dict(id=name, source=path.read_text(), sourcePath=path.relative_to(ROOT).as_posix(),
                           improved=True, improvePapers=papers, repair=repair))
    return result


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    records, direct, errors, failures = {}, {}, [], []
    bundles = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}
    assert hashes["before"] == RC31_CORE, "Expected the immutable RC31 defect bundle."
    with tempfile.TemporaryDirectory(prefix="zugumi-caption-space-") as tmp:
        temporary = Path(tmp)
        for name, entry in (("audit", "browser_native_readability.ts"), ("lanes", "browser_sequence_lanes.ts")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser",
                            "--format=iife", "--outfile", str(temporary / (name + ".js"))],
                           check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><script src="lanes.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.on("pageerror", lambda error: errors.append(str(error)))
            saved_page.goto((temporary / "host.html").as_uri())
            for phase, dist in bundles.items():
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for case in cases():
                        conditions = [("A4", "auto", None), ("A5", "auto", None)]
                        if case["improved"]:
                            conditions += [("A5", "fixed", None), ("A5", "auto", 8)]
                        for paper, fit, padding in conditions:
                            suffix = "padding" if padding is not None else fit
                            key = case["id"] + "-" + paper + "-" + suffix
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            row = page.evaluate(MEASURE, dict(source=case["source"], paper=paper, fit=fit, theme="sumikei", changes=changes))
                            row.update(page.evaluate(EXTRA))
                            row.update(page.evaluate(STRUCTURE))
                            row.update(page.evaluate(INK))
                            row["paperBounds"] = page.evaluate("paper=>Zugumi.paperPreset(paper)", paper)
                            svg = row.pop("svg")
                            path = args.output / "svg" / (key + "-" + phase + ".svg")
                            path.write_text(svg)
                            row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest(),
                                       canonicalSHA256=sha256(json.dumps(canonical_svg_signature(svg), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
                                       widthPt=row["dimensions"]["widthPt"], heightPt=row["dimensions"]["heightPt"], minTextPt=row["minPaintPt"],
                                       captionContactCount=len(row["allCaptionContacts"]), contactedCaptionCount=len(row["contactConditions"]),
                                       messageInkContacts=message_contacts(row))
                            row["savedAudit"] = audit_saved(saved_page, case["source"], path.read_text(), "sequenceDiagram")
                            if row["savedAudit"] != row["native"].get("readability"):
                                failures.append([key, phase, "saved-file-audit"])
                            pair = records.setdefault(key, dict(source=case["source"], sourcePath=case["sourcePath"],
                                replacements=case.get("replacements", {}), sourceSHA256=sha256(case["source"].encode()).hexdigest(),
                                request=dict(mode="view", paper=paper, paperFit=fit, theme="sumikei", appearance=changes.get("appearance")),
                                repair=case.get("repair"),
                                improved=case["improved"] and suffix == "auto" and paper in case.get("improvePapers", ["A4", "A5"])))
                            pair[phase] = row
                            if case["id"] in ("seq-lane-self-control", "seq-height-authored-branches") and suffix == "auto":
                                png = args.output / (key + "-" + phase + ".png")
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase == "after":
                                before = pair["before"]
                                pair_checks(before, row, key, failures, fixed=fit == "fixed")
                                compare_sequence_semantics((args.output / before["svgFile"]).read_text(), svg, key)
                                if not set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])):
                                    failures.append([key, "new-message-ink-contact"])
                                if not pair["improved"] and before["canonicalSHA256"] != row["canonicalSHA256"]:
                                    failures.append([key, "protected-final-svg"])
                            print(args.browser, phase, key, "captured", flush=True)
            for key, pair in records.items():
                if not pair["improved"]:
                    continue
                before, after = pair["before"], pair["after"]
                if not (after["captionContactCount"] == 0 and after["savedAudit"]["wordSplits"] == 0
                        and not after["messageInkContacts"] and after["fits"]
                        and after["minTextPt"] >= before["minTextPt"] - .01
                        and after["widthPt"] <= after["paperBounds"]["widthPt"] + .01
                        and after["heightPt"] <= after["paperBounds"]["heightPt"] + .01
                        and before["blankRows"] == after["blankRows"]):
                    failures.append([key, "caption-space-quality"])
                if pair["repair"] == "self-caption":
                    if not (before["captionContactCount"] > 0 and before["savedAudit"]["wordSplits"] > 0
                            and after["heightPt"] < before["heightPt"] - 1):
                        failures.append([key, "known-self-caption-repair"])
                elif pair["repair"] == "nested-overlap":
                    if not (before["native"]["overlappingLabels"] > 0 and after["native"]["overlappingLabels"] == 0
                            and before["captionContactCount"] > 0 and after["widthPt"] < before["widthPt"] - 1
                            and after["heightPt"] <= before["heightPt"] + .01):
                        failures.append([key, "known-nested-overlap-repair"])
                elif pair["repair"] == "nested-spacing":
                    if not (after["heightPt"] < before["heightPt"] - 1 and after["minTextPt"] >= 8.99):
                        failures.append([key, "known-authored-spacing-repair"])
                if pair["repair"].startswith("nested-"):
                    for condition in re.findall(r"^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$", pair["source"], re.M):
                        if not re.search(r"<br\b", condition, re.I):
                            continue
                        expected = [line.strip() for line in re.split(r"<br\s*/?\s*>", condition, flags=re.I)]
                        actual = [detail["lines"] for detail in after["savedAudit"]["details"] if detail["label"] == condition]
                        if actual != [expected]:
                            failures.append([key, "authored-lines", condition, expected, actual])
            pair = records["seq-lane-self-control-A4-auto"]
            input_svg = (args.output / pair["before"]["svgFile"]).read_text()
            for alteration in ("positive", *REFUSALS):
                try:
                    row = saved_page.evaluate(DIRECT, dict(input=input_svg, originalSource=pair["source"], alteration=alteration))
                    direct[alteration] = row
                    verify_direct(row, alteration)
                    assert row["applied"] == (alteration == "positive"), (alteration, "unexpected adoption")
                    if alteration in FAULTS:
                        assert row["trips"] > 0, (alteration, "injection not exercised")
                except Exception as error:
                    failures.append(["direct", alteration, str(error)])
            pair = records["seq-height-authored-branches-A5-fixed"]
            input_svg = (args.output / pair["before"]["svgFile"]).read_text()
            for alteration in NESTED_CHECKS:
                label = "nested-" + alteration
                try:
                    row = saved_page.evaluate(NESTED_DIRECT, dict(input=input_svg, originalSource=pair["source"], alteration=alteration))
                    row.update(inputCase="seq-height-authored-branches-A5-fixed", inputSVGFile=pair["before"]["svgFile"])
                    direct[label] = row
                    verify_direct(row, label, require_self=False)
                    assert row["applied"] == (alteration == "positive"), (label, "unexpected adoption")
                    if alteration in FAULTS:
                        assert row["trips"] > 0, (label, "injection not exercised")
                except Exception as error:
                    failures.append(["direct", label, str(error)])
    if network or errors:
        failures.append(["environment", network, errors])
    if hashes != {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in bundles.items()}:
        failures.append(["bundle-changed-during-comparison"])
    modules = ("scripts/browser_env.py", "scripts/verify_rc24.py", "tests/inspect_sequence_lanes.py",
               "tests/inspect_sequence_density.py", "tests/inspect_sequence_columns.py", "tests/inspect_native_refinements.py",
               "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py", "tests/browser_native_readability.ts",
               "tests/browser_sequence_lanes.ts", "tests/inspect_sequence_message_columns.py", "tests/inspect_sequence_height_controls.py",
               "tests/inspect_sequence_caption_replies.py", "src/native-sequence-caption-columns.ts", "src/native-sequence-message-clearance.ts",
               "src/native-sequence-self-clearance.ts", "src/native-sequence-height.ts", "src/native-sequence-caption.ts",
               "src/native-sequence-identifier.ts")
    write_json(args.output / ("sequence-caption-space-" + args.browser + ".json"), dict(
        environment=environment, baseline="RC31", beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), measurementSHA256=sha256((MEASURE + INK + EXTRA + STRUCTURE).encode()).hexdigest(),
        modulesSHA256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in modules},
        cases=records, direct=direct, externalRequests=network, pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "caption-space comparisons and", len(direct), "direct checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc32/sequence-caption-space")
    run(parser.parse_args())
