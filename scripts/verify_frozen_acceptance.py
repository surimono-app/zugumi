"""Verify completed release evidence without rerunning browsers or changing files.

The release report and continuation package use the same reader. A successful
receipt must identify the complete plan, the current source and audited assets,
and every saved drawing, measurement, log and stage receipt. External baseline
and runtime bytes are identity-bound here; the packager also checks those files.
"""

import json
from pathlib import Path
import re
import stat

import reproduce_rc35 as release
from frozen_acceptance import STABLE_VERSION, release_key
from package_oss_handoff import safe_name
from reproduce_rc28 import ROOT, digest


BASE_SOURCE_PATTERNS = (
    ("src", ("*.ts",)), ("tests", ("*.ts", "*.py")),
    ("scripts", ("*.ts", "*.py", "browser-lock.json")),
    ("fixtures", ("*.mmd", "*.json")),
    ("examples", ("*.html", "*.js", "*.css")),
    ("comparison", ("*.html", "*.js", "*.css", "*.json")),
)
SOURCE_PATTERNS = BASE_SOURCE_PATTERNS + release.EXTRA_SOURCE_PATTERNS
REQUIRED_ASSETS = {"zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def regular_file(path):
    path = Path(path)
    require(not path.is_symlink() and path.is_file() and stat.S_ISREG(path.stat().st_mode),
            "Expected a regular file: " + str(path))
    # A linked parent changes the addressed inventory even if the leaf is regular.
    require(not any(parent.is_symlink() for parent in path.parents),
            "Input path contains a symbolic link: " + str(path))
    return path.resolve()


def regular_directory(path):
    path = Path(path).absolute()
    require(not path.is_symlink() and path.is_dir(), "Expected a regular directory: " + str(path))
    require(not any(parent.is_symlink() for parent in path.parents),
            "Directory path contains a symbolic link: " + str(path))
    return path.resolve()


def inventory(directory):
    directory = regular_directory(directory)
    files = {}
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "Inventory contains a symbolic link: " + str(path))
        if path.is_dir():
            continue
        regular_file(path)
        name = path.relative_to(directory).as_posix()
        safe_name(name)
        files[name] = digest(path)
    return files


def source_inputs(root, release=release):
    root = regular_directory(root)
    paths = {}
    for folder, patterns in BASE_SOURCE_PATTERNS + release.EXTRA_SOURCE_PATTERNS:
        for pattern in patterns:
            for path in (root / folder).rglob(pattern):
                regular_file(path)
                paths[path.relative_to(root).as_posix()] = path
    for name in release.SOURCE_ROOT_FILES:
        path = root / name
        if path.exists() or path.is_symlink():
            paths[name] = regular_file(path)
    return paths


def local_inputs(root, release=release):
    root = regular_directory(root)
    audit_path = regular_file(root / "evidence/bundle-contents.json")
    audited = json.loads(audit_path.read_text())["files"]
    require(isinstance(audited, dict) and REQUIRED_ASSETS <= set(audited),
            "The committed bundle audit is incomplete")
    paths = {
        "package.json": root / "package.json", "bundleAudit": audit_path,
        "hostMermaid": root / "comparison/vendor/mermaid-12.2.0.min.js",
        **source_inputs(root, release=release),
    }
    for name, row in audited.items():
        require(isinstance(name, str) and Path(name).name == name and isinstance(row, dict),
                "The bundle audit contains an invalid asset")
        path = regular_file(root / "dist" / name)
        require(digest(path) == row.get("sha256"), "Distribution differs from its audit: " + name)
        if "bytes" in row:
            require(path.stat().st_size == row["bytes"], "Audited asset size differs: " + name)
        paths["dist/" + name] = path
    return {name: regular_file(path) for name, path in paths.items()}


