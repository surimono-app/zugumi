"""Verify the RC5 review records against the packaged build, tests, proofs and offline controls."""

import json
import subprocess
import sys
import unittest

import fitz
from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from compare_print_engines import verify_page_edges
from field_notes_revision import OUT, accept
from review_print_geometry import RC4_ZIP_SHA256, digest
from verify_candidate import local_links, unit_results

ENGINES = ("chromium", "webkit")


def evidence(name):
    return json.loads((OUT / f"{name}.json").read_text())


def python_checks():
    total = 0
    for pattern in ("test_*.py", "*_test.py"):
        suite = unittest.defaultTestLoader.discover(
            str(ROOT / "tests"), pattern=pattern
        )
        result = unittest.TextTestRunner().run(suite)
        assert result.wasSuccessful() and not result.skipped
        total += result.testsRun
    return total


def verify_paper(core):
    pdf = digest(OUT / "specimens/field-notes-proof.pdf")
    ui = comparison_hashes()
    inputs = bundle_hashes()
    for engine in ENGINES:
        proof = evidence("proof-" + engine)
        assert proof["bundleSHA256"] == core and not proof["externalRequests"]
        for size in ("A4", "A5"):
            item = proof["paper"][size]
            # Compare against the actual published RC4 figure at the same physical scale.
            accept(item["old"], item["new"], item["printedLayout"])
        printed = evidence("printed-ink-" + engine)
        assert printed["coreSHA256"] == core and printed["pdfSHA256"] == pdf
        assert [(p["paper"], p["version"]) for p in printed["pages"]] == [
            ("A5", "rc5"),
            ("A5", "rc4"),
            ("A4", "rc5"),
            ("A4", "rc4"),
        ]
        for row in printed["pages"][::2]:
            assert row["railDeltaMm"] < 0.09 and row["terminalWhiteGapMm"] > 3.5
        for size, record in printed["standalone"].items():
            assert record["sha256"] == digest(OUT / f"specimens/field-notes-{size}.svg")
        height = evidence("ui-height-" + engine)
        assert height["bundleSHA256"] == inputs and height["comparisonSHA256"] == ui
        assert abs(height["stretchedA4Mm"] - 220) < 0.03
        assert [r["plannedScale"] for r in height["hostScales"]] == [
            0.67,
            0.8,
            1.0,
            1.25,
            1.5,
        ]
        assert all(
            height[key]
            for key in ("roundTrip", "oldRecipe", "invalidRecipe", "proofOverflow")
        )
        saved = height["svgDownloads"]
        assert len(saved) == 9
        for case, wanted in (("recoveredA4", 220.3), ("recoveredA5", 171.5)):
            assert abs(saved[case]["exportedHeightMm"] - wanted) < 0.025
        for first, again in (
            ("automaticA4", "unaffectedA4"),
            ("automaticA5", "resetA5"),
            ("manualA5", "restoredA5"),
        ):
            assert saved[first] == saved[again]
        transitions = height["heightAfterSelectionChanges"]
        assert (
            transitions["restoredOriginalFiles"]
            and transitions["beautifulRejectedInProof"]
        )
        for size, wanted in (("A4", 220.3), ("A5", 171.5)):
            assert (
                abs(transitions["beautifulInView"][size]["onPageHeightMm"] - wanted)
                < 0.025
            )
            successful = height["partiallyRejectedSheets"][
                "rejected" + ("A5" if size == "A4" else "A4")
            ]
            assert successful["printCss"] and successful["paper"] == size
            if engine == "chromium":
                assert successful["pdfPages"] == 1
        assert not height["externalRequests"]
        workbench = evidence("workbench-" + engine)
        assert not workbench["pageErrors"] and not workbench["externalRequests"]
        assert (
            workbench["bundleSHA256"] == inputs and workbench["comparisonSHA256"] == ui
        )
        themes = evidence("merge-themes-" + engine)
        assert (
            themes["previousZipSha256"] == RC4_ZIP_SHA256
            and themes["bundleSha256"] == core
        )
        assert len(themes["cases"]) == 26 and not themes["externalRequests"]
        baseline = [
            row
            for row in themes["cases"]
            if "requestedHeightMm" not in row and "rulePt" not in row
        ]
        assert len({(row["theme"], row["paper"]) for row in baseline}) >= 16
        for row in themes["cases"]:
            current = row["rc5"]
            if "diagnostics" in current:
                assert (
                    current["diagnostics"]
                    == row["rc4"]["diagnostics"]
                    == ["paper.overflow"]
                )
            else:
                assert current["railDeltaMm"] < 0.02 and current["labelToRailMm"] > 0.5
    raster = evidence("printed-raster-poppler")
    assert raster["pdfSHA256"] == pdf
    assert raster["comparisonSHA256"] == digest(OUT / "printed-ink-chromium.json")
    assert {(row["page"], row["dpi"]) for row in raster["records"]} == {
        (page, dpi) for page in (1, 2, 3, 4) for dpi in (300, 600)
    }
    for row in raster["records"]:
        assert len(row["measurements"]) == 4
        for measurement in row["measurements"]:
            if row["version"] == "rc5":
                assert measurement["railDeltaMm"] <= 25.4 / row["dpi"]
                assert abs(measurement["terminalWhiteGapMm"] - 3.969) < 0.1
    overlay = evidence("proof-overlay")
    assert overlay["pdfSHA256"] == pdf and overlay["htmlSHA256"] == digest(
        OUT / "field-notes-overlay.html"
    )
    assert overlay["screenshotSHA256"] == digest(OUT / "field-notes-overlay.png")
    for engine in ENGINES:
        assert (
            not overlay["engines"][engine]["externalRequests"]
            and not overlay["engines"][engine]["pageErrors"]
        )
    controls = evidence("height-controls")
    assert inputs == controls["bundleSHA256"] and ui == controls["comparisonSHA256"]
    assert controls["pdfSHA256"] == digest(
        OUT / "specimens/field-notes-custom-height.pdf"
    )
    assert [(r["paper"], r["heightMm"]) for r in controls["printedPages"]] == [
        ("A4", 220),
        ("A5", 172),
    ]
    sweep = evidence("paper-window")
    assert sweep["packageCoreSHA256"] == core
    assert sum(v["tested"] for v in sweep["themes"].values()) == 5043
    assert all(
        v["heightReversals"] == v["widthReversals"] == 0
        for v in sweep["themes"].values()
    )
    body = evidence("body-height")
    assert (
        body["packageCoreSha256"] == core
        and body["currentLayoutSha256"] == sweep["layoutSourceSHA256"]
    )
    assert all(
        v["firstFitHeightMm"]["auto"] == v["firstFitHeightMm"]["rc4"]
        for v in body["widthPresets"].values()
    )
    sheet = evidence("merge-themes-a5")
    assert sheet["bundleSha256"] == core and len(sheet["themes"]) == 8
    assert sheet["pngSha256"] == digest(OUT / "merge-themes-a5.png")
    bench = evidence("engine-comparison-a5")
    assert bench["bundleSHA256"] == inputs and not bench["externalRequests"]
    for name, expected in bench["outputSHA256"].items():
        assert digest(OUT / name) == expected
    for name, expected_pages in (
        ("specimens/field-notes-proof.pdf", 4),
        ("specimens/field-notes-custom-height.pdf", 2),
        ("engine-comparison-a5.pdf", 2),
    ):
        with fitz.open(OUT / name) as book:
            assert len(book) == expected_pages
            for page in book:
                verify_page_edges(page)
    return pdf


