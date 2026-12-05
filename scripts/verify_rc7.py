"""Reconcile RC7's source manuscripts, browser reports, print proofs and release bytes."""

import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from xml.etree import ElementTree
from zipfile import ZipFile

import fitz
from benchmark import summarize
from benchmark_fold_modes import scenarios as fold_timing_cases
from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from check_folded_papers import specimens
from check_large_manuscripts import documents, paper_sources
from collect_paper_examples import selections, stats, unchanged_meaning
from generate_route_manuscripts import cases as route_cases
from profile_paired_render import route_examples
from review_print_geometry import RC6_ZIP_SHA256, digest
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / "evidence/rc7"
BROWSERS = ("chromium", "webkit")
PAPERS = {"A4", "A5"}
MODES = {"off", "linear", "branches", "linear-elongated", "branches-elongated"}


def report(name):
    value = json.loads((OUT / f"{name}.json").read_text())
    for key in ("pageErrors", "externalRequests"):
        assert not value.get(key), (name, key)
    return value


def source_sha(source):
    return hashlib.sha256(source.encode()).hexdigest()


def check_manuscripts(browser, core, old):
    matrix = report("folds-" + browser)
    assert matrix["coreSHA256"] == core
    expected = specimens()
    sources = {k: source_sha(v[1]) for k, v in expected.items()}
    pairs = {(k, p) for k in sources for p in PAPERS}
    assert {(r["case"], r["paper"]) for r in matrix["records"]} == pairs and len(
        matrix["records"]
    ) == len(pairs)
    counts = Counter()
    for r in matrix["records"]:
        assert r["sourceSHA256"] == sources[r["case"]] and set(r["results"]) == MODES
        original = r["results"]["off"]
        assert not original["fold"]
        for mode, result in r["results"].items():
            assert all(result[k] == original[k] for k in ("nodes", "edges", "arrows"))
            assert not original["fits"] or result["fits"]
            if result["fold"]:
                counts[mode] += 1
                assert (
                    result["fits"]
                    and result["fold"]["lanes"] >= 2
                    and result["crossings"] <= original["crossings"]
                )
            else:
                assert result == original
    assert matrix["folded"] == {k: counts[k] for k in MODES}
    assert matrix["documents"] == len(sources) == 40 and matrix["combinations"] == len(
        pairs
    ) * len(MODES)
    assert 0 < counts["linear"] < counts["branches"] < counts["branches-elongated"]

    windows = report("windows-" + browser)
    assert windows["coreSHA256"] == core and len(windows["windows"]) == 9
    rows = windows["records"]
    totals = windows["totals"]
    assert (
        len({(r["case"], r["paper"]) for r in rows})
        == len(rows)
        == totals["paperPairs"]
        == 216
    )
    assert (
        totals["nowFits"]
        == totals["wasFit"] + totals["foldsToFit"]
        == sum(r["fits"] for r in rows)
    )
    assert totals["foldsForBalance"] + totals["foldsToFit"] == sum(
        bool(r["fold"]) for r in rows
    )
    assert totals["foldsForBalance"] > 0 and totals["foldsToFit"] > 0

    long = report("long-" + browser)
    assert (
        long["coreSHA256"] == core
        and long["baselineSHA256"] == old
        and not long["newFindings"]
    )
    sources = {c.key: source_sha(c.source) for c in documents()}
    assert long["documents"] == len(sources) == 60
    assert {(r["case"], r["paper"]) for r in long["rows"]} == {
        (k, p) for k in sources for p in PAPERS
    }
    assert len(long["rows"]) == len(sources) * 2
    for r in long["rows"]:
        assert r["sourceSHA256"] == sources[r["case"]]
        before, after, folded = [r["results"][k] for k in ("rc6", "rc7", "folded")]
        assert not after["issues"] and not folded["issues"]
        assert not before["fits"] or after["fits"]
        assert not after["fits"] or folded["fits"]
    return {
        "matrix": matrix["combinations"],
        "selected": dict(matrix["folded"]),
        "paperWindows": totals,
        "longFlows": long["totals"],
    }


