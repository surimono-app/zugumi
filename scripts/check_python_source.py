#!/usr/bin/env python3
"""Run every current-source Python test except the 47 locked historical cases.

Prepare a reviewed selection after changing tests or the release version:
  python scripts/check_python_source.py --source CHECKOUT --write-selection NEW_JSON

Execute that exact selection from a clean checkout with rebuilt distribution:
  python scripts/check_python_source.py --source CHECKOUT --selection SELECTION_JSON \
    --output OUTSIDE_CHECKOUT.json

Python must run without optimization, with requirements-dev.txt and Bun 1.3.14.
Printed-manuscript oracle tests also need the pinned Chromium/font environment
from docs/development.md. This gate installs nothing and restores no historical
files. It records every excluded test explicitly and does not claim that the
complete historical suite passed. Output, log and inventory files must be new.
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


EXCLUSIONS_SHA256 = "7db3feec6cb1a24dd45f3c3e630203eaf35e956cc40031ccff9d5e3d79d1c1d0"
EXCLUSIONS_COUNT = 47
SELECTION_KIND = "zugumi-current-source-python-selection"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git(source: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=source, stderr=subprocess.PIPE)


def regular_path(source: Path, path: Path) -> None:
    require(path.is_relative_to(source), f"Path is outside the source: {path}")
    require(not path.is_symlink(), f"Source path is a symlink: {path}")
    for parent in path.parents:
        if parent == source:
            break
        require(not parent.is_symlink(), f"Source directory is a symlink: {parent}")


def source_test_files(source: Path) -> dict[str, str]:
    require((source / "tests").is_dir(), "Source must contain a tests directory")
    files = {}
    for path in sorted((source / "tests").rglob("*")):
        regular_path(source, path)
        if path.is_file() and path.name.startswith("test_") and path.suffix == ".py":
            files[path.relative_to(source).as_posix()] = sha256(path.read_bytes())
    require(bool(files), "No Python test source files were found")
    return files


def historical_exclusions() -> list[dict]:
    path = Path(__file__).with_name("python-source-exclusions.json")
    require(not path.is_symlink(), "Historical exclusion policy is a symlink")
    data = path.read_bytes()
    require(sha256(data) == EXCLUSIONS_SHA256, "Historical exclusion policy differs from its locked bytes")
    rows = json.loads(data)["excludedHistoricalTests"]
    require(len(rows) == EXCLUSIONS_COUNT, "Historical exclusion count differs")
    require(len({row["id"] for row in rows}) == len(rows), "Historical exclusion IDs are duplicated")
    return rows


def source_version(source: Path) -> str:
    path = source / "package.json"
    regular_path(source, path)
    version = json.loads(path.read_text())["version"]
    require(isinstance(version, str) and bool(version), "Source package version is missing")
    return version


def inventory(source: Path) -> dict:
    require(git(source, "rev-parse", "--show-toplevel").decode().strip() == str(source),
            "Source must be the root of its Git checkout")
    tracked = {}
    for entry in git(source, "ls-tree", "-rz", "HEAD").split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, expected_blob = metadata.decode().split()
        name = raw_name.decode()
        path = source / name
        require(kind == "blob", f"Unsupported Git entry kind: {name}: {kind}")
        require(mode in ("100644", "100755"), f"Unsupported Git entry mode: {name}: {mode}")
        regular_path(source, path)
        require(path.is_file(), f"Tracked entry is not a regular file: {name}")
        data = path.read_bytes()
        actual_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(actual_blob == expected_blob, f"Tracked file does not match its immutable Git blob: {name}")
        if mode in ("100644", "100755"):
            require(bool(path.stat().st_mode & 0o111) == (mode == "100755"), f"Git executable mode differs: {name}")
        tracked[name] = {"mode": mode, "gitBlob": expected_blob, "bytes": len(data), "sha256": sha256(data)}
    require(bool(tracked), "The source checkout has no tracked files")
    distribution = {}
    regular_path(source, source / "dist")
    require((source / "dist").is_dir(), "Build the distribution before running the source gate")
    for path in sorted((source / "dist").rglob("*")):
        regular_path(source, path)
        if path.is_file():
            data = path.read_bytes()
            distribution[path.relative_to(source).as_posix()] = {"bytes": len(data), "sha256": sha256(data)}
    require({"dist/zugumi.js", "dist/index.js"} <= distribution.keys(), "The distribution is incomplete")
    source_extras = []
    for folder in ("src", "scripts", "tests", "fixtures", "integration", "docs", "licenses"):
        base = source / folder
        if not base.exists():
            continue
        regular_path(source, base)
        for path in base.rglob("*"):
            regular_path(source, path)
            name = path.relative_to(source).as_posix()
            cached_bytecode = "__pycache__" in path.parts and path.suffix == ".pyc"
            if path.is_file() and name not in tracked and not cached_bytecode:
                source_extras.append(name)
    require(not source_extras, "Source files outside immutable Git are present: " + repr(sorted(source_extras)))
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


def selection_entries(selection: dict, source: Path) -> tuple[list[str], list[dict]]:
    require(isinstance(selection, dict), "Selection must be an object")
    require(selection.get("kind") == SELECTION_KIND and selection.get("schemaVersion") == 1,
            "Selection schema is unsupported")
    require(selection.get("version") == source_version(source), "Selection release version is stale")
    require(selection.get("sourceTestFiles") == source_test_files(source), "Selection Python test sources are stale")
    require(selection.get("exclusionsSHA256") == EXCLUSIONS_SHA256, "Selection exclusion policy differs")
    selected = selection.get("selectedTestIds")
    excluded = selection.get("excludedHistoricalTests")
    require(isinstance(selected, list) and all(isinstance(item, str) and item for item in selected), "selectedTestIds must contain nonempty test IDs")
    require(isinstance(excluded, list) and all(isinstance(item, dict) and isinstance(item.get("id"), str)
            and item["id"] and isinstance(item.get("reason"), str) and item["reason"] for item in excluded),
            "Every excluded historical test must name an ID and a reason")
    excluded_ids = [item["id"] for item in excluded]
    require(bool(selected), "Selection must contain current-source tests")
    require(excluded == historical_exclusions(), "Historical exclusions or their reasons changed")
    require(len(set(selected)) == len(selected), "Duplicate selected test IDs")
    require(len(set(excluded_ids)) == len(excluded_ids), "Duplicate excluded test IDs")
    require(not (set(selected) & set(excluded_ids)), "A test cannot be both selected and excluded")
    require(type(selection.get("discoveredTests")) is int and selection["discoveredTests"] == len(selected) + len(excluded),
            "Selection manifest discoveredTests count is inconsistent")
    require(type(selection.get("selectedTests")) is int and selection["selectedTests"] == len(selected),
            "Selection manifest selectedTests count is inconsistent")
    return selected, [{"id": item["id"], "reason": item["reason"], "status": "excluded-not-run"} for item in excluded]


def exact_partition(all_ids: list[str], selected_ids: list[str], excluded: list[dict]) -> tuple[list[str], list[str]]:
    require(len(set(all_ids)) == len(all_ids), "Discovery returned duplicate test IDs")
    expected = set(selected_ids) | {item["id"] for item in excluded}
    missing = sorted(expected - set(all_ids))
    extra = sorted(set(all_ids) - expected)
    require(not missing and not extra,
            f"Selection does not exactly partition discovery; absent={missing!r}; unlisted={extra!r}")
    return missing, extra


def discover(source: Path):
    os.chdir(source)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source / "tests"))
    sys.path.insert(0, str(source / "scripts"))
    loader = unittest.TestLoader()
    tests = list(flatten(loader.discover(str(source / "tests"), pattern="test_*.py")))
    require(not loader.errors, "Test discovery failed: " + repr(loader.errors))
    return tests


def make_selection(source: Path, all_ids: list[str]) -> dict:
    excluded = historical_exclusions()
    excluded_ids = {row["id"] for row in excluded}
    require(excluded_ids <= set(all_ids), "Discovery is missing a locked historical test")
    selected = sorted(set(all_ids) - excluded_ids)
    exact_partition(all_ids, selected, excluded)
    require(bool(selected), "Discovery has no current-source tests")
    return dict(kind=SELECTION_KIND, schemaVersion=1, version=source_version(source),
                sourceTestFiles=source_test_files(source), exclusionsSHA256=EXCLUSIONS_SHA256,
                discoveredTests=len(all_ids), selectedTests=len(selected), selectedTestIds=selected,
                excludedHistoricalTests=excluded)


def require_success(result, selected_ids: list[str]) -> None:
    require(result.wasSuccessful(), "Selected tests reported a failure or error")
    require(not result.skipped and not result.expectedFailures and not result.unexpectedSuccesses,
            "Skipped, expected-failure, or unexpected-success tests cannot count as passed")
    require(result.executed_ids == selected_ids, "Executed test IDs differ from the exact ordered selection")
    require(result.testsRun == len(selected_ids) == len(result.success_ids),
            "Not every selected test completed successfully")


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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selection", type=Path)
    mode.add_argument("--write-selection", type=Path)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    require(arguments.source.absolute() == arguments.source.resolve(strict=True), "Source checkout path contains a symlink")
    source = arguments.source.resolve(strict=True)
    if arguments.write_selection:
        require(not arguments.output, "Selection generation does not take --output")
        require(not sys.flags.optimize and os.environ.get("PYTHONOPTIMIZE", "") in ("", "0"),
                "Run Python without optimization so assertions remain active")
        value = make_selection(source, [test.id() for test in discover(source)])
        path = arguments.write_selection.absolute()
        require(path == path.resolve(), "Selection output path contains a symlink")
        require(not path.exists() and not path.is_symlink(), "Refusing to overwrite an existing selection")
        path.parent.mkdir(parents=True, exist_ok=True)
        write_new_json(path, value)
        print(json.dumps({"selectionFile": str(path), "discoveredTests": value["discoveredTests"],
                          "selectedTests": value["selectedTests"], "excludedHistoricalTests": EXCLUSIONS_COUNT}))
        return 0
    require(arguments.output is not None, "Execution requires --output")
    require(arguments.selection.absolute() == arguments.selection.resolve(strict=True), "Selection file path contains a symlink")
    selection_path = arguments.selection.resolve(strict=True)
    require(arguments.output.absolute() == arguments.output.resolve(), "Output path contains a symlink")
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
        "kind": "zugumi-current-source-python-check", "passed": False,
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
                require((source / "scripts/check_python_source.py").read_bytes() == Path(__file__).read_bytes(),
                        "Runner differs from the requested source checkout")
                require((source / "scripts/python-source-exclusions.json").read_bytes() ==
                        Path(__file__).with_name("python-source-exclusions.json").read_bytes(),
                        "Source exclusion policy differs from the runner")
                selection = json.loads(selection_path.read_text())
                selected_ids, excluded = selection_entries(selection, source)
                record.update(selectedTestIds=selected_ids, selectedTests=len(selected_ids), excludedHistoricalTests=excluded,
                              version=selection["version"], exclusionsSHA256=EXCLUSIONS_SHA256,
                              selectionBasis="Exact selected IDs and the 47 locked historical exclusions partition every discovered current-source Python test")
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
                all_tests = discover(source)
                all_ids = [test.id() for test in all_tests]
                record["discoveredTests"] = len(all_ids)
                record["discoveredTestIds"] = all_ids
                missing, extra = exact_partition(all_ids, selected_ids, excluded)
                record["selectionMissingFromDiscovery"] = missing
                record["discoveryMissingFromSelection"] = extra
                by_id = {test.id(): test for test in all_tests}
                suite = unittest.TestSuite(by_id[identity] for identity in selected_ids)
                result = unittest.TextTestRunner(stream=log, verbosity=2, resultclass=ExactResult).run(suite)
                record.update(testsRun=result.testsRun, successfulTests=len(result.success_ids), executedTestIds=result.executed_ids,
                              failures=[test.id() for test, _ in result.failures], errors=[test.id() for test, _ in result.errors],
                              skipped=[{"id": test.id(), "reason": reason} for test, reason in result.skipped],
                              expectedFailures=[test.id() for test, _ in result.expectedFailures],
                              unexpectedSuccesses=[test.id() for test in result.unexpectedSuccesses])
                require_success(result, selected_ids)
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
