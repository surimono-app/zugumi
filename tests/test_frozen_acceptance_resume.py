"""Independent interruption controls for the frozen acceptance executor.

The producers below write fictional receipts and tiny text artifacts. They do
not run a browser and their passes are not product acceptance evidence.
"""

from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import frozen_acceptance_resume as executor
from reproduce_rc34 import Stage


class Fixture:
    """A real file closure with an independently checked fictional producer."""

    def __init__(self, parent, count=3):
        self.root = parent / "source"
        self.output = parent / "acceptance"
        self.root.mkdir()
        self.inputs = {
            "dist/zugumi.js": self.write(self.root / "dist/zugumi.js", "fictional runtime\n"),
            "runtimeArchive": self.write(parent / "runtime.zip", "fictional archive\n"),
        }
        self.sources = {
            "src/fixture.ts": self.write(self.root / "src/fixture.ts", "fictional source\n"),
            "scripts/fixture.py": self.write(self.root / "scripts/fixture.py", "fictional runner\n"),
        }
        self.runner = self.sources["scripts/fixture.py"]
        self.source = {"commit": "1" * 40, "tree": "2" * 40}
        self.environment = {"browser": "fictional-pinned-browser", "fontSHA256": "3" * 64}
        self.context = {"source": str(self.root), "output": str(self.output),
                        "python": str(Path(sys.executable).absolute())}
        self.stages = [Stage("stage-" + str(index),
                             ("fixture", "stage-" + str(index), "--output", self.output / ("family-" + str(index))),
                             "family-" + str(index) + "/receipt.json") for index in range(count)]
        self.executed = []
        self.validated = []
        self.action = None
        self.exclusive_output = False
        self.shared_output = False

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    @staticmethod
    def hashes(paths):
        return {name: sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}

    def prepare(self):
        return dict(self.inputs), self.hashes(self.inputs)

    def baseline(self, role, core):
        return {"role": role, "coreSHA256": core}

    def drawing(self, stage):
        name = "drawing-" + stage.name + ".svg" if self.shared_output else "drawing.svg"
        return (self.output / stage.artifact).parent / name

    def produce(self, command, *, cwd, stdout, stderr, pass_fds):
        name = command[1]
        stage = next(stage for stage in self.stages if stage.name == name)
        assert command == [str(part) for part in stage.command]
        assert cwd == self.root and stderr == subprocess.STDOUT
        assert len(pass_fds) == 1
        # The producer receives the same lock, and a concurrent caller cannot
        # obtain a different ownership token for this evidence directory.
        with unittest.TestCase().assertRaisesRegex(ValueError, "holds the acceptance lock"):
            with executor.execution_lock(self.output):
                pass
        self.executed.append(name)
        if self.exclusive_output:
            (self.output / stage.artifact).parent.mkdir(parents=True, exist_ok=False)
        self.write(self.output / stage.artifact,
                   json.dumps({"passed": True, "stage": name, "payload": "complete"}))
        self.write(self.drawing(stage), "fictional drawing " + name + "\n")
        stdout.write("fictional producer " + name + "\n")
        stdout.flush()
        if self.action is not None:
            result = self.action(stage)
            if result is not None:
                return subprocess.CompletedProcess(command, result)
        return subprocess.CompletedProcess(command, 0)

    def validate(self, stage, output, identities, baseline):
        data = json.loads((output / stage.artifact).read_text())
        if data != {"passed": True, "stage": stage.name, "payload": "complete"}:
            raise ValueError("Fictional receipt semantic validation failed")
        if self.drawing(stage).read_text() != "fictional drawing " + stage.name + "\n":
            raise ValueError("Fictional drawing content changed")
        if identities != self.hashes({**self.inputs, **self.sources}) or baseline != self.baseline(stage.baseline, identities["dist/zugumi.js"]):
            raise ValueError("Fictional source binding differs")
        self.validated.append(stage.name)

    def run(self, **overrides):
        arguments = dict(root=self.root, version="0.1.0-rc.40", previous_version="0.1.0-rc.39",
                         previous_core="4" * 64, runner_path=self.runner, output=self.output,
                         required=self.stages, selected=self.stages, full_requested=True,
                         prepare_inputs=self.prepare, source_paths=lambda: dict(self.sources),
                         baseline_for=self.baseline, validate_receipt=self.validate,
                         scope="fictional executor controls only",
                         environment_fingerprint=lambda: deepcopy(self.environment),
                         plan_context=deepcopy(self.context))
        arguments.update(overrides)
        with ExitStack() as stack:
            stack.enter_context(patch.object(executor, "committed_source", side_effect=lambda root: deepcopy(self.source)))
            stack.enter_context(patch.object(executor.subprocess, "run", side_effect=self.produce))
            stack.enter_context(redirect_stdout(io.StringIO()))
            return executor.run_resumable_acceptance(**arguments)

    @property
    def receipt(self):
        return self.output / "acceptance.json"

    def read(self):
        return json.loads(self.receipt.read_text())

    def amend(self, update):
        data = self.read()
        update(data)
        self.receipt.write_text(json.dumps(data, indent=2) + "\n")

    def paused(self):
        assert self.run(max_stages=1) == executor.PAUSED_EXIT_CODE
        return self.read()

    def interrupt_at_second(self, abrupt=False):
        def stop(stage):
            if stage == self.stages[1]:
                self.write((self.output / stage.artifact).parent / "unfinished.txt", "partial bytes retained\n")
                if abrupt:
                    raise SystemExit(97)
                raise KeyboardInterrupt("fictional interruption")
        self.action = stop
        if abrupt:
            with unittest.TestCase().assertRaises(SystemExit):
                self.run()
        else:
            assert self.run() == 130
        self.action = None
        return self.read()


