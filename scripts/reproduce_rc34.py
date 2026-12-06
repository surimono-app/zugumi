"""Verify RC34 with frozen inputs and the exact final RC33 comparison build.

New sequence-tab, state-terminal and C4 checks compare against RC33.
Retained ER, class, timeline and provider checks use their original defect
controls. Every invocation writes a new directory, so failures and earlier
successful results remain separately reviewable.
"""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from reproduce_rc28 import ROOT, acceptance_inputs, digest, input_hashes, write_receipt
from reproduce_rc29 import optional_source_commit


VERSION = "0.1.0-rc.34"
BASELINE_VERSION = "0.1.0-rc.33"
BASELINE_CORE = "0b99a61b840257b20966d8cbe95cfe7ad238dcd9270113808a56eeaefdfd4598"
CATALOGUE_SHA256 = {
    "chromium": "2ef2cdcae3c527e02e68f07821a95e88980b691ced96a6b075629b1c1b2ad4bc",
    "webkit": "9a77d8a58f770567373e7155d847288dfebe4369431755361795e00a06c998a1",
}
HISTORICAL_CORES = {
    "rc32": "30a878f5e06ce1c8593f4b920da868c2afbb699e2f706f6162ac01ea3291b140",
    "rc31": "b4971b98c36e6949b4483c02de763eae2687c5648736b2b6ebe27e8560debb96",
    "rc30": "d566c38989851120d051a3544757e7cde05324495ed7d88da371f61cc81b8aec",
    "rc29": "6e990490a0202ba707c8e0cccbc3564d2bc5de5f97daca31db78cb9e88df5508",
}
ENGINES = ("chromium", "webkit")
FOCUSED_STAGES = (
    ("sequence-tab-padding", "tests/inspect_sequence_tab_padding.py", "previous"),
    ("state-terminals", "tests/inspect_state_terminals.py", "previous"),
    ("c4-occurrences", "tests/inspect_c4_occurrences.py", "previous"),
    ("c4-authored-captions", "tests/inspect_c4_authored_captions.py", "previous"),
    ("er-four-table-fit", "tests/inspect_er_four_table_fit.py", "rc32"),
    ("er-cycle-fit", "tests/inspect_er_cycle_fit.py", "rc32"),
    ("er-branch-fit", "tests/inspect_er_branch_fit.py", "rc31"),
    ("er-cell-padding", "tests/inspect_er_cell_padding.py", "rc30"),
    ("box-padding", "tests/inspect_box_padding.py", "rc30"),
    ("timeline-title-clearance", "tests/inspect_timeline_title_clearance.py", "rc30"),
    ("class-authored-titles", "tests/inspect_class_authored_titles.py", "rc29"),
    ("native-provider-errors", "tests/inspect_native_provider_errors.py", "rc29"),
)


@dataclass(frozen=True)
class Stage:
    name: str
    command: tuple
    artifact: str
    baseline: str = "current"


def catalogue_baseline(engine):
    return ROOT / f"evidence/rc33/acceptance-2/development-{engine}.json"


def stage_baseline(role, current_core):
    if role == "previous":
        return dict(role="previous-release", version=BASELINE_VERSION, coreSHA256=BASELINE_CORE)
    if role in HISTORICAL_CORES:
        return dict(role="historical-regression", version="0.1.0-rc." + role[2:],
                    coreSHA256=HISTORICAL_CORES[role])
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    raise ValueError("Unknown baseline role: " + role)


