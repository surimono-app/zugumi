"""Reproduce RC33 acceptance against the exact final RC32 browser build.

Each invocation preserves its own output directory, stage logs, and input
identities. New participant-wrap, four-table ER, cycle and catalogue comparisons use RC32.
RC31 retains the self-call, blank-row and three-table branch fix controls.
Inherited ER/class padding and timeline fixes retain RC30 as their defect control.
Older sequence, authored class-title and provider-error contracts retain RC29.
Historical controls must not be counted as new improvements over RC32.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from reproduce_rc28 import ROOT, acceptance_inputs, digest, input_hashes, write_receipt
from reproduce_rc29 import optional_source_commit


VERSION = "0.1.0-rc.33"
BASELINE_VERSION = "0.1.0-rc.32"
RC32_CORE = "30a878f5e06ce1c8593f4b920da868c2afbb699e2f706f6162ac01ea3291b140"
RC32_CATALOGUE_SHA256 = {
    "chromium": "0853937c4d94cad5c1ab36c288289d795a83564f752074f66192e46e2f6b1441",
    "webkit": "5e1794d030ac5fee3d73bbbd9a2a14551d28be22286622213661653ff824cd8a",
}
RC31_REGRESSION_VERSION = "0.1.0-rc.31"
RC31_REGRESSION_CORE = "b4971b98c36e6949b4483c02de763eae2687c5648736b2b6ebe27e8560debb96"
RC30_REGRESSION_VERSION = "0.1.0-rc.30"
RC30_REGRESSION_CORE = "d566c38989851120d051a3544757e7cde05324495ed7d88da371f61cc81b8aec"
RC29_REGRESSION_VERSION = "0.1.0-rc.29"
RC29_REGRESSION_CORE = "6e990490a0202ba707c8e0cccbc3564d2bc5de5f97daca31db78cb9e88df5508"
ENGINES = ("chromium", "webkit")


def catalogue_baseline(engine):
    return ROOT / f"evidence/rc32/acceptance-2/development-{engine}.json"


def stages(previous, rc31_regression, rc30_regression, regression, output, engines, runtime):
    def python(script, *arguments):
        return [sys.executable, ROOT / script, *arguments]

    for engine in engines:
        for name, script in (
            ("sequence-participant-wrap", "tests/inspect_sequence_participant_wrap.py"),
            ("er-four-table-fit", "tests/inspect_er_four_table_fit.py"),
            ("er-cycle-fit", "tests/inspect_er_cycle_fit.py"),
        ):
            yield f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", previous,
                "--dist", ROOT / "dist", "--output", output / name / engine,
            )
        for name, script in (
            ("sequence-caption-space", "tests/inspect_sequence_caption_space.py"),
            ("er-branch-fit", "tests/inspect_er_branch_fit.py"),
        ):
            yield f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", rc31_regression,
                "--dist", ROOT / "dist", "--output", output / name / engine,
            )
        for name, script in (
            ("er-cell-padding", "tests/inspect_er_cell_padding.py"),
            ("box-padding", "tests/inspect_box_padding.py"),
            ("timeline-title-clearance", "tests/inspect_timeline_title_clearance.py"),
        ):
            yield f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", rc30_regression,
                "--dist", ROOT / "dist", "--output", output / name / engine,
            )
        for name, script in (
            ("sequence-caption-replies", "tests/inspect_sequence_caption_replies.py"),
            ("class-authored-titles", "tests/inspect_class_authored_titles.py"),
        ):
            yield f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", regression,
                "--dist", ROOT / "dist", "--output", output / name / engine,
            )
        yield f"native-provider-errors-{engine}", python(
            "tests/inspect_native_provider_errors.py", "--browser", engine,
            "--previous-dist", regression, "--dist", ROOT / "dist",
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


def baseline_for_stage(name, current_core):
    if name.startswith(("sequence-participant-wrap-", "er-four-table-fit-", "er-cycle-fit-", "catalogue-comparison-")):
        return {"role": "previous-release", "version": BASELINE_VERSION, "coreSHA256": RC32_CORE}
    if name.startswith(("sequence-caption-space-", "er-branch-fit-")):
        return {"role": "historical-regression", "version": RC31_REGRESSION_VERSION, "coreSHA256": RC31_REGRESSION_CORE}
    if name.startswith(("er-cell-padding-", "box-padding-", "timeline-title-clearance-")):
        return {"role": "historical-regression", "version": RC30_REGRESSION_VERSION, "coreSHA256": RC30_REGRESSION_CORE}
    if name.startswith(("sequence-caption-replies-", "class-authored-titles-", "native-provider-errors-")):
        return {"role": "historical-regression", "version": RC29_REGRESSION_VERSION, "coreSHA256": RC29_REGRESSION_CORE}
    return {"role": "current-build", "version": VERSION, "coreSHA256": current_core}


def artifact_paths_for_stage(name):
    """Declare the receipt consumed by later reports for every required stage."""
    kind, engine = name.rsplit("-", 1)
    if engine not in ENGINES:
        raise ValueError("Unknown acceptance stage: " + name)
    if kind in (
        "sequence-participant-wrap", "er-four-table-fit", "er-cycle-fit",
        "sequence-caption-space", "er-branch-fit", "er-cell-padding", "box-padding",
        "timeline-title-clearance", "sequence-caption-replies", "class-authored-titles",
        "native-provider-errors", "request-isolation",
    ):
        return (f"{kind}/{engine}/{kind}-{engine}.json",)
    if kind == "module":
        return (f"module/module-{engine}.json",)
    if kind == "example":
        return (f"example/{engine}/browser-example-{engine}.json",)
    if kind == "runtime":
        return (f"runtime-{engine}.json",)
    if kind == "catalogue":
        return (f"development-{engine}.json",)
    if kind == "catalogue-comparison":
        return (f"catalogue-comparison-{engine}.json",)
    raise ValueError("Unknown acceptance stage: " + name)


def capture_stage_artifacts(name, output):
    identities = {}
    for relative in artifact_paths_for_stage(name):
        path = output / relative
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(output):
            raise ValueError("Stage did not produce its regular receipt: " + relative)
        if not isinstance(json.loads(path.read_text()), dict):
            raise ValueError("Stage receipt is not a JSON object: " + relative)
        identities[relative] = digest(path)
    return identities


def unchanged_stage_artifacts(output, steps):
    for step in steps:
        if step["status"] != "passed":
            continue
        if capture_stage_artifacts(step["name"], output) != step.get("artifactsSHA256"):
            return False
    return True


def bind_baselines(previous, rc31_regression, rc30_regression, regression, engines, paths, identities):
    if digest(previous / "zugumi.js") != RC32_CORE:
        raise ValueError("The exact final RC32 browser distribution is required")
    paths["previousCore"] = previous / "zugumi.js"
    identities["previousCore"] = RC32_CORE
    if digest(rc31_regression / "zugumi.js") != RC31_REGRESSION_CORE:
        raise ValueError("The exact final RC31 regression distribution is required")
    paths["rc31RegressionCore"] = rc31_regression / "zugumi.js"
    identities["rc31RegressionCore"] = RC31_REGRESSION_CORE
    if digest(rc30_regression / "zugumi.js") != RC30_REGRESSION_CORE:
        raise ValueError("The exact final RC30 regression distribution is required")
    paths["rc30RegressionCore"] = rc30_regression / "zugumi.js"
    identities["rc30RegressionCore"] = RC30_REGRESSION_CORE
    if digest(regression / "zugumi.js") != RC29_REGRESSION_CORE:
        raise ValueError("The exact final RC29 regression distribution is required")
    paths["historicalRegressionCore"] = regression / "zugumi.js"
    identities["historicalRegressionCore"] = RC29_REGRESSION_CORE
    for engine in engines:
        path = catalogue_baseline(engine)
        expected = RC32_CATALOGUE_SHA256[engine]
        if digest(path) != expected:
            raise ValueError("The historical RC32 catalogue SHA-256 differs: " + engine)
        baseline = json.loads(path.read_text())
        if (
            baseline.get("version") != BASELINE_VERSION
            or baseline.get("coreSHA256") != RC32_CORE
            or baseline.get("strictEnvironment") is not True
            or baseline.get("browser", {}).get("engine") != engine
        ):
            raise ValueError("Unexpected historical RC32 catalogue identity: " + engine)
        name = f"catalogueBaseline-{engine}"
        paths[name] = path
        identities[name] = expected


def source_input_paths():
    # Probes import production source and shared measurement helpers. Freeze
    # those inputs, manuscripts, and consumers as well as the built assets.
    sources = {}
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
                sources[name] = path
    return sources


def bind_source_inputs(paths, identities):
    sources = source_input_paths()
    for name, path in sources.items():
        paths[name] = path
        identities[name] = digest(path)
    return set(sources)


def unchanged_inputs(paths, identities, source_names):
    # A newly added fixture or helper is also an input change, even though it
    # has no entry in the initial hash map. Stop rather than mix inventories.
    return source_names == set(source_input_paths()) and input_hashes(paths) == identities


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument(
        "--regression-dist", type=Path, required=True,
        help="Exact final RC29 distribution for inherited fix contracts; separate from the RC32 release comparison.",
    )
    parser.add_argument(
        "--rc30-regression-dist", type=Path, required=True,
        help="Exact final RC30 distribution for inherited ER/class padding and timeline title contracts.",
    )
    parser.add_argument("--rc31-regression-dist", type=Path, required=True,
                        help="Exact final RC31 distribution for inherited self-call, blank-row and ER-branch fixes.")
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="A new directory; existing evidence is never overwritten.")
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; its success is not full acceptance.")
    args = parser.parse_args()
    requested = args.output or ROOT / "evidence/rc33" / datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
    if requested.exists() or requested.is_symlink():
        raise ValueError("Choose a new output directory so earlier evidence cannot be overwritten: " + str(requested))
    output = requested.resolve()
    output.mkdir(parents=True)
    logs = output / "logs"
    logs.mkdir()
    previous, regression, runtime = args.previous_dist.resolve(), args.regression_dist.resolve(), args.runtime.resolve()
    rc31_regression = args.rc31_regression_dist.resolve()
    rc30_regression = args.rc30_regression_dist.resolve()
    engines = list(dict.fromkeys(args.browser or ENGINES))
    all_stages = list(stages(previous, rc31_regression, rc30_regression, regression, output, engines, runtime))
    selected = [(name, command) for name, command in all_stages if not args.only or name == args.only]
    required_stages = [name for name, _ in stages(previous, rc31_regression, rc30_regression, regression, output, ENGINES, runtime)]
    record = dict(
        kind="rc33-browser-acceptance", version=VERSION,
        startedAt=datetime.now(timezone.utc).isoformat(), passed=False,
        status="preparing", steps=[], selectedStages=[name for name, _ in selected],
        requiredStages=required_stages, completeAcceptance=False,
        fullAcceptanceRequested=not args.only and set(engines) == set(ENGINES),
        runnerSHA256=digest(Path(__file__)), baselineVersion=BASELINE_VERSION,
        baselineCoreSHA256=RC32_CORE,
        rc31RegressionVersion=RC31_REGRESSION_VERSION,
        rc31RegressionCoreSHA256=RC31_REGRESSION_CORE,
        rc30RegressionVersion=RC30_REGRESSION_VERSION,
        rc30RegressionCoreSHA256=RC30_REGRESSION_CORE,
        regressionBaselineVersion=RC29_REGRESSION_VERSION,
        regressionCoreSHA256=RC29_REGRESSION_CORE,
        catalogueBaselineNote="The unchanged final RC32 catalogue records the same exact core bundle used by the new participant-wrap, four-table ER and cycle comparisons. Historical catalogue observations are not new executions.",
        historicalRegressionNote="RC31 retains self-call, blank-row and three-table branch fix controls. Inherited ER/class padding and timeline title contracts use final RC30. Older sequence replies, authored class titles and provider-error contracts use final RC29. These checks verify retained fixes and are not new improvements over RC32.",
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
        bind_baselines(previous, rc31_regression, rc30_regression, regression, engines, paths, identities)
        source_names = bind_source_inputs(paths, identities)
        record.update(
            status="running", coreSHA256=identities["dist/zugumi.js"], inputSHA256=identities,
            runtimeArchiveSHA256=identities["runtimeArchive"], sourceCommit=optional_source_commit(ROOT),
            stageBaselines={name: baseline_for_stage(name, identities["dist/zugumi.js"]) for name in required_stages},
        )
        write_receipt(receipt, record)
        for name, command in selected:
            active = None
            if not unchanged_inputs(paths, identities, source_names):
                raise RuntimeError("Acceptance inputs changed; rebuild and start a new run")
            if not unchanged_stage_artifacts(output, record["steps"]):
                raise RuntimeError("An accepted stage receipt changed; start a new run")
            print("START", name, flush=True)
            log = logs / f"{name}.log"
            active = dict(
                name=name, status="running", exitCode=None, log=log.relative_to(output).as_posix(),
                baseline=record["stageBaselines"][name],
            )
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
            if not unchanged_inputs(paths, identities, source_names):
                raise RuntimeError("Acceptance inputs changed during " + name)
            if not unchanged_stage_artifacts(output, record["steps"]):
                raise RuntimeError("An accepted stage receipt changed during " + name)
            active["artifactsSHA256"] = capture_stage_artifacts(name, output)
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
