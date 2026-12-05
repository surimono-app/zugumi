"""Exercise actual paper folds in Surimono-sized excerpts, unusual aspect ratios and placement scales."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_folded_papers import specimens
from check_crossing_changes import intersect
from collect_paper_examples import unchanged_meaning
from coverage_geometry import NS, number
from review_print_geometry import route

WINDOWS = [
    ("本文A5", 118, 180, 1.0),
    ("二段組", 84, 232, 1.0),
    ("本文中の挿図", 118, 72, 1.0),
    ("横組みの紙面", 267, 180, 1.0),
    ("横長の帯", 245, 40, 1.0),
    ("縦長の欄", 49, 228, 1.0),
    ("配置倍率80%", 118, 180, 0.8),
    ("配置倍率125%", 118, 180, 1.25),
    ("小さい囲み", 49.5, 48, 1.0),
]


def lengths(svg):
    root = ET.fromstring(svg)
    marker_defs = {m.get("id") for m in root.iter(NS + "marker")}
    rule_bounds = []
    for group in root.findall(f".//{NS}g[@data-edge]"):
        path = group.find(NS + "path")
        pts, runs = route(path)
        for k in ("marker-start", "marker-end"):
            if path.get(k, "none") != "none":
                assert path.get(k)[5:-1] in marker_defs
        rule_bounds.extend(pts)
    w, h = map(float, root.get("viewBox").split()[2:])
    for x, y in rule_bounds:
        assert -0.005 <= x <= w + 0.005 and -0.005 <= y <= h + 0.005
    return (number(root, "width") * 25.4 / 72, number(root, "height") * 25.4 / 72)


def run(engine, output, dist):
    compact_rows = []
    tests = Counter()
    with (
        browser_session(engine=engine, strict=True) as (ctx, env, net),
        clean_consumer(ctx, dist=dist) as page,
    ):
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for key, (kind, source, nodes, edges) in specimens().items():
            if kind not in ("chain", "marked", "fork", "frame", "nested", "cycle"):
                continue
            for name, w, h, scale in WINDOWS:
                paper = {
                    "widthPt": w * 72 / 25.4,
                    "heightPt": h * 72 / 25.4,
                    "plannedScale": scale,
                }
                before = render(
                    page,
                    source,
                    paper=paper,
                    theme="aizuri",
                    mode="view",
                    allowOverflow=True,
                    paperFold="off",
                )
                assert before["ok"], (key, name, before["diagnostics"])
                after = render(
                    page,
                    source,
                    paper=paper,
                    theme="aizuri",
                    mode="view",
                    allowOverflow=True,
                    paperFold="branches",
                    paperFoldWhen="elongated",
                )
                assert after["ok"] and after["source"] == before["source"] == source
                assert unchanged_meaning(after["svg"]) == unchanged_meaning(
                    before["svg"]
                ), (key, name)
                ow, oh = lengths(before["svg"])
                aw, ah = lengths(after["svg"])
                assert after["fits"] == (aw <= w + 0.0003 and ah <= h + 0.0003), (
                    key,
                    name,
                    aw,
                    ah,
                    scale,
                )
                assert not before["fits"] or after["fits"]
                folded = after["layout"].get("fold")
                b = [
                    (x["kind"], x["path"], round(x["effectivePt"], 5))
                    for x in before["placement"]["samples"]
                ]
                a = [
                    (x["kind"], x["path"], round(x["effectivePt"], 5))
                    for x in after["placement"]["samples"]
                ]
                assert sorted(a) == sorted(b), (key, name, "print sizes")
                assert abs(after["placement"]["totalScale"] - scale) < 0.0001
                if folded:
                    assert after["fits"] and len(intersect(after["svg"])) <= len(
                        intersect(before["svg"])
                    )
                else:
                    assert (aw, ah) == (ow, oh), (key, name, "fallback")
                tests["paperPairs"] += 1
                tests["wasFit"] += int(before["fits"])
                tests["nowFits"] += int(after["fits"])
                tests["foldsToFit"] += int(bool(folded) and not before["fits"])
                tests["foldsForBalance"] += int(bool(folded) and before["fits"])
                tests["sameOriginalFits"] += int(not folded and before["fits"])
                tests["bothOverflow"] += int(not after["fits"])
                compact_rows.append(
                    {
                        "case": key,
                        "paper": name,
                        "originalMm": [round(ow, 2), round(oh, 2)],
                        "resultMm": [round(aw, 2), round(ah, 2)],
                        "fold": folded,
                        "fits": after["fits"],
                    }
                )
        assert not net and not errors
    assert (
        tests["foldsToFit"] > 0
        and tests["foldsForBalance"] > 0
        and tests["bothOverflow"] > 0
    )
    write_json(
        output,
        {
            "environment": env,
            "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "totals": dict(tests),
            "windows": WINDOWS,
            "externalRequests": net,
            "pageErrors": errors,
            "records": compact_rows,
        },
    )
    print(engine, dict(tests))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    a = p.parse_args()
    run(a.browser, a.output, a.dist)
