"""Accept RC40 against RC39 while retaining every RC39 regression stage.

The inherited 66 stages retain their historical comparison builds. Their two
catalogue comparisons move to the latest accepted RC39 records; each browser
still renders the 360-manuscript A4/A5 catalogue once. Six focused comparisons
per browser exercise the new behavior and the retained authored-LR limits.
"""

import argparse
from pathlib import Path
import json
import sys

from frozen_acceptance import run_frozen_acceptance
import reproduce_rc39 as previous
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc34 import Stage

VERSION = "0.1.0-rc.40"
BASELINE_VERSION = previous.VERSION
BASELINE_CORE = "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"
HISTORICAL_CORES = {"rc38": previous.BASELINE_CORE, **previous.HISTORICAL_CORES}
CATALOGUE_PATH = "evidence/rc39/acceptance-2"
CATALOGUE_SHA256 = {
    "chromium": "6ca45dbedf705480cb971e1be4d25cd86e8a6e0078458a5848c844a5f5b9e87d",
    "webkit": "3f3337b81f6b7288ac13fadece6eb8b35b218f08e91530f19c789f172037f866",
}
ENGINES = previous.ENGINES
SOURCE_ROOT_FILES = previous.SOURCE_ROOT_FILES
EXTRA_SOURCE_PATTERNS = (*previous.EXTRA_SOURCE_PATTERNS, ("tests", ("*.js",)))
NEW_FOCUSED_STAGES = (
    ("er-comment-density", "tests/inspect_er_comment_density.py"),
    ("er-comment-branch", "tests/inspect_er_comment_branch.py"),
    ("sequence-same-row-headings", "tests/inspect_sequence_same_row_headings.py"),
    ("sequence-nested-keyword-tabs", "tests/inspect_sequence_nested_keyword_tabs.py"),
    ("er-authored-width-limits", "tests/inspect_er_authored_width_limits.py"),
    ("er-rank-width", "tests/inspect_er_rank_width.py"),
)


def source_input_paths():
    paths = previous.source_input_paths()
    # ER measurements also execute a checked-in JavaScript probe. The shared
    # independent verifier reads these release-specific patterns as well.
    for folder, patterns in EXTRA_SOURCE_PATTERNS[len(previous.EXTRA_SOURCE_PATTERNS):]:
        for pattern in patterns:
            for path in (ROOT / folder).rglob(pattern):
                paths[path.relative_to(ROOT).as_posix()] = path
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
    retained = {"previous": distributions["rc38"],
                **{role: distributions[role] for role in previous.HISTORICAL_CORES}}
    for engine in engines:
        for family, script in NEW_FOCUSED_STAGES:
            yield Stage(f"{family}-{engine}", (
                sys.executable, ROOT / script, "--browser", engine,
                "--previous-dist", distributions["previous"], "--dist", ROOT / "dist",
                "--output", output / family / engine, "--strict-environment",
            ), f"{family}/{engine}/{family}-{engine}.json", "previous")
        for stage in previous.stages(retained, output, (engine,), runtime, catalogue_directory):
            if stage.name == f"catalogue-comparison-{engine}":
                command = previous.replace_argument(stage.command, "--before-version", BASELINE_VERSION)
                command = previous.replace_argument(command, "--after-version", VERSION)
                command = previous.replace_argument(command, "--before-bundle", distributions["previous"] / "zugumi.js")
                yield Stage(stage.name, command, stage.artifact, "previous")
            else:
                role = "rc38" if stage.baseline == "previous" else stage.baseline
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
            raise ValueError("The final RC39 catalogue identity differs: " + engine)
        data = json.loads(path.read_text())
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("strictEnvironment") is not True
                or data.get("browser", {}).get("engine") != engine):
            raise ValueError("The RC39 catalogue does not identify its pinned browser build")
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    # Keep plan inspection available without importing browser producers.
    from rc40_receipts import validate_stage_receipt as validate
    return validate(stage, output, identities, baseline, version, lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact reconstructed RC39 distribution")
    parser.add_argument("--previous-catalogue-dir", type=Path, default=ROOT / CATALOGUE_PATH)
    for release in HISTORICAL_CORES:
        parser.add_argument("--" + release + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Fresh evidence directory outside the source checkout")
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; this cannot receive complete acceptance")
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Acceptance evidence must remain outside the source checkout")
    distributions = {"previous": args.previous_dist.resolve(), **{
        release: getattr(args, release + "_regression_dist").resolve() for release in HISTORICAL_CORES
    }}
    runtime, catalogue = args.runtime.resolve(), args.previous_catalogue_dir.resolve()
    # CLI option order must not turn a complete run into an incomplete receipt.
    requested_engines = set(args.browser or ENGINES)
    engines = [engine for engine in ENGINES if engine in requested_engines]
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
        scope="Six new focused families compare with accepted RC39. The inherited 66-stage coverage retains RC29 through RC38, and the catalogue compares once per browser with RC39. Browser evidence does not establish native macOS or physical printing.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
