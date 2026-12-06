"""Reproduce RC30 acceptance against the exact final RC29 browser build.

Each invocation preserves its own output directory, stage logs, and input
identities. The retained RC29 catalogue is a historical comparison baseline;
the focused probes and current catalogue execute the newly built distribution.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from reproduce_rc28 import ROOT, acceptance_inputs, digest, input_hashes, write_receipt
from reproduce_rc29 import optional_source_commit


VERSION = "0.1.0-rc.30"
BASELINE_VERSION = "0.1.0-rc.29"
RC29_CORE = "6e990490a0202ba707c8e0cccbc3564d2bc5de5f97daca31db78cb9e88df5508"
RC29_CATALOGUE_SHA256 = {
    "chromium": "55aa2e0c2d3048d518e0024afb980b2e98c121632785b78d8d24cb6564d2672b",
    "webkit": "ca3977a54adfd3ce65f72867c508274e515cd3a050f4110b9b1f63e3a2013677",
}
ENGINES = ("chromium", "webkit")


def catalogue_baseline(engine):
    return ROOT / f"evidence/rc29/acceptance-retry-1/development-{engine}.json"


def stages(previous, output, engines, runtime):
    def python(script, *arguments):
        return [sys.executable, ROOT / script, *arguments]

    for engine in engines:
        for name, script in (
            ("sequence-caption-replies", "tests/inspect_sequence_caption_replies.py"),
            ("class-authored-titles", "tests/inspect_class_authored_titles.py"),
        ):
            yield f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", previous,
                "--dist", ROOT / "dist", "--output", output / name / engine,
            )
        yield f"native-provider-errors-{engine}", python(
            "tests/inspect_native_provider_errors.py", "--browser", engine,
            "--previous-dist", previous, "--dist", ROOT / "dist",
            "--strict-environment", "--output", output / "native-provider-errors" / engine,
        )
        yield f"request-isolation-{engine}", python(
            "tests/inspect_request_isolation.py", "--browser", engine,
            "--strict-environment", "--dist", ROOT / "dist",
            "--output", output / "request-isolation" / engine,
        )
        yield f"module-{engine}", python(
            "tests/inspect_module_browser.py", "--browser", engine,
            "--strict-environment", "--output", output / "module",
        )
        yield f"example-{engine}", python(
            "tests/inspect_browser_example.py", "--browser", engine,
            "--strict-environment", "--output", output / "example" / engine,
        )
        yield f"runtime-{engine}", python(
            "tests/inspect_runtime_delivery.py", runtime, "--browser", engine,
            "--strict-environment", "--host-mermaid", ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
            "--output", output / f"runtime-{engine}.json",
        )
        yield f"catalogue-{engine}", python(
            "scripts/check_development_print.py", "--browser", engine,
            "--strict-environment", "--output", output / f"development-{engine}.json",
            "--artwork", output / f"development-svg-{engine}",
        )
        yield f"catalogue-comparison-{engine}", python(
            "scripts/compare_catalogues.py", "--before", catalogue_baseline(engine),
            "--after", output / f"development-{engine}.json",
            "--before-version", BASELINE_VERSION, "--after-version", VERSION,
            "--before-bundle", previous / "zugumi.js", "--after-bundle", ROOT / "dist/zugumi.js",
            "--output", output / f"catalogue-comparison-{engine}.json",
        )


def bind_baselines(previous, engines, paths, identities):
    if digest(previous / "zugumi.js") != RC29_CORE:
        raise ValueError("The exact final RC29 browser distribution is required")
    paths["previousCore"] = previous / "zugumi.js"
    identities["previousCore"] = RC29_CORE
    for engine in engines:
        path = catalogue_baseline(engine)
        expected = RC29_CATALOGUE_SHA256[engine]
        if digest(path) != expected:
            raise ValueError("The historical RC29 catalogue SHA-256 differs: " + engine)
        baseline = json.loads(path.read_text())
        if (
            baseline.get("version") != BASELINE_VERSION
            or baseline.get("coreSHA256") != RC29_CORE
            or baseline.get("strictEnvironment") is not True
            or baseline.get("browser", {}).get("engine") != engine
        ):
            raise ValueError("Unexpected historical RC29 catalogue identity: " + engine)
        name = f"catalogueBaseline-{engine}"
        paths[name] = path
        identities[name] = expected


def bind_source_inputs(paths, identities):
    # Probes import production source and shared measurement helpers. Freeze
    # those inputs, manuscripts, and consumers as well as the built assets.
    for folder, patterns in (
        ("src", ("*.ts",)), ("tests", ("*.ts", "*.py")),
        ("scripts", ("*.ts", "*.py", "browser-lock.json")),
        ("fixtures", ("*.mmd", "*.json")),
        ("examples", ("*.html", "*.js", "*.css")),
        ("comparison", ("*.html", "*.js", "*.css", "*.json")),
    ):
        for pattern in patterns:
            for path in (ROOT / folder).rglob(pattern):
                name = path.relative_to(ROOT).as_posix()
                paths[name] = path
                identities[name] = digest(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="A new directory; existing evidence is never overwritten.")
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; its success is not full acceptance.")
    args = parser.parse_args()
    requested = args.output or ROOT / "evidence/rc30" / datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
    if requested.exists() or requested.is_symlink():
        raise ValueError("Choose a new output directory so earlier evidence cannot be overwritten: " + str(requested))
    output = requested.resolve()
    output.mkdir(parents=True)
    logs = output / "logs"
    logs.mkdir()
    previous, runtime = args.previous_dist.resolve(), args.runtime.resolve()
    engines = list(dict.fromkeys(args.browser or ENGINES))
    all_stages = list(stages(previous, output, engines, runtime))
    selected = [(name, command) for name, command in all_stages if not args.only or name == args.only]
    required_stages = [name for name, _ in stages(previous, output, ENGINES, runtime)]
    record = dict(
        kind="rc30-browser-acceptance", version=VERSION,
        startedAt=datetime.now(timezone.utc).isoformat(), passed=False,
        status="preparing", steps=[], selectedStages=[name for name, _ in selected],
        requiredStages=required_stages, completeAcceptance=False,
        fullAcceptanceRequested=not args.only and set(engines) == set(ENGINES),
        runnerSHA256=digest(Path(__file__)), baselineVersion=BASELINE_VERSION,
        baselineCoreSHA256=RC29_CORE,
        catalogueBaselineNote="The unchanged final RC29 catalogue records the same exact core bundle used by the focused before/after probes. Historical observations are not new executions.",
    )
    receipt = output / "acceptance.json"
    write_receipt(receipt, record)
    active, log = None, None
    try:
        if not selected:
            raise ValueError("Unknown acceptance stage")
        if json.loads((ROOT / "package.json").read_text())["version"] != VERSION:
            raise ValueError("This runner is pinned to " + VERSION)
        paths, identities = acceptance_inputs(runtime, VERSION)
        bind_baselines(previous, engines, paths, identities)
        bind_source_inputs(paths, identities)
        record.update(
            status="running", coreSHA256=identities["dist/zugumi.js"], inputSHA256=identities,
            runtimeArchiveSHA256=identities["runtimeArchive"], sourceCommit=optional_source_commit(ROOT),
        )
        write_receipt(receipt, record)
        for name, command in selected:
            active = None
            if input_hashes(paths) != identities:
                raise RuntimeError("Acceptance inputs changed; rebuild and start a new run")
            print("START", name, flush=True)
            log = logs / f"{name}.log"
            active = dict(name=name, status="running", exitCode=None, log=log.relative_to(output).as_posix())
            record["steps"].append(active)
            write_receipt(receipt, record)
            with log.open("w") as stream:
                result = subprocess.run([str(part) for part in command], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            active.update(exitCode=result.returncode, logSHA256=digest(log))
            if result.returncode:
                active["status"] = "failed"
                record.update(status="failed", finishedAt=datetime.now(timezone.utc).isoformat())
                write_receipt(receipt, record)
                print("FAIL", name, "\n" + "\n".join(log.read_text().splitlines()[-24:]), flush=True)
                return result.returncode
            if input_hashes(paths) != identities:
                raise RuntimeError("Acceptance inputs changed during " + name)
            active["status"] = "passed"
            write_receipt(receipt, record)
            print("PASS", name, flush=True)
        completed = [step["name"] for step in record["steps"] if step["status"] == "passed"]
        record.update(
            passed=True, status="passed", finishedAt=datetime.now(timezone.utc).isoformat(),
            completeAcceptance=record["fullAcceptanceRequested"]
            and len(completed) == len(required_stages) and set(completed) == set(required_stages),
        )
        write_receipt(receipt, record)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        message = f"{type(error).__name__}: {error}"
        record.update(
            passed=False, status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
            error=message, finishedAt=datetime.now(timezone.utc).isoformat(),
        )
        if active is not None and active.get("status") == "running":
            active.update(status="failed", error=message)
            if log and log.exists():
                active["logSHA256"] = digest(log)
        write_receipt(receipt, record)
        print("FAIL", message, flush=True)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    raise SystemExit(main())
