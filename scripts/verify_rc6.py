"""Build RC6's acceptance receipt from tests on the files that will be packaged."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from generate_route_manuscripts import cases as generated_cases
from make_coverage_book import manuscripts_zip
from review_print_geometry import RC5_ZIP_SHA256, digest
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / "evidence/rc6"
DOCS = ROOT / "fixtures/coverage"


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def check_corpus(browser, core, manifest):
    hashes = {c["id"]: digest(DOCS / (c["id"] + ".mmd")) for c in manifest}
    old = read("coverage-rc5-" + browser)
    cur = read("coverage-" + browser)
    assert cur["bundleSHA256"]["zugumi.js"] == core
    assert (
        cur["manifestSHA256"] == old["manifestSHA256"] == digest(DOCS / "manifest.json")
    )
    assert old["sourceSHA256"] == cur["sourceSHA256"] == hashes
    for report in (cur, old):
        t = report["totals"]
        assert (
            not report["failures"] and not t["externalRequests"] and t["failures"] == 0
        )
        assert len(report["themes"]) == 8 and set(report["papers"]) == {"A4", "A5"}
        assert {(r["case"], r["theme"], r["paper"]) for r in report["results"]} == {
            (cid, theme, size)
            for cid in hashes
            for theme in report["themes"]
            for size in report["papers"]
        }
        assert t["proofRuns"] == t["fit"] + t["expectedDiagnostics"] == len(hashes) * 16
    assert (
        cur["totals"]["belowFullFrameWhite"] == 0
        and old["totals"]["belowFullFrameWhite"] > 0
    )
    frames = read("frame-" + browser)
    assert (
        frames["coreSHA256"] == core
        and frames["previousArchiveSHA256"] == RC5_ZIP_SHA256
        and not frames["externalRequests"]
    )
    for r in frames["cases"].values():
        assert (
            r["rc6"]["firstMm"] > r["rc5"]["firstMm"] + 1.8
            and min(r["rc6"]["firstMm"], r["rc6"]["lastMm"]) > 3.85
        )
    if browser == "chromium":
        assert frames["fieldProofPdfSHA256"] == digest(OUT / "field-notes-a4-a5.pdf")
    adapters = read("adapters-" + browser)
    assert (
        adapters["coreSHA256"] == core
        and adapters["manifestSHA256"] == cur["manifestSHA256"]
        and adapters["compared"] == 4 * len(hashes)
        and not adapters["externalRequests"]
    )
    spellings = read("spellings-" + browser)
    assert (
        spellings["coreSHA256"] == core
        and spellings["manifestSHA256"] == cur["manifestSHA256"]
        and not spellings["externalRequests"]
    )
    for cid in hashes:
        signatures = [
            r["layoutOrDiagnosticSHA256"]
            for r in spellings["records"]
            if r["case"] == cid
        ]
        assert len(signatures) >= 6 and len(set(signatures)) == 1
    generated = read("generated-" + browser)
    expected_sources = {
        case.key: sha256(case.source.encode()).hexdigest() for case in generated_cases()
    }
    assert generated["actualMermaidSources"] == len(expected_sources) == 480
    assert {r["case"]: r["sourceSHA256"] for r in generated["rows"]} == expected_sources
    candidate = generated["versions"]["rc6"]
    assert candidate["bundleSHA256"] == core and not candidate["findings"]
    assert candidate["summary"]["drawn"] == len(expected_sources)
    assert generated["pairedFit"].get("rc5Only", 0) == 0
    for item in generated["overflowAlternatives"]:
        assert item["completeSvgAtRequestedSizeInViewMode"]
        assert item["proofs"]["A4"]["fits"]
        assert "paper.overflow" in item["proofs"]["A5"]["diagnostics"]
    return {
        **cur["totals"],
        "rc5BelowFullFrameWhite": old["totals"]["belowFullFrameWhite"],
        "crossEngineComparisons": adapters["compared"],
        "editorRepresentations": len(spellings["records"]),
        "generatedManuscripts": generated["actualMermaidSources"],
        "generatedPaperOutcomes": generated["pairedFit"],
    }


def check_book(core, manifest):
    b = read("book")
    pdf = read("pdf-inspection")
    actual = digest(OUT / "specimen-book.pdf")
    assert (
        b["coreSHA256"] == pdf["coreSHA256"] == core
        and b["pdfSHA256"] == pdf["pdfSHA256"] == actual
    )
    assert b["gallerySHA256"] == digest(OUT / "gallery.html") and b[
        "manifestSHA256"
    ] == digest(DOCS / "manifest.json")
    assert [r["id"] for r in b["pages"]] == [c["id"] for c in manifest]
    for r in b["pages"]:
        assert r["sourceSHA256"] == digest(DOCS / (r["id"] + ".mmd")) and r[
            "previewSHA256"
        ] == digest(OUT / "previews" / (r["id"] + ".png"))
    assert pdf["pages"] == len(b["pages"]) and not b["externalRequests"]
    assert all(
        max(abs(v - r["svgWhiteMm"]) for v in r["pdfWhiteMm"]) < 0.125
        for r in pdf["paperInkSamples"]
    )
    ink = read("pdf-drawing-ink")
    assert ink["coreSHA256"] == core and ink["pdfSHA256"] == actual
    assert ink["manifestSHA256"] == b["manifestSHA256"] and not ink["externalRequests"]
    assert ink["drawingPages"] == len(ink["pages"]) == pdf["checkedText"]["diagrams"]
    assert (
        ink["negativeControl"]["rejected"]
        and ink["negativeControl"]["searchableTextPreserved"]
    )
    endpoint = ink["negativeControl"]["singleEndpoint"]
    assert endpoint["rejected"] and endpoint["remainingMarksVerified"] == 14
    assert set(ink["markCounts"]) == {
        "group",
        "node",
        "edge",
        "marker-arrow",
        "marker-circle",
        "marker-cross",
    }
    assert all(
        mark["match"] >= ink["minimumMatchedFraction"]
        for page in ink["pages"]
        for mark in page["marks"]
    )
    gallery = read("generated-gallery")
    assert gallery["coreSHA256"] == core and not gallery["externalRequests"]
    assert gallery["htmlSHA256"] == digest(OUT / "generated-gallery.html")
    assert gallery["htmlBytes"] == (OUT / "generated-gallery.html").stat().st_size
    assert gallery["artworks"] == 483 and gallery["fitAtAssignedPaper"] == 477
    assert gallery["verifiedOriginalMmdFiles"] == gallery["documents"] == 480
    for browser in ("chromium", "webkit"):
        screen = gallery["browsers"][browser]
        assert screen["htmlSHA256"] == gallery["htmlSHA256"]
        assert screen["downloadPayloads"] == 480 and screen["renderedViews"] == 483
        assert (
            screen["withoutJapaneseSystemFonts"] and screen["embeddedFacesLoaded"] == 2
        )
        assert not screen["externalRequests"] and not screen["pageErrors"]
    assert {r["id"]: r["sourceSHA256"] for r in gallery["rows"]} == {
        c.key: sha256(c.source.encode()).hexdigest() for c in generated_cases()
    }
    expected_files = {
        **{
            case["id"]: (DOCS / (case["id"] + ".mmd")).read_bytes() for case in manifest
        },
        **{case.key: case.source.encode() for case in generated_cases()},
    }
    with ZipFile(OUT / "manuscripts.zip") as archive:
        names = [
            PurePosixPath(path) for path in archive.namelist() if path.endswith(".mmd")
        ]
        assert len(names) == len(expected_files) == 518
        assert {path.stem: archive.read(str(path)) for path in names} == expected_files
    with TemporaryDirectory() as tmp:
        reproduced = Path(tmp) / "manuscripts.zip"
        manuscripts_zip(reproduced)
        assert digest(reproduced) == digest(OUT / "manuscripts.zip")
    return actual


def check_ui(browser, runtime, project, ui, manifest):
    lib = read("library-" + browser)
    assert (
        lib["withoutJapaneseSystemFonts"]
        and lib["linkedManuscripts"] == len(manifest)
        and lib["checkedSheets"] == len(manifest) * 2
        and lib["mobileWidth"] == 390
    )
    assert lib["gallerySHA256"] == digest(OUT / "gallery.html")
    for data in (lib, read("ui-height-" + browser), read("workbench-" + browser)):
        assert data["bundleSHA256"] == project and data["comparisonSHA256"] == ui
        assert not data["externalRequests"] and not data.get("pageErrors")
    h = read("ui-height-" + browser)
    assert all(
        h[k] for k in ("oldRecipe", "invalidRecipe", "proofOverflow", "roundTrip")
    )
    matrix = read("font-matrix-" + browser)
    assert (
        matrix["bundleSHA256"] == project
        and matrix["comparisonSHA256"] == ui
        and matrix["selections"] == 480
        and not matrix["otherDifferences"]
    )
    r = read("runtime-" + browser)
    assert (
        r["archiveSHA256"] == runtime
        and not r["externalRequests"]
        and r["heightThroughHost"]
    )
    entry = read("kit-entry")[browser]
    assert entry["entryFileSHA256"] == digest(ROOT / "distribution/open-kit.html")
    assert not entry["externalRequests"] and entry["paperLinks"]["coverage-book"][
        "pages"
    ] == len(manifest)
    for key, filename in (
        ("generated-library", "generated-gallery.html"),
        ("all-manuscripts", "manuscripts.zip"),
        ("field-pages", "field-notes-a4-a5.pdf"),
    ):
        assert entry["paperLinks"][key]["sha256"] == digest(OUT / filename)
    imports = read("portable-generated-" + browser)
    assert imports["bundleSHA256"] == project["dist/zugumi.js"]
    assert imports["current"]["fontDataSHA256"] == ui["comparison/font-data.js"]
    assert all(
        not face["missingInManuscripts"] and not face["affectedManuscripts"]
        for face in imports["current"]["faces"]
    )
    loaded = imports["results"]
    assert (
        loaded["importedManuscripts"]
        == imports["documentsCheckedAgainstBothCmaps"]
        == 480
    )
    assert loaded["japaneseLocalFaces"] == 0 and len(loaded["loadedWebFonts"]) == 2
    assert loaded["formerlyAffectedManuscripts"] == 264
    assert loaded["proofs"] == {"ok": 954, "paper.overflow": 6}
    assert len(loaded["recipes"]) == 5
    return lib["checkedSheets"]


def verify_solver_and_stability(project, ui, manuscripts):
    layout_sha = sha256()
    for path in sorted((ROOT / "src/layout").glob("*.ts")):
        layout_sha.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    pressure = read("frame-pressure")
    assert pressure["candidateLayoutSha256"] == layout_sha.hexdigest()
    for suite in (pressure, pressure["nested"]):
        assert suite["counts"]["paperWindows"] >= 3000 and not suite["regressions"]
    core = project["dist/zugumi.js"]
    place = read("placement-timing")
    assert (
        place["packageCoreSHA256"] == core
        and place["sourceSHA256"]["rc6"] == layout_sha.hexdigest()
    )
    assert place["warmSamplesPerVersionPerCase"] == 128
    for label, samples in (("routing-standard", 360), ("routing-boundaries", 900)):
        routes = read(label)
        assert routes["samples"] == samples
        assert routes["candidate"]["layoutSourceSha256"] == layout_sha.hexdigest()
        assert (
            not routes["regressions"]
            and routes["candidate"]["selfIntersectingEdges"] == 0
        )
    sessions = {}
    for browser in ("chromium", "webkit"):
        paired = read("timing-paired-" + browser)
        assert (
            paired["previousArchiveSHA256"] == RC5_ZIP_SHA256
            and paired["packageCoreSHA256"] == core
            and not paired["externalRequests"]
        )
        assert paired["batches"] == 8 and all(
            item["samples"] == 64 for item in paired["results"].values()
        )
        ongoing = read("session-" + browser)
        assert ongoing["bundleSHA256"] == project and ongoing["comparisonSHA256"] == ui
        assert (
            not ongoing["pageErrors"]
            and not ongoing["externalRequests"]
            and ongoing["withoutJapaneseSystemFonts"]
        )
        outcomes = sorted(
            (r["case"], r["theme"], r["paper"], r["status"] == "fit")
            for r in read("coverage-" + browser)["results"]
        )
        assert (
            ongoing["expectedPaperOutcomesSHA256"]
            == sha256(json.dumps(outcomes).encode()).hexdigest()
        )
        assert ongoing["manifestSHA256"] == digest(DOCS / "manifest.json")
        assert ongoing["minimumMinutes"] >= 30
        assert ongoing["durationSeconds"] >= ongoing["minimumMinutes"] * 60
        assert ongoing["sheets"] == sum(r["sheets"] for r in ongoing["rounds"])
        for r in ongoing["rounds"]:
            assert (
                r["sheets"] == len(manuscripts) * 32
                and r["createdSvgURLs"] - r["revokedSvgURLs"] == r["liveSvgURLs"] <= 2
            )

        sessions[browser] = {
            "minutes": round(ongoing["durationSeconds"] / 60, 2),
            "completeRounds": len(ongoing["rounds"]),
            "sheets": ongoing["sheets"],
            "outcomes": ongoing["outcomes"],
        }
    return sessions


def verify():
    version = json.loads((ROOT / "package.json").read_text())["version"]
    assert version == "0.1.0-rc.6"
    manifest = json.loads((DOCS / "manifest.json").read_text())["cases"]
    assert len(manifest) == len(list(DOCS.glob("*.mmd")))
    project = bundle_hashes()
    ui = comparison_hashes()
    core = project["dist/zugumi.js"]
    license = read("distribution-inputs")
    assert (
        license["previousArchiveSHA256"] == RC5_ZIP_SHA256
        and license["coreSHA256"] == core
        and license["unchangedLicenseFiles"] >= 117
    )
    assert not license["coreNpmPackages"] and not license["bridgeNpmPackages"]
    runtime = license["runtimeSHA256"]
    proof = check_book(core, manifest)
    checks = {"previousArchiveSHA256": RC5_ZIP_SHA256}
    for browser in ("chromium", "webkit"):
        checks[browser] = check_corpus(browser, core, manifest)
        checks[browser]["portableSheets"] = check_ui(
            browser, runtime, project, ui, manifest
        )
    marker = read("terminal-marker-pixels")
    assert (
        marker["bundleSHA256"]["rc6"] == core
        and marker["exampleVisiblePixels"]["rc5"] == 0
        and marker["exampleVisiblePixels"]["rc6"] > 0
    )
    assert (
        marker["exampleGlyphPixelsOverRedStroke"]["rc5"] > 0
        and marker["exampleGlyphPixelsOverRedStroke"]["rc6"] == 0
    )
    diagonal = read("diagonal-marker-pixels")
    assert diagonal["bundleSHA256"]["rc6"] == core
    assert diagonal["example"]["rc5"]["visibleFraction"] < 0.6
    assert diagonal["example"]["rc6"]["visibleFraction"] >= 0.99
    endpoints = [r for r in diagonal["matrix"] if r["version"] == "rc6"]
    assert len({(r["direction"], r["side"], r["marker"]) for r in endpoints}) == 24
    assert all(
        r["shaftTouchesOutline"] and r["visibleFraction"] >= 0.99 for r in endpoints
    )
    overflow = read("overflow-wraps")
    assert overflow["bundleSHA256"] == core and len(overflow["results"]) == 3
    for item in overflow["results"]:
        assert digest(OUT / item["a4Proof"]) == item["a4ProofSHA256"]
        assert min(item["smallestShapeSpanPx"].values()) > item["paperWidthPx"]
    sessions = verify_solver_and_stability(project, ui, manifest)
    host = read("mac-host-browser")
    assert host["assetSHA256"]["dist/zugumi.js"] == core
    gates = unit_results()
    python = python_checks()
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/make_preview_fonts.py"), "--check"],
        check=True,
    )
    target = OUT / "verification.json"
    receipt = {
        "release": version,
        "unit": gates,
        "pythonPassed": python,
        "browserChecks": checks,
        "continuousWorkbench": sessions,
        "runtimeSHA256": runtime,
        "proofSHA256": proof,
        "bundleSHA256": project,
        "comparisonSHA256": ui,
        "guideLinksChecked": local_links(),
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
    }
    write_json(target, receipt)
    print(
        f"{version}, {gates['bunTests']} Bun tests, {python} Python tests, {len(receipt['evidenceSHA256'])} evidence files"
    )
