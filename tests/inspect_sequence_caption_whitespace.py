"""Verify recovered-caption whitespace using real offline product drawings.

The baseline supplies untrimmed SVGs. A separately built adapter probe exercises
the opt-in pass, including rejection and post-write rollback. Platform geometry
and saved DOM comparisons verify rigid shapes, source semantics and authored
line spacing without importing the production planner into the assertions.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE
from inspect_sequence_height_controls import PROBE as HEIGHT_PROBE
from verify_rc27 import validate_authored_caption_blocks
from verify_rc24 import (
    canonical_svg_signature,
    compare_sequence_semantics,
    validate_height_observation,
    validate_height_plan,
)


PROBE = HEIGHT_PROBE.replace(
    "({input,originalSource,alteration})",
    "({input,originalSource,alteration,trim=true})",
).replace(
    "ZugumiSequenceHeightProbe.compact(svg,source,paper)",
    "ZugumiSequenceHeightProbe.compact(svg,source,paper,{trimExcessiveCaptionSpace:trim})",
)

PRODUCT_RENDER = MEASURE.replace(
    "({source,paper,fit='auto'})",
    "({source,paper,fit='auto',paddingPt=null})",
).replace(
    "paperFit:fit,", "paperFit:fit,...(paddingPt===null?{}:{appearance:{paddingPt}}),"
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_geometry(row, label):
    before, after = row["beforeGeometry"], row["afterGeometry"]
    left, old_nodes = validate_height_observation(
        before, row["before"], label + " before", numeric=row["applied"]
    )
    right, new_nodes = validate_height_observation(
        after, row["after"], label + " after", numeric=row["applied"]
    )
    if not row["applied"]:
        assert row["before"] == row["after"], (label, "non-atomic refusal")
        return {"applied": False}
    plan = row["plan"]
    mapping = validate_height_plan(
        plan,
        [float(value) for value in left.get("viewBox").split()],
        [float(value) for value in right.get("viewBox").split()],
        label,
    )
    assert row["idempotent"], (label, "second application changes output")
    assert before["markers"] == after["markers"], (label, "marker paint changed")
    assert len(old_nodes) == len(new_nodes)
    authored = validate_authored_caption_blocks(
        row["source"], row["before"], before, after, label
    )
    rigid, spans = 0, 0
    for index, (old, new) in enumerate(zip(before["shapes"], after["shapes"])):
        attrs, tag = old["attributes"], old["tag"]
        cls, box = attrs.get("class", ""), old["box"]
        vertical = tag == "line" and attrs.get("x1") == attrs.get("x2") and (
            "actor-line" in cls.split() or cls == "loopLine"
        )
        span = tag == "rect" and (
            cls.startswith("activation") or attrs.get("data-zg-role") == "paper"
        )
        stretch = vertical or span
        spans += int(stretch)
        rigid += int(not stretch)
        assert old["text"] == new["text"] and old["style"] == new["style"]
        assert max(abs(old["matrix"][k] - new["matrix"][k]) for k in "abcde") < .0002
        expected = {
            "x": box["x"], "width": box["width"], "y": mapping(box["y"]),
            "height": mapping(box["y"] + box["height"]) - mapping(box["y"])
            if stretch else box["height"],
        }
        if index in authored["blankOffsets"] and not box["width"] and not box["height"]:
            expected["y"] = box["y"] + authored["blankOffsets"][index]
        assert max(abs(new["box"][key] - expected[key]) for key in expected) < .05, (
            label, "shape changed beyond the common Y map", index,
        )
        allowed = {"y1", "y2"} if vertical else {"y", "height"} if span else {"transform"}
        assert {k: v for k, v in attrs.items() if k not in allowed} == {
            k: v for k, v in new["attributes"].items() if k not in allowed
        }, (label, "unrelated attributes changed", index)
        for key in allowed:
            old_nodes[index].attrib.pop(key, None)
            new_nodes[index].attrib.pop(key, None)
        # Every non-stretchable paint box remains outside each removed strip.
        # Marker definitions and self-curve tangents are unchanged above.
        if not stretch and attrs.get("data-zg-sequence-blank") != "normalized":
            for cut in plan["cuts"]:
                assert cut["end"] <= box["y"] + .0002 or cut["start"] >= box["y"] + box["height"] - .0002
    for key in ("viewBox", "data-zg-sequence-height"):
        left.attrib.pop(key, None)
        right.attrib.pop(key, None)
    import xml.etree.ElementTree as ET
    assert canonical_svg_signature(ET.tostring(left).decode()) == canonical_svg_signature(ET.tostring(right).decode())
    compare_sequence_semantics(row["before"], row["after"], label)
    return {
        "applied": True, "rigidShapes": rigid, "verticalSpans": spans,
        "removedHeight": plan["beforeHeight"] - plan["afterHeight"],
        "cuts": len(plan["cuts"]), "authoredCaptionBlocks": authored["count"],
        "authoredBlankRows": len(authored["blankOffsets"]),
    }


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    probe = args.output / "height-probe.js"
    subprocess.run([
        args.bun, "build", str(ROOT / "tests/browser_sequence_height.ts"),
        "--target=browser", "--format=iife", "--outfile=" + str(probe),
    ], check=True, capture_output=True)
    active = (ROOT / "fixtures/sequence-self-cases/seq-self-active-short.mmd").read_text()
    sources = {
        "active-short": active,
        "authored-blank": active.replace("loop OrderService is active", "loop OrderService<br/><br/>is active"),
        "normal-gap": "sequenceDiagram\nparticipant A as Request\nparticipant B as Service\nA->>B: check\nopt ready\nB-->>A: result\nend\n",
    }
    originals, cases, errors = {}, {}, []
    with browser_session(engine=args.browser) as (ctx, environment, network):
        with clean_consumer(ctx, dist=args.previous_dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: errors.append(str(error)))
            for name, source in sources.items():
                sdk = page.evaluate(MEASURE, dict(source=source, paper="A5", fit="auto"))
                assert sdk["sourcePreserved"]
                originals[name] = {"source": source, "svg": sdk.pop("svg"), "sdk": sdk}
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content("<!doctype html><html lang=ja><body></body></html>")
        page.add_script_tag(path=str(probe))
        requests = [(name, name, True) for name in sources]
        requests += [(name, "active-short", True) for name in (
            "unknown-shape", "unresolved-marker", "source-endpoint", "author-break",
            "measurement-failure", "late-write-rollback", "late-mark-rollback",
        )]
        requests += [("fit-only-default", "active-short", False)]
        for name, source_id, trim in requests:
            item = originals[source_id]
            row = page.evaluate(PROBE, dict(
                input=item["svg"], originalSource=item["source"], alteration=name, trim=trim,
            ))
            expected = name == "active-short"
            assert row["applied"] is expected, (name, row["applied"], expected)
            fault = name in ("measurement-failure", "late-write-rollback", "late-mark-rollback")
            assert row["trips"] == int(fault), (name, row["trips"])
            row["independentGeometry"] = verify_geometry(row, name)
            for phase in ("before", "after"):
                path = args.output / "svg" / f"{name}-{phase}-{args.browser}.svg"
                path.write_text(row.pop(phase))
                row[phase] = {"svgFile": path.relative_to(args.output).as_posix(), "sha256": digest(path)}
            cases[name] = row
        page.close()
        product = {}
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for name, source in sources.items():
                    settings = [("auto", None), ("fixed", None), ("auto", 8)] if name == "active-short" else [("auto", None)]
                    for paper in ("A4", "A5"):
                        for fit, padding in settings:
                            key = f"{name}-{paper}-{fit}-{padding}"
                            row = page.evaluate(PRODUCT_RENDER, dict(
                                source=source, paper=paper, fit=fit, paddingPt=padding,
                            ))
                            assert row["sourcePreserved"]
                            pair = product.setdefault(key, {})
                            raw = row.pop("svg")
                            path = args.output / "svg" / f"product-{key}-{phase}-{args.browser}.svg"
                            path.write_text(raw)
                            row.update(svgFile=path.relative_to(args.output).as_posix(), sha256=digest(path))
                            pair[phase] = row
                            if phase == "after":
                                old = pair["before"]
                                previous = (args.output / old["svgFile"]).read_text()
                                compare_sequence_semantics(previous, raw, key)
                                assert row["native"]["smallestTextPt"] >= old["native"]["smallestTextPt"] - .01, (
                                    key, "minimum font reduced", old["native"]["smallestTextPt"], row["native"]["smallestTextPt"],
                                )
                                if fit == "fixed" or padding is not None or name == "normal-gap":
                                    assert canonical_svg_signature(previous) == canonical_svg_signature(raw), (key, "protected output changed")
                                if key == "active-short-A5-auto-None":
                                    assert row["fits"] and not row["diagnostics"]
                                    assert old["dimensions"]["heightPt"] - row["dimensions"]["heightPt"] > 25, (key, "excessive gap remains")
        assert not errors and not network, (errors, network)
    record = {
        "kind": "sequence-caption-whitespace-controls", "environment": environment,
        "baselineCoreSHA256": digest(args.previous_dist / "zugumi.js"),
        "coreSHA256": digest(args.dist / "zugumi.js"),
        "probeSHA256": digest(probe), "sourceSHA256": digest(ROOT / "src/native-sequence-height.ts"),
        "generatorSHA256": digest(Path(__file__)), "cases": cases, "product": product,
        "pageErrors": errors, "externalRequests": network, "passed": True,
    }
    write_json(args.output / f"caption-whitespace-{args.browser}.json", record)
    print(args.browser, len(cases), "caption whitespace controls and", len(product), "product comparisons passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bun", default="bun")
    run(parser.parse_args())