def check_existing(browser, core, old):
    corpus = report("corpus-" + browser)
    root = ROOT / "fixtures/coverage"
    sources = {p.stem: digest(p) for p in root.glob("*.mmd")}
    assert corpus["sourceSHA256"] == sources and len(sources) == 38
    assert (
        corpus["manifestSHA256"] == digest(root / "manifest.json")
        and corpus["bundleSHA256"]["zugumi.js"] == core
    )
    actual = {(r["case"], r["theme"], r["paper"]) for r in corpus["results"]}
    assert actual == {
        (k, t, p) for k in sources for t in corpus["themes"] for p in PAPERS
    }
    t = corpus["totals"]
    assert (
        not corpus["failures"]
        and not t["failures"]
        and not t["externalRequests"]
        and not t["belowFullFrameWhite"]
    )
    assert (
        len(actual)
        == len(corpus["results"])
        == t["proofRuns"]
        == t["fit"] + t["expectedDiagnostics"]
        == 608
    )

    routes = report("routes-" + browser)
    b, a = [routes["versions"][v] for v in ("rc6", "rc7")]
    assert b["bundleSHA256"] == old and a["bundleSHA256"] == core and not a["findings"]
    shipped = {c.key: source_sha(c.source) for c in route_cases()}
    assert {r["case"]: r["sourceSHA256"] for r in routes["rows"]} == shipped
    assert len(routes["rows"]) == len(shipped) == routes["actualMermaidSources"] == 480
    assert all(
        not row["rc7"]["issues"] and (not row["rc6"]["fits"] or row["rc7"]["fits"])
        for row in routes["rows"]
    )
    for v in (a, b):
        s = v["summary"]
        assert s["documents"] == s["drawn"] == 480
    assert (
        a["summary"]["unrelatedOrthogonalCrossings"]
        < b["summary"]["unrelatedOrthogonalCrossings"]
    )
    return {
        "corpus": t,
        "routes": {v: routes["versions"][v]["summary"] for v in ("rc6", "rc7")},
    }


def verify_print(core):
    data = report("examples/examples")
    assert (
        data["coreSHA256"] == core and data["previousArchiveSHA256"] == RC6_ZIP_SHA256
    )
    base = OUT / "examples"
    pdf = base / "paper-examples.pdf"
    assert data["pdfSHA256"] == digest(pdf)
    examples = data["examples"]
    expected = selections()
    assert set(examples) == set(expected)
    pages = set()
    for k, example in examples.items():
        assert example["source"] == expected[k][0] and set(example["papers"]) == PAPERS
        for variants in example["papers"].values():
            meaning = None
            for item in variants.values():
                name = item["svg"]
                path = base / "drawings" / name
                assert path.parent == (base / "drawings") and path.is_file()
                svg = path.read_text()
                current = unchanged_meaning(svg)
                if meaning is None:
                    meaning = current
                assert current == meaning
                observed = stats(
                    {
                        "svg": svg,
                        "layout": {"fold": item["fold"]},
                        "diagnostics": [],
                        "placement": {"totalScale": 1},
                        "fits": item["fits"],
                    }
                )
                for key in (
                    "widthMm",
                    "heightMm",
                    "crossings",
                    "bends",
                    "nodes",
                    "edges",
                    "groups",
                    "nodeTextLines",
                ):
                    assert item[key] == observed[key], (name, key)
                if "pdfPage" in item:
                    pages.add(item["pdfPage"])
    with fitz.open(pdf) as doc:
        assert pages == set(range(1, len(doc) + 1)) and len(doc) == len(examples) * 2
        assert all(page.get_drawings() for page in doc)
    for name in ("routing", "framed"):
        for variants in examples[name]["papers"].values():
            assert 0 == variants["off"]["crossings"] < variants["rc6"]["crossings"]
    a5_branch = examples["branch"]["papers"]["A5"]
    assert not a5_branch["linear"]["fits"] and a5_branch["branches"]["fits"]
    assert a5_branch["branches"]["fold"]["branchBlocks"] == 1
    for name, axis in (
        ("vertical", "columns"),
        ("horizontal", "rows"),
        ("reverse", "rows"),
    ):
        a4, a5 = (examples[name]["papers"][size] for size in ("A4", "A5"))
        assert a4["off"]["fits"] and not a4["linear"]["fold"]
        assert not a5["off"]["fits"] and a5["linear"]["fits"]
        for folded in (a4["linear-elongated"], a5["linear"]):
            assert folded["fold"]["axis"] == axis and folded["fold"]["lanes"] >= 2
        if axis == "rows":
            assert a4["linear-elongated"]["nodeTextLines"] < a4["off"]["nodeTextLines"]
    field = examples["field"]["papers"]["A5"]["off"]["frame"]
    assert field["railDeltaMm"] < 0.02 and field["terminalWhiteGapMm"] > 3.5
    host = report("surimono-folded-pdf")
    assert host["runtimeSHA256"]["zugumi.js"] == core and host["sha256"] == digest(
        OUT / "surimono-folded-a5.pdf"
    )
    assert len(host["cases"]) == 2 and all(
        r["printedGlyphs"] > 0 and r["missingTurnDetected"] for r in host["cases"]
    )
    return {"showcase": data["pdfSHA256"], "host": host["sha256"], "pages": len(pages)}


