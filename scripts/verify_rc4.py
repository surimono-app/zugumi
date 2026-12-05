"""Reconcile RC4 acceptance records with the files that ship in the offline kit."""

from base64 import b64decode
from collections import Counter
from hashlib import sha256
from io import BytesIO
from itertools import product
import json
import math
from pathlib import Path
import re
from statistics import median
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import fitz
from PIL import Image

from benchmark import chain, summarize
from browser_env import FIELD, PIN, ROOT, bundle_hashes, comparison_hashes, write_json
from corpus import CASES, THEMES
from host_roundtrip_driver import PAPER, UPSTREAM, UPSTREAM_FILES, UPSTREAM_SHA
from package_runtime import create_runtime
from rc3_performance import retry_chain
from review_print_geometry import (
    EVIDENCE,
    EXPECTED,
    RC3_ZIP_SHA256,
    check_geometry,
    digest,
)
from verify_candidate import local_links, unit_results
from verify_rc2 import check_boundaries
import verify_rc3 as rc3

BROWSERS = ("chromium", "webkit")
PROOF_ORDER = [("A5", "rc4"), ("A5", "rc3"), ("A4", "rc4"), ("A4", "rc3")]
SOURCE = ROOT / "fixtures/field-notes.mmd"


def read(target):
    return json.loads((EVIDENCE / target).read_text())


def tree(folder, paths):
    checksum = sha256()
    for p in sorted(paths):
        checksum.update(
            p.relative_to(folder).as_posix().encode() + b"\0" + p.read_bytes() + b"\0"
        )
    return checksum.hexdigest()


def check_set(rows, fields, expected):
    assert Counter(tuple(row[field] for field in fields) for row in rows) == Counter(
        expected
    ), fields


def disk_files(directory, inventory):
    assert inventory, "空のファイル一覧"
    for name, checksum in inventory.items():
        path = (directory / name).resolve()
        assert path.is_relative_to(directory.resolve()) and digest(path) == checksum, (
            name
        )


def current(record, bundle, ui=None):
    rc3.check_hashes(record, bundle, ui)


def browser_id(record, engine):
    env = record.get("environment") or record.get("browser")
    if isinstance(env, dict):
        assert env["engine"] == engine and env[engine] == PIN[engine]
    else:
        assert (record.get("browser") or record["engine"]) == engine and record[
            "version"
        ] == PIN[engine]


def pdf_info(path, sizes):
    with fitz.open(path) as doc:
        assert len(doc) == len(sizes), path
        for page, paper in zip(doc, sizes, strict=True):
            mm = (148, 210) if paper == "A5" else (210, 297)
            assert all(
                abs(v * 25.4 / 72 - m) < 0.7
                for v, m in zip(page.rect[2:], mm, strict=True)
            ), path
            assert page.get_text().strip(), path


def distribution(bundle):
    audit = json.loads((ROOT / "evidence/bundle-contents.json").read_text())
    assert digest(ROOT / "scripts/build.ts") == audit["buildScriptSHA256"]
    assert set(audit["files"]) == {
        "zugumi.js",
        "surimono-bridge.js",
        "beautiful-1.1.3.js",
    }
    for name, r in audit["files"].items():
        p = ROOT / "dist" / name
        assert digest(p) == r["sha256"] and p.stat().st_size == r["bytes"], name
    declarations = ROOT / "dist/types"
    decls = list(declarations.rglob("*.d.ts"))
    types = json.loads((ROOT / "evidence/types-consumer.json").read_text())
    assert (
        len(decls) == types["declarationFileCount"] > 0
        and tree(declarations, decls) == types["declarationTreeSHA256"]
    )
    assert (
        types["strict"]
        and not types["skipLibCheck"]
        and types["runtimeDependenciesInstalledInClient"] == 0
    )
    for name in ("zugumi.js", "surimono-bridge.js"):
        assert not audit["files"][name]["npmPackages"]
    assert set(audit["files"]["beautiful-1.1.3.js"]["npmPackages"]) == {
        "elkjs",
        "entities",
        "beautiful-mermaid",
    }
    report = read("distribution-inputs.json")
    assert (
        report["previousArchiveSHA256"] == RC3_ZIP_SHA256
        and report["coreSHA256"] == bundle["dist/zugumi.js"]
    )
    assert not report["coreNpmPackages"] and not report["bridgeNpmPackages"]
    legal = {
        str(p.relative_to(ROOT)) for p in (ROOT / "licenses").rglob("*") if p.is_file()
    }
    assert len(legal) == report["unchangedLicenseFiles"]
    assert set(report["unchangedSHA256"]) == legal | {
        "bun.lock",
        rc3.MERMAID,
        "dist/beautiful-1.1.3.js",
        "scripts/browser-lock.json",
        "THIRD-PARTY-NOTICES.md",
    }
    disk_files(ROOT, report["unchangedSHA256"])
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "runtime.zip"
        manifest = create_runtime(path, host_mermaid=ROOT / rc3.MERMAID)
        assert (
            manifest == report["runtimeManifest"]
            and digest(path) == report["runtimeSHA256"]
        )
        with ZipFile(path) as z:
            assert z.testzip() is None and len(z.namelist()) == report["recipientFiles"]
            assert {
                "THIRD-PARTY-NOTICES.html",
                "THIRD-PARTY-NOTICES.md",
                "runtime.json",
            }.issubset(z.namelist())
            assert not any(
                n.startswith(("src/", "tests/", "comparison/")) for n in z.namelist()
            )
        for engine in BROWSERS:
            run = read(f"runtime-{engine}.json")
            browser_id(run, engine)
            assert (
                run["archiveSHA256"] == digest(path)
                and run["hostMermaidSHA256"] == bundle[rc3.MERMAID]
            )
            assert (
                run["runtime"] == manifest
                and not run["externalRequests"]
                and run["localNoticeLinks"] > 0
            )
            rows = run["cyclicProof"]
            assert len(rows) == 4 and all(
                r["fits"] and r["edges"] == 5 and r["nodes"] == 4 for r in rows
            )
            out = run["outcome"]
            assert out["version"] == manifest["version"] and out["bridge"]
            assert {
                r["engine"]
                for r in out["rows"]
                if r["sourcePreserved"] and r["terminalLabel"]
            } == {"print", "beautiful", "mermaid"}
    return {
        "runtimeSHA256": report["runtimeSHA256"],
        "files": report["recipientFiles"],
        "unchangedLicenseFiles": len(legal),
        "declarations": len(decls),
    }


