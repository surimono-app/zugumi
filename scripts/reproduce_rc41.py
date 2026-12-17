"""Accept RC41 with all 86 inherited stages and a separate RC40 checkpoint.

RC39 remains the accepted baseline. The frozen RC40 implementation is an
unaccepted checkpoint with recovered full-run evidence. Two new focused
stages compare against that checkpoint; two additional catalogue comparisons
reuse the same 1,440 current drawings, without rendering the catalogue twice.
"""

import argparse
import json
from pathlib import Path
import sys

from frozen_acceptance import run_frozen_acceptance
import reproduce_rc40 as previous
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc34 import Stage
from reproduce_rc39 import replace_argument
from timeline_portable_receipts import PORTABLE_FLAG

VERSION = "0.1.0-rc.41"
BASELINE_VERSION = previous.BASELINE_VERSION
BASELINE_CORE = previous.BASELINE_CORE
HISTORICAL_CORES = previous.HISTORICAL_CORES
ENGINES = previous.ENGINES
SOURCE_ROOT_FILES = previous.SOURCE_ROOT_FILES
EXTRA_SOURCE_PATTERNS = previous.EXTRA_SOURCE_PATTERNS
CATALOGUE_PATH = previous.CATALOGUE_PATH
CATALOGUE_SHA256 = previous.CATALOGUE_SHA256
FROZEN_ROLE = "rc40-frozen"
FROZEN_COMMIT = "5217d5c3ca6ae482d3d95a35e493c04549756190"
FROZEN_JS = {
    "zugumi.js": "a154852bfff740a615efaf53291e77acec2057dfd9d250204b81d63b5f16ef3d",
    "index.js": "3cc30daa268edc55043286c8af869dfa9ad7be02f092ae1144b18275e374595c",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5",
}
ADDITIONAL_BASELINES = {**previous.ADDITIONAL_BASELINES,
    FROZEN_ROLE: dict(version=previous.VERSION, sourceCommit=FROZEN_COMMIT, javascriptSHA256=FROZEN_JS)}
FROZEN_CATALOGUE_PATH = "evidence/rc40/acceptance-2"
FROZEN_CATALOGUE_SHA256 = {
    "chromium": "c084b0917ebee5a22cdd3107dc964d1d73bbd5f696a2941d592dc433f1ea98f9",
    "webkit": "ad9f6a559ec4c05571e392821c0e9f20127b4177449c92e5b11790af587ee3ef",
}
ADDITIONAL_CATALOGUE_SHA256 = {"rc40Catalogue-" + engine: checksum
                              for engine, checksum in FROZEN_CATALOGUE_SHA256.items()}
source_input_paths = previous.source_input_paths


def stage_baseline(role, current_core):
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    if role == FROZEN_ROLE:
        return dict(role="unaccepted-checkpoint", version=previous.VERSION,
                    sourceCommit=FROZEN_COMMIT, coreSHA256=FROZEN_JS["zugumi.js"])
    return previous.stage_baseline(role, current_core)


def stages(distributions, output, engines, runtime, catalogue_directory):
    for engine in engines:
        yield Stage(f"er-staggered-continuation-{engine}", (
            sys.executable, ROOT / "tests/inspect_er_staggered_continuation.py", "--browser", engine,
            "--previous-dist", distributions[FROZEN_ROLE], "--dist", ROOT / "dist",
            "--output", output / "er-staggered-continuation" / engine,
        ), f"er-staggered-continuation/{engine}/er-staggered-continuation-{engine}.json", FROZEN_ROLE)
        for stage in previous.stages(distributions, output, (engine,), runtime, catalogue_directory):
            if stage.name == f"catalogue-comparison-{engine}":
                command = replace_argument(stage.command, "--after-version", VERSION)
                yield Stage(stage.name, command, stage.artifact, stage.baseline)
                checkpoint = replace_argument(command, "--before",
                    ROOT / FROZEN_CATALOGUE_PATH / f"development-{engine}.json")
                checkpoint = replace_argument(checkpoint, "--before-version", previous.VERSION)
                checkpoint = replace_argument(checkpoint, "--before-bundle",
                    distributions[FROZEN_ROLE] / "zugumi.js")
                checkpoint = replace_argument(checkpoint, "--output",
                    output / f"rc40-catalogue-comparison-{engine}.json")
                yield Stage(f"rc40-catalogue-comparison-{engine}", checkpoint,
                            f"rc40-catalogue-comparison-{engine}.json", FROZEN_ROLE)
            elif stage.name == f"timeline-title-clearance-{engine}":
                yield Stage(stage.name, (*stage.command, PORTABLE_FLAG), stage.artifact, stage.baseline)
            else:
                yield stage


