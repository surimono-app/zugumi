"""Inspect the field-notes join at actual print size across the shipped Japanese themes."""

import argparse
import json
import tempfile
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as ET

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from field_notes_revision import geometry
from review_print_geometry import (
    EXPECTED, NS, RC4_ZIP_SHA256, baseline_dist, digest, number, route,
)

# Default A4/A5 are covered for every theme. These extra conditions sample the
# narrow paper, a larger font, stretching a tall page, heavy ink, and a page too short.
EXTRA = [
    ("sumikei", "A5", 172, None),
    ("shoseki", "A4", 240, None),
    ("shiokaze", "A5", 172, None),
    ("senmei", "A5", 172, None),
    ("shiokaze", "A5", None, 1.0),
    ("chohyo", "A4", None, 2.0),
    ("senmei", "A5", None, 2.0),
    ("shiokaze", "A4", None, 1.5),
    ("shiokaze", "A4", 240, 1.5),
    ("shiokaze", "A5", 50, None),
]


def inspect_result(result):
    assert result["source"] == FIELD
    if not result["ok"]:
        return {"diagnostics": sorted({d["code"] for d in result["diagnostics"]})}
    assert result["engine"] == "print" and result["fits"] and result["placement"]["totalScale"] == 1
    svg = ET.fromstring(result["svg"])
    labels = {
        item.get("data-edge-label"): "".join(item.find(NS + "text").itertext())
        for item in svg.iter()
        if item.get("data-edge-label")
    }
    assert set(labels.values()) == {"海辺", "林", "比較できる過去記事がある場合"}
    nodes = svg.findall(f".//{NS}g[@data-node]")
    edges = {
        item.get("data-edge"): item.find(f"{NS}path[@data-zg-rule='edge']")
        for item in svg.iter()
        if item.get("data-edge")
    }
    assert len(nodes) == 14 and set(edges) == {f"L_{a}_{b}_0" for a, b in EXPECTED}
    for edge_id, path in edges.items():
        assert "url(" in path.get("marker-end", "")
        assert (path.get("stroke-dasharray", "none") != "none") == (edge_id == "L_excerpt_outline_0")
    printed = geometry(result["svg"])
    left_spacing, right_spacing = printed["mergeTipSpacingMm"]
    assert abs(left_spacing - right_spacing) < 0.01
    # Six plain links separate consecutive ranks of the lower group.
    regular = []
    mm_per_unit = result["placement"]["after"]["heightPt"] * 25.4 / (72 * result["viewBox"][3])
    for first, last in EXPECTED[-6:]:
        points, lengths = route(edges[f"L_{first}_{last}_0"])
        assert len(points) == 2 and points[0][0] == points[1][0]
        regular.append(lengths[0] * mm_per_unit)
    caption = svg.find(f".//{NS}g[@data-edge-label='L_excerpt_outline_0']/{NS}text")
    node_text = nodes[0].find(f"{NS}text")
    return {
        "nodeTextPt": round(number(node_text, "font-size") * 0.75, 3),
        "conditionTextPt": round(number(caption, "font-size") * 0.75, 3),
        "conditionLineCount": len(caption.findall(NS + "tspan")),
        "ordinaryRankGapMm": round(median(regular), 4),
        "heightMm": printed["heightMm"],
        "rulePt": round(number(edges["L_excerpt_outline_0"], "stroke-width") * 0.75, 3),
        "railDeltaMm": printed["railDeltaMm"],
        "minimumRailToFrameMm": min(printed["railFromUpperFrameMm"] + printed["railToLowerFrameMm"]),
        "labelToRailMm": printed["labelToLateralLinesMm"],
        "terminalWhiteMm": printed["terminalWhiteGapMm"],
    }


def run(browser, previous_archive):
    rows = []
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-merge-rc4-") as temp,
        browser_session(engine=browser, strict=True) as (ctx, env, network),
    ):
        baseline_dist(previous_archive, Path(temp), expected_sha=RC4_ZIP_SHA256)
        with clean_consumer(ctx, dist=temp) as previous, clean_consumer(ctx) as current:
            assert previous.evaluate("Zugumi.version") == "0.1.0-rc.4"
            assert current.evaluate("Zugumi.version") == "0.1.0-rc.5"
            themes = {name: name for name in current.evaluate("Object.keys(Zugumi.builtinThemes)")}
            assert len(themes) == 7
            themes[theme["id"]] = theme
            defaults = [
                (name, size, None, None) for name in themes for size in ("A5", "A4")
            ]
            for name, size, height, rule in defaults + EXTRA:
                paper = current.evaluate("s=>Zugumi.paperPreset(s)", size)
                if height is not None:
                    paper["heightPt"] = height * 72 / 25.4
                style = {"appearance": {"rulePt": rule}} if rule is not None else {}
                case = {"theme": name, "paper": size}
                if height is not None:
                    case["requestedHeightMm"] = height
                if rule is not None:
                    case["requestedRulePt"] = rule
                for key, page in (("rc4", previous), ("rc5", current)):
                    # The baseline takes the same available physical space. Only RC5
                    # offers explicit filling of unused vertical space.
                    fill = {"fillPaperHeight": True} if key == "rc5" and height is not None else {}
                    result = render(
                        page, theme=themes[name], paper=paper, mode="proof", **style, **fill
                    )
                    case[key] = inspect_result(result)
                rows.append(case)
            assert not network
    return {
        "browser": browser,
        "browserVersion": env[browser],
        "sourceSha256": digest(ROOT / "fixtures/field-notes.mmd"),
        "previousZipSha256": RC4_ZIP_SHA256,
        "bundleSha256": digest(ROOT / "dist/zugumi.js"),
        "manualHeightComparison": "Both revisions receive the same body height. RC5 enables fillPaperHeight when a height is requested.",
        "externalRequests": network,
        "cases": rows,
    }


def accept(report):
    for case in report["cases"]:
        old, new = case["rc4"], case["rc5"]
        default = "requestedHeightMm" not in case and "requestedRulePt" not in case
        if default:
            assert "diagnostics" not in old and "diagnostics" not in new, case
            assert new["terminalWhiteMm"] > old["terminalWhiteMm"], case
        if "diagnostics" in new:
            assert "diagnostics" in old, case
            continue
        assert new["railDeltaMm"] <= 0.02 and new["minimumRailToFrameMm"] >= 1, case
        assert new["labelToRailMm"] >= 0.5, case
        if "requestedRulePt" in case:
            assert abs(case["requestedRulePt"] - new["rulePt"]) <= 0.001, case
        if "requestedHeightMm" in case:
            assert new["heightMm"] <= case["requestedHeightMm"] + 0.01, case
    large = [
        case for case in report["cases"]
        if case["theme"] == "shiokaze"
        and case["paper"] == "A4"
        and case.get("requestedRulePt") == 1.5
    ]
    auto = next(case["rc5"] for case in large if "requestedHeightMm" not in case)
    tall = next(case["rc5"] for case in large if case.get("requestedHeightMm") == 240)
    assert abs(tall["heightMm"] - 240) < 0.1, tall
    assert tall["ordinaryRankGapMm"] > auto["ordinaryRankGapMm"] + 0.5, (auto, tall)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", type=Path, required=True, help="Unmodified RC4 development ZIP")
    cli.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    report = run(args.browser, args.baseline)
    accept(report)
    write_json(args.output or ROOT / f"evidence/rc5/merge-themes-{args.browser}.json", report)
