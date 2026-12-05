"""Reconcile the published figures, browser acceptance reports and packaged RC8 bytes."""

import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import fitz

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from make_reading_atlas import MODES, manuscripts
from review_release_inputs import RC7_ZIP_SHA256
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / "evidence/rc8"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def check_atlas(out=OUT, *, include_review=False):
    folder = out / "patterns"
    payload = json.loads(
        (folder / "samples.js").read_text().split(" = ", 1)[1].rstrip(";\n")
    )
    assert payload["coreSHA256"] == sha(ROOT / "dist/zugumi.js")
    assert payload["fontDataSHA256"] == sha(ROOT / "comparison/font-data.js")
    documents = {doc["id"]: doc for doc in manuscripts(include_review)}
    assert len(payload["cases"]) == len(documents)
    expected_files = set()
    cases = 0
    with ZipFile(folder / "manuscripts.zip") as archive:
        assert not archive.testzip()
        assert set(archive.namelist()) == {name + ".mmd" for name in documents}
        for doc in payload["cases"]:
            key = doc["id"]
            fixture = ROOT / "fixtures" / documents[key]["path"]
            assert (
                doc["source"].encode()
                == archive.read(key + ".mmd")
                == fixture.read_bytes()
            )
            assert (
                folder / "sources" / (key + ".mmd")
            ).read_bytes() == fixture.read_bytes()
            assert set(doc["samples"]) == {"A4", "A5"}
            for variants in doc["samples"].values():
                assert set(variants) == set(MODES)
                assert (
                    len({(row["nodes"], row["edges"]) for row in variants.values()})
                    == 1
                )
                for row in variants.values():
                    cases += 1
                    svg = folder / row["file"]
                    expected_files.add(svg)
                    assert sha(svg)[:24] == svg.stem
                    body = svg.read_text()
                    assert "SIL OPEN FONT LICENSE" in body and "data:font/woff" in body
                    dom = ET.fromstring(body)
                    assert (
                        sum("data-node" in el.attrib for el in dom.iter())
                        == row["nodes"]
                    )
                    assert (
                        sum("data-edge" in el.attrib for el in dom.iter())
                        == row["edges"]
                    )
                    assert (
                        row["textPt"] == min(row["roleTextPt"].values())
                        and row["textPt"] > 0
                    )
                    if not row["proof"]:
                        assert row["reason"]
    assert expected_files == set((folder / "svg").glob("*.svg"))
    book = json.loads((out / "printed.json").read_text())
    pdf = folder / "a5-reading.pdf"
    assert book["sha256"] == sha(pdf) and book["scale"] == 1
    with fitz.open(pdf) as document:
        assert len(document) == len(book["pages"]) == (
            11 if include_review else 8
        ) and all(p.get_text().strip() for p in document)
    return {
        "documents": len(documents),
        "variants": cases,
        "uniqueSVGs": len(expected_files),
        "pages": len(book["pages"]),
        "figures": sum(len(p["figures"]) for p in book["pages"]),
        "pdfSHA256": sha(pdf),
    }


