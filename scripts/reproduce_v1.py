"""Run the two paper fixes, offline recipients and retained controls for Zugumi 1.0."""

import argparse
from dataclasses import replace
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import block_connector_receipts as block
import gantt_milestones_receipts as gantt
import offline_recipient_receipts as recipient
import requirement_fields_receipts as requirement
import reproduce_rc42 as inherited
from frozen_acceptance import run_frozen_acceptance
from frozen_acceptance_resume import plain_path
from reproduce_rc28 import ROOT, acceptance_inputs, digest
from reproduce_rc39 import replace_argument

VERSION = "1.0.0"
BASELINE_VERSION = inherited.VERSION
CATALOGUE_PATH = "evidence/rc42/acceptance-2"
ACCEPTANCE_PATH = CATALOGUE_PATH + "/acceptance.json"
ACCEPTANCE_SHA256 = "24830d544c5de5b24045568b19540858bbe4b6e279e6ef2f09215f458ca597e6"
PREVIOUS_JS = {
    "zugumi.js": "1f4527004c554b4a824a8e6da765123522daea6ac8aa4c19688794d35da436fb",
    "index.js": "473ecae65206593b735b625a50efc50ddb4e3afca3a80b042d1a62e5d8b87bd4",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "a9fb5a823863213f9f15f2f4ddcd523e1fe365f02036344cf415fe081dfed755",
}
BASELINE_CORE = PREVIOUS_JS["zugumi.js"]
CATALOGUE_SHA256 = {
    "chromium": "e76ee4780a45e44ad855c535ec4ecba34408cfdfef8b29288a541da43d331825",
    "webkit": "934830b2026beee8381c42c37690518130396e81abfdbebae311e50286b491bf",
}
ENGINES = inherited.ENGINES
HISTORICAL_CORES = {**inherited.HISTORICAL_CORES, "rc41": inherited.BASELINE_CORE}
ADDITIONAL_BASELINES = inherited.ADDITIONAL_BASELINES
ADDITIONAL_CATALOGUE_SHA256 = {**inherited.ADDITIONAL_CATALOGUE_SHA256,
                               **{"rc41Catalogue-" + e: h for e, h in inherited.CATALOGUE_SHA256.items()}}
SOURCE_ROOT_FILES = (*inherited.SOURCE_ROOT_FILES, ACCEPTANCE_PATH)
EXTRA_SOURCE_PATTERNS = inherited.EXTRA_SOURCE_PATTERNS
REQUIRED_FAMILIES = ("gantt-milestones", "requirement-fields", "offline-recipient")
FAMILY_GATES = {"gantt-milestones": (gantt.build_stage, gantt.read_stage),
                "requirement-fields": (requirement.build_stage, requirement.read_stage),
                "offline-recipient": (recipient.build_stage, recipient.read_stage)}


def predecessor(root):
    content = plain_path(root / ACCEPTANCE_PATH, exists=True).read_bytes()
    if sha256(content).hexdigest() != ACCEPTANCE_SHA256:
        raise ValueError("Accepted RC42 terminal receipt differs")
    return json.loads(content)


def require_pins():
    record = predecessor(ROOT)
    shipping = {key.removeprefix("dist/"): value for key, value in record["inputSHA256"].items()
                if key.startswith("dist/")}
    steps = {step["name"]: step for step in record["steps"]}
    catalogue = {engine: steps["catalogue-" + engine]["filesSHA256"][f"development-{engine}.json"]
                 for engine in ENGINES}
    if (shipping != PREVIOUS_JS or BASELINE_CORE != record["coreSHA256"] or BASELINE_VERSION != record["version"]
            or catalogue != CATALOGUE_SHA256):
        raise ValueError("Stable release pins differ from the accepted RC42 receipt")


def require_families():
    if (tuple(FAMILY_GATES) != REQUIRED_FAMILIES or len(REQUIRED_FAMILIES) != 3
            or any(len(pair) != 2 or not all(map(callable, pair)) for pair in FAMILY_GATES.values())):
        raise ValueError("All three stable family producers and readers must be registered")


def source_input_paths():
    return {**inherited.source_input_paths(), ACCEPTANCE_PATH: plain_path(ROOT / ACCEPTANCE_PATH, exists=True)}


def stage_baseline(role, current_core):
    if role == "previous":
        return dict(role="previous-release", version=BASELINE_VERSION, coreSHA256=BASELINE_CORE)
    if role == "current":
        return dict(role="current-build", version=VERSION, coreSHA256=current_core)
    if role == "rc41":
        return {**inherited.stage_baseline("previous", current_core), "role": "historical-regression"}
    return inherited.stage_baseline(role, current_core)