def verify_folded_export(bundle, ui):
    result = report("folded-export")
    archive = OUT / "folded-manuscripts.zip"
    assert result["archiveSHA256"] == digest(archive)
    assert result["bundleSHA256"] == bundle and result["comparisonSHA256"] == ui
    assert (
        result["documents"] == 3
        and result["placements"] == 6
        and result["wrongModeKeptPreviousArchive"]
    )
    sources = (
        ("制作と発送.mmd", "fixtures/folding/edition-long-lr.mmd", 12, 11),
        ("海辺と林の取材.mmd", "fixtures/folding/edition-branch-tb.mmd", 25, 25),
        ("制作から保管まで.mmd", "fixtures/corpus/long-chain.mmd", 26, 25),
    )
    with ZipFile(archive) as z:
        assert not z.testzip()
        manifest = json.loads(z.read("manifest.json"))
        assert manifest["version"] == "0.1.0-rc.7" and manifest["markdown"]
        assert result["settings"] == {
            "paperFold": "branches",
            "paperFoldWhen": "elongated",
            "mode": "proof",
        }
        assert (
            all(manifest[k] == v for k, v in result["settings"].items())
            and manifest["engine"] == "print"
        )
        documents = manifest["documents"]
        expected = {"manifest.json", "index.html", "paper-A4.md", "paper-A5.md"}
        for doc, drawing, (name, source, nodes, edges) in zip(
            documents, result["drawings"], sources, strict=True
        ):
            assert doc["name"] == drawing["name"] == name and doc[
                "sourceSHA256"
            ] == digest(ROOT / source)
            assert [p["paper"] for p in doc["pages"]] == ["A4", "A5"]
            for p, chosen in zip(doc["pages"], drawing["papers"], strict=True):
                svg = z.read(p["file"])
                assert p["svgSHA256"] == hashlib.sha256(svg).hexdigest()
                expected.add(p["file"])
                assert (
                    p["fits"]
                    and p["fontAssets"]["embedded"]
                    and not p["fontAssets"]["local"]
                )
                assert b"SIL OPEN FONT LICENSE" in svg
                assert (
                    chosen == {"paper": p["paper"], "fold": p["fold"]}
                    and p["fold"]["lanes"] >= 2
                )
                root = ElementTree.fromstring(svg)
                assert (
                    sum("data-node" in element.attrib for element in root.iter())
                    == nodes
                )
                assert (
                    sum("data-edge" in element.attrib for element in root.iter())
                    == edges
                )
                for side in ("width", "height"):
                    dimension = root.attrib[side]
                    assert (
                        dimension.endswith("pt")
                        and float(dimension[:-2]) == p[side + "Pt"]
                    )
                assert f"({p['file']})".encode() in z.read(
                    "paper-" + p["paper"] + ".md"
                )
        assert set(z.namelist()) == expected and len(z.namelist()) == len(expected)
        assert set(result["recipientChecks"]) == set(BROWSERS)
        for papers in result["recipientChecks"].values():
            for i, (size, opened) in enumerate(zip(("A4", "A5"), papers, strict=True)):
                assert opened["size"] == size
                for doc, image in zip(documents, opened["images"], strict=True):
                    page = doc["pages"][i]
                    assert image["src"] == page["file"]
                    assert all(
                        abs(image[side] - page[side + "Pt"] * 96 / 72) <= 2
                        for side in ("width", "height")
                    )
    return result["archiveSHA256"]


