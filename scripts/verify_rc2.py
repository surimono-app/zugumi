"""Reconcile the RC2 acceptance records with the files supplied to recipients."""

import hashlib
import json
import math
import re
import statistics
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from html.parser import HTMLParser
from itertools import product
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

import fitz
from browser_env import PIN, ROOT, bundle_hashes, comparison_hashes
from mac_proof import CASES as MAC_CASES
from mac_proof import LABELS as MAC_LABELS
from mac_proof import input_hashes
from package_runtime import create_runtime

EVIDENCE = ROOT / "evidence"
BROWSERS = ("chromium", "webkit")
ENGINES = ("print", "mermaid", "beautiful")
MERMAID = "comparison/vendor/mermaid-12.2.0.min.js"
UPSTREAM = "0cddd0c8be6eb8341fee6afac1696686b8a63d37"
CHAIN_LABELS = [f"第{i:02}工程の確認" for i in range(1, 49)] + [
    f"校正{i:02}" for i in range(1, 48)
]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, description):
    if not condition:
        raise ValueError(f"RC2 evidence mismatch: {description}")


def fields(record, description, **expected):
    for name, wanted in expected.items():
        require(name in record and record[name] == wanted, f"{description} / {name}")


def unique_rows(rows, key, names, description):
    require(Counter(row[key] for row in rows) == Counter(names), description)
    return {row[key]: row for row in rows}


def evidence(name, **expected):
    record = read(EVIDENCE / (name + ".json"))
    fields(record, name, **expected)
    return record


def portable(engine, current, ui_files):
    common = {
        "engine": engine,
        "version": PIN[engine],
        "bundleSHA256": current,
        "comparisonSHA256": ui_files,
        "systemJapaneseFonts": 0,
        "externalRequests": [],
    }
    preview = evidence(
        f"portable-preview/{engine}",
        **common,
        localDetectionAfterLoad=[],
        proofReferenceSheets=2,
        viewSVGs=2,
        printBookProofSVGs=2,
    )
    label = f"{engine} / Japanese font-free preview"
    families = sorted(PIN["fonts"])
    expected_fonts = [(f, "loaded") for f in families]
    require(
        sorted((f["family"], f["status"]) for f in preview["loadedPreviewFonts"])
        == expected_fonts,
        label,
    )
    require(
        preview["rc1"]["svgCount"] == 0 and len(preview["rc1"]["diagnostic"]) == 2,
        label,
    )
    reasons = preview["beautifulBookProofDiagnostics"]
    require(len(reasons) == 2 and preview["exportedSVGBytes"] > 0, label)
    for paper, reason in zip(((210, 297), (148, 210)), reasons, strict=True):
        match = re.fullmatch(
            r"配置には([0-9.]+) pt必要です（本文の(幅|高さ) ([0-9.]+) pt）。", reason
        )
        require(
            match is not None, label + " / proof must explain the overflowing dimension"
        )
        required, axis, available = match.groups()
        body_pt = (paper[0 if axis == "幅" else 1] - 2 * 15) * 72 / 25.4
        require(
            float(required) > float(available)
            and abs(float(available) - body_pt) < 0.001,
            label + " / required and available page dimensions",
        )
    reopened = preview["reopenedSVG"]
    fields(reopened, label, endLabel=1, matchingTextElements=19)
    require(
        sorted(map(tuple, reopened["fonts"])) == expected_fonts
        and reopened["labelWidth"] > 0
        and 0 <= reopened["maximumTextBoxDifferenceSvgUnits"] <= 0.5,
        label,
    )
    touch = engine == "chromium"
    activation = "touch" if touch else "mouse"
    checked = evidence(
        f"portable-preview/touch-{engine}", **common, touchEmulation=touch
    )
    expected = [(344, 820), (390, 844), (768, 1024), (1100, 790)]
    rows = checked["checks"]
    require(
        Counter(tuple(r["viewport"]) for r in rows) == Counter(expected),
        f"{engine} / viewports",
    )
    for row in rows:
        width = row["viewport"][0]
        where = f"{engine} / {width}px"
        fields(
            row,
            where,
            width=width,
            sameRow=width > 690,
            activation=activation,
            viewSVGs=2,
        )
        require(
            row["scrollWidth"] == width and abs(row["ratio"] - 148 / 210) < 0.003, where
        )
        require((row["touches"] > 0) == touch, where)
        events = row["inputEvents"]
        require(
            ["pointerdown", activation] in events and ["click", activation] in events,
            where,
        )
        require(
            all(
                ([event, None] in events) == touch
                for event in ["touchstart", "touchend"]
            ),
            where,
        )
    return {
        "reopenedTextElements": reopened["matchingTextElements"],
        "maxTextDelta": reopened["maximumTextBoxDifferenceSvgUnits"],
        "activation": activation,
        "viewportWidths": [w for w, _ in expected],
    }


