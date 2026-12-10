"""Accept RC40 against RC39 while retaining every RC39 regression stage.

The inherited 66 stages retain their historical comparison builds. Their two
catalogue comparisons move to the latest accepted RC39 records; each browser
still renders the 360-manuscript A4/A5 catalogue once. Ten focused comparisons
per browser exercise the new behavior and the retained authored-LR limits.
Three families also preserve two exact unaccepted RC40 checkpoints; these
comparisons never replace the accepted RC39 or historical regression inputs.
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
CHECKPOINT_ROLE = "rc40-checkpoint"
CHECKPOINT_COMMIT = "4b1ca871fca5d8a34eb637a7e1d45376a435ac37"
CHECKPOINT_JS = {
    "zugumi.js": "0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df",
    "index.js": "8614b770732b981de598d5adf27f3f3aa226f677e4ce3262fe6b7f1885c7774e",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5",
}
PRE_A5_ROLE = "rc40-pre-a5"
PRE_A5_COMMIT = "65378d1f1452d66067fae2e9f27baa8ddf956345"
PRE_A5_JS = {
    "zugumi.js": "ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3",
    "index.js": "b31cea570bdf1de6d3f3b61f3ed1f0333cf33d05dd00690e58a09af5873c0cce",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5",
}
ADDITIONAL_BASELINES = {
    CHECKPOINT_ROLE: dict(version=VERSION, sourceCommit=CHECKPOINT_COMMIT, javascriptSHA256=CHECKPOINT_JS),
    PRE_A5_ROLE: dict(version=VERSION, sourceCommit=PRE_A5_COMMIT, javascriptSHA256=PRE_A5_JS),
}
CHECKPOINT_FAMILIES = {"er-plain-branch-width", "sequence-critical-activation-clearance"}
FOCUSED_BASELINES = {**{family: CHECKPOINT_ROLE for family in CHECKPOINT_FAMILIES},
                     "er-compound-branch": PRE_A5_ROLE}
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
    ("er-plain-branch-width", "tests/inspect_er_plain_branch_width.py"),
    ("sequence-critical-activation-clearance", "tests/inspect_sequence_critical_activation_clearance.py"),
    ("er-compound-branch", "tests/inspect_er_compound_branch.py"),
    ("er-staggered-branch", "tests/inspect_er_staggered_branch.py"),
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
    if role in ADDITIONAL_BASELINES:
        checkpoint = ADDITIONAL_BASELINES[role]
        return dict(role="unaccepted-checkpoint", version=checkpoint["version"],
                    sourceCommit=checkpoint["sourceCommit"], coreSHA256=checkpoint["javascriptSHA256"]["zugumi.js"])
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    raise ValueError("Unknown baseline role: " + role)


def stages(distributions, output, engines, runtime, catalogue_directory):
    retained = {"previous": distributions["rc38"],
                **{role: distributions[role] for role in previous.HISTORICAL_CORES}}
    for engine in engines:
        for family, script in NEW_FOCUSED_STAGES:
            role = FOCUSED_BASELINES.get(family, "previous")
            yield Stage(f"{family}-{engine}", (
                sys.executable, ROOT / script, "--browser", engine,
                "--previous-dist", distributions[role], "--dist", ROOT / "dist",
                "--output", output / family / engine, "--strict-environment",
            ), f"{family}/{engine}/{family}-{engine}.json", role)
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
    for role, definition in ADDITIONAL_BASELINES.items():
        checkpoint = distributions[role]
        assets = {asset.relative_to(checkpoint).as_posix(): asset for asset in checkpoint.rglob("*.js")}
        expected_files = definition["javascriptSHA256"]
        if set(assets) != set(expected_files):
            raise ValueError("The " + role + " checkpoint requires exactly its four shipping JavaScript files")
        for name, expected in expected_files.items():
            asset = assets[name]
            if digest(asset) != expected:
                raise ValueError("The pinned " + role + " checkpoint differs: " + name)
            key = "baseline-" + role + "/" + name
            paths[key], identities[key] = asset, expected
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
    parser.add_argument("--checkpoint-dist", type=Path, required=True,
                        help="Exact reconstructed unaccepted RC40 source at " + CHECKPOINT_COMMIT)
    parser.add_argument("--pre-a5-dist", type=Path, required=True,
                        help="Exact reconstructed unaccepted RC40 source before A5 improvements at " + PRE_A5_COMMIT)
    parser.add_argument("--previous-catalogue-dir", type=Path, default=ROOT / CATALOGUE_PATH)
    for release in HISTORICAL_CORES:
        parser.add_argument("--" + release + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Evidence directory outside source; fresh unless --resume is explicit")
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="Run one named stage; this cannot receive complete acceptance")
    parser.add_argument("--resume", action="store_true", help="Resume the same committed full RC40 plan after validating every completed stage")
    parser.add_argument("--max-stages", type=int, help="Pause after this many new stages; exit 75 is incomplete, not acceptance")
    args = parser.parse_args()
    if args.max_stages is not None and args.max_stages <= 0:
        parser.error("--max-stages must be a positive integer")
    if (args.resume or args.max_stages is not None) and (args.only or set(args.browser or ENGINES) != set(ENGINES)):
        parser.error("--resume and --max-stages require the full two-browser plan without --only")
    from frozen_acceptance_resume import plain_path
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Acceptance evidence must remain outside the source checkout")
    plain_path(args.output)
    distributions = {"previous": args.previous_dist.resolve(), **{
        release: getattr(args, release + "_regression_dist").resolve() for release in HISTORICAL_CORES
    }}
    distributions[CHECKPOINT_ROLE] = args.checkpoint_dist.resolve()
    distributions[PRE_A5_ROLE] = args.pre_a5_dist.resolve()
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
        resumable=not args.only and set(engines) == set(ENGINES), resume=args.resume, max_stages=args.max_stages,
        plan_context={"source": str(ROOT), "output": str(output), "python": sys.executable,
                      "runtime": str(runtime), "catalogue": str(catalogue),
                      "distributions": {role: str(path) for role, path in distributions.items()}},
        scope="Seven focused families compare with accepted RC39; three incremental families additionally preserve two exact unaccepted RC40 checkpoints. All 66 inherited stages retain RC29 through RC38, and the catalogue compares once per browser with RC39. Browser evidence does not establish native macOS or physical printing.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