def verify_output_fonts():
    r = report("output-fonts")
    assert digest(ROOT / r["notice"]["path"]) == r["notice"]["sha256"]
    assert r["license"] == "SIL Open Font License 1.1"
    assert r["markdownZip"]["sha256"] == digest(OUT / "folded-manuscripts.zip")
    assert {item["path"] for item in r["pdfs"]} == {
        "evidence/rc7/examples/paper-examples.pdf",
        "evidence/rc7/surimono-folded-a5.pdf",
    }
    for pdf in r["pdfs"]:
        assert digest(ROOT / pdf["path"]) == pdf["sha256"]
        names = set(pdf["drawingPostScriptNames"])
        assert names and names <= {"NotoSerifCJKjp-Regular", "NotoSansCJKjp-Regular"}
        assert all(
            group["properties"]["embedded"] and group["properties"]["unicodeMap"]
            for face in pdf["fonts"]
            for group in face["resourceGroups"]
        )
    for section, count in (
        ("siteShowcaseSVGs", 52),
        ("siteResidualSVGs", 2),
        ("markdownZip", 6),
    ):
        assert (
            r[section]["files"] == count
            and r[section]["allContainCopyrightAndFullOFL"]
            and r[section]["allTextHasEmbeddedGlyphs"]
        )


def verify_distribution(core):
    record = report("distribution-inputs")
    assert (
        record["previousArchiveSHA256"] == RC6_ZIP_SHA256
        and record["coreSHA256"] == core
    )
    assert not record["coreNpmPackages"] and not record["bridgeNpmPackages"]
    assert record["unchangedLicenseFiles"] >= 117 and all(
        digest(ROOT / k) == v for k, v in record["unchangedSHA256"].items()
    )
    assert all(
        digest(ROOT / k) == v for k, v in record["runtimeManifest"]["scripts"].items()
    )
    host = report("host-snapshot")
    assert len(host["matchedResources"]) >= 5 and all(
        digest(ROOT / v["testInput"]) == v["sha256"]
        for v in host["matchedResources"].values()
    )
    originals = paper_sources()
    with ZipFile(OUT / "paper-manuscripts.zip") as z:
        assert sorted(z.namelist()) == sorted(originals) and len(originals) == 107
        assert all(z.read(k) == s.encode() for k, s in originals.items())
    return record


def verify_geometry():
    current = hashlib.sha256()
    for p in sorted((ROOT / "src/layout").glob("*.ts")):
        current.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    totals = {}
    for suite in ("standard", "boundaries", "orientation-grid"):
        r = report("routing/" + suite)
        assert r["generatorSHA256"] == digest(
            ROOT / "scripts/compare-routing-corpus.ts"
        )
        assert r["candidate"]["layoutSourceSha256"] == current.hexdigest()
        assert not r["regressions"] and r["paperFit"]["baselineOnly"] == 0
        assert (
            sum(r["paperFit"].values()) == r["samples"]
            and sum(r["placement"].values()) == r["samples"]
        )
        totals[suite] = {
            "samples": r["samples"],
            "fit": r["paperFit"],
            "routing": r["candidate"],
        }
    study = report("routing/padding-survey")
    assert study["candidateCoreSHA256"] == digest(ROOT / "dist/zugumi.js")
    assert study["corpus"] == 480 and study["allowedPaddingPt"] == [3, 4, 5, 6, 7]
    assert study["scale"] == 1 and study["fold"] == "off"
    case = "nested-exit-LR-01"
    recipe = report("routing/" + case + "/LR-A5-3.zugumi")
    assert recipe["appearance"]["paddingPt"] == 3 and recipe["source"] == next(
        c.source for c in route_cases() if c.key == case
    )
    imported = report("routing/" + case + "/results")
    for browser in BROWSERS:
        assert study["corpusReportsSHA256"][browser] == digest(
            OUT / f"routes-{browser}.json"
        )
        counts = study["browsers"][browser]["counts"]
        assert (
            counts["eligible"] == 70
            and counts["improved"] == 10
            and counts["outcome.fit"] == 350
        )
        assert imported["browsers"][browser]["importedA5Recipes"] == {
            "LR-A5-standard.zugumi.json": {"crossings": 3, "manuscriptMatched": True},
            "LR-A5-3.zugumi.json": {"crossings": 0, "manuscriptMatched": True},
        }
        rows = study["browsers"][browser]["rows"]
        assert len(rows) == study["eligibleInEitherBrowser"]
        example = rows[case]
        assert example["theme"] == recipe["theme"] and example["trials"]["3"][:2] == [
            "fit",
            0,
        ]
        for changed in study["portableImprovements"]:
            row = rows[changed["case"]]
            replacement = row["trials"][str(changed["paddingPt"])]
            assert replacement[0] == "fit" and replacement[1] < row["default"][1]
    return totals