def check_boundaries(rows, where):
    # Zoom and incomplete-strip cases each cover two distinct inputs.
    checks = {
        "vertical-opt-in-keeps-width-and-rule-limits": {},
        "exact-copy-budget": {"accepted": [True]},
        "one-copy-element-short": {"accepted": [False]},
        "shared-document-budget": {"accepted": [True, False]},
        "host-does-not-collect-export": {"indexEntries": 0},
        "unchecked-SVG-and-identical-documents": {
            "uncheckedUnchanged": True,
            "indexEntries": 2,
        },
        "detached-after-mount": {
            "diagnostics": ["host.stale-placement"],
            "registeredNodesRemaining": 0,
        },
        "first-strip-detached-after-pagination": {
            "sourceRestored": True,
            "registeredNodesRemaining": 0,
        },
        "two-overlapping-requests": {
            "older": False,
            "olderCode": "host.source-changed",
            "newer": True,
            "mounted": 1,
        },
        "source-edited-while-fonts-measured": {
            "ok": False,
            "code": "host.source-changed",
            "registered": 0,
        },
        "height-only-CSS": {"diagnostics": ["paper.below-minimum"]},
        "anisotropic-transform": {"diagnostics": ["paper.below-minimum"]},
        "off-paper-translation": {"diagnostics": ["host.strip-width"]},
        "invisible-view": {"diagnostics": ["host.unmeasurable"]},
        "incomplete-or-reordered-strips": {"indexed": 0},
        "theoretical-strip-count-over-40": {"originalSourceRestored": True},
        "theme-root-zoom": {},
        "proof-may-shrink-with-real-headroom": {},
        "reflow-within-quoted-180px-column": {
            "columnWidthPx": 180,
            "additionalScale": 1,
        },
    }
    names = [*checks, "theme-root-zoom", "incomplete-or-reordered-strips"]
    require(
        Counter(r["case"] for r in rows) == Counter(names),
        where + " / boundary coverage",
    )
    zooms, strip_operations = set(), set()
    for row in rows:
        case = row["case"]
        fields(row, where + " / " + case, **checks[case])
        if case == "theme-root-zoom":
            zooms.add((row["rootZoom"], row["accepted"]))
        elif case == "incomplete-or-reordered-strips":
            strip_operations.add((row["operation"], row["mode"]))
        elif case == "vertical-opt-in-keeps-width-and-rule-limits":
            width, rule = row["results"]
            require(
                all(r["ok"] is False and r["svg"] is False for r in [width, rule])
                and ["paper.overflow", "paper.widthPt"] in width["diagnostics"]
                and ["paper.below-minimum", "svg.rule.A"] in rule["diagnostics"],
                where + " / " + case,
            )
        elif case == "proof-may-shrink-with-real-headroom":
            minima = row["smallestPhysicalPt"]
            require(
                0 < row["scale"] < 1
                and minima["edge"] >= 7.5
                and minima["rule"] >= 0.5,
                where + " / " + case,
            )
        elif case == "reflow-within-quoted-180px-column":
            require(row["lines"] > 1, where + " / " + case)
    require(zooms == {(0.8, False), (1.25, True)}, where + " / zoom inputs")
    require(
        strip_operations == {("remove", "proof"), ("reorder", "view")},
        where + " / strip inputs",
    )