def roundtrip(engine, bundle, r=None):
    if r is None:
        r = read(f"roundtrip-{engine}.json")
    browser_id(r, engine)
    current(r, bundle)
    assert not r["pageErrors"] and not r["externalRequests"]
    assert r["bridgeSHA256"] == digest(ROOT / "dist/surimono-bridge.js")
    assert r["upstreamCommit"] == UPSTREAM_SHA and r["upstreamSHA256"] == UPSTREAM_FILES
    disk_files(UPSTREAM, UPSTREAM_FILES)
    reference = json.loads((ROOT / "evidence/host-roundtrip-chromium.json").read_text())
    check_set(
        r["cases"],
        ("case", "result"),
        [(v["case"], v["result"]) for v in reference["cases"]],
    )
    for row in r["cases"]:
        if row["result"] == "accepted":
            assert (
                row["sourcePreserved"]
                and not row["crossedLabelsOrNodes"]
                and not row["orphanedClusterTitles"]
                and not row["missingMarkerReferences"]
            ), row["case"]
        else:
            assert row["originalSourceRestored"] and row["diagnostics"], row["case"]
    extra = "full-height-layout-inside-box-model"
    check_boundaries([x for x in r["boundaries"] if x["case"] != extra], engine)
    [height] = [x for x in r["boundaries"] if x["case"] == extra]
    assert (
        abs(height["printedAdditionalScale"] - 1) < 0.002
        and abs(height["paperHeightPt"] - (PAPER["A5"][1] - 34) / 1.25) < 0.01
    )
    ink = {v["protectionEnabled"]: v for v in r["inkComparison"]}
    assert (
        ink[False]["pruneInk"] > 0
        and ink[True]["pruneCount"] == ink[True]["pruneInk"] == 0
    )
    return {
        "cases": len(r["cases"]),
        "boundaries": len(r["boundaries"]),
        "fullHeightScale": height["printedAdditionalScale"],
    }


def review(engine, core):
    review = read(f"review-{engine}.json")
    browser_id(review, engine)
    assert (
        review["sourceSHA256"] == digest(SOURCE)
        and review["rc3ArchiveSHA256"] == RC3_ZIP_SHA256
    )
    assert review["coreSHA256"] == core and not review["externalRequests"]
    assert set(review["cases"]) == {f"{v}-{s}" for s, v in PROOF_ORDER}
    check_geometry(review["cases"])
    return len(review["cases"])


def host_checks(engine, bundle, ui):
    host = read(f"host-{engine}.json")
    current(host, bundle, ui)
    browser_id(host, engine)
    baseline = json.loads((ROOT / f"evidence/rc3/host-{engine}.json").read_text())
    assert {x["name"] for x in baseline["checks"]} <= {
        x["name"] for x in host["checks"]
    }
    assert not host["networkRequests"] and all(row["pass"] for row in host["checks"])
    return len(host["checks"])