class ResumableAcceptanceTests(unittest.TestCase):
    def fixture(self, count=3):
        directory = tempfile.TemporaryDirectory(prefix="zugumi-resume-unit-")
        self.addCleanup(directory.cleanup)
        return Fixture(Path(directory.name), count)

    def reject_unchanged(self, fixture, message=None, **overrides):
        before = fixture.receipt.read_bytes()
        calls = list(fixture.executed)
        with self.assertRaisesRegex(ValueError, message or ".+"):
            fixture.run(resume=True, **overrides)
        self.assertEqual(fixture.receipt.read_bytes(), before)
        self.assertEqual(fixture.executed, calls)

    def test_boundary_pause_resumes_remaining_plan_and_rereads_prefix(self):
        fixture = self.fixture()
        first = fixture.paused()
        self.assertEqual(first["status"], "paused")
        self.assertIs(first["passed"], False)
        self.assertIs(first["completeAcceptance"], False)
        self.assertEqual(fixture.executed, ["stage-0"])
        first_bytes = fixture.receipt.read_bytes()
        prefix_bytes = {name: (fixture.output / name).read_bytes() for name in first["steps"][0]["filesSHA256"]}
        fixture.validated.clear()
        self.assertEqual(fixture.run(resume=True), 0)
        final = fixture.read()
        self.assertEqual(final["status"], "passed")
        self.assertIs(final["passed"], True)
        self.assertIs(final["completeAcceptance"], True)
        self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-2"])
        self.assertEqual(fixture.validated, ["stage-0", "stage-1", "stage-2"])
        self.assertEqual(final["resumeProtocol"], first["resumeProtocol"])
        self.assertEqual(final["steps"][0], first["steps"][0])
        self.assertEqual({name: (fixture.output / name).read_bytes() for name in prefix_bytes}, prefix_bytes)
        event = final["resumeHistory"][0]
        self.assertEqual(event["completedStageNames"], ["stage-0"])
        self.assertIsNone(event["unfinishedStage"])
        self.assertEqual(event["quarantinedFilesSHA256"], {})
        self.assertEqual((Path(event["quarantineDirectory"]) / "acceptance.json").read_bytes(), first_bytes)

    def test_max_stages_counts_only_new_stages_in_each_invocation(self):
        fixture = self.fixture(count=4)
        fixture.paused()
        self.assertEqual(fixture.run(resume=True, max_stages=2), executor.PAUSED_EXIT_CODE)
        second = fixture.read()
        self.assertEqual([step["name"] for step in second["steps"]], ["stage-0", "stage-1", "stage-2"])
        self.assertIs(second["completeAcceptance"], False)
        self.assertEqual(fixture.run(resume=True, max_stages=1), 0)
        self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-2", "stage-3"])
        self.assertEqual([event["completedStages"] for event in fixture.read()["resumeHistory"]], [1, 3])

    def test_limit_at_final_stage_finishes_instead_of_pausing(self):
        fixture = self.fixture()
        self.assertEqual(fixture.run(max_stages=3), 0)
        self.assertIs(fixture.read()["completeAcceptance"], True)
        self.assertEqual(fixture.read()["resumeHistory"], [])

    def test_running_or_interrupted_stage_is_preserved_then_executed_again(self):
        for abrupt in (False, True):
            with self.subTest(abrupt=abrupt):
                fixture = self.fixture()
                interrupted = fixture.interrupt_at_second(abrupt)
                self.assertEqual(interrupted["status"], "running" if abrupt else "interrupted")
                old_bytes = fixture.receipt.read_bytes()
                old_partial = (fixture.output / "family-1/unfinished.txt").read_bytes()
                self.assertEqual(fixture.run(resume=True), 0)
                self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-1", "stage-2"])
                final = fixture.read()
                self.assertEqual(len(final["steps"]), 3)
                event = final["resumeHistory"][0]
                self.assertEqual(event["unfinishedStage"], "stage-1")
                self.assertEqual(event["completedStages"], 1)
                preserved = Path(event["quarantineDirectory"])
                self.assertEqual((preserved / "acceptance.json").read_bytes(), old_bytes)
                self.assertEqual((preserved / "files/family-1/unfinished.txt").read_bytes(), old_partial)
                self.assertFalse((fixture.output / "family-1/unfinished.txt").exists())
                for name, value in event["quarantinedFilesSHA256"].items():
                    self.assertEqual(sha256((preserved / "files" / name).read_bytes()).hexdigest(), value)

    def test_pending_preservation_recovers_before_or_after_receipt_replacement(self):
        for after_write in (False, True):
            with self.subTest(after_write=after_write):
                fixture = self.fixture()
                fixture.interrupt_at_second()
                real_write = executor.atomic_json
                def interrupt_replacement(path, record):
                    if Path(path) == fixture.receipt and record.get("resumeHistory"):
                        if after_write:
                            real_write(path, record)
                        raise SystemExit(98)
                    return real_write(path, record)
                with patch.object(executor, "atomic_json", side_effect=interrupt_replacement):
                    with self.assertRaises(SystemExit):
                        fixture.run(resume=True)
                self.assertTrue(executor.recovery_path(fixture.output).is_file())
                self.assertEqual(fixture.executed, ["stage-0", "stage-1"])
                self.assertEqual(fixture.run(resume=True), 0)
                self.assertFalse(executor.recovery_path(fixture.output).exists())
                self.assertEqual(len(fixture.read()["resumeHistory"]), 1)
                self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-1", "stage-2"])

    def test_corrupted_preserved_copy_prevents_removal_of_original_partial_bytes(self):
        fixture = self.fixture()
        fixture.interrupt_at_second()
        partial = fixture.output / "family-1/unfinished.txt"
        old_partial = partial.read_bytes()
        real_preserve = executor.preserved_transaction
        def corrupt_copy(*arguments):
            transaction = real_preserve(*arguments)
            saved = Path(transaction["event"]["quarantineDirectory"]) / "files/family-1/unfinished.txt"
            saved.write_bytes(b"altered preservation")
            return transaction
        with patch.object(executor, "preserved_transaction", side_effect=corrupt_copy):
            self.reject_unchanged(fixture, "Preserved interrupted bytes changed")
        self.assertEqual(partial.read_bytes(), old_partial)

    @unittest.skipUnless(hasattr(os, "fork"), "This process-death control requires POSIX fork")
    def test_pending_recovery_retains_fsynced_candidate_after_process_death(self):
        fixture = self.fixture()
        fixture.interrupt_at_second()
        previous = fixture.receipt.read_bytes()
        candidate_path_record = fixture.output.parent / "candidate-path"
        real_replace = os.replace
        def stop_before_replace(source, target):
            if Path(target) == fixture.receipt:
                with candidate_path_record.open("x") as stream:
                    stream.write(str(source))
                    stream.flush()
                    os.fsync(stream.fileno())
                os._exit(97)
            return real_replace(source, target)
        child = os.fork()
        if child == 0:
            try:
                with patch.object(executor.os, "replace", side_effect=stop_before_replace):
                    fixture.run(resume=True)
            except BaseException:
                os._exit(96)
            os._exit(95)
        deadline = time.monotonic() + 3
        while True:
            ended, status = os.waitpid(child, os.WNOHANG)
            if ended:
                break
            if time.monotonic() >= deadline:
                os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
                self.fail("The isolated atomic-receipt interruption control did not finish")
            time.sleep(.01)
        self.assertEqual(os.waitstatus_to_exitcode(status), 97)
        candidate = Path(candidate_path_record.read_text())
        candidate_bytes = candidate.read_bytes()
        self.assertEqual(candidate.parent, fixture.output.parent)
        self.assertEqual(fixture.receipt.read_bytes(), previous)
        self.assertTrue(executor.recovery_path(fixture.output).is_file())
        self.assertEqual(fixture.run(resume=True), 0)
        self.assertEqual(candidate.read_bytes(), candidate_bytes)
        self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-1", "stage-2"])
        self.assertEqual(len(fixture.read()["resumeHistory"]), 1)

    def test_retry_recreates_exclusive_active_output_directory(self):
        fixture = self.fixture()
        fixture.exclusive_output = True
        fixture.interrupt_at_second()
        prefix = fixture.output / "family-0"
        before = {path.name: path.read_bytes() for path in prefix.iterdir()}
        self.assertTrue((fixture.output / "family-1").is_dir())
        self.assertEqual(fixture.run(resume=True), 0)
        self.assertEqual({path.name: path.read_bytes() for path in prefix.iterdir()}, before)
        self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-1", "stage-2"])

    def test_retry_preserves_completed_prefix_in_a_shared_output_directory(self):
        fixture = self.fixture()
        fixture.shared_output = True
        for index, stage in enumerate(fixture.stages):
            fixture.stages[index] = replace(stage,
                command=("fixture", stage.name, "--output", fixture.output / "shared"),
                artifact="shared/receipt-" + str(index) + ".json")
        interrupted = fixture.interrupt_at_second()
        shared = fixture.output / "shared"
        inode = (shared.stat().st_dev, shared.stat().st_ino)
        prefix = {name: (fixture.output / name).read_bytes() for name in interrupted["steps"][0]["filesSHA256"]}
        self.assertEqual(fixture.run(resume=True), 0)
        self.assertEqual((shared.stat().st_dev, shared.stat().st_ino), inode)
        self.assertEqual({name: (fixture.output / name).read_bytes() for name in prefix}, prefix)
        self.assertEqual(fixture.executed, ["stage-0", "stage-1", "stage-1", "stage-2"])
        self.assertFalse((shared / "unfinished.txt").exists())

    def test_unfinished_atomic_receipt_is_preserved_without_becoming_accepted_output(self):
        fixture = self.fixture()
        fixture.paused()
        temporary = fixture.output / "acceptance.json.tmp"
        temporary.write_bytes(b'{"unfinished":')
        self.assertEqual(fixture.run(resume=True), 0)
        event = fixture.read()["resumeHistory"][0]
        self.assertEqual((Path(event["quarantineDirectory"]) / "files/acceptance.json.tmp").read_bytes(), b'{"unfinished":')
        self.assertFalse(temporary.exists())
        self.assertTrue(all("acceptance.json.tmp" not in step["filesSHA256"] for step in fixture.read()["steps"]))

    def test_known_failed_execution_and_successful_execution_cannot_resume(self):
        for failure in (True, False):
            with self.subTest(failure=failure):
                fixture = self.fixture()
                if failure:
                    fixture.action = lambda stage: 9
                self.assertEqual(fixture.run(), 1 if failure else 0)
                self.assertEqual(fixture.read()["status"], "failed" if failure else "passed")
                fixture.action = None
                self.reject_unchanged(fixture, "Only an incomplete")

    def test_source_commit_or_tree_change_rejects_retained_prefix(self):
        for field in ("commit", "tree"):
            with self.subTest(field=field):
                fixture = self.fixture()
                fixture.paused()
                fixture.source[field] = "9" * 40
                self.reject_unchanged(fixture, "Committed source or tree changed")

    def test_input_bytes_and_added_source_file_reject_retained_prefix(self):
        for change in ("runtime", "source", "added"):
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.paused()
                if change == "runtime":
                    fixture.inputs["runtimeArchive"].write_text("changed runtime")
                elif change == "source":
                    fixture.sources["src/fixture.ts"].write_text("changed source")
                else:
                    fixture.sources["src/extra.ts"] = fixture.write(fixture.root / "src/extra.ts", "added source")
                self.reject_unchanged(fixture, "Frozen resume inputs differ")

    def test_execution_environment_change_rejects_retained_prefix(self):
        fixture = self.fixture()
        fixture.paused()
        fixture.environment["browser"] = "different-browser"
        self.reject_unchanged(fixture, "execution environment changed")

    def test_baseline_or_runtime_context_change_rejects_retained_prefix(self):
        for field in ("previous_core", "plan_context"):
            with self.subTest(field=field):
                fixture = self.fixture()
                fixture.paused()
                overrides = {"previous_core": "8" * 64} if field == "previous_core" else {
                    "plan_context": {**fixture.context, "python": "/different/python"}}
                self.reject_unchanged(fixture, **overrides)

    def test_changed_command_order_or_artifact_rejects_retained_prefix(self):
        for change in ("command", "order", "artifact"):
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.paused()
                if change == "command":
                    fixture.stages[1] = replace(fixture.stages[1], command=fixture.stages[1].command + ("--different",))
                elif change == "order":
                    fixture.stages[1:] = reversed(fixture.stages[1:])
                else:
                    fixture.stages[1] = replace(fixture.stages[1], artifact="family-1/other.json")
                self.reject_unchanged(fixture)

    def test_completed_drawing_receipt_and_log_mutations_are_rejected(self):
        for name in ("family-0/drawing.svg", "family-0/receipt.json", "logs/stage-0.log"):
            with self.subTest(name=name):
                fixture = self.fixture()
                fixture.paused()
                (fixture.output / name).write_text("changed saved evidence")
                self.reject_unchanged(fixture, "Completed acceptance output changed")

    def test_missing_completed_file_and_unknown_addition_are_rejected(self):
        for change in ("missing", "unknown"):
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.paused()
                if change == "missing":
                    (fixture.output / "family-0/drawing.svg").unlink()
                else:
                    fixture.write(fixture.output / "unowned.txt", "unowned bytes")
                self.reject_unchanged(fixture)

    def test_symlinked_evidence_and_output_alias_are_rejected(self):
        for change in ("evidence", "output"):
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.paused()
                if change == "evidence":
                    path = fixture.output / "family-0/drawing.svg"
                    saved = fixture.output.parent / "saved-drawing.svg"
                    saved.write_bytes(path.read_bytes())
                    path.unlink()
                    path.symlink_to(saved)
                    self.reject_unchanged(fixture, "symbolic links")
                else:
                    alias = fixture.output.parent / "output-alias"
                    alias.symlink_to(fixture.output, target_is_directory=True)
                    self.reject_unchanged(fixture, "symbolic links", output=alias)

    def test_false_success_nonzero_or_boolean_exit_and_reordered_prefix_are_rejected(self):
        changes = {
            "false-success": lambda data: data.update(passed=True),
            "complete-claim": lambda data: data.update(completeAcceptance=True),
            "nonzero-exit": lambda data: data["steps"][0].update(exitCode=1),
            "boolean-exit": lambda data: data["steps"][0].update(exitCode=False),
            "wrong-prefix": lambda data: data["steps"][0].update(name="stage-1"),
            "duplicate-step": lambda data: data["steps"].append(deepcopy(data["steps"][0])),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                fixture = self.fixture()
                fixture.paused()
                fixture.amend(change)
                self.reject_unchanged(fixture)

    def test_resume_history_cannot_change_prefix_or_previous_receipt_identity(self):
        for key, value in (("completedStages", 0), ("previousHistorySHA256", "0" * 64), ("previousReceiptSHA256", "invalid")):
            with self.subTest(key=key):
                fixture = self.fixture(count=4)
                fixture.paused()
                self.assertEqual(fixture.run(resume=True, max_stages=1), executor.PAUSED_EXIT_CODE)
                fixture.amend(lambda data: data["resumeHistory"][0].update({key: value}))
                self.reject_unchanged(fixture)

    def test_prefix_receipt_is_semantically_revalidated_not_only_rehashed(self):
        fixture = self.fixture()
        fixture.paused()
        def reject_prefix(*arguments):
            raise ValueError("independent validator rejected saved semantics")
        self.reject_unchanged(fixture, "independent validator rejected", validate_receipt=reject_prefix)

    def test_generic_receipt_failure_is_rejected_even_with_a_noop_family_validator(self):
        fixture = self.fixture()
        fixture.paused()
        artifact = fixture.stages[0].artifact
        path = fixture.output / artifact
        row = json.loads(path.read_text())
        row.update(passed=False, status="failed")
        path.write_text(json.dumps(row))
        value = sha256(path.read_bytes()).hexdigest()
        def bind_modified_bytes(data):
            data["steps"][0]["filesSHA256"][artifact] = value
            data["steps"][0]["artifactsSHA256"][artifact] = value
        fixture.amend(bind_modified_bytes)
        self.reject_unchanged(fixture, "Stage receipt records failure", validate_receipt=lambda *arguments: None)

    def test_input_mutation_during_prefix_validation_prevents_resume(self):
        fixture = self.fixture()
        fixture.paused()
        def mutate_input(*arguments):
            fixture.validate(*arguments)
            fixture.inputs["runtimeArchive"].write_text("changed during validation")
        self.reject_unchanged(fixture, "Inputs or evidence changed during prefix validation", validate_receipt=mutate_input)

    def test_evidence_mutation_during_prefix_validation_prevents_resume(self):
        fixture = self.fixture()
        fixture.paused()
        def mutate_evidence(*arguments):
            fixture.validate(*arguments)
            (fixture.output / "family-0/drawing.svg").write_text("changed during validation")
        self.reject_unchanged(fixture, "Inputs or evidence changed during prefix validation", validate_receipt=mutate_evidence)

    def test_partial_plan_and_invalid_limits_are_rejected_before_output_creation(self):
        cases = [{"full_requested": False}, {"selected": []}, {"max_stages": 0}, {"max_stages": -1},
                 {"max_stages": True}, {"max_stages": 1.5}, {"max_stages": "1"}, {"resume": 1}]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                fixture = self.fixture()
                with self.assertRaises(ValueError):
                    fixture.run(**overrides)
                self.assertFalse(fixture.output.exists())
                self.assertEqual(fixture.executed, [])

    def test_competing_executor_is_rejected_before_mutating_receipt(self):
        fixture = self.fixture()
        fixture.paused()
        with executor.execution_lock(fixture.output):
            self.reject_unchanged(fixture, "holds the acceptance lock")

    def test_surviving_producer_retains_lock_after_its_parent_exits(self):
        fixture = self.fixture()
        ready = fixture.output.parent / "child-ready"
        release = fixture.output.parent / "release-child"
        finished = fixture.output.parent / "child-finished"
        self.addCleanup(lambda: release.write_text("release"))
        child = """
import os, pathlib, sys, time
descriptor = int(sys.argv[1])
ready, release, finished = map(pathlib.Path, sys.argv[2:])
ready.write_text('inherited lock ready')
deadline = time.monotonic() + 3
while not release.exists() and time.monotonic() < deadline:
    time.sleep(.01)
os.close(descriptor)
finished.write_text('closed inherited lock')
"""
        parent = """
import os, pathlib, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
from frozen_acceptance_resume import execution_lock
output, ready, release, finished = map(pathlib.Path, sys.argv[2:6])
with execution_lock(output) as descriptor:
    subprocess.Popen([sys.executable, '-c', sys.argv[6], str(descriptor),
                      str(ready), str(release), str(finished)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, pass_fds=(descriptor,))
    deadline = time.monotonic() + 2
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(.01)
    os._exit(0 if ready.exists() else 2)
"""
        result = subprocess.run([sys.executable, "-c", parent, str(Path(executor.__file__).parent),
                                 str(fixture.output), str(ready), str(release), str(finished), child],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=4, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertTrue(ready.is_file())
        self.assertFalse(finished.exists())
        with self.assertRaisesRegex(ValueError, "holds the acceptance lock"):
            with executor.execution_lock(fixture.output):
                pass
        release.write_text("release")
        deadline = time.monotonic() + 2
        while not finished.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(finished.is_file(), "The tiny inherited-lock producer did not finish")
        with executor.execution_lock(fixture.output):
            pass

    def test_fresh_run_never_overwrites_existing_evidence(self):
        fixture = self.fixture()
        fixture.paused()
        before = fixture.receipt.read_bytes()
        with self.assertRaisesRegex(ValueError, "fresh run needs a new output"):
            fixture.run()
        self.assertEqual(fixture.receipt.read_bytes(), before)
        self.assertEqual(fixture.executed, ["stage-0"])

    def test_producer_failure_cannot_become_a_pause_or_complete_acceptance(self):
        fixture = self.fixture()
        fixture.action = lambda stage: 7
        self.assertEqual(fixture.run(max_stages=1), 1)
        failed = fixture.read()
        self.assertEqual(failed["status"], "failed")
        self.assertIs(failed["completeAcceptance"], False)
        self.assertIs(failed["passed"], False)
        self.assertEqual(failed["steps"][0]["exitCode"], 7)
        self.assertEqual(len(failed["steps"]), 1)

    def test_mutating_prior_output_during_new_stage_fails_the_execution(self):
        fixture = self.fixture()
        fixture.paused()
        def mutate_prior(stage):
            (fixture.output / "family-0/drawing.svg").write_text("changed by later producer")
        fixture.action = mutate_prior
        self.assertEqual(fixture.run(resume=True), 1)
        self.assertEqual(fixture.read()["status"], "failed")
        self.assertIs(fixture.read()["completeAcceptance"], False)
        self.assertIn("Earlier acceptance output changed", fixture.read()["error"])


if __name__ == "__main__":
    unittest.main()
