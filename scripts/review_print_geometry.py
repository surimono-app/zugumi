"""Compare the published print SVG, in physical units, against the annotated editorial flowchart."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json

RC3_ZIP_SHA256 = "84efa764fcdcd84a44b60750204db9d959468cc4158367e5fb7c7c805dd4026b"
RC4_ZIP_SHA256 = "915c925b60f886897ed4a4ec35653e394dcbb0d6505c71043d5c4aaaa9f016e4"
RC5_ZIP_SHA256 = "c0e1d813c09686d70e43182333122b863ad2fe15762a0115efad25de950ab2f1"
RC6_ZIP_SHA256 = "981ded72fb0b020a94f8955182d9808f6adeeb6584cd20301182da762e38647f"
EVIDENCE = ROOT / "evidence/rc4"
NS = "{http://www.w3.org/2000/svg}"
NUMBER = r"[-+]?(?:[0-9]*\.)?[0-9]+(?:[eE][-+]?[0-9]+)?"
EXPECTED = [
    ("invite", "collect"),
    ("collect", "subject"),
    ("subject", "coast"),
    ("subject", "woods"),
    ("archive", "excerpt"),
    ("coast", "outline"),
    ("woods", "outline"),
    ("excerpt", "outline"),
    ("outline", "layout"),
    ("layout", "proof"),
    ("proof", "cover"),
    ("cover", "bind"),
    ("bind", "deliver"),
    ("deliver", "record"),
]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def baseline_dist(archive, dest, expected_sha=RC3_ZIP_SHA256):
    if digest(archive) != expected_sha:
        raise ValueError("比較元の配布ZIPとハッシュが一致しません。")
    with ZipFile(archive) as z:
        for name in ("zugumi.js", "beautiful-1.1.3.js"):
            (dest / name).write_bytes(z.read("zugumi/dist/" + name))
        upstream = z.read("zugumi/comparison/vendor/mermaid-12.2.0.min.js")
        if upstream != (ROOT / "comparison/vendor/mermaid-12.2.0.min.js").read_bytes():
            raise ValueError("比較対象と現在のMermaidが異なります。")


def number(el, attr):
    return float(el.get(attr).removesuffix("px").removesuffix("pt"))


def stroke(el):
    return 0 if el.get("stroke", "none") == "none" else number(el, "stroke-width")


def box(el):
    return tuple(number(el, key) for key in ("x", "y", "width", "height"))


def route(path):
    data = path.get("d")
    pairs = re.findall(r"[ML]\s*(" + NUMBER + r")[ ,]+(" + NUMBER + ")", data)
    assert len(pairs) == len(re.findall(r"[ML]", data)) >= 2, data
    points = []
    for x, y in pairs:
        point = (float(x), float(y))
        if not points or point != points[-1]:
            points.append(point)
    lengths = []
    previous = None
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        assert dx == 0 or dy == 0, data
        direction = (
            int(math.copysign(1, dx)) if dx else 0,
            int(math.copysign(1, dy)) if dy else 0,
        )
        if direction == previous:
            lengths[-1] += abs(dx) + abs(dy)
        else:
            lengths.append(abs(dx) + abs(dy))
        previous = direction
    return points, lengths


def inspect(result):
    svg = ET.fromstring(result["svg"])
    vb = [float(v) for v in svg.get("viewBox").split()]
    after = result["placement"]["after"]
    pt_per_unit = after["widthPt"] / vb[2]
    mm_per_unit = pt_per_unit * 25.4 / 72
    assert abs(after["heightPt"] / vb[3] - pt_per_unit) < 0.0001
    mm = lambda v: round(v * mm_per_unit, 4)
    groups = {n.get("data-group"): n for n in svg.iter() if n.get("data-group")}
    nodes = {n.get("data-node"): n for n in svg.iter() if n.get("data-node")}
    edges = {n.get("data-edge"): n for n in svg.iter() if n.get("data-edge")}
    assert len(nodes) == 14 and set(groups) == {"gather", "publish"}
    labels = {
        e.get("data-edge-label"): "".join(e.find(NS + "text").itertext())
        for e in svg.iter()
        if e.get("data-edge-label")
    }
    assert set(labels.values()) == {"海辺", "林", "比較できる過去記事がある場合"}
    assert set(edges) == {f"L_{a}_{b}_0" for a, b in EXPECTED}
    frame_gap = {}
    groupbounds = {}
    header_ink = {}
    for gid, group in groups.items():
        boundary = group.find(f"{NS}rect[@data-zg-rule='group']")
        gx, gy, gw, gh = box(boundary)
        groupbounds[gid] = (gx, gy, gw, gh, stroke(boundary))
        band = next(e for e in group if e is not boundary and e.tag == NS + "rect")
        hx, hy, hw, hh = box(band)
        ink = (stroke(boundary) + stroke(band)) / 2
        frame_gap[gid] = dict(left=mm(hx - gx - ink), top=mm(hy - gy - ink))
        header_ink[gid] = [mm(v) for v in [hx, hy, hw, hh]]
    gather, publish = groupbounds["gather"], groupbounds["publish"]
    geometry = {}
    for a, b in EXPECTED:
        path = edges[f"L_{a}_{b}_0"].find(f"{NS}path[@data-zg-rule='edge']")
        points, lengths = route(path)
        assert "url(" in path.get("marker-end", "")
        dashed = path.get("stroke-dasharray", "none") != "none"
        assert dashed == ((a, b) == ("excerpt", "outline"))
        geometry[f"{a}-{b}"] = {
            "bends": len(lengths) - 1,
            "entryMm": mm(lengths[-1]),
            "shortestLegMm": mm(min(lengths)),
            "entryDirection": [round(points[-1][i] - points[-2][i], 3) for i in (0, 1)],
            "lateralOffsetMm": mm(abs(points[-1][0] - points[0][0])),
            "lengthMm": mm(sum(lengths)),
            "endX": points[-1][0],
        }
    incoming = [geometry[f"{n}-outline"]["endX"] for n in ("coast", "woods", "excerpt")]
    assert incoming == sorted(incoming) and len(set(incoming)) == 3
    outline = nodes["outline"].find(f"{NS}rect[@data-zg-rule='node']")
    left, _, width, _ = box(outline)
    chain = [geometry[f"{a}-{b}"]["entryMm"] for a, b in EXPECTED[-6:]]
    return {
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "groupCount": len(groups),
        "fits": result["fits"],
        "widthMm": round(after["widthPt"] * 25.4 / 72, 3),
        "heightMm": round(after["heightPt"] * 25.4 / 72, 3),
        "bodyHeightMm": round(result["paper"]["heightPt"] * 25.4 / 72, 3),
        "scale": result["placement"]["totalScale"],
        "headerClearanceMm": frame_gap,
        "headerBoxesMm": header_ink,
        "groupGapMm": mm(
            publish[1] - (gather[1] + gather[3]) - (gather[4] + publish[4]) / 2
        ),
        "mergeTipSymmetryErrorMm": mm(
            abs((incoming[0] + incoming[2]) / 2 - (left + width / 2))
        ),
        "mergeMiddleTipErrorMm": mm(abs(incoming[1] - (left + width / 2))),
        "chainGapsMm": chain,
        "totalBends": sum(e["bends"] for e in geometry.values()),
        "edges": geometry,
        "minimumEdgeLabelPt": min(
            s["effectivePt"]
            for s in result["placement"]["samples"]
            if s["kind"] == "edge"
        ),
        "minimumRulePt": min(
            s["effectivePt"]
            for s in result["placement"]["samples"]
            if s["kind"] == "rule"
        ),
    }


def check_geometry(cases):
    """Acceptance bounds in millimetres on the actual sized output of both releases."""
    for size in ("A4", "A5"):
        old, new = (cases[f"{version}-{size}"] for version in ("rc3", "rc4"))
        assert old["fits"] and new["fits"] and abs(new["scale"] - 1) < 0.0001, size
        assert 7.49 <= new["minimumEdgeLabelPt"] and new["minimumRulePt"] >= 0.60
        assert new["heightMm"] <= new["bodyHeightMm"] + 0.01
        assert new["widthMm"] <= {"A4": 180, "A5": 118}[size] + 0.01
        assert new["heightMm"] > old["heightMm"] and new["totalBends"] <= 4, size
        for edge in (
            "collect-subject",
            "subject-coast",
            "subject-woods",
            "woods-outline",
        ):
            measured = new["edges"][edge]
            assert measured["bends"] == 0 and measured["lateralOffsetMm"] <= 0.01, edge
            assert measured["entryDirection"][1] > 0 and measured["entryMm"] >= 3, edge
        for edge in ("coast-outline", "excerpt-outline"):
            assert new["edges"][edge]["bends"] == 2, edge
            assert new["edges"][edge]["entryDirection"][1] > 0, edge
        assert new["edges"]["excerpt-outline"]["entryMm"] >= max(
            4, 2 * old["edges"]["excerpt-outline"]["entryMm"]
        )
        assert max(new["mergeTipSymmetryErrorMm"], new["mergeMiddleTipErrorMm"]) <= 0.02
        assert new["groupGapMm"] >= old["groupGapMm"] + 2, size
        assert min(new["chainGapsMm"]) >= min(old["chainGapsMm"]) + 0.5
        assert max(new["chainGapsMm"]) - min(new["chainGapsMm"]) <= 0.02
        for group in ("gather", "publish"):
            for axis in ("left", "top"):
                gap = new["headerClearanceMm"][group][axis]
                assert gap >= max(0.8, old["headerClearanceMm"][group][axis] + 0.5)


def collect(engine, archive, directory=None):
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    cases = {}
    with (
        tempfile.TemporaryDirectory() as tmp,
        browser_session(engine=engine, strict=True) as (ctx, environment, network),
    ):
        base = Path(tmp)
        baseline_dist(archive, base)
        for version, dist in [("rc3", base), ("rc4", ROOT / "dist")]:
            with clean_consumer(ctx, dist=dist) as page:
                for size in ("A4", "A5"):
                    r = render(page, theme=theme, paper=size, mode="proof")
                    assert r["ok"] and r["fits"], (version, size, r.get("diagnostics"))
                    assert r["source"] == FIELD
                    cases[f"{version}-{size}"] = inspect(r)
                    if directory:
                        directory.mkdir(parents=True, exist_ok=True)
                        (directory / f"{version}-{size}.svg").write_text(r["svg"])
        if network:
            raise ValueError(network)
    check_geometry(cases)
    return {
        "browser": engine,
        "environment": environment,
        "sourceSHA256": sha256(FIELD.encode()).hexdigest(),
        "rc3ArchiveSHA256": RC3_ZIP_SHA256,
        "coreSHA256": digest(ROOT / "dist/zugumi.js"),
        "cases": cases,
        "externalRequests": network,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    p.add_argument("--svg-directory", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    out = a.report or EVIDENCE / f"review-{a.browser}.json"
    write_json(out, collect(a.browser, a.previous, a.svg_directory))
