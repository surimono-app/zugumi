"""Bind the A4/A5 acceptance tests, PDFs and recipient package to one release."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from package_runtime import create_runtime
from review_release_inputs import RC11_ZIP_SHA256
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks
from verify_rc11 import sha

OUT = ROOT / "evidence/rc12"
PAPERS = {"A4", "A5"}
ENGINES = ("chromium", "webkit")


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def check_browser(engine, bundles):
    core = bundles["dist/zugumi.js"]

    def receipt(name):
        rec = read(name + "-" + engine)
        assert rec["coreSHA256"] == core, name
        assert not rec.get("externalRequests") and not rec.get("pageErrors"), name
        return rec

    cases = receipt("print")["cases"]
    ids = {case["id"] for case in cases}
    assert len(cases) == len(ids) == 67 and len({c["type"] for c in cases}) == 20
    for case in cases:
        assert sha(ROOT / case["path"]) == case["sourceSHA256"]
        assert set(case["papers"]) == PAPERS
        for page in case["papers"].values():
            assert page["ok"] and page["fits"] and page["sourcePreserved"], case["id"]
            assert not any(
                page[k] for k in ("diagnostics", "missing", "outside", "broken")
            )
            assert page["labels"] and page["minPt"] >= 7.49
            assert abs(page["reportedWidthPt"] - page["widthPt"]) < 0.06
            assert abs(page["reportedHeightPt"] - page["heightPt"]) < 0.06
            if page["profile"]:
                assert page["profile"]["considered"] <= 2
    semantic = receipt("semantics")["cases"]
    assert {r["id"] for r in semantic} == {
        c["id"] for c in cases if c["type"] != "flowchart"
    }
    assert all(
        r["ok"]
        and not any(
            r[k] for k in ("missingText", "extraText", "missingLinks", "extraLinks")
        )
        for r in semantic
    )
    assert len(receipt("paint")["cases"]) == 12
    bridge = receipt("bridge")["cases"]
    assert len(bridge) == 10 and all(
        r["sourcePreserved"] and not r["missingMarkerReferences"] for r in bridge
    )

    ui = read("ui/" + engine)
    assert ui["bundles"] == bundles and ui["offline"] and ui["localJapaneseFonts"] == 0
    assert (
        ui["editedSourceRoundTrip"]
        and set(ui["diagrams"]) == set(ui["editorDownloads"]) == ids
    )
    assert all(sha(ROOT / p) == v for p, v in ui["interface"].items())
    assert ui["mobileZoomPx"]["inline"] > 2 * ui["mobileZoomPx"]["sheet"]
    assert all(
        set(p) == PAPERS and all(not d["diagnostics"] for d in p.values())
        for p in ui["diagrams"].values()
    )
    flow = read("flow/ports-adapters-" + engine)
    assert flow["bundles"]["rc12"] == core and not flow["externalRequests"]
    for pair in flow["papers"].values():
        earlier, current = pair["rc11"], pair["rc12"]
        assert (
            earlier["bends"] == 14
            and current["bends"] == current["contacts"] == current["crossings"] == 0
        )
        assert len(current["paths"]) == len(earlier["paths"]) == 6
        assert (
            current["fits"]
            and not current["diagnostics"]
            and current["nodePt"] >= 10.79
        )
    old = read("flow/regression-107")[engine]
    assert (
        old["newSHA256"] == core
        and old["manuscripts"] == 107
        and not old["externalRequests"]
    )
    for paper in old["papers"].values():
        assert paper["fits"] == 107
        assert not any(
            paper[k]
            for k in (
                "increasedCrossings",
                "increasedContacts",
                "increasedBends",
                "lowerPrintedMinimum",
            )
        )
    for name, count, key in (("c4", 4, "cases"), ("symbols", 16, "manuscripts")):
        report = read(name + "/" + engine)
        assert (
            report["coreSHA256"] == core
            and not report["externalRequests"]
            and len(report[key]) == count
        )
    for papers in read("c4/" + engine)["cases"].values():
        assert set(papers) == PAPERS
        for page in papers.values():
            assert page["fits"] and page["relations"] and not page["diagnostics"]
            assert all(h["childClearancePx"] > 0 for h in page["checkedHeadings"])
    for page in read("symbols/" + engine)["manuscripts"]:
        assert page["cylinders"] and page["subroutines"] and page["verifiedTips"] > 0
    for page in flow["foldedRegression"].values():
        assert page["sameCoordinates"] and page["fold"]["lanes"] == 4
        assert page["fold"]["style"] == "return"
    audit = read("c4/boundaries-" + engine)
    assert audit["afterSHA256"] == core and len(audit["cases"]) == 8
    assert all(not r["release"]["issues"] for r in audit["cases"].values())
    corpus = receipt("corpus")
    assert not corpus["findings"]
    assert (
        corpus["totals"]["fit"]
        == corpus["totals"]["generated"]
        == corpus["totals"]["documents"]
        == 480
    )
    coverage = read("coverage-" + engine)
    assert coverage["bundleSHA256"]["zugumi.js"] == core
    assert coverage["manifestSHA256"] == sha(ROOT / "fixtures/coverage/manifest.json")
    assert coverage["totals"]["proofRuns"] == 608 and not coverage["failures"]
    delivery = read("runtime-" + engine)
    assert delivery["archiveSHA256"] == read("runtime")["runtimeSHA256"]
    assert not delivery["externalRequests"] and delivery["outcome"]["bridge"]
    assert all(
        row["sourcePreserved"] and row["terminalLabel"]
        for row in delivery["outcome"]["rows"]
    )
    native = read("native/contract-" + engine)
    assert (
        native["coreSHA256"] == core
        and not native["proof"]["ok"]
        and native["view"]["ok"]
    )
    return {
        "documents": len(ids),
        "paperProofs": 2 * len(ids),
        "declarations": 20,
        "routingCorpus": corpus["totals"],
        "legacyProofRuns": coverage["totals"]["proofRuns"],
        "semanticComparisons": len(semantic),
        "svgDownloads": len(ui["editorDownloads"]),
        "flowRegressionManuscripts": old["manuscripts"],
    }


def verify(previous=None, runtime=None):
    bundles = bundle_hashes()
    core = bundles["dist/zugumi.js"]
    if previous is not None:
        assert sha(previous) == RC11_ZIP_SHA256
    checks = {"previousArchiveSHA256": RC11_ZIP_SHA256}
    for engine in ENGINES:
        checks[engine] = check_browser(engine, bundles)
    for key in (
        "batch",
        "native/capacity-chromium",
        "native/theme-scale-chromium",
        "ui/grouped-28",
        "printed",
        "runtime",
    ):
        assert read(key)["coreSHA256"] == core, key
    assert read("batch")["previousBatchPreserved"]
    batch = read("batch-legacy")
    assert batch["bundleSHA256"] == bundles and batch["failurePreservedPreviousZip"]
    assert batch["oversizedPngRejectedBeforeRaster"] and batch["missingGlyphRejected"]
    harness = read("mac-harness")
    assert harness["assetSHA256"]["dist/zugumi.js"] == core
    assert all(
        not r["externalRequests"] and not r["pageErrors"]
        for r in harness["browsers"].values()
    )
    grouped = read("ui/grouped-28")["pages"]
    assert set(grouped) == PAPERS and all(
        g["nodes"] == g["pdfLabels"] == 28 and g["edges"] == 30
        for g in grouped.values()
    )
    stress = read("native/capacity-chromium")
    attempts = [a for c in stress["cases"] for a in c["attempts"]]
    assert len(attempts) >= 29 and all(
        a["recovery"] == "same-page-match" for a in attempts
    )
    printed = read("printed")
    assert printed["measurementsSHA256"] == sha(OUT / "print-chromium.json")
    assert set(printed["papers"]) == PAPERS
    for size, book in printed["papers"].items():
        assert sha(OUT / f"development-{size}.pdf") == book["sha256"]
        assert len({p["type"] for p in book["pages"]}) == len(book["pages"]) == 20
    dist = read("runtime")
    assert dist["previousArchiveSHA256"] == RC11_ZIP_SHA256
    with TemporaryDirectory() as tmp:
        built = Path(tmp) / "runtime.zip"
        create_runtime(
            built, host_mermaid=ROOT / "comparison/vendor/mermaid-12.2.0.min.js"
        )
        assert sha(built) == dist["runtimeSHA256"]
        if runtime is not None:
            assert sha(runtime) == dist["runtimeSHA256"]
    target = OUT / "verification.json"
    review = (
        "engineering",
        "fixtures/system-design",
        "fixtures/development-formats",
        "fixtures/architecture-levels",
        "evidence/rc10/systems",
    )
    result = {
        "release": json.loads((ROOT / "package.json").read_text())["version"],
        "unit": unit_results(),
        "pythonTests": python_checks(),
        "guideLinksChecked": local_links(),
        "browserChecks": checks,
        "runtimeSHA256": dist["runtimeSHA256"],
        "bundleSHA256": bundles,
        "comparisonSHA256": comparison_hashes(),
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
        "reviewFilesSHA256": {
            d + "/" + k: v for d in review for k, v in file_manifest(ROOT / d).items()
        },
        "engineeringBooks": {k: v["sha256"] for k, v in printed["papers"].items()},
    }
    write_json(target, result)
    print(
        result["release"],
        result["unit"],
        result["pythonTests"],
        result["guideLinksChecked"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--runtime", type=Path)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