def verify_input_limits(core):
    r = report("fold-api-limits")
    assert (
        r["bundleSHA256"] == core
        and r["checks"] == len(r["records"]) + len(r["edgeLengths"]) == 100
    )
    assert len(r["edgeLengths"]) == 64
    budget = {
        "within-group-budget": ("paper.overflow", "paper.heightPt"),
        "over-by-group": ("layout-budget", "graph"),
        "over-implicit": ("layout-budget", "graph"),
        "over-nested": ("layout-budget", "graph"),
        "fanout": ("source-edge-limit", "source.edges"),
    }
    for browser in BROWSERS:
        rows = [e for e in r["records"] if e["browser"] == browser]
        requests = [e for e in rows if "case" in e]
        assert {(e["case"], e["policy"]) for e in requests} == {
            (k, p) for k in budget for p in ("off", "branches")
        }
        for e in requests:
            code, path = budget[e["case"]]
            assert e["ok"] == (e["case"] == "within-group-budget") and not e["fold"]
            assert {"code": code, "path": path} in e["diagnostics"]
        invalid = [e for e in rows if "option" in e]
        assert {
            (e["option"], json.dumps(e["invalid"])) for e in invalid if e["caught"]
        } == {
            (k, json.dumps(value))
            for k in ("paperFold", "paperFoldWhen")
            for value in (None, False, 1, "bad")
        }
        lengths = [e for e in r["edgeLengths"] if e["browser"] == browser]
        assert {(e["direction"], e["sourceLength"], e["policy"]) for e in lengths} == {
            (d, n, p)
            for d in ("TB", "BT", "LR", "RL")
            for n in (1, 3, 16, 17)
            for p in ("off", "linear")
        }
        assert all(
            e["resolvedLength"] == min(e["sourceLength"], 10)
            and (e["turns"] > 0) == (e["policy"] == "linear")
            for e in lengths
        )
    limits = report("fold-search-limits")["records"]
    assert len(limits) == len({(e["count"], e["kind"]) for e in limits}) == 20
    assert all(
        e["diagnostic"] == "layout-budget" and not e["measures"]
        for e in limits
        if e["count"] == 500
    )
    assert all(not e.get("lanes") or e["fits"] for e in limits)


