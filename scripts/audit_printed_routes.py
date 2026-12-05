"""Compare two print bundles on the same 480 manuscripts, reading the exported SVG."""

import argparse
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_auto_corpus import inspect
from check_crossing_changes import intersect
from coverage_geometry import NS, POINT, indexed, markers_of, number, require

LINK = re.compile(r"^N\d+ ([-.<>ox=]+)(?:\|[^|]+\|)? N\d+$")


def printed_text(element):
    return "".join(span.text or "" for span in element.iter(NS + "tspan"))


def printed_metrics(case, data, rule_width):
    svg = ET.fromstring(data["svg"])
    nodes = indexed(svg.findall(f".//{NS}g[@data-node]"), "data-node")
    edges = indexed(svg.findall(f".//{NS}g[@data-edge]"), "data-edge")
    captions = indexed(svg.findall(f".//{NS}g[@data-edge-label]"), "data-edge-label")
    markers = indexed(svg.iter(NS + "marker"), "id")
    ops = [
        m[1] for line in case.source.splitlines() if (m := LINK.fullmatch(line.strip()))
    ]
    require(len(edges) == len(case.edges) == len(ops), "SVGの接続数")
    require(
        {k: printed_text(v) for k, v in nodes.items()} == case.labels, "SVGの工程名"
    )
    require(len(captions) == sum(bool(e[4]) for e in case.edges), "SVGの条件文数")
    corners = []
    marked = Counter()
    caption_count = 0
    for (eid, g), (a, b, start, end, label), op in zip(
        edges.items(), case.edges, ops, strict=True
    ):
        path = g.find(f"{NS}path")
        require(path is not None, f"SVGに線がない {eid}")
        expected_width = rule_width * (2 if op == "==>" else 1)
        require(
            abs(number(path, "stroke-width") - expected_width) <= 0.001, f"線幅 {eid}"
        )
        dashed = path.get("stroke-dasharray", "none") != "none"
        require(dashed == (op == "-.->"), f"破線 {eid}")
        require((a, b) == (g.get("data-start"), g.get("data-end")), f"接続端 {eid}")
        require(markers_of(path, markers) == (start, end), f"端記号 {eid}")
        require(
            printed_text(captions[eid]) == label if label else eid not in captions,
            f"条件文 {eid}",
        )
        caption_count += bool(label)
        marked.update([start, end])
        ps = [tuple(map(float, v)) for v in POINT.findall(path.attrib["d"])]
        # The generator draws independent polylines. A node port is not an
        # elbow. Collinear SVG vertices have no printed corner and are omitted.
        for prev, p, nxt in zip(ps, ps[1:], ps[2:]):
            directions = frozenset(
                (
                    int(math.copysign(1, q[0] - p[0])) if q[0] != p[0] else 0,
                    int(math.copysign(1, q[1] - p[1])) if q[1] != p[1] else 0,
                )
                for q in (prev, nxt)
            )
            if (
                sum(u[0] != 0 for u in directions) == 1
                and sum(u[1] != 0 for u in directions) == 1
            ):
                corners.append((eid, p, expected_width / 2, directions))
    contacts = []
    for (eid, p, r, incoming), (fid, q, s, outgoing) in combinations(corners, 2):
        if eid == fid or incoming & outgoing:
            continue
        distance = math.dist(p, q)
        if distance < r + s:
            contacts.append(
                {
                    "edges": [eid, fid],
                    "points": [p, q],
                    "centerDistancePx": round(distance, 3),
                }
            )
    del marked["none"]
    w, h = number(svg, "width") * 25.4 / 72, number(svg, "height") * 25.4 / 72
    expected_fit = (
        w <= (118 if case.paper == "A5" else 180) + 0.01
        and h <= (180 if case.paper == "A5" else 267) + 0.01
    )
    require(
        expected_fit == data["fits"] and data["totalScale"] == 1, "SVGの実寸と収容判定"
    )
    printed_crossings = len(intersect(data["svg"]))
    require(printed_crossings == data["crossings"], "SVGと配置情報の直交回数が異なる")
    return {
        "fits": data["fits"],
        "widthMm": round(w, 3),
        "heightMm": round(h, 3),
        "bends": data["bends"],
        "crossings": printed_crossings,
        "elbowContacts": contacts,
        "nodes": len(nodes),
        "edges": len(edges),
        "captions": caption_count,
        "markers": dict(marked),
    }


def inspect_revision(args, name, dist):
    # Derive the expected rule width from the configured theme.
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, _, _),
        clean_consumer(
            ctx, dist=dist, with_mermaid=False, with_beautiful=False
        ) as page,
    ):
        rules = page.evaluate(
            """()=>Object.fromEntries(Object.entries(Zugumi.builtinThemes).map(([k,v])=>[k,Zugumi.resolveTheme(v).value.sizes.rulePt*96/72]))"""
        )
    rows = {}

    def audit(case, data):
        if not data["ok"]:
            raise ValueError(f"{case.key} 描画不能")
        try:
            rows[case.key] = printed_metrics(case, data, rules[case.theme])
            if args.proofs and case.key == "nested-exit-TB-03":
                args.proofs.mkdir(parents=True, exist_ok=True)
                (args.proofs / f"{case.key}-{name}.svg").write_text(data["svg"])
        except (AssertionError, ValueError, KeyError) as exc:
            raise ValueError(f"{case.key}: {exc}") from exc

    results = inspect(args.browser, dist, inspect_output=audit)
    require(not results["findings"], f"経路検査 {results['findings']}")
    sums = results["totals"]
    sums["elbowContacts"] = sum(len(r["elbowContacts"]) for r in rows.values())
    for k in ("nodes", "edges", "captions", "bends"):
        sums[k] = sum(r[k] for r in rows.values())
    markers = Counter()
    for row in rows.values():
        markers.update(row["markers"])
    require(sum(markers.values()) == sums["checkedTerminals"], "矢頭の照合数")
    results["markerTypes"] = markers
    return results, rows


def compare(args):
    before, old = inspect_revision(args, "before", args.previous_dist)
    after, new = inspect_revision(args, "after", args.dist)
    require(
        before["sourceSHA256"] == after["sourceSHA256"] and old.keys() == new.keys(),
        "異なる原稿",
    )
    after["previous"] = {
        "version": before["version"],
        "coreSHA256": before["coreSHA256"],
        "totals": before["totals"],
    }
    after["rows"] = [{"id": k, "before": old[k], "after": new[k]} for k in old]
    write_json(args.output, after)
    print(after["previous"]["totals"], after["totals"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", required=True, choices=["chromium", "webkit"])
    p.add_argument("--previous-dist", type=Path, required=True)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--proofs", type=Path, help="角の接触を比較する原寸SVGの保存先")
    compare(p.parse_args())
