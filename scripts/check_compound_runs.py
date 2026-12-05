"""Verify the original long manuscript, nested delivery diagrams and parallel check routes.

Uses a second copy of the renderer to read the old full-size geometry and SVG.
The expected labels, membership, endpoint markers and strokes are compared
against the new standalone SVG through real browser hit tests.
"""

import argparse
import hashlib
import json
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_connected_frames import marker_crossings
from check_large_manuscripts import documents
from collect_paper_examples import stats, unchanged_meaning
from make_reading_atlas import EmbeddedFaces


CASES = [
    ("framed-sections-RL-28", "受付から編集部へ・右から左の28工程", 4),
    ("nested-delivery", "リリース工程の入れ子・部署間にコミットIDを渡す", 4),
    ("webhook-release", "PRの受付と通知・承認だけを親枠に置く", 7),
    ("vertical-handoff", "APIからワーカーへ・上下の部署で左右の向きを変える", 4),
    ("deployment-retry", "段階配信の再試行・部署内の差し戻し", 4),
    ("parallel-review-LR-28", "○と×で照合する28工程・左から右", None),
    ("parallel-review-RL-28", "○と×で照合する28工程・右から左", None),
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def oracle(layout):
    labels = {n["id"]: "".join(n["label"]["lines"]) for n in layout["nodes"]}
    groups = {
        g["id"]: (g["direction"], "".join(g["label"]["lines"]))
        for g in layout["groups"]
    }
    parents = {
        n["id"]: n["parent"]
        for n in [*layout["nodes"], *layout["groups"]]
        if n.get("parent")
    }
    edges = [
        [
            e["start"],
            e["end"],
            e["arrowStart"],
            e["arrowEnd"],
            "".join((e.get("label") or {}).get("lines", [])),
        ]
        for e in layout["edges"]
    ]
    return {
        "direction": layout["direction"],
        "labels": labels,
        "parents": parents,
        "groups": groups,
        "edges": edges,
    }


def contained_routes(layout, parents):
    frames = {g["id"]: g for g in layout["groups"]}

    def lineage(node):
        result = []
        while node in parents:
            node = parents[node]
            result.append(node)
        return result

    issues = []
    for edge in layout["edges"]:
        start, end = lineage(edge["start"]), lineage(edge["end"])
        owner = next((key for key in start if key in end), None)
        if owner is None:
            continue
        g = frames[owner]
        points = list(edge["points"])
        b = edge.get("labelBox")
        if b:
            points.extend([b, {"x": b["x"] + b["width"], "y": b["y"] + b["height"]}])
        if any(
            p["x"] < g["x"]
            or p["x"] > g["x"] + g["width"]
            or p["y"] < g["y"]
            or p["y"] > g["y"] + g["height"]
            for p in points
        ):
            issues.append([edge["id"], owner])
    return issues


def summary(result):
    # The Python API and the ink-check harness intentionally have different
    # diagnostic payloads: the harness returns just the stable codes.
    codes = [d["code"] if isinstance(d, dict) else d for d in result["diagnostics"]]
    s = stats({**result, "diagnostics": [{"code": c} for c in codes]})
    layout = result["layout"]
    return {
        "fits": s["fits"],
        "widthMm": s["widthMm"],
        "heightMm": s["heightMm"],
        "lanes": (s["fold"] or {}).get("lanes", 1),
        "axis": (s["fold"] or {}).get("axis"),
        "style": (s["fold"] or {}).get("style"),
        "crossings": s["crossings"],
        "bends": s["bends"],
        "bodyPt": round(
            min(n["label"]["font"]["size"] for n in layout["nodes"]) * 0.75, 3
        ),
        "nodes": s["nodes"],
        "edges": s["edges"],
        "frames": s["groups"],
        "diagnostics": codes,
    }


def run(args):
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    generated = {c.key: c for c in documents()}
    results = []
    inspect = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    faces = EmbeddedFaces() if args.assets else None
    with (
        browser_session(engine=args.browser) as (ctx, env, network),
        clean_consumer(ctx, dist=args.rc9, with_beautiful=False) as rc9,
        clean_consumer(ctx, dist=args.rc10, with_beautiful=False) as rc10,
        clean_consumer(ctx, dist=args.dist, with_beautiful=False) as current,
    ):
        for key, title, lanes in CASES:
            example = generated.get(key)
            source = (
                example.source
                if example
                else (ROOT / "fixtures/compound-runs" / (key + ".mmd")).read_text()
            )
            theme = example.theme if key.startswith("parallel-review") else "benigara"
            reported = key == "framed-sections-RL-28"
            options = (
                {
                    "paperFold": "branches",
                    "paperFoldStyle": "return",
                    "paperFoldLanes": lanes,
                }
                if lanes
                else {"paperFold": "auto"}
            )
            if faces:
                (out / (key + ".mmd")).write_text(source)
            for size in ("A4", "A5"):
                old = render(
                    rc9 if reported else rc10,
                    source,
                    theme=theme,
                    paper=size,
                    mode="view",
                    allowOverflow=True,
                    **options,
                )
                if not old["ok"]:
                    raise RuntimeError((key, "baseline", old["diagnostics"]))
                expected = oracle(old["layout"])
                # Comments in the supplied engineering fixtures specify the
                # folding policy. Let the API read them, as a real host would.
                explicit = options if example else {}
                q = current.evaluate(
                    inspect,
                    {
                        **expected,
                        **explicit,
                        "heavy": {
                            n["id"]: n["paint"]["strokeWidth"]
                            for n in old["layout"]["nodes"]
                            if n["paint"]["strokeWidth"] > 2
                        },
                        "source": source,
                        "theme": theme,
                        "paper": size,
                        "mode": "proof",
                        "inspectOutput": True,
                        "inspectLayout": True,
                    },
                )
                if not q["ok"]:
                    raise RuntimeError((key, size, q["diagnostics"]))
                layout = q["layout"]
                snapshot = oracle(layout)
                # A fit may change node order in the layout array, but no
                # real edge, caption, node, frame or parent may disappear.
                if expected != snapshot:
                    raise AssertionError((key, size, "model fidelity"))
                if unchanged_meaning(q["svg"]) != unchanged_meaning(old["svg"]):
                    raise AssertionError((key, size, "standalone SVG fidelity"))
                markers = marker_crossings(layout)
                exits = contained_routes(layout, expected["parents"])
                now, before = summary(q), summary(old)
                if (
                    not q["fits"]
                    or q["diagnostics"]
                    or q["issues"]
                    or exits
                    or markers
                    or (lanes and now["lanes"] != lanes)
                    or q["placement"]["totalScale"] != 1
                ):
                    raise AssertionError(
                        (key, size, q["diagnostics"], q["issues"], markers, exits, now)
                    )
                if (
                    now["crossings"] > before["crossings"]
                    and before["fits"]
                    and before["lanes"] == now["lanes"]
                ):
                    raise AssertionError(
                        (
                            key,
                            size,
                            "new crossing",
                            before["crossings"],
                            now["crossings"],
                        )
                    )
                if faces:
                    (out / f"{key}-{size}-before.svg").write_text(
                        faces.include(old["svg"])
                    )
                    (out / f"{key}-{size}-after.svg").write_text(
                        faces.include(q["svg"])
                    )
                row = {
                    "id": key,
                    "title": title,
                    "paper": size,
                    "theme": theme,
                    "baseline": "RC9" if reported else "RC10",
                    "before": before,
                    "after": now,
                    "sourceSHA256": digest(source.encode()),
                    "checkedTerminals": q["checkedTerminals"],
                    "foreignMarkerHits": markers,
                    "containmentIssues": exits,
                    "inkIssues": q["issues"],
                    "elapsedMs": round(q["elapsedMs"], 1),
                }
                results.append(row)
                print(
                    key,
                    size,
                    now["widthMm"],
                    now["heightMm"],
                    now["crossings"],
                    flush=True,
                )
        if network:
            raise RuntimeError(network)
    data = {
        "browser": args.browser,
        "version": env[args.browser],
        "bundles": {
            k: digest((p / "zugumi.js").read_bytes())
            for k, p in [
                ("RC9", args.rc9),
                ("RC10", args.rc10),
                ("candidate", args.dist),
            ]
        },
        "cases": results,
    }
    write_json(out / (args.browser + ".json"), data)
    if faces:
        (out / "cases.js").write_text(
            "window.compoundProofs = " + json.dumps(results, ensure_ascii=False) + ";\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--rc9", type=Path, required=True)
    parser.add_argument("--rc10", type=Path, required=True)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc11/compound")
    parser.add_argument(
        "--assets",
        action="store_true",
        help="Also save standalone SVGs and example files.",
    )
    run(parser.parse_args())
