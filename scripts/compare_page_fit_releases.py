"""Compare the same 107 manuscripts at both page sizes; use the recorded, corrected external theme."""

import argparse
import json
from collections import Counter
from pathlib import Path

from browser_env import ROOT, write_json


def read(path):
    return json.loads(path.read_text())


def compare(out, browser):
    historical = ROOT / "evidence/rc10/paper-fit"
    old = read(historical / f"current-{browser}.json")
    seed = read(historical / f"previous-auto-{browser}.json")
    for tag, release in [("rc9", seed), ("rc10", old)]:
        supplement = read(out / f"{tag}-shiokaze-{browser}.json")
        assert release["coreSHA256"] == supplement["coreSHA256"] and set(
            supplement["rows"]
        ) == {"examples-field"}
        release["rows"].update(supplement["rows"])
    new = read(out / f"107-{browser}.json")
    keys = set(old["rows"])
    assert len(keys) == 107 and keys == set(new["rows"]) == set(seed["rows"])
    data = {
        "sources": {
            "rc9": seed["coreSHA256"],
            "rc10": old["coreSHA256"],
            "rc11": new["coreSHA256"],
        },
        "papers": {},
    }
    for paper in ("A4", "A5"):
        releases = {"rc9": seed, "rc10": old, "rc11": new}
        totals = {r: Counter() for r in releases}
        attempts = Counter()
        changes = []
        for key in sorted(keys):
            assert len({r["rows"][key]["sourceSHA256"] for r in releases.values()}) == 1
            example = {
                tag: r["rows"][key]["papers"][paper] for tag, r in releases.items()
            }
            for version, result in example.items():
                totals[version]["inputs"] += 1
                if result["ok"]:
                    totals[version]["rendered"] += 1
                    totals[version]["fits"] += int(result["fits"])
                    q = result["quality"]
                    if q:
                        for measure in ["crossings", "contacts", "bends", "candidates"]:
                            totals[version][measure] += q[measure]
            current = example["rc11"]
            assert current["ok"] and current["themeId"] == new["rows"][key]["themeId"]
            assert current["fits"] == current["quality"]["fits"]
            q = current["quality"]
            assert abs(q["score"] - sum(q["scoreParts"].values())) < 1e-8
            assert q["candidates"] <= (
                2
                if current["nodes"] + current["groups"] > 64 or current["edges"] > 90
                else 7
            )
            assert len([i for i in q["trials"] if i["selected"]]) == 1
            attempts[q["candidates"]] += 1
            previous = example["rc10"]
            if previous["ok"]:
                before = {
                    m: previous["quality"][m]
                    for m in ["crossings", "contacts", "bends", "bodyPt"]
                }
                after = {m: q[m] for m in before}
                if before != after or bool(previous["fits"]) != bool(current["fits"]):
                    changes.append({"id": key, "before": before, "after": after})
        increases = [
            v["id"]
            for v in changes
            if v["after"]["crossings"] > v["before"]["crossings"]
        ]
        data["papers"][paper] = {
            "totals": totals,
            "attemptHistogram": dict(sorted(attempts.items())),
            "increasedCrossings": increases,
            "details": changes,
        }
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir", type=Path, default=ROOT / "evidence/rc11/paper-fit")
    a = p.parse_args()
    results = {b: compare(a.dir, b) for b in ["chromium", "webkit"]}
    write_json(
        a.dir / "summary.json",
        {
            "manuscripts": 107,
            "scope": "One auto-fold render per physical paper per manuscript. Crossings and bends use the print route metrics. Timing is measured separately.",
            "baselineCorrection": "The RC9/RC10 historical auto runs selected sumikei for examples-field, whose catalog theme is shiokaze. For both releases the two sheet sizes for that manuscript were rerun with the shipped JSON theme. All input hashes are matched.",
            "browsers": results,
        },
    )
    cards = {
        b: {
            paper: {k: v for k, v in proof.items() if k != "details"}
            for paper, proof in info["papers"].items()
        }
        for b, info in results.items()
    }
    (a.dir / "summary.js").write_text(
        "globalThis.ZugumiFitSummary="
        + json.dumps(cards, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    for b, r in results.items():
        for k, v in r["papers"].items():
            print(b, k, dict(v["totals"]["rc11"]), v["increasedCrossings"])