def check_pairs(browser, core):
    counts = {}
    previous_cases = json.loads(
        (ROOT / "evidence/rc6" / f"timing-paired-{browser}.json").read_text()
    )["results"]
    fold_cases = {
        name: {
            "sourceSHA256": source_sha(source),
            "paper": paper,
            "theme": theme,
            "nodes": nodes,
            "edges": edges,
            "paperFold": mode,
            "paperFoldWhen": when,
        }
        for name, source, paper, theme, nodes, edges, mode, when in fold_timing_cases()
    }
    for prefix, key in (
        ("timing-paired", "packageCoreSHA256"),
        ("mode-cost", "coreSHA256"),
        ("routing-cost", "packageCoreSHA256"),
    ):
        r = report(prefix + "-" + browser)
        assert (
            r[key] == core
            and r["browser"] == browser
            and r["warmPairsPerBatch"] == 8
            and r["browserProcessPerBatch"]
        )
        if prefix == "timing-paired":
            assert r["previousArchiveSHA256"] == RC6_ZIP_SHA256
            assert r["batches"] == 4
            fields = ("rc6", "rc7", "pairedDeltaMs")
            expected = {
                "retry-48",
                "chain-120",
                "field-notes-A5",
                "field-notes-A4",
                "chain-4",
                "museum-seal-review-A5",
            }
        elif prefix == "routing-cost":
            assert r["previousArchiveSHA256"] == RC6_ZIP_SHA256 and r["batches"] == 4
            fields = ("rc6", "rc7", "pairedDeltaMs")
            expected = {"routing", "framed"}
        else:
            assert r["batches"] == 4
            fields = ("off", "enabled", "pairedDelta")
            expected = {
                "縦26・A5",
                "横12・A4",
                "分岐25・A5",
                "短い3工程・A5",
                "長い120工程・A5",
            }
        assert set(r["results"]) == expected
        for label, test in r["results"].items():
            pairs = test["pairsMs"]
            assert (
                test["samples"] == len(pairs) == r["batches"] * r["warmPairsPerBatch"]
            )
            assert all(
                len(pair) == 2 and all(math.isfinite(v) and v >= 0 for v in pair)
                for pair in pairs
            )
            before, after = zip(*pairs)
            differences = [b - a for a, b in pairs]
            for name, values in zip(fields, (before, after, differences), strict=True):
                assert test[name] == summarize(values), (prefix, label, name)
            if prefix == "timing-paired":
                assert all(
                    test[key] == previous_cases[label][key]
                    for key in (
                        "sourceSHA256",
                        "paper",
                        "nodes",
                        "edges",
                        "mode",
                        "theme",
                    )
                )
            elif prefix == "routing-cost":
                source, theme, nodes, edges = route_examples()[label]
                assert (
                    test["sourceSHA256"] == source_sha(source)
                    and test["theme"] == theme
                )
                assert test["paper"] == "A5" and test["mode"] == "proof"
                assert (test["nodes"], test["edges"]) == (nodes, edges)
                geometries = test["svgGeometry"]
                assert (
                    geometries["rc6"]["crossings"] > geometries["rc7"]["crossings"] == 0
                )
                for g in geometries.values():
                    assert g["nodes"] == nodes and g["edges"] == edges
            else:
                assert all(test[k] == v for k, v in fold_cases[label].items())
            if prefix != "mode-cost":
                assert test["batchPairedMedianMs"] == [
                    summarize(differences[i : i + 8])["medianMs"]
                    for i in range(0, len(differences), 8)
                ]
            counts[prefix + "/" + label] = len(pairs)
        assert counts and r["results"]
    return counts


def check_host(browser, core, license):
    r = report("runtime-" + browser)
    assert (
        r["archiveSHA256"] == license["runtimeSHA256"]
        and r["runtime"] == license["runtimeManifest"]
    )
    assert {s["engine"] for s in r["outcome"]["rows"]} == {
        "print",
        "beautiful",
        "mermaid",
    } and all(s["sourcePreserved"] for s in r["outcome"]["rows"])
    host = report("surimono-fold-" + browser)
    assert host["runtimeSHA256"] == {
        k: digest(ROOT / "dist" / k) for k in ("zugumi.js", "surimono-bridge.js")
    }
    assert all(
        v == digest(ROOT / "integration/surimono/upstream" / k)
        for k, v in host["sourceSHA256"].items()
    )
    assert host["invalidOptionPreservesSource"] and len(host["cases"]) == 10
    assert all(
        r["sourcePreserved"]
        and not r["crossedLabelsOrNodes"]
        and not r["missingMarkerReferences"]
        for r in host["cases"]
    )
    return len(host["cases"])


def check_public_entries(browser, bundle, ui):
    """Bind offline compatibility and landing-page checks to the shipped bytes."""
    contract = report("engine-contract-" + browser)
    assert contract["bundleSHA256"] == bundle and contract["comparisonSHA256"] == ui
    assert (
        not contract["networkRequests"] and contract["environment"]["engine"] == browser
    )
    cases = contract["checks"]
    assert len({case["name"] for case in cases}) == len(cases) == 26
    assert all(case["pass"] for case in cases)

    entry = report("kit-entry")[browser]
    assert entry["entryFileSHA256"] == digest(ROOT / "distribution/open-kit.html")
    assert entry["localJapaneseFonts"] == 0 and not entry["externalRequests"]
    assert entry["renderedSVGs"] == 2
    links = entry["paperLinks"]
    assert links["folded-book"] == {
        "pages": 14,
        "sha256": digest(OUT / "examples/paper-examples.pdf"),
    }
    assert links["paper-manuscripts"]["sha256"] == digest(OUT / "paper-manuscripts.zip")
    assert links["folded-demo"]["settings"][-1] == "branches"
    assert links["folded-demo"]["nodes"] == links["folded-demo"]["edges"] == 25
    assert links["routing-demo"]["nodes"] == 5 and links["routing-demo"]["edges"] == 6
    return {"engineChecks": len(cases), "kitLinks": len(links)}


