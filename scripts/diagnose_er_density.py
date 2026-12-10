"""Capture one ER density diagnostic without authorizing release acceptance.

The existing producer remains responsible for rendering and semantic checks.
This wrapper retains native browser stderr, exact inputs, strict environment
fingerprints and bounded host-resource observations even when that producer
fails. It never retries a failed browser or resumes an acceptance prefix.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import traceback

from frozen_acceptance import require_assertions_enabled
from frozen_acceptance_resume import atomic_json, plain_path
import reproduce_rc40 as release

ROOT = Path(__file__).resolve().parents[1]
SHIPPING_FILES = ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js")
RC39_JS = {
    "zugumi.js": release.BASELINE_CORE,
    "index.js": "f0aac092d311941db3ac13d764595e7d9c1bde19bcee1a7b0297760811a353bd",
    "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
    "surimono-bridge.js": "8bc0e00fb962a86ead0dafeae7a45430f6b1428a4959845a68efe1539a30db29",
}
ENVIRONMENT_COMMAND = (
    "import json,sys; from pathlib import Path; "
    "sys.path.insert(0, str(Path(sys.argv[1])/'scripts')); "
    "from acceptance_environment import execution_environment; "
    "Path(sys.argv[2]).write_text(json.dumps(execution_environment(),sort_keys=True,indent=2)+'\\n')"
)


class DiagnosticDeadlineExceeded(TimeoutError):
    """The diagnostic deadline expired; cleanup may have secondary failures."""


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    atomic_json(path, value)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def input_identity(previous_dist):
    paths = {"source/" + name: path for name, path in release.source_input_paths().items()}
    paths["source/package.json"] = ROOT / "package.json"
    for role, directory in (("candidate", ROOT / "dist"), ("rc39", previous_dist)):
        for name in SHIPPING_FILES:
            paths[role + "/" + name] = directory / name
    result = {name: digest(path) for name, path in sorted(paths.items())}
    for name, expected in RC39_JS.items():
        if result["rc39/" + name] != expected:
            raise ValueError("The exact accepted RC39 input is required: " + name)
    return result


def git_identity():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    status = git("status", "--porcelain=v1", "--untracked-files=all")
    return {
        "head": git("rev-parse", "HEAD"), "tree": git("rev-parse", "HEAD^{tree}"),
        "clean": not status, "changedEntries": len(status.splitlines()),
        "statusSHA256": hashlib.sha256(status.encode()).hexdigest(),
        "qualification": "HEAD identifies exact diagnostic source only when clean; input hashes always bind the actual measured files.",
    }


def expected_producer_inputs(target_only):
    """Bind the producer's exact measurement closure, not a receipt-chosen subset."""
    tests_path = str(ROOT / "tests")
    if tests_path not in sys.path:
        sys.path.append(tests_path)
    from er_evidence_inputs import er_input_hashes
    from inspect_er_comment_density import cases
    return er_input_hashes(ROOT, [case["sourceFile"] for case in cases(target_only)])


def resource_snapshot(output):
    """Observe shared-host capacity; unavailable counters never mean zero."""
    result = {"at": utc_now(), "scope": "shared host; not attributable to this producer alone"}
    memory = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            name, value = line.split(":", 1)
            if name in ("MemAvailable", "MemFree", "MemTotal", "Shmem", "SwapFree"):
                memory[name + "Bytes"] = int(value.split()[0]) * 1024
    except (OSError, ValueError) as error:
        memory["unavailable"] = type(error).__name__
    result["memory"] = memory
    disks = {}
    for name, path in (("output", output), ("temporary", Path(tempfile.gettempdir())), ("sharedMemory", Path("/dev/shm"))):
        try:
            stat = os.statvfs(path)
            disks[name] = {"availableBytes": stat.f_bavail * stat.f_frsize,
                           "totalBytes": stat.f_blocks * stat.f_frsize, "availableInodes": stat.f_favail}
        except (OSError, AttributeError) as error:
            disks[name] = {"unavailable": type(error).__name__}
    result["filesystems"] = disks
    cgroup = {}
    for name in ("memory.current", "memory.max", "memory.events", "memory.pressure", "pids.current", "pids.max"):
        try:
            cgroup[name] = Path("/sys/fs/cgroup", name).read_text().strip()
        except OSError:
            cgroup[name] = None
    result["cgroup"] = cgroup
    return result


