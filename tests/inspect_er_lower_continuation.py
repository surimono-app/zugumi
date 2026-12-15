"""Compare an experimental lower continuation against the pinned upper-only build.

This explicit smoke test is separate from the historical RC41 collector.
It requires saved output and strict proof mode, not an adapter return flag.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_staggered_continuation_cases import LOWER, POLICY as UPPER_POLICY, conditions
from er_staggered_continuation_receipts import (
    MARK, _expected_route_owners, _phase, _points, _rectangle, classes,
    records_equal, same_geometry, tag, validate_continuation_gutters,
    validate_continuation_paint, validate_continuation_paint_identity,
    validate_continuation_retained,
)
from inspect_er_staggered_branch import MEASURE
from inspect_er_staggered_continuation import observe

POLICY = "staggered-lower-continuation"
BASELINE_COMMIT = "d1146840307fc15fc9a0517035aaefc9636d53ea"
BASELINE = {
    "zugumi.js": "7d5a22711767fd60f32c375105f08d5602c9dbb52e779eccca97df5b1e7400c2",
    "index.js": "82a3c588871013c1e2f021d97137d24b63e8b10717adb0021fcd8782bbed5ee5",
}
FIXTURE_SHA256 = "caa6cf5e1ea6c7481768c2cda1d8afcde22c67546770ebc4508782a4ebf19953"
PROOF = MEASURE.replace("mode:'view',allowOverflow:true", "mode:'proof'")
assert "mode:'proof'" in PROOF and "allowOverflow" not in PROOF


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(ok, reason):
    assert ok, reason


def saved_svg(output, row):
    path = output / row["svgFile"]
    assert digest(path) == row["svgSHA256"]
    return path.read_text()


def without_generated_ids(svg):
    """Normalize only instance+serial in the generated SVG IDs and URL uses."""
    root = ET.fromstring(svg)
    prefix = re.fullmatch(r"(zg-[a-z0-9]+-\d+)-0", root.get("id"))[1]
    ids = [e.get("id") for e in root.iter() if e.get("id") is not None]
    refs = re.findall(r'url\(#([^\)]+)\)', svg)
    assert len(ids) == len(set(ids)) and all(ref in ids for ref in refs)
    assert all(re.fullmatch(re.escape(prefix) + r"-\d+", i) for i in ids)
    normalized = re.sub(
        r'(?:(?<=\sid=")|(?<=url\(#))' + re.escape(prefix) + r'(?=-\d+["\)])',
        "zg-INSTANCE", svg,
    )
    assert prefix not in normalized
    return normalized


def validate_applied(root, original, row, pair):
    assert row["fits"] and row["continuationCount"] == 4
    assert row["native"]["erRankPolicy"] == POLICY and row["native"]["erStaggeredApplied"]
    assert row["native"]["sourceDirection"] == row["native"]["selectedDirection"] == "LR"
    assert row["actualSmallestTextPt"] >= pair["request"]["minFontSizePt"] - .01
    assert row["padding"]["complete"]
    for heading in ("minimumClearancePt", "minimumTitleClearancePt"):
        assert min(row["padding"][heading].values()) >= 1.98, heading
    assert row["branchRoutes"]["horizontalTangents"] and not row["branchRoutes"]["crossings"]
    assert not row["routes"]["crossingPairs"] and not row["routes"]["nodeTraversals"]
    assert not row["visibility"]["unknown"] and row["visibility"]["idsUnique"]
    assert row["visibility"]["labelsMapped"] and not row["visibility"]["captionConflicts"]
    assert row["visibility"]["markerInkTextContacts"] == row["visibility"]["opaqueOccludedInkSamples"] == 0
    validate_continuation_paint_identity(original, root, pair, require)
    validate_continuation_gutters(root, row, pair["request"], require)
    validate_continuation_paint(row, pair, require)
    geometry = row["staggeredGeometry"]
    assert same_geometry(geometry, row["reopenedStaggeredGeometry"])
    assert not geometry["tableContacts"] and not geometry["traversals"]
    preceding = {t["name"]: t["box"] for t in pair["control"]["tables"]}
    assert preceding["ARCHIVE"]["y"] + preceding["ARCHIVE"]["height"] < preceding["LEDGER"]["y"]

    # Reconstruct the authored owners and the delivered bands and route points
    # independently of the runtime planner and reconstructed browser geometry.
    elements = list(root.iter())
    parents = {c: p for p in elements for c in p}
    owners = _expected_route_owners(pair, require)
    assert set(owners.values()) == {("ACCOUNT", "ARCHIVE"), ("ACCOUNT", "LEDGER"), ("LEDGER", "REVIEW")}
    boxes = {}
    for node in (element for element in elements if "node" in classes(element)):
        assert node.get(MARK) == "lower" and node.get("data-zg-er-row-layout") == "stacked"
        title, = [c for c in node if {"label", "name"} <= classes(c)]
        outer, = [c for c in node if "outer-path" in classes(c)]
        first, second = [_rectangle(path, parents, require) for path in outer]
        assert same_geometry(first, second)
        boxes["".join(title.itertext())] = first
    order = ("ARCHIVE", "ACCOUNT", "LEDGER", "REVIEW")
    assert set(boxes) == set(order)
    assert all(boxes[a]["bottom"] < boxes[b]["top"] for a, b in zip(order, order[1:]))

    def center(name):
        return (boxes[name]["left"] + boxes[name]["right"]) / 2

    assert all(center("ACCOUNT") < center(k) < center("REVIEW") for k in ("ARCHIVE", "LEDGER"))
    observed = {p["id"]: p["points"] for p in geometry["paths"]}
    assert set(observed) == set(owners)
    starts = {}
    for path in (e for e in elements if tag(e) == "path" and "relationshipLine" in classes(e)):
        name = path.get("data-id")
        a, b = owners[name]
        points = _points(path, parents, require)
        assert same_geometry(points, observed[name]) and len(points) == 6
        assert points[1]["x"] > points[0]["x"] and points[5]["x"] > points[4]["x"]
        assert points[3]["x"] < points[2]["x"]
        for i, axis in enumerate("yxyxy"):
            assert abs(points[i][axis] - points[i+1][axis]) <= .0001
        assert boxes[a]["right"] - .02 <= points[0]["x"] <= boxes[a]["right"] + 24
        assert boxes[b]["left"] - 24 <= points[-1]["x"] <= boxes[b]["left"] + .02
        for point, owner in ((points[0], a), (points[-1], b)):
            assert boxes[owner]["top"] < point["y"] < boxes[owner]["bottom"]
        if a == "ACCOUNT":
            starts[b] = points[0]["y"]
        first, last = sorted((a, b), key=order.index)
        assert boxes[first]["bottom"] < points[2]["y"] < boxes[last]["top"]
    assert starts["ARCHIVE"] < starts["LEDGER"]
    assert {e["id"]: tuple(a["owner"] for a in e["owners"]) for e in geometry["endpointOwners"]} == owners
    assert all(o["secondDistance"] > o["distance"] + .5 for e in geometry["endpointOwners"] for o in e["owners"])
    identifier = next(t for t in row["tables"] if t["name"] == "ACCOUNT")["rows"][1]["cells"][1]
    assert identifier["lines"] == ["organizationidentifierwithoutanylegalwordboundary"]


def requests():
    base = dict(paper="A5", fit="auto", orientation="preserve", minFontSizePt=10, erRankPolicy=POLICY)
    rows = {
        "lower-A5-10": base,
        "lower-A4-10": {**base, "paper": "A4"},
        "lower-A5-9": {**base, "minFontSizePt": 9},
        "lower-A5-12": {**base, "minFontSizePt": 12},
        "upper-only": {**base, "erRankPolicy": UPPER_POLICY},
        "default": {key: value for key, value in base.items() if key != "erRankPolicy"},
    }
    for condition in conditions():
        if condition["id"] in {"fixed", "explicit-padding", "required-padding", "scale-075", "scale-125"}:
            rows[condition["id"]] = {
                **base, **{k: v for k, v in condition.items() if k not in (
                    "id", "sourceFile", "expectation", "erRankPolicy",
                )},
            }
    return rows


def run(args):
    assert digest(ROOT / LOWER) == FIXTURE_SHA256
    assert all(digest(args.baseline_dist / file) == checksum for file, checksum in BASELINE.items())
    candidate = {filename: digest(args.dist / filename) for filename in BASELINE}
    assert candidate["zugumi.js"] != BASELINE["zugumi.js"]
    source = (ROOT / LOWER).read_text()
    output = args.output.resolve()
    (output / "svg").mkdir(parents=True, exist_ok=False)
    pairs, errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (("control", args.baseline_dist), ("after", args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                for name, request in requests().items():
                    pair = pairs.setdefault(name, dict(
                        id=name, sourceFile=LOWER, source=source,
                        sourceSHA256=FIXTURE_SHA256, request=request,
                    ))
                    actual = {**request, "erRankPolicy": "separate"} if (
                        phase == "control" and request.get("erRankPolicy") == POLICY
                    ) else request
                    row = observe(page, context, output, pair, phase, source, actual, errors)
                    pair[phase] = row
                    svg = saved_svg(output, row)
                    root = ET.fromstring(svg)
                    assert row["sourcePreserved"] and not row["broken"]
                    _phase(root, row, {**pair, "request": actual}, require)

                    # True proof must reject overflow without leaking an SVG.
                    proof = page.evaluate(PROOF, dict(source=source, **actual))
                    proof_svg = proof.pop("svg", None)
                    row["proof"] = proof
                    expected_fit = name == "lower-A4-10" or (name == "lower-A5-10" and phase == "after")
                    assert proof["ok"] == expected_fit, (name, phase, proof["diagnostics"])
                    if expected_fit:
                        assert proof["fits"] and not proof["broken"] and proof["sourcePreserved"]
                        assert proof["text"] == row["text"] and proof["edges"] == row["edges"]
                        row["normalizedSVG"] = sha256(without_generated_ids(svg).encode()).hexdigest()
                        assert sha256(without_generated_ids(proof_svg).encode()).hexdigest() == row["normalizedSVG"]
                    else:
                        assert proof_svg is None
                        assert "paper.overflow" in {d["code"] for d in proof["diagnostics"]}, proof["diagnostics"]

                    if phase == "after":
                        control = pair["control"]
                        records_equal(control, row, require)
                        if name == "lower-A5-10":
                            assert not control["fits"] and not control["proof"]["ok"]
                            validate_applied(root, ET.fromstring(saved_svg(output, control)), row, pair)
                        else:
                            validate_continuation_retained(control, row, require)
                            assert control["proof"]["diagnostics"] == proof["diagnostics"]
                            if name == "lower-A4-10":
                                assert control["normalizedSVG"] == row["normalizedSVG"]

                    if name in ("lower-A4-10", "lower-A5-10"):
                        with context.new_page() as page_svg:
                            page_svg.on("pageerror", lambda error: errors.append(str(error)))
                            page_svg.goto((output / row["svgFile"]).as_uri())
                            page_svg.evaluate("document.fonts.ready")
                            png = output / f"{name}-{phase}.png"
                            page_svg.locator("svg").screenshot(path=str(png))
                            row.update(pngFile=png.name, pngSHA256=digest(png))
                    print(json.dumps(dict(case=name, phase=phase, fits=proof["ok"])), flush=True)
    assert not errors and not network, (errors, network)
    assert all(digest(args.dist / filename) == checksum for filename, checksum in candidate.items())
    assert all(digest(args.baseline_dist / filename) == checksum for filename, checksum in BASELINE.items())
    assert digest(ROOT / LOWER) == FIXTURE_SHA256
    write_json(output / "lower-continuation-smoke.json", {
        "kind": "experimental-lower-continuation-smoke", "passed": True,
        "completeReleaseAcceptance": False, "browser": environment,
        "baselineCommit": BASELINE_COMMIT, "baseline": BASELINE, "candidate": candidate,
        "sourceSHA256": FIXTURE_SHA256, "cases": pairs,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=["chromium", "webkit"])
    parser.add_argument("--baseline-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
