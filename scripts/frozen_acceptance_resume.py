"""Resume a complete supported release plan with unchanged source and inputs.

A retained prefix is re-read with the original stage validators. Unfinished
outputs never become passes: a byte-verified copy is preserved outside the
accepted directory before the original command runs again. A stable flock is
inherited by each producer, so a surviving writer prevents a second executor.
"""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import uuid

from frozen_acceptance import STABLE_VERSION, release_key
from reproduce_rc28 import digest, input_hashes
from reproduce_rc34 import artifact_identity

PAUSED_EXIT_CODE = 75
SCHEMA_VERSION = 1
OUTPUT_FLAGS = ("--output", "--artwork", "--report")
GIT_OVERRIDES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def protocol_release(version):
    """Keep older receipts readable without accepting another release's run."""
    require(version in ("0.1.0-rc.40", "0.1.0-rc.41", "0.1.0-rc.42", STABLE_VERSION),
            "Unsupported resumable release")
    return release_key(version)


def plan_context_keys(version):
    protocol_release(version)
    keys = {"source", "output", "python", "runtime", "catalogue", "distributions"}
    if version == STABLE_VERSION:
        keys.add("hostRuntime")
    return keys


def validate_context_paths(context, version):
    require(isinstance(context, dict) and set(context) == plan_context_keys(version),
            "Resume plan context is incomplete")
    for key in plan_context_keys(version) - {"distributions"}:
        value = context[key]
        require(isinstance(value, str) and Path(value).is_absolute() and str(Path(value)) == value
                and ".." not in Path(value).parts, "Resume plan path is invalid: " + key)


def validate_v1_archives(context, identities, paths=None):
    """Bind each previously admitted archive to its own path and digest."""
    validate_context_paths(context, STABLE_VERSION)
    for field, key, suffix in (("runtime", "runtimeArchive", "runtime"),
                               ("hostRuntime", "hostRuntimeArchive", "runtime-host")):
        path = Path(context[field])
        require(path.name == f"zugumi-{STABLE_VERSION}-{suffix}.zip" and checksum(identities.get(key)),
                "Frozen archive path or identity differs: " + field)
        if paths is not None:
            require(key in paths and Path(paths[key]) == path, "Prepared archive path differs: " + key)
    require(identities["runtimeArchive"] != identities["hostRuntimeArchive"],
            "Bundled and host archives must have distinct identities")


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode()).hexdigest()