def host_roundtrip(engine, common, upstream):
    where = f"host-roundtrip-{engine}"
    data = evidence(
        where, **common, upstreamSHA256=upstream, externalRequests=[], pageErrors=[]
    )
    fields(data["environment"], where, engine=engine, **{engine: PIN[engine]})
    strips = {
        "short-a5": 1,
        "short-at-80-percent": 1,
        "natural-a4": 1,
        "natural-a5": 1,
        "long-48-a5": 5,
        "long-48-a4": 3,
        "long-48-80-percent": 4,
        "official-48-a5": 11,
        "beautiful-48-a5": 12,
        "grouped-print": 3,
        "grouped-official": 5,
        "view-slicing-off": 1,
    }
    rejected = ["moderate-overflow", "slicing-off", "copy-budget-exhausted"]
    cases = unique_rows(data["cases"], "case", [*strips, *rejected], where)
    for name, count in strips.items():
        fields(
            cases[name],
            f"{where} / {name}",
            result="accepted",
            strips=count,
            linkedStrips=count,
            indexEntries=1,
            sourcePreserved=True,
            crossedLabelsOrNodes=0,
            orphanedClusterTitles=0,
            missingMarkerReferences=0,
            diagnostics=["paper.below-minimum"] if name == "view-slicing-off" else [],
        )
    original = ET.parse(EVIDENCE / "host-roundtrip/48-steps-original.svg").getroot()
    ns = "{http://www.w3.org/2000/svg}"
    require(original.tag == ns + "svg", where + " / saved SVG")
    labels = ["".join(node.itertext()) for node in original.iter(ns + "text")]
    require(Counter(labels) == Counter(CHAIN_LABELS), where + " / saved SVG labels")
    physical = [float(original.attrib[k]) * 72 / 96 for k in ("width", "height")]
    require(
        all(
            abs(actual - expected) < 0.01
            for actual, expected in zip(
                physical, cases["long-48-a5"]["savedPhysicalSizePt"], strict=True
            )
        ),
        where + " / saved SVG size",
    )
    for name in rejected:
        fields(
            cases[name],
            f"{where} / {name}",
            result="proof-rejected",
            originalSourceRestored=True,
            diagnostics=["paper.below-minimum"],
        )
    fields(
        cases["long-48-a5"]["reopenedFile"],
        where,
        labels=95,
        allLabelsHaveInkBounds=True,
        tailReachedInViewport=True,
        localMarkerLinksResolved=True,
    )
    boundaries = data["boundaries"]
    check_boundaries(boundaries, where)
    ink = unique_rows(
        data["inkComparison"], "protectionEnabled", [False, True], where + " / ink"
    )
    require(
        ink[False]["pruneInk"] > 0
        and ink[True]["pruneInk"] == 0
        and ink[True]["pruneCount"] == 0,
        where + " / lost stroke pixels",
    )
    perf_name = f"host-roundtrip-performance-{engine}"
    perf = evidence(
        perf_name, **common, sessionsPerCase=3, warmPerSession=10, externalRequests=[]
    )
    fields(perf["environment"], perf_name, engine=engine, **{engine: PIN[engine]})
    sizes = {"field-notes-14": 1, "chain-48": 5, "chain-120": 11}
    require(perf["cases"].keys() == sizes.keys(), perf_name)
    timing = {}
    for name, count in sizes.items():
        row = perf["cases"][name]
        fields(row, perf_name + " / " + name, strips=count, warmSamples=30)
        sessions = row["sessions"]
        require(
            len(sessions) == 3 and all(len(s["warm"]) == 10 for s in sessions),
            perf_name + " / sessions",
        )
        samples = [r["totalMs"] for session in sessions for r in session["warm"]]
        require(
            all(math.isfinite(v) and v > 0 for v in samples), perf_name + " / samples"
        )
        times = row["warm"]["totalMs"]
        require(
            abs(times["median"] - statistics.median(samples)) < 0.01
            and abs(times["p95"] - sorted(samples)[math.ceil(0.95 * len(samples)) - 1])
            < 0.01,
            perf_name + " / quantiles",
        )
        timing[name] = times
    return {
        "cases": len(cases),
        "boundaries": len(boundaries),
        "protectedInkLossPixels": ink[True]["pruneInk"],
        "warmTotalMs": timing,
    }


class NoticeLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href is not None:
                self.links.append(unquote(href))


def runtime_delivery(current):
    with tempfile.TemporaryDirectory(prefix="zugumi-rc2-receipt-") as directory:
        path = Path(directory) / "runtime.zip"
        manifest = create_runtime(path, host_mermaid=ROOT / MERMAID)
        checksum = digest(path)
        with ZipFile(path) as archive:
            require(
                json.loads(archive.read("runtime.json")) == manifest, "runtime.json"
            )
            require(archive.testzip() is None, "runtime ZIP integrity")
            links = NoticeLinks()
            links.feed(archive.read(manifest["notices"]).decode())
            require(
                len(links.links) > 0 and set(links.links) <= set(archive.namelist()),
                "runtime notice targets",
            )
        for engine in BROWSERS:
            where = f"runtime-delivery-{engine}"
            report = evidence(
                where,
                engine=engine,
                version=PIN[engine],
                archiveSHA256=checksum,
                hostMermaidSHA256=current[MERMAID],
                runtime=manifest,
                localNoticeLinks=len(links.links),
                externalRequests=[],
            )
            outcome = report["outcome"]
            fields(outcome, where, version=manifest["version"], bridge=True)
            rows = unique_rows(outcome["rows"], "engine", ENGINES, where)
            for name, row in rows.items():
                fields(
                    row, where + " / " + name, sourcePreserved=True, terminalLabel=True
                )
    return {
        "hostProvidedMermaidArchiveSHA256": checksum,
        "localNoticeLinks": len(links.links),
        "enginesPerBrowser": len(ENGINES),
    }


def mac_staging():
    inputs = input_hashes(ROOT)
    data = evidence("mac-proof-linux", assetSHA256=inputs)
    require(set(data["browsers"]) == set(BROWSERS), "mac-proof-linux / browsers")
    positive = list(MAC_CASES)
    for engine in BROWSERS:
        where = "mac-proof-linux / " + engine
        part = data["browsers"][engine]
        fields(part, where, externalRequests=[], pageErrors=[])
        fields(part["environment"], where, engine=engine, **{engine: PIN[engine]})
        rows = unique_rows(part["cases"], "id", [*positive, "rejected"], where)
        fields(
            rows["rejected"],
            where,
            ok=False,
            sourcePreserved=True,
            svgCount=0,
            diagnostics=["cyclic-layout"],
        )
        for case in positive:
            row = rows[case]
            fields(
                row,
                where + " / " + case,
                ok=True,
                sourcePreserved=True,
                fits=True,
                diagnostics=[],
                sourceSHA256=inputs["fixtures/field-notes.mmd"],
            )
            require(
                Counter(row["labelsVerified"]) == Counter(MAC_LABELS)
                and len(row["anchors"]) == 4,
                where + " / labels",
            )
            require(
                all(
                    math.isclose(a, b, abs_tol=0.02)
                    for a, b in zip(
                        row["indexedPointSize"],
                        (row["placed"]["widthPt"], row["placed"]["heightPt"]),
                        strict=True,
                    )
                ),
                where + " / index",
            )
            if engine == "chromium":
                pdf = row["chromiumNativeUnits"]
                fields(
                    pdf,
                    where + " / " + case,
                    cleanLinks=0,
                    indexLinks=1,
                    identicalRaster=True,
                    nativeVerdict="NOT_RUN",
                    chromiumStrictMinimumsPassed=False,
                )
                require(
                    0.93 < pdf["printRatio"] < 0.95
                    and 0 < pdf["minimumTextPt"] < 7.5
                    and 0 < pdf["minimumStrokePt"] < 0.5
                    and pdf["inkedGlyphs"] > 0,
                    where + " / sentinel",
                )
                if case == "a5-100":
                    for suffix, key in (
                        ("", "cleanPdfSHA256"),
                        ("-index", "indexPdfSHA256"),
                    ):
                        require(
                            pdf[key]
                            == digest(
                                EVIDENCE
                                / f"mac-proof-chromium-native-units{suffix}.pdf"
                            ),
                            where + " / " + key,
                        )
    return {
        "inputCount": len(inputs),
        "browserCases": 10,
        "nativeVerdict": "NOT_RUN",
        "physicalPaper": "pending",
    }


