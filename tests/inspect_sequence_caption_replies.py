"""Compare safe caption donation across a distant reply with an immutable bundle.

The left-hand critical frame must gain readable caption space while its distant
check and reply keep their source, arrows, type and clear placement. Whole words
may also use the recovered width when they fit without splitting. Inspect the
final SVG in a pinned offline browser; fixed layout, explicit padding, authored
rows, oversized opaque words and safe lanes remain exact controls. RC32 permits
the automatic self-message control to improve; its separate caption-space probe
requires the improvement against RC31 while the invariants below remain active.
RC33 also requires two A4 retained-type repairs to keep 12 pt text, complete
words and clear ink; their A5/fixed/padding variants retain the older contracts.
"""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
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


REFUSALS = ("source-body", "source-endpoint", "source-activation", "source-frame",
            "source-note", "authored-break", "wrong-message-id", "wrong-frame-id",
            "unknown-shape", "unknown-marker", "transformed-root", "nonfinite-width",
            "oversized-source", "measurement-failure", "late-write-rollback",
            "late-mark-rollback", "late-reply-rollback")
FAULTS = ("measurement-failure", "late-write-rollback", "late-mark-rollback", "late-reply-rollback")

DIRECT = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg');
 const first=svg.querySelector('text.messageText'),events=[...svg.querySelectorAll('[data-et="message"]')];
 const reply=events.at(-1),label=reply.previousElementSibling;
 const frame=svg.querySelector('g[data-et="control-structure"]');
 const actor=svg.querySelector('g[data-et="participant"][data-id="P1"] rect.actor-top');
