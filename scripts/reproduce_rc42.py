"""Run the inherited browser checks and each required RC42 diagram-family gate."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

import block_connector_receipts as block
import reproduce_rc41 as inherited
from frozen_acceptance import run_frozen_acceptance
from frozen_acceptance_resume import checksum, plain_path, safe_relative
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc39 import replace_argument
from reproduce_rc40 import CHECKPOINT_ROLE, PRE_A5_ROLE

VERSION = "0.1.0-rc.42"
BASELINE_VERSION = inherited.VERSION
# These pins identify the independently verified RC41 archive and public catalogues.
PREVIOUS_JS = {
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "index.js": "96ba9b87e702c5bdad5556e06681a75734f468892987ffdd4e21353ba69ee40d",
    "surimono-bridge.js": "b9f8bc94ff26eac7924c45b1188f2ed4d7abe6c39321c5da7fc69cc026a9ecca",
    "zugumi.js": "06d91b3c83ec520b7f83be7b7005380bf525257a6ee728ca48a1a71f8237825e"
}
BASELINE_CORE = PREVIOUS_JS.get("zugumi.js")
CATALOGUE_PATH = "evidence/rc41/acceptance-2"
CATALOGUE_SHA256 = {
    "chromium": "a10ebabf23833f53f05dd2368d3654da074c5588d420653a9c83111839cbb505",
    "webkit": "1040dbe49b626679c34f74bdce1f17e28097a06763055d547916f774aec0d44c"
}
ENGINES = inherited.ENGINES
HISTORICAL_CORES = {"rc39": inherited.BASELINE_CORE, **inherited.HISTORICAL_CORES}
ADDITIONAL_BASELINES = inherited.ADDITIONAL_BASELINES
ADDITIONAL_CATALOGUE_SHA256 = {
    **inherited.ADDITIONAL_CATALOGUE_SHA256,
    **{"rc39Catalogue-" + engine: value for engine, value in inherited.CATALOGUE_SHA256.items()},
}
REQUIRED_AUXILIARY_INPUTS = (
    "tests/consumer-surface/consumer.mts", "tests/consumer-surface/runtime.mjs",
    "tests/consumer-surface/predecessor.json", "integration/macos/Proof.swift",
    "integration/macos/upstream/RenderedDiagram.swift", "integration/macos/PDFMetrics.c",
    "integration/macos/PDFMetrics.h", "integration/macos/proof.js",
    "evidence/rc41/supplement/inventory.json", "evidence/rc41/supplement/sdk/prepared.json",
)
SOURCE_ROOT_FILES = (*inherited.SOURCE_ROOT_FILES, *REQUIRED_AUXILIARY_INPUTS)
EXTRA_SOURCE_PATTERNS = inherited.EXTRA_SOURCE_PATTERNS


def required_anchors(root):
    anchors = {}
    for name in REQUIRED_AUXILIARY_INPUTS:
        path = root / name
        if not path.is_file() or path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
            raise ValueError("Missing required direct release input: " + name)
        anchors[name] = path
    return anchors


def source_input_paths():
    return {**inherited.source_input_paths(), **required_anchors(ROOT)}


# Register each reviewed (stage builder, independent saved-output reader) here.
# Builders import Stage from reproduce_rc34 to avoid importing this runner recursively.
REQUIRED_FAMILIES = ("block-connector-clearance",)
FAMILY_GATES = {block.FAMILY: (block.build_stage, block.read_stage)}


def require_pins():
    if (set(PREVIOUS_JS) != set(inherited.FROZEN_JS) or not all(map(checksum, PREVIOUS_JS.values()))
            or BASELINE_CORE != PREVIOUS_JS.get("zugumi.js")
            or set(CATALOGUE_SHA256) != set(ENGINES) or not all(map(checksum, CATALOGUE_SHA256.values()))
            or not CATALOGUE_PATH):
        raise ValueError("Accepted RC41 shipping and catalogue pins are incomplete")
    safe_relative(CATALOGUE_PATH)


def require_families():
    if (not REQUIRED_FAMILIES or len(set(REQUIRED_FAMILIES)) != len(REQUIRED_FAMILIES)
            or set(FAMILY_GATES) != set(REQUIRED_FAMILIES)
            or any(len(pair) != 2 or not all(map(callable, pair)) for pair in FAMILY_GATES.values())):
        raise ValueError("The required RC42 family producers and readers must be registered")


def stage_baseline(role, current_core):
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    if role == "previous":
        require_pins()
        return dict(role="previous-release", version=BASELINE_VERSION, coreSHA256=BASELINE_CORE)
    if role == "rc39":
        return dict(role="historical-regression", version=inherited.BASELINE_VERSION, coreSHA256=inherited.BASELINE_CORE)
    return inherited.stage_baseline(role, current_core)


def retained_controls(distributions):
    return {**distributions, "previous": distributions["rc39"]}


def common_stages(distributions, output, engine, runtime, catalogue_directory):
    """Keep the 45 legacy commands and add a comparison of their saved catalogue."""
    controls = retained_controls(distributions)
    stages = inherited.stages(controls, output, (engine,), runtime, ROOT / inherited.CATALOGUE_PATH)
    for stage in stages:
        if stage.baseline == "previous":
            stage = replace(stage, baseline="rc39")
        if stage.name in ("catalogue-comparison-" + engine, "rc40-catalogue-comparison-" + engine):
            stage = replace(stage, command=replace_argument(stage.command, "--after-version", VERSION))
        yield stage
        if stage.name == "catalogue-comparison-" + engine:
            artifact = "rc41-catalogue-comparison-" + engine + ".json"
            command = stage.command
            for option, value in (("--before", catalogue_directory / f"development-{engine}.json"),
                                  ("--before-version", BASELINE_VERSION),
                                  ("--before-bundle", distributions["previous"] / "zugumi.js"),
                                  ("--output", output / artifact)):
                command = replace_argument(command, option, value)
            yield replace(stage, name=artifact[:-5], artifact=artifact, command=command, baseline="previous")


def stages(distributions, output, engines, runtime, catalogue_directory):
    require_pins()
    require_families()
    for engine in engines:
        for family in REQUIRED_FAMILIES:
            build, _read = FAMILY_GATES[family]
            stage = build(distributions, output, engine)
            if stage.name != family + "-" + engine or stage.baseline != "previous":
                raise ValueError("The diagram-family gate must identify its engine and accepted RC41 reference")
            yield stage
        yield from common_stages(distributions, output, engine, runtime, catalogue_directory)


def bind_baselines(distributions, engines, catalogue_directory, paths, identities):
    require_pins()
    inherited_paths, inherited_ids = {}, {}
    inherited.bind_baselines(retained_controls(distributions), engines, ROOT / inherited.CATALOGUE_PATH,
                             inherited_paths, inherited_ids)
    for name, path in inherited_paths.items():
        key = name.replace("baseline-previous/", "baseline-rc39/", 1) if name.startswith("baseline-previous/") else name
        if key.startswith("catalogueBaseline-"):
            key = "rc39Catalogue-" + key.removeprefix("catalogueBaseline-")
        paths[key], identities[key] = path, inherited_ids[name]

    directory = plain_path(distributions["previous"], exists=True, directory=True)
    observed = {asset.relative_to(directory).as_posix(): plain_path(asset, exists=True)
                for asset in directory.rglob("*.js")}
    if set(observed) != set(PREVIOUS_JS):
        raise ValueError("Expected exactly four accepted RC41 shipping files")
    for name, path in observed.items():
        if digest(path) != PREVIOUS_JS[name]:
            raise ValueError("Accepted RC41 distribution differs: " + name)
        key = "baseline-previous/" + name
        paths[key], identities[key] = path, PREVIOUS_JS[name]
    for engine in engines:
        path = plain_path(catalogue_directory / f"development-{engine}.json", exists=True)
        if digest(path) != CATALOGUE_SHA256[engine]:
            raise ValueError("Accepted RC41 catalogue differs: " + engine)
        data = json.loads(path.read_bytes())
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("browser", {}).get("engine") != engine or data.get("strictEnvironment") is not True):
            raise ValueError("Accepted RC41 catalogue identity differs: " + engine)
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    from rc42_receipts import validate_stage_receipt as validate
    return validate(stage, output, identities, baseline, version, lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact accepted RC41 distribution")
    parser.add_argument("--checkpoint-dist", type=Path, required=True, help="Inherited RC40 checkpoint 4b1ca87")
    parser.add_argument("--pre-a5-dist", type=Path, required=True, help="Inherited RC40 checkpoint 65378d1")
    parser.add_argument("--frozen-rc40-dist", type=Path, required=True, help="Frozen RC40 source " + inherited.FROZEN_COMMIT)
    parser.add_argument("--previous-catalogue-dir", type=Path, help="Override the pinned RC41 catalogue directory")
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
    require_pins()
    require_families()
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Acceptance evidence must remain outside the source checkout")
    plain_path(args.output)
    distributions = {"previous": args.previous_dist.resolve(),
        CHECKPOINT_ROLE: args.checkpoint_dist.resolve(),
        PRE_A5_ROLE: args.pre_a5_dist.resolve(), inherited.FROZEN_ROLE: args.frozen_rc40_dist.resolve(),
        **{role: getattr(args, role + "_regression_dist").resolve() for role in HISTORICAL_CORES}}
    runtime, catalogue = args.runtime.resolve(), (args.previous_catalogue_dir or ROOT / CATALOGUE_PATH).resolve()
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
        scope="The two browsers render 1,440 current catalogue conditions. RC39, frozen RC40 and accepted RC41 are compared independently. Every registered family has a separate gate in both engines.")


if __name__ == "__main__":
    raise SystemExit(main())