def expected_stages(root, evidence, release=release):
    previous = "rc" + release.BASELINE_VERSION.rsplit(".", 1)[-1]
    controls = {role: root / "baselines" / (previous if role == "previous" else role) / "dist"
                for role in ("previous", *release.HISTORICAL_CORES, *getattr(release, "ADDITIONAL_BASELINES", {}))}
    catalogue = root / getattr(release, "CATALOGUE_PATH", "evidence/rc34/acceptance-5")
    if release.VERSION == STABLE_VERSION:
        return list(release.stages(controls, evidence, release.ENGINES,
                                   root / f"zugumi-{STABLE_VERSION}-runtime.zip", catalogue,
                                   root / f"zugumi-{STABLE_VERSION}-runtime-host.zip"))
    return list(release.stages(controls, evidence, release.ENGINES, root / "runtime.zip", catalogue))


def additional_baseline_inputs(identities, release=release):
    """Require complete pinned shipping bytes for explicitly added comparisons."""
    names = set()
    for role, checkpoint in getattr(release, "ADDITIONAL_BASELINES", {}).items():
        prefix = "baseline-" + role + "/"
        expected = checkpoint["javascriptSHA256"]
        require(set(expected) == REQUIRED_ASSETS, "Additional baseline shipping inventory differs: " + role)
        observed = {name[len(prefix):]: value for name, value in identities.items() if name.startswith(prefix)}
        require(observed == expected, "Pinned additional baseline differs: " + role)
        names.update(prefix + name for name in expected)
    return names