def font_matrix(engine, bundle, ui, fonts=None):
    if fonts is None:
        fonts = read(f"font-matrix-{engine}.json")
    current(fonts, bundle, ui)
    assert (
        fonts["selections"] == 480
        and len(fonts["matrix"])
        == len({r["selection"] for r in fonts["matrix"]})
        == fonts["sheetsPerEnvironment"]
        == 960
    )
    assert not fonts["otherDifferences"] and fonts["differentSheets"] == len(
        fonts["nativeInkWidthOnly"]
    )
    assert all(
        not v["outlineOrAdvanceDifferences"] for v in fonts["fontShapes"].values()
    )
    for key in ("systemFontsInstalled", "systemJapaneseFontsAbsent"):
        assert not fonts[key]["issues"] and not fonts[key]["externalRequests"]
        browser_id(fonts[key], engine)
    assert fonts["systemFontsInstalled"]["systemJapaneseFontconfigFaces"] > 0
    portable = fonts["systemJapaneseFontsAbsent"]
    assert portable["systemJapaneseFontconfigFaces"] == 0
    faces = {"Noto Sans CJK JP", "Noto Serif CJK JP"}
    assert (
        faces
        == set(fonts["fontShapes"])
        == set(portable["previewFonts"]["availableFromBundle"])
    )
    assert {
        (r["family"], r["status"]) for r in portable["previewFonts"]["registered"]
    } >= {(name, "loaded") for name in faces}
    selections = {row["selection"]: row for row in fonts["matrix"]}
    assert set(selections) == {
        "/".join(key)
        for key in product(
            CASES,
            ("print", "mermaid", "beautiful"),
            THEMES,
            ("view", "proof"),
            ("A4", "A5"),
        )
    }
    outcomes = fonts["outcomes"]
    assert all(
        0 <= row[key] < len(outcomes)
        for row in selections.values()
        for key in ("installed", "portable")
    )
    assert sorted(
        row["selection"]
        for row in selections.values()
        if row["installed"] != row["portable"]
    ) == sorted(fonts["nativeInkWidthOnly"])
    for size in ("A4", "A5"):
        # This is the exact manuscript, engine and theme shown in the original font failure.
        view = outcomes[
            selections[f"field-notes/beautiful/shoseki/view/{size}"]["portable"]
        ]
        assert (
            view["accepted"]
            and view["canSave"]
            and view["fileMatches"]
            and view["textRuns"] >= 19
        )
        proof = outcomes[
            selections[f"field-notes/beautiful/shoseki/proof/{size}"]["portable"]
        ]
        if not proof["accepted"]:
            assert (
                proof["refusal"] == proof["proofHelp"]
                and "配置には" in proof["refusal"]
            )
    return fonts["sheetsPerEnvironment"]


def manuscripts(engine, core):
    m = read(f"manuscripts-{engine}.json")
    browser_id(m, engine)
    assert (
        m["coreSHA256"] == core
        and not m["externalRequests"]
        and (m["engine"], m["mode"]) == ("print", "proof")
    )
    sources = {p.stem: p for p in (ROOT / "fixtures/manuscripts").glob("*.mmd")}
    check_set(m["results"], ("case", "paper"), product(sources, ("A4", "A5")))
    for v in m["results"]:
        assert (
            v["sourceSHA256"] == digest(sources[v["case"]])
            and v["fits"]
            and v["nodes"] > 0
        )
        assert (
            v["selfIntersections"] == 0
            and v["endpointDirectionChecks"]
            == v["shapeBoundaryChecks"]
            == 2 * v["edges"]
        )
    return len(m["results"])


def group_headings(engine, core):
    group = read(f"group-headings-{engine}.json")
    browser_id(group, engine)
    assert group["bundleSha256"] == core and not group["externalRequests"]
    check_set(
        group["cases"],
        ("style", "scale", "direction"),
        list(product(("band", "tab", "outline"), (1, 0.8), ("TD",)))
        + [("tab", 1, d) for d in ("TD", "LR", "BT", "RL")],
    )
    assert all(
        v["minEm"] >= 0.39
        and min(v["leftMm"], v["topMm"], v["rightMm"], v["groupGapMm"]) > 0
        for v in group["cases"]
    )
    return len(group["cases"])


def route_meter(engine, bundle, ui):
    meter = read(f"route-meter-{engine}.json")
    browser_id(meter, engine)
    current(meter, bundle, ui)
    assert (
        not meter["externalRequests"]
        and not meter["pageErrors"]
        and len(meter["checks"]) >= 3
    )
    assert {v["edgeId"] for v in meter["fieldNotes"]} == {
        f"L_{a}_{b}_0" for a, b in EXPECTED
    }
    assert (
        len(meter["markers"]) == 5
        and 0 < meter["overflowScale"] < 1
        and meter["highlightPixelsOutsideCaption"] > 0
    )
    assert (
        not meter["touch"]["overflow"]
        and meter["touch"]["highlightVisible"]
        and meter["touch"]["touchHeight"] >= 44
    )
    return len(meter["fieldNotes"])


def workbench(engine, bundle, ui):
    work = read(f"workbench/visual-{engine}.json")
    browser_id(work, engine)
    current(work, bundle, ui)
    assert (
        not work["pageErrors"]
        and not work["externalRequests"]
        and (
            work["print"]["pages"] == 2
            if engine == "chromium"
            else work["print"] is None
        )
    )
    assert set(work["screenshots"]) == {
        f"{engine}-{s}.png" for s in ("desktop", "phone", "loupe")
    }
    for path in work["screenshots"]:
        with Image.open(EVIDENCE / "workbench" / path) as image:
            image.verify()
    return len(work["screenshots"])


def upstream_pixels(engine, core, u=None, *, previous_sha=RC3_ZIP_SHA256):
    if u is None:
        u = read(f"upstream-pixels-{engine}.json")
    browser_id(u, engine)
    assert (
        u["coreSHA256"] == core
        and u["previousArchiveSHA256"] == previous_sha
        and not u["externalRequests"]
    )
    check_set(
        u["rows"],
        ("engine", "theme", "paper"),
        product(("mermaid", "beautiful"), THEMES, ("A4", "A5")),
    )
    assert all(
        not x["differentPixels"]
        and min(x["rasterSize"]) > 0
        and re.fullmatch(r"[a-f0-9]{64}", x["rgbSHA256"])
        for x in u["rows"]
    )
    return len(u["rows"])