def verify_browser(engine, bundle, ui):
    core = bundle["dist/zugumi.js"]
    fold = read("fold-styles-" + engine)
    assert fold["runtimeSHA256"] == core and fold["rows"] == len(fold["records"]) == 176
    assert (
        fold["fourDirectionsBothStyles"]
        and fold["sourcePreserved"]
        and fold["serializedSVGPathsAndTextMatch"]
    )
    assert not fold["externalRequests"] and not fold["pageErrors"]
    mobile = read("fonts/mobile-" + engine)
    assert mobile["bundleSHA256"] == bundle and mobile["comparisonSHA256"] == ui
    assert mobile["before"]["archiveSHA256"] == RC7_ZIP_SHA256 and mobile["before"][
        "glyphErrors"
    ] == [27, 27]
    assert mobile["after"]["glyphErrors"] == 0 and mobile["after"]["generated"] == 2
    assert not mobile["unhandledErrors"] and not mobile["externalRequests"]
    host = read("fonts/host-" + engine)
    assert host["projectSHA256"] == bundle and host["japaneseFontsInstalled"] == 0
    assert (
        host["missingFontRejected"]
        and host["missingGlyphRejected"]
        and not host["errors"]
        and not host["externalRequests"]
    )
    workbench = read("workbench-" + engine)
    assert workbench["bundleSHA256"] == bundle and workbench["comparisonSHA256"] == ui
    assert (
        workbench["savedRecipeVersion"] == 4
        and workbench["legacyRecipeStyle"] == "snake"
    )
    assert (
        workbench["invalidCountRejected"]
        and workbench["unavailableCountDiagnosed"]
        and workbench["mobileA5ScaleGain"] > 1
    )
    assert not workbench["pageErrors"] and not workbench["externalRequests"]
    generated = read("generated-" + engine)
    assert (
        generated["coreSHA256"] == core
        and not generated["findings"]
        and not generated["externalRequests"]
    )
    assert generated["totals"]["generated"] == generated["totals"]["documents"] == 480
    complex_cases = read("complex/" + engine)
    ink = read("complex/ink-" + engine)
    assert complex_cases["coreSHA256"] == ink["coreSHA256"] == core
    rows = complex_cases["records"]
    assert complex_cases["combinations"] == len(rows) == 512
    assert len({(r["case"], r["theme"], r["paper"], r["mode"]) for r in rows}) == 512
    assert (
        not complex_cases["externalRequests"]
        and not complex_cases["pageErrors"]
        and all(r["crossings"] == 0 for r in rows)
    )
    assert all(
        sha(ROOT / "fixtures/complex" / (name + ".mmd")) == digest
        for name, digest in complex_cases["sourceSHA256"].items()
    )
    assert (
        ink["combinations"] == len(ink["records"]) == 240
        and not ink["externalRequests"]
    )
    assert (
        ink["physicalFits"] == sum(r["fits"] for r in ink["records"])
        and ink["minInkClearanceEm"] > 0
    )
    corpus = read("complex/previous-" + engine)
    assert corpus["bundleSHA256"]["zugumi.js"] == core and not corpus["failures"]
    assert (
        corpus["totals"]["proofRuns"] == len(corpus["results"]) == 608
        and not corpus["totals"]["externalRequests"]
    )
    assert not corpus["totals"]["belowFullFrameWhite"]
    if engine == "chromium":
        host_pdf = host["placement"]["pdf"]
        assert host_pdf["pages"] == 5 and host_pdf["sourceLabels"] == 95
        assert host_pdf["exactOutlineMatches"] == host_pdf["glyphs"] == 18
        assert host_pdf["pdfSHA256"] == sha(OUT / "fonts/surimono-font-a5.pdf")
    timing = read("timing-" + engine)
    assert timing["coreSHA256"] == core and timing["samplesPerPolicy"] >= 10
    for name, modes in timing["results"].items():
        assert set(modes) == {"off", "auto", "return", "snake"}, name
        for measurement in modes.values():
            assert 0 < measurement["medianMs"] <= measurement["p95Ms"]
            assert len(measurement["samplesMs"]) == timing["samplesPerPolicy"]
    previous = read("previous-" + engine)
    candidate = previous["versions"]["rc8"]
    assert (
        candidate["bundleSHA256"] == core
        and not candidate["findings"]
        and len(previous["rows"]) == 480
    )
    assert all(
        not row["rc8"]["issues"] and (not row["rc7"]["fits"] or row["rc8"]["fits"])
        for row in previous["rows"]
    )
    return {
        "foldCases": fold["rows"],
        "mobileGlyphErrors": mobile["after"]["glyphErrors"],
        "generated": generated["totals"],
        "previousCorpus": candidate["summary"],
        "timingSamples": timing["samplesPerPolicy"],
    }


def main():
    bundle, ui = bundle_hashes(), comparison_hashes()
    core = bundle["dist/zugumi.js"]
    inputs = read("distribution-inputs")
    assert (
        inputs["previousArchiveSHA256"] == RC7_ZIP_SHA256
        and inputs["coreSHA256"] == core
    )
    assert inputs["unchangedLicenseFiles"] == 117 and all(
        sha(ROOT / k) == v for k, v in inputs["unchangedSHA256"].items()
    )
    assert all(
        sha(ROOT / k) == v["current"] for k, v in inputs["updatedNotices"].items()
    )
    assert not inputs["coreNpmPackages"] and not inputs["bridgeNpmPackages"]
    atlas = check_atlas()
    proof = read("complex/decision-proofs")
    assert (
        proof["coreSHA256"] == core
        and sha(OUT / "complex/decision-proofs.pdf") == proof["pdfSHA256"]
    )
    checks = {"previousArchiveSHA256": RC7_ZIP_SHA256}
    for engine in ("chromium", "webkit"):
        checks[engine] = verify_browser(engine, bundle, ui)
    cli = read("fold-cli")
    assert (
        cli["bundleSHA256"] == bundle
        and cli["invalidLaneCountKeptPreviousArchive"]
        and cli["wrongModeKeptPreviousArchive"]
    )
    gates = unit_results()
    python = python_checks()
    target = OUT / "verification.json"
    result = {
        "release": json.loads((ROOT / "package.json").read_text())["version"],
        "unit": gates,
        "pythonPassed": python,
        "guideLinksChecked": local_links(),
        "browserChecks": checks,
        "atlas": atlas,
        "runtimeSHA256": inputs["runtimeSHA256"],
        "bundleSHA256": bundle,
        "comparisonSHA256": ui,
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
    }
    write_json(target, result)
    print(result["release"], gates, python, atlas)


if __name__ == "__main__":
    main()
