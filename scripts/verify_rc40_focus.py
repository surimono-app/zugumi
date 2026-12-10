"""Independently verify the complete 36-stage RC40 implementation focus.

This reader never runs browsers and never grants complete release acceptance.
It requires one successful frozen focus, all 86 maintained plan entries, the
exact ordered 36-stage selection, current committed source, audited build and
runtime bytes, all historical comparison inputs, and every saved result file.
The summary must be written outside both the evidence and source directories.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import subprocess
import sys


FAMILIES = (
    "er-comment-density", "er-comment-branch", "sequence-same-row-headings",
    "sequence-nested-keyword-tabs", "er-authored-width-limits",
    "sequence-scaled-clearance", "er-horizontal-clearance",
    "sequence-keyword-tab-clearance", "sequence-self-label-variants",
    "er-identifier-clearance", "er-unbroken-padding",
    "er-rank-width", "er-four-table-fit", "er-plain-branch-width", "er-branch-fit",
    "sequence-critical-activation-clearance",
    "er-compound-branch", "er-staggered-branch",
)
FOCUS_RUNNER = "scripts/run_rc40_focus.py"
JS_FILES = {"zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"}
IMMUTABLE_MANIFEST_SHA256 = "773a41b0698da8f0794b973649425c33f279ffbb2e9b2a2faa9214e3d1def456"
RC39_JS = {
    "zugumi.js": "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2",
    "index.js": "f0aac092d311941db3ac13d764595e7d9c1bde19bcee1a7b0297760811a353bd",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "8bc0e00fb962a86ead0dafeae7a45430f6b1428a4959845a68efe1539a30db29",
}
FAILURE_FIELDS = ("failures", "pageErrors", "externalRequests", "networkRequests",
                  "validationErrors", "regressions", "unhandledRejections")
CONTROL_COLLECTIONS = {family: {"directControls"} for family in FAMILIES}
CONTROL_COLLECTIONS["er-authored-width-limits"] = set()
CONTROL_COLLECTIONS["sequence-nested-keyword-tabs"] = {"directControls", "jointDirectControls"}
CONTROL_COLLECTIONS["er-comment-branch"] = {
    "directControls", "fanoutDirectControls", "mixedRowDirectControls", "mixedTableDirectControls",
}
CONTROL_COLLECTIONS["sequence-same-row-headings"] = {
    "directControls", "tabDirectControls", "ordinaryTabDirectControls",
}
CONTROL_COLLECTIONS["sequence-critical-activation-clearance"] = {"directControls", "directControlsCompact"}
CONTROL_COLLECTIONS["er-compound-branch"] = {"directControls", "flowControls"}
for family in ("er-plain-branch-width", "er-rank-width"):
    CONTROL_COLLECTIONS[family] = {"directControls", "widthBudgetControls"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stable_hash(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def control_counts(family, data):
    """Count exactly the collections checked by that family's receipt reader."""
    require(family in CONTROL_COLLECTIONS, "Unknown focused family when counting controls")
    observed = {key for key in data if key.lower().endswith("controls") or key.lower().startswith("directcontrols")}
    require(observed == CONTROL_COLLECTIONS[family], "Focused control collections are missing or unvalidated: " + family)
    counts = {}
    for key in sorted(observed):
        value = data[key]
        require(isinstance(value, (list, dict)), "Focused control inventory is malformed: " + family + "/" + key)
        counts[key] = len(value)
    return counts


def producer_identity(receipt, identities):
    """The recorded producer must also be the maintained frozen producer."""
    require(all(isinstance(identities.get(name), str)
                and re.fullmatch(r"[0-9a-f]{64}", identities[name])
                for name in (FOCUS_RUNNER, "focusRunner", "scripts/frozen_acceptance.py")),
            "Focused maintained producer or executor identity is missing or malformed")
    require(identities["focusRunner"] == identities[FOCUS_RUNNER],
            "Focused runner differs from the maintained frozen producer")
    require(receipt.get("runnerSHA256") == identities.get("focusRunner")
            and receipt.get("executorSHA256") == identities.get("scripts/frozen_acceptance.py"),
            "Focused producer or frozen executor identity differs")


def git(source, *arguments):
    return subprocess.check_output(["git", "-C", str(source), *arguments])