def checksum(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def safe_relative(name):
    require(isinstance(name, str) and name and "\\" not in name, "Invalid saved relative path")
    path = PurePosixPath(name)
    require(not path.is_absolute() and str(path) == name and all(part not in (".", "..") for part in path.parts),
            "Invalid saved relative path: " + name)
    return name


def plain_path(path, *, exists=False, directory=False):
    path = Path(path).absolute()
    require(not path.is_symlink() and not any(parent.is_symlink() for parent in path.parents),
            "Resume paths must not contain symbolic links: " + str(path))
    if exists:
        require(path.is_dir() if directory else path.is_file() and stat.S_ISREG(path.stat().st_mode),
                "Expected a regular " + ("directory: " if directory else "file: ") + str(path))
    return path


def committed_source(root):
    require(not any(name in os.environ for name in GIT_OVERRIDES), "Git environment overrides are not allowed")
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    def git(*arguments):
        return subprocess.check_output(["git", "-C", str(root), *arguments], text=True, env=env).strip()
    commit, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
    require(re.fullmatch(r"[0-9a-f]{40}", commit) and re.fullmatch(r"[0-9a-f]{40}", tree),
            "Resumable acceptance needs a committed Git source")
    require(not git("status", "--porcelain=v1", "--untracked-files=all"),
            "Resumable acceptance requires a clean committed source checkout")
    return {"commit": commit, "tree": tree}


def atomic_json(path, record):
    """Replace only our regular receipt, retaining incomplete writes on abrupt death."""
    path = plain_path(path)
    # The executor receipt is special: a crash during recovery must not leave
    # a new, unjournaled candidate inside the accepted inventory. Preserve that
    # candidate beside the evidence directory, on the same filesystem.
    if path.name == "acceptance.json":
        temporary = plain_path(path.parent.parent / ("." + path.parent.name + ".acceptance-" + uuid.uuid4().hex + ".tmp"))
    else:
        temporary = plain_path(path.parent / ("." + path.name + "." + uuid.uuid4().hex + ".tmp"))
    content = (json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except BaseException:
        # A live failure can leave the last valid receipt in place. An abrupt
        # process death leaves the temporary file for preservation at resume.
        if temporary.exists() and not temporary.is_symlink():
            temporary.unlink()
        raise


@contextmanager
def execution_lock(output):
    output = plain_path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = plain_path(output.parent / ("." + output.name + ".acceptance.lock"))
    descriptor = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        require(stat.S_ISREG(os.fstat(descriptor).st_mode), "Acceptance lock is not a regular file")
        require((os.fstat(descriptor).st_dev, os.fstat(descriptor).st_ino) ==
                (lock.stat().st_dev, lock.stat().st_ino), "Acceptance lock inode changed")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another executor or producer still holds the acceptance lock") from error
        yield descriptor
    finally:
        # Do not unlink this inode, or a new caller could lock a different file.
        # Closing our FD does not unlock a copy still held by a surviving child.
        os.close(descriptor)


def saved_inventory(output):
    result = {}
    plain_path(output, exists=True, directory=True)
    for path in sorted(output.rglob("*")):
        plain_path(path)
        if path.is_dir():
            continue
        plain_path(path, exists=True)
        result[safe_relative(path.relative_to(output).as_posix())] = digest(path)
    return result


def stage_plan(required):
    return [{"name": stage.name, "command": [str(part) for part in stage.command],
             "artifact": stage.artifact, "baseline": stage.baseline} for stage in required]


def output_scopes(stage, output):
    """Only explicitly declared outputs are owned; --after is always an input."""
    command = [str(part) for part in stage.command]
    scopes = [("logs/" + stage.name + ".log", False)]
    for flag in OUTPUT_FLAGS:
        positions = [index for index, value in enumerate(command) if value == flag]
        require(len(positions) <= 1, "Duplicate stage output flag: " + flag)
        for index in positions:
            require(index + 1 < len(command), "Stage output flag lacks a path")
            path = plain_path(command[index + 1])
            require(output in path.parents, "Stage output must be strictly inside its evidence directory")
            relative = safe_relative(path.relative_to(output).as_posix())
            directory = flag == "--artwork" or stage.artifact.startswith(relative + "/")
            require(directory or relative == stage.artifact, "Unrecognized stage output ownership")
            scopes.append((relative, directory))
    require(any(stage.artifact == name or directory and stage.artifact.startswith(name + "/")
                for name, directory in scopes), "Stage receipt has no declared output")
    return scopes


def owns(name, scopes):
    return any(name == base or directory and name.startswith(base + "/") for base, directory in scopes)


def prefix_inventory(steps):
    files = {}
    for step in steps:
        saved = step.get("filesSHA256")
        require(isinstance(saved, dict) and saved, "Completed stage file inventory is missing")
        for name, value in saved.items():
            safe_relative(name)
            require(name not in ("acceptance.json", "acceptance.json.tmp") and name not in files and checksum(value),
                    "Duplicate or invalid completed evidence: " + name)
            files[name] = value
    return files


def validate_resume_record(record, required, output, identities, *, expected_environment=None,
                           expected_source=None, plan_context=None, expected_version="0.1.0-rc.40"):
    """Validate protocol identity and a contiguous prefix without changing it."""
    require(isinstance(record, dict), "Acceptance receipt must be an object")
    names = [stage.name for stage in required]
    release = protocol_release(expected_version)
    require(record.get("kind") == release + "-browser-acceptance" and record.get("version") == expected_version,
            "Resume release differs from the requested full protocol")
    require(record.get("requiredStages") == names and record.get("selectedStages") == names
            and record.get("fullAcceptanceRequested") is True, "Resume requires the exact full ordered plan")
    require(record.get("inputSHA256") == identities and record.get("coreSHA256") == identities["dist/zugumi.js"]
            and record.get("runtimeArchiveSHA256") == identities["runtimeArchive"], "Frozen resume inputs differ")
    protocol = record.get("resumeProtocol")
    require(isinstance(protocol, dict) and type(protocol.get("schemaVersion")) is int and protocol["schemaVersion"] == SCHEMA_VERSION,
            "This receipt predates the resumable protocol; start a fresh run")
    require(re.fullmatch(r"[0-9a-f]{32}", str(protocol.get("runId", ""))), "Invalid resume run identity")
    require(protocol.get("plan") == stage_plan(required) and protocol.get("planSHA256") == fingerprint(stage_plan(required)),
            "Frozen resume commands or plan differ")
    require(protocol.get("inputSHA256") == fingerprint(identities), "Frozen resume input fingerprint differs")
    environment = protocol.get("environment")
    require(isinstance(environment, dict) and environment and protocol.get("environmentSHA256") == fingerprint(environment),
            "Frozen resume environment fingerprint differs")
    if expected_environment is not None:
        require(environment == expected_environment, "Browser, font or execution environment changed")
    source = protocol.get("source")
    require(isinstance(source, dict) and set(source) == {"commit", "tree"}
            and all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) for value in source.values())
            and record.get("sourceCommit") == source["commit"], "Frozen committed source identity differs")
    if expected_source is not None:
        require(source == expected_source, "Committed source or tree changed; start a fresh run")
    if expected_version == STABLE_VERSION:
        validate_v1_archives(protocol.get("planContext"), identities)
    if plan_context is not None:
        require(protocol.get("planContext") == plan_context, "Frozen source, output or baseline paths differ")
    require(record.get("macosWKWebViewChecked") is False and record.get("physicalPrinterChecked") is False,
            "Resume cannot add native or physical acceptance")
    steps = record.get("steps")
    require(isinstance(steps, list) and len(steps) <= len(required), "Resume stages are missing or excessive")
    passed = []
    active = None
    for index, step in enumerate(steps):
        stage = required[index]
        require(isinstance(step, dict) and step.get("name") == stage.name, "Resume stages are not an ordered prefix")
        require(step.get("baseline") == record.get("stageBaselines", {}).get(stage.name), "Resume stage baseline differs")
        require(step.get("log") == "logs/" + stage.name + ".log", "Resume stage log path differs")
        if step.get("status") == "passed":
            require(active is None and type(step.get("exitCode")) is int and step["exitCode"] == 0,
                    "Completed prefix contains a failed or reordered stage")
            saved = step.get("filesSHA256")
            require(isinstance(saved, dict) and saved.get(step["log"]) == step.get("logSHA256")
                    and stage.artifact in saved and step.get("artifactsSHA256") == {stage.artifact: saved[stage.artifact]},
                    "Completed stage receipt or log identity differs")
            scopes = output_scopes(stage, output)
            require(all(owns(name, scopes) for name in saved), "Completed stage contains undeclared output")
            passed.append(step)
        else:
            require(active is None and index == len(steps) - 1
                    and (step.get("status") == "running" and record.get("status") == "running" and step.get("exitCode") is None
                         or step.get("status") == "failed" and record.get("status") == "interrupted"
                         and (step.get("exitCode") is None or type(step.get("exitCode")) is int and step["exitCode"] == 0)),
                    "Only one unfinished final stage can be retried; a failed check requires a fresh run")
            active = step
    frozen = prefix_inventory(passed)
    validate_history(record, required, output)
    return passed, active, frozen


