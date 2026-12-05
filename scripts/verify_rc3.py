"""Reconcile RC3 browser, CLI, print and commercial-delivery evidence with the shipping bytes."""

from collections import Counter
from hashlib import sha256
from itertools import combinations, pairwise, product
from math import isclose
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import fitz

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from corpus import CASES, THEMES
from cycle_browser_checks import CASES as CYCLE_CASES, EDGE_INK_SOURCE
from package_runtime import create_runtime

EVIDENCE = ROOT / "evidence/rc3"
MERMAID = "comparison/vendor/mermaid-12.2.0.min.js"
BROWSERS = ("chromium", "webkit")


def read(name):
    return json.loads((EVIDENCE / name).read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_hashes(report, bundle, ui=None):
    assert report["bundleSHA256"] == bundle, "Current JS differs from recorded build"
    if ui is not None:
        assert report["comparisonSHA256"] == ui, (
            "Comparison screen differs from recorded build"
        )


def corpus_results(engine, bundle, report=None):
    if report is None:
        report = read(f"corpus-{engine}.json")
    check_hashes(report, bundle)
    matrix = report["matrix"]
    combinations = set(
        product(CASES, ("print", "mermaid", "beautiful"), THEMES, ("A4", "A5"))
    )
    assert (
        len(matrix) == len(combinations) == report["checks"] == report["passed"] == 480
    )
    seen = {(row["source"], row["engine"], row["theme"], row["size"]) for row in matrix}
    assert seen == combinations and report["networkRequests"] == []
    assert all(
        row["pass"]
        and (
            row["rendered"]
            == (row["source"] != "semicolon" or row["engine"] != "beautiful")
        )
        for row in matrix
    )
    assert all(
        row["fits"]
        for row in matrix
        if row["engine"] == "print" and row["source"] in ("cycle", "proof-loop")
    )
    return {
        "cases": len(matrix),
        "svg": sum(row["rendered"] for row in matrix),
        "intendedRefusals": sum(not row["rendered"] for row in matrix),
    }


def gallery(bundle):
    book = read("gallery/manifest.json")
    check_hashes(book, bundle)
    prefix = EVIDENCE / "gallery"
    assert book["pdfSHA256"] == digest(prefix / "themes-a5.pdf")
    assert book["sourceSHA256"] == digest(ROOT / "fixtures/corpus/proof-loop.mmd")
    assert not book["externalRequests"] and len(book["pages"]) == 10
    with fitz.open(prefix / "themes-a5.pdf") as doc:
        assert len(doc) == 10 and len(doc.get_toc()) == 10
        for row, page in zip(book["pages"], doc, strict=True):
            assert row["svgSHA256"] == digest(prefix / (row["id"] + ".svg"))
            assert (prefix / (row["id"] + ".png")).stat().st_size > 1000
            content = "".join(page.get_text().split())
            assert all(
                label in content
                for label in (row["name"], "再読", "差し戻す", "原稿を整える", "出稿")
            )
            assert all(
                abs(v * 25.4 / 72 - m) < 0.7 for v, m in zip(page.rect[2:], (148, 210))
            )
            assert abs(row["rulePt"] - row["measuredPDF"]["minimumRulePt"]) <= 0.015
    assert {x["theme"] for x in book["pages"]} == set(THEMES)
    for engine in BROWSERS:
        suffix = "" if engine == "chromium" else "-webkit"
        portable = read(f"gallery/portable-check{suffix}.json")
        assert portable["engine"] == engine and portable["systemJapaneseFonts"] == 0
        assert (
            portable["pdfSHA256"] == book["pdfSHA256"]
            and not portable["externalRequests"]
        )
        for path, checksum in portable["assetsSHA256"].items():
            assert digest(ROOT / path) == checksum, path
        for expected, actual in zip(book["pages"], portable["pages"], strict=True):
            assert (
                actual["id"] == expected["id"]
                and actual["svgSHA256"] == expected["svgSHA256"]
            )
            assert min(actual["textMarginsMm"]) >= 14.7
            assert all(
                row["loaded"] and row["distinct"] == row["sampled"] >= 2
                for row in actual["raster"]
            )
        assert all(
            row["loaded"] and not row["missing"] for row in portable["catalogue"]
        )
        assert (
            digest(prefix / f"portable-shiokaze{suffix}.png") == portable["pngSHA256"]
        )
    entries = read("entry.json")
    for engine in BROWSERS:
        entry = entries[engine]
        assert entry["entryFileSHA256"] == digest(ROOT / "distribution/open-kit.html")
        assert entry["localJapaneseFonts"] == 0 and not entry["externalRequests"]
        assert (
            entry["cycleProofSVGs"] == entry["renderedSVGs"] == 2
            and entry["galleryCards"] == 10
        )
        assert entry["paperLinks"]["cycle-book"]["sha256"] == book["pdfSHA256"]
        assert {
            label: details["pages"] for label, details in entry["paperLinks"].items()
        } == {"paper-sample": 2, "all-samples": 24, "cycle-book": 10}
    return {
        "a5Pages": 10,
        "themes": len(THEMES),
        "adjustmentExamples": 2,
        "pdfSHA256": book["pdfSHA256"],
    }


def verify_cycles(engine, bundle, cycles=None):
    if cycles is None:
        cycles = read(f"cycles-{engine}.json")
    assert cycles["bundles"] == bundle and cycles["environment"]["engine"] == engine
    assert not cycles["networkRequests"] and cycles["paperMode"] == "proof"
    expected = {
        (name, paper): (sha256(source.encode()).hexdigest(), len(edges))
        for name, source, edges, _ in CYCLE_CASES
        for paper in ("A4", "A5")
    }
    actual = {
        (row["case"], row["paper"]): (row["sourceSha256"], row["edges"])
        for row in cycles["cases"]
    }
    assert len(cycles["cases"]) == len(expected) == 22 and actual == expected
    assert set(cycles["identicalRepeatLayouts"]) == {"dense", "groups", "long"}
    refusals = {row["case"]: row["codes"] for row in cycles["refusals"]}
    assert refusals == {
        "too-tall": ["paper.overflow"],
        "syntax-error": ["syntax-error"],
        "group-endpoint": ["unsupported-edge"],
    }
    ink = cycles["outerEdgeInk"]
    assert ink["sourceSha256"] == sha256(EDGE_INK_SOURCE.encode()).hexdigest()
    assert ink["finishedRulePt"] == 1.1 and ink["finishedHeavyPt"] == 2.2
    assert ink["edgeFinishes"] == ["native", "round", "bevel"]
    assert ink["checkedPaths"] == 18
    load = cycles["edgeLoad"]
    assert Counter((r["sourceEdges"], r["mode"]) for r in load) == Counter(
        [
            (80, "proof"),
            (80, "view"),
            (500, "view"),
            (501, "view"),
            (600, "proof"),
            (600, "view"),
        ]
    )
    for r in load:
        count, mode = r["sourceEdges"], r["mode"]
        rendered = count <= 500 and mode == "view"
        reason = "source-edge-limit" if count > 500 else "paper.overflow"
        assert r["ok"] == r["svgPresent"] == rendered and r["sourcePreserved"]
        assert r["layoutEdges"] == r["svgEdges"] == (count if rendered else 0)
        assert {d["code"] for d in r["diagnostics"]} == {reason}
    return len(cycles["cases"])


def verify_appearance(engine, bundle):
    art = read(f"appearance-{engine}.json")
    assert art["browser"] == engine and not art["externalRequests"]
    assert art["testedBundleSha256"] == bundle["dist/zugumi.js"]
    assert art["sourceSha256"] == digest(ROOT / "fixtures/themes/editorial-check.mmd")
    rows = art["cases"]
    engines = ("print", "mermaid", "beautiful")
    themes = ("aizuri", "wakaba", "benigara", "senmei")
    assert len(rows) == 40
    base = [r for r in rows if not r.get("control") and not r.get("paper")]
    assert Counter((r["theme"], r["engine"]) for r in base) == Counter(
        product(themes, engines)
    )
    assert all(
        r["nodes"] == 4 and r["edges"] == r["arrowheads"] == 3 and r["dottedEdges"] == 1
        for r in base
    )
    papers = [r for r in rows if r.get("paper")]
    assert Counter((r["theme"], r["paper"]) for r in papers) == Counter(
        product(themes, ("A4", "A5"))
    )
    assert all(r["engine"] == "print" and r["fixture"] == "field-notes" for r in papers)
    settings = [r for r in rows if r.get("control")]
    repeated = (
        "author",
        "heavy-round-dashes",
        "dark-box",
        "layered-author-styles",
        "80-percent-placement",
    )
    singles = ("標準", "細罫と小さな余白", "太罫と広い余白", "#777777", "#767676")
    controls = set(product(engines, repeated)) | {("print", name) for name in singles}
    assert Counter((r["engine"], r["control"]) for r in settings) == Counter(controls)
    for row in settings:
        if row["control"] in ("dark-box", "layered-author-styles"):
            warning = row["warning"]
            assert warning["code"] == "appearance.low-contrast"
            assert 1 <= warning["actual"] < warning["expected"] == 4.5
        if row["control"] in ("#777777", "#767676"):
            assert row["warning"] == (row["actualRatio"] < 4.5)
        if row["control"] == "heavy-round-dashes":
            assert row["edgeFinish"] == "round" and row["dottedEdges"] == 1
            assert row["clearGapPx"] > 0
    rejection = art["expectedProofRejection"]
    assert rejection["requestedRulePt"] == 0.3
    diagnostics = rejection["diagnostics"]
    assert {d["path"] for d in diagnostics} == {
        "svg.rule." + name
        for name in (
            "desk",
            "draft",
            "proof",
            "press",
            "revise",
            "L_proof_press_0",
            "L_proof_revise_0",
        )
    }
    assert all(
        d["code"] == "paper.below-minimum"
        and d["actual"] == 0.3
        and d["expected"] == 0.5
        for d in diagnostics
    )
    return len(rows)


def route_intersections(points):
    """Count contacts on nonadjacent closed segments of an orthogonal path."""
    segments = list(pairwise(points))
    hits = []
    for (i, (a, b)), (j, (c, d)) in combinations(enumerate(segments, 1), 2):
        if j == i + 1:
            continue
        region = {}
        for axis in ("x", "y"):
            low = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
            high = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
            if high < low:
                break
            region[axis] = low
        else:
            hits.append({"segmentIndexes": [i, j], **region})
    return hits


def verify_route_regressions(bundle):
    cross = read("return-route-regression.json")
    ink = read("outer-edge-regression.json")
    for record, old_sha in (
        (cross, "05ce1d53199353c78663d392be67e6bab50942d18badef77d7c9434287929141"),
        (ink, "76d230827c127f7a0c83e3f7e77ca6893ad8f00d273a10dad724bb2bbda9cdac"),
    ):
        assert (record["paper"], record["mode"], record["theme"]) == (
            "A5",
            "proof",
            "sumikei",
        )
        assert record["before"]["sha256"] == old_sha
        assert record["after"]["sha256"] == bundle["dist/zugumi.js"]
        assert not record["externalRequests"]
    source = next(text for name, text, _, _ in CYCLE_CASES if name == "grid-cross")
    assert [line.strip() for line in source.splitlines()] == cross[
        "source"
    ].splitlines()
    assert sha256(cross["source"].encode()).hexdigest() == cross["sourceSha256"]
    for phase, count in (("before", 2), ("after", 0)):
        row = cross[phase]
        assert row["fits"] and row["edge"] == "L_n4_n4_0"
        points = row["points"]
        assert len(points) >= 4
        assert all(
            (a["x"] == b["x"]) != (a["y"] == b["y"]) for a, b in pairwise(points)
        )
        assert route_intersections(points) == row["intersections"]
        assert len(row["intersections"]) == count
    assert ink["source"] == EDGE_INK_SOURCE
    assert ink["appearance"] == {"rulePt": 1.1, "paddingPt": 3}
    for phase in ("before", "after"):
        row = ink[phase]
        (x, y1), (xx, y2) = row["segment"]
        width = row["finishedStrokeCssPx"]
        left = x - width / 2
        clipped = max(0, row["viewBox"][0] - left)
        assert row["proofOk"] and row["fits"] and row["edge"] == "L_n4_n5_0"
        assert x == xx and y1 != y2 and isclose(width, 2.2 * 96 / 72, abs_tol=0.00001)
        assert isclose(left, row["inkLeftCssPx"], abs_tol=0.00001)
        assert isclose(clipped, row["clippedCssPx"], abs_tol=0.00001)
        assert isclose(width - clipped, row["visibleStrokeCssPx"], abs_tol=0.00001)
    assert ink["before"]["clippedCssPx"] > 0.46 and ink["after"]["clippedCssPx"] == 0
    return {
        "selfCrossingsBefore": len(cross["before"]["intersections"]),
        "selfCrossingsAfter": len(cross["after"]["intersections"]),
        "clippedBeforeCssPx": ink["before"]["clippedCssPx"],
        "clippedAfterCssPx": ink["after"]["clippedCssPx"],
        "pngSHA256": {
            name: digest(EVIDENCE / name)
            for name in ("return-route-before-after.png", "outer-edge-before-after.png")
        },
    }


def browser_results(engine, bundle, ui):
    walk = read(f"walk-{engine}.json")
    check_hashes(walk, bundle, ui)
    assert walk["selectorCombinations"] == 480 and walk["completedSelections"] >= 480
    assert (
        walk["sheetResults"] == 2 * walk["completedSelections"]
        and not walk["pageErrors"]
        and not walk["externalRequests"]
    )
    assert (
        walk["blobURLMatchesDisplayedSheets"] and walk["sourceHeadingAndDownloadMatch"]
    )
    sweep = read(f"selector-sweep-{engine}.json")
    check_hashes(sweep, bundle, ui)
    assert sweep["completedSelections"] == sweep["selectorCombinations"] == 480
    assert not sweep["externalRequests"] and not sweep["pageErrors"]
    assert sweep["sheetResults"] == 960 and sweep["pauseBetweenSelectionsMs"] == 0
    fonts = read(f"font-matrix-{engine}.json")
    check_hashes(fonts, bundle, ui)
    assert (
        fonts["selections"] == 480
        and len(fonts["matrix"]) == fonts["sheetsPerEnvironment"] == 960
    )
    assert (
        not fonts["otherDifferences"]
        and len(fonts["nativeInkWidthOnly"]) == fonts["differentSheets"]
        and all(
            not row["outlineOrAdvanceDifferences"]
            for row in fonts["fontShapes"].values()
        )
    )
    for field in ("systemFontsInstalled", "systemJapaneseFontsAbsent"):
        assert not fonts[field]["issues"] and not fonts[field]["externalRequests"]
    assert fonts["systemJapaneseFontsAbsent"]["systemJapaneseFontconfigFaces"] == 0
    cycle_count = verify_cycles(engine, bundle)
    appearance_count = verify_appearance(engine, bundle)
    bench = read(f"performance-{engine}.json")
    check_hashes(bench, bundle)
    assert (
        bench["sessions"] >= 3
        and bench["warmSamplesPerCase"] >= 30
        and not bench["externalRequests"]
    )
    assert len(bench["matrix"]) == 9
    for row in bench["matrix"]:
        assert (
            len(row["samplesMs"]) == bench["warmSamplesPerCase"]
            and row["warm"]["minMs"] > 0
        )
    host = read(f"host-{engine}.json")
    check_hashes(host, bundle, ui)
    assert (
        host["checks"]
        and not host["networkRequests"]
        and all(row["pass"] for row in host["checks"])
    )
    adapters = read(f"adapters-{engine}.json")
    assert (
        adapters["static_svg_assertions"] >= 32
        and adapters["adapter_assertions"] >= 159
    )
    assert not adapters["external_requests"] and all(
        adapters["sha256"][name] == sha for name, sha in bundle.items()
    )
    edit = read(f"workbench-{engine}.json")
    check_hashes(edit, bundle, ui)
    assert (
        len(edit["cases"]) == 9
        and not edit["pageErrors"]
        and not edit["externalRequests"]
    )
    timing = read(f"workbench/timing-{engine}.json")
    visual = read(f"workbench/visual-{engine}.json")
    mixed = read(f"workbench/mixed-{engine}.json")
    for report in (timing, visual, mixed):
        check_hashes(report, bundle, ui)
        assert not report["externalRequests"]
    typing = timing["typing"]
    assert (
        typing["events"] == 400 and typing["renders"] == typing["svgAllocations"] == 0
    )
    assert typing["liveSVG"] == 2 and len(timing["render"]["samplesMs"]) == 12
    assert (
        timing["delayedFileKeptNewerInput"]
        and timing["metaEnterAppliedAfterIMEComposition"]
    )
    assert mixed["unusedWebFaceExcluded"] and mixed["embedded"] == "Noto Sans CJK JP"
    assert len(visual["screenshots"]) == 3 and all(
        (EVIDENCE / "workbench" / name).stat().st_size > 1000
        for name in visual["screenshots"]
    )
    return {
        "corpus": corpus_results(engine, bundle),
        "cycles": cycle_count,
        "appearance": appearance_count,
        "selectorChanges": walk["completedSelections"],
        "selectorSeconds": walk["seconds"],
        "pauseBetweenSelectionsMs": walk["pauseBetweenSelectionsMs"],
        "unpacedSweepSeconds": sweep["seconds"],
        "fontlessComparedSheets": 960,
        "reportedNativeInkWidthDifferences": fonts["nativeInkWidthOnly"],
        "hostChecks": len(host["checks"]),
        "adapterAssertions": adapters["adapter_assertions"],
        "staticSvgAssertions": adapters["static_svg_assertions"],
        "editorChecks": len(edit["cases"]),
        "timedCases": 9,
        "timedWarmSamplesPerCase": bench["warmSamplesPerCase"],
    }


def runtime(bundle):
    audit = json.loads((ROOT / "evidence/bundle-contents.json").read_text())["files"]
    assert (
        not audit["zugumi.js"]["npmPackages"]
        and not audit["surimono-bridge.js"]["npmPackages"]
    )
    assert set(audit["beautiful-1.1.3.js"]["npmPackages"]) == {
        "beautiful-mermaid",
        "elkjs",
        "entities",
    }
    # The two external JS files are the same vendor builds as in the delivered RC2.
    reference = read("vendor-baseline.json")
    assert (
        bundle[MERMAID] == reference[MERMAID]
        and bundle["dist/beautiful-1.1.3.js"] == reference["dist/beautiful-1.1.3.js"]
    )
    for key in ("packageLock", "noticeInventory"):
        loc = {
            "packageLock": "bun.lock",
            "noticeInventory": "licenses/mermaid-inventory.json",
        }[key]
        assert digest(ROOT / loc) == reference[key]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "runtime.zip"
        manifest = create_runtime(path, host_mermaid=ROOT / MERMAID)
        with ZipFile(path) as archive:
            assert (
                archive.testzip() is None
                and "THIRD-PARTY-NOTICES.html" in archive.namelist()
            )
            assert not any(
                name.startswith(("src/", "tests/", "comparison/"))
                for name in archive.namelist()
            )
            shipped = len(archive.namelist())
        for name in BROWSERS:
            report = read("runtime-" + name + ".json")
            assert (
                report["runtime"] == manifest
                and report["archiveSHA256"] == digest(path)
                and not report["externalRequests"]
            )
            assert len(report["cyclicProof"]) == 4 and all(
                row["fits"] and row["edges"] == 5 for row in report["cyclicProof"]
            )
        return {
            "recipientFiles": shipped,
            "archiveSHA256": digest(path),
            "thirdPartyBuildsUnchanged": True,
            "coreNpmPackages": audit["zugumi.js"]["npmPackages"],
        }


def pdf_notices():
    report = read("pdf-fonts.json")
    if {r["path"] for r in report["pdfs"]} != {
        str(p.relative_to(ROOT)) for p in (ROOT / "evidence").rglob("*.pdf")
    }:
        raise ValueError("PDF font inventory differs from the shipped examples")
    for row in (*report["pdfs"], *report["notices"].values()):
        assert digest(ROOT / row["path"]) == row["sha256"], row["path"]
    for pdf in report["pdfs"]:
        for face in pdf["fonts"]:
            assert face["postScriptName"] in report["notices"]
            assert all(
                r["properties"]["embedded"] and r["properties"]["subset"]
                for r in face["resourceGroups"]
            )
    return {
        "pdfs": len(report["pdfs"]),
        "pages": sum(row["pages"] for row in report["pdfs"]),
        "embeddedFaces": len(report["notices"]),
    }


def verify():
    from verify_candidate import local_links, unit_results

    bundle, ui = bundle_hashes(), comparison_hashes()
    result = {
        "release": json.loads((ROOT / "package.json").read_text())["version"],
        "distributionSHA256": {
            str(path.relative_to(ROOT)): digest(path)
            for path in sorted((ROOT / "dist").rglob("*"))
            if path.is_file()
        },
        "bundleSHA256": bundle,
        "comparisonSHA256": ui,
        "unit": unit_results(),
        "browsers": {name: browser_results(name, bundle, ui) for name in BROWSERS},
    }
    batch = read("batch-export.json")
    check_hashes(batch, bundle, ui)
    assert (
        batch["systemJapaneseFonts"] == 0
        and len(batch["accepted"]) == 4
        and batch["failurePreservedPreviousZip"]
    )
    assert (
        batch["missingGlyphRejected"]
        and batch["checkedStandaloneText"]
        and not batch["externalRequests"]
    )
    assert batch["protectedThemeInput"] and batch["excludedUnusedThemeMetadata"]
    assert batch["oversizedPngRejectedBeforeRaster"]
    assert batch["pngsChecked"] == 5 and batch["oversizePngPixels"][1] > 1440
    result["batchExport"] = {"svg": 4, "png": 5, "failurePreservedPreviousZip": True}
    pixels = read("legacy-pixels.json")
    check_hashes(pixels, bundle)
    assert pixels["identical"] == len(pixels["images"]) == 32 and all(
        not r["pixelDifferences"] for r in pixels["images"]
    )
    result["legacyPixelIdentical"] = 32
    mac = read("mac-staging.json")
    assert all(
        digest(ROOT / path) == checksum for path, checksum in mac["assetSHA256"].items()
    )
    for name in BROWSERS:
        rows = mac["browsers"][name]["cases"]
        assert len(rows) == 5 and len([r for r in rows if r["ok"]]) == 4
        failure = next(r for r in rows if r["id"] == "rejected")
        assert (
            failure["diagnostics"] == ["source-unsupported"]
            and not failure["svgCount"]
            and failure["sourcePreserved"]
        )
    memory = read("memory-chromium.json")
    check_hashes(memory, bundle, ui)
    assert memory["completedSelections"] == 480 and not memory["pageErrors"]
    assert memory["retainedMemoryCheck"]["initialAfterGC"]["dom"]["documents"] > 0
    assert memory["retainedMemoryCheck"]["finalAfterGC"]["heap"]["usedSize"] > 0
    result["memorySweepSelections"] = memory["completedSelections"]
    result["nativeMacPrint"] = "未実施"
    result["gallery"] = gallery(bundle)
    result["pdfFonts"] = pdf_notices()
    result["routeRegressions"] = verify_route_regressions(bundle)
    result["runtime"] = runtime(bundle)
    result["guideLinks"] = local_links()
    write_json(EVIDENCE / "verification.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    verify()
