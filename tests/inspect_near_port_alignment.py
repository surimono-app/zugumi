"""Compare final SDK flowchart SVGs with the RC28 MIT distribution.

The observer parses the saved path commands independently of the route planner.
It checks semantic endpoints, labels, arrowheads, page fit and physical text
size. Fixed-layout output is an exact geometry control. A change in the pure
planner alone does not count as an improvement in this full-SDK comparison.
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
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from inspect_fold_styles import signature, standalone_matches
from inspect_native_refinements import EXTRA
from verify_rc24 import canonical_svg_signature

SOURCE = ROOT / "fixtures/rc29-flowchart-cases/near-coincident-branches.mmd"
PARALLEL_SOURCE = ROOT / "fixtures/system-design/pr-alias-contract.mmd"
NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def observe_svg(svg):
    root = ET.fromstring(svg)
    edges, lines = {}, []
    bends = crossings = contacts = overlaps = 0
    for group in root.iter():
        if "data-edge" not in group.attrib or "data-start" not in group.attrib:
            continue
        path = next(node for node in group.iter() if node.get("data-zg-rule") == "edge")
        text = path.attrib["d"]
        assert not re.search(r"[AaCcHhQqSsTtVvZz]", text), text
        coords = list(map(float, NUMBER.findall(text)))
        assert len(coords) >= 4 and len(coords) % 2 == 0
        points = list(zip(coords[::2], coords[1::2]))
        bends += len(points) - 2
        key = (group.attrib["data-start"], group.attrib["data-end"])
        assert key not in edges
        edges[key] = {"points": points, "markerStart": bool(path.get("marker-start")),
                      "markerEnd": bool(path.get("marker-end"))}
        for a, b in zip(points, points[1:]):
            horizontal = abs(a[1] - b[1]) < .001
            assert horizontal or abs(a[0] - b[0]) < .001, (key, a, b)
            for other, c, d, other_horizontal in lines:
                if other == key:
                    continue
                if horizontal == other_horizontal:
                    axis, normal = (0, 1) if horizontal else (1, 0)
                    if abs(a[normal] - c[normal]) < .001:
                        shared = min(max(a[axis], b[axis]), max(c[axis], d[axis])) - max(min(a[axis], b[axis]), min(c[axis], d[axis]))
                        overlaps += shared > .8
                    continue
                h, k, p, q = (a, b, c, d) if horizontal else (c, d, a, b)
                if min(h[0], k[0]) - .001 <= p[0] <= max(h[0], k[0]) + .001 and min(p[1], q[1]) - .001 <= h[1] <= max(p[1], q[1]) + .001:
                    if min(h[0], k[0]) + .001 < p[0] < max(h[0], k[0]) - .001 and min(p[1], q[1]) + .001 < h[1] < max(p[1], q[1]) - .001:
                        crossings += 1
                    else:
                        contacts += 1
            lines.append((key, a, b, horizontal))
    return {"bends": bends, "crossings": crossings, "contacts": contacts, "overlaps": overlaps,
            "edges": {f"{start}->{end}": value for (start, end), value in edges.items()}}


def theme(family, padding=4.5):
    return {"schemaVersion": 1, "id": "near-port-review", "version": "1.0.0",
            "fonts": {role: [family] for role in ("node", "edge", "group")},
            "sizes": {"nodePt": 9, "edgePt": 7.5, "groupPt": 9, "paddingPt": padding},
            "edgeFinish": "native"}


def gain(before, after):
    old, new = before["placement"]["after"], after["placement"]["after"]
    smaller = (new["widthPt"] <= old["widthPt"] + .04 and new["heightPt"] <= old["heightPt"] + .04
               and (new["widthPt"] < old["widthPt"] - .04 or new["heightPt"] < old["heightPt"] - .04))
    return after["observation"]["bends"] < before["observation"]["bends"] or smaller


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    source = SOURCE.read_text()
    rows, controls, errors = {}, {}, []
    parallel_source = PARALLEL_SOURCE.read_text()
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for direction in ("TB", "BT"):
                    manuscript = source.replace("flowchart TB", f"flowchart {direction}", 1)
                    for family in ("Liberation Mono", "Noto Sans CJK JP"):
                        for paper in ("A4", "A5"):
                            for mode in ("auto", "fixed"):
                                key = f"{direction}-{family.replace(' ', '-')}-{paper}-{mode}"
                                result = render(page, manuscript, theme=theme(family), paper=paper,
                                                paperFit=mode, paperFold="off", mode="proof",
                                                availableFonts=[family], allowFontFallback=False)
                                assert result["ok"], (key, phase, result)
                                assert result["source"] == manuscript
                                assert result["fits"] and not result["diagnostics"], (key, phase, result["diagnostics"])
                                assert set(result["fonts"].values()) == {family}
                                standalone_matches(result)
                                observation = observe_svg(result["svg"])
                                assert len(observation["edges"]) == 11
                                assert all(edge["markerEnd"] and not edge["markerStart"] for edge in observation["edges"].values())
                                labels = {node["id"]: "".join(node["label"]["lines"]) for node in result["layout"]["nodes"]}
                                assert labels == {f"n{i}": f"Step {i}" for i in range(9)}, (key, labels)
                                svg_path = args.output / "svg" / f"{key}-{phase}.svg"
                                svg_path.write_text(result["svg"])
                                row = {"signature": signature(result["layout"]), "layout": result["layout"],
                                       "observation": observation, "svgFile": svg_path.relative_to(args.output).as_posix(),
                                       "svgSHA256": digest(svg_path), "fonts": result["fonts"],
                                       "fits": result["fits"], "placement": result["placement"]}
                                rows.setdefault(key, {})[phase] = row
                                if phase == "after":
                                    previous = rows[key]["before"]
                                    assert row["signature"] == previous["signature"], (key, "semantics or typography changed")
                                    for metric in ("crossings", "contacts", "overlaps", "bends"):
                                        assert observation[metric] <= previous["observation"][metric], (key, metric)
                                    if mode == "fixed":
                                        old_svg = (args.output / previous["svgFile"]).read_text()
                                        assert canonical_svg_signature(old_svg) == canonical_svg_signature(result["svg"]), (key, "fixed drawing changed")
                                    if gain(previous, row):
                                        for version in ("before", "after"):
                                            svg = (args.output / rows[key][version]["svgFile"]).read_text()
                                            page.evaluate("svg => { document.body.innerHTML=svg; document.body.style.cssText='margin:24px;background:white'; }", svg)
                                            page.evaluate("document.fonts.ready")
                                            image = args.output / f"{key}-{version}.png"
                                            page.locator("svg").screenshot(path=image)
                                            rows[key][version]["screenshot"] = image.name
                for paper in ("A4", "A5"):
                    result = render(page, parallel_source, theme="sumikei", paper=paper,
                                    paperFit="auto", mode="view", allowFontFallback=True,
                                    allowOverflow=True)
                    assert result["ok"] and result["fits"] and result["source"] == parallel_source
                    assert len(result["layout"]["nodes"]) == 7 and len(result["layout"]["edges"]) == 8
                    standalone_matches(result)
                    page.evaluate("svg => { document.body.innerHTML=svg; }", result["svg"])
                    minimum = page.evaluate(EXTRA)["minPaintPt"]
                    assert minimum >= 9 - .01, (paper, phase, "parallel captions lost 9 pt text", minimum)
                    svg_path = args.output / "svg" / f"parallel-alias-{paper}-{phase}.svg"
                    svg_path.write_text(result["svg"])
                    row = {"signature": signature(result["layout"]), "minTextPt": minimum,
                           "svgFile": svg_path.relative_to(args.output).as_posix(),
                           "svgSHA256": digest(svg_path), "fits": result["fits"],
                           "placement": result["placement"], "diagnostics": result["diagnostics"]}
                    controls.setdefault(paper, {})[phase] = row
                    if phase == "after":
                        previous = controls[paper]["before"]
                        assert row["signature"] == previous["signature"], (paper, "parallel semantics or typography changed")
                        assert minimum >= previous["minTextPt"] - .01
                        assert canonical_svg_signature((args.output / previous["svgFile"]).read_text()) == canonical_svg_signature(result["svg"]), (paper, "parallel branch drawing changed")
    improvements = [key for key, row in rows.items() if gain(row["before"], row["after"])]
    font_file = Path(subprocess.check_output(["fc-match", "-f", "%{file}", "Liberation Mono"], text=True))
    record = {"kind": "rc29-near-port-alignment", "browser": args.browser,
              "baselineCoreSHA256": digest(args.previous_dist / "zugumi.js"),
              "coreSHA256": digest(args.dist / "zugumi.js"), "sourceSHA256": digest(SOURCE),
              "verifierSHA256": digest(Path(__file__)), "environment": environment,
              "additionalFonts": {"Liberation Mono": {"filename": font_file.name, "sha256": digest(font_file)}},
              "conditions": len(rows), "improvements": improvements, "records": rows,
              "parallelControls": controls, "parallelSourceSHA256": digest(PARALLEL_SOURCE),
              "parallelMeasurementSHA256": sha256(EXTRA.encode()).hexdigest(),
              "pageErrors": errors, "externalRequests": network,
              "passed": not errors and not network and bool(improvements)}
    write_json(args.output / f"near-port-{args.browser}.json", record)
    assert not errors and not network
    assert improvements, "No full-SDK routing or compactness improvement was observed; do not infer one from the unit test."
    print(json.dumps({"browser": args.browser, "conditions": len(rows), "improvements": improvements}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