def validate_history(record, required, output):
    protocol = record["resumeProtocol"]
    history = record.get("resumeHistory")
    require(isinstance(history, list), "Resume execution history is missing")
    previous_count = 0
    for index, event in enumerate(history):
        require(isinstance(event, dict) and type(event.get("sequence")) is int and event["sequence"] == index + 1
                and event.get("previousHistorySHA256") == fingerprint(history[:index]), "Resume history chain differs")
        count = event.get("completedStages")
        require(type(count) is int and previous_count <= count <= len(record["steps"]), "Resume prefix count differs")
        require(event.get("completedStageNames") == [stage.name for stage in required[:count]], "Resume prefix names differ")
        files = prefix_inventory(record["steps"][:count])
        require(event.get("completedFilesSHA256") == fingerprint(files), "Resume completed file fingerprint differs")
        require(event.get("runId") == protocol["runId"] and event.get("source") == protocol["source"]
                and all(event.get(key) == protocol[key] for key in ("inputSHA256", "planSHA256", "environmentSHA256")),
                "Resume history identifies different source or inputs")
        require(event.get("previousStatus") in ("running", "interrupted", "paused")
                and checksum(event.get("previousReceiptSHA256")) and checksum(event.get("quarantineManifestSHA256")),
                "Resume history lacks its preserved previous receipt")
        require(isinstance(event.get("resumedAt"), str) and event["resumedAt"]
                and re.fullmatch(r"[0-9a-f]{32}", str(event.get("resumeId", ""))), "Resume history identity is malformed")
        active = event.get("unfinishedStage")
        require(active is None or count < len(required) and active == required[count].name, "Resume history unfinished stage differs")
        discarded = event.get("quarantinedFilesSHA256")
        require(isinstance(discarded, dict) and all(checksum(value) for value in discarded.values()),
                "Resume history quarantine inventory is malformed")
        scopes = output_scopes(required[count], output) if active else []
        for name in discarded:
            safe_relative(name)
            require(name not in files and (name == "acceptance.json.tmp" or owns(name, scopes)),
                    "Resume history discarded completed or undeclared evidence")
        previous_count = count


