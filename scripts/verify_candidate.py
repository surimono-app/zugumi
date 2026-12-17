"""Reconcile independent acceptance records against the actual delivery files."""

from collections import Counter
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from verify_rc2 import verify_rc2

EVIDENCE = ROOT / "evidence"


def load(name):
    path = EVIDENCE / name
    return json.loads(path.with_suffix(".json").read_text())


def same_files(record, current, keys=None):
    for name in keys or current:
        if record.get(name) != current[name]:
            raise ValueError(
                f"Stale evidence for {name}: {record.get(name)} != {current[name]}"
            )


def local_links():
    checked = 0
    for doc in [
        ROOT / "README.md",
        ROOT / "THIRD-PARTY-NOTICES.md",
        ROOT / "AGENTS.md",
        *(ROOT / ".docs").glob("*.md"),
        *(ROOT / "integration").rglob("README.md"),
    ]:
        for uri in re.findall(r"!?\[[^\]]*\]\(([^()\s]*)\)", doc.read_text()):
            if uri.startswith(("http:", "https:", "#", "mailto:")):
                continue
            target = (doc.parent / unquote(urlsplit(uri).path)).resolve()
            if not target.is_relative_to(ROOT) or (
                not target.exists()
                and target
                not in (
                    EVIDENCE / "verification.json",
                    EVIDENCE / "rc3/verification.json",
                    EVIDENCE / "rc4/verification.json",
                    EVIDENCE / "rc5/verification.json",
                    EVIDENCE / "rc6/verification.json",
                    EVIDENCE / "rc8/verification.json",
                    EVIDENCE / "rc9/verification.json",
                    EVIDENCE / "rc10/verification.json",
                    EVIDENCE / "rc11/verification.json",
                    EVIDENCE / "rc12/verification.json",
                    EVIDENCE / "rc13/verification.json",
                    EVIDENCE / "rc14/verification.json",
                    EVIDENCE / "rc15/verification.json",
                    EVIDENCE / "rc16/verification.json",
                    EVIDENCE / "rc17/verification.json",
                    EVIDENCE / "rc18/verification.json",
                    EVIDENCE / "rc19/verification.json",
                    EVIDENCE / "rc20/verification.json",
                    EVIDENCE / "rc21/verification.json",
                    EVIDENCE / "rc22/verification.json",
                    EVIDENCE / "rc7/verification.json",
                )
            ):
                raise ValueError(f"Missing local link {doc.name}: {uri}")
            checked += 1
    return checked


