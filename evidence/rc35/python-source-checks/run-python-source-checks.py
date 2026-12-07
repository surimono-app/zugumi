#!/usr/bin/env python3
"""Run the explicit RC35 self-contained Python selection against a source checkout.

Usage:
  python run-python-source-checks.py --source /path/to/zugumi \
    --selection python-source-check-rc35-subset.json --output python-source-checks.json

Use Python with requirements-dev.txt installed and put Bun 1.3.14 on PATH.
The five printed-manuscript oracle tests also need the pinned Chromium/font
environment described in docs/development.md. If the matching Chromium is not
the Playwright default, set ZUGUMI_CHROMIUM to its executable; supply any native
library directories required by that executable through the host environment.
This runner does not install dependencies, restore historical evidence, alter
the selection, or publish anything. The output JSON, log, and inventory must be
new files outside the source checkout. All 47 historical exclusions remain
explicit; success establishes only the 776 selected current-source tests.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import unittest


COUNTS = {"discoveredTests": 823, "selectedTests": 776, "excludedHistoricalTests": 47}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git(source: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=source, stderr=subprocess.PIPE)


def inventory(source: Path) -> dict:
    tracked = {}
    for entry in git(source, "ls-tree", "-rz", "HEAD").split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, expected_blob = metadata.decode().split()
        name = raw_name.decode()
        path = source / name
        require(kind == "blob", f"Unsupported Git entry kind: {name}: {kind}")
        data = os.readlink(path).encode() if mode == "120000" else path.read_bytes()
        actual_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(actual_blob == expected_blob, f"Tracked file does not match its immutable Git blob: {name}")
        if mode in ("100644", "100755"):
            require(bool(path.stat().st_mode & 0o111) == (mode == "100755"), f"Git executable mode differs: {name}")
        tracked[name] = {"mode": mode, "gitBlob": expected_blob, "bytes": len(data), "sha256": sha256(data)}
    distribution = {}
    for path in sorted((source / "dist").rglob("*")):
        if path.is_file():
            require(not path.is_symlink(), f"Distribution file is a symlink: {path}")
            data = path.read_bytes()
            distribution[path.relative_to(source).as_posix()] = {"bytes": len(data), "sha256": sha256(data)}
    evidence_files = {path.relative_to(source).as_posix() for path in (source / "evidence").rglob("*") if path.is_file()}
    extra_evidence = sorted(evidence_files - set(tracked))
    require(not extra_evidence, "Historical or generated evidence outside public Git source is present: " + repr(extra_evidence))
    return {"trackedSource": tracked, "distribution": distribution, "untrackedEvidenceFiles": extra_evidence}


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


def selection_entries(selection: dict) -> tuple[list[str], list[dict]]:
    selected = selection.get("selectedTestIds")
    excluded = selection.get("excludedHistoricalTests")
    require(isinstance(selected, list) and all(isinstance(item, str) and item for item in selected), "selectedTestIds must contain nonempty test IDs")
    require(isinstance(excluded, list) and all(isinstance(item, dict) and isinstance(item.get("id"), str)
            and item["id"] and isinstance(item.get("reason"), str) and item["reason"] for item in excluded),
            "Every excluded historical test must name an ID and a reason")
    excluded_ids = [item["id"] for item in excluded]
    require(len(selected) == COUNTS["selectedTests"], "The RC35 selection must contain exactly 776 test IDs")
    require(len(excluded) == COUNTS["excludedHistoricalTests"], "The RC35 exclusions must contain exactly 47 test IDs")
    require(len(set(selected)) == len(selected), "Duplicate selected test IDs")
    require(len(set(excluded_ids)) == len(excluded_ids), "Duplicate excluded test IDs")
    require(not (set(selected) & set(excluded_ids)), "A test cannot be both selected and excluded")
    require(selection.get("discoveredTests") == COUNTS["discoveredTests"], "Selection manifest must declare exactly 823 discovered tests")
    require(selection.get("selectedTests") == COUNTS["selectedTests"], "Selection manifest selectedTests count is inconsistent")
    return selected, [{"id": item["id"], "reason": item["reason"], "status": "excluded-not-run"} for item in excluded]


class ExactResult(unittest.TextTestResult):
    def __init__(self, *arguments, **keywords):
        super().__init__(*arguments, **keywords)
        self.executed_ids = []
        self.success_ids = []

    def startTest(self, test):
        self.executed_ids.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.success_ids.append(test.id())
        super().addSuccess(test)


def write_new_json(path: Path, value) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    source = arguments.source.resolve(strict=True)
    selection_path = arguments.selection.resolve(strict=True)
    output = arguments.output.resolve()
    log_path = output.with_suffix(".log")
    inventory_path = output.with_suffix(".inventory.json")
    for path in (output, log_path, inventory_path):
        require(not path.is_relative_to(source), "All result artifacts must be outside the source checkout")
        require(not path.exists(), f"Refusing to overwrite an existing artifact: {path}")
    require(len({output, log_path, inventory_path}) == 3, "Output path must use a distinct JSON filename")
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    record = {
        "kind": "rc35-portable-public-source-python-selection", "passed": False,
        "sourceDirectory": str(source), "selectionFile": str(selection_path),
        "selectionSHA256": sha256(selection_path.read_bytes()),
        "runnerSHA256": sha256(Path(__file__).read_bytes()),
        "command": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
        "discoveredTests": 0, "selectedTests": 0, "testsRun": 0, "successfulTests": 0,
        "selectedTestIds": [], "excludedHistoricalTests": [], "executedTestIds": [],
        "failures": [], "errors": [], "skipped": [], "expectedFailures": [], "unexpectedSuccesses": [],
        "sourceAndDistributionUnchanged": False,
        "originalFullHistoryRecovered": False, "completeHistoricalSuitePassed": False,
        "physicalPrinterChecked": False, "macOSWKWebViewChecked": False,
    }
    before = None
    with log_path.open("x", encoding="utf-8") as log:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                require(not sys.flags.optimize and os.environ.get("PYTHONOPTIMIZE", "") in ("", "0"),
                        "Run Python without optimization so assertions remain active")
                require(source.is_dir() and (source / "tests").is_dir(), "Source must contain a tests directory")
                require(git(source, "status", "--porcelain", "--untracked-files=no") == b"", "Tracked source must be clean")
                record["sourceCommit"] = git(source, "rev-parse", "HEAD").decode().strip()
                record["sourceTreeSHA"] = git(source, "rev-parse", "HEAD^{tree}").decode().strip()
                selection = json.loads(selection_path.read_text())
                selected_ids, excluded = selection_entries(selection)
                record.update(selectedTestIds=selected_ids, selectedTests=len(selected_ids), excludedHistoricalTests=excluded,
                              selectionSourceCommit=selection.get("sourceCommit"),
                              selectionBasis="Exact selected and explicitly excluded IDs must partition every discovered RC35 Python test")
                bun = shutil.which("bun")
                require(bun is not None, "Put Bun 1.3.14 on PATH before running this script")
                bun_version = subprocess.check_output([bun, "--version"], text=True).strip()
                require(bun_version == "1.3.14", f"Expected Bun 1.3.14, found {bun_version}")
                record["environment"] = {"python": sys.version, "bunExecutable": bun, "bunVersion": bun_version,
                                         "ZUGUMI_CHROMIUM": os.environ.get("ZUGUMI_CHROMIUM"),
                                         "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH"),
                                         "browserLockSHA256": sha256((source / "scripts/browser-lock.json").read_bytes())}
                before = inventory(source)
                write_new_json(inventory_path, before)
                record["sourceFiles"] = len(before["trackedSource"])
                record["distributionFiles"] = len(before["distribution"])
                record["untrackedEvidenceFiles"] = before["untrackedEvidenceFiles"]
                os.chdir(source)
                sys.dont_write_bytecode = True
                sys.path.insert(0, str(source / "tests"))
                sys.path.insert(0, str(source / "scripts"))
                loader = unittest.TestLoader()
                all_tests = list(flatten(loader.discover(str(source / "tests"), pattern="test_*.py")))
                all_ids = [test.id() for test in all_tests]
                record["discoveredTests"] = len(all_ids)
                record["discoveredTestIds"] = all_ids
                require(not loader.errors, "Test discovery failed: " + repr(loader.errors))
                require(len(all_ids) == COUNTS["discoveredTests"], f"Expected 823 discovered tests, found {len(all_ids)}")
                require(len(set(all_ids)) == len(all_ids), "Discovery returned duplicate test IDs")
                expected = set(selected_ids) | {item["id"] for item in excluded}
                missing = sorted(expected - set(all_ids))
                extra = sorted(set(all_ids) - expected)
                record["selectionMissingFromDiscovery"] = missing
                record["discoveryMissingFromSelection"] = extra
                require(not missing and not extra, f"Selection does not exactly partition discovery; absent={missing!r}; unlisted={extra!r}")
                by_id = {test.id(): test for test in all_tests}
                suite = unittest.TestSuite(by_id[identity] for identity in selected_ids)
                result = unittest.TextTestRunner(stream=log, verbosity=2, resultclass=ExactResult).run(suite)
                record.update(testsRun=result.testsRun, successfulTests=len(result.success_ids), executedTestIds=result.executed_ids,
                              failures=[test.id() for test, _ in result.failures], errors=[test.id() for test, _ in result.errors],
                              skipped=[{"id": test.id(), "reason": reason} for test, reason in result.skipped],
                              expectedFailures=[test.id() for test, _ in result.expectedFailures],
                              unexpectedSuccesses=[test.id() for test in result.unexpectedSuccesses])
                require(result.wasSuccessful(), "Selected tests reported a failure or error")
                require(not result.skipped and not result.expectedFailures and not result.unexpectedSuccesses,
                        "Skipped, expected-failure, or unexpected-success tests cannot count as passed")
                require(result.executed_ids == selected_ids, "Executed test IDs differ from the exact ordered selection")
                require(result.testsRun == len(selected_ids) == len(result.success_ids), "Not every selected test completed successfully")
                record["passed"] = True
            except Exception as error:
                record["runnerError"] = f"{type(error).__name__}: {error}"
                traceback.print_exc()
            finally:
                if before is not None:
                    try:
                        require(inventory(source) == before, "Source or distribution bytes/modes changed during the run")
                        require(git(source, "status", "--porcelain", "--untracked-files=no") == b"", "Tracked source became dirty")
                        require(git(source, "rev-parse", "HEAD").decode().strip() == record["sourceCommit"], "Source HEAD moved during the run")
                        record["sourceAndDistributionUnchanged"] = True
                    except Exception as error:
                        record["passed"] = False
                        record["preservationError"] = f"{type(error).__name__}: {error}"
                        traceback.print_exc()
    record["seconds"] = time.monotonic() - started
    record["artifacts"] = {
        "log": {"file": log_path.name, "bytes": log_path.stat().st_size, "sha256": sha256(log_path.read_bytes())},
    }
    if inventory_path.exists():
        record["artifacts"]["inventory"] = {"file": inventory_path.name, "bytes": inventory_path.stat().st_size, "sha256": sha256(inventory_path.read_bytes())}
    write_new_json(output, record)
    print(json.dumps({key: record[key] for key in ("passed", "discoveredTests", "selectedTests", "testsRun", "successfulTests", "failures", "errors", "skipped", "sourceAndDistributionUnchanged")}, indent=2))
    if "runnerError" in record:
        print(record["runnerError"], file=sys.stderr)
    if "preservationError" in record:
        print(record["preservationError"], file=sys.stderr)
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
