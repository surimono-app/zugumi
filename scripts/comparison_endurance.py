"""Exercise both browsers against an isolated copy of the offline comparison assets."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json


def assemble(project, files, runs, minimum_seconds=470, schedule="sequential"):
    actual = {
        name: hashlib.sha256((project / name).read_bytes()).hexdigest()
        for name in files
    }
    if actual != files:
        raise ValueError("The tested package differs from the candidate assets.")
    if set(runs) != {"chromium", "webkit"}:
        raise ValueError("Both browser engines must complete the endurance check.")
    for engine, row in runs.items():
        if (
            row["browser"]["engine"] != engine
            or row["comparisonSHA256"] != comparison_hashes(project)
            or row.get("bundleSHA256") != bundle_hashes(project)
            or row["seconds"] < minimum_seconds
            or row["completedSelections"] % 216
            or row["completedSelections"] < 216
            or row["waitLimitMs"] != 30000
            or row.get("recoveredWaitTimeouts")
            or row["externalRequests"]
            or row["pageErrors"]
            or not row["sourceHeadingAndDownloadMatch"]
            or not row["blobURLMatchesDisplayedSheets"]
        ):
            raise ValueError(f"The endurance check did not pass on {engine}.")
    return {
        "bundleSHA256": {name: actual[name] for name in bundle_hashes()},
        "comparisonSHA256": comparison_hashes(project),
        "schedule": schedule,
        "scope": "Both browsers operated the isolated offline UI. The package contained the engine scripts, UI and preview font data; fixed PNGs were intentionally absent. Each choice checked the requested source, headings, download name and number of live SVG URLs. Separate proof-preview tests exercise all 24 fixed PNGs.",
        "minimumSecondsPerBrowser": minimum_seconds,
        "verifiedRuns": {
            "waitForEachSelectionMs": 30000,
            "chromiumMinimumSeconds": minimum_seconds,
            "webkitMinimumSeconds": minimum_seconds,
            "additionalRecoveryObservationMsByBrowser": {
                engine: row.get("recoveryObservationMs", 0)
                for engine, row in runs.items()
            },
        },
        **runs,
    }


def run(output, strict, parallel):
    files = {**bundle_hashes(), **comparison_hashes()}
    with TemporaryDirectory(prefix="zugumi-ui-") as temp:
        work = Path(temp)
        project = work / "配布資材 A5"
        for name in files:
            target = project / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT / name, target)
        shutil.copy2(ROOT / "README.md", project / "README.md")
        jobs = []
        exits = []
        for engine, offset in (("chromium", 0), ("webkit", 109)):
            command = [
                sys.executable,
                str(ROOT / "scripts/comparison_walkthrough.py"),
                "--project",
                str(project),
                "--browser",
                engine,
                "--min-seconds",
                "475",
                "--wait-ms",
                "30000",
                "--start-offset",
                str(offset),
                "--report",
                str(work / (engine + ".json")),
            ]
            if strict:
                command.append("--strict-environment")
            if parallel:
                jobs.append(subprocess.Popen(command))
            else:
                exits.append(subprocess.run(command, check=False).returncode)
        if parallel:
            exits = [job.wait() for job in jobs]
        if any(exits):
            failures = {}
            for engine, code in zip(("chromium", "webkit"), exits, strict=True):
                record = work / (engine + ".json")
                failures[engine] = {
                    "exitCode": code,
                    "observation": json.loads(record.read_text())
                    if record.is_file()
                    else None,
                }
            write_json(output, {"passed": False, "runs": failures})
            raise RuntimeError(
                f"Comparison endurance run failed; browser details saved to {output}"
            )
        runs = {
            e: json.loads((work / (e + ".json")).read_text())
            for e in ("chromium", "webkit")
        }
        write_json(
            output,
            assemble(
                project, files, runs, schedule="parallel" if parallel else "sequential"
            ),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report", type=Path, default=ROOT / "evidence/ui-endurance.json"
    )
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="Run both browser engines together as an additional shared-load check.",
    )
    a = parser.parse_args()
    run(a.report, a.strict_environment, a.parallel)