def timing(engine, core, timings=None, *, previous_sha=RC3_ZIP_SHA256, versions=("rc3", "rc4")):
    if timings is None:
        timings = read(f"timing-{engine}.json")
    browser_id(timings, engine)
    assert (
        timings["coreSHA256"] == core
        and timings["previousArchiveSHA256"] == previous_sha
        and not timings["externalRequests"]
    )
    fixtures = {
        "field-notes-A4": FIELD,
        "field-notes-A5": FIELD,
        "retry-48": retry_chain(48),
        "chain-120": chain(120),
    }
    check_set(
        timings["rows"], ("scenario", "version"), product(fixtures, versions)
    )
    for row in timings["rows"]:
        assert (
            sha256(fixtures[row["scenario"]].encode()).hexdigest()
            == row["sourceSHA256"]
        )
        assert (
            len(row["firstInBatchMs"]) == timings["rounds"] >= 1
            and len(row["warmMs"]) == timings["warmSamplesPerCase"] >= 1
        )
        assert all(
            math.isfinite(t) and t > 0 for t in row["warmMs"] + row["firstInBatchMs"]
        )
        assert row["summary"] == summarize(row["warmMs"])
    return len(timings["rows"])


def walk(engine, bundle, ui):
    report = read(f"walk-{engine}.json")
    if "failedStage" in report:
        raise ValueError(
            f"{engine} の長時間切替が完走していません: {report['failedStage']} / {report.get('lastProgress')}"
        )
    browser_id(report, engine)
    current(report, bundle, ui)
    assert (
        report["selectorCombinations"] == 480 and report["completedSelections"] >= 480
    )
    assert (
        report["seconds"] >= 480
        and report["sheetResults"] == 2 * report["completedSelections"]
    )
    assert (
        report["sourceHeadingAndDownloadMatch"]
        and sum(report["observed"].values()) == report["completedSelections"]
    )
    assert (
        report["blobURLMatchesDisplayedSheets"]
        and not report["externalRequests"]
        and not report["pageErrors"]
    )
    route = report["routeInspection"]
    assert (
        route["enabled"] is True
        and route["openedSheets"] > 0
        and route["measuredEdges"] > 0
    )
    assert report["pauseBetweenSelectionsMs"] == 430
    summary = {
        "completedSelections": report["completedSelections"],
        "seconds": report["seconds"],
        "pauseBetweenSelectionsMs": report["pauseBetweenSelectionsMs"],
        "openedSheets": route["openedSheets"],
        "measuredEdges": route["measuredEdges"],
    }
    if engine == "chromium":
        memory = report["retainedMemoryCheck"]
        assert set(memory) == {"initialAfterGC", "finalBeforeGC", "finalAfterGC"}
        for sample in memory.values():
            assert 0 < sample["heap"]["usedSize"] <= sample["heap"]["totalSize"]
            assert (
                sample["linuxProcessMemory"]["sumPssKiB"] > 0
                and sample["dom"]["documents"] > 0
            )
        summary["retainedHeapBytesAfterGC"] = [
            memory[key]["heap"]["usedSize"]
            for key in ("initialAfterGC", "finalAfterGC")
        ]
    return summary


def retained_failure():
    report = read("fast-switch-crash-chromium.json")
    browser_id(report, "chromium")
    assert (
        report["failedStage"] == "browser-crash"
        and report["lastProgress"]["completedSelections"] > 0
    )
    return {
        "failedStage": report["failedStage"],
        "completedSelections": report["lastProgress"]["completedSelections"],
        "evidenceSHA256": digest(EVIDENCE / "fast-switch-crash-chromium.json"),
    }


def journals(engine, bundle, ui):
    core = bundle["dist/zugumi.js"]
    return {
        "reviewedManuscript": review(engine, core),
        "corpus": rc3.corpus_results(engine, bundle),
        "cycles": rc3.verify_cycles(engine, bundle),
        "hostChecks": host_checks(engine, bundle, ui),
        "roundtrip": roundtrip(engine, bundle),
        "fontComparisons": font_matrix(engine, bundle, ui),
        "manuscriptSheets": manuscripts(engine, core),
        "groupHeaders": group_headings(engine, core),
        "measuredEdges": route_meter(engine, bundle, ui),
        "workbenchScreenshots": workbench(engine, bundle, ui),
        "unchangedUpstreamImages": upstream_pixels(engine, core),
        "timingScenarios": timing(engine, core),
        "routeWalk": walk(engine, bundle, ui),
    }