def retained_controls(distributions):
    return {**distributions, "previous": distributions["rc41"]}


def stages(distributions, output, engines, runtime, catalogue_directory, host_runtime):
    require_pins()
    require_families()
    controls = retained_controls(distributions)
    for engine in engines:
        if engine not in ENGINES:
            raise ValueError("Unknown acceptance engine")
        for family in REQUIRED_FAMILIES:
            build, _ = FAMILY_GATES[family]
            archives = (runtime, host_runtime) if family == "offline-recipient" else ()
            stage = build(distributions, output, engine, *archives)
            role = "current" if archives else "previous"
            if stage.name != f"{family}-{engine}" or stage.baseline != role:
                raise ValueError("Stable family gate has the wrong comparison role or engine")
            yield stage

        anchor = None
        for stage in inherited.stages(controls, output, (engine,), runtime, ROOT / inherited.CATALOGUE_PATH):
            if stage.name == "block-connector-clearance-" + engine:
                stage = block.build_stage(controls, output, engine, candidate_version=VERSION)
            if stage.baseline == "previous":
                stage = replace(stage, baseline="rc41")
            if "--after-version" in stage.command:
                stage = replace(stage, command=replace_argument(stage.command, "--after-version", VERSION))
            if stage.name == "catalogue-comparison-" + engine:
                anchor = stage
            yield stage
        if anchor is None:
            raise ValueError("Missing inherited catalogue comparison")
        artifact = "rc42-catalogue-comparison-" + engine + ".json"
        command = anchor.command
        for option, value in (("--before", catalogue_directory / f"development-{engine}.json"),
                              ("--before-version", BASELINE_VERSION),
                              ("--before-bundle", distributions["previous"] / "zugumi.js"),
                              ("--output", output / artifact)):
            command = replace_argument(command, option, value)
        yield replace(anchor, name=artifact[:-5], artifact=artifact, command=command, baseline="previous")


def bind_baselines(distributions, engines, catalogue_directory, paths, identities):
    prior_paths, prior_ids = {}, {}
    inherited.bind_baselines(retained_controls(distributions), engines, ROOT / inherited.CATALOGUE_PATH,
                             prior_paths, prior_ids)
    catalogue_keys = {prefix + engine for prefix in ("catalogueBaseline-", "rc39Catalogue-", "rc40Catalogue-")
                      for engine in engines}
    expected = {key: value for key, value in predecessor(ROOT)["inputSHA256"].items()
                if key.startswith("baseline-") or key in catalogue_keys}
    if prior_ids != expected or set(prior_paths) != set(expected):
        raise ValueError("The inherited shipping or catalogue inputs differ from the RC42 terminal")
    for key, path in prior_paths.items():
        name = key
        if key.startswith("baseline-previous/"):
            name = "baseline-rc41/" + key.removeprefix("baseline-previous/")
        elif key.startswith("catalogueBaseline-"):
            name = "rc41Catalogue-" + key.removeprefix("catalogueBaseline-")
        paths[name], identities[name] = path, prior_ids[key]

    directory = plain_path(distributions["previous"], exists=True, directory=True)
    assets = {p.relative_to(directory).as_posix(): plain_path(p, exists=True) for p in directory.rglob("*.js")}
    if {name: digest(p) for name, p in assets.items()} != PREVIOUS_JS:
        raise ValueError("The four accepted RC42 shipping files must match")
    for name, path in assets.items():
        key = "baseline-previous/" + name
        paths[key], identities[key] = path, PREVIOUS_JS[name]
    for engine in engines:
        path = plain_path(catalogue_directory / f"development-{engine}.json", exists=True)
        content = path.read_bytes()
        if sha256(content).hexdigest() != CATALOGUE_SHA256[engine]:
            raise ValueError("Accepted RC42 catalogue differs: " + engine)
        data = json.loads(content)
        if (data.get("version") != BASELINE_VERSION or data.get("coreSHA256") != BASELINE_CORE
                or data.get("browser", {}).get("engine") != engine or data.get("strictEnvironment") is not True):
            raise ValueError("Accepted RC42 catalogue identity differs: " + engine)
        key = "catalogueBaseline-" + engine
        paths[key], identities[key] = path, CATALOGUE_SHA256[engine]


