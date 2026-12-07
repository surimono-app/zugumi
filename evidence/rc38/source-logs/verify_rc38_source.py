#!/usr/bin/env python3
"""Rebuild and verify a clean RC38 clone against a frozen reference distribution.

Run outside both repositories. This wrapper installs nothing and changes no
tracked source. Failed commands preserve their logs and a failed receipt.
The Python gate retains the maintained selection and exactly 47 exclusions.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256, sha1
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

VERSION = "0.1.0-rc.38"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ordinary(path, directory=False):
    path = Path(path).absolute()
    require(not path.is_symlink() and not any(parent.is_symlink() for parent in path.parents), "Linked input: " + str(path))
    require(path.is_dir() if directory else path.is_file() and stat.S_ISREG(path.stat().st_mode),
            "Expected ordinary input: " + str(path))
    return path.resolve()


def digest(path):
    value = sha256()
    with ordinary(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(ordinary(path).read_text())


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def environment():
    result = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1", NO_COLOR="1", FORCE_COLOR="0")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        result.pop(name, None)
    return result


ENV = environment()


def git(source, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=source, env=ENV, stderr=subprocess.PIPE).decode().strip()


def tracked_inventory(source):
    require(git(source, "rev-parse", "--show-toplevel") == str(source), "Source is not its own Git root")
    require(not git(source, "status", "--porcelain", "--untracked-files=no"), "Tracked source is not clean")
    entries = subprocess.check_output(["git", "ls-tree", "-rz", "HEAD"], cwd=source, env=ENV)
    result = {}
    for raw in entries.split(b"\0"):
        if not raw:
            continue
        header, raw_name = raw.split(b"\t", 1)
        mode, kind, oid = header.decode().split()
        name = raw_name.decode()
        require(kind == "blob" and mode in ("100644", "100755"), "Unsupported Git source object: " + name)
        path = ordinary(source / name)
        data = path.read_bytes()
        blob = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(blob == oid and bool(path.stat().st_mode & 0o111) == (mode == "100755"),
                "Source bytes or executable mode differ from HEAD: " + name)
        result[name] = dict(mode=mode, gitBlob=oid, bytes=len(data), sha256=sha256(data).hexdigest())
    require(bool(result), "Source tree is empty")
    return result


def inventory(directory):
    directory = ordinary(directory, True)
    result = {}
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "Linked distribution input")
        if path.is_file():
            ordinary(path)
            result[path.relative_to(directory).as_posix()] = dict(bytes=path.stat().st_size, sha256=digest(path))
    return result


def modes(directory):
    return {path.relative_to(directory).as_posix(): "100755" if path.stat().st_mode & 0o111 else "100644"
            for path in sorted(directory.rglob("*")) if path.is_file()}


def bun_totals(log):
    text = re.sub(r"\x1b\[[0-9;]*m", "", ordinary(log).read_text())
    passed = re.findall(r"\n\s+(\d+) pass\n", text)
    assertions = re.findall(r"\n\s+(\d+) expect\(\) calls\n", text)
    failed = re.findall(r"\n\s+(\d+) fail\n", text)
    require(len(passed) == len(assertions) == len(failed) == 1 and failed == ["0"]
            and int(passed[0]) > 0 and int(assertions[0]) > 0, "Bun log lacks one complete passing summary")
    return int(passed[0]), int(assertions[0])


def validate_python(row, selection, source, head, tree):
    require(row.get("kind") == "zugumi-current-source-python-check" and row.get("passed") is True
            and row.get("version") == selection.get("version") == VERSION
            and row.get("sourceCommit") == head and row.get("sourceTreeSHA") == tree,
            "Python gate identifies another source or did not pass")
    for key, name in (("selectionSHA256", "python-source-selection.json"),
                      ("runnerSHA256", "check_python_source.py"), ("exclusionsSHA256", "python-source-exclusions.json")):
        require(row.get(key) == digest(source / "scripts" / name), "Python gate input differs: " + key)
    selected, excluded = selection["selectedTestIds"], selection["excludedHistoricalTests"]
    require(len(excluded) == 47 and len(selected) == len(set(selected))
            and row.get("selectedTestIds") == row.get("executedTestIds") == selected
            and [{key: item[key] for key in ("id", "reason")} for item in row["excludedHistoricalTests"]] == excluded
            and row.get("testsRun") == row.get("successfulTests") == row.get("selectedTests") == len(selected)
            and row.get("discoveredTests") == selection["discoveredTests"] == len(selected) + 47,
            "Python scope, exclusions or complete ordered execution differs")
    for key in ("failures", "errors", "skipped", "expectedFailures", "unexpectedSuccesses",
                "selectionMissingFromDiscovery", "discoveryMissingFromSelection", "untrackedEvidenceFiles"):
        require(row.get(key) == [], "Python gate has incomplete or unsuccessful evidence: " + key)
    require(row.get("sourceAndDistributionUnchanged") is True
            and row.get("originalFullHistoryRecovered") is False and row.get("completeHistoricalSuitePassed") is False,
            "Python gate source or historical scope differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "reference", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    source, reference = ordinary(args.source, True), ordinary(args.reference, True)
    require(source != reference, "An independent clone is required")
    output = args.output.absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a fresh output directory")
    output = ordinary(output.parent, True) / output.name
    require(not output.is_relative_to(source) and not output.is_relative_to(reference), "Results must stay outside both source trees")
    output.mkdir()
    combined_path, build_path = output / "independent-source-check-release.json", output / "independent-source-build.json"
    record = dict(kind="rc38-independent-local-source-check", version=VERSION, passed=False, status="preparing",
                  startedAt=datetime.now(timezone.utc).isoformat(), producerSHA256=digest(__file__),
                  scope="Independent clean committed clone and byte-exact rebuild. Remote GitHub retrieval is separate.")
    save(combined_path, record)
    build = dict(kind="rc38-independent-local-source-build", version=VERSION, passed=False,
                 source=str(source), reference=str(reference), steps=[])
    save(build_path, build)
    try:
        require(not sys.flags.optimize and os.environ.get("PYTHONOPTIMIZE", "") in ("", "0"), "Python assertions must stay enabled")
        require(read(source / "package.json")["version"] == read(reference / "package.json")["version"] == VERSION, "Source release differs")
        head, tree = git(source, "rev-parse", "HEAD"), git(source, "rev-parse", "HEAD^{tree}")
        require(tree == git(reference, "rev-parse", "HEAD^{tree}"), "Reference and clean source trees differ")
        tracked = tracked_inventory(source)
        require(tracked == tracked_inventory(reference), "Reference and clean source bytes or modes differ")
        reference_dist, reference_modes = inventory(reference / "dist"), modes(reference / "dist")
        audit_hash = digest(reference / "evidence/bundle-contents.json")
        bun = subprocess.check_output(["bun", "--version"], cwd=source, env=ENV, text=True).strip()
        require("bun@" + bun == read(source / "package.json")["packageManager"], "Pinned Bun version differs")
        build.update(head=head, tree=tree, trackedBefore="", bun=bun, referenceHead=git(reference, "rev-parse", "HEAD"))
        record.update(status="running", sourceCommit=head, sourceTree=tree)
        save(combined_path, record)
        for name, command in (("check", ["bun", "run", "check"]), ("build", ["bun", "run", "build"]),
                               ("bundle-audit", [sys.executable, "tests/inspect_bundle.py"])):
            path = output / ("independent-" + name + ".log")
            started = time.monotonic()
            with path.open("w") as stream:
                result = subprocess.run(command, cwd=source, env=ENV, stdout=stream, stderr=subprocess.STDOUT)
            build["steps"].append(dict(name=name, command=command, exitCode=result.returncode,
                                       elapsedSeconds=time.monotonic() - started, log=str(path), logSHA256=digest(path)))
            save(build_path, build)
            require(result.returncode == 0, "Independent source step failed: " + name)
        distribution, distribution_modes = inventory(source / "dist"), modes(source / "dist")
        require(distribution == reference_dist and distribution_modes == reference_modes, "Rebuilt distribution bytes or modes differ")
        require(digest(source / "evidence/bundle-contents.json") == audit_hash, "Rebuilt bundle audit differs")
        require(tracked_inventory(source) == tracked and git(source, "rev-parse", "HEAD") == head,
                "Independent source bytes, modes or HEAD changed during build")
        require(inventory(reference / "dist") == reference_dist and modes(reference / "dist") == reference_modes
                and digest(reference / "evidence/bundle-contents.json") == audit_hash,
                "Frozen reference distribution changed during build")
        units, assertions = bun_totals(output / "independent-check.log")
        declarations = sum(name.startswith("types/") and name.endswith(".d.ts") for name in distribution)
        build.update(passed=True, trackedAfter="", exactDistribution=True, referenceUnchanged=True,
                     referenceUnchangedScope="Distribution bytes, executable modes and audited bundle inventory",
                     distribution=distribution, distributionModes=distribution_modes, fileCount=len(distribution),
                     declarationCount=declarations, bundleAuditSHA256=audit_hash)
        save(build_path, build)
        python_dir = output / "python-source-checks"
        python_dir.mkdir()
        python_path = python_dir / "execution.json"
        command = [sys.executable, str(source / "scripts/check_python_source.py"), "--source", str(source),
                   "--selection", str(source / "scripts/python-source-selection.json"), "--output", str(python_path)]
        driver_log = output / "independent-python-driver.log"
        with driver_log.open("w") as stream:
            result = subprocess.run(command, cwd=source, env=ENV, stdout=stream, stderr=subprocess.STDOUT)
        require(result.returncode == 0, "Current-source Python gate failed; inspect independent-python-driver.log")
        python = read(python_path)
        validate_python(python, read(source / "scripts/python-source-selection.json"), source, head, tree)
        require(set(python["artifacts"]) == {"log", "inventory"}, "Python execution needs its log and full inventory")
        for item in python["artifacts"].values():
            name = item["file"]
            require(isinstance(name, str) and Path(name).name == name, "Unsafe Python supporting artifact")
            path = ordinary(python_dir / name)
            require(path.stat().st_size == item["bytes"] and digest(path) == item["sha256"], "Python supporting artifact differs")
        audited = read(python_dir / python["artifacts"]["inventory"]["file"])
        require(audited.get("trackedSource") == tracked
                and audited.get("distribution") == {"dist/" + name: row for name, row in distribution.items()}
                and audited.get("untrackedEvidenceFiles") == [], "Python inventory describes another source or distribution")
        require(tracked_inventory(source) == tracked and git(source, "rev-parse", "HEAD") == head
                and git(source, "rev-parse", "HEAD^{tree}") == tree, "Source changed during verification")
        require(inventory(source / "dist") == distribution and modes(source / "dist") == distribution_modes,
                "Independent distribution changed during verification")
        require(inventory(reference / "dist") == reference_dist and modes(reference / "dist") == reference_modes
                and digest(reference / "evidence/bundle-contents.json") == audit_hash,
                "Frozen reference distribution changed during verification")
        require(digest(__file__) == record["producerSHA256"], "Execution wrapper changed during verification")
        for name in ("check_python_source.py", "python-source-selection.json", "python-source-exclusions.json"):
            shutil.copyfile(source / "scripts" / name, python_dir / name)
        shutil.copyfile(__file__, output / "verify_rc38_source.py")
        record.update(passed=True, status="passed", trackedGitClean=True, finishedAt=datetime.now(timezone.utc).isoformat(),
            build=dict(file=str(build_path), sha256=digest(build_path), unitTests=units, unitAssertions=assertions,
                       distributionFileCount=len(distribution), declarationCount=declarations, matchesFrozenDistribution=True),
            python={**{key: python[key] for key in ("passed", "sourceCommit", "discoveredTests", "selectedTests", "testsRun",
                     "successfulTests", "failures", "errors", "skipped", "expectedFailures", "unexpectedSuccesses",
                     "sourceAndDistributionUnchanged", "sourceFiles", "distributionFiles", "untrackedEvidenceFiles")},
                    "file": str(python_path), "sha256": digest(python_path), "excludedHistoricalTestCount": 47},
            pythonDriver=dict(command=command, exitCode=0, log=driver_log.name, logSHA256=digest(driver_log)))
        save(combined_path, record)
        logs = (output / "independent-check.log").read_text()
        warning, information = re.search(r"Found (\d+) warnings", logs), re.search(r"Found (\d+) infos", logs)
        summary = dict(kind="rc38-source-checks", version=VERSION, passed=True, sourceCommit=head, sourceTree=tree,
                       coreSHA256=distribution["zugumi.js"]["sha256"], moduleSHA256=distribution["index.js"]["sha256"],
                       bunTests=units, bunAssertions=assertions, distributionFiles=len(distribution), typeDeclarations=declarations,
                       distributionBytesReproduced=True, distributionModesReproduced=True, trackedSourceModesVerified=True,
                       lint=dict(passed=True, errors=0, warnings=int(warning[1]) if warning else 0,
                                 information=int(information[1]) if information else 0),
                       typecheckPassed=True, buildPassed=True, bundleAuditPassed=True,
                       python={key: python[key] for key in ("passed", "discoveredTests", "selectedTests", "testsRun", "successfulTests",
                              "failures", "errors", "skipped", "expectedFailures", "unexpectedSuccesses", "sourceAndDistributionUnchanged")},
                       historicalPythonMethodsExcluded=47, historicalPythonSuitePassed=False,
                       originalRecoveredHistoryIncluded=False, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
                       producerSHA256=record["producerSHA256"], scope=record["scope"],
                       records={path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*")) if path.is_file()})
        save(output / "source-checks.json", summary)
        print(json.dumps({key: summary[key] for key in ("passed", "sourceCommit", "bunTests", "bunAssertions", "distributionFiles", "typeDeclarations", "python")}, indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        record.update(passed=False, status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                      error=type(error).__name__ + ": " + str(error), finishedAt=datetime.now(timezone.utc).isoformat())
        save(combined_path, record)
        print(record["error"], file=sys.stderr)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    raise SystemExit(main())
