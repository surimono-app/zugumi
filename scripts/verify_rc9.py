"""Release gate for measured RC9 geometry, editor recovery and portable output."""

import json

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from review_release_inputs import RC8_ZIP_SHA256
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks
from verify_rc8 import check_atlas, sha

OUT = ROOT / "evidence/rc9"


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


def browser(engine, core, ui):
    manuscript = load("field-notes/geometry-" + engine)
    assert manuscript["afterSHA256"] == core and not manuscript["externalRequests"]
    assert manuscript["sourceSHA256"] == sha(ROOT / "fixtures/field-notes.mmd")
    assert manuscript["fontDataSHA256"] == sha(ROOT / "comparison/font-data.js")
    assert len({(row["paper"], row["theme"]) for row in manuscript["cases"]}) == 16
    for row in manuscript["cases"]:
        measurements = row["after"]
        assert measurements["woodsBranchBends"] == measurements["woodsMergeBends"] == 0
        assert measurements["scale"] == 1 and measurements["middleTipErrorMm"] < 0.01
        assert measurements["terminalWhiteMm"] > 0 and measurements["groupGapMm"] > 0
    actual = load("generated-" + engine)
    assert (
        actual["coreSHA256"] == core
        and not actual["findings"]
        and not actual["externalRequests"]
    )
    assert actual["markerTypes"] == {
        "arrow_point": 1870,
        "arrow_circle": 624,
        "arrow_cross": 638,
    }
    assert {k: actual["totals"][k] for k in ("nodes", "edges", "captions")} == {
        "nodes": 2448,
        "edges": 2448,
        "captions": 653,
    }
    rows = actual["rows"]
    assert len(rows) == len({r["id"] for r in rows}) == 480
    assert actual["totals"]["checkedTerminals"] == 3132
    assert sum(r["after"]["fits"] for r in rows) == actual["totals"]["fit"] == 480
    assert sum(r["before"]["fits"] for r in rows) == 478
    old_contacts = sum(len(r["before"]["elbowContacts"]) for r in rows)
    new_contacts = sum(len(r["after"]["elbowContacts"]) for r in rows)
    assert old_contacts == 6 and new_contacts == 0
    assert all(r["after"]["crossings"] <= r["before"]["crossings"] for r in rows)
    assert all(
        r["before"][k] == r["after"][k]
        for r in rows
        for k in ("nodes", "edges", "captions", "markers")
    )
    frames = load("connected-" + engine)
    assert frames["bundleSHA256"] == core
    assert (
        frames["previousSHA256"]
        == "4f4c5194b87952834db5262c375ad024a1b771912c1ec766f1d2adf6195af3da"
    )
    assert set(frames["examples"]) == {"nested-exit-LR-05", "nested-exit-RL-11"}
    for pair in frames["examples"].values():
        before, after = pair["before"], pair["after"]
        assert not before["fits"] and after["fits"] and after["scale"] == 1
        assert before["nodePt"] == after["nodePt"] and after["nodePt"] >= 9.99
        assert (
            after["widthMm"] <= 118.001
            and after["heightMm"] <= 180
            and after["maxNodeLines"] <= 3
        )
        assert after["fold"]["frameRanks"] and after["fold"]["lanes"] == 2
    fonts = load("font-roundtrip-" + engine)
    for path, digest in fonts["inputSHA256"].items():
        assert sha(ROOT / path) == digest
    assert len(fonts["checks"]) == 10 and set(fonts["renderers"]) == {
        "print",
        "beautiful",
        "mermaid",
    }
    assert all(
        r["inspectedFamilyMatches"] and r["maxWidthDeltaPx"] < 0.05
        for r in [*fonts["checks"], *fonts["renderers"].values()]
    )
    assert fonts["afterUnreadableReplacement"] == {
        "drawings": 0,
        "downloads": 0,
        "canSaveRecipe": False,
        "embeddingChecked": False,
    }
    assert fonts["whileReplacementLoading"] == fonts["afterUnreadableReplacement"]
    phone = load("mobile/" + engine)
    assert phone["comparisonSHA256"] == ui and phone["bundleSHA256"] == bundle_hashes()
    assert not phone["unhandledErrors"] and not phone["externalRequests"]
    assert phone["before"]["generated"] == 0 and phone["before"]["glyphErrors"] == [
        27,
        27,
    ]
    assert phone["after"]["generated"] == 2 and phone["after"]["glyphErrors"] == 0
    nested_phone = load("mobile/nested-" + engine)
    assert (
        nested_phone["comparisonSHA256"] == ui
        and nested_phone["japaneseSystemFonts"] == 0
    )
    assert nested_phone["verifiedNodePt"] == 10 and nested_phone["generated"] == 2
    assert (
        nested_phone["reopenedWithoutLocalFonts"]
        and nested_phone["maxReopenedLabelWidthDeltaPx"] < 0.05
    )
    frames_extra = load("frame-boundaries-" + engine)
    assert frames_extra["bundleSHA256"] == core
    variants = [
        v for doc in frames_extra["cases"].values() for v in doc["results"].values()
    ]
    assert len(variants) == 16 and sum(v["checkedMarkers"] for v in variants) == 68
    assert all(not v["markerOrInkIssues"] for v in variants)
    host = load("host-font/" + engine)
    assert host["coreSHA256"] == core and host["bridgeSHA256"] == sha(
        ROOT / "dist/surimono-bridge.js"
    )
    assert not host["externalRequests"] and not host["comparisonUILoaded"]
    assert all(
        r["maxViewBoxDeltaPx"] == 0 and r["maxLabelDeltaPx"] == 0
        for r in host["renderers"].values()
    )
    placed = host["placement"]
    assert (
        placed["strips"] == 5
        and placed["scaleAfterFit"] == 1
        and sum(placed["labelsPerStrip"]) == 95
    )
    assert (
        placed["sourcePreserved"]
        and not placed["missingMarkerReferences"]
        and not placed["crossedLabelsOrNodes"]
    )
    if engine == "chromium":
        pdf = placed["pdf"]
        assert pdf["pages"] == 5 and pdf["glyphs"] == pdf["exactOutlineMatches"] == 18
        assert pdf["pdfSHA256"] == sha(OUT / "host-font/surimono-font-a5.pdf")
    markers = load("host-font/markers-" + engine)
    assert (
        markers["after"]["coreSHA256"] == core
        and markers["after"]["bridgeSHA256"] == host["bridgeSHA256"]
    )
    assert markers["before"]["coreSHA256"] == actual["previous"]["coreSHA256"]
    cases = markers["after"]["cases"]
    prior = markers["before"]["cases"]
    assert (
        set(cases) == set(prior) == {"print", "mermaid", "beautiful", "mixed-terminals"}
    )
    assert sum(len(r["crossed"]) for r in prior.values()) == (
        16 if engine == "chromium" else 15
    )
    assert sum(r["visibleInkBands"] for r in cases.values()) == 235
    assert all(
        not r["crossed"] and r["pages"] == prior[k]["pages"] and r["labels"] == 95
        for k, r in cases.items()
    )
    host_regression = load("host-font/host-regression-" + engine)
    assert (
        host_regression["bridgeSHA256"] == host["bridgeSHA256"]
        and not host_regression["pageErrors"]
        and not host_regression["externalRequests"]
    )
    assert (
        len(host_regression["cases"]) == 15 and len(host_regression["boundaries"]) == 22
    )
    frame_times = load("connected-timing-" + engine)
    elbow_times = load("elbow-timing-" + engine)
    assert frame_times["bundleSHA256"] == core and elbow_times["coreSHA256"][-1] == core
    assert all(
        len(v["pairsMs"]) == 24
        for table in (frame_times, elbow_times)
        for v in table["results"].values()
    )
    drafts = load("draft-" + engine)
    assert (
        drafts["comparisonSHA256"] == ui
        and not drafts["pageErrors"]
        and not drafts["externalRequests"]
    )
    assert all(
        drafts[k]
        for k in (
            "switchAndReload",
            "freshTabHasCleanSample",
            "emptyPendingRestored",
            "oversizedPendingRestored",
            "appliedTextRetained",
            "savedSampleAfterReset",
            "sourceFileMatchesPending",
            "storageFailureAllowsExport",
        )
    )
    settings = drafts["renderSettings"]
    assert settings["settingsWritesDuringTyping"] == 0
    assert all(
        settings[k]
        for k in (
            "freshLinkOwnSettings",
            "historyBackRestores",
            "pendingHeightDiscarded",
            "fileNeedsReselection",
            "noFontDataOrPermissionStored",
        )
    )
    workbench = load("workbench-" + engine)
    recipe = load("recipe-regression-" + engine)
    assert all(
        r["comparisonSHA256"] == ui and r["bundleSHA256"] == bundle_hashes()
        for r in (workbench, recipe)
    )
    assert (
        workbench["savedRecipeVersion"] == 4
        and workbench["legacyRecipeStyle"] == "snake"
    )
    native = load("draft-site-" + engine)
    assert (
        native["unfoldedPairLiveSVGBlobs"] == 1
        and native["legacyShelfSurvivedTwoReloads"]
    )
    nav = load("reader-navigation-" + engine)
    assert nav["coreSHA256"] == core and nav["allCards"] == {
        "settings": 200,
        "view": 16,
    }
    assert (
        len(nav["liveVisits"]) == 14
        and nav["catalogueBackForward"]
        and nav["appliedEditAfterForward"]
    )
    assert not nav["pageErrors"] and not nav["externalRequests"]
    assert (
        native["assets"]["comparison/manuscript-drafts.js"]
        == ui["comparison/manuscript-drafts.js"]
    )
    assert (
        not native["staleDownloads"]
        and not native["pageErrors"]
        and not native["externalRequests"]
    )
    assert all(
        native[k]
        for k in (
            "downloadedDraftMatches",
            "downloadedSVGHasAppliedLabel",
            "retainedEmptyDraft",
            "newTabShowsOriginal",
            "restoredAfterReloadAndSwitch",
        )
    )
    complex_cases = load("complex-" + engine)
    assert (
        complex_cases["coreSHA256"] == core
        and complex_cases["combinations"] == 512
        and len(complex_cases["records"]) == 512
    )
    assert not complex_cases.get("externalRequests") and not complex_cases.get(
        "pageErrors"
    )
    auto = [r for r in complex_cases["records"] if r["mode"] == "auto"]
    assert len(auto) == 128 and all(r["fits"] for r in auto)
    old = load("coverage-" + engine)
    assert (
        old["bundleSHA256"]["zugumi.js"] == core
        and len(old["results"]) == old["totals"]["proofRuns"] == 608
    )
    assert not old["failures"] and not old["totals"]["belowFullFrameWhite"]
    return {
        "documents": len(rows),
        "fitted": actual["totals"]["fit"],
        "checkedTerminals": actual["totals"]["checkedTerminals"],
        "properCrossings": sum(r["after"]["crossings"] for r in rows),
        "previousContacts": old_contacts,
        "currentContacts": new_contacts,
        "previousCases": len(old["results"]),
        "complex": complex_cases["combinations"],
    }


