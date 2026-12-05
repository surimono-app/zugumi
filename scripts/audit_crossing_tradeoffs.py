"""Compare the fixed-seed motifs with changed crossing totals and rerun paper controls."""

import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_auto_corpus import rendered_documents
from generate_route_manuscripts import cases
from make_reading_atlas import EmbeddedFaces

MOTIFS = ("two-to-two", "cross-frames", "nested-exit")
CONTROLS = {
    "corpus": {"paperFold": "auto", "paperFoldStyle": "auto"},
    "fixedTypeAutoFold": {
        "paperFit": "fixed",
        "paperFold": "auto",
        "paperFoldStyle": "auto",
    },
    "autoTypeNoFold": {"paperFit": "auto", "paperFold": "off"},
    "fixedTypeNoFold": {"paperFit": "fixed", "paperFold": "off"},
    "returnStyle": {"paperFold": "auto", "paperFoldStyle": "return"},
}


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def result(data):
    assert data["ok"] and not data["issues"], data.get(
        "issues", data.get("diagnostics")
    )
    row = {
        "fits": data["fits"],
        "crossings": data["crossings"],
        "bends": data["bends"],
        "widthMm": round(data["widthPx"] * 25.4 / 96, 3),
        "heightMm": round(data["heightPx"] * 25.4 / 96, 3),
        "fold": data.get("actualFold"),
        "diagnostics": data["diagnostics"],
    }
    if "layout" in data:
        layout = data["layout"]
        row["minimumNodePt"] = round(
            min(n["label"]["font"]["size"] for n in layout["nodes"]) * 0.75, 3
        )
        row["textLines"] = sum(len(n["label"]["lines"]) for n in layout["nodes"])
        row["fitPlan"] = layout.get("printFit")
        row["scale"] = data["placement"]["totalScale"]
    return row


def marker_comparison(args, documents, changes, code):
    """Run the exact same cases after restoring only RC10's marker score."""
    if not args.marker_control:
        return None
    selected = {r["id"] for r in changes}
    rows = {key: {} for key in sorted(selected)}
    variants = {"RC10": args.rc10, "RC11": args.dist, "endOnly": args.marker_control}
    for label, dist in variants.items():
        with (
            browser_session(engine="chromium") as (ctx, _, requests),
            clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
        ):
            for c in documents:
                if c.key not in selected:
                    continue
                data = page.evaluate(
                    code, {**asdict(c), **CONTROLS["corpus"], "inspectLayout": True}
                )
                r = result(data)
                layout = data["layout"]
                required = max(7, layout["markerSize"] + 1.5)
                approaches = []
                for edge in layout["edges"]:
                    points = edge["points"]
                    if edge["arrowStart"] == "none" or len(points) < 3:
                        continue
                    a, b = points[:2]
                    distance = math.hypot(a["x"] - b["x"], a["y"] - b["y"]) - (
                        edge.get("startMarkerInset") or 0
                    )
                    approaches.append(
                        {"edge": edge["id"], "availablePx": round(distance, 4)}
                    )
                rows[c.key][label] = {
                    "crossings": r["crossings"],
                    "bends": r["bends"],
                    "fits": r["fits"],
                    "minimumNodePt": r["minimumNodePt"],
                    "shortApproachThresholdPx": round(required, 4),
                    "bentStartMarkers": approaches,
                }
            assert not requests
    return {
        "replacedSource": "src/layout/bypass-lanes.ts",
        "sdkSHA256": digest(args.marker_control / "zugumi.js"),
        "cases": rows,
    }


