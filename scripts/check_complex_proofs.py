"""Render the complex manuscripts at both paper sizes and verify actual SVG ink and edges."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_crossing_changes import intersect
from corpus import EXTERNAL, THEMES
from coverage_geometry import MEASURE_TEXT, examine_svg, overlap, shape_rect

SOURCES = ROOT / "fixtures/complex"
MODES = {
    "off": {"paperFold": "off"},
    "auto": {"paperFold": "auto", "paperFoldStyle": "auto"},
    "snake-3": {
        "paperFold": "branches",
        "paperFoldStyle": "snake",
        "paperFoldLanes": 3,
    },
    "return-3": {
        "paperFold": "branches",
        "paperFoldStyle": "return",
        "paperFoldLanes": 3,
    },
}
SIZES = {"A5": (118, 180), "A4": (180, 267)}
COUNTS = {
    "pocket-decisions": (9, 10, 0),
    "port-relay": (12, 11, 0),
    "night-press": (16, 17, 1),
    "proof-cycles": (7, 9, 0),
    "archive-nesting": (7, 7, 4),
    "reverse-batches": (14, 14, 0),
    "cross-index": (8, 9, 0),
    "parallel-desk": (8, 7, 2),
}


def contract(case, source, counts=None):
    """Each fixture uses declarations followed by named links, with no shorthand.
    Read its authored tokens independently of Mermaid's parser or Zugumi."""
    parents = []
    groups, nodes, edges = [], [], []
    lines = source.strip().splitlines()
    assert lines[0] == "flowchart " + case["direction"]
    for raw in lines[1:]:
        line = raw.strip()
        frame = re.fullmatch(r'subgraph (\w+)\["(.+)"\]', line)
        node = re.fullmatch(r'(\w+)(\(\[|\[|\{)"(.+)"(\]\)|\]|\})', line)
        edge = re.fullmatch(r"(\w+) (-->|-\.->|==>)(?:\|([^|]+)\|)? (\w+)", line)
        if frame:
            groups.append(
                {
                    "id": frame[1],
                    "label": frame[2],
                    "parent": parents[-1] if parents else None,
                    "direction": case["direction"],
                }
            )
            parents.append(frame[1])
        elif line == "end":
            parents.pop()
        elif node:
            symbol = (node[2], node[4])
            shapes = {
                ("[", "]"): "rect",
                ("([", "])"): "stadium",
                ("{", "}"): "diamond",
            }
            nodes.append(
                {
                    "id": node[1],
                    "shape": shapes[symbol],
                    "label": node[3].replace("<br/>", "\n"),
                    "parent": parents[-1] if parents else None,
                }
            )
        elif edge:
            style = {"-->": "normal", "-.->": "dotted", "==>": "thick"}[edge[2]]
            edges.append(
                {
                    "start": edge[1],
                    "end": edge[4],
                    "label": edge[3] or "",
                    "stroke": style,
                    "arrowStart": "none",
                    "arrowEnd": "arrow_point",
                }
            )
        else:
            raise ValueError(f"Unknown manuscript declaration: {line!r}")
    assert not parents and (len(nodes), len(edges), len(groups)) == (
        counts or COUNTS[case["id"]]
    )
    returns = (
        [["issue", "read"], ["issue", "merge"]] if case["id"] == "proof-cycles" else []
    )
    return case | {"nodes": nodes, "groups": groups, "edges": edges, "returns": returns}


