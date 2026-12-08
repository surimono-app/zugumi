"""Compare scaled self-message clearance with immutable RC38.

Every accepted repair must reduce actual final SVG contacts while preserving
source events, complete words, physical text size and explicitly fixed layout.
The matrix includes both Japanese font themes, two papers and three host scales.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from browser_env import browser_session, clean_consumer, write_json
from inspect_sequence_participant_wrap import capture
from inspect_sequence_self_label_clearance import INSTALL_COUNTER, COUNTER, DIRECT as RC37_DIRECT, DIRECT_CONTROLS as RC37_DIRECT_CONTROLS
from inspect_sequence_lanes import INK
from inspect_sequence_caption_replies import message_contacts
from verify_rc24 import compare_sequence_semantics

RC38_CORE = "6ab9ef5677f90ace1e32d8ab81b63f8265d28294c6df2b1fee6635df9a2b4411"


DIRECT_CONTROLS = (*RC37_DIRECT_CONTROLS, "late-frame-curve-clipping",
                   "message-horizontal-transform", "message-css-transform", "message-positive-time-transform",
                   "message-css-3d-transform")
DIRECT = RC37_DIRECT.replace(
    "return set.apply(this,args);};",
    r"""const result=set.apply(this,args);
 if(kind==='late-frame-curve-clipping'&&args[0]==='data-zg-sequence-columns'){
  trips++;
  const curve=svg.querySelector('path[data-et="message"]'),values=curve.getAttribute('d').match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu).map(Number);
  values[2]+=500;values[4]+=500;
  set.call(curve,'d',`M ${values[0]},${values[1]} C ${values[2]},${values[3]} ${values[4]},${values[5]} ${values[6]},${values[7]}`);
 }
 return result;};""",
)
DIRECT = DIRECT.replace("const inputSvg=svg.outerHTML", r"""
 if(kind==='message-horizontal-transform')event.setAttribute('transform','translate(1,-10)');
 if(kind==='message-css-transform')event.style.transform='translate(1px,-10px)';
 if(kind==='message-positive-time-transform')event.setAttribute('transform','translate(0,1)');
 if(kind==='message-css-3d-transform'){
  const shift=event.transform.baseVal.consolidate().matrix.f;
  event.style.transform=`translate3d(0px,${shift}px,1px)`;
 }
 const inputSvg=svg.outerHTML""")


def event_time_coordinates(row):
    """Bind event endpoints and activation intervals independently of curve controls."""
    result = []
    for geometry in row["eventGeometry"]:
        kind, transform = geometry[0], geometry[11]
        if kind == "line":
            values = [float(geometry[6]), float(geometry[8])]
        elif kind == "rect":
            values = [float(geometry[4]), float(geometry[10])]
        elif kind == "path":
            numbers = [float(value) for value in re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", geometry[1], re.I)]
            if len(numbers) != 8:
                raise ValueError("Expected one source-bound cubic self message")
            values = [numbers[1], numbers[7]]
        else:
            raise ValueError("Unknown sequence event geometry")
        result.append([kind, values, transform])
    return result


def manuscripts():
    path = ROOT / "fixtures/rc37-sequence-self-cases/self-tight.mmd"
    source = path.read_text()
    for theme in ("sumikei", "benigara"):
        for scale, suffix in ((.75, "075"), (1, "100"), (1.25, "125")):
            for paper in ("A4", "A5"):
                for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})):
                    yield dict(id=f"self-tight-{theme}-scale-{suffix}-{paper}-" + ("padding" if appearance else fit),
                               source=source, sourceFile=path.relative_to(ROOT).as_posix(),
                               request=dict(paper=paper, paperFit=fit, theme=theme,
                                            plannedScale=scale, appearance=appearance))

    for name in ("self-markers", "self-authored-frame"):
        path = ROOT / "fixtures/rc37-sequence-self-cases" / (name + ".mmd")
        for paper in ("A4", "A5"):
            for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})):
                yield dict(id=f"{name}-benigara-scale-100-{paper}-" + ("padding" if appearance else fit),
                           source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix(),
                           request=dict(paper=paper, paperFit=fit, theme="benigara", plannedScale=1, appearance=appearance))


def caption_contacts(row):
    return {(item["condition"], item["kind"], item["index"]) for item in row}


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    distributions = {"before": args.previous_dist, "after": args.dist}
    hashes = {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}
    if hashes["before"] != RC38_CORE:
        raise ValueError("Expected the immutable RC38 distribution.")
    inputs = [Path(__file__), ROOT / "src/native-sequence-caption-columns.ts",
              ROOT / "src/native-sequence-self-label.ts", ROOT / "src/native-sequence-tabs.ts",
              ROOT / "src/native-sequence-tab-clearance.ts",
              ROOT / "src/native-sequence-frame-ink.ts",
              ROOT / "tests/browser_sequence_self_label_clearance.ts",
              *sorted((ROOT / "fixtures/rc37-sequence-self-cases").glob("*.mmd"))]
    input_hashes = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in inputs}
    cases, controls, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-self-variants-") as tmp:
        temporary = Path(tmp)
        for entry, name in (("browser_native_readability.ts", "audit.js"),
                            ("browser_sequence_participants.ts", "boxes.js"),
                            ("browser_sequence_self_label_clearance.ts", "self.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser",
                            "--format", "iife", "--outfile", str(temporary / name)],
                           check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="audit.js"></script><script src="boxes.js"></script><script src="self.js"></script><body></body></html>')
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
                        changes = {"appearance": request["appearance"]} if request["appearance"] else {}
                        path = args.output / "svg" / f"{key}-{phase}.svg"
                        page.evaluate(INSTALL_COUNTER)
                        try:
                            row, svg = capture(page, saved, manuscript["source"], request["paper"],
                                               request["paperFit"], request["theme"], request["plannedScale"],
                                               changes, path, args.output)
                        finally:
                            provider = page.evaluate(COUNTER)
                        reopened = saved.evaluate(INK)
                        row["reopenedMessageInkContacts"] = message_contacts(reopened)
                        row["reopenedCaptionContacts"] = reopened["allCaptionContacts"]
                        if set(map(tuple, row["reopenedMessageInkContacts"])) != set(map(tuple, row["messageInkContacts"])):
                            failures.append([key, phase, "saved-message-contacts"])
                        if caption_contacts(row["reopenedCaptionContacts"]) != caption_contacts(row["allCaptionContacts"]):
                            failures.append([key, phase, "saved-caption-contacts"])
                        row["providerCalls"] = provider
                        row["eventTimeCoordinates"] = event_time_coordinates(row)
                        row["selfLabelRepairApplied"] = 'data-zg-sequence-self-label="whole-word-lane"' in svg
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
                        check(set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])), "new-message-contact")
                        if automatic and request["paper"] == "A5" and request["plannedScale"] == 1.25:
                            check(not row["messageInkContacts"], "scaled-self-message-contact-remains")
                            check(row["selfLabelRepairApplied"], "scaled-self-message-repair-missing")
                            check(before["eventTimeCoordinates"] == row["eventTimeCoordinates"], "event-time-coordinates")
                            check(len(before["messageLabelRows"]) == len(row["messageLabelRows"]) and all(
                                left["id"] == right["id"] and left["text"] == right["text"] and
                                abs(left["box"]["y"] - right["box"]["y"]) < .05 and
                                abs(left["box"]["height"] - right["box"]["height"]) < .05
                                for left, right in zip(before["messageLabelRows"], row["messageLabelRows"])), "message-label-time-coordinates")
                        if key in ("self-tight-benigara-scale-100-A4-auto", "self-authored-frame-benigara-scale-100-A4-auto"):
                            check(row["fragmentTabInsetPt"] >= row["minTextPt"] * .2 - .02, "keyword-tab-clearance")
                        check(caption_contacts(row["allCaptionContacts"]) <= caption_contacts(before["allCaptionContacts"]), "new-caption-contact")
                        for field in ("outsideLabels", "overlappingLabels", "overfullLabels"):
                            check(row["native"][field] is not None and before["native"][field] is not None and row["native"][field] <= before["native"][field], field)
                        pair["improved"] = len(row["messageInkContacts"]) < len(before["messageInkContacts"])
                        pair["keywordTabImproved"] = automatic and row["fragmentTabInsetPt"] > before["fragmentTabInsetPt"] + .1
                        if not automatic:
                            check(before["canonicalSHA256"] == row["canonicalSHA256"], "explicit-presentation-control")
            target = cases.get("self-tight-sumikei-scale-125-A5-auto")
            if target:
                for kind in DIRECT_CONTROLS:
                    before = target["before"]
                    result = saved.evaluate(DIRECT, dict(markup=(args.output / before["svgFile"]).read_text(),
                        source=target["source"], paperWidth=before["paperBounds"]["widthPt"] / .75, kind=kind))
                    expected = kind == "available"
                    if result["applied"] != expected or result["unchanged"] == expected:
                        failures.append([kind, "transaction-acceptance-or-restoration"])
                    if kind in ("available", "idempotent") and (not result.get("audit") or result["audit"]["contacts"]):
                        failures.append([kind, "direct-message-ink-proof"])
                    if kind == "idempotent" and result["firstApplied"] is not True:
                        failures.append([kind, "idempotent-setup"])
                    if ("failure" in kind or kind == "late-frame-curve-clipping") and result["trips"] < 1:
                        failures.append([kind, "fault-not-reached"])
                    for field, suffix in (("inputSvg", "before"), ("svg", "after")):
                        markup = result.pop(field)
                        saved.evaluate("markup => {document.body.innerHTML=markup}", markup)
                        result[suffix + "FrameMembers"] = saved.evaluate(INK)["frameMembers"]
                        path = args.output / "svg" / f"direct-{kind}-{suffix}.svg"
                        path.write_text(markup)
                        result[suffix + "SVGFile"] = path.relative_to(args.output).as_posix()
                        result[suffix + "SVGSHA256"] = sha256(markup.encode()).hexdigest()
                    if result["beforeFrameMembers"] != result["afterFrameMembers"]:
                        failures.append([kind, "direct-frame-membership"])
                    result["sourceSHA256"] = sha256(result["source"].encode()).hexdigest()
                    result["passed"] = not any(failure[0] == kind for failure in failures)
                    controls[kind] = result
            saved.close()
    improved = [key for key, pair in cases.items() if pair.get("improved")]
    if not improved:
        failures.append(["no-improved-self-message-variant"])
    failures.extend([["page-error", item] for item in errors] + [["external-request", item] for item in network])
    if input_hashes != {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in inputs}:
        failures.append(["source-changed-during-comparison"])
    if hashes != {name: sha256((path / "zugumi.js").read_bytes()).hexdigest() for name, path in distributions.items()}:
        failures.append(["distribution-changed-during-comparison"])
    receipt = dict(version=json.loads((ROOT / "package.json").read_text())["version"],
                   kind="sequence-scaled-clearance", browser=args.browser,
                   passed=not failures, coreSHA256=hashes["after"], beforeSHA256=hashes["before"], baselineVersion="0.1.0-rc.38",
                   producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), environment=environment,
                   cases=cases, directControls=controls, improved=improved, failures=failures, pageErrors=errors, externalRequests=network,
                   keywordTabImproved=[key for key, pair in cases.items() if pair.get("keywordTabImproved")],
                   developmentOnly=bool(args.focus), inputSHA256=input_hashes)
    write_json(args.output / f"sequence-scaled-clearance-{args.browser}.json", receipt)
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