''' + OBSERVE + r'''
 const ink=''' + INK + r''';
 let source=originalSource,trips=0,width=svg.viewBox.baseVal.width;
 const mutations={
  'source-body':()=>source=source.replace(': complete',': different'),
  'source-endpoint':()=>source=source.replace('P0-->>P5: complete','P0-->>P4: complete'),
  'source-activation':()=>source=source.replace('activate P1\n','').replace('deactivate P1\n',''),
  'source-frame':()=>source=source.replace('critical ReservationService','alt ReservationService'),
  'source-note':()=>source+='Note over P0,P1: external note\n',
  'authored-break':()=>source=source.replace('ReservationService is ready','ReservationService<br/><br/>is ready'),
  'wrong-message-id':()=>reply.setAttribute('data-id','i999'),
  'wrong-frame-id':()=>frame.setAttribute('data-id','i999'),
  'unknown-shape':()=>{const e=document.createElementNS(svg.namespaceURI,'circle');e.setAttribute('cx','10');e.setAttribute('cy','10');e.setAttribute('r','2');svg.append(e)},
  'unknown-marker':()=>reply.setAttribute('marker-end','url(#unknown-marker)'),
  'transformed-root':()=>svg.setAttribute('transform','translate(20,0)'),
  'nonfinite-width':()=>width=NaN,
  'oversized-source':()=>source+='%%'+'.'.repeat(8192),
 };
 if(mutations[alteration])mutations[alteration]();
 const before=svg.outerHTML,beforeGeometry=observe(),beforeInk=ink();
 if(alteration==='measurement-failure')first.getBBox=()=>{trips++;throw Error('controlled measurement failure')};
 if(alteration==='late-write-rollback'){
  const native=actor.setAttribute.bind(actor);actor.setAttribute=(name,value)=>{native(name,value);if(name==='x'){trips++;throw Error('controlled column write failure')}};}
 if(alteration==='late-mark-rollback'){
  const native=svg.setAttribute.bind(svg);svg.setAttribute=(name,value)=>{native(name,value);if(name==='data-zg-sequence-columns'){trips++;throw Error('controlled column mark failure')}};}
 if(alteration==='late-reply-rollback'){
  const native=label.setAttribute.bind(label);let writes=0;label.setAttribute=(name,value)=>{native(name,value);if(name==='x'&&++writes===2){trips++;throw Error('controlled reply relocation failure')}};}
 const applied=SequenceLaneProbe.redistributeSequenceCaptionColumns(svg,source,width);
 const after=svg.outerHTML,afterGeometry=observe(),afterInk=ink();
 let idempotent=null;
 if(applied){const once=svg.outerHTML;idempotent=!SequenceLaneProbe.redistributeSequenceCaptionColumns(svg,source,width)&&svg.outerHTML===once}
 return{applied,trips,alteration,unchanged:before===after,idempotent,before,after,beforeGeometry,afterGeometry,beforeInk,afterInk};
}'''


def verify_direct(row, label):
    before, after = row["beforeGeometry"], row["afterGeometry"]
    left, old_nodes = validate_height_observation(before, row["before"], label + " before")
    right, new_nodes = validate_height_observation(after, row["after"], label + " after")
    if not row["applied"]:
        assert row["unchanged"], (label, "non-atomic refusal")
        return
    assert row["idempotent"], (label, "non-idempotent retry")
    assert not message_contacts(row["afterInk"]), (label, "new message contact")
    assert len(row["afterInk"]["allCaptionContacts"]) < len(row["beforeInk"]["allCaptionContacts"])
    assert before["markers"] == after["markers"]
    assert len(old_nodes) == len(new_nodes)
    assert max(abs(a - b) for a, b in zip(map(float, before["viewBox"].split()),
                                        map(float, after["viewBox"].split()))) < .0002
    for index, (old, new) in enumerate(zip(before["shapes"], after["shapes"])):
        attrs, tag = old["attributes"], old["tag"]
        assert old["text"] == new["text"] and old["style"] == new["style"], (label, "appearance", index)
        assert old["matrix"] == new["matrix"], (label, "transform", index)
        assert abs(old["box"]["y"] - new["box"]["y"]) < .04
        assert abs(old["box"]["height"] - new["box"]["height"]) < .04
        if tag != "line":
            assert abs(old["box"]["width"] - new["box"]["width"]) < .04, (label, "rigid width", index)
        allowed = {"x1", "x2"} if tag == "line" else {"points"} if tag == "polygon" else {"x"}
        assert {k: v for k, v in attrs.items() if k not in allowed} == {
            k: v for k, v in new["attributes"].items() if k not in allowed
        }, (label, "unrelated attribute", index)
        for key in allowed:
            old_nodes[index].attrib.pop(key, None)
            new_nodes[index].attrib.pop(key, None)
        if tag == "text":
            for node in (old_nodes[index], new_nodes[index]):
                for descendant in node.iter():
                    if descendant.tag.endswith("}tspan"):
                        descendant.attrib.pop("x", None)
    for key in ("viewBox", "data-zg-sequence-columns"):
        left.attrib.pop(key, None)
        right.attrib.pop(key, None)
    assert canonical_svg_signature(ET.tostring(left).decode()) == canonical_svg_signature(ET.tostring(right).decode())
    compare_sequence_semantics(row["before"], row["after"], label)


def cases():
    folder = ROOT / "fixtures/sequence-lane-cases"
    result = []
    for row in json.loads((folder / "manifest.json").read_text())["cases"]:
        path = folder / (row["id"] + ".mmd")
        result.append(dict(id=row["id"], source=path.read_text(),
                           sourcePath=path.relative_to(ROOT).as_posix()))
    target = next(row for row in result if row["id"] == "seq-lane-left-both")
    for name, replacements in (
        ("whole-word-reply", {"ReservationService": "reservationsservice",
                              "ReconciliationService": "reconciliationservice"}),
        ("opaque-token-control", {"ReservationService": "reservationreconciliationauthorisationservice",
                                  "ReconciliationService": "reconciliationreservationauthorisationservice"}),
        ("authored-break-control", {"ReservationService": "Reservation<br/><br/>Service",
                                    "ReconciliationService": "Reconciliation<br/>Service"}),
    ):
        source = target["source"]
        for old, new in replacements.items():
            source = source.replace(old, new)
        result.append(dict(id=name, source=source, sourcePath=target["sourcePath"],
                           replacements=replacements))
    return result


def message_contacts(row):
    """Independently compare message glyphs with participant and frame ink.

    Caption rows are identified by their source condition, so legitimate reflow
    cannot hide a new contact by changing the row count. Message and frame event
    identities are checked separately by the semantic comparison.
    """
    def overlaps(a, b):
        return (a["x"] < b["x"] + b["width"] - .01
                and a["x"] + a["width"] > b["x"] + .01
                and a["y"] < b["y"] + b["height"] - .01
                and a["y"] + a["height"] > b["y"] + .01)
    obstacles = [("lifeline", line["id"], line["box"])
                 for line in row["lifelineBoxes"]]
    obstacles += [("activation", index, box)
                  for index, box in enumerate(row["activationBoxes"])]
    obstacles += [("frame", index, item["box"])
                  for index, item in enumerate(row["frameInk"])]
    obstacles += [("message", index, box)
                  for index, box in enumerate(row["messageBoxes"])]
    obstacles += [("caption", item["condition"], item["box"])
                  for item in row["conditionRows"]]
    contacts = {(label["id"], label["row"], kind, str(index))
                for label in row["messageLabelRows"]
                for kind, index, box in obstacles if overlaps(label["box"], box)}
    for label in row["messageLabelRows"]:
        for other in row["messageLabelRows"]:
            if label["id"] != other["id"] and overlaps(label["box"], other["box"]):
                contacts.add((label["id"], label["row"], "message-label", other["id"]))
    return sorted(contacts)


RETAINED_TYPE_REPAIRS = frozenset(("whole-word-reply-A4-auto", "opaque-token-control-A4-auto"))


def verify_retained_type_repair(key, before, after, before_svg, after_svg):
    """Replace two old geometry locks with stricter measurable A4 outcomes.

    The opaque word needs additional horizontal space at 12 pt. It may use
    the remaining A4 body width, but cannot trade away font size, source
    meaning, markers, frame membership, or final ink clearance to obtain it.
    """
    if key not in RETAINED_TYPE_REPAIRS:
        raise ValueError("Only the two retained-type A4 automatic conditions may change.")
    assert after["sourcePreserved"], (key, "source")
    for field in ("text", "actors", "messages", "fragments", "activations", "actorNames",
                  "frameMembers", "semanticEvents", "semanticFrames", "blankRows"):
        assert before[field] == after[field], (key, field)
    measured = (before["minTextPt"], before["heightPt"], after["minTextPt"], after["widthPt"], after["heightPt"])
    assert all(type(value) in (int, float) and math.isfinite(value) and value > 0 for value in measured), (key, "physical-measurement")
    assert before["captionContactCount"] > 0 and before["savedAudit"]["wordSplits"] > 0, (key, "defect-control")
    assert after["savedAudit"]["complete"] and after["savedAudit"] == after["native"]["readability"], (key, "saved-file-audit")
    assert before["savedAudit"]["signature"] == after["savedAudit"]["signature"], (key, "source-label-signature")
    assert after["savedAudit"]["wordSplits"] == 0 and after["savedAudit"]["stackedLabels"] == 0, (key, "complete-words")
    assert all(after["native"][field] == 0 for field in ("overlappingLabels", "outsideLabels", "overfullLabels")), (key, "label-geometry")
    assert after["captionContactCount"] == 0 and not after["allCaptionContacts"] and not after["messageInkContacts"], (key, "ink-clearance")
    assert after["minTextPt"] >= max(12, before["minTextPt"]) - .01, (key, "retained-type")
    assert after["fits"] and after["widthPt"] <= 180 * 72 / 25.4 + .01 and after["heightPt"] <= 267 * 72 / 25.4 + .01, (key, "A4-body-fit")
    assert after["heightPt"] < before["heightPt"] - 1, (key, "vertical-recovery")
    # This independently reads the saved SVGs, including marker definitions,
    # actor-relative endpoints, activation spans and frame/event membership.
    compare_sequence_semantics(before_svg, after_svg, key)


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    corpus = cases()
    conditions = [("A4", "auto", None), ("A5", "auto", None),
                  ("A5", "fixed", None), ("A5", "auto", 8)]
    if args.target_only:
        corpus = [case for case in corpus if case["id"] == "seq-lane-left-both"]
        conditions = conditions[:2]
    records, direct, errors, failures = {}, {}, [], []
    bundles = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest()
              for phase, dist in bundles.items()}
    with tempfile.TemporaryDirectory(prefix="zugumi-caption-replies-") as tmp:
        temporary = Path(tmp)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_native_readability.ts"),
                        "--target", "browser", "--format=iife", "--outfile", str(temporary / "probe.js")],
                       check=True, capture_output=True, text=True)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_sequence_lanes.ts"),
                        "--target", "browser", "--format=iife", "--outfile", str(temporary / "lanes.js")],
                       check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text(
            '<!doctype html><meta charset="utf-8"><script src="probe.js"></script>'
            '<script src="lanes.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.on("pageerror", lambda error: errors.append(str(error)))
            saved_page.goto((temporary / "host.html").as_uri())
            for phase, dist in bundles.items():
                for case in corpus:
                    with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        for paper, fit, padding in conditions:
                            suffix = "padding" if padding is not None else fit
                            key = case["id"] + "-" + paper + "-" + suffix
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            row = page.evaluate(MEASURE, dict(source=case["source"], paper=paper,
                                fit=fit, theme="sumikei", changes=changes))
                            row.update(page.evaluate(EXTRA))
                            row.update(page.evaluate(STRUCTURE))
                            row.update(page.evaluate(INK))
                            svg = row.pop("svg")
                            svg_path = args.output / "svg" / (key + "-" + phase + ".svg")
                            svg_path.write_text(svg)
                            row.update(svgFile=svg_path.relative_to(args.output).as_posix(),
                                svgSHA256=sha256(svg.encode()).hexdigest(),
                                canonicalSHA256=sha256(json.dumps(canonical_svg_signature(svg),
                                    ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
                                widthPt=row["dimensions"]["widthPt"],
                                heightPt=row["dimensions"]["heightPt"],
                                minTextPt=row["minPaintPt"],
                                captionContactCount=len(row["allCaptionContacts"]),
                                contactedCaptionCount=len(row["contactConditions"]),
                                messageInkContacts=message_contacts(row))
                            row["savedAudit"] = audit_saved(saved_page, case["source"],
                                                             svg_path.read_text(), "sequenceDiagram")
                            if row["savedAudit"] != row["native"].get("readability"):
                                failures.append([key, phase, "saved-file-audit"])
                            pair = records.setdefault(key, dict(source=case["source"],
                                sourcePath=case["sourcePath"],
                                replacements=case.get("replacements", {}),
                                sourceSHA256=sha256(case["source"].encode()).hexdigest(),
                                request=dict(paper=paper, paperFit=fit, appearance=changes.get("appearance"))))
                            pair[phase] = row
                            target = suffix == "auto" and (case["id"] == "seq-lane-left-both"
                                or case["id"] == "whole-word-reply" and paper == "A5")
                            if target:
                                png = args.output / (key + "-" + phase + ".png")
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase == "after":
                                before = pair["before"]
                                pair_checks(before, row, key, failures, fixed=fit == "fixed")
                                if not set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])):
                                    failures.append([key, "new-message-ink-contact"])
                                # RC32 deliberately improves these two retained
                                # controls. Semantic, marker and contact checks
                                # above still apply; fixed/padding variants stay
                                # exact. The RC32 caption-space stage separately
                                # verifies the positive self-message geometry.
                                self_improvement = (case["id"] == "seq-lane-self-control"
                                    and paper in ("A4", "A5") and suffix == "auto")
                                if key in RETAINED_TYPE_REPAIRS:
                                    try:
                                        verify_retained_type_repair(key, before, row,
                                            (args.output / before["svgFile"]).read_text(), svg)
                                    except (AssertionError, ValueError) as error:
                                        failures.append([key, "retained-type-repair", str(error)])
                                if not (target or self_improvement or key in RETAINED_TYPE_REPAIRS) and before["canonicalSHA256"] != row["canonicalSHA256"]:
                                    failures.append([key, "protected-final-svg"])
                        print(args.browser, phase, case["id"], "captured", flush=True)
            positives = ["seq-lane-left-both-" + paper + "-auto" for paper in ("A4", "A5")]
            if not args.target_only:
                positives.append("whole-word-reply-A5-auto")
            for key in positives:
                before, after = records[key]["before"], records[key]["after"]
                if not (before["captionContactCount"] > 0 and after["captionContactCount"] == 0
                        and before["savedAudit"]["wordSplits"] > 0 and after["savedAudit"]["wordSplits"] == 0
                        and not after["messageInkContacts"] and after["fits"]
                        and after["minTextPt"] >= before["minTextPt"] - .01
                        and after["widthPt"] <= before["widthPt"] + .01
                        and after["heightPt"] < before["heightPt"] - 1):
                    failures.append([key, "known-caption-reply-repair"])
            if not args.target_only:
                pair = records["seq-lane-left-both-A4-auto"]
                input_svg = (args.output / pair["before"]["svgFile"]).read_text()
                for alteration in ("positive", *REFUSALS):
                    try:
                        row = saved_page.evaluate(DIRECT, dict(input=input_svg,
                            originalSource=pair["source"], alteration=alteration))
                    except Exception as error:
                        failures.append(["direct-evaluation", alteration, str(error)])
                        continue
                    direct[alteration] = row
                    try:
                        verify_direct(row, alteration)
                        assert row["applied"] == (alteration == "positive"), (alteration, "unexpected adoption")
                        if alteration in FAULTS:
                            assert row["trips"] > 0, (alteration, "injection not exercised")
                    except AssertionError as error:
                        failures.append(["direct", alteration, str(error)])
    if network or errors:
        failures.append(["environment", network, errors])
    if hashes != {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest()
                  for phase, dist in bundles.items()}:
        failures.append(["bundle-changed-during-comparison"])
    modules = ("scripts/browser_env.py", "scripts/verify_rc24.py", "tests/inspect_sequence_lanes.py",
               "tests/inspect_sequence_density.py", "tests/inspect_sequence_columns.py",
               "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
               "tests/inspect_native_label_readability.py", "tests/browser_native_readability.ts",
               "tests/browser_sequence_lanes.ts", "tests/inspect_sequence_message_columns.py",
               "tests/inspect_sequence_height_controls.py",
               "src/native-sequence-caption-columns.ts", "src/native-sequence-message-clearance.ts")
    write_json(args.output / ("sequence-caption-replies-" + args.browser + ".json"), dict(
        environment=environment, beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        measurementSHA256=sha256((MEASURE + INK + EXTRA + STRUCTURE).encode()).hexdigest(),
        modulesSHA256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in modules},
        targetOnly=args.target_only, cases=records, direct=direct, externalRequests=network,
        pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "caption and distant reply comparisons passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc30/sequence-caption-replies")
    parser.add_argument("--target-only", action="store_true", help="Run only the two positive A4/A5 conditions.")
    run(parser.parse_args())