def unit_results():
    completed = subprocess.run(
        ["bun", "run", "check"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={**os.environ, "NO_COLOR": "1"},
    )
    if completed.returncode:
        raise RuntimeError(completed.stdout[-5000:])
    output = completed.stdout
    tests = re.search(r"(?m)^\s*(\d+) pass\s*$", output)
    assertions = re.search(r"(?m)^\s*(\d+) expect\(\) calls", output)
    if not tests or not assertions or not re.search(r"(?m)^\s*0 fail\s*$", output):
        raise ValueError(output[-1200:])
    return {
        "lint": "pass",
        "typecheck": "pass",
        "bunTests": int(tests[1]),
        "expectCalls": int(assertions[1]),
        "failures": 0,
    }


def verify():
    current = bundle_hashes()
    result = {
        "release": json.loads((ROOT / "package.json").read_text())["version"],
        "bundleSHA256": current,
    }
    result["unit"] = unit_results()
    browser_summaries = {}
    for browser in ("chromium", "webkit"):
        host = load(f"{browser}-tests.json")
        corpus = load(f"{browser}-corpus.json")
        alone = load(f"{browser}-standalone.json")
        adapters = load(f"{browser}-adapters.json")
        downloads = load(f"{browser}-downloads.json")
        same_files(downloads["bundleSHA256"], current)
        assert (
            len(downloads["downloads"]) == 7
            and downloads["incompatibleProofHidesBothLinks"]
            and not downloads["externalRequests"]
        )
        for record in (host, corpus, alone):
            same_files(record["bundleSHA256"], current)
            assert record["networkRequests"] == [], browser
        same_files(adapters["sha256"], current)
        assert adapters["external_requests"] == 0
        assert all(check["pass"] for check in host["checks"]), browser
        assert len(corpus["matrix"]) == corpus["checks"] == corpus["passed"] == 216, (
            browser
        )
        assert all(case["pass"] for case in corpus["matrix"]), browser
        assert (
            len(alone["files"]) == 24
            and len({row["key"] for row in alone["files"]}) == 24
        ), browser
        for row in alone["files"]:
            key = row["key"]
            actual = hashlib.sha256(
                (EVIDENCE / "specimens" / (key + ".svg")).read_bytes()
            ).hexdigest()
            assert actual == row["svgSHA256"], key
        states = Counter(
            ("fits" if row["fits"] else "viewOverflow")
            if row["rendered"]
            else "diagnostic"
            for row in corpus["matrix"]
        )
        browser_summaries[browser] = {
            "environment": host["environment"],
            "hostScenarios": len(host["checks"]),
            "adapterAssertions": adapters["adapter_assertions"]
            + adapters["static_svg_assertions"],
            "standaloneFiles": 24,
            "actualDownloads": 7,
            "corpus": dict(states),
            "corpusPassed": corpus["passed"],
            "networkRequests": 0,
        }
    result["browsers"] = browser_summaries
    records = {
        name: load(name + ".json")
        for name in (
            "specimens",
            "pixel-regression",
            "pdf-inspection",
            "host-soak",
            "performance",
        )
    }
    for record in records.values():
        same_files(record["bundleSHA256"], current)
    assert (
        records["pixel-regression"]["filesCompared"] == 33
        and records["pixel-regression"]["differingPixels"] == 0
    )
    assert len(records["specimens"]["figures"]) == 24
    assert records["host-soak"]["completedRenders"] >= 600
    assert [m["nodes"] for m in records["performance"]["measurements"]] == [
        14,
        14,
        14,
        50,
        100,
        300,
    ]
    audit = load("bundle-contents.json")
    assert (
        audit["files"]["zugumi.js"]["sha256"] == current["dist/zugumi.js"]
        and not audit["files"]["zugumi.js"]["npmPackages"]
    )
    assert (
        audit["files"]["beautiful-1.1.3.js"]["sha256"]
        == current["dist/beautiful-1.1.3.js"]
    )
    same_files(load("theme-ink-audit.json")["files"], current)
    assert load("glyph-coverage.json")["bundleSHA256"] == current["dist/zugumi.js"]
    for name, digest in records["pdf-inspection"]["pdfSHA256"].items():
        assert hashlib.sha256((EVIDENCE / name).read_bytes()).hexdigest() == digest, (
            name
        )
    result["evidence"] = {
        "paperCombinations": 24,
        "pixelIdenticalPNGs": 33,
        "comparisonPrintPages": len(
            records["pdf-inspection"]["files"]["comparison-print.pdf"]
        ),
        "normalCompletionSoak": records["host-soak"]["completedRenders"],
        "cancelledDuringSoak": records["host-soak"]["additionalCancelled"],
        "auditCoreNpmPackages": 0,
        "strictTypeClient": load("types-consumer.json")["strict"],
    }
    webkit_soak = load("webkit-soak.json")
    same_files(webkit_soak["bundleSHA256"], current)
    assert (
        webkit_soak["completedRenders"] >= 1200 and not webkit_soak["networkRequests"]
    )
    result["evidence"].update(
        webkitNormalCompletionSoak=webkit_soak["completedRenders"],
        webkitCancelledDuringSoak=webkit_soak["additionalCancelled"],
    )
    gray = load("grayscale.json")
    assert (
        hashlib.sha256((EVIDENCE / "review/gray-merge.png").read_bytes()).hexdigest()
        == gray["reviewImageSHA256"]
    )
    for pic in gray["captures"].values():
        same_files(
            {
                k: hashlib.sha256((ROOT / k).read_bytes()).hexdigest()
                for k in pic["files"]
            },
            pic["files"],
        )
    for name in ("print-margin", "performance-webkit"):
        same_files(load(name)["bundleSHA256"], current)
    for browser in ("chromium", "webkit"):
        ui = load(f"{browser}-comparison.json")
        assert (
            ui["selectorCombinations"] == 216
            and ui["completedSelections"] >= 216
            and not ui["pageErrors"]
            and not ui["externalRequests"]
        )
        result["browsers"][browser]["comparisonSelections"] = ui["completedSelections"]
    margin = load("print-margin")["comparisons"]
    assert len(margin) == 16 and all(
        x["strictPdfMinimum"] for x in margin if x["themeEdgePt"] == 7.55
    )
    ui_files = comparison_hashes()
    for name in (
        "chromium-tests",
        "webkit-tests",
        "chromium-downloads",
        "webkit-downloads",
        "chromium-comparison",
        "webkit-comparison",
        "pixel-regression",
        "specimens",
        "pdf-inspection",
    ):
        same_files(load(name)["comparisonSHA256"], ui_files)
    result["comparisonSHA256"] = ui_files
    endurance = load("ui-endurance")
    same_files(endurance["bundleSHA256"], current)
    same_files(endurance["comparisonSHA256"], ui_files)
    for run in (endurance["chromium"], endurance["webkit"]):
        assert (
            run["blobURLMatchesDisplayedSheets"]
            and not run["pageErrors"]
            and not run["externalRequests"]
        )
        assert run["completedSelections"] >= 216
    result["evidence"]["continuousUISelections"] = endurance["chromium"][
        "completedSelections"
    ]
    result["rc2"] = verify_rc2(current, ui_files)
    fonts = json.loads((ROOT / "scripts/browser-lock.json").read_text())["fonts"]
    for browser in ("chromium", "webkit"):
        mixed = load(f"portable-preview/mixed-{browser}")
        same_files(mixed["bundleSHA256"], current)
        same_files(mixed["comparisonSHA256"], ui_files)
        assert {case["installedFamily"] for case in mixed["cases"]} == set(fonts)
        for case in mixed["cases"]:
            family = case["installedFamily"]
            assert case["sourceCollectionSHA256"] == fonts[family]
            assert set(case["embeddedInExport"]) == set(fonts) - {family}
            assert case["addedWebFaces"] == case["embeddedInExport"]
            assert case["proofSVGs"] == 2 and not case["externalRequests"]
        result["browsers"][browser]["singleInstalledFamilyCases"] = len(mixed["cases"])
        matrix = load(f"portable-preview/matrix-{browser}")
        same_files(matrix["bundleSHA256"], current)
        same_files(matrix["comparisonSHA256"], ui_files)
        assert (
            matrix["selections"] == 216
            and len(matrix["matrix"]) == matrix["sheetsPerEnvironment"] == 432
        )
        assert len({row["selection"] for row in matrix["matrix"]}) == 432
        assert all(
            matrix["outcomes"][r["installed"]] == matrix["outcomes"][r["portable"]]
            for r in matrix["matrix"]
        )
        assert not matrix["differentSheets"] and not matrix["differences"]
        assert matrix["systemJapaneseFontsAbsent"]["systemJapaneseFontconfigFaces"] == 0
        for inventory in ("systemFontsInstalled", "systemJapaneseFontsAbsent"):
            env = matrix[inventory]
            assert not env["issues"] and not env["externalRequests"]
            totals = env["totals"]
            assert totals["acceptedSheets"] == totals["verifiedSavePayloads"] == 350
            assert totals["nativeDownloads"] >= 9
            assert totals["refusedSheets"] == 82
        result["browsers"][browser]["fontMatrixSelections"] = matrix["selections"]
        for kind in ("races", "proof"):
            ui_check = load(f"ui-reliability-{kind}-{browser}")
            same_files(ui_check["bundleSHA256"], current)
            same_files(ui_check["comparisonSHA256"], ui_files)
            assert not ui_check["pageErrors"] and not ui_check["externalRequests"]
            if kind == "races":
                assert len(ui_check["checks"]) >= 7
            else:
                assert len(ui_check["referenceImages"]) == 24
                assert (
                    ui_check["noReferenceInsideActualPaper"]
                    and ui_check["successfulSheetsInPrintMedia"] == 1
                )

    entry = load("kit-entry")
    for browser in ("chromium", "webkit"):
        initial = entry[browser]
        assert initial["renderedSVGs"] == 2 and not initial["externalRequests"]
        assert (
            initial["entryFileSHA256"]
            == hashlib.sha256(
                (ROOT / "distribution/open-kit.html").read_bytes()
            ).hexdigest()
        )
        for target, filename in (
            ("paper-sample", "portable-preview/beautiful-book-a4-a5.pdf"),
            ("all-samples", "paper-samples.pdf"),
        ):
            assert (
                initial["paperLinks"][target]["sha256"]
                == hashlib.sha256((EVIDENCE / filename).read_bytes()).hexdigest()
            )

    java = load("elk-gwt-build")["runs"]
    assert len(java) == 2 and all(
        not row["workerRecompiled"] and row["missingMetadata"] for row in java
    )
    result["rc2"]["gwtWorkerSourceRebuild"] = {
        row["elkjs"]: row["unresolvedArtifact"] for row in java
    }
    if "overallEndurancePassed" in endurance:
        result["evidence"]["comparisonLongRunAccepted"] = endurance[
            "overallEndurancePassed"
        ]
        result["evidence"]["comparisonLongRuns"] = {
            name: entry.get("status")
            for name, entry in endurance.get("longRuns", {}).items()
        }
    result["localGuideLinksChecked"] = local_links()
    write_json(EVIDENCE / "verification.json", result)
    print(json.dumps(result["unit"], ensure_ascii=False))
    print("Candidate evidence and local guide links agree.")


def verify_release(release, *, previous=None, runtime=None, acceptance=None):
    if release == "0.1.0-rc.42":
        if acceptance is None or previous is not None or runtime is not None:
            raise ValueError("RC42 browser acceptance requires --acceptance EVIDENCE_DIRECTORY")
        return import_module("rc42_receipts").verify_and_report(acceptance)
    if acceptance is not None:
        raise ValueError("--acceptance selects the RC42 frozen browser reader")
    candidate = re.fullmatch(r"0\.1\.0-rc\.([1-9][0-9]*)", release)
    if candidate and int(candidate[1]) >= 3:
        module = import_module("verify_rc" + candidate[1])
        # The individual RC verifiers expose either verify() or main().
        entry = getattr(module, "verify", None) or module.main
        if int(candidate[1]) >= 20:
            if previous is None or runtime is None:
                revision = int(candidate[1])
                raise ValueError(f"RC{revision} verification requires --previous RC{revision - 1}_ARCHIVE and --runtime RUNTIME_ARCHIVE")
            entry(previous, runtime)
        else:
            entry()
    else:
        verify()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--acceptance", type=Path, help="Complete frozen browser evidence directory for RC42")
    args = parser.parse_args()
    verify_release(json.loads((ROOT / "package.json").read_text())["version"],
                   previous=args.previous, runtime=args.runtime, acceptance=args.acceptance)