def recovery_path(output):
    return output.parent / ("." + output.name + ".resume-pending.json")


def preserved_transaction(output, receipt_bytes, record, completed, active, extras):
    """Copy and verify first; a separate journal makes deletion safely resumable."""
    transaction_id = uuid.uuid4().hex
    destination = plain_path(output.parent / (output.name + ".interrupted") / transaction_id)
    destination.mkdir(parents=True)
    prior = destination / "acceptance.json"
    with prior.open("xb") as stream:
        stream.write(receipt_bytes)
        stream.flush()
        os.fsync(stream.fileno())
    for name, value in extras.items():
        target = destination / "files" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with (output / name).open("rb") as source, target.open("xb") as saved:
            shutil.copyfileobj(source, saved)
            saved.flush()
            os.fsync(saved.fileno())
        require(digest(target) == value, "Interrupted output copy differs: " + name)
    release = protocol_release(record["version"])
    manifest = {"kind": release + "-interrupted-stage-preservation", "resumeId": transaction_id,
                "previousReceiptSHA256": sha256(receipt_bytes).hexdigest(), "filesSHA256": extras}
    atomic_json(destination / "preservation.json", manifest)
    protocol = record["resumeProtocol"]
    event = dict(sequence=len(record["resumeHistory"]) + 1, resumeId=transaction_id,
                 resumedAt=datetime.now(timezone.utc).isoformat(), previousStatus=record["status"],
                 previousReceiptSHA256=manifest["previousReceiptSHA256"],
                 previousHistorySHA256=fingerprint(record["resumeHistory"]),
                 completedStages=len(completed), completedStageNames=[step["name"] for step in completed],
                 completedFilesSHA256=fingerprint(prefix_inventory(completed)),
                 unfinishedStage=active["name"] if active else None,
                 quarantinedFilesSHA256=extras, quarantineDirectory=str(destination),
                 quarantineManifestSHA256=digest(destination / "preservation.json"),
                 **{key: protocol[key] for key in ("runId", "source", "inputSHA256", "planSHA256", "environmentSHA256")})
    transaction = {"kind": release + "-resume-transaction", "event": event}
    atomic_json(recovery_path(output), transaction)
    return transaction