def verify_continuous_ui():
    result = {}
    for engine in ENGINES:
        row = evidence("height-soak-" + engine)
        assert (
            row["bundleSHA256"] == bundle_hashes()
            and row["comparisonSHA256"] == comparison_hashes()
        )
        assert row["durationSeconds"] >= 1680 and row["selections"] >= 280
        assert row["supersededPairs"] > 0 and row["activeBlobURLsMatchedEverySelection"]
        assert not row["pageErrors"] and not row["externalRequests"]
        result[engine] = {
            "seconds": row["durationSeconds"],
            "selections": row["selections"],
        }
    return result


def verify_distribution(core):
    inp = evidence("distribution-inputs")
    assert inp["previousArchiveSHA256"] == RC4_ZIP_SHA256 and inp["coreSHA256"] == core
    assert inp["unchangedLicenseFiles"] == 117 and not inp["coreNpmPackages"]
    for name, sha in inp["unchangedSHA256"].items():
        assert digest(ROOT / name) == sha
    fonts = evidence("pdf-fonts")
    expected_pdfs = {
        (p.relative_to(ROOT)).as_posix() for p in (ROOT / "evidence").rglob("*.pdf")
    }
    assert fonts["pdfCount"] == len(fonts["pdfs"]) == len(expected_pdfs)
    assert {r["path"] for r in fonts["pdfs"]} == expected_pdfs
    for item in [*fonts["pdfs"], *fonts["notices"].values()]:
        assert digest(ROOT / item["path"]) == item["sha256"]
    mac = evidence("mac-host-browser")
    for name, sha in mac["assetSHA256"].items():
        assert digest(ROOT / name) == sha
    entry = evidence("kit-entry")
    for engine in ENGINES:
        staged = mac["browsers"][engine]
        assert not staged["pageErrors"] and not staged["externalRequests"]
        assert {r["id"] for r in staged["cases"]} == {
            "a4-100",
            "a4-80",
            "a5-100",
            "a5-80",
            "rejected",
        }
        assert all(
            r["sourcePreserved"] and r["ok"] == (r["id"] != "rejected")
            for r in staged["cases"]
        )
        kit = entry[engine]
        assert kit["entryFileSHA256"] == digest(ROOT / "distribution/open-kit.html")
        assert kit["fieldOverlaySHA256"] == digest(OUT / "field-notes-overlay.html")
        for link, pdf in (
            ("field-book", OUT / "specimens/field-notes-proof.pdf"),
            ("field-engines", OUT / "engine-comparison-a5.pdf"),
        ):
            assert kit["paperLinks"][link]["sha256"] == digest(pdf)
        assert (
            kit["fieldProofSVGs"] == 2
            and kit["cycleProofSVGs"] == 2
            and not kit["externalRequests"]
        )
        runtime = evidence("runtime-" + engine)
        assert (
            runtime["archiveSHA256"] == inp["runtimeSHA256"]
            and not runtime["externalRequests"]
        )
        assert runtime["localNoticeLinks"] > 100
        mounted = runtime["heightThroughHost"]
        assert mounted["nodes"] == mounted["edges"] == 14
        assert mounted["scale"] == 1 and mounted["sourcePreserved"]
        assert abs(mounted["usableMm"] - 220) < 0.025
        assert abs(mounted["drawnMm"] - 220) < 0.025
    return inp["runtimeSHA256"]