def check(host, case, source, paper, theme, mode):
    face = EXTERNAL if theme == "shiokaze" else theme
    request = dict(theme=face, paper=paper, **MODES[mode])
    result = render(host, source, mode="proof", **request)
    diag = [d["code"] for d in result["diagnostics"]]
    if not result["ok"]:
        assert "paper.overflow" in diag and set(diag) <= {
            "paper.overflow",
            "paper-fold-unavailable",
        }, result["diagnostics"]
        assert "svg" not in result
        result = render(host, source, mode="view", allowOverflow=True, **request)
    assert result["ok"] and result["source"] == source, result["diagnostics"]
    folded = result["layout"].get("fold")
    assert (mode != "off" or not folded) and (not folded or result["fits"])
    if mode.endswith("-3"):
        assert (
            not folded
            and "paper-fold-unavailable" in [d["code"] for d in result["diagnostics"]]
        ) or (
            folded
            and folded["lanes"] == 3
            and folded["style"] == mode.removesuffix("-3")
        )
    if case["id"] == "parallel-desk":
        assert not folded, "独立した二つの窓口に架空の折り返しを作った"
    if case["id"] == "archive-nesting":
        if paper == "A4" and mode == "return-3":
            assert folded, "収容可能な三列の先頭戻しを採用しなかった"
        if folded:
            assert folded.get("frameRanks") and folded["style"] == "return"
            assert folded["axis"] == "columns" and folded["lanes"] == 3
            groups = {g["id"]: g for g in result["layout"]["groups"]}
            assert all(g["direction"] == "TB" for g in groups.values())
            intake, archive = groups["intake"], groups["archive"]
            done = next(n for n in result["layout"]["nodes"] if n["id"] == "done")
            assert intake["x"] + intake["width"] < archive["x"]
            assert archive["x"] + archive["width"] < done["x"]
    geo = examine_svg(case, result, allow_overflow=not result["fits"])
    assert not geo["paintIssues"], geo["paintIssues"]
    assert result["fits"] == all(
        x <= y + 0.001 for x, y in zip([geo["widthMm"], geo["heightMm"]], SIZES[paper])
    )
    svg = ET.fromstring(result["svg"])
    shapes = [shape_rect(e) for e in svg.iter() if e.get("data-zg-rule") == "node"]
    assert all(not overlap(a, b) for a, b in combinations(shapes, 2))
    ink = host.evaluate(
        MEASURE_TEXT,
        {
            "svg": result["svg"],
            "headings": result["layout"]["groups"],
            "theme": face,
            "fontSizes": {},
        },
    )
    assert not ink["issues"], ink["issues"]
    assert ink["diamondClearanceEm"] is None or ink["diamondClearanceEm"] > 0, ink
    diamonds = {
        n["id"]: n["label"]["lines"]
        for n in result["layout"]["nodes"]
        if n["shape"] == "diamond"
    }
    if case["id"] == "pocket-decisions" and theme == "shoseki" and paper == "A5":
        assert (
            len(diamonds["desk"]) <= 3
            and len(diamonds["walk"]) == len(diamonds["mail"]) == 1
        ), diamonds
    if (
        mode == "auto"
        and case["id"] in ["port-relay", "reverse-batches"]
        and paper == "A5"
    ):
        assert result["fits"] and folded, (case["id"], diag)
    crossings = len(intersect(result["svg"]))
    assert crossings == 0, f"原稿の分岐と合流に不要な線の交差 {crossings} 件"
    return {
        "fits": result["fits"],
        "fold": folded,
        "crossings": crossings,
        "widthMm": geo["widthMm"],
        "heightMm": geo["heightMm"],
        "lines": ink["lines"],
        "nodes": geo["nodes"],
        "edges": geo["edges"],
        "groups": geo["groups"],
        "diamondInkClearanceEm": round(ink["diamondClearanceEm"], 4)
        if ink["diamondClearanceEm"] is not None
        else None,
        "diamonds": diamonds,
        "diagnostics": diag,
    }, result["svg"]


def run(args):
    cases = json.loads((SOURCES / "manifest.json").read_text())["cases"]
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            raise ValueError(f"原稿 {args.case} が見つかりません")
    rows = []
    for desc in cases:
        # Each manuscript has its own browser lifetime. Long galleries do
        # not carry prior SVG/font inspection state into the next document.
        with (
            browser_session(engine=args.browser, strict=True) as (
                ctx,
                environment,
                network,
            ),
            clean_consumer(ctx, dist=args.dist) as host,
        ):
            errors = []
            host.on("pageerror", lambda e: errors.append(str(e)))
            version = host.evaluate("Zugumi.version")
            name = desc["id"]
            source = (SOURCES / f"{name}.mmd").read_text()
            case = contract(desc, source)
            for theme in args.themes:
                for paper in SIZES:
                    for mode in MODES:
                        try:
                            t = perf_counter()
                            row, svg = check(host, case, source, paper, theme, mode)
                            row["elapsedMs"] = round((perf_counter() - t) * 1000, 1)
                        except Exception as exc:
                            raise AssertionError(
                                (name, paper, theme, mode, str(exc))
                            ) from exc
                        rows.append(
                            dict(case=name, theme=theme, paper=paper, mode=mode, **row)
                        )
                        if args.drawings and theme == "shoseki" and paper == "A5":
                            args.drawings.mkdir(parents=True, exist_ok=True)
                            (args.drawings / f"{name}-{mode}.svg").write_text(svg)
            print(name, len(rows), flush=True)
            assert not network and not errors, (network, errors)
    write_json(
        args.output,
        {
            "version": version,
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "environment": environment,
            "sourceSHA256": {
                c["id"]: sha256((SOURCES / (c["id"] + ".mmd")).read_bytes()).hexdigest()
                for c in cases
            },
            "combinations": len(rows),
            "fits": sum(r["fits"] for r in rows),
            "foldStyles": dict(Counter(r["fold"]["style"] for r in rows if r["fold"])),
            "externalRequests": network,
            "pageErrors": errors,
            "records": rows,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--drawings", type=Path)
    parser.add_argument("--case", help="この原稿1点のみを再検査")
    parser.add_argument("--themes", nargs="+", default=THEMES)
    run(parser.parse_args())