def committed_source(source, sources, expected_commit):
    """Do not equate a dirty or untracked source tree with its recorded HEAD."""
    head = git(source, "rev-parse", "HEAD").decode().strip()
    require(isinstance(expected_commit, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected_commit)
            and head == expected_commit, "Focused source commit differs from the current Git HEAD")
    result = subprocess.run(["git", "-C", str(source), "diff", "--quiet", "HEAD", "--"])
    require(result.returncode == 0, "The selected source has tracked changes or its Git state could not be read")
    tree = {}
    for record in git(source, "ls-tree", "-rz", "--full-tree", head).split(b"\0"):
        if not record:
            continue
        metadata, name = record.split(b"\t", 1)
        mode, kind, identity = metadata.decode().split()
        tree[name.decode()] = (mode, kind, identity)
    algorithm = git(source, "rev-parse", "--show-object-format").decode().strip()
    require(algorithm in ("sha1", "sha256"), "The selected Git object format is unsupported")
    hash_blob = sha1 if algorithm == "sha1" else sha256
    for name, path in sources.items():
        require(name in tree and tree[name][0] in ("100644", "100755") and tree[name][1] == "blob",
                "A frozen source input is not a committed regular file: " + name)
        content = path.read_bytes()
        identity = hash_blob(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        require(identity == tree[name][2], "A frozen source input differs from its commit: " + name)
    return head


def verify(args):
    # These helpers reject symbolic links, unsafe relative paths and special
    # files. Load only the selected source's readers, never the focus producer.
    source = args.source.absolute()
    require(not source.is_symlink() and not any(parent.is_symlink() for parent in source.parents),
            "The selected source path contains a symbolic link")
    sys.path.insert(0, str(source / "scripts"))
    import reproduce_rc40 as release
    from frozen_acceptance import require_assertions_enabled
    from package_oss_handoff import safe_name
    from reproduce_rc28 import acceptance_inputs, digest, input_hashes
    from verify_frozen_acceptance import inventory, local_inputs, regular_directory, regular_file, source_inputs

    require_assertions_enabled()
    source = regular_directory(source)
    evidence = regular_directory(args.evidence)
    assets = regular_directory(args.assets)
    reference = regular_directory(args.reference)
    checkpoint = regular_directory(args.checkpoint)
    pre_a5 = regular_directory(args.pre_a5)
    runtime = regular_file(args.runtime)
    focus_runner = regular_file(args.focus_runner)
    require(release.ROOT == source and release.VERSION == "0.1.0-rc.40"
            and release.BASELINE_VERSION == "0.1.0-rc.39", "The release reader belongs to another checkout or version")
    require(evidence != source and source not in evidence.parents, "Focused evidence is inside the source checkout")
    receipt_path = regular_file(evidence / "acceptance.json")
    receipt_hash = digest(receipt_path)
    receipt = json.loads(receipt_path.read_text())
    require(isinstance(receipt, dict), "Focused execution receipt must be an object")
    for name, expected in (
        ("kind", "rc40-browser-acceptance"), ("version", release.VERSION),
        ("baselineVersion", release.BASELINE_VERSION), ("baselineCoreSHA256", release.BASELINE_CORE),
        ("status", "passed"), ("passed", True), ("completeAcceptance", False),
        ("fullAcceptanceRequested", False), ("macosWKWebViewChecked", False), ("physicalPrinterChecked", False),
    ):
        actual = receipt.get(name)
        require(actual == expected and (not isinstance(expected, bool) or type(actual) is bool),
                "Focused execution is incomplete or has a different identity: " + name)
    require(not receipt.get("error"), "Focused execution records an error")
    require(isinstance(receipt.get("finishedAt"), str), "Focused execution has no completion time")
    require(json.loads((source / "package.json").read_text()).get("version") == release.VERSION,
            "Source package version differs from RC40")
    require(set(release.HISTORICAL_CORES) == {"rc" + str(version) for version in range(29, 39)},
            "The focus no longer preserves all ten historical comparison roles")
    distributions = {"previous": reference, release.CHECKPOINT_ROLE: checkpoint, release.PRE_A5_ROLE: pre_a5, **{
        role: regular_directory(assets / "baselines" / role / "dist") for role in release.HISTORICAL_CORES
    }}
    catalogue = regular_directory(source / release.CATALOGUE_PATH)
    required = list(release.stages(distributions, evidence, release.ENGINES, runtime, catalogue))
    selected = [stage for stage in required if stage.name.rsplit("-", 1)[0] in FAMILIES]
    required_names, names = [stage.name for stage in required], [stage.name for stage in selected]
    require(len(required_names) == len(set(required_names)) == 86
            and len(names) == len(set(names)) == 36, "The expected 86-stage release or 36-stage focus plan differs")
    require(receipt.get("requiredStages") == required_names and receipt.get("selectedStages") == names,
            "Focused execution does not contain the exact ordered release and focus plans")
    steps = receipt.get("steps")
    require(isinstance(steps, list) and len(steps) == 36, "Focused execution is missing or truncates one of its 36 stages")
    for stage, step in zip(selected, steps):
        require(isinstance(step, dict) and step.get("name") == stage.name and step.get("status") == "passed"
                and type(step.get("exitCode")) is int and step["exitCode"] == 0 and not step.get("error"),
                "Focused stage did not complete: " + stage.name)
    identities = receipt.get("inputSHA256")
    require(isinstance(identities, dict) and identities and all(isinstance(name, str)
            and isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for name, value in identities.items()),
            "Focused input identities are missing or malformed")

    def collect_inputs():
        manifest_path = regular_file(assets / "MANIFEST.json")
        require(digest(manifest_path) == IMMUTABLE_MANIFEST_SHA256, "Immutable comparison manifest identity differs")
        manifest = json.loads(manifest_path.read_text())
        for role, directory in distributions.items():
            files = {path.relative_to(directory).as_posix(): regular_file(path) for path in directory.rglob("*.js")}
            require(set(files) == JS_FILES, "A comparison distribution does not contain exactly its four JavaScript inputs: " + role)
            for name, path in files.items():
                expected = (RC39_JS[name] if role == "previous" else
                            release.ADDITIONAL_BASELINES[role]["javascriptSHA256"][name] if role in release.ADDITIONAL_BASELINES else
                            manifest["files"][f"baselines/{role}/dist/{name}"]["sha256"])
                require(digest(path) == expected, "A pinned comparison JavaScript input differs: " + role + "/" + name)
        sources = {name: regular_file(path) for name, path in release.source_input_paths().items()}
        independent_sources = source_inputs(source, release=release)
        require(sources == independent_sources, "Producer and independent source inventories differ")
        committed_source(source, sources, receipt.get("sourceCommit"))
        local = local_inputs(source, release=release)
        paths, hashes = acceptance_inputs(runtime, release.VERSION)
        release.bind_baselines(distributions, release.ENGINES, catalogue, paths, hashes)
        paths.update(sources)
        paths["focusRunner"] = focus_runner
        paths = {name: regular_file(path) for name, path in paths.items()}
        require(all(name in paths and paths[name] == path for name, path in local.items()),
                "Focused inputs omit or remap a source or audited build asset")
        hashes = input_hashes(paths)
        require(hashes == identities, "Frozen source, build, baseline, runtime or focus runner bytes/inventory differ")
        return paths, sources

    paths, sources = collect_inputs()
    core = identities["dist/zugumi.js"]
    require(receipt.get("coreSHA256") == core and receipt.get("runtimeArchiveSHA256") == identities["runtimeArchive"],
            "Focused core or runtime identity differs from its frozen input")
    producer_identity(receipt, identities)
    baselines = {stage.name: release.stage_baseline(stage.baseline, core) for stage in required}
    require(receipt.get("stageBaselines") == baselines, "Focused stage baseline map differs from the full release plan")
    lock = json.loads((source / "scripts/browser-lock.json").read_text())
    recorded, stage_counts = {}, []
    engines = {engine: dict(stages=0, publicConditions=0, directControls=0) for engine in release.ENGINES}
    for stage, step in zip(selected, steps):
        require(step.get("baseline") == baselines[stage.name], "Focused stage baseline differs: " + stage.name)
        files = step.get("filesSHA256")
        require(isinstance(files, dict) and files, "Focused saved-file inventory is missing: " + stage.name)
        for name, checksum in files.items():
            require(isinstance(name, str), "A saved evidence path is not a string")
            safe_name(name)
            require(name not in recorded and name != "acceptance.json", "Duplicate saved focused evidence: " + name)
            require(isinstance(checksum, str) and re.fullmatch(r"[0-9a-f]{64}", checksum),
                    "Saved focused evidence checksum is malformed: " + name)
            recorded[name] = checksum
        log = "logs/" + stage.name + ".log"
        require(step.get("log") == log and log in files and files[log] == step.get("logSHA256"),
                "Focused stage log identity is missing: " + stage.name)
        require(stage.artifact in files and step.get("artifactsSHA256") == {stage.artifact: files[stage.artifact]},
                "Focused stage receipt identity is missing: " + stage.name)
        release.validate_stage_receipt(stage, evidence, identities, baselines[stage.name], release.VERSION, lock)
        data = json.loads(regular_file(evidence / stage.artifact).read_text())
        cases = data.get("cases")
        require(isinstance(cases, (list, dict)) and cases, "Focused public condition inventory is missing: " + stage.name)
        family, engine = stage.name.rsplit("-", 1)
        controls = control_counts(family, data)
        for key in FAILURE_FIELDS:
            require(key not in data or data[key] == [], "Focused stage records failed observations: " + stage.name + "/" + key)
        counts = dict(name=stage.name, publicConditions=len(cases), directControls=sum(controls.values()), controlCollections=controls)
        stage_counts.append(counts)
        engines[engine]["stages"] += 1
        engines[engine]["publicConditions"] += counts["publicConditions"]
        engines[engine]["directControls"] += counts["directControls"]
    observed = inventory(evidence)
    require(observed == {**recorded, "acceptance.json": receipt_hash}, "Saved focused evidence inventory or bytes differ")
    final_paths, final_sources = collect_inputs()
    require(final_paths == paths and final_sources == sources, "Focused input paths changed during verification")
    require(digest(receipt_path) == receipt_hash, "Focused execution receipt changed during verification")
    return dict(
        kind="zugumi-rc40-focused-verification", passed=True, completeAcceptance=False, fullAcceptanceRequested=False,
        requiredReleaseStages=86, verifiedFocusedStages=36, sourceCommit=receipt["sourceCommit"],
        coreSHA256=core, moduleSHA256=identities["dist/index.js"], acceptanceSHA256=receipt_hash,
        focusRunnerSHA256=identities["focusRunner"], verifierSHA256=digest(Path(__file__)),
        frozenInputCount=len(identities), sourceInputCount=len(sources),
        frozenInputInventorySHA256=stable_hash(identities),
        sourceInputInventorySHA256=stable_hash({name: identities[name] for name in sources}),
        historicalComparisonJavaScriptFiles=40, latestAcceptedComparisonJavaScriptFiles=4, unacceptedCheckpointJavaScriptFiles=8,
        unacceptedCheckpointSources={role: definition["sourceCommit"] for role, definition in release.ADDITIONAL_BASELINES.items()},
        savedFileCount=len(observed), savedBytes=sum((evidence / name).stat().st_size for name in observed),
        evidenceInventorySHA256=stable_hash(observed),
        publicConditions=sum(row["publicConditions"] for row in stage_counts),
        directControls=sum(row["directControls"] for row in stage_counts), perEngine=engines,
        stages=stage_counts, failures=[], verifiedAt=datetime.now(timezone.utc).isoformat(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "assets", "reference", "checkpoint", "pre-a5", "runtime", "evidence", "focus-runner", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    output = args.output.absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new focused verification summary path")
    require(not any(parent.is_symlink() for parent in output.parents), "Summary output contains a symbolic link")
    for directory in (args.evidence.resolve(), args.source.resolve()):
        require(output.resolve() != directory and directory not in output.resolve().parents,
                "Focused verification summary must remain outside source and raw evidence")
    result = verify(args)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("kind", "passed", "completeAcceptance", "verifiedFocusedStages",
        "publicConditions", "directControls", "perEngine", "frozenInputCount", "sourceInputCount", "savedFileCount", "failures")},
        separators=(",", ":")))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(json.dumps(dict(kind="zugumi-rc40-focused-verification", passed=False,
            completeAcceptance=False, error=type(error).__name__ + ": " + str(error))))
        raise SystemExit(1)