def specimens(core):
    from xml.etree import ElementTree as ET

    base = EVIDENCE / "specimens"
    manifest = read("specimens/specimens.json")
    assert (
        manifest["coreSHA256"] == core
        and manifest["sourceSHA256"] == digest(SOURCE)
        and not manifest["externalRequests"]
    )
    assert set(manifest["files"]) == {
        "field-notes-a4.svg",
        "field-notes-a5.svg",
        "comparison-a5.png",
        "routing-detail.png",
        "field-notes-proof.pdf",
    }
    disk_files(base, manifest["files"])
    assert [(r["size"], r["version"]) for r in manifest["pages"]] == PROOF_ORDER
    assert all(min(r["svgMarginMm"]) >= 14.94 for r in manifest["pages"])
    pdf_info(base / "field-notes-proof.pdf", [s for s, _ in PROOF_ORDER])
    for engine in BROWSERS:
        r = read(f"editorial-proof-{engine}.json")
        browser_id(r, engine)
        assert r["coreSHA256"] == core and r["pdfSHA256"] == digest(
            base / "field-notes-proof.pdf"
        )
        assert not r["localJapaneseFonts"] and not r["externalRequests"]
        assert [(p["paper"], p["version"]) for p in r["pages"]] == PROOF_ORDER
        for i, page in enumerate(r["pages"], 1):
            assert page["page"] == i and len(page["solidPaths"]) == len(EXPECTED) - 1
            if page["version"] == "rc4":
                ink = page["dottedEntryRaster"]
                assert (
                    ink["darkRuns"] >= 2
                    and ink["clearRuns"] >= 2
                    and ink["sampledShaftMm"] >= 4
                )
        check_set(r["standalone"], ("paper",), [("A4",), ("A5",)])
        for item in r["standalone"]:
            svg = base / f"field-notes-{item['paper'].lower()}.svg"
            assert item["sha256"] == digest(svg) and set(item["fonts"]) == set(
                PIN["fonts"]
            )
            doc = ET.parse(svg)
            css = "".join(
                el.text or "" for el in doc.iter("{http://www.w3.org/2000/svg}style")
            )
            embedded = {
                sha256(b64decode(data)).hexdigest()
                for data in re.findall(r"data:font/woff;base64,([A-Za-z0-9+/=]+)", css)
            }
            assert embedded == {v["sha256"] for v in item["fonts"].values()}
            assert {v["family"] for v in item["paintedGlyphs"]} == set(PIN["fonts"])
            assert all(
                v["loaded"] and v["sampled"] == v["distinct"] >= 2
                for v in item["paintedGlyphs"]
            )
    return manifest["files"]


def comparison(bundle):
    r = read("engine-comparison-a5.json")
    current(r, bundle)
    browser_id(r, "chromium")
    assert (
        not r["externalRequests"]
        and r["a5Mm"] == [148, 210]
        and r["textBodyMm"] == [118, 180]
    )
    assert r["sourceSHA256"] == digest(SOURCE) and r["themeSHA256"] == digest(
        ROOT / "fixtures/themes/shiokaze.json"
    )
    assert set(r["outputSHA256"]) == {
        "engine-comparison-a5.png",
        "engine-comparison-a5.pdf",
    }
    disk_files(EVIDENCE, r["outputSHA256"])
    pdf_info(EVIDENCE / "engine-comparison-a5.pdf", ["A5", "A5"])
    check_set(r["records"], ("engine",), [("beautiful",), ("print",)])
    for v in r["records"]:
        width, height = v["naturalSizeMm"]
        scale = min(1, 118 / width, 180 / height)
        assert math.isclose(v["paperScale"], scale) and v["fitsAtNominalScale"] == (
            v["engine"] == "print"
        )
        assert v["semantics"] == {
            "nodes": 14,
            "groups": 2,
            "directedEdges": 14,
            "edgeCaptions": 3,
            "groupMemberships": 14,
            "decisionDiamonds": 1,
            "dashedEdges": 1,
        }
        for k, n in {"node": 9, "edge": 7.5, "group": 9.5}.items():
            assert (
                abs(v["nominalPt"][k] - n) < 0.001
                and abs(v["onPaperPt"][k] - n * scale) < 0.001
            )
            assert (
                abs(v["screenVerifiedPt"][k] - n * scale) < 0.015
                and abs(v["pdfVerifiedPt"][k] - n * scale) < 0.04
            )
    return {row["engine"]: row["paperScale"] for row in r["records"]}


def route_sets():
    directory = ROOT / "src/layout"
    source = tree(directory, directory.glob("*.ts"))
    script = digest(ROOT / "scripts/compare-routing-corpus.ts")
    result = {}
    for filename, count, seed, expected in [
        ("routing-corpus.json", 360, 272, (360, 233)),
        ("routing-boundaries.json", 900, 235790, (840, 483)),
    ]:
        r = read(filename)
        assert (
            r["generatorSHA256"] == script
            and r["candidate"]["layoutSourceSha256"] == source
        )
        assert (
            r["baseline"]["layoutSourceSha256"]
            == "f8504302e465cfb33f563c11c178c3aed194661151fff8c87536ce6c15f761de"
        )
        assert (r["samples"], r["seed"]) == (count, seed) and not r["regressions"]
        before, after = r["baseline"], r["candidate"]
        assert (before["layouts"], before["fit"]) == expected
        for metric, total in (("placement", "layouts"), ("paperFit", "fit")):
            counts = r[metric]
            assert sum(counts.values()) == count and counts["baselineOnly"] == 0
            assert (
                counts["both"] == before[total]
                and counts["both"] + counts["candidateOnly"] == after[total]
            )
        assert (
            after["selfIntersectingEdges"] == 0
            and after["bends"] < before["bends"]
            and after["shortArrowApproaches"] < before["shortArrowApproaches"]
        )
        if count == 900:
            checks = r["samplesWithPastRegressions"]
            assert {v["sample"] for v in checks} == {332, 813, 868}
            assert all(
                v["before"]["stats"]["fit"] and v["after"]["stats"]["fit"]
                for v in checks
            )
        result[filename] = {
            "samples": count,
            "layoutSourceSHA256": source,
            "placement": r["placement"],
            "paperFit": r["paperFit"],
            "selfIntersectingEdges": after["selfIntersectingEdges"],
        }
    return result


