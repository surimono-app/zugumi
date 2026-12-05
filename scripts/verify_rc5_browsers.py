"""Check the final offline browser records and recompute their reported comparisons."""

import json
import math
from statistics import median

from PIL import Image

from benchmark import summarize
from browser_env import ROOT, bundle_hashes, comparison_hashes
from review_print_geometry import RC4_ZIP_SHA256, digest
import verify_rc3 as rc3
import verify_rc4 as rc4

EVIDENCE = ROOT / "evidence/rc5"
HISTORY = ROOT / "evidence/rc4"
# SHA-256 of the verification file in the published, independently pinned RC4 ZIP.
HISTORY_SHA = "a50a2a204356e4de2a23a6ecd18d2805eb67216ee15073d82aedd0df9f893d93"
VERSIONS = ("rc4", "rc5")


def read(name):
    return json.loads((EVIDENCE / f"{name}.json").read_text())


def prior(name, inventory):
    path = HISTORY / f"{name}.json"
    assert digest(path) == inventory[path.name], path.name
    return json.loads(path.read_text())


def font_outcomes(report):
    result = {}
    for row in report["matrix"]:
        for environment in ("installed", "portable"):
            key = (row["selection"], environment)
            assert key not in result
            outcome = report["outcomes"][row[environment]]
            result[key] = (outcome["accepted"], outcome["canSave"])
    return result


def check_browser(engine, bundles, ui, history):
    core = bundles["dist/zugumi.js"]
    api = read(f"api-{engine}")
    rc4.browser_id(api, engine)
    rc3.check_hashes(api, bundles, ui)
    assert len({r["name"] for r in api["checks"]}) == len(api["checks"]) >= 26
    assert not api["networkRequests"] and all(r["pass"] for r in api["checks"])

    corpus = read(f"corpus-{engine}")
    rc4.browser_id(corpus, engine)
    samples = rc3.corpus_results(engine, bundles, corpus)
    cycles = read(f"cycles-{engine}")
    rc4.browser_id(cycles, engine)
    cyclic_count = rc3.verify_cycles(engine, bundles, cycles)
    with Image.open(EVIDENCE / f"cycles-{engine}.png") as image:
        image.verify()
    host = rc4.roundtrip(engine, bundles, read(f"host-{engine}"))
    pixels = rc4.upstream_pixels(
        engine, core, read(f"upstream-pixels-{engine}"), previous_sha=RC4_ZIP_SHA256
    )

    portable = read(f"portable-fonts-{engine}")
    rc4.browser_id(portable, engine)
    rc3.check_hashes(portable, bundles, ui)
    assert not portable["externalRequests"] and portable["systemJapaneseFonts"] == 0
    assert portable["viewSVGs"] == portable["printBookProofSVGs"] == 2
    reopened = portable["reopenedSVG"]
    assert reopened["endLabel"] == 1 and reopened["matchingTextElements"] >= 19
    assert reopened["maximumTextBoxDifferenceSvgUnits"] <= 0.5

    matrix = read(f"font-matrix-{engine}")
    sheet_count = rc4.font_matrix(engine, bundles, ui, matrix)
    old = font_outcomes(prior(f"font-matrix-{engine}", history))
    new = font_outcomes(matrix)
    assert old.keys() == new.keys() and len(new) == sheet_count * 2
    regressions = [key for key in old if any(
        was and not now for was, now in zip(old[key], new[key], strict=True)
    )]
    assert not regressions, regressions

    timing = read(f"timing-{engine}")
    rc4.timing(engine, core, timing, previous_sha=RC4_ZIP_SHA256, versions=VERSIONS)
    assert timing["rounds"] == 4 and timing["warmSamplesPerCase"] == 24
    for size, height in (("A4", 220), ("A5", 172)):
        row = timing["customHeightRC5"][size]
        assert row["requestedHeightMm"] == height and abs(row["renderedHeightMm"] - height) <= 0.05
        assert len(row["warmMs"]) == 24 and all(t > 0 and math.isfinite(t) for t in row["warmMs"])
        assert row["summary"] == summarize(row["warmMs"])
    return {
        "apiChecks": len(api["checks"]),
        "corpus": samples,
        "cyclicProofs": cyclic_count,
        "host": host,
        "identicalUpstreamImages": pixels,
        "fontSheets": len(new),
        "fontOutcomeChangesSinceRC4": sum(old[k] != new[k] for k in old),
        "fontOutcomeRegressions": 0,
        "fontEnvironmentDifferences": matrix["nativeInkWidthOnly"],
        "zeroLocalJapaneseFonts": {
            "proofSVGs": portable["printBookProofSVGs"],
            "restoredTextRuns": reopened["matchingTextElements"],
        },
        "customHeightMediansMs": {
            s: r["summary"]["medianMs"] for s, r in timing["customHeightRC5"].items()
        },
        "timing": [
            {"case": r["scenario"], "version": r["version"], **r["summary"]}
            for r in timing["rows"]
        ],
    }


