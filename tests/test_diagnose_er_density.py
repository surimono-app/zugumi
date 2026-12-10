"""Keep standalone browser diagnostics truthful when their producer fails."""

import argparse
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import diagnose_er_density as diagnostic


class DiagnosticProcessTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.root = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix="zugumi-diagnostic-process-")))
        self.output = self.root / "output"
        self.output.mkdir()
        self.resources.enter_context(patch.object(diagnostic, "ROOT", self.root))

    def run_python(self, source, *, label="producer", timeout=5):
        return diagnostic.run_process(
            [sys.executable, "-u", "-c", source], output=self.output,
            label=label, timeout_seconds=timeout, environment=dict(os.environ),
        )

    def assert_saved_observations(self, result):
        log = self.output / result["logFile"]
        samples = self.output / result["resourceFile"]
        self.assertEqual(result["logSHA256"], diagnostic.digest(log))
        self.assertEqual(result["resourceSHA256"], diagnostic.digest(samples))
        rows = [json.loads(line) for line in samples.read_text().splitlines()]
        self.assertGreaterEqual(len(rows), 2)
        for row in rows:
            self.assertIn("shared host", row["scope"])
            self.assertIn("memory", row)
            self.assertIn("filesystems", row)
        return log.read_text()

    def test_success_preserves_stdout_stderr_and_resource_observations(self):
        result = self.run_python("import sys; print('producer stdout'); print('native browser stderr', file=sys.stderr)")
        self.assertEqual(result["exitCode"], 0)
        self.assertEqual(result["processReturnCode"], 0)
        self.assertIsNone(result["terminationReason"])
        log = self.assert_saved_observations(result)
        self.assertIn("producer stdout", log)
        self.assertIn("native browser stderr", log)

    def test_nonzero_producer_is_executed_once_and_keeps_its_original_log(self):
        counter = self.output / "invocations.txt"
        source = "from pathlib import Path; import sys; p=Path(sys.argv[1]); p.write_text(p.read_text()+'x' if p.exists() else 'x'); print('diagnostic failure', file=sys.stderr); raise SystemExit(2)"
        result = diagnostic.run_process(
            [sys.executable, "-u", "-c", source, counter], output=self.output,
            label="producer", timeout_seconds=5, environment=dict(os.environ),
        )
        self.assertEqual(result["exitCode"], 2)
        self.assertEqual(result["processReturnCode"], 2)
        self.assertEqual(counter.read_text(), "x")
        self.assertIn("diagnostic failure", self.assert_saved_observations(result))

    @unittest.skipUnless(os.name == "posix", "Owned process-group termination requires POSIX")
    def test_deadline_terminates_the_single_process_and_preserves_partial_stderr(self):
        with patch.object(diagnostic, "stop_process", wraps=diagnostic.stop_process) as stop:
            result = self.run_python(
                "import signal,sys; print('before deadline', file=sys.stderr, flush=True); signal.pause()",
                timeout=.2,
            )
        self.assertEqual(result["exitCode"], 124)
        self.assertEqual(result["terminationReason"], "diagnostic-deadline")
        self.assertNotEqual(result["processReturnCode"], 0)
        stop.assert_called_once()
        self.assertIn("before deadline", self.assert_saved_observations(result))

    def test_existing_log_refuses_a_new_process_without_overwriting_evidence(self):
        log = self.output / "producer.log"
        log.write_bytes(b"original native stderr\n")
        with patch.object(diagnostic.subprocess, "Popen") as launch:
            with self.assertRaises(FileExistsError):
                self.run_python("raise SystemExit(0)")
        launch.assert_not_called()
        self.assertEqual(log.read_bytes(), b"original native stderr\n")

    def test_invalid_deadline_is_rejected_before_a_process_or_log_exists(self):
        for value in (0, -1, float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value):
                with patch.object(diagnostic.subprocess, "Popen") as launch:
                    with self.assertRaises(ValueError):
                        self.run_python("raise SystemExit(0)", timeout=value)
                launch.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_environment_probe_writes_valid_json_with_a_real_line_ending(self):
        scripts = self.root / "scripts"
        scripts.mkdir()
        (scripts / "acceptance_environment.py").write_text("def execution_environment():\n    return {'fixture': 'strict identity'}\n")
        receipt = self.output / "environment.json"
        result = diagnostic.run_process(
            [sys.executable, "-c", diagnostic.ENVIRONMENT_COMMAND, self.root, receipt],
            output=self.output, label="environment-probe", timeout_seconds=5,
            environment=dict(os.environ),
        )
        self.assertEqual(result["exitCode"], 0)
        self.assertEqual(json.loads(receipt.read_text()), {"fixture": "strict identity"})
        self.assertTrue(receipt.read_bytes().endswith(b"\n"))

    def test_interrupt_is_retained_when_process_cleanup_also_fails(self):
        process = Mock(returncode=None)
        original = KeyboardInterrupt("operator cancellation")
        process.wait.side_effect = original
        with patch.object(diagnostic.subprocess, "Popen", return_value=process) as launch, \
             patch.object(diagnostic, "stop_process", side_effect=OSError("owned-group cleanup failed")):
            with self.assertRaises(KeyboardInterrupt) as caught:
                self.run_python("unreachable")
        launch.assert_called_once()
        self.assertIs(caught.exception, original)
        self.assertIn("owned-group cleanup failed", "\n".join(caught.exception.__notes__))
        self.assertTrue((self.output / "producer.log").is_file())
        self.assertGreaterEqual(len((self.output / "producer-resources.jsonl").read_text().splitlines()), 2)

    def test_deadline_is_retained_when_process_cleanup_also_fails(self):
        process = Mock(returncode=None)
        clock = iter(range(20))
        with patch.object(diagnostic.subprocess, "Popen", return_value=process) as launch, \
             patch.object(diagnostic.time, "monotonic", side_effect=lambda: next(clock)), \
             patch.object(diagnostic, "stop_process", side_effect=OSError("owned-group cleanup failed")):
            try:
                result = self.run_python("unreachable", timeout=.2)
            except (TimeoutError, subprocess.TimeoutExpired) as failure:
                self.assertIn("owned-group cleanup failed", "\n".join(failure.__notes__))
            else:
                self.assertEqual(result["exitCode"], 124)
                self.assertEqual(result["terminationReason"], "diagnostic-deadline")
                self.assertIn("owned-group cleanup failed", json.dumps(result) + self.assert_saved_observations(result))
        launch.assert_called_once()
        self.assertTrue((self.output / "producer.log").is_file())

    def test_atomic_receipt_write_failure_preserves_the_last_valid_record(self):
        path = self.output / "diagnostic.json"
        diagnostic.write_json(path, {"status": "running", "passed": False})
        before = path.read_bytes()
        with patch("frozen_acceptance_resume.os.replace", side_effect=OSError("disk write failed")):
            with self.assertRaisesRegex(OSError, "disk write failed"):
                diagnostic.write_json(path, {"status": "passed", "passed": True})
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(json.loads(path.read_text()), {"status": "running", "passed": False})

    def test_final_resource_observation_failure_does_not_replace_the_process_error(self):
        original = RuntimeError("process wait failed")
        process = Mock(returncode=None)
        process.wait.side_effect = original
        with patch.object(diagnostic.subprocess, "Popen", return_value=process), \
             patch.object(diagnostic, "stop_process") as stop, \
             patch.object(diagnostic, "resource_snapshot", side_effect=[
                 {"scope": "shared host fixture"}, OSError("final resource snapshot failed"),
             ]):
            with self.assertRaises(RuntimeError) as caught:
                self.run_python("unreachable")
        self.assertIs(caught.exception, original)
        self.assertIn("final resource snapshot failed", "\n".join(caught.exception.__notes__))
        stop.assert_called_once_with(process)
        self.assertTrue((self.output / "producer.log").is_file())
        self.assertEqual(len((self.output / "producer-resources.jsonl").read_text().splitlines()), 1)


class DiagnosticInputTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.root = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix="zugumi-diagnostic-input-")))
        (self.root / "dist").mkdir()
        self.reference = self.root / "reference"
        self.reference.mkdir()
        self.fixture = self.root / "fixture.txt"
        self.fixture.write_text("original source fixture\n")
        (self.root / "package.json").write_text('{"version":"0.1.0-rc.40"}\n')
        expected = {}
        for name in diagnostic.SHIPPING_FILES:
            (self.root / "dist" / name).write_text("candidate " + name)
            (self.reference / name).write_text("reference " + name)
            expected[name] = diagnostic.digest(self.reference / name)
        self.resources.enter_context(patch.object(diagnostic, "ROOT", self.root))
        self.resources.enter_context(patch.object(diagnostic, "RC39_JS", expected))
        self.resources.enter_context(patch.object(diagnostic.release, "source_input_paths", return_value={"fixture.txt": self.fixture}))

    def test_identity_binds_source_and_all_four_files_for_both_distribution_roles(self):
        before = diagnostic.input_identity(self.reference)
        expected = {"source/fixture.txt", "source/package.json"}
        expected.update(role + "/" + name for role in ("candidate", "rc39") for name in diagnostic.SHIPPING_FILES)
        self.assertEqual(set(before), expected)
        (self.root / "dist/index.js").write_text("different candidate ESM entry")
        after = diagnostic.input_identity(self.reference)
        self.assertNotEqual(before["candidate/index.js"], after["candidate/index.js"])
        self.assertEqual(before["candidate/zugumi.js"], after["candidate/zugumi.js"])

    def test_package_metadata_changes_are_part_of_the_identity(self):
        before = diagnostic.input_identity(self.reference)
        (self.root / "package.json").write_text('{"version":"different-version"}\n')
        after = diagnostic.input_identity(self.reference)
        self.assertNotEqual(before["source/package.json"], after["source/package.json"])

    def test_each_changed_reference_shipping_file_is_rejected(self):
        for name in diagnostic.SHIPPING_FILES:
            with self.subTest(name=name):
                path = self.reference / name
                original = path.read_bytes()
                path.write_bytes(original + b" changed")
                with self.assertRaisesRegex(ValueError, "exact accepted RC39"):
                    diagnostic.input_identity(self.reference)
                path.write_bytes(original)

    def test_a_missing_candidate_entry_cannot_produce_a_partial_identity(self):
        (self.root / "dist/surimono-bridge.js").unlink()
        with self.assertRaises(FileNotFoundError):
            diagnostic.input_identity(self.reference)


class DiagnosticOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.workspace = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix="zugumi-diagnostic-outcome-")))
        self.source = self.workspace / "source"
        self.source.mkdir()
        (self.source / "package.json").write_text('{"version":"0.1.0-rc.40"}\n')
        self.output = self.workspace / "diagnostic"
        self.reference = self.workspace / "reference"
        self.reference.mkdir()
        self.args = argparse.Namespace(output=self.output, previous_dist=self.reference,
                                       browser="webkit", target_only=True, max_seconds=5)
        self.resources.enter_context(patch.object(diagnostic, "ROOT", self.source))
        self.git_identity = self.resources.enter_context(patch.object(diagnostic, "git_identity", return_value={
            "head": "a" * 40, "tree": "b" * 40, "clean": True,
            "changedEntries": 0, "statusSHA256": "c" * 64,
        }))
        self.before = {"candidate/" + name: hashlib.sha256(name.encode()).hexdigest()
                       for name in diagnostic.SHIPPING_FILES}
        self.before.update({"rc39/" + name: digest for name, digest in diagnostic.RC39_JS.items()})
        self.before["source/tests/inspect_er_comment_density.py"] = "d" * 64
        self.before["source/package.json"] = diagnostic.digest(self.source / "package.json")
        self.producer_inputs = {
            "tests/inspect_er_comment_density.py": self.before["source/tests/inspect_er_comment_density.py"],
            "package.json": self.before["source/package.json"],
        }
        self.expected_inputs = self.resources.enter_context(patch.object(
            diagnostic, "expected_producer_inputs", return_value=self.producer_inputs,
        ))
        self.after = deepcopy(self.before)
        self.identity_calls = 0
        def identity(_previous):
            self.identity_calls += 1
            return deepcopy(self.before if self.identity_calls == 1 else self.after)
        self.identities = self.resources.enter_context(patch.object(diagnostic, "input_identity", side_effect=identity))
        self.metadata = {"engine": "webkit", "webkit": "26.5", "fonts": {},
                         "playwrightPython": "1.62.0", "pillowPython": "13.0.0"}
        self.environment_before = {"schemaVersion": 1, "browsers": {
            "webkit": {"metadata": self.metadata, "executableSHA256": "e" * 64},
            "chromium": {"metadata": {"engine": "chromium", "chromium": "158.0.8127.0"}},
        }, "browserTimeoutMs": 30000}
        self.environment_after = deepcopy(self.environment_before)
        self.producer_receipt = {
            "kind": "er-comment-density-comparison", "version": "0.1.0-rc.40",
            "baselineVersion": "0.1.0-rc.39", "passed": True, "conditions": 1,
            "targetOnly": True, "strictEnvironment": True, "browser": self.metadata,
            "coreSHA256": self.before["candidate/zugumi.js"],
            "moduleSHA256": self.before["candidate/index.js"],
            "baselineCoreSHA256": self.before["rc39/zugumi.js"],
            "baselineModuleSHA256": self.before["rc39/index.js"],
            "producerSHA256": self.before["source/tests/inspect_er_comment_density.py"],
            "directControls": {}, "failures": [], "pageErrors": [], "externalRequests": [],
            "cases": {}, "inputSHA256": deepcopy(self.producer_inputs),
        }
        self.return_codes = {}
        self.termination_reasons = {}
        self.raise_at = {}
        self.raw_receipt = None
        self.omit_receipt = False
        self.launch = self.resources.enter_context(patch.object(diagnostic, "run_process", side_effect=self.fake_process))

    def fake_process(self, command, *, output, label, timeout_seconds, environment):
        log = output / (label + ".log")
        log.write_text(label + " stdout\nnative browser stderr retained\n")
        resources = output / (label + "-resources.jsonl")
        resources.write_text('{"scope":"shared host fixture"}\n')
        self.assertIn("pw:browser", environment["DEBUG"])
        if label in self.raise_at:
            raise self.raise_at[label]
        if label.startswith("environment-"):
            value = self.environment_before if label == "environment-before" else self.environment_after
            (output / (label + ".json")).write_text(json.dumps(value) + "\n")
        if label == "producer" and not self.omit_receipt:
            directory = output / "producer"
            directory.mkdir()
            path = directory / ("er-comment-density-" + self.args.browser + ".json")
            path.write_text(self.raw_receipt if self.raw_receipt is not None else json.dumps(self.producer_receipt) + "\n")
        code = self.return_codes.get(label, 0)
        return {"label": label, "command": [str(part) for part in command],
                "startedAt": "2026-01-01T00:00:00+00:00", "finishedAt": "2026-01-01T00:00:01+00:00",
                "durationSeconds": 1, "exitCode": code, "processReturnCode": code,
                "terminationReason": self.termination_reasons.get(label),
                "logFile": log.name, "logSHA256": diagnostic.digest(log),
                "resourceFile": resources.name, "resourceSHA256": diagnostic.digest(resources)}

    def execute(self):
        with redirect_stdout(io.StringIO()):
            code = diagnostic.run(self.args)
        return code, json.loads((self.args.output / "diagnostic.json").read_text())

    def assert_not_acceptance(self, record):
        self.assertIs(record["completeAcceptance"], False)
        self.assertEqual(record["acceptedStageContribution"], 0)
        self.assertIsNone(record["activePhase"])

    def producer_invocations(self):
        return [call for call in self.launch.call_args_list if call.kwargs["label"] == "producer"]

    def test_success_stays_a_standalone_diagnostic_with_zero_accepted_stages(self):
        code, record = self.execute()
        self.assertEqual(code, 0)
        self.assertIs(record["passed"], True)
        self.assertEqual(record["status"], "passed")
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)
        command = self.producer_invocations()[0].args[0]
        self.assertIn("--target-only", command)
        self.assertIn(self.reference, command)
        self.assertNotIn("--resume", command)
        self.assertNotIn("--only", command)
        self.assertTrue(record["inputsUnchanged"])
        self.assertTrue(record["environmentUnchanged"])
        self.expected_inputs.assert_called_once_with(True)

    def test_full_family_success_is_still_zero_release_stages(self):
        self.args.target_only = False
        self.producer_receipt.update(targetOnly=False, conditions=11,
                                     directControls={str(index): {"passed": True} for index in range(32)})
        code, record = self.execute()
        self.assertEqual(code, 0)
        self.assertTrue(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)
        self.assertNotIn("--target-only", self.producer_invocations()[0].args[0])
        self.expected_inputs.assert_called_once_with(False)

    def test_existing_output_is_refused_before_probe_and_original_files_stay_unchanged(self):
        self.output.mkdir()
        marker = self.output / "diagnostic.json"
        marker.write_bytes(b"original evidence\n")
        with self.assertRaisesRegex(ValueError, "fresh diagnostic output"):
            self.execute()
        self.launch.assert_not_called()
        self.assertEqual(marker.read_bytes(), b"original evidence\n")

    def test_output_inside_source_is_refused_before_creating_files(self):
        for output in (self.source, self.source / "new-evidence"):
            with self.subTest(output=output):
                self.args.output = output
                with self.assertRaisesRegex(ValueError, "outside source"):
                    self.execute()
                self.launch.assert_not_called()
        self.assertFalse((self.source / "new-evidence").exists())

    def test_linked_output_parent_is_refused(self):
        alias = self.workspace / "linked"
        alias.symlink_to(self.source, target_is_directory=True)
        self.args.output = alias / "new-evidence"
        with self.assertRaises(ValueError):
            self.execute()
        self.launch.assert_not_called()
        self.assertFalse((self.source / "new-evidence").exists())

    def test_nonzero_producer_keeps_logs_and_cannot_be_retried_or_counted(self):
        self.return_codes["producer"] = 2
        code, record = self.execute()
        self.assertEqual(code, 2)
        self.assertEqual(record["status"], "failed")
        self.assertIs(record["passed"], False)
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)
        self.assertIn("native browser stderr retained", (self.output / "producer.log").read_text())
        self.assertTrue((self.output / "inputs-before.json").is_file())
        self.assertTrue((self.output / "inputs-after.json").is_file())
        self.assertTrue(record["inputsUnchanged"])

    def test_producer_deadline_remains_failed_and_preserves_termination_reason(self):
        self.return_codes["producer"] = 124
        self.termination_reasons["producer"] = "diagnostic-deadline"
        code, record = self.execute()
        self.assertEqual(code, 124)
        self.assertEqual(record["status"], "failed")
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)
        self.assertEqual(next(row for row in record["steps"] if row["label"] == "producer")["terminationReason"], "diagnostic-deadline")

    def test_deadline_with_cleanup_failure_still_records_exit124_and_both_causes(self):
        failure = diagnostic.DiagnosticDeadlineExceeded("Diagnostic deadline exceeded after 5 seconds")
        failure.add_note("Failed to stop diagnostic process: owned-group cleanup failed")
        self.raise_at["producer"] = failure
        code, record = self.execute()
        self.assertEqual(code, 124)
        self.assertEqual(record["status"], "failed")
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)
        step = next(row for row in record["steps"] if row["label"] == "producer")
        self.assertEqual(step["terminationReason"], "diagnostic-deadline")
        self.assertEqual(step["exitCode"], 124)
        traceback_text = (self.output / record["tracebackFile"]).read_text()
        self.assertIn("Diagnostic deadline exceeded", traceback_text)
        self.assertIn("owned-group cleanup failed", traceback_text)

    def test_operator_interruption_remains_interrupted_without_retry(self):
        self.return_codes["producer"] = 130
        self.termination_reasons["producer"] = "operator-interruption"
        code, record = self.execute()
        self.assertEqual(code, 130)
        self.assertEqual(record["status"], "interrupted")
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)

    def test_keyboard_interrupt_during_probe_is_recorded_and_never_launches_producer(self):
        self.raise_at["environment-before"] = KeyboardInterrupt()
        code, record = self.execute()
        self.assertEqual(code, 130)
        self.assertEqual(record["status"], "interrupted")
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 0)
        self.assertTrue((self.output / "environment-before.log").is_file())

    def test_failed_initial_environment_never_starts_producer(self):
        self.return_codes["environment-before"] = 1
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 0)

    def test_failed_final_environment_invalidates_successful_producer(self):
        self.return_codes["environment-after"] = 1
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)

    def test_missing_receipt_cannot_be_replaced_by_exit_zero(self):
        self.omit_receipt = True
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertTrue((self.output / "producer.log").is_file())

    def test_invalid_json_receipt_is_failed_without_retry(self):
        self.raw_receipt = "{invalid JSON\n"
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 1)

    def test_receipt_identity_or_failure_claims_cannot_be_substituted(self):
        mutations = {
            "kind": "other-comparison", "version": "stale-candidate", "baselineVersion": "stale-baseline",
            "passed": False, "conditions": 2,
            "targetOnly": False, "strictEnvironment": False,
            "coreSHA256": "0" * 64, "moduleSHA256": "0" * 64,
            "baselineCoreSHA256": "0" * 64, "baselineModuleSHA256": "0" * 64,
            "producerSHA256": "0" * 64,
            "inputSHA256": {"package.json": "0" * 64},
            "browser": {"engine": "chromium"},
            "failures": [{"reason": "renderer regression"}],
            "pageErrors": ["Uncaught Error"], "externalRequests": ["https://outside.invalid"],
        }
        original = deepcopy(self.producer_receipt)
        for key, value in mutations.items():
            with self.subTest(key=key):
                self.args.output = self.workspace / ("receipt-" + key)
                self.identity_calls = 0
                self.producer_receipt = deepcopy(original)
                self.producer_receipt[key] = value
                code, record = self.execute()
                self.assertNotEqual(code, 0, key)
                self.assertFalse(record["passed"], key)
                self.assert_not_acceptance(record)

    def test_receipt_browser_version_must_match_the_measured_environment(self):
        self.producer_receipt["browser"] = dict(self.metadata, webkit="different WebKit version")
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)

    def test_producer_input_subset_must_match_the_wrappers_original_inventory(self):
        self.expected_inputs.return_value = dict(self.producer_inputs, **{"package.json": "0" * 64})
        self.producer_receipt["inputSHA256"] = deepcopy(self.expected_inputs.return_value)
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.assertEqual(len(self.producer_invocations()), 0)

    def test_changed_candidate_module_or_source_cannot_pass_even_if_core_matches(self):
        for name in ("candidate/index.js", "source/tests/inspect_er_comment_density.py"):
            with self.subTest(name=name):
                self.args.output = self.workspace / ("changed-" + name.replace("/", "-"))
                self.identity_calls = 0
                self.after = deepcopy(self.before)
                self.after[name] = "0" * 64
                code, record = self.execute()
                self.assertNotEqual(code, 0)
                self.assertFalse(record["passed"])
                self.assertIs(record["inputsUnchanged"], False)
                self.assert_not_acceptance(record)

    def test_changed_environment_cannot_pass(self):
        self.environment_after["browserTimeoutMs"] = 300000
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assertIs(record["environmentUnchanged"], False)
        self.assert_not_acceptance(record)

    def test_input_read_failure_retains_a_failed_diagnostic_without_starting_browser(self):
        self.identities.side_effect = OSError("comparison input is missing")
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assert_not_acceptance(record)
        self.launch.assert_not_called()
        self.assertIn("comparison input is missing", record["error"])

    def test_git_identity_change_invalidates_otherwise_unchanged_inputs(self):
        original = deepcopy(self.git_identity.return_value)
        self.git_identity.side_effect = [original, dict(original, head="f" * 40)]
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assertIs(record["gitUnchanged"], False)
        self.assert_not_acceptance(record)

    def test_final_input_read_failure_cannot_preserve_a_pass(self):
        self.identities.side_effect = [deepcopy(self.before), deepcopy(self.after), OSError("final input read failed")]
        code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assertIn("final input read failed", record["finalInputCheckError"])
        self.assert_not_acceptance(record)

    def test_final_receipt_write_failure_cannot_return_success(self):
        write = diagnostic.write_json
        def fail_terminal_receipt(path, value):
            if path.name == "diagnostic.json" and value.get("finishedAt"):
                raise OSError("final receipt disk write failed")
            write(path, value)
        stderr = io.StringIO()
        with patch.object(diagnostic, "write_json", side_effect=fail_terminal_receipt), redirect_stderr(stderr):
            code, record = self.execute()
        self.assertNotEqual(code, 0)
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])
        self.assertEqual(record["acceptedStageContribution"], 0)
        self.assertIn("final receipt disk write failed", stderr.getvalue())
        self.assertEqual(len(self.producer_invocations()), 1)

    def test_final_receipt_write_failure_keeps_the_original_producer_exit(self):
        self.return_codes["producer"] = 2
        write = diagnostic.write_json
        def fail_terminal_receipt(path, value):
            if path.name == "diagnostic.json" and value.get("finishedAt"):
                raise OSError("final receipt disk write failed")
            write(path, value)
        stderr = io.StringIO()
        with patch.object(diagnostic, "write_json", side_effect=fail_terminal_receipt), redirect_stderr(stderr):
            code, record = self.execute()
        self.assertEqual(code, 2)
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])
        self.assertIn("producer failed with exit code 2", stderr.getvalue())
        self.assertIn("final receipt disk write failed", stderr.getvalue())


class DiagnosticArgumentsTests(unittest.TestCase):
    def test_only_finite_positive_deadlines_are_accepted(self):
        for text in ("0", "-1", "nan", "inf", "-inf", "not-a-number"):
            with self.subTest(text=text):
                with self.assertRaises(argparse.ArgumentTypeError):
                    diagnostic.positive_seconds(text)
        self.assertEqual(diagnostic.positive_seconds(".5"), .5)

    def test_family_command_and_target_command_remain_single_producer_invocations(self):
        previous, output = Path("/fixture/reference"), Path("/fixture/diagnostic")
        family = diagnostic.producer_command("webkit", previous, output, False)
        target = diagnostic.producer_command("webkit", previous, output, True)
        self.assertEqual(target, family + ["--target-only"])
        self.assertEqual(sum(str(part).endswith("inspect_er_comment_density.py") for part in family), 1)
        self.assertIn(previous, family)
        self.assertIn(output / "producer", family)
        self.assertNotIn("--resume", family)


if __name__ == "__main__":
    unittest.main()
