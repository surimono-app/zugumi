#!/usr/bin/env python3
"""Observe one real diagnostic deadline, preserving ownership and failure data.

Default execution is read-only preflight. --execute launches the published
diagnostic exactly once. No browser retry or source modification is performed.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import traceback

WORKSPACE = Path(__file__).resolve().parents[1]
EXPECTED_COMMIT = "1b03ebc851294c26ebe2e6ef7e059ce52c4a52ec"
EXPECTED_SCRIPT = "7dcf5579433f0a0e7d84b530fa507ef8a877c5e4748e70d597335c01195f7bfe"


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def proc_stat(pid):
    try:
        raw = Path("/proc", str(pid), "stat").read_text()
        tail = raw[raw.rindex(")") + 2:].split()
        return {"pid": int(pid), "state": tail[0], "ppid": int(tail[1]),
                "pgrp": int(tail[2]), "session": int(tail[3]), "starttime": int(tail[19])}
    except (OSError, ValueError, IndexError):
        return None


def token(row):
    return str(row["pid"]) + ":" + str(row["starttime"])


def process_table():
    # Non-owned processes contribute only PID ancestry/stat fields; their
    # command lines, environment, descriptors and executable paths are not read.
    table = {}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            row = proc_stat(int(entry.name))
            if row is not None:
                table[row["pid"]] = row
    return table


def owned_description(row):
    pid = row["pid"]
    try:
        command = Path("/proc", str(pid), "cmdline").read_bytes().split(b"\0")
        command = [value.decode(errors="replace") for value in command if value]
    except OSError:
        command = []
    try:
        executable = os.readlink(Path("/proc", str(pid), "exe"))
    except OSError:
        executable = None
    latest = proc_stat(pid)
    if latest is None or token(latest) != token(row):
        return None
    return {"command": command, "executable": executable}


def set_subreaper():
    # Only this observer becomes the adoptive parent of its own orphaned
    # descendants. This does not change other process trees or process groups.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "PR_SET_CHILD_SUBREAPER failed")
    value = ctypes.c_int()
    if libc.prctl(37, ctypes.byref(value), 0, 0, 0) != 0 or value.value != 1:
        raise RuntimeError("Child subreaper was not enabled")


class OwnershipTracker:
    def __init__(self, wrapper, diagnostic_output, journal):
        self.wrapper = wrapper
        self.observer_pid = os.getpid()
        self.diagnostic_output = diagnostic_output
        self.journal = journal
        self.records = {}
        self.events = []
        self.root = proc_stat(wrapper.pid)
        if self.root is None:
            raise RuntimeError("Wrapper exited before its identity could be observed")
        self._add(self.root, "spawned-wrapper", "preparing")

    def event(self, value):
        value = {"atUTC": now(), "monotonicSeconds": time.monotonic(), **value}
        self.events.append(value)
        self.journal.write(json.dumps(value) + "\n")
        self.journal.flush()

    def phase(self):
        try:
            return json.loads((self.diagnostic_output / "diagnostic.json").read_text()).get("activePhase")
        except (OSError, ValueError):
            return None

    def _add(self, row, ownership, phase):
        description = owned_description(row)
        if description is None:
            return False
        self.records[token(row)] = {
            **row, **description, "ownership": ownership,
            "firstObservedPhase": phase, "firstObservedAtUTC": now(),
            "lastObserved": row, "observedProcessGroups": [row["pgrp"]],
        }
        self.event({"event": "owned-process-observed", "identity": token(row), **row, "ownership": ownership, "phase": phase})
        return True

    def scan(self):
        table = process_table()
        phase = self.phase()
        current = {pid: row for pid, row in table.items() if token(row) in self.records}
        while True:
            added = False
            for pid, row in table.items():
                if pid in current:
                    continue
                if row["ppid"] == self.observer_pid:
                    relation = "adopted-owned-descendant-by-dedicated-subreaper"
                elif row["ppid"] in current:
                    relation = "child-of-" + token(current[row["ppid"]])
                else:
                    continue
                if self._add(row, relation, phase):
                    current[pid] = row
                    added = True
            if not added:
                break
        for row in current.values():
            record = self.records[token(row)]
            prior = record["lastObserved"]
            if prior != row:
                self.event({"event": "owned-process-state", "identity": token(row), **row, "phase": phase})
            record["lastObserved"] = row
            if row["pgrp"] not in record["observedProcessGroups"]:
                record["observedProcessGroups"].append(row["pgrp"])
            if row["ppid"] == self.observer_pid and row["pid"] != self.wrapper.pid:
                try:
                    waited, status = os.waitpid(row["pid"], os.WNOHANG)
                except ChildProcessError:
                    waited = 0
                if waited:
                    record["reapedWaitStatus"] = status
                    self.event({"event": "owned-adopted-process-reaped", "identity": token(row), "waitStatus": status})
        return self.live()

    def live(self):
        result = []
        for identity, record in self.records.items():
            row = proc_stat(record["pid"])
            if row is not None and token(row) == identity and row["state"] not in ("Z", "X"):
                result.append(row)
        return result

    def signal_owned(self, row, sig):
        identity = token(row)
        if identity not in self.records:
            raise ValueError("Refusing to signal an unowned process")
        current = proc_stat(row["pid"])
        if current is None or token(current) != identity or current["state"] in ("Z", "X"):
            return
        try:
            descriptor = os.pidfd_open(row["pid"])
        except ProcessLookupError:
            return
        try:
            current = proc_stat(row["pid"])
            if current is None or token(current) != identity:
                return
            signal.pidfd_send_signal(descriptor, sig, None, 0)
            self.event({"event": "observer-owned-cleanup-signal", "identity": identity, "signal": sig})
        except ProcessLookupError:
            pass
        finally:
            os.close(descriptor)

    def cleanup_survivors(self):
        # Cleanup happens only after the unassisted observation window has
        # closed. Its use makes the observation fail, never hides a survivor.
        for sig, interval in ((signal.SIGTERM, 1.0), (signal.SIGKILL, 1.0)):
            self.scan()
            for row in sorted(self.live(), key=lambda item: item["pid"] == self.wrapper.pid):
                self.signal_owned(row, sig)
            until = time.monotonic() + interval
            while time.monotonic() < until:
                self.scan()
                if not self.live():
                    return
                time.sleep(0.05)


def preflight(args):
    source = args.source.resolve()
    script = source / "scripts/diagnose_er_density.py"
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=source, text=True)
    if head != EXPECTED_COMMIT or status or digest(script) != EXPECTED_SCRIPT:
        raise ValueError("Published diagnostic source identity does not match the frozen candidate")
    if args.output.exists() or args.output.resolve().is_relative_to(source):
        raise ValueError("Choose a fresh observation output outside source")
    if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
        raise RuntimeError("This observation requires Linux pidfd signals")
    package = Path(importlib.metadata.distribution("playwright").locate_file("playwright"))
    native = package / "driver/package/lib/coreBundle.js"
    command = [sys.executable, str(script), "--browser", args.browser,
               "--previous-dist", str(args.previous_dist.resolve()),
               "--output", str(args.output.resolve() / "diagnostic"),
               "--target-only", "--max-seconds", str(args.max_seconds)]
    return {"sourceCommit": head, "sourceClean": True, "diagnosticScriptSHA256": digest(script),
            "playwrightVersion": importlib.metadata.version("playwright"),
            "playwrightPythonTransportSHA256": digest(package / "_impl/_transport.py"),
            "playwrightCoreBundleSHA256": digest(native),
            "observerScriptSHA256": digest(Path(__file__)), "command": command,
            "engine": args.browser, "producerDeadlineSeconds": args.max_seconds,
            "unassistedPostExitObservationSeconds": 5.0,
            "watchdogSeconds": 240.0, "pollIntervalSeconds": 0.05,
            "browserRunsPerformed": 0, "completeAcceptance": False, "acceptedStageContribution": 0}


def verify_failure(args, record, tracker):
    directory = args.output / "diagnostic"
    receipt_path = directory / "diagnostic.json"
    receipt = json.loads(receipt_path.read_text())
    before = json.loads((directory / "inputs-before.json").read_text())
    after = json.loads((directory / "inputs-after.json").read_text())
    log = (directory / "producer.log").read_text(errors="replace")
    producer_steps = [row for row in receipt["steps"] if row["label"] == "producer"]
    producer_processes = [row for row in tracker.records.values() if any(part.endswith("/tests/inspect_er_comment_density.py") for part in row["command"])]
    launched = [int(pid) for pid in re.findall(r"<launched> pid=(\d+)", log)]
    browser_records = [row for row in tracker.records.values() if row["pid"] in launched and row["firstObservedPhase"] == "producer"]
    groups = {row["pgrp"] for row in producer_processes}
    separate = [row for row in browser_records if row["pgrp"] not in groups]
    evidence = {path.name: {"sizeBytes": path.stat().st_size, "sha256": digest(path)} for path in sorted(directory.iterdir()) if path.is_file()}
    hashes_valid = all(name in evidence and value["sha256"] == evidence[name]["sha256"] and value["bytes"] == evidence[name]["sizeBytes"] for name, value in receipt.get("evidenceFiles", {}).items())
    checks = {
        "wrapperExit124": record["wrapperExitCode"] == 124,
        "failureReceiptPreserved": receipt.get("status") == "failed" and receipt.get("passed") is False,
        "singleProducerStep": len(producer_steps) == 1,
        "singleProducerProcessObserved": len(producer_processes) == 1,
        "producerDeadlinePreserved": len(producer_steps) == 1 and producer_steps[0].get("exitCode") == 124 and producer_steps[0].get("terminationReason") == "diagnostic-deadline",
        "nativeBrowserLaunchLogPreserved": "pw:browser" in log and bool(launched),
        "actualSeparateBrowserGroupObserved": bool(separate),
        "inputAfterPreservedAndExact": before == after and receipt.get("inputsUnchanged") is True,
        "gitUnchanged": receipt.get("gitUnchanged") is True,
        "failureTracebackPreserved": (directory / "diagnostic-error.log").is_file(),
        "producerResourceSamplesPreserved": (directory / "producer-resources.jsonl").stat().st_size > 0,
        "receiptEvidenceHashesExact": hashes_valid,
        "zeroAcceptanceContribution": receipt.get("completeAcceptance") is False and receipt.get("acceptedStageContribution") == 0,
        "noObserverCleanupNeeded": not record["observerCleanupNeeded"],
        "ownedDescendantsTerminatedWithinObservationWindow": not record["survivorsAfterUnassistedWindow"],
        "noObserverWatchdog": not record["watchdogExpired"],
    }
    record.update(checks=checks, diagnosticReceiptSHA256=digest(receipt_path), evidenceFiles=evidence,
                  producerProcessIdentities=[token(row) for row in producer_processes],
                  nativeLoggedBrowserLaunchPids=launched,
                  separatelyGroupedBrowserIdentities=[token(row) for row in separate],
                  observationPassed=all(checks.values()))


def execute(args, plan):
    args.output.mkdir(parents=True)
    atomic_json(args.output / "plan.json", plan)
    record = {"kind": "single-real-diagnostic-deadline-observation", "schemaVersion": 1,
              "startedAtUTC": now(), "plan": plan, "completeAcceptance": False,
              "acceptedStageContribution": 0, "automaticRetry": False, "observationPassed": False,
              "watchdogExpired": False, "observerCleanupNeeded": False,
              "limitation": "One observed deadline does not guarantee termination of all possible detached browser descendants or explain a historical native crash."}
    tracker, wrapper, first_exit, error = None, None, None, None
    start = time.monotonic()
    set_subreaper()
    with (args.output / "wrapper-console.log").open("xb") as console, (args.output / "ownership-events.jsonl").open("x") as journal:
        try:
            wrapper = subprocess.Popen(plan["command"], cwd=args.source, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), stdout=console, stderr=subprocess.STDOUT, start_new_session=True)
            tracker = OwnershipTracker(wrapper, args.output / "diagnostic", journal)
            while True:
                alive = tracker.scan()
                exit_code = wrapper.poll()
                if exit_code is not None:
                    if first_exit is None:
                        first_exit = time.monotonic()
                        record["wrapperExitCode"] = exit_code
                        record["ownedLiveAtWrapperExit"] = alive
                        tracker.event({"event": "wrapper-exit-observed", "exitCode": exit_code, "ownedLive": alive})
                    if time.monotonic() - first_exit >= 5.0:
                        break
                if time.monotonic() - start > 240.0:
                    record["watchdogExpired"] = True
                    record["wrapperExitCode"] = exit_code
                    break
                time.sleep(0.05)
            record["survivorsAfterUnassistedWindow"] = tracker.scan()
            if record["survivorsAfterUnassistedWindow"]:
                record["observerCleanupNeeded"] = True
                tracker.cleanup_survivors()
            if wrapper.poll() is None:
                wrapper.wait(timeout=2)
            tracker.scan()
            record["survivorsAfterObserverCleanup"] = tracker.live()
            verify_failure(args, record, tracker)
        except BaseException as failure:
            error = failure
            record["error"] = "".join(traceback.format_exception(failure))
            if tracker is not None and tracker.live():
                record["observerCleanupNeeded"] = True
                tracker.cleanup_survivors()
        finally:
            if tracker is not None:
                record["ownedProcesses"] = list(tracker.records.values())
                record["ownershipEventCount"] = len(tracker.events)
                record["remainingOwnedLiveProcesses"] = tracker.live()
                record["observationPassed"] = record["observationPassed"] and not record["remainingOwnedLiveProcesses"]
            record.update(finishedAtUTC=now(), durationSeconds=time.monotonic() - start)
            atomic_json(args.output / "observation.json", record)
    print(json.dumps({key: record.get(key) for key in ("observationPassed", "wrapperExitCode", "durationSeconds", "observerCleanupNeeded", "watchdogExpired", "checks", "error")}), flush=True)
    if error is not None:
        raise error
    return 0 if record["observationPassed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=WORKSPACE / "zugumi-source")
    parser.add_argument("--previous-dist", type=Path, default=WORKSPACE / "reference-rc39/dist")
    parser.add_argument("--output", type=Path, default=WORKSPACE / "results/deadline-contract-webkit-observation")
    parser.add_argument("--browser", choices=("webkit", "chromium"), default="webkit")
    parser.add_argument("--max-seconds", type=float, default=5.0)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    args.source, args.output = args.source.resolve(), args.output.resolve()
    if not 0 < args.max_seconds <= 30:
        parser.error("Use a short positive diagnostic deadline at most 30 seconds")
    plan = preflight(args)
    if not args.execute:
        print(json.dumps({"preflight": "ready", **plan}, indent=2))
        return 0
    return execute(args, plan)


if __name__ == "__main__":
    raise SystemExit(main())