def finish_recovery(output, record, receipt_bytes, completed, frozen, transaction):
    event = transaction.get("event")
    release = protocol_release(record["version"])
    require(transaction.get("kind") == release + "-resume-transaction" and isinstance(event, dict), "Invalid pending resume transaction")
    destination = plain_path(event.get("quarantineDirectory", ""), exists=True, directory=True)
    expected_parent = output.parent / (output.name + ".interrupted")
    require(destination.parent == expected_parent and destination.name == event.get("resumeId"), "Quarantine path differs")
    require(digest(plain_path(destination / "preservation.json", exists=True)) == event.get("quarantineManifestSHA256"),
            "Preservation manifest changed")
    require(digest(plain_path(destination / "acceptance.json", exists=True)) == event.get("previousReceiptSHA256"),
            "Preserved previous receipt changed")
    extras = event.get("quarantinedFilesSHA256")
    manifest = json.loads((destination / "preservation.json").read_text())
    require(manifest == {"kind": release + "-interrupted-stage-preservation", "resumeId": event["resumeId"],
                         "previousReceiptSHA256": event["previousReceiptSHA256"], "filesSHA256": extras},
            "Preservation inventory differs")
    expected = {"acceptance.json": event["previousReceiptSHA256"], "preservation.json": event["quarantineManifestSHA256"],
                **{"files/" + name: value for name, value in extras.items()}}
    require(saved_inventory(destination) == expected, "Preserved interrupted bytes changed")
    if record["resumeHistory"] and record["resumeHistory"][-1] == event:
        # Receipt replacement completed before a process stopped at journal cleanup.
        recovery_path(output).unlink()
        return record
    require(sha256(receipt_bytes).hexdigest() == event.get("previousReceiptSHA256"), "Pending transaction belongs to another receipt")
    candidate = deepcopy(record)
    candidate["steps"] = deepcopy(completed)
    candidate["resumeHistory"].append(event)
    validate_history(candidate, [type("RecordedStage", (), row) for row in record["resumeProtocol"]["plan"]], output)
    observed = saved_inventory(output)
    allowed = {**frozen, **extras, "acceptance.json": sha256(receipt_bytes).hexdigest()}
    require(all(allowed.get(name) == value for name, value in observed.items())
            and all(observed.get(name) == value for name, value in frozen.items()), "Output changed during resume preservation")
    # Only exact, previously copied non-prefix bytes can be removed.
    for name, value in extras.items():
        path = output / name
        if path.exists():
            require(digest(plain_path(path, exists=True)) == value, "Interrupted output changed before removal")
            path.unlink()
    if event["unfinishedStage"] is not None:
        stage = next(type("RecordedStage", (), row) for row in record["resumeProtocol"]["plan"]
                     if row["name"] == event["unfinishedStage"])
        for name, directory in output_scopes(stage, output):
            parent = output / name
            if directory and parent.exists():
                plain_path(parent, exists=True, directory=True)
                directories = [parent, *(item for item in parent.rglob("*") if item.is_dir())]
                for item in sorted(directories, key=lambda value: len(value.parts), reverse=True):
                    plain_path(item, exists=True, directory=True)
                    if not any(item.iterdir()):
                        item.rmdir()
        # A shared output directory containing completed prefix files survives.
        # Fresh-only family producers can recreate their now-empty owned root.
    candidate.update(status="running", passed=False, completeAcceptance=False)
    candidate.pop("error", None)
    candidate.pop("finishedAt", None)
    candidate.pop("pausedAt", None)
    atomic_json(output / "acceptance.json", candidate)
    recovery_path(output).unlink()
    return candidate