def frame_markers(dist, documents, changes, code):
    affected = {
        r["id"] for r in changes if r["motif"] == "cross-frames" and r["delta"] > 0
    }
    charts = []
    with (
        browser_session(engine="chromium") as (ctx, _, requests),
        clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
    ):
        for c in documents:
            if c.key not in affected:
                continue
            rule = page.evaluate(
                "k => Zugumi.resolveTheme(Zugumi.builtinThemes[k]).value.sizes.rulePt * 96 / 72",
                c.theme,
            )
            for fold in ("auto", "off"):
                data = page.evaluate(
                    code,
                    {
                        **asdict(c),
                        "paperFold": fold,
                        "paperFoldStyle": "auto",
                        "inspectLayout": True,
                    },
                )
                charts.append(
                    {"id": c.key, "fold": fold, "rule": rule, "layout": data["layout"]}
                )
        assert not requests
    measured = subprocess.run(
        ["bun", str(ROOT / "scripts/inspect_frame_marker_ink.ts")],
        input=json.dumps(charts),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(measured.stdout)


def audit(args):
    archive = json.loads((ROOT / "evidence/rc10/generated-chromium.json").read_text())
    current = json.loads((ROOT / "evidence/rc11/corpus-chromium.json").read_text())
    assert archive["sourceSHA256"] == current["sourceSHA256"]
    assert digest(args.rc10 / "zugumi.js") == archive["coreSHA256"]
    assert digest(args.dist / "zugumi.js") == current["coreSHA256"]
    before = {x["id"]: x["after"] for x in archive["rows"]}
    documents = [c for c in cases() if c.motif in MOTIFS]
    changes = []
    by_motif = {}
    for c, data, _, _ in rendered_documents("chromium", args.dist, documents, None):
        now = result(data)
        old = before[c.key]
        difference = now["crossings"] - old["crossings"]
        if difference:
            changes.append(
                {
                    "id": c.key,
                    "motif": c.motif,
                    "delta": difference,
                    "paper": c.paper,
                    "theme": c.theme,
                    "before": {
                        k: old[k]
                        for k in ("crossings", "bends", "widthMm", "heightMm", "fits")
                    },
                    "after": now,
                }
            )
        counts = by_motif.setdefault(c.motif, Counter())
        counts[
            "worse" if difference > 0 else "better" if difference < 0 else "equal"
        ] += 1
        counts["crossingsBefore"] += old["crossings"]
        counts["crossingsAfter"] += now["crossings"]
    bundle = {
        "browser": current["browser"],
        "sourceSHA256": current["sourceSHA256"],
        "sdk": {"RC10": archive["coreSHA256"], "RC11": current["coreSHA256"]},
        "inputs": len(documents),
        "controls": CONTROLS,
        "byMotif": by_motif,
        "changes": changes,
        "examples": [],
    }
    samples = {}
    for motif in MOTIFS:
        rows = [r for r in changes if r["motif"] == motif]
        for increasing in (True, False):
            choices = [r for r in rows if (r["delta"] > 0) == increasing]
            if not choices:
                continue
            best = sorted(
                choices, key=lambda r: (-abs(r["delta"]), r["paper"] != "A5", r["id"])
            )[0]
            samples[best["id"]] = True
    code = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    for c in documents:
        if c.key in samples:
            bundle["examples"].append(
                {
                    "id": c.key,
                    "paper": c.paper,
                    "theme": c.theme,
                    "source": c.source,
                    "variants": {},
                }
            )
    faces = EmbeddedFaces() if args.assets else None
    if args.assets:
        args.assets.mkdir(parents=True, exist_ok=True)
    for version, dist in (("RC10", args.rc10), ("RC11", args.dist)):
        with (
            browser_session(engine="chromium") as (ctx, env, requests),
            clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
        ):
            for example in bundle["examples"]:
                c = next(x for x in documents if x.key == example["id"])
                table = example["variants"][version] = {}
                for name, control in CONTROLS.items():
                    save = bool(
                        faces
                        and name == "corpus"
                        and c.key in ("cross-frames-RL-02", "two-to-two-LR-04")
                    )
                    probe = page.evaluate(
                        code,
                        {
                            **asdict(c),
                            **control,
                            "inspectLayout": True,
                            "inspectOutput": save,
                        },
                    )
                    table[name] = result(probe)
                    if save:
                        (args.assets / (c.key + ".mmd")).write_text(c.source)
                        (args.assets / (c.key + "-" + version + ".svg")).write_text(
                            faces.include(probe["svg"])
                        )
                expected = (
                    before[c.key]["crossings"]
                    if version == "RC10"
                    else next(
                        r["after"]["crossings"] for r in changes if r["id"] == c.key
                    )
                )
                assert table["corpus"]["crossings"] == expected, (
                    c.key,
                    version,
                    expected,
                )
                print(
                    version,
                    c.key,
                    [(name, v["crossings"]) for name, v in table.items()],
                    flush=True,
                )
            assert not requests
    bundle["frameMarkers"] = frame_markers(args.dist, documents, changes, code)
    if args.assets:
        write_json(args.assets / "frame-markers.json", bundle["frameMarkers"])
    if args.marker_control:
        bundle["markerControl"] = marker_comparison(args, documents, changes, code)
    write_json(args.output, bundle)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rc10", type=Path, required=True)
    p.add_argument(
        "--marker-control",
        type=Path,
        help="RC11 experiment dist with only RC10 bypass-lanes.ts restored",
    )
    p.add_argument(
        "--assets",
        type=Path,
        help="Write representative proof SVGs and their manuscripts",
    )
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc11/crossing-controls.json"
    )
    audit(p.parse_args())
