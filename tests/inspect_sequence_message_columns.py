"""Check fixed-width message lane redistribution against real RC27 drawings.

The production pass is exercised separately from the observers. Browser-native
geometry, parsed SVG attributes and source/event identities verify that spare
horizontal space is redistributed without modifying text, time, curve shape,
activation width or diagram width. Unknown inputs and injected failures must
leave the complete SVG unchanged.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE
from inspect_sequence_height_controls import PROBE as HEIGHT_PROBE
from verify_rc24 import (
    canonical_svg_signature,
    compare_sequence_semantics,
    validate_height_observation,
)

SOURCES = {
    "active-short": "fixtures/sequence-self-cases/seq-self-active-short.mmd",
    "self-message": "fixtures/sequence-height-cases/seq-height-self-message.mmd",
    "self-markers": "fixtures/sequence-recovery-cases/seq-height-self-markers.mmd",
    "parallel-branches": "fixtures/sequence-height-cases/seq-height-par-branches.mmd",
    "active-markers": "fixtures/sequence-self-cases/seq-self-active-markers.mmd",
    "tight-self": "fixtures/sequence-self-cases/seq-self-tight-control.mmd",
    "tight-message": "fixtures/sequence-message-cases/seq-message-tight-control.mmd",
}
REFUSALS = (
    "source-body", "source-endpoint", "source-activation", "source-frame",
    "source-note", "source-message-break", "wrong-message-id", "wrong-frame-id",
    "wrong-curve-owner", "unknown-curve", "unknown-shape", "unknown-actor-outline",
    "transformed-container", "transformed-root", "unknown-marker",
    "translated-shape", "nonfinite-width", "oversized-source", "measurement-failure",
    "late-write-rollback", "late-mark-rollback", "late-existing-mark-rollback",
)
FAULTS = ("measurement-failure", "late-write-rollback", "late-mark-rollback", "late-existing-mark-rollback")

OBSERVE = HEIGHT_PROBE[
    HEIGHT_PROBE.index(" const observe=()=>{"):
    HEIGHT_PROBE.index(" let source=originalSource")
]
DIRECT = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg');
 const first=svg.querySelector('text.messageText'),events=[...svg.querySelectorAll('[data-et="message"]')];
 const message=events[0],self=events.find(e=>e.getAttribute('data-from')===e.getAttribute('data-to'));
 const frame=svg.querySelector('g[data-et="control-structure"]');
 const actor=svg.querySelector('g[data-et="participant"][data-id="P1"] rect.actor-top');
''' + OBSERVE + r'''
 let source=originalSource,trips=0,width=446;
 const mutations={
  'source-body':()=>source=source.replace(': inspect\n',': modified\n'),
  'source-endpoint':()=>source=source.replace('P0->>P1: check','P0->>P2: check'),
  'source-activation':()=>source=source.replace('activate P2\n','').replace('deactivate P2\n',''),
  'source-frame':()=>source=source.replace('loop OrderService is active','opt OtherService is active'),
  'source-note':()=>source+='Note over P0,P1: external note\n',
  'source-message-break':()=>source=source.replace(': inspect\n',': inspect<br/>again\n'),
  'wrong-message-id':()=>self.setAttribute('data-id','i999'),
  'wrong-frame-id':()=>frame.setAttribute('data-id','i999'),
  'wrong-curve-owner':()=>self.setAttribute('d',self.getAttribute('d').replace(/107\.16535433070865/gu,'120.16535433070865')),
  'unknown-curve':()=>self.setAttribute('d',self.getAttribute('d')+' L 0 0'),
  'unknown-shape':()=>{const e=document.createElementNS(svg.namespaceURI,'circle');e.setAttribute('cx','10');e.setAttribute('cy','10');e.setAttribute('r','2');svg.append(e)},
  'unknown-actor-outline':()=>{const rect=actor.cloneNode(true);rect.setAttribute('class','unrecognized-actor-outline');rect.setAttribute('fill','none');rect.setAttribute('stroke','red');actor.parentElement.append(rect)},
  'transformed-container':()=>{const group=actor.parentElement,link=document.createElementNS(svg.namespaceURI,'a');link.setAttribute('transform','translate(20,0)');group.replaceWith(link);link.append(group)},
  'transformed-root':()=>svg.setAttribute('transform','translate(20,0)'),
  'unknown-marker':()=>self.setAttribute('marker-end','url(#unknown-marker)'),
  'translated-shape':()=>first.setAttribute('transform','translate(0,1)'),
  'nonfinite-width':()=>width=NaN,
  'oversized-source':()=>{source+='%%'+'.'.repeat(8192);first.getBBox=()=>{trips++;throw Error('oversized source reached measurement')}},
  'measurement-failure':()=>{first.getBBox=()=>{trips++;throw Error('controlled early measurement failure')}},
  'late-write-rollback':()=>{const native=actor.setAttribute.bind(actor);actor.setAttribute=(name,value)=>{native(name,value);if(name==='x'){trips++;throw Error('controlled actor column write failure')}}},
  'late-mark-rollback':()=>{const native=svg.setAttribute.bind(svg);svg.setAttribute=(name,value)=>{native(name,value);if(name==='data-zg-sequence-columns'){trips++;throw Error('controlled column mark failure')}}},
  'late-existing-mark-rollback':()=>{svg.setAttribute('data-zg-sequence-columns','caption-lanes');const native=svg.setAttribute.bind(svg);svg.setAttribute=(name,value)=>{native(name,value);if(name==='data-zg-sequence-columns'){trips++;throw Error('controlled existing column mark failure')}}},
 };
 if(mutations[alteration])mutations[alteration]();
 const before=svg.outerHTML,beforeGeometry=observe();
 const applied=SequenceMessageColumnsProbe.redistribute(svg,source,width);
 const after=svg.outerHTML,afterGeometry=observe();
 let idempotent=null;
 if(applied){const once=svg.outerHTML;idempotent=!SequenceMessageColumnsProbe.redistribute(svg,source,width)&&svg.outerHTML===once}
 return{applied,trips,source,originalSource,alteration,unchanged:before===after,idempotent,before,after,beforeGeometry,afterGeometry};
}'''

PRODUCT_RENDER = MEASURE.replace(
    "({source,paper,fit='auto'})", "({source,paper,fit='auto',paddingPt=null})"
).replace(
    "paperFit:fit,", "paperFit:fit,...(paddingPt===null?{}:{appearance:{paddingPt}}),"
)
PRODUCT_OBSERVE = "() => {const svg=document.querySelector('svg');" + OBSERVE + " return observe();}"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def contact_labels(observation):
    """Use platform-observed text and actual vertical stroke/activation boxes."""
    def bounds(shape):
        box, style, matrix = shape["box"], shape["style"], shape["matrix"]
        stroke = 0 if style["stroke"] == "none" else float(style["strokeWidth"].removesuffix("px")) * matrix["a"] / 2
        return (box["x"] - stroke, box["y"] - stroke,
                box["x"] + box["width"] + stroke,
                box["y"] + box["height"] + stroke)
    obstacles = [bounds(shape) for shape in observation["shapes"]
                 if "actor-line" in shape["attributes"].get("class", "").split()
                 or shape["attributes"].get("class", "").startswith("activation")]
    contacts = []
    for shape in observation["shapes"]:
        if shape["attributes"].get("class") != "messageText":
            continue
        left, top, right, bottom = bounds(shape)
        if any(left < r and right > l and top < b and bottom > t
               for l, t, r, b in obstacles):
            contacts.append(shape["text"])
    return contacts


def verify_direct(row, label):
    before, after = row["beforeGeometry"], row["afterGeometry"]
    left, old_nodes = validate_height_observation(before, row["before"], label + " before")
    right, new_nodes = validate_height_observation(after, row["after"], label + " after")
    if not row["applied"]:
        assert row["unchanged"] and row["before"] == row["after"], (label, "non-atomic refusal")
        return {"applied": False}
    assert row["idempotent"], (label, "non-idempotent redistribution")
    assert before["markers"] == after["markers"], (label, "marker paint changed")
    assert len(old_nodes) == len(new_nodes), (label, "shape count changed")
    assert not contact_labels(after), (label, "remaining contacts", contact_labels(after))
    assert len(contact_labels(before)) > 0
    previous_view = list(map(float, before["viewBox"].split()))
    current_view = list(map(float, after["viewBox"].split()))
    assert max(abs(a - b) for a, b in zip(previous_view, current_view)) < .0002
    for index, (old, new) in enumerate(zip(before["shapes"], after["shapes"])):
        attrs, tag = old["attributes"], old["tag"]
        assert old["text"] == new["text"] and old["style"] == new["style"], (label, "text or appearance changed", index)
        assert old["matrix"] == new["matrix"], (label, "transform changed", index)
        assert abs(old["box"]["y"] - new["box"]["y"]) < .04
        assert abs(old["box"]["height"] - new["box"]["height"]) < .04
        if tag in ("text", "rect", "path", "polygon"):
            assert abs(old["box"]["width"] - new["box"]["width"]) < .04, (label, "rigid shape stretched", index)
        allowed = {"x1", "x2"} if tag == "line" else {"d"} if tag == "path" else {"points"} if tag == "polygon" else {"x"}
        assert {k: v for k, v in attrs.items() if k not in allowed} == {
            k: v for k, v in new["attributes"].items() if k not in allowed
        }, (label, "unrelated attribute changed", index)
        if tag == "path":
            numbers = lambda value: list(map(float, re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", value, re.I)))
            old_path, new_path = numbers(attrs["d"]), numbers(new["attributes"]["d"])
            assert len(old_path) == len(new_path) == 8
            assert old_path[1::2] == new_path[1::2], (label, "self path time changed")
            dx = new_path[0] - old_path[0]
            assert max(abs(b - a - dx) for a, b in zip(old_path[::2], new_path[::2])) < .0002, (label, "self path deformed")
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
    assert canonical_svg_signature(ET.tostring(left).decode()) == canonical_svg_signature(ET.tostring(right).decode()), (label, "unexpected DOM change")
    compare_sequence_semantics(row["before"], row["after"], label)
    return {"applied": True, "beforeContacts": contact_labels(before), "afterContacts": [],
            "shapes": len(old_nodes), "outerWidthPreserved": True, "timeCoordinatesPreserved": True}


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    probe = args.output / "columns-probe.js"
    subprocess.run([args.bun, "build", str(ROOT / "tests/browser_sequence_message_columns.ts"),
                    "--target=browser", "--format=iife", "--outfile=" + str(probe)],
                   check=True, capture_output=True)
    sources = {name: (ROOT / relative).read_text() for name, relative in SOURCES.items()}
    originals, controls, product, errors = {}, {}, {}, []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for name, source in sources.items():
                    settings = [("auto", None), ("fixed", None), ("auto", 8)] if name == "active-short" else [("auto", None)]
                    for paper in ("A4", "A5"):
                        for fit, padding in settings:
                            key = f"{name}-{paper}-{fit}-{padding}"
                            result = page.evaluate(PRODUCT_RENDER, dict(source=source, paper=paper, fit=fit, paddingPt=padding))
                            assert result["sourcePreserved"]
                            svg = result.pop("svg")
                            observation = page.evaluate(PRODUCT_OBSERVE)
                            contacts = contact_labels(observation)
                            path = args.output / "svg" / f"{key}-{phase}-{args.browser}.svg"
                            path.write_text(svg)
                            result.update(svgFile=path.relative_to(args.output).as_posix(), sha256=digest(path), contactLabels=contacts)
                            pair = product.setdefault(key, {})
                            pair[phase] = result
                            if phase == "before" and paper == "A5" and fit == "auto" and padding is None:
                                originals[name] = {"source": source, "svg": svg}
                            if phase == "after":
                                previous = pair["before"]
                                prior_svg = (args.output / previous["svgFile"]).read_text()
                                compare_sequence_semantics(prior_svg, svg, key)
                                assert result["native"]["smallestTextPt"] >= previous["native"]["smallestTextPt"] - .01, (key, "font reduced")
                                assert result["dimensions"]["widthPt"] <= previous["dimensions"]["widthPt"] + .04, (key, "drawing grew")
                                if fit == "fixed" or padding is not None or name.startswith("tight-"):
                                    assert canonical_svg_signature(prior_svg) == canonical_svg_signature(svg), (key, "protected output changed")
                                elif paper == "A5":
                                    assert contacts == [], (key, "remaining contact", contacts)
                                if fit == "auto" and padding is None and paper == "A5" and name in ("active-short", "parallel-branches", "self-message"):
                                    page.locator("svg").screenshot(path=args.output / f"{name}-{args.browser}.png")
        page = ctx.new_page()
        page.set_content("<!doctype html><html lang=ja><body></body></html>")
        page.add_script_tag(path=str(probe))
        requests = [(name, name) for name in ("active-short", "parallel-branches", "tight-self", "tight-message")]
        requests.extend((name, "active-short") for name in REFUSALS)
        for name, source_id in requests:
            item = originals[source_id]
            row = page.evaluate(DIRECT, dict(input=item["svg"], originalSource=item["source"], alteration=name))
            expected = name in ("active-short", "parallel-branches")
            assert row["applied"] is expected, (name, "unexpected admission", row["applied"])
            assert row["trips"] == int(name in FAULTS), (name, "fault not exercised once", row["trips"])
            row["independentGeometry"] = verify_direct(row, name)
            for phase in ("before", "after"):
                path = args.output / "svg" / f"control-{name}-{phase}-{args.browser}.svg"
                path.write_text(row.pop(phase))
                row[phase] = {"svgFile": path.relative_to(args.output).as_posix(), "sha256": digest(path)}
            controls[name] = row
        page.close()
        assert not errors and not network, (errors, network)
    receipt = {
        "kind": "sequence-message-column-controls", "environment": environment,
        "baselineCoreSHA256": digest(args.previous_dist / "zugumi.js"),
        "coreSHA256": digest(args.dist / "zugumi.js"),
        "probeSHA256": digest(probe), "generatorSHA256": digest(Path(__file__)),
        "sourceSHA256": {name: digest(ROOT / name) for name in (
            "src/native-sequence-caption-columns.ts", "src/native-sequence-self-clearance.ts",
            "src/native-sequence-message-clearance.ts", "src/standard-diagram.ts",
        )},
        "manuscripts": {name: {"path": relative, "sha256": digest(ROOT / relative)} for name, relative in SOURCES.items()},
        "controls": controls, "product": product, "pageErrors": errors,
        "externalRequests": network, "passed": True,
    }
    write_json(args.output / f"message-columns-{args.browser}.json", receipt)
    print(args.browser, "message columns:", len(controls), "direct controls,", len(product), "product conditions passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bun", default="bun")
    run(parser.parse_args())