def stages(distributions, output, engines, runtime):
    def python(script, *arguments):
        return (sys.executable, ROOT / script, *arguments)

    for engine in engines:
        for name, script, baseline in FOCUSED_STAGES:
            extras = ("--strict-environment",) if name == "native-provider-errors" else ()
            yield Stage(f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", distributions[baseline],
                "--dist", ROOT / "dist", "--output", output / name / engine, *extras,
            ), f"{name}/{engine}/{name}-{engine}.json", baseline)
        for name, script, target, artifact in (
            ("request-isolation", "tests/inspect_request_isolation.py",
             output / "request-isolation" / engine,
             f"request-isolation/{engine}/request-isolation-{engine}.json"),
            ("module", "tests/inspect_module_browser.py", output / "module",
             f"module/module-{engine}.json"),
            ("example", "tests/inspect_browser_example.py", output / "example" / engine,
             f"example/{engine}/browser-example-{engine}.json"),
        ):
            extras = ("--dist", ROOT / "dist") if name == "request-isolation" else ()
            yield Stage(f"{name}-{engine}", python(
                script, "--browser", engine, "--strict-environment", "--output", target, *extras,
            ), artifact)
        yield Stage(f"runtime-{engine}", python(
            "tests/inspect_runtime_delivery.py", runtime, "--browser", engine,
            "--strict-environment", "--host-mermaid", ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
            "--output", output / f"runtime-{engine}.json",
        ), f"runtime-{engine}.json")
        yield Stage(f"browser-api-{engine}", python(
            "scripts/browser_checks.py", "--browser", engine, "--strict-environment",
            "--report", output / f"browser-api-{engine}.json",
        ), f"browser-api-{engine}.json")
        yield Stage(f"catalogue-{engine}", python(
            "scripts/check_development_print.py", "--browser", engine,
            "--strict-environment", "--output", output / f"development-{engine}.json",
            "--artwork", output / f"development-svg-{engine}",
        ), f"development-{engine}.json")
        yield Stage(f"catalogue-comparison-{engine}", python(
            "scripts/compare_catalogues.py", "--before", catalogue_baseline(engine),
            "--after", output / f"development-{engine}.json",
            "--before-version", BASELINE_VERSION, "--after-version", VERSION,
            "--before-bundle", distributions["previous"] / "zugumi.js",
            "--after-bundle", ROOT / "dist/zugumi.js",
            "--output", output / f"catalogue-comparison-{engine}.json",
        ), f"catalogue-comparison-{engine}.json", "previous")


def source_input_paths():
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
                sources[path.relative_to(ROOT).as_posix()] = path
    return sources


def bind_baselines(distributions, engines, paths, identities):
    for role, expected in {"previous": BASELINE_CORE, **HISTORICAL_CORES}.items():
        path = distributions[role] / "zugumi.js"
        if digest(path) != expected:
            raise ValueError("The exact pinned " + role + " distribution is required")
        key = "baseline-" + role
        paths[key], identities[key] = path, expected
    for engine in engines:
        path = catalogue_baseline(engine)
        if digest(path) != CATALOGUE_SHA256[engine]:
            raise ValueError("The final RC33 catalogue identity differs: " + engine)
        data = json.loads(path.read_text())
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("strictEnvironment") is not True
                or data.get("browser", {}).get("engine") != engine):
            raise ValueError("The RC33 catalogue does not identify its pinned browser build")
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def artifact_identity(output, relative):
    path = output / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(output):
        raise ValueError("Stage did not produce its regular receipt: " + relative)
    original = path.read_bytes()
    data = json.loads(original)
    if not isinstance(data, dict):
        raise ValueError("Stage receipt must be an object: " + relative)
    if (data.get("passed") is False or data.get("partial") is True
            or data.get("status") in ("preparing", "running", "failed", "interrupted", "partial")
            or any(data.get(name) for name in ("failures", "pageErrors", "externalRequests"))):
        raise ValueError("Stage receipt records failure: " + relative)
    return {relative: sha256(original).hexdigest()}