def verify_acceptance(evidence: Path, root: Path = ROOT, *, release=release) -> dict:
    root, evidence = regular_directory(root), regular_directory(evidence)
    receipt_path = regular_file(evidence / "acceptance.json")
    receipt_sha = digest(receipt_path)
    receipt = json.loads(receipt_path.read_text())
    require(isinstance(receipt, dict), "Acceptance receipt must be an object")
    release_name = release_key(release.VERSION)
    for name, expected in (
        ("kind", release_name + "-browser-acceptance"), ("version", release.VERSION),
        ("baselineVersion", release.BASELINE_VERSION), ("baselineCoreSHA256", release.BASELINE_CORE),
        ("passed", True), ("completeAcceptance", True), ("fullAcceptanceRequested", True),
        ("status", "passed"), ("macosWKWebViewChecked", False), ("physicalPrinterChecked", False),
    ):
        actual = receipt.get(name)
        require(actual == expected and (not isinstance(expected, bool) or isinstance(actual, bool)),
                "Acceptance identity or completion differs: " + name)
    require(not receipt.get("error"), "Acceptance receipt records an error")
    require(json.loads((root / "package.json").read_text()).get("version") == release.VERSION,
            "The source release version differs from " + release_name.upper())
    identities = receipt.get("inputSHA256")
    require(isinstance(identities, dict) and identities, "Frozen acceptance inputs are missing")
    require(all(isinstance(name, str) and isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for name, value in identities.items()), "Frozen input hashes are malformed")
    local = local_inputs(root, release=release)
    allowed = set(local) | {"runtimeArchive"}
    if release.VERSION == STABLE_VERSION:
        allowed.add("hostRuntimeArchive")
    for engine, checksum in release.CATALOGUE_SHA256.items():
        key = "catalogueBaseline-" + engine
        allowed.add(key)
        require(identities.get(key) == checksum, "Pinned previous catalogue differs: " + engine)
    # Additional candidate catalogues preserve an unaccepted checkpoint. They
    # supplement the accepted release baseline and never replace its identity.
    for key, checksum in getattr(release, "ADDITIONAL_CATALOGUE_SHA256", {}).items():
        require(isinstance(key, str) and key not in allowed and re.fullmatch(r"[0-9a-f]{64}", checksum),
                "Additional catalogue identity is malformed or duplicated")
        allowed.add(key)
        require(identities.get(key) == checksum, "Pinned additional catalogue differs: " + key)
    for role, checksum in {"previous": release.BASELINE_CORE, **release.HISTORICAL_CORES}.items():
        prefix = "baseline-" + role + "/"
        require(identities.get(prefix + "zugumi.js") == checksum, "Pinned baseline differs: " + role)
        for name in identities:
            if name.startswith(prefix):
                relative = name[len(prefix):]
                safe_name(relative)
                require(relative.endswith(".js"), "Baseline input is not a JavaScript asset")
                allowed.add(name)
    # New checkpoints are extra comparisons, never substitutes for inherited
    # or accepted baselines. Bind every shipping file, including the ESM entry.
    allowed.update(additional_baseline_inputs(identities, release=release))
    require(set(identities) == allowed, "Frozen source or input inventory differs from the current source")
    for name, path in local.items():
        require(digest(path) == identities.get(name), "Frozen acceptance input changed: " + name)
    core = identities["dist/zugumi.js"]
    require(receipt.get("coreSHA256") == core, "Acceptance core differs from its frozen input")
    require(receipt.get("runtimeArchiveSHA256") == identities["runtimeArchive"],
            "Acceptance runtime differs from its frozen input")
    for field, name in (("runnerSHA256", "scripts/reproduce_" + release_name + ".py"),
                        ("executorSHA256", "scripts/frozen_acceptance.py")):
        require(name in identities and receipt.get(field) == identities[name], "Acceptance producer differs: " + field)
    stages = expected_stages(root, evidence, release=release)
    names = [stage.name for stage in stages]
    require(receipt.get("requiredStages") == names and receipt.get("selectedStages") == names,
            "Acceptance does not contain the full ordered " + release_name.upper() + " stage plan")
    steps = receipt.get("steps")
    require(isinstance(steps, list) and len(steps) == len(stages), "Acceptance stages are missing or truncated")
    baselines = {stage.name: release.stage_baseline(stage.baseline, core) for stage in stages}
    require(receipt.get("stageBaselines") == baselines, "Acceptance stage baseline map differs")
    lock = json.loads((root / "scripts/browser-lock.json").read_text())
    recorded = {}
    for stage, step in zip(stages, steps):
        require(isinstance(step, dict) and step.get("name") == stage.name
                and step.get("status") == "passed" and step.get("exitCode") == 0,
                "Acceptance stage did not complete: " + stage.name)
        require(step.get("baseline") == baselines[stage.name], "Stage baseline differs: " + stage.name)
        files = step.get("filesSHA256")
        require(isinstance(files, dict) and files, "Saved stage inventory is missing: " + stage.name)
        for name, checksum in files.items():
            safe_name(name)
            require(name not in recorded and name != "acceptance.json", "Duplicate saved evidence: " + name)
            require(isinstance(checksum, str) and re.fullmatch(r"[0-9a-f]{64}", checksum),
                    "Saved evidence checksum is malformed: " + name)
            recorded[name] = checksum
        log = "logs/" + stage.name + ".log"
        require(step.get("log") == log and files.get(log) == step.get("logSHA256") and log in files,
                "Stage log identity is missing: " + stage.name)
        require(stage.artifact in files and step.get("artifactsSHA256") == {stage.artifact: files[stage.artifact]},
                "Stage receipt identity is missing: " + stage.name)
        if "resumeProtocol" in receipt:
            from reproduce_rc34 import artifact_identity
            require(artifact_identity(evidence, stage.artifact) == step["artifactsSHA256"],
                    "Resumed stage generic receipt differs: " + stage.name)
        release.validate_stage_receipt(stage, evidence, identities, baselines[stage.name], release.VERSION, lock)
    from frozen_acceptance_resume import validate_completed_resume
    validate_completed_resume(receipt, root, release)
    observed = inventory(evidence)
    require(observed == {**recorded, "acceptance.json": receipt_sha},
            "Saved evidence inventory or bytes changed after acceptance")
    # Repeat local input reads after potentially large evidence scans.
    require(set(local_inputs(root, release=release)) == set(local), "Source inventory changed during verification")
    require(all(digest(path) == identities[name] for name, path in local.items()),
            "Acceptance inputs changed during verification")
    return receipt
