"""Check actual folded SVGs at the public API, including labels, endpoints and print dimensions."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations, pairwise
from pathlib import Path
from statistics import median
from time import perf_counter
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_crossing_changes import intersect
from coverage_geometry import (
    NS,
    child,
    crosses_box,
    goes_through,
    indexed,
    markers_of,
    number,
    overlap,
    shape_rect,
    touches_outline,
)
from review_print_geometry import route


def specimens():
    labels = ["取材", "原稿", "編集", "校正", "印刷", "配布"]
    arrows = ["-->", "-.->", "==>", "<-->", "o--o", "x--x", "---"]
    cases = {}
    for direction in ("TB", "BT", "LR", "RL"):
        for kind, count in (
            ("short", 3),
            ("chain", 18),
            ("marked", 22),
            ("fork", 18),
            ("two-forks", 17),
            ("frame", 17),
            ("nested", 17),
            ("cycle", 16),
            ("disconnected", 14),
            ("parallel", 16),
        ):
            nodes = {
                f"N{i}": f"{i + 1:02d} {labels[i % len(labels)]}" for i in range(count)
            }
            fork_starts = (
                {4, 10}
                if kind == "two-forks"
                else ({4} if kind in ("fork", "frame", "nested") else set())
            )
            lines = ["flowchart " + direction]
            if kind in ("frame", "nested"):
                lines.append('subgraph frame["編集部"]')
            if kind == "nested":
                lines.append('subgraph inner["校正"]')
            for i, (name, label) in enumerate(nodes.items()):
                l, r = ("{", "}") if i in fork_starts else ("[", "]")
                lines.append(f'  {name}{l}"{label}"{r}')
            if kind == "nested":
                lines.append("end")
            if kind in ("frame", "nested"):
                lines.append("end")
            edges = []

            def edge(a, b, op="-->", label=""):
                caption = f"|{label}|" if label else ""
                lines.append(f"  N{a} {op}{caption} N{b}")
                edges.append((f"N{a}", f"N{b}", op, label))

            for i in range(count - 1):
                if i in fork_starts:
                    edge(i, i + 1, "-->", "海辺")
                    edge(i, i + 2, "-.->", "林")
                elif i - 1 in fork_starts:
                    edge(i, i + 2)
                elif not (kind == "disconnected" and i == 5):
                    edge(
                        i,
                        i + 1,
                        arrows[i % len(arrows)] if kind == "marked" else "-->",
                        "校正" if kind == "marked" and i % 4 == 0 else "",
                    )
            if kind == "cycle":
                edge(count - 2, 2, "-.->", "再確認")
            if kind == "parallel":
                edge(5, 6, "-.->", "再確認")
            cases[f"{kind}-{direction}"] = (kind, "\n".join(lines), nodes, edges)
    return cases


def visible_text(element):
    return "".join(e.text or "" for e in element.iter(NS + "tspan"))


def inspect(result, expected, mode, paper):
    kind, source, nodes, edges = expected
    assert result["ok"] and result["source"] == source, result.get("diagnostics")
    svg = ET.fromstring(result["svg"])
    actual_nodes = indexed(svg.findall(f".//{NS}g[@data-node]"), "data-node")
    assert {k: visible_text(v) for k, v in actual_nodes.items()} == nodes
    shapes = {k: child(el, "data-zg-rule", "node") for k, el in actual_nodes.items()}
    captions = indexed(svg.findall(f".//{NS}g[@data-edge-label]"), "data-edge-label")
    markers = indexed(svg.iter(NS + "marker"), "id")
    paths = indexed(svg.findall(f".//{NS}g[@data-edge]"), "data-edge")
    assert len(paths) == len(edges)
    arms = {
        "<-->": ("arrow_point", "arrow_point"),
        "o--o": ("arrow_circle", "arrow_circle"),
        "x--x": ("arrow_cross", "arrow_cross"),
        "---": ("none", "none"),
    }
    layout = result["layout"]
    folded = layout.get("fold")
    assert len(layout["groups"]) == ({"nested": 2, "frame": 1}.get(kind, 0))
    if kind in ("frame", "nested"):
        assert all(
            n.get("data-parent") == ("inner" if kind == "nested" else "frame")
            for n in actual_nodes.values()
        )
    if folded:
        assert mode != "off" and result["fits"] and folded["lanes"] >= 2
        assert folded["axis"] == (
            "columns" if source.splitlines()[0].endswith(("TB", "BT")) else "rows"
        )
        assert kind not in ("disconnected", "short")
        if kind == "cycle":
            assert mode == "branches" and folded["cycleBlocks"] == 1
        if kind == "nested":
            assert {g["id"]: g.get("parent") for g in layout["groups"]} == {
                "frame": None, "inner": "frame"
            }
            assert mode == "branches" and folded["branchBlocks"] == 1
        if kind == "parallel":
            assert mode == "branches" and folded["branchBlocks"] == 1
        if kind in ("fork", "two-forks", "frame"):
            assert mode == "branches" and folded["branchBlocks"] == (
                2 if kind == "two-forks" else 1
            )
        assert all(
            not overlap(shape_rect(a), shape_rect(b))
            for a, b in combinations(shapes.values(), 2)
        )
    actual = Counter()
    lengths = []
    for eid, group in paths.items():
        start, end = group.get("data-start"), group.get("data-end")
        p = child(group, "data-zg-rule", "edge")
        pts, runs = route(p)
        label = visible_text(captions[eid]) if eid in captions else ""
        ends = markers_of(p, markers)
        width = number(p, "stroke-width")
        dashed = p.get("stroke-dasharray", "none") != "none"
        actual[start, end, ends, dashed, round(width, 4), label] += 1
        lengths.extend(runs)
        if folded:
            assert touches_outline(shapes[start], pts[0]) and touches_outline(
                shapes[end], pts[-1]
            ), (start, end, pts)
            for a, b in pairwise(pts):
                assert all(
                    not goes_through(n, a, b)
                    for k, n in shapes.items()
                    if k not in (start, end)
                ), (eid, "node")
                assert all(
                    not crosses_box(a, b, shape_rect(cap.find(NS + "rect")))
                    for key, cap in captions.items()
                    if key != eid
                ), (eid, "label")
    base = min(k[4] for k in actual)
    target = Counter(
        (
            a,
            b,
            arms.get(op, ("none", "arrow_point")),
            op == "-.->",
            round(base * (2 if op == "==>" else 1), 4),
            label,
        )
        for a, b, op, label in edges
    )
    for k in actual:
        # The source and the double-width SVG rule may round in different directions.
        assert any(
            k[:4] == e[:4]
            and k[-1] == e[-1]
            and abs(k[4] - e[4]) < 0.00021
            and actual[k] == target[e]
            for e in target
        ), (k, target)
    assert sum(target.values()) == sum(actual.values())
    w, h = [number(svg, axis) * 25.4 / 72 for axis in ("width", "height")]
    body = (118, 180) if paper == "A5" else (180, 267)
    assert result["fits"] == (w <= body[0] + 0.0002 and h <= body[1] + 0.0002)
    crossings = len(intersect(result["svg"]))
    if folded:
        assert crossings == 0, crossings
    return {
        "fits": result["fits"],
        "fold": folded,
        "widthMm": round(w, 3),
        "heightMm": round(h, 3),
        "crossings": crossings,
        "nodes": len(nodes),
        "edges": len(edges),
        "arrows": sum(sum(x != "none" for x in k[2]) * n for k, n in actual.items()),
        "routeLengthMm": round(sum(lengths) * 25.4 / 96, 2),
    }


def run(browser, output, dist, drawings):
    rows, timing = [], []
    with (
        browser_session(engine=browser, strict=True) as (ctx, environment, network),
        clean_consumer(ctx, dist=dist) as page,
    ):
        version = page.evaluate("Zugumi.version")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for key, spec in specimens().items():
            for paper in ("A4", "A5"):
                results = {}
                for setting in (
                    "off",
                    "linear",
                    "branches",
                    "linear-elongated",
                    "branches-elongated",
                ):
                    mode, _, when = setting.partition("-")
                    start = perf_counter()
                    result = render(
                        page,
                        spec[1],
                        paper=paper,
                        mode="view",
                        allowOverflow=True,
                        paperFold=mode,
                        paperFoldWhen=when or "overflow",
                    )
                    timing.append((perf_counter() - start) * 1000)
                    try:
                        row = inspect(result, spec, mode, paper)
                    except (ValueError, TypeError, AssertionError) as e:
                        raise AssertionError((key, paper, mode, str(e))) from e
                    if row["fold"] and drawings:
                        drawings.mkdir(parents=True, exist_ok=True)
                        (drawings / f"{key}-{paper}-{mode}.svg").write_text(
                            result["svg"]
                        )
                    results[setting] = row
                original = results["off"]
                for mode, r in results.items():
                    if (original["fits"] and not mode.endswith("elongated")) or not r[
                        "fold"
                    ]:
                        assert (r["widthMm"], r["heightMm"], r["routeLengthMm"]) == (
                            original["widthMm"],
                            original["heightMm"],
                            original["routeLengthMm"],
                        ), (key, paper, mode, original, r)
                rows.append(
                    {
                        "case": key,
                        "paper": paper,
                        "sourceSHA256": sha256(spec[1].encode()).hexdigest(),
                        "results": results,
                    }
                )
        assert not network and not errors
    counts = {
        k: sum(bool(r["results"][k]["fold"]) for r in rows)
        for k in ("off", "linear", "branches", "linear-elongated", "branches-elongated")
    }
    assert counts["branches"] > counts["linear"] >= 4 and counts["off"] == 0, counts
    write_json(
        output,
        {
            "version": version,
            "environment": environment,
            "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "documents": len(specimens()),
            "combinations": 5 * len(rows),
            "folded": counts,
            "medianApiRoundTripMs": round(median(timing), 2),
            "externalRequests": network,
            "pageErrors": errors,
            "records": rows,
        },
    )
    print(browser, counts, len(rows) * 5, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--drawings", type=Path)
    args = parser.parse_args()
    run(args.browser, args.output, args.dist, args.drawings)