def run_resumable_acceptance(*, root, version, previous_version, previous_core,
                              runner_path, output, required, selected, full_requested,
                              prepare_inputs, source_paths, baseline_for, validate_receipt, scope,
                              environment_fingerprint, plan_context, resume=False, max_stages=None):
    from frozen_acceptance import require_assertions_enabled
    require_assertions_enabled()
    release = protocol_release(version)
    require(full_requested is True and required and selected == required,
            "Resumable execution is limited to the full ordered release plan")
    require(max_stages is None or type(max_stages) is int and max_stages > 0, "max_stages must be a positive integer")
    require(type(resume) is bool, "resume must be a boolean")
    names = [stage.name for stage in required]
    require(len(names) == len(set(names)) and len({stage.artifact for stage in required}) == len(required),
            "Acceptance stage names and artifacts must be unique")
    root, output = plain_path(root, exists=True, directory=True), plain_path(output)
    require(output != root and root not in output.parents, "Acceptance output must remain outside source")
    for stage in required:
        safe_relative(stage.artifact)
        require(re.fullmatch(r"[a-z0-9-]+", stage.name), "Unsafe acceptance stage name")
        output_scopes(stage, output)
    receipt = output / "acceptance.json"
    with execution_lock(output) as lock_fd:
        require(output.is_dir() if resume else not output.exists(),
                "Resume needs existing evidence; a fresh run needs a new output directory")
        source = committed_source(root)
        paths, identities = prepare_inputs()
        if version == STABLE_VERSION:
            validate_v1_archives(plan_context, identities, paths)
        sources = source_paths()
        paths.update(sources)
        identities.update(input_hashes(sources))
        source_names = set(sources)
        environment = environment_fingerprint()
        require(isinstance(environment, dict) and environment, "Execution environment is missing")
        def unchanged_inputs():
            return (committed_source(root) == source and source_names == set(source_paths())
                    and input_hashes(paths) == identities)
        require(unchanged_inputs(), "Acceptance inputs changed during preflight")
        baselines = {stage.name: baseline_for(stage.baseline, identities["dist/zugumi.js"]) for stage in required}
        if resume:
            plain_path(receipt, exists=True)
            receipt_bytes = receipt.read_bytes()
            record = json.loads(receipt_bytes)
            require(record.get("status") in ("running", "interrupted", "paused")
                    and record.get("passed") is False and record.get("completeAcceptance") is False,
                    "Only an incomplete interrupted or paused execution can resume")
            completed, active, frozen = validate_resume_record(
                record, required, output, identities, expected_environment=environment,
                expected_source=source, plan_context=plan_context, expected_version=version)
            require(record.get("baselineVersion") == previous_version and record.get("baselineCoreSHA256") == previous_core
                    and record.get("stageBaselines") == baselines and record.get("runnerSHA256") == digest(runner_path)
                    and record.get("executorSHA256") == digest(Path(__file__).with_name("frozen_acceptance.py")),
                    "Resume release, validator or baseline differs")
            require(record["status"] != "paused" or active is None and 0 < len(completed) < len(required),
                    "A boundary pause cannot contain an unfinished or complete plan")
            observed = saved_inventory(output)
            require(all(observed.get(name) == value for name, value in frozen.items()), "Completed acceptance output changed")
            for stage, step in zip(required, completed):
                require(artifact_identity(output, stage.artifact) == step["artifactsSHA256"],
                        "Completed generic stage receipt differs")
                validate_receipt(stage, output, identities, baselines[stage.name])
            require(unchanged_inputs() and receipt.read_bytes() == receipt_bytes
                    and saved_inventory(output) == observed, "Inputs or evidence changed during prefix validation")
            pending = recovery_path(output)
            if pending.exists() or pending.is_symlink():
                transaction = json.loads(plain_path(pending, exists=True).read_text())
            else:
                extras = {name: value for name, value in observed.items() if name not in frozen and name != "acceptance.json"}
                scopes = output_scopes(required[len(completed)], output) if active else []
                require(all(name == "acceptance.json.tmp" or owns(name, scopes) for name in extras),
                        "Unfinished evidence contains undeclared files")
                transaction = preserved_transaction(output, receipt_bytes, record, completed, active, extras)
            require(unchanged_inputs(), "Acceptance inputs changed during preservation")
            record = finish_recovery(output, record, receipt_bytes, completed, frozen, transaction)
            completed, _active, frozen = validate_resume_record(record, required, output, identities,
                                                               expected_environment=environment, expected_source=source,
                                                               plan_context=plan_context, expected_version=version)
        else:
            require(not recovery_path(output).exists() and not recovery_path(output).is_symlink(), "A stale resume journal exists")
            output.mkdir(parents=True)
            (output / "logs").mkdir()
            protocol = dict(schemaVersion=SCHEMA_VERSION, runId=uuid.uuid4().hex, source=source,
                            plan=stage_plan(required), planSHA256=fingerprint(stage_plan(required)),
                            planContext=plan_context, inputSHA256=fingerprint(identities), environment=environment,
                            environmentSHA256=fingerprint(environment))
            record = dict(kind=release + "-browser-acceptance", version=version, baselineVersion=previous_version,
                          baselineCoreSHA256=previous_core, startedAt=datetime.now(timezone.utc).isoformat(),
                          passed=False, status="running", steps=[], completeAcceptance=False,
                          requiredStages=names, selectedStages=names, fullAcceptanceRequested=True,
                          runnerSHA256=digest(runner_path), executorSHA256=digest(Path(__file__).with_name("frozen_acceptance.py")),
                          evidenceScope=scope, macosWKWebViewChecked=False, physicalPrinterChecked=False,
                          coreSHA256=identities["dist/zugumi.js"], inputSHA256=identities,
                          runtimeArchiveSHA256=identities["runtimeArchive"], sourceCommit=source["commit"],
                          stageBaselines=baselines, resumeProtocol=protocol, resumeHistory=[])
            atomic_json(receipt, record)
            completed, frozen = [], {}
        active, log, executed = None, None, 0
        try:
            for stage in required[len(completed):]:
                require(unchanged_inputs(), "Acceptance inputs changed; start a fresh run")
                require(saved_inventory(output) == {**frozen, "acceptance.json": digest(receipt)},
                        "Earlier acceptance output changed; start a fresh run")
                active = dict(name=stage.name, status="running", exitCode=None,
                              log="logs/" + stage.name + ".log", baseline=baselines[stage.name])
                record["steps"].append(active)
                atomic_json(receipt, record)
                print("START", stage.name, flush=True)
                log = output / active["log"]
                with log.open("x") as stream:
                    result = subprocess.run([str(part) for part in stage.command], cwd=root,
                                            stdout=stream, stderr=subprocess.STDOUT, pass_fds=(lock_fd,))
                active.update(exitCode=result.returncode, logSHA256=digest(log))
                require(result.returncode == 0, stage.name + " failed with exit code " + str(result.returncode))
                require(unchanged_inputs(), "Acceptance inputs changed during " + stage.name)
                observed = saved_inventory(output)
                artifacts = {name: value for name, value in observed.items() if name != "acceptance.json"}
                require(all(artifacts.get(name) == value for name, value in frozen.items()),
                        "Earlier acceptance output changed during " + stage.name)
                new_files = {name: value for name, value in artifacts.items() if name not in frozen}
                require(all(owns(name, output_scopes(stage, output)) for name in new_files), "Stage produced undeclared output")
                active["artifactsSHA256"] = artifact_identity(output, stage.artifact)
                validate_receipt(stage, output, identities, baselines[stage.name])
                require(unchanged_inputs() and saved_inventory(output) == observed, "Inputs or outputs changed during stage validation")
                active.update(filesSHA256=new_files, status="passed")
                frozen = artifacts
                atomic_json(receipt, record)
                print("PASS", stage.name, flush=True)
                executed += 1
                if max_stages is not None and executed >= max_stages and len(record["steps"]) < len(required):
                    record.update(status="paused", pausedAt=datetime.now(timezone.utc).isoformat())
                    atomic_json(receipt, record)
                    print("PAUSED", len(record["steps"]), "of", len(required), "stages; resume the same full plan", flush=True)
                    return PAUSED_EXIT_CODE
            require(unchanged_inputs(), "Acceptance inputs changed before completion")
            record.update(passed=True, status="passed", completeAcceptance=True, finishedAt=datetime.now(timezone.utc).isoformat())
            atomic_json(receipt, record)
            return 0
        except (Exception, KeyboardInterrupt) as error:
            message = f"{type(error).__name__}: {error}"
            record.update(passed=False, completeAcceptance=False, error=message,
                          status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                          finishedAt=datetime.now(timezone.utc).isoformat())
            if active is not None and active["status"] == "running":
                active.update(status="failed", error=message)
                if log and log.is_file():
                    active["logSHA256"] = digest(log)
            atomic_json(receipt, record)
            print("FAIL", message, flush=True)
            return 130 if isinstance(error, KeyboardInterrupt) else 1


