"""Verify the final distribution, independent browser measurements and print-ready files."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from package_runtime import create_runtime
from review_release_inputs import RC9_ZIP_SHA256
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / "evidence/rc11"
SYSTEMS = ROOT / "evidence/rc10/systems"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_browser(engine, bundles, ui):
    core = bundles["dist/zugumi.js"]
    frames = read(OUT / "frames" / f"{engine}.json")
    assert frames["bundleSHA256"] == core
    assert len(frames["cases"]) == 63
    assert all(
        r["ok"] and r["fits"] and not r["diagnostics"] and not r["inkIssues"]
        for r in frames["cases"]
    )
    image = [
        r
        for r in frames["cases"]
        if r["source"] == "framed-sections-RL-28" and r["mode"] == "manual"
    ]
    assert {r["paper"] for r in image} == {"A4", "A5"}
    assert all(
        r["semanticMatch"]
        and not r["crossings"]
        and r["fold"]["lanes"] == 4
        and r["fold"]["style"] == "return"
        and r["checkedTerminals"] == 30
        for r in image
    )
    compound = read(OUT / "compound" / f"{engine}.json")
    assert compound["bundles"]["candidate"] == core and len(compound["cases"]) == 14
    assert all(
        r["after"]["fits"]
        and not any(
            (
                r["inkIssues"],
                r["containmentIssues"],
                r["foreignMarkerHits"],
                r["after"]["diagnostics"],
            )
        )
        for r in compound["cases"]
    )
    native = read(OUT / f"native-{engine}.json")
    assert (
        native["bundleSHA256"] == bundles
        and not native["externalRequests"]
        and len(native["cases"]) == 110
    )
    for r in native["cases"]:
        assert r["auto"]["smallestTextPt"] + 1e-5 >= r["fixed"]["smallestTextPt"]
        assert r["auto"]["considered"] <= 2
        assert r["sourceSHA256"] == sha(
            ROOT / "fixtures/system-design" / (r["name"] + ".mmd")
        )
    conditions = read(OUT / f"conditions-{engine}.json")
    assert (
        conditions["bundleSHA256"] == bundles and conditions["comparisonSHA256"] == ui
    )
    assert conditions["ordinaryMermaid"] and not conditions["externalRequests"]
    reader = read(OUT / f"reader-{engine}.json")
    assert reader["bundleSHA256"] == bundles and reader["fourRows"] == ["A4", "A5"]
    assert reader["nodes"] == 28 and reader["edges"] == 30
    assert not reader["errors"] and not reader["externalRequests"]
    host = read(OUT / f"host-options-{engine}.json")
    assert host["bundleSHA256"] == bundles and host["comparisonSHA256"] == ui
    assert not host["pageErrors"] and not host["externalRequests"]
    corpus = read(OUT / f"corpus-{engine}.json")
    counts = corpus["totals"]
    assert (
        corpus["coreSHA256"] == core
        and not corpus["findings"]
        and not corpus["externalRequests"]
    )
    assert counts["documents"] == counts["generated"] == counts["fit"] == 480
    survey = read(OUT / "paper-fit" / f"107-{engine}.json")
    assert (
        survey["coreSHA256"] == core
        and not survey["externalRequests"]
        and len(survey["rows"]) == 107
    )
    for row in survey["rows"].values():
        for proof in row["papers"].values():
            assert (
                proof["fits"]
                and proof["scale"] == 1
                and proof["themeId"] == row["themeId"]
            )
    editor = read(OUT / "development" / f"editor-{engine}.json")
    assert editor["coreSHA256"] == core and editor["localJapaneseFonts"] == 0
    assert (
        editor["draftRecovery"]
        and editor["svgDownloads"] == len(editor["drawings"]) == 55
        and not editor["externalRequests"]
    )
    workbench = read(OUT / "development" / f"workbench-{engine}.json")
    assert workbench["bundleSHA256"] == core and len(workbench["outputs"]) == 44
    assert not workbench["pageErrors"] and not workbench["externalRequests"]
    system = read(SYSTEMS / f"measurements-{engine}.json")
    assert system["zugumiSHA256"] == core and not system["externalRequests"]
    proofs = [
        p
        for row in system["cases"]
        for paper in row["papers"].values()
        for p in paper.values()
    ]
    assert len(proofs) == 154 and all(not p["outsideLabels"] for p in proofs)
    return {
        "frames": 63,
        "compound": 14,
        "samplePaperConditions": len(proofs),
        "nativeFixedAutoPairs": len(native["cases"]),
        "routingCorpus": counts,
        "paperManuscripts": 107,
        "minimumSystemPaperTextPt": min(p["minTextPt"] for p in proofs),
        "outsideLabels": 0,
    }


def verify(previous=None, runtime=None):
    bundles, ui = bundle_hashes(), comparison_hashes()
    if previous and sha(previous) != RC9_ZIP_SHA256:
        raise ValueError("The baseline must be the original RC9 source archive.")
    core = bundles["dist/zugumi.js"]
    checks = {"previousArchiveSHA256": RC9_ZIP_SHA256}
    for engine in ("chromium", "webkit"):
        checks[engine] = check_browser(engine, bundles, ui)
    distribution = read(OUT / "runtime.json")
    assert (
        distribution["coreSHA256"] == core
        and distribution["previousArchiveSHA256"] == RC9_ZIP_SHA256
    )
    command = read(OUT / "cli-manuscript-options.json")
    assert (
        command["bundleSHA256"] == bundles and command["invalidOptionKeepsPreviousZIP"]
    )
    entry = read(OUT / "kit-entry.json")
    for record in entry.values():
        assert record["entryFileSHA256"] == sha(ROOT / "distribution/open-kit.html")
        assert record["renderedSVGs"] == 2 and not record["externalRequests"]
    photos = read(OUT / "editor-print.json")
    assert photos["bundleSHA256"] == bundles and len(photos["pages"]) == 6
    assert all(
        p["pages"] == 1 and p["searchableCharacters"] > 0 for p in photos["pages"]
    )
    printed = read(SYSTEMS / "printed.json")
    assert printed["zugumiSHA256"] == core and not printed["externalRequests"]
    assert printed["measurementsSHA256"] == sha(SYSTEMS / "measurements-chromium.json")
    for size, book in printed["paper"].items():
        assert (
            len(book["pages"]) == 55
            and sha(SYSTEMS / f"development-{size.lower()}.pdf") == book["sha256"]
        )
    for engine in ("chromium", "webkit"):
        timing = read(OUT / "paper-fit" / f"timing-{engine}.json")
        assert timing["sourceBundles"]["rc11"] == core and not timing["networkRequests"]
        assert timing["rounds"] == 5 and all(
            len(r["rc11"]["samples"]) == 5 for r in timing["cases"].values()
        )
    crossing = read(OUT / "crossing-controls.json")
    assert crossing["sdk"]["RC11"] == core and crossing["inputs"] == 144
    unit = unit_results()
    python = python_checks()
    with TemporaryDirectory() as tmp:
        rebuilt = Path(tmp) / "runtime.zip"
        create_runtime(
            rebuilt, host_mermaid=ROOT / "comparison/vendor/mermaid-12.2.0.min.js"
        )
        assert distribution["runtimeSHA256"] == sha(rebuilt)
        if runtime and sha(runtime) != sha(rebuilt):
            raise ValueError("The delivered runtime differs from the rebuild.")
        runtime_sha = sha(rebuilt)
    target = OUT / "verification.json"
    result = {
        "release": read(ROOT / "package.json")["version"],
        "unit": unit,
        "pythonTests": python,
        "guideLinksChecked": local_links(),
        "browserChecks": checks,
        "runtimeSHA256": runtime_sha,
        "bundleSHA256": bundles,
        "comparisonSHA256": ui,
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
        "reviewFilesSHA256": {
            str(folder.relative_to(ROOT)) + "/" + k: v
            for folder in (
                SYSTEMS,
                ROOT / "engineering",
                ROOT / "fixtures/system-design",
            )
            for k, v in file_manifest(folder).items()
        },
        "engineeringBooks": {k: v["sha256"] for k, v in printed["paper"].items()},
    }
    write_json(target, result)
    print(
        result["release"],
        unit,
        "Python:",
        python,
        "Guide links:",
        result["guideLinksChecked"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--previous", type=Path)
    p.add_argument("--runtime", type=Path)
    args = p.parse_args()
    verify(args.previous, args.runtime)