def kit():
    paths = {
        "field-book": (EVIDENCE / "specimens/field-notes-proof.pdf", 4),
        "field-engines": (EVIDENCE / "engine-comparison-a5.pdf", 2),
        "paper-sample": (
            ROOT / "evidence/portable-preview/beautiful-book-a4-a5.pdf",
            2,
        ),
        "all-samples": (ROOT / "evidence/paper-samples.pdf", 24),
        "cycle-book": (ROOT / "evidence/rc3/gallery/themes-a5.pdf", 10),
    }
    evidence = read("kit-entry.json")
    assert set(evidence) == set(BROWSERS)
    for engine, entry in evidence.items():
        assert entry["entryFileSHA256"] == digest(ROOT / "distribution/open-kit.html")
        assert (
            entry["browserVersion"] == PIN[engine]
            and entry["localJapaneseFonts"] == 0
            and not entry["externalRequests"]
        )
        assert (
            entry["renderedSVGs"]
            == entry["cycleProofSVGs"]
            == entry["fieldProofSVGs"]
            == 2
            and entry["fieldOverlaySHA256"]
            == digest(EVIDENCE / "field-notes-overlay.html")
            and entry["galleryCards"] == 10
        )
        if engine == "chromium":
            screenshot = EVIDENCE / "kit-entry-chromium.png"
            assert entry["fieldProofScreenshotSHA256"] == digest(screenshot)
            with Image.open(screenshot) as image:
                assert image.format == "PNG" and min(image.size) > 0
                image.verify()
        assert set(entry["paperLinks"]) == set(paths)
        for key, (path, pages) in paths.items():
            with fitz.open(path) as doc:
                assert len(doc) == pages
            assert entry["paperLinks"][key] == {"pages": pages, "sha256": digest(path)}
    return {k: p for k, (_, p) in paths.items()}


def batch(bundle, ui):
    r = read("batch-export.json")
    current(r, bundle, ui)
    assert r["systemJapaneseFonts"] == 0 and not r["externalRequests"]
    assert (
        len(r["accepted"]) == 4
        and r["pngsChecked"] == 5
        and r["oversizePngPixels"][1] > 1440
    )
    assert all(
        row["embeddedFont"] and row["nodes"] > 0 and row["edges"] > 0
        for row in r["accepted"]
    )
    for flag in (
        "missingGlyphRejected",
        "failurePreservedPreviousZip",
        "checkedSourceBytes",
        "checkedStandaloneText",
        "oversizedPngRejectedBeforeRaster",
        "oversizedPngPreservedExistingZip",
        "protectedThemeInput",
        "excludedUnusedThemeMetadata",
    ):
        assert r[flag], flag
    return {"svg": 4, "png": 5}


def paper_window(core):
    r = read("paper-window.json")
    disk_files(ROOT, r["inputsSHA256"])
    assert {
        "fixtures/field-notes.mmd",
        "fixtures/layout/field-notes-a5.json",
        "fixtures/themes/shiokaze.json",
        "scripts/sweep-paper-window.ts",
        "scripts/field-notes-manuscript.ts",
        "scripts/check_paper_window.py",
    } == set(r["inputsSHA256"])
    layout = ROOT / "src/layout"
    assert r["packageCoreSHA256"] == core and r["layoutSourceSHA256"] == tree(
        layout, layout.glob("*.ts")
    )
    assert (
        r["sourceSHA256"] == digest(SOURCE)
        and r["fixtureEnvironment"]["chromium"] == PIN["chromium"]
    )
    deltas = [i / 4 for i in range(-20, 21)]
    assert r["widthHeightDeltaPercent"] == deltas and set(r["themes"]) == {
        "sumikei",
        "shiokaze",
        "senmei",
    }
    assert set(r["svgCalibration"]) == {"shiokaze", "senmei"}
    for sample in r["svgCalibration"].values():
        assert digest(ROOT / sample["file"]) == sample["fileSHA256"] and set(
            sample["samples"]
        ) == {"node", "edge", "group"}
    summary = {}
    for name, row in r["themes"].items():
        assert (
            row["tested"] == len(deltas) ** 2
            and row["fit"] + row["overflow"] == row["tested"]
        )
        assert row["heightReversals"] == row["widthReversals"] == 0
        assert (
            row["nominalBodyMm"] == [118, 180]
            and row["minimumCanvasToFrameInkMm"] >= 0
            and row["minimumPaperToFrameInkMmAmongFits"] >= 0
        )
        assert [e["widthDeltaPct"] for e in row["envelope"]] == deltas
        reconstructed = sum(
            sum(h >= e["minimumFitHeightDeltaPct"] for h in deltas)
            for e in row["envelope"]
            if e["minimumFitHeightDeltaPct"] is not None
        )
        assert reconstructed == row["fit"]
        summary[name] = {
            "tested": row["tested"],
            "fit": row["fit"],
            "overflow": row["overflow"],
        }
    return summary