def paper_sizes(page, paper, where):
    w, h = (210, 297) if paper == "A4" else (148, 210)
    require(
        abs(page.rect.width - w * 72 / 25.4) < 1
        and abs(page.rect.height - h * 72 / 25.4) < 1,
        where,
    )


def booklet(current, ui_files):
    data = evidence(
        "paper-samples",
        bundleSHA256=current,
        comparisonSHA256=ui_files,
        mode="view",
        networkRequests=[],
    )
    path = EVIDENCE / "paper-samples.pdf"
    checksum = digest(path)
    fields(data, "paper-samples", pdfSHA256=checksum, bookmarks=39)
    combos = product(
        ENGINES, ("sumikei", "shoseki", "chohyo", "shiokaze"), ("A4", "A5")
    )
    rows = data["pages"]
    require(
        Counter((r["engine"], r["theme"], r["paper"]) for r in rows) == Counter(combos),
        "booklet / combinations",
    )
    with fitz.open(path) as pdf:
        require(
            len(pdf) == 24 and len(pdf.get_toc()) == data["bookmarks"],
            "booklet / page count or outline",
        )
        for page, r in zip(pdf, rows, strict=True):
            where = f"booklet / page {page.number + 1}"
            fields(r, where, page=page.number + 1)
            paper_sizes(page, r["paper"], where)
            require(
                abs(page.rect.width - r["widthPt"]) < 0.01
                and abs(page.rect.height - r["heightPt"]) < 0.01,
                where,
            )
            require(
                "配布部数を記録する" in "".join(page.get_text().split()),
                where + " / terminal label",
            )
    return {"pages": len(rows), "bookmarks": data["bookmarks"], "pdfSHA256": checksum}


def host_pdf(common):
    report = evidence("host-roundtrip-print", **common)
    result = {}
    for case, name, acceptable in [
        ("long-48-a5", "48-steps-a5.pdf", False),
        ("long-48-a5-press", "48-steps-a5-press.pdf", True),
    ]:
        row = report["results"][case]
        fields(
            row, case, pages=5, labelsExtractedOnce=95, minimaMetOnEveryPage=acceptable
        )
        path = EVIDENCE / "host-roundtrip" / name
        with fitz.open(path) as pdf:
            require(len(pdf) == 5, case)
            all_text = "".join("".join(page.get_text().split()) for page in pdf)
            require(
                all(all_text.count(label) == 1 for label in CHAIN_LABELS),
                case + " / missing or duplicate label",
            )
            minima = []
            for page, expected in zip(pdf, row["measuredPages"], strict=True):
                paper_sizes(page, "A5", case)
                sizes = [
                    s["size"]
                    for b in page.get_text("dict")["blocks"]
                    for line in b.get("lines", [])
                    for s in line["spans"]
                    if s["text"].startswith("校正")
                ]
                strokes = [
                    d["width"]
                    for d in page.get_drawings()
                    if d.get("width") and "s" in d["type"]
                ]
                minimum = (min(sizes), min(strokes))
                require(
                    expected["number"] == page.number + 1
                    and abs(minimum[0] - expected["edgeLabelMinPt"]) < 1e-5
                    and abs(minimum[1] - expected["ruleMinPt"]) < 1e-5,
                    case + " / measured PDF",
                )
                minima.append(minimum)
            require(
                all(t >= 7.5 and s >= 0.5 for t, s in minima) == acceptable,
                case + " / physical minimum",
            )
            result[case] = {
                "pages": len(pdf),
                "strictMinimaMet": acceptable,
                "pdfSHA256": digest(path),
            }
    return result


