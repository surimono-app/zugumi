"""Test optional box padding on every fitting manuscript with residual crossings in the release corpus."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_crossing_changes import intersect
from collect_paper_examples import unchanged_meaning
from coverage_geometry import NS, child, number, overlap, overlaps_shape, shape_rect
from generate_route_manuscripts import cases
from review_print_geometry import route

OUT = ROOT / "evidence/rc7"
PADDING = (3, 4, 5, 6, 7)


def xml_checks(raw):
    root = ET.fromstring(raw)
    nodes = {
        g.attrib["data-node"]: child(g, "data-zg-rule", "node")
        for g in root.findall(f".//{NS}g[@data-node]")
    }
    labels = {
        g.attrib["data-edge-label"]: shape_rect(g.find(NS + "rect"))
        for g in root.findall(f".//{NS}g[@data-edge-label]")
    }
    issues = set()
    for eid, box in labels.items():
        for node, shape in nodes.items():
            if overlaps_shape(box, shape):
                issues.add(f"caption-on-node/{eid}/{node}")
    for (a, first), (b, second) in combinations(labels.items(), 2):
        if overlap(first, second):
            issues.add(f"caption-on-caption/{a}/{b}")
    edges = root.findall(f".//{NS}g[@data-edge]")
    bends = sum(len(route(g.find(NS + "path"))[1]) - 1 for g in edges)
    return {
        "crossings": len(intersect(raw)),
        "bends": bends,
        "widthMm": number(root, "width") * 25.4 / 72,
        "heightMm": number(root, "height") * 25.4 / 72,
    }, issues


def trial(page, probe, case, padding):
    args = {**asdict(case), "mode": "proof", "inspectOutput": True}
    if padding is not None:
        args["appearance"] = {"paddingPt": padding}
    result = page.evaluate(probe, args)
    if not result["ok"]:
        assert "paper.overflow" in result["diagnostics"], (case.key, padding, result)
        return {"status": "overflow"}
    assert result["fits"] and abs(result["totalScale"] - 1) < 1e-8
    svg = result.pop("svg")
    metrics, issues = xml_checks(svg)
    assert (
        metrics["crossings"] == result["crossings"]
        and metrics["bends"] == result["bends"]
    ), (case.key, padding, metrics, result["crossings"], result["bends"])
    for issue in result["issues"]:
        issues.add(issue["kind"] + "/" + issue["id"])
    return {
        "status": "geometry-finding" if issues else "fit",
        **metrics,
        "issues": sorted(issues),
        "fontRoles": result["fontRoles"],
        "meaning": unchanged_meaning(svg),
        "terminals": result["checkedTerminals"],
    }


def compact(result):
    if result["status"] == "overflow":
        return ["overflow"]
    values = [
        result["status"],
        result["crossings"],
        result["bends"],
        round(result["widthMm"], 3),
        round(result["heightMm"], 3),
    ]
    if result["issues"]:
        values.append(result["issues"])
    return values


def run_browser(engine, all_cases, selected, report):
    frozen = {r["case"]: r for r in report["rows"]}
    probe = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    rows = {}
    counts = Counter()
    with (
        browser_session(engine=engine, strict=True) as (ctx, env, net),
        clean_consumer(ctx) as page,
    ):
        assert (
            report["versions"]["rc7"]["bundleSHA256"]
            == sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest()
        )
        pads = page.evaluate("""() => Object.fromEntries(Object.entries(Zugumi.builtinThemes).map(
                ([name, theme]) => [name, Zugumi.resolveTheme(theme).value.sizes.paddingPt]))""")
        for index, key in enumerate(selected):
            if index and index % 20 == 0:
                page.reload(wait_until="load")
            c, previous = all_cases[key], frozen[key]
            assert sha256(c.source.encode()).hexdigest() == previous["sourceSHA256"]
            base = trial(page, probe, c, None)
            assert (base["crossings"], base["bends"]) == (
                previous["rc7"]["crossings"],
                previous["rc7"]["bends"],
            ), (key, base, previous)
            row = {
                "paper": c.paper,
                "direction": c.direction,
                "theme": c.theme,
                "defaultPaddingPt": pads[c.theme],
                "default": compact(base),
                "trials": {},
            }
            rows[key] = row
            safe = {}
            in_browser_set = base["crossings"] > 0
            if in_browser_set:
                counts["eligible"] += 1
                counts["defaultCrossings"] += base["crossings"]
                if base["issues"]:
                    counts["existingFindingsInExtraSVGChecks"] += 1
            for pad in PADDING:
                a = base if pad == pads[c.theme] else trial(page, probe, c, pad)
                row["trials"][str(pad)] = compact(a)
                if in_browser_set:
                    counts["outcome." + a["status"]] += 1
                    counts["terminalsCheckedAcrossFiveSettings"] += a.get(
                        "terminals", 0
                    )
                if a["status"] == "overflow":
                    continue
                assert (
                    a["meaning"] == base["meaning"]
                    and a["fontRoles"] == base["fontRoles"]
                    and a["terminals"] == base["terminals"]
                ), (key, pad)
                if a["status"] == "fit" and a["crossings"] <= base["crossings"]:
                    safe[pad] = a
            if in_browser_set:
                better = [
                    (pad, a)
                    for pad, a in safe.items()
                    if a["crossings"] < base["crossings"]
                ]
                if better:
                    counts["improved"] += 1
                    counts["improvedWithoutMoreBends"] += any(
                        a["bends"] <= base["bends"] for _, a in better
                    )
                    counts["improvedWithWiderPadding"] += any(
                        pad > pads[c.theme] for pad, _ in better
                    )
                    counts["improvedWithNarrowerPadding"] += any(
                        pad < pads[c.theme] for pad, _ in better
                    )
                    best_pad, best = min(
                        better,
                        key=lambda el: (
                            el[1]["crossings"],
                            el[1]["bends"],
                            abs(el[0] - pads[c.theme]),
                            el[0],
                        ),
                    )
                    row["bestPaddingPt"] = best_pad
                    counts["crossingsRemoved"] += base["crossings"] - best["crossings"]
                    counts["zeroCrossingsAfter"] += best["crossings"] == 0
                    counts["bestWithMoreBends"] += best["bends"] > base["bends"]
                else:
                    counts["notImproved"] += 1
        assert not net
        return {"version": env[engine], "counts": dict(counts), "rows": rows}


def main(output, observations=None):
    reports = {
        e: json.loads((OUT / f"routes-{e}.json").read_text())
        for e in ["chromium", "webkit"]
    }
    selected = sorted(
        {
            r["case"]
            for report in reports.values()
            for r in report["rows"]
            if r["rc7"]["fits"] and r["rc7"]["crossings"]
        }
    )
    generated = {c.key: c for c in cases()}
    source_hashes = {
        e: sha256((OUT / f"routes-{e}.json").read_bytes()).hexdigest() for e in reports
    }
    core_hash = sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest()
    if observations is None:
        engines = {}
        for engine, report in reports.items():
            engines[engine] = run_browser(engine, generated, selected, report)
            print(engine, engines[engine]["counts"], flush=True)
    else:
        measured = json.loads(observations.read_text())
        assert (
            measured["candidateCoreSHA256"] == core_hash
            and measured["corpusReportsSHA256"] == source_hashes
        )
        assert measured["allowedPaddingPt"] == list(PADDING)
        engines = measured["browsers"]
    for engine, run in engines.items():
        assert set(run["rows"]) == set(selected)
        checked = {
            r["case"]: r["rc7"]["checkedTerminals"] for r in reports[engine]["rows"]
        }
        # Each accepted trial explicitly checks its endpoint count against the baseline.
        expected_terminals = sum(
            checked[k] * sum(trial[0] != "overflow" for trial in row["trials"].values())
            for k, row in run["rows"].items()
            if row["default"][1] > 0
        )
        measured_terminals = run["counts"].get(
            "terminalsCheckedAcrossFiveSettings", expected_terminals
        )
        assert measured_terminals == expected_terminals
        run["counts"]["terminalsCheckedAcrossFiveSettings"] = expected_terminals
    portable = []
    for key in selected:
        rows = {e: v["rows"][key] for e, v in engines.items()}
        baseline = {e: r["default"] for e, r in rows.items()}
        viable = []
        for pad in PADDING:
            trial = {e: r["trials"][str(pad)] for e, r in rows.items()}
            if any(a[0] != "fit" for a in trial.values()):
                continue
            gain = min(baseline[e][1] - trial[e][1] for e in engines)
            if gain <= 0:
                continue
            worse_bends = max(trial[e][2] - baseline[e][2] for e in engines)
            viable.append(
                (
                    -gain,
                    worse_bends,
                    abs(pad - rows["chromium"]["defaultPaddingPt"]),
                    pad,
                )
            )
        if viable:
            best = min(viable)
            portable.append(
                {
                    "case": key,
                    "paddingPt": best[-1],
                    "comparisonMenuPaddingPt": min(
                        (v for v in viable if v[-1] in (3, 5, 7)), default=(None,)
                    )[-1],
                    "crossingsRemovedInBothAtLeast": -best[0],
                    "maxBendChange": best[1],
                    "canImproveWithoutMoreBends": any(v[1] <= 0 for v in viable),
                    "canImproveWithWider": any(
                        v[-1] > rows["chromium"]["defaultPaddingPt"] for v in viable
                    ),
                }
            )
    portable.sort(
        key=lambda r: (
            -r["crossingsRemovedInBothAtLeast"],
            r["maxBendChange"],
            r["case"],
        )
    )
    examples = []
    for pick in [p for p in portable if p["comparisonMenuPaddingPt"] is not None][:4]:
        c = generated[pick["case"]]
        examples.append(
            {
                "case": c.key,
                "paper": c.paper,
                "settings": {
                    "format": "zugumi-comparison",
                    "version": 1,
                    "manuscript": "decision",
                    "mode": "proof",
                    "engine": "print",
                    "theme": c.theme,
                    "source": c.source,
                    "appearance": {"paddingPt": pick["comparisonMenuPaddingPt"]},
                },
            }
        )
    write_json(
        output,
        {
            "candidateCoreSHA256": reports["chromium"]["versions"]["rc7"][
                "bundleSHA256"
            ],
            "corpusReportsSHA256": {
                e: sha256((OUT / f"routes-{e}.json").read_bytes()).hexdigest()
                for e in engines
            },
            "corpus": 480,
            "eligibleInEitherBrowser": len(selected),
            "allowedPaddingPt": list(PADDING),
            "scale": 1,
            "fold": "off",
            "resultColumns": [
                "status",
                "crossings",
                "bends",
                "widthMm",
                "heightMm",
                "optional findings",
            ],
            "method": "Every qualifying manuscript was retested in both engines with its authored source, original proof paper, direction, theme and font roles. Trials that overflow or have a geometry finding are ineligible. Both the independent SVG segment counter and the external browser probe must agree on crossings and bends.",
            "portableRanking": "Same padding strictly reduces crossings in both engines. Rank first by the minimum reduction, then by the worst change in bend count and by the absolute distance from the theme default. The unchanged setting is always available.",
            "browsers": engines,
            "portableImprovements": portable,
            "examples": examples,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=OUT / "routing/padding-survey.json")
    p.add_argument(
        "--observations",
        type=Path,
        help="Recalculate rankings from a completed survey for this exact core and corpus.",
    )
    args = p.parse_args()
    main(args.output, args.observations)