def grayscale():
    r = read("proof-grayscale.json")
    assert r["pdfSHA256"] == digest(EVIDENCE / "specimens/field-notes-proof.pdf")
    check_set(
        r["rows"],
        ("paper", "version", "dpi"),
        product(("A4", "A5"), ("rc3", "rc4"), (150, 300)),
    )
    for paper, dpi in product(("A4", "A5"), (150, 300)):
        pair = {
            v["version"]: v
            for v in r["rows"]
            if v["paper"] == paper and v["dpi"] == dpi
        }
        a, b = pair["rc3"], pair["rc4"]
        assert (
            b["whitePixelRowsBetweenFrameAndTitle"]
            - a["whitePixelRowsBetweenFrameAndTitle"]
            >= dpi * 0.8 / 25.4
        )
        assert (
            b["clearDashRuns"] >= 2
            and b["darkDashRuns"] >= 2
            and b["sampledPixelRows"] > 0
        )
    return {"pagesAndResolutions": len(r["rows"]), "rasterDpi": [150, 300]}


def proof_overlay():
    record = read("proof-overlay.json")
    html = EVIDENCE / "field-notes-overlay.html"
    for key, path in {
        "pdfSHA256": EVIDENCE / "specimens/field-notes-proof.pdf",
        "htmlSHA256": html,
        "scriptSHA256": ROOT / "scripts/make_proof_overlay.py",
        "inspectionSHA256": ROOT / "tests/inspect_proof_overlay.py",
        "screenshotSHA256": EVIDENCE / "field-notes-overlay.png",
    }.items():
        assert record[key] == digest(path), path
    embedded = re.search(
        r'<script id="proof-data" type="application/json">(.*?)</script>',
        html.read_text(),
        re.S,
    )
    assert embedded
    data = json.loads(embedded[1])
    assert (
        record["dpi"] == data["dpi"] == 180 and record["pdfSHA256"] == data["pdfSHA256"]
    )
    assert set(data["papers"]) == {"A5", "A4"}
    editions = [("A5", "after"), ("A5", "before"), ("A4", "after"), ("A4", "before")]
    assert len(record["fullPages"]) == len(editions)
    for index, ((size, edition), row) in enumerate(
        zip(editions, record["fullPages"], strict=True), start=1
    ):
        paper = data["papers"][size]
        asset = paper[edition]
        assert (row["page"], row["size"], row["edition"]) == (index, size, edition)
        assert asset["page"] == index and asset["src"].startswith(
            "data:image/png;base64,"
        )
        payload = b64decode(asset["src"].split(",", 1)[1], validate=True)
        assert sha256(payload).hexdigest() == row["pngSHA256"]
        with Image.open(BytesIO(payload)) as image:
            assert image.format == "PNG" and image.mode == "RGB"
            assert list(image.size) == row["pixels"] == paper["pixels"]
            image.verify()
        mm = (148, 210) if size == "A5" else (210, 297)
        assert all(
            abs(n * 25.4 / record["dpi"] - length) < 0.7
            for n, length in zip(row["pixels"], mm, strict=True)
        )
    assert set(record["engines"]) == set(BROWSERS)
    for engine, result in record["engines"].items():
        assert result["version"] == PIN[engine] and result["japaneseSystemFonts"] == 0
        assert result["testedWidths"] == [1180, 360] and result[
            "keyboardEndpoints"
        ] == [0, 100]
        assert (
            result["draggedTo"] == 50
            and not result["externalRequests"]
            and not result["pageErrors"]
        )
    return {
        "verifiedPages": len(editions),
        "dpi": record["dpi"],
        "testedBrowsers": list(BROWSERS),
    }


def placement_timing(core):
    r = read("placement-timing.json")
    assert r["packageCoreSHA256"] == core and r["sourceSHA256"] == {
        "rc3": read("routing-corpus.json")["baseline"]["layoutSourceSha256"],
        "rc4": tree(ROOT / "src/layout", (ROOT / "src/layout").glob("*.ts")),
    }
    assert set(r["inputFilesSHA256"]) == {
        "scripts/profile-place-revision.ts",
        "scripts/field-notes-manuscript.ts",
        "fixtures/themes/shiokaze.json",
        "evidence/rc4/paper-window.json",
        "evidence/rc4/timing-webkit.json",
    }
    disk_files(ROOT, r["inputFilesSHA256"])
    assert (
        r["warmupPerVersionPerCase"],
        r["rounds"],
        r["pairsPerRound"],
        r["warmSamplesPerVersionPerCase"],
    ) == (16, 8, 16, 128)
    expected = {
        "field-notes-A5": (14, 14),
        "retry-48": (48, 57),
        "chain-120": (120, 119),
    }
    host = {
        (v["scenario"], v["version"]): v for v in read("timing-webkit.json")["rows"]
    }
    check_set(r["scenarios"], ("scenario",), [(name,) for name in expected])
    for v in r["scenarios"]:
        name = v["scenario"]
        assert (v["nodes"], v["edges"]) == expected[name]
        assert re.fullmatch(r"[a-f0-9]{64}", v["measuredInputSHA256"])
        assert len(v["rawMs"]) == r["rounds"]
        variants = {row["version"]: row for row in v["webkitRenderDiagram"]}
        assert set(variants) == {"rc3", "rc4"}
        for version in variants:
            reference = host[(name, version)]
            assert v["sourceSHA256"] == reference["sourceSHA256"]
            assert variants[version] == {"version": version, **reference["summary"]}
            assert all(len(b[version]) == r["pairsPerRound"] for b in v["rawMs"])
            values = sorted(t for b in v["rawMs"] for t in b[version])
            assert all(math.isfinite(t) and t > 0 for t in values)
            recomputed = {
                "minMs": values[0],
                "maxMs": values[-1],
                "p50Ms": median(values),
                "p95Ms": values[math.ceil(len(values) * 0.95) - 1],
            }
            assert all(
                abs(v[version][k] - value) <= 0.0011 for k, value in recomputed.items()
            )
    return {
        "scenarios": len(expected),
        "rounds": r["rounds"],
        "warmSamplesPerVersionPerCase": r["warmSamplesPerVersionPerCase"],
    }