def elk_wrappers():
    lic = ROOT / "licenses"
    versions = ["0.9.3", "0.11.1"]
    sources = unique_rows(
        read(lic / "elk-sources.json"), "elkjs", versions, "ELK source versions"
    )
    builds = unique_rows(
        read(lic / "elk-wrappers/inventory.json")["rebuilds"],
        "version",
        versions,
        "ELK wrapper inventory",
    )
    evidence_rows = unique_rows(
        evidence("elk-wrapper-rebuild", offlineNpm=True)["bundles"],
        "version",
        versions,
        "ELK wrapper rebuild",
    )
    hashes = {}
    for version, src in sources.items():
        where = f"elkjs {version}"
        require(
            digest(lic / src["selectedCoreArchive"])
            == src["selectedCoreArchiveSha256"],
            where + " / core sources",
        )
        path = lic / src["wrapperArchive"]
        require(
            digest(path) == src["archiveSha256"], where + " / wrapper source archive"
        )
        prefix = f"elkjs-{src['wrapperCommit']}/lib/"
        with tarfile.open(path) as archive:
            wrapper = archive.extractfile(prefix + "elk.bundled.js").read()
            worker = archive.extractfile(prefix + "elk-worker.min.js").read()
        wh = hashlib.sha256(wrapper).hexdigest()
        ih = hashlib.sha256(worker).hexdigest()
        fields(src, where, upstreamBundleSha256=wh)
        fields(
            builds[version],
            where,
            wrapperRebuilt=True,
            javaWorkerRecompiled=False,
            wrapperSHA256=wh,
            workerMinSHA256=ih,
        )
        fields(
            evidence_rows[version],
            where,
            bytes=len(wrapper),
            sha256=wh,
            inputWorkerSHA256=ih,
        )
        hashes[version] = wh
    return hashes


def verify_rc2(current, ui_files):
    require(
        current == bundle_hashes() and ui_files == comparison_hashes(),
        "caller / actual input files",
    )
    bridge = digest(ROOT / "dist/surimono-bridge.js")
    fields(
        read(EVIDENCE / "bundle-contents.json")["files"]["surimono-bridge.js"],
        "bridge build inventory",
        sha256=bridge,
        buildInputs=["integration/surimono/bridge.js"],
    )
    upstream = {
        name: digest(ROOT / "integration/surimono/upstream" / name)
        for name in [
            "common.css",
            "paper.css",
            "diagram-pages.js",
            "DiagramGeometry.swift",
            "LICENSE",
        ]
    }
    common = {
        "bundleSHA256": current,
        "bridgeSHA256": bridge,
        "upstreamCommit": UPSTREAM,
    }
    return {
        "portablePreview": {e: portable(e, current, ui_files) for e in BROWSERS},
        "hostRoundtrip": {e: host_roundtrip(e, common, upstream) for e in BROWSERS},
        "hostPDF": host_pdf(common),
        "runtimeDelivery": runtime_delivery(current),
        "macStaging": mac_staging(),
        "sampleBook": booklet(current, ui_files),
        "elkWrapperSHA256": elk_wrappers(),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            verify_rc2(bundle_hashes(), comparison_hashes()),
            ensure_ascii=False,
            indent=2,
        )
    )
