"""Verify RC36 against RC35 while retaining every earlier defect control.

The new sequence and ER checks compare with the exact final RC35 build.
Earlier repairs keep their RC34--RC29 baselines. The complete plan freezes
source, distribution, runtime, catalogue and every generated evidence file.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from frozen_acceptance import run_frozen_acceptance
import reproduce_rc35 as previous
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc34 import Stage
from rc36_receipts import validate_stage_receipt


VERSION = "0.1.0-rc.36"
BASELINE_VERSION = previous.VERSION
BASELINE_CORE = "5833fc01519af2683ec8b809f08c17dea2cef0fa0fa60a4dbb08af6b6ab43bcd"
HISTORICAL_CORES = {"rc34": previous.BASELINE_CORE, **previous.HISTORICAL_CORES}
CATALOGUE_PATH = "evidence/rc35/acceptance-1"
CATALOGUE_SHA256 = {
    "chromium": "b3a34d96a9c9d9db2ef210120204d68e14d90721d57aab72566ecffc5659e4b6",
    "webkit": "f275f7ba18d0ea6b5fa5be82177dc8d539c4caee9bc16044d9c2066b786a36db",
}
ENGINES = previous.ENGINES
SOURCE_ROOT_FILES = (*previous.SOURCE_ROOT_FILES, "scripts/python-source-exclusions.json",
                     "scripts/python-source-selection.json")
EXTRA_SOURCE_PATTERNS = previous.EXTRA_SOURCE_PATTERNS
NEW_FOCUSED_STAGES = (
    ("sequence-page-height", "tests/inspect_sequence_page_height.py"),
    ("sequence-caption-readability", "tests/inspect_sequence_caption_readability.py"),
    ("er-unbroken-padding", "tests/inspect_er_unbroken_padding.py"),
)


def source_input_paths():
    paths = previous.source_input_paths()
    for name in SOURCE_ROOT_FILES[len(previous.SOURCE_ROOT_FILES):]:
        policy = ROOT / name
        if not policy.is_file() or policy.is_symlink():
            raise ValueError("The maintained Python-test contract is missing or linked")
        paths[name] = policy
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


def replace_argument(command, option, value):
    """Change one declared command option without rewriting unrelated controls."""
    command = list(command)
    if command.count(option) != 1 or command.index(option) + 1 == len(command):
        raise ValueError("Expected one option and value: " + option)
    command[command.index(option) + 1] = value
    return tuple(command)


def stages(distributions, output, engines, runtime, catalogue_directory):
    retained = {"previous": distributions["rc34"],
                **{role: distributions[role] for role in previous.HISTORICAL_CORES}}
    for engine in engines:
        for family, script in NEW_FOCUSED_STAGES:
            strict = ("--strict-environment",) if family == "sequence-caption-readability" else ()
            yield Stage(f"{family}-{engine}", (
                sys.executable, ROOT / script, "--browser", engine,
                "--previous-dist", distributions["previous"], "--dist", ROOT / "dist",
                "--output", output / family / engine,
                *strict,
            ), f"{family}/{engine}/{family}-{engine}.json", "previous")
        for stage in previous.stages(retained, output, (engine,), runtime, catalogue_directory):
            if stage.name == f"catalogue-comparison-{engine}":
                command = replace_argument(stage.command, "--before-version", BASELINE_VERSION)
                command = replace_argument(command, "--after-version", VERSION)
                command = replace_argument(command, "--before-bundle", distributions["previous"] / "zugumi.js")
                yield Stage(stage.name, command, stage.artifact, "previous")
            else:
                role = "rc34" if stage.baseline == "previous" else stage.baseline
                yield Stage(stage.name, stage.command, stage.artifact, role)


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
            raise ValueError("The final RC35 catalogue identity differs: " + engine)
        data = json.loads(path.read_text())
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("strictEnvironment") is not True
                or data.get("browser", {}).get("engine") != engine):
            raise ValueError("The RC35 catalogue does not identify its pinned browser build")
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact final RC35 distribution")
    parser.add_argument("--previous-catalogue-dir", type=Path, default=ROOT / CATALOGUE_PATH)
    for release in HISTORICAL_CORES:
        parser.add_argument("--" + release + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; this cannot receive complete acceptance")
    args = parser.parse_args()
    output = (args.output or ROOT / "evidence/rc36" /
              datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S%fZ")).absolute()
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
        scope="New sequence and ER repairs compare with final RC35. All earlier layout and request controls retain their original baselines. Browser and digital PDF evidence does not establish macOS WKWebView or physical-printer acceptance.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