def stop_process(process):
    """Stop only the new process group owned by this diagnostic invocation."""
    def send(sig):
        try:
            if os.name == "posix":
                os.killpg(process.pid, sig)
            elif sig == signal.SIGTERM:
                process.terminate()
            else:
                process.kill()
        except ProcessLookupError:
            pass
    send(signal.SIGTERM)
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    # The producer may have exited before its browser descendants. The group
    # belongs to this invocation, so also finish those descendants on timeout.
    send(signal.SIGKILL)
    process.wait(timeout=5)


def run_process(command, *, output, label, timeout_seconds, environment):
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("Diagnostic deadline must be finite and positive")
    log = output / (label + ".log")
    samples = output / (label + "-resources.jsonl")
    started, clock = utc_now(), time.monotonic()
    reason, exit_code, process, failure = None, None, None, None
    cleanup_attempted = False
    with log.open("xb") as stream, samples.open("x") as observations:
        try:
            process = subprocess.Popen(
                [str(part) for part in command], cwd=ROOT, env=environment,
                stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
            )
            while True:
                observations.write(json.dumps(resource_snapshot(output)) + "\n")
                observations.flush()
                remaining = timeout_seconds - (time.monotonic() - clock)
                if remaining <= 0:
                    reason, exit_code = "diagnostic-deadline", 124
                    cleanup_attempted = True
                    try:
                        stop_process(process)
                    except BaseException as cleanup_failure:
                        deadline = DiagnosticDeadlineExceeded("Diagnostic deadline expired after " + str(timeout_seconds) + " seconds")
                        deadline.add_note("Failed to stop diagnostic process: " + str(cleanup_failure))
                        raise deadline from cleanup_failure
                    break
                try:
                    exit_code = process.wait(timeout=min(1, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException as error:
            failure = error
            if process is not None and not cleanup_attempted:
                try:
                    stop_process(process)
                except BaseException as cleanup_failure:
                    error.add_note("Failed to stop diagnostic process: " + str(cleanup_failure))
            raise
        finally:
            try:
                observations.write(json.dumps(resource_snapshot(output)) + "\n")
            except Exception as sampling_failure:
                if failure is None:
                    raise
                failure.add_note("Could not record final resource sample: " + str(sampling_failure))
    return {
        "label": label, "command": [str(part) for part in command], "startedAt": started,
        "finishedAt": utc_now(), "durationSeconds": time.monotonic() - clock,
        "exitCode": exit_code, "processReturnCode": process.returncode,
        "terminationReason": reason, "logFile": log.name, "logSHA256": digest(log),
        "resourceFile": samples.name, "resourceSHA256": digest(samples),
    }


def producer_command(browser, previous_dist, output, target_only):
    command = [sys.executable, ROOT / "tests/inspect_er_comment_density.py", "--browser", browser,
               "--previous-dist", previous_dist, "--dist", ROOT / "dist", "--output", output / "producer"]
    if target_only:
        command.append("--target-only")
    return command


def run(args):
    require_assertions_enabled()
    plain_path(args.output)
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Diagnostic evidence must stay outside source")
    if output.exists():
        raise ValueError("Choose a fresh diagnostic output; existing evidence is never overwritten")
    output.mkdir(parents=True)
    record = {"kind": "er-density-execution-diagnostic", "schemaVersion": 1,
              "startedAt": utc_now(), "status": "preparing", "passed": False,
              "completeAcceptance": False, "acceptedStageContribution": 0,
              "browser": args.browser, "targetOnly": args.target_only, "steps": [],
              "inputsUnchanged": None, "environmentUnchanged": None, "gitUnchanged": None,
              "scope": "One standalone diagnostic. No acceptance prefix, automatic retry or failure-cause inference."}
    receipt = output / "diagnostic.json"
    write_json(receipt, record)
    environment = dict(os.environ)
    environment["DEBUG"] = ",".join(filter(None, (environment.get("DEBUG"), "pw:browser")))
    result_exit, before, active, primary_error = 1, None, None, None
    try:
        record["source"] = git_identity()
        before = input_identity(args.previous_dist.resolve())
        producer_inputs = expected_producer_inputs(args.target_only)
        if not producer_inputs or any(before.get("source/" + name) != checksum
                                      for name, checksum in producer_inputs.items()):
            raise ValueError("Producer input closure differs from the diagnostic source snapshot")
        write_json(output / "inputs-before.json", before)
        record.update(inputCount=len(before), inputIdentitySHA256=digest(output / "inputs-before.json"))
        write_json(receipt, record)
        phases = [
            ("environment-before", [sys.executable, "-c", ENVIRONMENT_COMMAND, ROOT, output / "environment-before.json"], 180),
            ("producer", producer_command(args.browser, args.previous_dist.resolve(), output, args.target_only), args.max_seconds),
            ("environment-after", [sys.executable, "-c", ENVIRONMENT_COMMAND, ROOT, output / "environment-after.json"], 180),
        ]
        for label, command, deadline in phases:
            record.update(status="running", activePhase=label)
            active = {"label": label, "command": [str(part) for part in command], "status": "running"}
            record["steps"].append(active)
            write_json(receipt, record)
            print("START", label, flush=True)
            step = run_process(command, output=output, label=label, timeout_seconds=deadline, environment=environment)
            active.update(step, status="failed" if step["exitCode"] else "passed")
            write_json(receipt, record)
            if step["exitCode"]:
                result_exit = step["exitCode"] if step["exitCode"] > 0 else 1
                if step.get("terminationReason") == "operator-interruption":
                    raise KeyboardInterrupt("Operator interrupted " + label)
                raise RuntimeError(label + " failed with exit code " + str(step["exitCode"]))
            print("PASS", label, flush=True)
        after = input_identity(args.previous_dist.resolve())
        write_json(output / "inputs-after.json", after)
        record["inputsUnchanged"] = before == after
        record["environmentUnchanged"] = (
            json.loads((output / "environment-before.json").read_text()) ==
            json.loads((output / "environment-after.json").read_text())
        )
        producer = output / "producer" / ("er-comment-density-" + args.browser + ".json")
        result = json.loads(producer.read_text())
        strict_metadata = json.loads((output / "environment-before.json").read_text())["browsers"][args.browser]["metadata"]
        record["producerReceipt"] = {"path": producer.relative_to(output).as_posix(), "sha256": digest(producer),
                                     "conditions": result.get("conditions"), "directControls": len(result.get("directControls", {}))}
        expected_conditions = 1 if args.target_only else 11
        if (result.get("kind") != "er-comment-density-comparison" or
                result.get("version") != json.loads((ROOT / "package.json").read_text())["version"] or
                result.get("baselineVersion") != release.BASELINE_VERSION or
                result.get("passed") is not True or type(result.get("conditions")) is not int or
                result.get("conditions") != expected_conditions or
                result.get("targetOnly") is not args.target_only or
                result.get("coreSHA256") != before["candidate/zugumi.js"] or
                result.get("moduleSHA256") != before["candidate/index.js"] or
                result.get("baselineCoreSHA256") != RC39_JS["zugumi.js"] or
                result.get("baselineModuleSHA256") != RC39_JS["index.js"] or
                result.get("producerSHA256") != before["source/tests/inspect_er_comment_density.py"] or
                result.get("inputSHA256") != producer_inputs or
                len(result.get("directControls", {})) != (0 if args.target_only else 32) or
                any(result.get(name) != [] for name in ("failures", "pageErrors", "externalRequests")) or
                result.get("strictEnvironment") is not True or
                result.get("browser") != strict_metadata or strict_metadata.get("engine") != args.browser):
            raise ValueError("Producer receipt does not describe the requested strict diagnostic")
        if not record["inputsUnchanged"] or not record["environmentUnchanged"]:
            raise ValueError("Diagnostic inputs or environment changed during execution")
        record.update(status="passed", passed=True)
        result_exit = 0
    except (Exception, KeyboardInterrupt) as error:
        primary_error = error
        if active is not None and active["status"] == "running":
            active.update(status="failed", error=f"{type(error).__name__}: {error}")
            if isinstance(error, KeyboardInterrupt):
                active.update(status="interrupted", exitCode=130, terminationReason="operator-interruption")
        record.update(status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                      error=f"{type(error).__name__}: {error}")
        if isinstance(error, KeyboardInterrupt):
            result_exit = 130
        elif isinstance(error, DiagnosticDeadlineExceeded):
            result_exit = 124
            if active is not None:
                active.update(status="failed", exitCode=124, terminationReason="diagnostic-deadline")
        try:
            failure_log = output / "diagnostic-error.log"
            failure_log.write_text("".join(traceback.format_exception(error)))
            record["tracebackFile"] = failure_log.name
        except OSError as write_error:
            error.add_note("Could not persist diagnostic traceback: " + str(write_error))
            traceback.print_exception(error)
    finally:
        # A failed producer is still useful diagnostic evidence. Recheck its
        # inputs after failure, without launching or retrying another browser.
        if before is not None:
            try:
                after = input_identity(args.previous_dist.resolve())
                write_json(output / "inputs-after.json", after)
                record["inputsUnchanged"] = before == after
                record["sourceAfter"] = git_identity()
                record["gitUnchanged"] = record["source"] == record["sourceAfter"]
                if not record["inputsUnchanged"] or not record["gitUnchanged"]:
                    if record["passed"]:
                        record.update(status="failed", passed=False, error="Diagnostic source or inputs changed during execution")
                        result_exit = 1
            except Exception as error:
                record["finalInputCheckError"] = f"{type(error).__name__}: {error}"
                if record["passed"]:
                    record.update(status="failed", passed=False)
                    result_exit = 1
        try:
            record["evidenceFiles"] = {
                path.name: {"bytes": path.stat().st_size, "sha256": digest(path)}
                for path in sorted(output.iterdir()) if path.is_file() and path != receipt
            }
        except OSError as error:
            record["evidenceHashError"] = f"{type(error).__name__}: {error}"
            if record["passed"]:
                record.update(status="failed", passed=False)
                result_exit = 1
        record.update(activePhase=None, finishedAt=utc_now())
        try:
            write_json(receipt, record)
        except OSError as error:
            # Atomic replacement keeps the preceding valid checkpoint. A disk
            # failure must not replace an earlier diagnostic exception or turn
            # an unrecorded success into a successful command exit.
            record.update(status="failed", passed=False)
            result_exit = result_exit or 1
            if primary_error is not None:
                primary_error.add_note("Could not finalize diagnostic receipt: " + str(error))
                traceback.print_exception(primary_error)
            else:
                traceback.print_exception(error)
        print(json.dumps({key: record[key] for key in ("status", "passed", "completeAcceptance", "acceptedStageContribution")}), flush=True)
    return result_exit


def positive_seconds(value):
    try:
        result = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a finite positive number of seconds") from error
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("Use a finite positive number of seconds")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="webkit")
    parser.add_argument("--previous-dist", required=True, type=Path, help="Exact accepted RC39 distribution")
    parser.add_argument("--output", required=True, type=Path, help="Fresh directory outside the source checkout")
    parser.add_argument("--target-only", action="store_true", help="Run the producer's single reduced-A5 case")
    parser.add_argument("--max-seconds", type=positive_seconds, default=600,
                        help="Producer process deadline; no browser timeout or rendering setting is changed")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