def routing(core, history):
    current_hash = rc4.tree(ROOT / "src/layout", (ROOT / "src/layout").glob("*.ts"))
    stats = {}
    for suite, previous, count in (
        ("standard", "routing-corpus", 360),
        ("boundaries", "routing-boundaries", 900),
    ):
        run = read(f"routing-{suite}")
        old = prior(previous, history)
        assert run["generatorSHA256"] == digest(ROOT / "scripts/compare-routing-corpus.ts")
        assert run["previousArchiveSHA256"] == RC4_ZIP_SHA256 and run["coreSHA256"] == core
        assert run["samples"] == old["samples"] == count and run["corpusSha256"] == old["corpusSha256"]
        assert run["baseline"] == old["candidate"]
        assert run["candidate"]["layoutSourceSha256"] == current_hash
        assert not run["regressions"] and run["candidate"]["selfIntersectingEdges"] == 0
        for field in ("placement", "paperFit"):
            assert sum(run[field].values()) == count and run[field]["baselineOnly"] == 0
        stats[suite] = {
            "samples": count, "baseline": run["baseline"], "candidate": run["candidate"],
            "placement": run["placement"], "paperFit": run["paperFit"],
        }
    return stats


def placement(core, suites):
    r = read("placement-timing")
    standard = suites["standard"]
    assert r["packageCoreSHA256"] == core and r["previousArchiveSHA256"] == RC4_ZIP_SHA256
    assert r["sourceSHA256"] == {
        "rc4": standard["baseline"]["layoutSourceSha256"],
        "rc5": standard["candidate"]["layoutSourceSha256"],
    }
    rc4.disk_files(ROOT, r["inputFilesSHA256"])
    assert r["warmSamplesPerVersionPerCase"] == 128 == r["rounds"] * r["pairsPerRound"]
    end_to_end = {
        (x["scenario"], x["version"]): x for x in read("timing-webkit")["rows"]
    }
    names = {"field-notes-A5", "retry-48", "chain-120"}
    assert len(r["scenarios"]) == len(names) and {s["scenario"] for s in r["scenarios"]} == names
    result = {}
    for row in r["scenarios"]:
        blocks = row["rawMs"]
        assert len(blocks) == r["rounds"]
        assert all(len(b[v]) == r["pairsPerRound"] for b in blocks for v in VERSIONS)
        raw = {v: [t for b in blocks for t in b[v]] for v in VERSIONS}
        for version, values in raw.items():
            ordered = sorted(values)
            recorded = row[version]
            assert all(t > 0 and math.isfinite(t) for t in ordered)
            assert abs(recorded["p50Ms"] - median(ordered)) <= 0.0011
            assert abs(recorded["p95Ms"] - ordered[math.ceil(0.95 * len(ordered)) - 1]) <= 0.0011
            ref = end_to_end[row["scenario"], version]
            assert ref["sourceSHA256"] == row["sourceSHA256"]
            assert {"version": version, **ref["summary"]} in row["webkitRenderDiagram"]
        changes = [b - a for a, b in zip(raw["rc4"], raw["rc5"], strict=True)]
        assert abs(row["pairedDeltaMs"]["p50Ms"] - median(changes)) <= 0.002
        result[row["scenario"]] = {
            "rc4MedianMs": row["rc4"]["p50Ms"],
            "rc5MedianMs": row["rc5"]["p50Ms"],
            "pairedMedianDeltaMs": row["pairedDeltaMs"]["p50Ms"],
        }
    return result


def same_document(core):
    sample = read("timing-paired-chromium")
    rc4.browser_id(sample, "chromium")
    assert not sample["externalRequests"] and sample["packageCoreSHA256"] == core
    assert sample["previousArchiveSHA256"] == RC4_ZIP_SHA256
    assert set(sample["results"]) == {"retry-48", "chain-120"}
    summary = {}
    for name, row in sample["results"].items():
        pairs = row["pairsMs"]
        assert len(pairs) == row["samples"] == 24
        assert all(len(pair) == 2 and all(t > 0 and math.isfinite(t) for t in pair) for pair in pairs)
        for index, version in enumerate(VERSIONS):
            assert row[version] == summarize([pair[index] for pair in pairs])
        assert row["pairedDeltaMs"] == summarize([b - a for a, b in pairs])
        summary[name] = {v: row[v] for v in (*VERSIONS, "pairedDeltaMs")}
    return summary


def verify_reports():
    """Return a checked release summary. All final records must already exist."""
    if not __debug__:
        raise RuntimeError("検査のため、Pythonの最適化オプションを外してください。")
    previous = HISTORY / "verification.json"
    assert digest(previous) == HISTORY_SHA
    history = json.loads(previous.read_text())["evidenceSHA256"]
    bundles, ui = bundle_hashes(), comparison_hashes()
    core = bundles["dist/zugumi.js"]
    browsers = {engine: check_browser(engine, bundles, ui, history) for engine in rc3.BROWSERS}
    suites = routing(core, history)
    return {
        "coreSHA256": core,
        "previousArchiveSHA256": RC4_ZIP_SHA256,
        "browsers": browsers,
        "totals": {
            "corpus": sum(r["corpus"]["cases"] for r in browsers.values()),
            "identicalUpstreamImages": sum(r["identicalUpstreamImages"] for r in browsers.values()),
            "fontSheets": sum(r["fontSheets"] for r in browsers.values()),
            "syntheticGraphs": sum(s["samples"] for s in suites.values()),
        },
        "routing": suites,
        "placement": placement(core, suites),
        "sameDocumentChromium": same_document(core),
    }


if __name__ == "__main__":
    print(json.dumps(verify_reports(), ensure_ascii=False, indent=2))
