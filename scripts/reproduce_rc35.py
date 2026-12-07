"""Verify RC35 against the exact RC34 distribution and retained defect controls.

New layouts compare with RC34. Earlier fixes retain their original RC33/32/31/
30/29 baselines. Every attempt uses a fresh directory and freezes source,
distribution, runtime, baseline, catalogue and generated evidence bytes.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from frozen_acceptance import run_frozen_acceptance
from rc35_receipts import validate_stage_receipt
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc34 import (
    BASELINE_CORE as RC33_CORE, ENGINES, FOCUSED_STAGES as RC34_STAGES,
    HISTORICAL_CORES as EARLIER_CORES, Stage, source_input_paths as historical_source_input_paths,
)


VERSION = "0.1.0-rc.35"
BASELINE_VERSION = "0.1.0-rc.34"
BASELINE_CORE = "bc9f30ba9a27162600997cba304b6e76cf78aa182bf240e839a4057f3beb83b0"
HISTORICAL_CORES = {"rc33": RC33_CORE, **EARLIER_CORES}
CATALOGUE_SHA256 = {
    "chromium": "56eb252c71794c56aa7e38349f9e05fdeef042d8277dc8ebee728a7f7ef6d5ab",
    "webkit": "0c278df800c2dc7999fd6446638391fd3d67665f05f0fa0829cb04a7e8530d6b",
}
NEW_FOCUSED_STAGES = (
    ("c4-authored-paper", "tests/inspect_c4_authored_paper.py", "previous"),
    ("sequence-inline-activation", "tests/inspect_sequence_inline_activation.py", "previous"),
)
SOURCE_ROOT_FILES = ("bun.lock", "tsconfig.json", "tsconfig.dist.json", "requirements-dev.txt", "biome.json")
EXTRA_SOURCE_PATTERNS = (("integration", ("*.js", "*.ts")),)


def source_input_paths():
    paths = historical_source_input_paths()
    for folder, patterns in EXTRA_SOURCE_PATTERNS:
        for pattern in patterns:
            for path in (ROOT / folder).rglob(pattern):
                paths[path.relative_to(ROOT).as_posix()] = path
    for name in SOURCE_ROOT_FILES:
        path = ROOT / name
        if path.exists() or path.is_symlink():
            paths[name] = path
    return paths


def stage_baseline(role, current_core):
    if role == "previous":
        return dict(role="previous-release", version=BASELINE_VERSION, coreSHA256=BASELINE_CORE)
    if role in HISTORICAL_CORES:
        return dict(role="historical-regression", version="0.1.0-rc." + role[2:],
                    coreSHA256=HISTORICAL_CORES[role])
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    raise ValueError("Unknown baseline role: " + role)


def stages(distributions, output, engines, runtime, catalogue_directory):
    def python(script, *arguments):
        return (sys.executable, ROOT / script, *arguments)

    inherited = tuple((name, script, "rc33" if role == "previous" else role)
                      for name, script, role in RC34_STAGES)
    for engine in engines:
        for name, script, baseline in (*NEW_FOCUSED_STAGES, *inherited):
            extras = ("--strict-environment",) if name in ("c4-authored-paper", "native-provider-errors") else ()
            if name == "c4-authored-captions":
                extras += ("--allow-grouped-paper-fit",)
            yield Stage(f"{name}-{engine}", python(
                script, "--browser", engine, "--previous-dist", distributions[baseline],
                "--dist", ROOT / "dist", "--output", output / name / engine, *extras,
            ), f"{name}/{engine}/{name}-{engine}.json", baseline)
        for name, script, target, artifact in (
            ("request-validation", "tests/inspect_request_validation.py",
             output / "request-validation" / engine,
             f"request-validation/{engine}/request-validation-{engine}.json"),
            ("request-isolation", "tests/inspect_request_isolation.py",
             output / "request-isolation" / engine,
             f"request-isolation/{engine}/request-isolation-{engine}.json"),
            ("module", "tests/inspect_module_browser.py", output / "module",
             f"module/module-{engine}.json"),
            ("example", "tests/inspect_browser_example.py", output / "example" / engine,
             f"example/{engine}/browser-example-{engine}.json"),
        ):
            extras = ("--dist", ROOT / "dist") if name in ("request-validation", "request-isolation") else ()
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
            "scripts/check_development_print.py", "--browser", engine, "--strict-environment",
            "--output", output / f"development-{engine}.json",
            "--artwork", output / f"development-svg-{engine}",
        ), f"development-{engine}.json")
        yield Stage(f"catalogue-comparison-{engine}", python(
            "scripts/compare_catalogues.py", "--before", catalogue_directory / f"development-{engine}.json",
            "--after", output / f"development-{engine}.json", "--before-version", BASELINE_VERSION,
            "--after-version", VERSION, "--before-bundle", distributions["previous"] / "zugumi.js",
            "--after-bundle", ROOT / "dist/zugumi.js",
            "--output", output / f"catalogue-comparison-{engine}.json",
        ), f"catalogue-comparison-{engine}.json", "previous")


def bind_baselines(distributions, engines, catalogue_directory, paths, identities):
    for role, expected in {"previous": BASELINE_CORE, **HISTORICAL_CORES}.items():
        path = distributions[role] / "zugumi.js"
        if digest(path) != expected:
            raise ValueError("The exact pinned " + role + " distribution is required")
        for asset in sorted(distributions[role].rglob("*.js")):
            key = "baseline-" + role + "/" + asset.relative_to(distributions[role]).as_posix()
            paths[key], identities[key] = asset, digest(asset)
    for engine in engines:
        path = catalogue_directory / f"development-{engine}.json"
        if digest(path) != CATALOGUE_SHA256[engine]:
            raise ValueError("The final RC34 catalogue identity differs: " + engine)
        data = json.loads(path.read_text())
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("strictEnvironment") is not True
                or data.get("browser", {}).get("engine") != engine):
            raise ValueError("The RC34 catalogue does not identify its pinned browser build")
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact final RC34 distribution")
    parser.add_argument("--previous-catalogue-dir", type=Path,
                        default=ROOT / "evidence/rc34/acceptance-5")
    for release in HISTORICAL_CORES:
        parser.add_argument("--" + release + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; this cannot receive complete acceptance")
    args = parser.parse_args()
    output = args.output or ROOT / "evidence/rc35" / datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")
    output = output.absolute()
    distributions = {"previous": args.previous_dist.resolve(), **{
        release: getattr(args, release + "_regression_dist").resolve() for release in HISTORICAL_CORES
    }}
    runtime, catalogue = args.runtime.resolve(), args.previous_catalogue_dir.resolve()
    engines = list(dict.fromkeys(args.browser or ENGINES))
    required = list(stages(distributions, output, ENGINES, runtime, catalogue))
    selected = [stage for stage in stages(distributions, output, engines, runtime, catalogue)
                if not args.only or stage.name == args.only]

    def prepare():
        if json.loads((ROOT / "package.json").read_text())["version"] != VERSION:
            raise ValueError("This runner is pinned to " + VERSION)
        paths, identities = acceptance_inputs(runtime, VERSION)
        bind_baselines(distributions, engines, catalogue, paths, identities)
        return paths, identities

    def validate(stage, directory, identities, baseline):
        validate_stage_receipt(stage, directory, identities, baseline, VERSION,
                               json.loads((ROOT / "scripts/browser-lock.json").read_text()))

    return run_frozen_acceptance(
        root=ROOT, version=VERSION, previous_version=BASELINE_VERSION, previous_core=BASELINE_CORE,
        runner_path=Path(__file__), output=output, required=required, selected=selected,
        full_requested=not args.only and set(engines) == set(ENGINES),
        prepare_inputs=prepare, source_paths=source_input_paths, baseline_for=stage_baseline,
        validate_receipt=validate,
        scope="New C4 paper-fit and inline-activation layouts compare with final RC34. Retained layout repairs use their original historical controls. Current request validation checks reject malformed inputs before provider work. Browser evidence does not establish macOS WKWebView or physical-printer acceptance.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
