"""Render the frozen routing corpus and compare printed SVG measurements with RC9."""

import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from audit_printed_routes import inspect_revision
from browser_env import ROOT, write_json
from coverage_geometry import require


def differences(rows):
    traded = {
        key: []
        for key in (
            "lostFit",
            "gainedFit",
            "addedCrossings",
            "removedCrossings",
            "addedElbowContacts",
            "removedElbowContacts",
            "moreBends",
            "fewerBends",
            "changedDimensions",
        )
    }
    for item in rows:
        old, new, key = item["before"], item["after"], item["id"]
        for field in ("nodes", "edges", "captions", "markers"):
            require(old[field] == new[field], f"{key} の {field} が変わりました")
        if old["fits"] != new["fits"]:
            traded["gainedFit" if new["fits"] else "lostFit"].append(key)
        for field, more, fewer in (
            ("crossings", "addedCrossings", "removedCrossings"),
            ("bends", "moreBends", "fewerBends"),
            ("elbowContacts", "addedElbowContacts", "removedElbowContacts"),
        ):
            a, b = old[field], new[field]
            if field == "elbowContacts":
                a, b = len(a), len(b)
            if a != b:
                traded[more if b > a else fewer].append(
                    {"id": key, "before": a, "after": b}
                )
        if any(abs(old[k] - new[k]) > 0.002 for k in ("widthMm", "heightMm")):
            traded["changedDimensions"].append(key)
    return traded


def compare(args):
    baseline = ROOT / f"evidence/rc9/generated-{args.browser}.json"
    before = json.loads(baseline.read_text())
    # Hold a single immutable bundle even when a developer rebuilds during the audit.
    with TemporaryDirectory(prefix="zugumi-route-audit-") as temp:
        dist = Path(temp)
        copyfile(args.dist / "zugumi.js", dist / "zugumi.js")
        after, current = inspect_revision(args, "after", dist)
    old = {r["id"]: r["after"] for r in before["rows"]}
    require(
        len(old) == 480
        and before["seed"] == after["seed"]
        and before["sourceSHA256"] == after["sourceSHA256"]
        and old.keys() == current.keys(),
        "RC9とRC10で原稿が異なります",
    )
    require(before["browser"] == after["browser"], "比較用ブラウザーの版が違います")
    after["previous"] = {k: before[k] for k in ("version", "coreSHA256", "totals")}
    after["rows"] = [
        {"id": key, "before": row, "after": current[key]} for key, row in old.items()
    ]
    after["differences"] = differences(after["rows"])
    write_json(
        args.output or ROOT / f"evidence/rc10/generated-{args.browser}.json", after
    )
    print(
        after["coreSHA256"],
        after["totals"],
        {k: len(v) for k, v in after["differences"].items()},
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--proofs", type=Path, help="角の接触を比較する原寸SVGの保存先")
    compare(parser.parse_args())
