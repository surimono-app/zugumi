"""Check the same authored documents through both comparison engines and the shipped RC5 bundle."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL
from review_print_geometry import RC5_ZIP_SHA256, baseline_dist, digest, NS

SOURCE = ROOT / "fixtures/coverage"


def normalized(s):
    return "".join(s.split())


def observation(result, case, source):
    assert result["source"] == source
    codes = [s["code"] for s in result["diagnostics"]]
    if not result["ok"]:
        assert codes and "svg" not in result
        return {"ok": False, "codes": codes}
    root = ET.fromstring(result["svg"])
    assert len(root.get("viewBox").split()) == 4
    groups = Counter()
    nodes = Counter()
    labels = Counter()
    edges = 0
    for item in root.iter():
        if item.tag == NS + "text":
            role = item.get("data-zg-role")
            text = normalized("".join(item.itertext()))
            if role == "group":
                groups[text] += 1
            if role == "node":
                nodes[text] += 1
            labels[text] += 1
        if item.get("data-zg-rule") == "edge":
            edges += 1
    if "nodes" in case:
        expected = Counter(normalized(n["label"]) for n in case["nodes"])
        assert nodes == expected, (case["id"], nodes, expected)
        assert groups == Counter(normalized(g["label"]) for g in case["groups"]), (
            case["id"],
            groups,
        )
        assert edges == len(case["edges"]), (case["id"], edges, len(case["edges"]))
        edge_labels = Counter(
            normalized(e["label"]) for e in case["edges"] if e["label"]
        )
        assert not (edge_labels - labels), (case["id"], edge_labels, labels)
    return {
        "ok": True,
        "codes": codes,
        "nodes": dict(nodes),
        "groups": dict(groups),
        "edgeCount": edges,
        "texts": dict(sorted(labels.items())),
    }


def run(archive, browser, out):
    cases = json.loads((SOURCE / "manifest.json").read_text())["cases"]
    records = {}
    with (
        TemporaryDirectory() as tmp,
        browser_session(engine=browser, strict=True) as (ctx, env, net),
    ):
        baseline_dist(archive, Path(tmp), RC5_ZIP_SHA256)
        for ver, dist in (("rc5", Path(tmp)), ("rc6", ROOT / "dist")):
            with clean_consumer(ctx, dist=dist) as page:
                for c in cases:
                    s = (SOURCE / (c["id"] + ".mmd")).read_text()
                    for engine in ("mermaid", "beautiful"):
                        for paper in ("A5", "A4"):
                            key = "/".join((c["id"], engine, paper))
                            r = render(page, s, engine, EXTERNAL, paper, mode="view")
                            records.setdefault(key, {})[ver] = observation(r, c, s)
        for key, record in records.items():
            assert record["rc5"] == record["rc6"], (key, record)
        assert not net
        compact = [{"case": key, **r["rc6"]} for key, r in records.items()]
        write_json(
            out,
            {
                "coreSHA256": digest(ROOT / "dist/zugumi.js"),
                "manifestSHA256": digest(SOURCE / "manifest.json"),
                "previousArchiveSHA256": RC5_ZIP_SHA256,
                "browser": env[browser],
                "compared": len(records),
                "accepted": sum(r["ok"] for r in compact),
                "outcomes": compact,
                "externalRequests": net,
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.previous, a.browser, a.output)