def bind_baselines(distributions, engines, catalogue_directory, paths, identities):
    previous.bind_baselines(distributions, engines, catalogue_directory, paths, identities)
    directory = distributions[FROZEN_ROLE]
    observed = {path.relative_to(directory).as_posix(): path for path in directory.rglob("*.js")}
    if set(observed) != set(FROZEN_JS):
        raise ValueError("The frozen RC40 distribution requires exactly its four shipping files")
    for name, checksum in FROZEN_JS.items():
        path = observed[name]
        if digest(path) != checksum:
            raise ValueError("The frozen RC40 distribution differs: " + name)
        key = "baseline-" + FROZEN_ROLE + "/" + name
        paths[key], identities[key] = path, checksum
    for engine in engines:
        path = ROOT / FROZEN_CATALOGUE_PATH / f"development-{engine}.json"
        if digest(path) != FROZEN_CATALOGUE_SHA256[engine]:
            raise ValueError("The recovered RC40 catalogue differs: " + engine)
        row = json.loads(path.read_text())
        if (row.get("version") != previous.VERSION or row.get("coreSHA256") != FROZEN_JS["zugumi.js"]
                or row.get("strictEnvironment") is not True or row.get("browser", {}).get("engine") != engine):
            raise ValueError("The recovered RC40 catalogue identity is incomplete: " + engine)
        key = "rc40Catalogue-" + engine
        paths[key], identities[key] = path, FROZEN_CATALOGUE_SHA256[engine]


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    from rc41_receipts import validate_stage_receipt as validate
    return validate(stage, output, identities, baseline, version, lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact accepted RC39 distribution")
    parser.add_argument("--checkpoint-dist", type=Path, required=True, help="Inherited RC40 checkpoint 4b1ca87")
    parser.add_argument("--pre-a5-dist", type=Path, required=True, help="Inherited RC40 checkpoint 65378d1")
    parser.add_argument("--frozen-rc40-dist", type=Path, required=True, help="Frozen RC40 source " + FROZEN_COMMIT)
    parser.add_argument("--previous-catalogue-dir", type=Path, default=ROOT / CATALOGUE_PATH)
    for role in HISTORICAL_CORES:
        parser.add_argument("--" + role + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", choices=ENGINES, action="append")
    parser.add_argument("--only", help="A named subset cannot receive complete acceptance")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-stages", type=int)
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
    distributions = {"previous": args.previous_dist.resolve(),
        previous.CHECKPOINT_ROLE: args.checkpoint_dist.resolve(),
        previous.PRE_A5_ROLE: args.pre_a5_dist.resolve(), FROZEN_ROLE: args.frozen_rc40_dist.resolve(),
        **{role: getattr(args, role + "_regression_dist").resolve() for role in HISTORICAL_CORES}}
    runtime, catalogue = args.runtime.resolve(), args.previous_catalogue_dir.resolve()
    engines = [engine for engine in ENGINES if engine in set(args.browser or ENGINES)]
    required = list(stages(distributions, output, ENGINES, runtime, catalogue))
    selected = [stage for stage in stages(distributions, output, engines, runtime, catalogue)
                if not args.only or stage.name == args.only]
    if args.only and not selected:
        parser.error("Unknown stage: " + args.only)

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
        validate_receipt=validate, resumable=not args.only and set(engines) == set(ENGINES),
        resume=args.resume, max_stages=args.max_stages,
        plan_context={"source": str(ROOT), "output": str(output), "python": sys.executable,
                      "runtime": str(runtime), "catalogue": str(catalogue),
                      "distributions": {role: str(path) for role, path in distributions.items()}},
        scope="All 86 RC40 stages retain the accepted RC39 and inherited historical comparisons. Two continuation stages and two extra comparisons preserve the unaccepted frozen RC40 checkpoint. The same 1,440 catalogue drawings feed both comparisons. Native macOS and physical printing remain separate checks.")


if __name__ == "__main__":
    raise SystemExit(main())