def mac_staging():
    r = read("mac-staging.json")
    disk_files(ROOT, r["assetSHA256"])
    assert {"dist/zugumi.js", "dist/surimono-bridge.js", rc3.MERMAID} <= r[
        "assetSHA256"
    ].keys()
    assert set(r["browsers"]) == set(BROWSERS)
    for engine, result in r["browsers"].items():
        browser_id(result, engine)
        assert not result["externalRequests"] and not result["pageErrors"]
        rows = result["cases"]
        check_set(
            rows,
            ("id",),
            [(name,) for name in ("a4-100", "a4-80", "a5-100", "a5-80", "rejected")],
        )
        for row in rows:
            if row["id"] == "rejected":
                assert (
                    not row["ok"]
                    and not row["svgCount"]
                    and row["diagnostics"] == ["source-unsupported"]
                    and row["sourcePreserved"]
                )
            else:
                assert (
                    row["ok"]
                    and row["sourcePreserved"]
                    and row["labelsVerified"]
                    and row["anchors"]
                )
    return {"browserSelections": 10, "scope": r["scope"]}


def archive_tests():
    suite = unittest.defaultTestLoader.discover(
        str(ROOT / "tests"), pattern="test_candidate_archive.py"
    )
    result = unittest.TextTestRunner().run(suite)
    assert result.wasSuccessful() and result.testsRun >= 7 and not result.skipped
    return {"passed": result.testsRun, "failures": 0}


def release_inputs():
    dist = {
        str(p.relative_to(ROOT)): digest(p)
        for p in sorted((ROOT / "dist").rglob("*"))
        if p.is_file()
    }
    evidence = {
        str(p.relative_to(EVIDENCE)): digest(p)
        for p in sorted(EVIDENCE.rglob("*"))
        if p.is_file() and p != EVIDENCE / "verification.json"
    }
    return {
        "distributionSHA256": dist,
        "evidenceSHA256": evidence,
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
    }


def verify():
    if not __debug__:
        raise RuntimeError("検証のため Python の -O オプションを外してください。")
    if not (EVIDENCE / "field-notes-overlay.html").is_file():
        raise ValueError("オフライン重ね合わせ校正 HTML の出力が完了していません。")
    inputs = release_inputs()
    bundle, ui = inputs["bundleSHA256"], inputs["comparisonSHA256"]
    version = json.loads((ROOT / "package.json").read_text())["version"]
    assert version == "0.1.0-rc.4"
    # Reuse the stable corpus, cyclic-route and PDF-notice checks with this
    # release's directory. The historical evidence is left untouched.
    with patch.object(rc3, "EVIDENCE", EVIDENCE):
        result = {
            "release": version,
            **inputs,
            "verifierSHA256": digest(Path(__file__)),
            "runtime": distribution(bundle),
            "browsers": {engine: journals(engine, bundle, ui) for engine in BROWSERS},
            "specimens": specimens(bundle["dist/zugumi.js"]),
            "engineComparison": comparison(bundle),
            "routing": route_sets(),
            "pdfFonts": rc3.pdf_notices(),
            "kit": kit(),
            "batchExport": batch(bundle, ui),
            "paperWindow": paper_window(bundle["dist/zugumi.js"]),
            "proofGrayscale": grayscale(),
            "proofOverlay": proof_overlay(),
            "placementTiming": placement_timing(bundle["dist/zugumi.js"]),
            "macBrowserStaging": mac_staging(),
            "archiveRegression": archive_tests(),
            "fastSwitchFailure": retained_failure(),
            "unit": unit_results(),
            "guideLinks": local_links(),
            "nativeMacPrint": "未実施",
        }
    # A browser capture may finish while the checks run. Never attest to
    # bytes different from those present when verification started.
    if inputs != release_inputs():
        raise ValueError(
            "検証中に配布物または証跡が更新されました。再度実行してください。"
        )
    with TemporaryDirectory(dir=EVIDENCE.parent) as temp:
        report = Path(temp) / "verification.json"
        write_json(report, result)
        report.replace(EVIDENCE / "verification.json")
    print(
        f"RC4 verified: {len(result['evidenceSHA256'])} evidence files, {result['unit']['bunTests']} tests."
    )


if __name__ == "__main__":
    verify()