def file_manifest(base, exclude=None):
    return {
        file.relative_to(base).as_posix(): digest(file)
        for file in sorted(base.rglob("*"))
        if file.is_file() and file != exclude and "__pycache__" not in file.parts
    }


def verify():
    from verify_rc5_browsers import verify_reports

    version = json.loads((ROOT / "package.json").read_text())["version"]
    assert version == "0.1.0-rc.5"
    core = bundle_hashes()["dist/zugumi.js"]
    pdf = verify_paper(core)
    browsers = verify_reports()
    runtime = verify_distribution(core)
    continuous = verify_continuous_ui()
    unit = unit_results()
    python = python_checks()
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/make_preview_fonts.py"), "--check"],
        check=True,
    )
    links = local_links()
    target = OUT / "verification.json"
    record = {
        "release": version,
        "unit": unit,
        "pythonPassed": python,
        "browserChecks": browsers,
        "heightEndurance": continuous,
        "proofSHA256": pdf,
        "runtimeSHA256": runtime,
        "guideLinksChecked": links,
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
    }
    write_json(target, record)
    print(
        f"{version}: {unit['bunTests']} Bun tests, {python} Python tests, {links} guide links. {len(record['evidenceSHA256'])} evidence files."
    )


if __name__ == "__main__":
    verify()