def unchanged_artifacts(output, steps):
    return all(
        artifact_identity(output, next(iter(step["artifactsSHA256"]))) == step["artifactsSHA256"]
        for step in steps if step["status"] == "passed"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact final RC33 distribution")
    for release in HISTORICAL_CORES:
        parser.add_argument("--" + release + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run a single named stage; this cannot receive complete acceptance")
    args = parser.parse_args()
    requested = args.output or ROOT / "evidence/rc34" / datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
    if requested.exists() or requested.is_symlink():
        raise ValueError("Choose a new output directory; existing evidence is never overwritten")
    output = requested.resolve()
    output.mkdir(parents=True)
    (output / "logs").mkdir()
    distributions = {"previous": args.previous_dist.resolve(), **{
        release: getattr(args, release + "_regression_dist").resolve() for release in HISTORICAL_CORES
    }}
    runtime = args.runtime.resolve()
    engines = list(dict.fromkeys(args.browser or ENGINES))
    required = list(stages(distributions, output, ENGINES, runtime))
    selected = [stage for stage in stages(distributions, output, engines, runtime)
                if not args.only or stage.name == args.only]
    record = dict(
        kind="rc34-browser-acceptance", version=VERSION, baselineVersion=BASELINE_VERSION,
        baselineCoreSHA256=BASELINE_CORE, startedAt=datetime.now(timezone.utc).isoformat(),
        passed=False, status="preparing", steps=[], completeAcceptance=False,
        requiredStages=[stage.name for stage in required], selectedStages=[stage.name for stage in selected],
        fullAcceptanceRequested=not args.only and set(engines) == set(ENGINES),
        runnerSHA256=digest(Path(__file__)),
        evidenceScope="New sequence tabs, terminal placement, C4 occurrences and authored-caption layouts compare with final RC33. Retained ER, class and timeline fixes use their own older controls. Browser checks and PDFs do not establish macOS WKWebView or physical-printer acceptance.",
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
        bind_baselines(distributions, engines, paths, identities)
        sources = source_input_paths()
        paths.update(sources)
        identities.update(input_hashes(sources))
        source_names = set(sources)

        def unchanged():
            return source_names == set(source_input_paths()) and input_hashes(paths) == identities

        core = identities["dist/zugumi.js"]
        record.update(status="running", coreSHA256=core, inputSHA256=identities,
                      runtimeArchiveSHA256=identities["runtimeArchive"], sourceCommit=optional_source_commit(ROOT),
                      stageBaselines={stage.name: stage_baseline(stage.baseline, core) for stage in required})
        write_receipt(receipt, record)
        for stage in selected:
            active = None
            if not unchanged() or not unchanged_artifacts(output, record["steps"]):
                raise RuntimeError("Acceptance inputs or an earlier receipt changed; start a new run")
            print("START", stage.name, flush=True)
            log = output / "logs" / (stage.name + ".log")
            active = dict(name=stage.name, status="running", exitCode=None,
                          log=log.relative_to(output).as_posix(), baseline=record["stageBaselines"][stage.name])
            record["steps"].append(active)
            write_receipt(receipt, record)
            with log.open("w") as stream:
                result = subprocess.run([str(part) for part in stage.command], cwd=ROOT,
                                        stdout=stream, stderr=subprocess.STDOUT)
            active.update(exitCode=result.returncode, logSHA256=digest(log))
            if result.returncode:
                raise RuntimeError(stage.name + " failed with exit code " + str(result.returncode))
            if not unchanged() or not unchanged_artifacts(output, record["steps"]):
                raise RuntimeError("Acceptance inputs or an earlier receipt changed during " + stage.name)
            active["artifactsSHA256"] = artifact_identity(output, stage.artifact)
            active["status"] = "passed"
            write_receipt(receipt, record)
            print("PASS", stage.name, flush=True)
        completed = [step["name"] for step in record["steps"] if step["status"] == "passed"]
        record.update(passed=True, status="passed", finishedAt=datetime.now(timezone.utc).isoformat(),
                      completeAcceptance=record["fullAcceptanceRequested"]
                      and completed == record["requiredStages"])
        write_receipt(receipt, record)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        message = f"{type(error).__name__}: {error}"
        record.update(passed=False, status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                      error=message, finishedAt=datetime.now(timezone.utc).isoformat())
        if active is not None and active["status"] == "running":
            active.update(status="failed", error=message)
            if log and log.exists():
                active["logSHA256"] = digest(log)
        write_receipt(receipt, record)
        print("FAIL", message, flush=True)
        if log and log.exists():
            print("\n".join(log.read_text().splitlines()[-24:]), flush=True)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    raise SystemExit(main())
