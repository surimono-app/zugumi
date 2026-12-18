"""Run a release's explicit browser stages without mixing inputs or evidence.

Release modules supply their pinned baselines and commands. This executor owns
fresh output directories, frozen source/build inputs, stage receipts and all
produced files, so a partial run cannot acquire complete acceptance.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys

from reproduce_rc28 import digest, input_hashes, write_receipt
from reproduce_rc29 import optional_source_commit
from reproduce_rc34 import artifact_identity


STABLE_VERSION = "1.0.0"


def release_key(version):
    """Name only releases served by this frozen executor and final reader."""
    if version == STABLE_VERSION:
        return "v1"
    for number in range(35, 43):
        if version == f"0.1.0-rc.{number}":
            return f"rc{number}"
    raise ValueError("Unsupported frozen acceptance release")


def require_assertions_enabled():
    """Focused producers use assertions for their semantic acceptance checks."""
    if sys.flags.optimize or os.environ.get("PYTHONOPTIMIZE", "") not in ("", "0"):
        raise ValueError("Run acceptance without Python optimization; semantic assertions must stay enabled")


def output_hashes(output, receipt):
    """Include saved SVGs, measurements and logs, not only top-level JSON."""
    result = {}
    for path in sorted(output.rglob("*")):
        if path == receipt or path == receipt.with_suffix(".json.tmp"):
            continue
        if path.is_symlink():
            raise ValueError("Acceptance output contains a symbolic link")
        if path.is_file():
            result[path.relative_to(output).as_posix()] = digest(path)
    return result


def run_frozen_acceptance(*, root, version, previous_version, previous_core,
                          runner_path, output, required, selected, full_requested,
                          prepare_inputs, source_paths, baseline_for, validate_receipt, scope,
                          resumable=False, resume=False, max_stages=None, plan_context=None):
    """Execute a bounded plan and preserve failures in their own directory."""
    if resumable:
        from acceptance_environment import execution_environment
        from frozen_acceptance_resume import run_resumable_acceptance
        return run_resumable_acceptance(
            root=root, version=version, previous_version=previous_version, previous_core=previous_core,
            runner_path=runner_path, output=output, required=required, selected=selected,
            full_requested=full_requested, prepare_inputs=prepare_inputs, source_paths=source_paths,
            baseline_for=baseline_for, validate_receipt=validate_receipt, scope=scope,
            environment_fingerprint=execution_environment, plan_context=plan_context,
            resume=resume, max_stages=max_stages,
        )
    if resume or max_stages is not None:
        raise ValueError("Resume and execution bounds require a supported full resumable release protocol")
    release = release_key(version)
    if version == STABLE_VERSION and full_requested:
        raise ValueError("Full v1 acceptance requires the resumable protocol")
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory; existing evidence is never overwritten")
    output = output.resolve()
    output.mkdir(parents=True)
    (output / "logs").mkdir()
    receipt = output / "acceptance.json"
    required_names = [stage.name for stage in required]
    record = dict(
        kind=release + "-browser-acceptance",
        version=version, baselineVersion=previous_version,
        baselineCoreSHA256=previous_core,
        startedAt=datetime.now(timezone.utc).isoformat(),
        passed=False, status="preparing", steps=[], completeAcceptance=False,
        requiredStages=required_names, selectedStages=[stage.name for stage in selected],
        fullAcceptanceRequested=full_requested, runnerSHA256=digest(runner_path),
        executorSHA256=digest(Path(__file__)), evidenceScope=scope,
        macosWKWebViewChecked=False, physicalPrinterChecked=False,
    )
    write_receipt(receipt, record)
    active, log = None, None
    try:
        require_assertions_enabled()
        if not selected:
            raise ValueError("Unknown acceptance stage")
        if len(required_names) != len(set(required_names)):
            raise ValueError("Acceptance stage names must be unique")
        if len({stage.artifact for stage in required}) != len(required):
            raise ValueError("Every acceptance stage needs its own receipt")
        if any(stage.name not in required_names for stage in selected):
            raise ValueError("Selected stage is absent from the required plan")
        paths, identities = prepare_inputs()
        if version == STABLE_VERSION:
            from frozen_acceptance_resume import validate_v1_archives
            validate_v1_archives(plan_context, identities, paths)
        sources = source_paths()
        paths.update(sources)
        identities.update(input_hashes(sources))
        source_names = set(sources)
        frozen_outputs = {}

        def unchanged_inputs():
            return source_names == set(source_paths()) and input_hashes(paths) == identities

        core = identities["dist/zugumi.js"]
        record.update(
            status="running", coreSHA256=core, inputSHA256=identities,
            runtimeArchiveSHA256=identities["runtimeArchive"],
            sourceCommit=optional_source_commit(root),
            stageBaselines={stage.name: baseline_for(stage.baseline, core) for stage in required},
        )
        write_receipt(receipt, record)
        for stage in selected:
            active = None
            if not unchanged_inputs() or output_hashes(output, receipt) != frozen_outputs:
                raise RuntimeError("Acceptance inputs or earlier output changed; start a new run")
            print("START", stage.name, flush=True)
            log = output / "logs" / (stage.name + ".log")
            active = dict(
                name=stage.name, status="running", exitCode=None,
                log=log.relative_to(output).as_posix(),
                baseline=record["stageBaselines"][stage.name],
            )
            record["steps"].append(active)
            write_receipt(receipt, record)
            with log.open("w") as stream:
                result = subprocess.run(
                    [str(part) for part in stage.command], cwd=root,
                    stdout=stream, stderr=subprocess.STDOUT,
                )
            active.update(exitCode=result.returncode, logSHA256=digest(log))
            if result.returncode:
                raise RuntimeError(stage.name + " failed with exit code " + str(result.returncode))
            if not unchanged_inputs():
                raise RuntimeError("Acceptance inputs changed during " + stage.name)
            artifacts = output_hashes(output, receipt)
            if any(artifacts.get(name) != value for name, value in frozen_outputs.items()):
                raise RuntimeError("Earlier acceptance output changed during " + stage.name)
            active["artifactsSHA256"] = artifact_identity(output, stage.artifact)
            validate_receipt(stage, output, identities, record["stageBaselines"][stage.name])
            active["filesSHA256"] = {
                name: value for name, value in artifacts.items() if name not in frozen_outputs
            }
            frozen_outputs = artifacts
            active["status"] = "passed"
            write_receipt(receipt, record)
            print("PASS", stage.name, flush=True)
        completed = [step["name"] for step in record["steps"] if step["status"] == "passed"]
        record.update(
            passed=True, status="passed", finishedAt=datetime.now(timezone.utc).isoformat(),
            completeAcceptance=full_requested and completed == required_names,
        )
        write_receipt(receipt, record)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        message = f"{type(error).__name__}: {error}"
        record.update(
            passed=False, status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
            error=message, finishedAt=datetime.now(timezone.utc).isoformat(),
        )
        if active is not None and active["status"] == "running":
            active.update(status="failed", error=message)
            if log and log.exists():
                active["logSHA256"] = digest(log)
        write_receipt(receipt, record)
        print("FAIL", message, flush=True)
        if log and log.exists():
            print("\n".join(log.read_text().splitlines()[-24:]), flush=True)
        return 130 if isinstance(error, KeyboardInterrupt) else 1