def check_reader_paper(browser, core):
    evidence = report("reader-paper-" + browser)
    assert evidence["engine"] == browser and evidence["bundleSHA256"] == core
    assert not evidence["errors"] and not evidence["failedResponses"]
    assert evidence["mobileWidth"] == 390 and len(evidence["trials"]) == 6
    assert evidence["downloadedSVG"]["embeddedFontAndOFL"]
    assert "交差 0 か所" in evidence["after"][1] and "2列" in evidence["branch"][1]
    return evidence["readerSHA256"]


def check_batch_compatibility(bundle, ui):
    export = report("legacy-batch-export")
    assert export["bundleSHA256"] == bundle and export["comparisonSHA256"] == ui
    assert export["systemJapaneseFonts"] == 0 and export["pngsChecked"] == 5
    assert export["checkedSourceBytes"] == 2 and export["externalTheme"] == "shiokaze"
    assert all(
        export[key]
        for key in (
            "checkedStandaloneText",
            "excludedUnusedThemeMetadata",
            "missingGlyphRejected",
            "failurePreservedPreviousZip",
            "oversizedPngRejectedBeforeRaster",
            "oversizedPngPreservedExistingZip",
            "protectedThemeInput",
        )
    )
    drawings = export["accepted"]
    assert len(drawings) == 4 and all(row["embeddedFont"] for row in drawings)
    assert Counter(row["paper"] for row in drawings) == {"A4": 2, "A5": 2}
    return {"svg": len(drawings), "png": export["pngsChecked"]}


def check_controls(browser, bundle, ui):
    controls = report("fold-controls-" + browser)
    visit = report("fold-session-" + browser)
    for r in (controls, visit):
        assert r["bundleSHA256"] == bundle and r["comparisonSHA256"] == ui
    assert controls["acceptedRecipeVersions"] == [1, 2, 3]
    assert (
        controls["disabledModeRetainsPreference"]
        and controls["invalidRecipePreservedDrawing"]
        and controls["elongatedFitsA4BeforeAndAfterFolding"]
        and controls["printHidesControls"]
    )
    assert set(controls["foldConditions"]) == {"overflow", "elongated"}
    assert {344, 390, 768, 1280} <= set(controls["checkedViewportWidths"])
    assert (
        visit["minutes"] >= 15
        and visit["loops"] > 0
        and visit["paperStates"] == 26 * visit["loops"]
        and visit["staleCompletedOrFailedCallsIgnored"] == 2 * visit["loops"]
        and visit["recipesImportedAndUndone"] == visit["loops"]
    )
    assert visit["svgURLsCreated"] - visit["svgURLsRevoked"] == visit["liveSVGs"] <= 2
    assert sum(visit["results"].values()) == visit["paperStates"] and set(
        visit["results"]
    ) == {"normal", "rows", "columns", "rejected"}
    return {
        "minutes": visit["minutes"],
        "loops": visit["loops"],
        "paperStates": visit["paperStates"],
    }


def verify_timing_figure():
    path = OUT / "performance.svg"
    chart = ElementTree.parse(path).getroot()
    namespace = "{http://www.w3.org/2000/svg}"
    assert chart.attrib["role"] == "img" and chart.findtext(namespace + "title")
    summary = chart.findtext(namespace + "desc")
    metadata = "".join(chart.find(namespace + "metadata").itertext())
    assert "SIL OPEN FONT LICENSE" in metadata and not chart.findall(
        ".//" + namespace + "text"
    )
    for browser, title in (("chromium", "Chromium"), ("webkit", "WebKit")):
        source = OUT / f"mode-cost-{browser}.json"
        assert f"{source.name} SHA-256 {digest(source)}" in metadata
        rows = report(f"mode-cost-{browser}")["results"]
        assert all(
            f"{title} {r['pairedDelta']['medianMs']:+.2f}" in summary
            for r in rows.values()
        )
    return digest(path)