def validate_completed_resume(record, root, release):
    """Read optional new metadata without weakening legacy full acceptance.

The recorded command paths are reconstructed from the current source's stage
builder. Restored evidence can live elsewhere; its original execution paths
remain part of the immutable protocol rather than being rewritten on restore.
"""
    if "resumeProtocol" not in record:
        require(release.VERSION not in ("0.1.0-rc.42", STABLE_VERSION), "Release requires its frozen full-plan protocol")
        require("resumeHistory" not in record, "Resume history has no protocol identity")
        return
    protocol_release(release.VERSION)
    protocol = record["resumeProtocol"]
    require(isinstance(protocol, dict), "Resume protocol must be an object")
    context = protocol.get("planContext")
    if release.VERSION == STABLE_VERSION:
        validate_v1_archives(context, record["inputSHA256"])
    else:
        validate_context_paths(context, release.VERSION)
    source_root, output = Path(context["source"]), Path(context["output"])
    require(source_root != output and source_root not in output.parents, "Resume evidence was written inside source")
    controls = context["distributions"]
    roles = {"previous", *release.HISTORICAL_CORES, *getattr(release, "ADDITIONAL_BASELINES", {})}
    require(isinstance(controls, dict) and set(controls) == roles, "Resume baseline path roles differ")
    require(all(isinstance(path, str) and Path(path).is_absolute() and str(Path(path)) == path
                and ".." not in Path(path).parts for path in controls.values()), "Resume baseline path is invalid")
    host_archive = (Path(context["hostRuntime"]),) if release.VERSION == STABLE_VERSION else ()
    templates = list(release.stages({role: Path(path) for role, path in controls.items()}, output,
                                    release.ENGINES, Path(context["runtime"]), Path(context["catalogue"]), *host_archive))
    current_root = str(getattr(release, "ROOT", root))
    required = []
    for stage in templates:
        command = []
        for index, part in enumerate(stage.command):
            part = str(part)
            if index == 0:
                part = context["python"]
            elif part == current_root or part.startswith(current_root + "/"):
                part = context["source"] + part[len(current_root):]
            command.append(part)
        required.append(type(stage)(stage.name, tuple(command), stage.artifact, stage.baseline))
    completed, active, _files = validate_resume_record(record, required, output, record["inputSHA256"],
                                                     plan_context=context, expected_version=release.VERSION)
    require(active is None and len(completed) == len(required), "Resumed acceptance is incomplete")
    environment = protocol["environment"]
    require(type(environment.get("schemaVersion")) is int and environment["schemaVersion"] == 1 and type(environment.get("browserTimeoutMs")) is int
            and environment["browserTimeoutMs"] > 0, "Resume execution environment is incomplete")
    lock = json.loads((root / "scripts/browser-lock.json").read_text())
    browsers = environment.get("browsers")
    require(isinstance(browsers, dict) and set(browsers) == set(release.ENGINES), "Resume browser inventory differs")
    for engine, row in browsers.items():
        require(isinstance(row, dict) and checksum(row.get("executableSHA256")), "Resume browser executable identity is missing")
        package = row.get("distribution", {})
        require(type(package.get("files")) is int and package["files"] > 0 and checksum(package.get("filesSHA256")),
                "Resume browser distribution identity is missing")
        metadata = row.get("metadata", {})
        require(metadata.get("engine") == engine and all(metadata.get(key) == lock[key]
                for key in (engine, "playwrightPython", "pillowPython")), "Resume browser version differs")
        fonts = metadata.get("fonts", {})
        require(isinstance(fonts, dict) and set(fonts) == set(lock["fonts"]), "Resume Japanese fonts differ")
        for family, expected in lock["fonts"].items():
            face = fonts[family]
            require(isinstance(face, dict) and face.get("family") == family and face.get("sha256") == expected
                    and all(face.get(key) == value for key, value in lock["fontFaces"][family].items()),
                    "Resume Japanese font face differs")
    python = environment.get("python", {})
    require(checksum(python.get("executableSHA256")) and isinstance(python.get("version"), str)
            and isinstance(python.get("implementation"), str), "Resume Python identity is missing")
    tools = environment.get("tools")
    require(isinstance(tools, dict) and set(tools) == {"bun", "fc-match"}
            and all(isinstance(row, dict) and isinstance(row.get("version"), str) and checksum(row.get("sha256"))
                    for row in tools.values()), "Resume executable tools are missing")
    packages = environment.get("packages")
    require(isinstance(packages, dict) and set(packages) == {"playwright", "Pillow"}, "Resume Python packages are missing")
    for name, pin in (("playwright", "playwrightPython"), ("Pillow", "pillowPython")):
        package = packages[name]
        require(isinstance(package, dict) and package.get("version") == lock[pin]
                and type(package.get("files")) is int and package["files"] > 0 and checksum(package.get("filesSHA256")),
                "Resume Python package distribution differs")
    require(isinstance(environment.get("settings"), dict) and isinstance(environment.get("platform"), dict)
            and isinstance(environment.get("libraryOverrides"), list), "Resume semantic environment is missing")
    for package in environment["libraryOverrides"]:
        require(isinstance(package, dict) and type(package.get("files")) is int and package["files"] > 0
                and checksum(package.get("filesSHA256")), "Resume library override identity is missing")
    # Source archives without Git still retain source-file equality in the
    # original reader. When object history exists, also verify the recorded tree.
    if (root / ".git").exists():
        require(not any(name in os.environ for name in GIT_OVERRIDES), "Git environment overrides are not allowed")
        source = protocol["source"]
        commit = subprocess.check_output(["git", "-C", str(root), "cat-file", "-p", source["commit"]], text=True,
                                         env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        require(commit.splitlines()[0] == "tree " + source["tree"], "Resume source commit tree differs")