def main():
    version = json.loads((ROOT / "package.json").read_text())["version"]
    assert version == "0.1.0-rc.9"
    bundles, ui = bundle_hashes(), comparison_hashes()
    core = bundles["dist/zugumi.js"]
    inputs = load("distribution-inputs")
    assert (
        inputs["coreSHA256"] == core
        and inputs["previousArchiveSHA256"] == RC8_ZIP_SHA256
    )
    assert not inputs["coreNpmPackages"] and not inputs["bridgeNpmPackages"]
    assert inputs["unchangedLicenseFiles"] == 117 and all(
        sha(ROOT / name) == expected
        for name, expected in inputs["unchangedSHA256"].items()
    )
    assert set(inputs["updatedNotices"]) == {"THIRD-PARTY-NOTICES.md"}
    assert all(
        sha(ROOT / name) == row["current"]
        for name, row in inputs["updatedNotices"].items()
    )
    checks = {"previousArchiveSHA256": RC8_ZIP_SHA256}
    for engine in ("chromium", "webkit"):
        checks[engine] = browser(engine, core, ui)
    atlas = check_atlas(OUT, include_review=True)
    assert (
        atlas["documents"] == 20 and atlas["variants"] == 200 and atlas["figures"] == 14
    )
    output_fonts = load("output-fonts")
    actual_fonts = output_fonts["atlasSVGs"]
    assert (
        actual_fonts["files"] == 200
        and actual_fonts["allTextHasEmbeddedGlyphs"]
        and actual_fonts["allContainCopyrightAndFullOFL"]
    )
    assert (
        actual_fonts["uniqueFontSubsets"] == 19
        and actual_fonts["glyphOutlinesInUniqueSubsets"] == 1260
    )
    assert output_fonts["pdfs"]["reading"]["sha256"] == atlas["pdfSHA256"]
    assert output_fonts["pdfs"]["host"]["sha256"] == sha(
        OUT / "host-font/surimono-font-a5.pdf"
    )
    printed = load("field-notes/printed")
    for size in ("A4", "A5"):
        paper = printed["papers"][size]
        assert paper["sha256"] == sha(OUT / "field-notes" / f"field-notes-{size.lower()}.pdf")
        assert len(paper["pages"]) == 16
        assert all(page["allSvgLabelsInPdf"] and page["embeddedPostScriptNames"] for page in paper["pages"])
    target = OUT / "verification.json"
    result = {
        "release": version,
        "unit": unit_results(),
        "pythonPassed": python_checks(),
        "guideLinksChecked": local_links(),
        "browserChecks": checks,
        "atlas": atlas,
        "runtimeSHA256": inputs["runtimeSHA256"],
        "bundleSHA256": bundles,
        "comparisonSHA256": ui,
        "distributionSHA256": {
            "dist/" + p: v for p, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
    }
    write_json(target, result)
    print(version, result["unit"], result["pythonPassed"], checks, atlas)


if __name__ == "__main__":
    main()