def check_fontless(browser, bundle, ui):
    result = report("fontless-manuscripts-" + browser)
    assert (
        result["coreSHA256"] == bundle["dist/zugumi.js"]
        and result["comparisonSHA256"] == ui
    )
    assert result["corpusArchiveSHA256"] == digest(OUT / "paper-manuscripts.zip")
    assert result["systemJapaneseFonts"] == 0 and not result["browserErrors"]
    assert result["browser"] == browser and result["sourceCodepoints"] > 0
    assert set(result["woffCoverage"]) == {"Noto Serif CJK JP", "Noto Sans CJK JP"}
    assert min(result["woffCoverage"].values()) >= result["sourceCodepoints"]
    inputs = paper_sources()
    assert result["files"] == len(inputs) and set(result["manuscripts"]) == set(inputs)
    assert (
        result["proofModeByPaper"] == ["A4", "A5"]
        and result["settings"]["paperFold"] == "branches"
    )
    for v in result["manuscripts"].values():
        assert len(v) == 2 and all(
            status in {"fit", "paper.overflow", "paper.below-minimum"} for status in v
        )
    assert all(result["counts"][size + ".viewSVG"] == len(inputs) for size in PAPERS)
    statuses = result["manuscripts"].values()
    for i, size in enumerate(("A4", "A5")):
        for status, count in Counter(row[i] for row in statuses).items():
            assert result["counts"][f"{size}.{status}"] == count
    assert result["counts"]["sheetsWithVisibleHoldLabel"] > 0
    assert (
        0
        < result["counts"]["manuscriptsUsingViewButton"]
        <= result["counts"]["manuscriptsOfferingViewButton"]
    )
    return {
        "files": result["files"],
        "outcomes": result["counts"],
        "sourceCodepoints": result["sourceCodepoints"],
    }


def verify():
    version = json.loads((ROOT / "package.json").read_text())["version"]
    assert version == "0.1.0-rc.7"
    bundle = bundle_hashes()
    ui = comparison_hashes()
    core = bundle["dist/zugumi.js"]
    old = json.loads((ROOT / "evidence/rc6/verification.json").read_text())[
        "bundleSHA256"
    ]["dist/zugumi.js"]
    license = verify_distribution(core)
    verify_input_limits(core)
    proof = verify_print(core)
    proof["foldedExport"] = verify_folded_export(bundle, ui)
    proof["performanceSVG"] = verify_timing_figure()
    batch = check_batch_compatibility(bundle, ui)
    verify_output_fonts()
    geometry = verify_geometry()
    sensitivity = report("routing/font-width-sensitivity")
    assert sensitivity["coreSha256"] == core and len(sensitivity["rows"]) == 60
    assert all(
        row["contentPreserved"] and not row["safetyIssues"]
        for row in sensitivity["rows"]
    )
    trial = report("routing/font-width-candidate")
    assert trial["releaseCoreSha256"] == core and trial["adopted"] is False
    assert trial["suites"]["cachedManuscripts"]["inputs"] == 480
    geometry["fontWidthCases"] = len(sensitivity["rows"])
    checks = {"previousArchiveSHA256": RC6_ZIP_SHA256}
    for browser in BROWSERS:
        checks[browser] = {
            **check_existing(browser, core, old),
            **check_manuscripts(browser, core, old),
            "hostCases": check_host(browser, core, license),
            "publicEntries": check_public_entries(browser, bundle, ui),
            "readerAssets": check_reader_paper(browser, core),
            "paperSession": check_controls(browser, bundle, ui),
            "timingPairs": check_pairs(browser, core),
            "fontless": check_fontless(browser, bundle, ui),
        }
    assert checks["chromium"]["readerAssets"] == checks["webkit"]["readerAssets"]
    gates = unit_results()
    python = python_checks()
    subprocess.run(
        [sys.executable, "scripts/make_preview_fonts.py", "--check"],
        cwd=ROOT,
        check=True,
    )
    target = OUT / "verification.json"
    receipt = {
        "release": version,
        "unit": gates,
        "pythonPassed": python,
        "guideLinksChecked": local_links(),
        "browserChecks": checks,
        "batchCompatibility": batch,
        "geometry": geometry,
        "proofSHA256": proof,
        "runtimeSHA256": license["runtimeSHA256"],
        "bundleSHA256": bundle,
        "comparisonSHA256": ui,
        "distributionSHA256": {
            "dist/" + k: v for k, v in file_manifest(ROOT / "dist").items()
        },
        "evidenceSHA256": file_manifest(OUT, target),
    }
    write_json(target, receipt)
    print(
        f"{version}: {gates['bunTests']} Bun tests, {python} Python tests, {len(receipt['evidenceSHA256'])} evidence files"
    )


if __name__ == "__main__":
    verify()