def check_runtime_mode(path, mode, identities):
    scripts = {"dist/" + asset: identities["dist/" + asset] for asset in PREVIOUS_JS if asset != "index.js"}
    provider = identities["hostMermaid"]
    if mode == "bundled":
        scripts["dist/mermaid-12.2.0.min.js"] = provider
    elif mode != "provided-by-host":
        raise ValueError("Unknown runtime delivery mode")
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or {n for n in names if n.startswith("dist/")} != set(scripts):
            raise ValueError("Runtime script inventory differs: " + mode)
        metadata = json.loads(archive.read("runtime.json"))
        if (metadata.get("version") != VERSION or metadata.get("scripts") != scripts
                or metadata.get("mermaid") != dict(version="12.2.0", delivery=mode, sha256=provider)):
            raise ValueError("Runtime version, mode or provider differs: " + mode)
        for name, expected in scripts.items():
            with archive.open(name) as stream:
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("Runtime script differs: " + name)


def prepare_inputs(distributions, engines, catalogue, runtime, host_runtime):
    if json.loads((ROOT / "package.json").read_text())["version"] != VERSION:
        raise ValueError("The stable runner requires package version " + VERSION)
    paths, ids = acceptance_inputs(runtime, VERSION)
    if ids["hostMermaid"] != predecessor(ROOT)["inputSHA256"]["hostMermaid"]:
        raise ValueError("The pinned Mermaid provider differs")
    paths["hostRuntimeArchive"], ids["hostRuntimeArchive"] = host_runtime, digest(host_runtime)
    check_runtime_mode(runtime, "bundled", ids)
    check_runtime_mode(host_runtime, "provided-by-host", ids)
    if digest(host_runtime) != ids["hostRuntimeArchive"] or digest(runtime) != ids["runtimeArchive"]:
        raise ValueError("Runtime archive changed during admission")
    bind_baselines(distributions, engines, catalogue, paths, ids)
    return paths, ids


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    from v1_receipts import validate_stage_receipt as validate
    return validate(stage, output, identities, baseline, version, lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True, help="Exact accepted RC42 distribution")
    parser.add_argument("--checkpoint-dist", type=Path, required=True, help="Inherited RC40 checkpoint 4b1ca87")
    parser.add_argument("--pre-a5-dist", type=Path, required=True, help="Inherited RC40 checkpoint 65378d1")
    parser.add_argument("--frozen-rc40-dist", type=Path, required=True, help="Frozen RC40 source " + inherited.inherited.FROZEN_COMMIT)
    parser.add_argument("--previous-catalogue-dir", type=Path, help="Override the pinned RC42 catalogue directory")
    for role in HISTORICAL_CORES:
        parser.add_argument("--" + role + "-regression-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--host-runtime", type=Path, required=True)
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
    for path in (args.previous_dist, args.checkpoint_dist, args.pre_a5_dist, args.frozen_rc40_dist,
                 *(getattr(args, role + "_regression_dist") for role in HISTORICAL_CORES)):
        plain_path(path)
    distributions = {"previous": args.previous_dist.resolve(),
        inherited.CHECKPOINT_ROLE: args.checkpoint_dist.resolve(),
        inherited.PRE_A5_ROLE: args.pre_a5_dist.resolve(), inherited.inherited.FROZEN_ROLE: args.frozen_rc40_dist.resolve(),
        **{role: getattr(args, role + "_regression_dist").resolve() for role in HISTORICAL_CORES}}
    runtime, host_runtime = plain_path(args.runtime).resolve(), plain_path(args.host_runtime).resolve()
    catalogue = plain_path(args.previous_catalogue_dir or ROOT / CATALOGUE_PATH).resolve()
    engines = [engine for engine in ENGINES if engine in set(args.browser or ENGINES)]
    required = list(stages(distributions, output, ENGINES, runtime, catalogue, host_runtime))
    selected = [stage for stage in stages(distributions, output, engines, runtime, catalogue, host_runtime)
                if not args.only or stage.name == args.only]
    if args.only and not selected:
        parser.error("Unknown stage: " + args.only)

    def prepare():
        return prepare_inputs(distributions, engines, catalogue, runtime, host_runtime)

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
                      "runtime": str(runtime), "hostRuntime": str(host_runtime), "catalogue": str(catalogue),
                      "distributions": {role: str(path) for role, path in distributions.items()}},
        scope="Both browsers cover the paper fixes, two offline recipients and 1,440 current catalogue conditions. Catalogue comparisons retain RC39, frozen RC40, RC41 and RC42.")


if __name__ == "__main__":
    raise SystemExit(main())
