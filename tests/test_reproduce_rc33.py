"""Protect RC33 acceptance identity and completion without launching browsers."""

from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc28 as shared
import reproduce_rc33 as runner


class ReproduceRc33Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc33-runner-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run_number = 0
        self.baseline_bytes = b"fixture final RC32 core"
        self.baseline_sha = sha256(self.baseline_bytes).hexdigest()
        self.previous = self.root / "baselines/rc32/dist"
        self.write("baselines/rc32/dist/zugumi.js", self.baseline_bytes)
        self.rc31_regression = self.root / "baselines/rc31/dist"
        self.rc31_bytes = b"fixture final RC31 self-call and branch defect control"
        self.rc31_sha = sha256(self.rc31_bytes).hexdigest()
        self.write("baselines/rc31/dist/zugumi.js", self.rc31_bytes)
        self.rc30_regression = self.root / "baselines/rc30/dist"
        self.rc30_bytes = b"fixture final RC30 padding and timeline defect control"
        self.rc30_sha = sha256(self.rc30_bytes).hexdigest()
        self.write("baselines/rc30/dist/zugumi.js", self.rc30_bytes)
        self.regression = self.root / "baselines/rc29/dist"
        self.regression_bytes = b"fixture final RC29 inherited defect control"
        self.regression_sha = sha256(self.regression_bytes).hexdigest()
        self.write("baselines/rc29/dist/zugumi.js", self.regression_bytes)
        self.write("package.json", json.dumps({"version": runner.VERSION}))
        audit = {}
        for name in ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"):
            data = ("fixture current " + name).encode()
            self.write("dist/" + name, data)
            audit[name] = {"sha256": sha256(data).hexdigest()}
        self.write("evidence/bundle-contents.json", json.dumps({"files": audit}))
        self.write("comparison/vendor/mermaid-12.2.0.min.js", b"fixture Mermaid")
        self.catalogue_paths = {}
        self.catalogue_hashes = {}
        for engine in runner.ENGINES:
            path = f"evidence/rc32/acceptance-2/development-{engine}.json"
            self.write(path, json.dumps({
                "version": runner.BASELINE_VERSION, "coreSHA256": self.baseline_sha,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "measurement": 9}],
            }))
            self.catalogue_paths[engine] = self.root / path
            self.catalogue_hashes[engine] = sha256((self.root / path).read_bytes()).hexdigest()
        self.contract_inputs = {
            "src/fixture.ts": "export const fixture = true;\n",
            "tests/fixture.py": "# Fictional browser verifier\n",
            "tests/browser_fixture.ts": "export const measure = true;\n",
            "scripts/fixture.py": "# Fictional shared measurement helper\n",
            "scripts/browser-lock.json": '{"chromium": "fixture"}\n',
            "fixtures/sequence-cases/reply.mmd": "sequenceDiagram\nA->>B: Request\nB-->>A: Reply\n",
            "fixtures/sequence-cases/manifest.json": '{"cases": []}\n',
            "examples/browser.html": "<!doctype html><title>Fixture consumer</title>\n",
            "comparison/catalog.js": "window.FICTIONAL_CASES = [];\n",
            "comparison/style.css": "svg { color: #000; }\n",
        }
        for path, content in self.contract_inputs.items():
            self.write(path, content)
        self.runtime = self.root / "runtime.zip"
        scripts = {"dist/" + name: row["sha256"] for name, row in audit.items() if name != "index.js"}
        with ZipFile(self.runtime, "w") as archive:
            archive.writestr("runtime.json", json.dumps({
                "version": runner.VERSION, "scripts": scripts,
                "mermaid": {"sha256": sha256(b"fixture Mermaid").hexdigest()},
            }))
            for name in scripts:
                archive.write(self.root / name, name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def run_fixture(self, *, action=None, arguments=(), browsers=("chromium",), output=None):
        self.run_number += 1
        output = output or self.root / f"attempt-{self.run_number}"
        argv = ["reproduce_rc33.py", "--previous-dist", str(self.previous),
                "--regression-dist", str(self.regression), "--rc31-regression-dist", str(self.rc31_regression), "--rc30-regression-dist", str(self.rc30_regression),
                "--runtime", str(self.runtime),
                "--output", str(output)]
        for browser in browsers:
            argv.extend(("--browser", browser))
        argv.extend(arguments)
        commands = []
        execute = subprocess.run

        def dispatch(command, **kwargs):
            if command[0] == "git":
                return execute(command, **kwargs)
            commands.append(command)
            target = Path(command[command.index("--output") + 1])
            if target.suffix != ".json":
                engine = command[command.index("--browser") + 1]
                producer = Path(command[1]).stem.removeprefix("inspect_").replace("_", "-")
                if producer == "module-browser":
                    producer = "module"
                target /= producer + "-" + engine + ".json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({"fictionalProducer": Path(command[1]).name}))
            if action is not None:
                return action(command, **kwargs)
            return subprocess.CompletedProcess(command, 0)

        with patch.object(runner, "ROOT", self.root), patch.object(shared, "ROOT", self.root), \
             patch.object(runner, "RC32_CORE", self.baseline_sha), \
             patch.object(runner, "RC29_REGRESSION_CORE", self.regression_sha), \
             patch.object(runner, "RC31_REGRESSION_CORE", self.rc31_sha), \
             patch.object(runner, "RC30_REGRESSION_CORE", self.rc30_sha), \
             patch.object(runner, "RC32_CATALOGUE_SHA256", self.catalogue_hashes), \
             patch.object(runner.sys, "argv", argv), \
             patch.object(runner.subprocess, "run", side_effect=dispatch), redirect_stdout(io.StringIO()):
            code = runner.main()
        return code, commands, json.loads((output / "acceptance.json").read_text())

    def test_compact_source_binds_build_archive_helpers_manuscripts_and_playground(self):
        code, commands, record = self.run_fixture()
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 17)
        self.assertTrue(record["passed"])
        self.assertIsNone(record["sourceCommit"])
        self.assertFalse(record["completeAcceptance"])
        self.assertEqual(record["baselineCoreSHA256"], self.baseline_sha)
        self.assertEqual(record["baselineVersion"], "0.1.0-rc.32")
        self.assertEqual(record["runtimeArchiveSHA256"], sha256(self.runtime.read_bytes()).hexdigest())
        for name in self.contract_inputs:
            self.assertEqual(record["inputSHA256"][name], sha256((self.root / name).read_bytes()).hexdigest())
        self.assertEqual(record["inputSHA256"]["catalogueBaseline-chromium"], self.catalogue_hashes["chromium"])
        self.assertNotIn("licenseAmendmentComparison", record["inputSHA256"])

    def test_full_acceptance_requires_new_comparisons_and_all_historical_controls(self):
        code, commands, record = self.run_fixture(browsers=())
        names = (
            "sequence-participant-wrap", "er-four-table-fit", "er-cycle-fit",
            "sequence-caption-space", "er-branch-fit",
            "er-cell-padding", "box-padding", "timeline-title-clearance",
            "sequence-caption-replies", "class-authored-titles", "native-provider-errors",
            "request-isolation", "module", "example", "runtime", "catalogue", "catalogue-comparison",
        )
        expected = [f"{name}-{engine}" for engine in ("chromium", "webkit") for name in names]
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 34)
        self.assertEqual(record["requiredStages"], expected)
        self.assertEqual(record["selectedStages"], expected)
        self.assertEqual([step["name"] for step in record["steps"]], expected)
        self.assertTrue(all(step["status"] == "passed" for step in record["steps"]))
        self.assertTrue(record["fullAcceptanceRequested"])
        self.assertTrue(record["completeAcceptance"])
        paths = set()
        for step in record["steps"]:
            artifacts = step["artifactsSHA256"]
            self.assertEqual(set(artifacts), set(runner.artifact_paths_for_stage(step["name"])))
            self.assertTrue(paths.isdisjoint(artifacts))
            paths.update(artifacts)
        self.assertEqual(len(paths), 34)

    def test_successful_exit_without_its_receipt_is_not_a_passed_stage(self):
        output = self.root / "missing-receipt"
        target = output / "sequence-participant-wrap/chromium/sequence-participant-wrap-chromium.json"

        def remove_receipt(command, **kwargs):
            target.unlink()
            return subprocess.CompletedProcess(command, 0)

        code, commands, record = self.run_fixture(action=remove_receipt, output=output)
        self.assertEqual((code, len(commands)), (1, 1))
        self.assertEqual(record["steps"][0]["status"], "failed")
        self.assertIn("regular receipt", record["error"])
        self.assertFalse(record["passed"])

    def test_malformed_and_external_receipts_are_rejected(self):
        for mode in ("malformed", "not-object", "external-symlink"):
            with self.subTest(mode=mode):
                output = self.root / mode
                target = output / "sequence-participant-wrap/chromium/sequence-participant-wrap-chromium.json"

                def change_receipt(command, **kwargs):
                    if mode == "external-symlink":
                        target.unlink()
                        target.symlink_to(self.catalogue_paths["chromium"])
                    else:
                        target.write_text("invalid JSON" if mode == "malformed" else "[]")
                    return subprocess.CompletedProcess(command, 0)

                code, commands, record = self.run_fixture(action=change_receipt, output=output)
                self.assertEqual((code, len(commands)), (1, 1))
                self.assertFalse(record["passed"])
                self.assertNotIn("artifactsSHA256", record["steps"][0])

    def test_later_stage_cannot_replace_an_already_accepted_receipt(self):
        output = self.root / "replaced-receipt"
        target = output / "sequence-participant-wrap/chromium/sequence-participant-wrap-chromium.json"
        calls = 0

        def replace_receipt(command, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                target.write_text('{"measurements":"replaced after its stage"}')
            return subprocess.CompletedProcess(command, 0)

        code, commands, record = self.run_fixture(action=replace_receipt, output=output, browsers=())
        self.assertEqual((code, len(commands)), (1, 2))
        self.assertIn("accepted stage receipt changed", record["error"])
        self.assertFalse(record["completeAcceptance"])
        self.assertEqual([step["status"] for step in record["steps"]], ["passed", "failed"])
        expected = sha256(json.dumps({"fictionalProducer": "inspect_sequence_participant_wrap.py"}).encode()).hexdigest()
        self.assertEqual(record["steps"][0]["artifactsSHA256"], {
            "sequence-participant-wrap/chromium/sequence-participant-wrap-chromium.json": expected,
        })

    def test_focused_probes_use_real_previous_and_current_builds_without_quick_modes(self):
        code, commands, _ = self.run_fixture()
        self.assertEqual(code, 0)
        for command in commands[:3]:
            self.assertEqual(command[command.index("--previous-dist") + 1], str(self.previous))
        for command in commands[3:5]:
            self.assertEqual(command[command.index("--previous-dist") + 1], str(self.rc31_regression))
        for command in commands[5:8]:
            self.assertEqual(command[command.index("--previous-dist") + 1], str(self.rc30_regression))
        for command in commands[8:11]:
            self.assertEqual(command[command.index("--previous-dist") + 1], str(self.regression))
        for command in commands[:11]:
            self.assertEqual(command[command.index("--dist") + 1], str(self.root / "dist"))
            self.assertNotIn("--target-only", command)
            self.assertNotIn("--quick", command)
        self.assertIn("--strict-environment", commands[10])
        self.assertIn("inspect_native_provider_errors.py", commands[10][1])

    def test_each_stage_identifies_its_release_comparison_or_historical_regression_role(self):
        code, _, record = self.run_fixture(browsers=())
        self.assertEqual(code, 0)
        self.assertEqual(record["regressionBaselineVersion"], "0.1.0-rc.29")
        self.assertEqual(record["regressionCoreSHA256"], self.regression_sha)
        self.assertEqual(record["inputSHA256"]["historicalRegressionCore"], self.regression_sha)
        for step in record["steps"]:
            baseline = step["baseline"]
            self.assertEqual(baseline, record["stageBaselines"][step["name"]])
            if step["name"].startswith(("sequence-participant-wrap-", "er-four-table-fit-", "er-cycle-fit-", "catalogue-comparison-")):
                self.assertEqual(baseline, {
                    "role": "previous-release", "version": "0.1.0-rc.32", "coreSHA256": self.baseline_sha,
                })
            elif step["name"].startswith(("sequence-caption-space-", "er-branch-fit-")):
                self.assertEqual(baseline, {
                    "role": "historical-regression", "version": "0.1.0-rc.31", "coreSHA256": self.rc31_sha,
                })
            elif step["name"].startswith(("er-cell-padding-", "box-padding-", "timeline-title-clearance-")):
                self.assertEqual(baseline, {
                    "role": "historical-regression", "version": "0.1.0-rc.30", "coreSHA256": self.rc30_sha,
                })
            elif step["name"].startswith(("sequence-caption-replies-", "class-authored-titles-", "native-provider-errors-")):
                self.assertEqual(baseline, {
                    "role": "historical-regression", "version": "0.1.0-rc.29", "coreSHA256": self.regression_sha,
                })
            else:
                self.assertEqual(baseline, {
                    "role": "current-build", "version": runner.VERSION,
                    "coreSHA256": record["coreSHA256"],
                })

    def test_catalogue_comparison_checks_the_same_exact_previous_bundle(self):
        _, commands, _ = self.run_fixture()
        command = commands[-1]
        self.assertEqual(command[command.index("--before") + 1], str(self.catalogue_paths["chromium"]))
        self.assertEqual(command[command.index("--before-bundle") + 1], str(self.previous / "zugumi.js"))
        self.assertEqual(command[command.index("--after-bundle") + 1], str(self.root / "dist/zugumi.js"))
        self.assertEqual(command[command.index("--before-version") + 1], "0.1.0-rc.32")
        self.assertEqual(command[command.index("--after-version") + 1], "0.1.0-rc.33")

    def test_stage_filter_and_single_browser_never_claim_complete_acceptance(self):
        code, commands, record = self.run_fixture(browsers=(), arguments=("--only", "request-isolation-chromium"))
        self.assertEqual((code, len(commands)), (0, 1))
        self.assertTrue(record["passed"])
        self.assertFalse(record["fullAcceptanceRequested"])
        self.assertFalse(record["completeAcceptance"])
        self.assertIn("--strict-environment", commands[0])

    def test_duplicate_browser_selection_does_not_repeat_stages(self):
        code, commands, record = self.run_fixture(browsers=("chromium", "chromium"))
        self.assertEqual((code, len(commands)), (0, 17))
        self.assertFalse(record["completeAcceptance"])

    def test_wrong_package_version_fails_before_running_any_stage(self):
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("pinned to 0.1.0-rc.33", record["error"])

    def test_swapping_the_previous_release_into_the_rc31_defect_role_fails_before_browser_work(self):
        self.write("baselines/rc31/dist/zugumi.js", self.baseline_bytes)
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("exact final RC31 regression", record["error"])

    def test_wrong_previous_core_fails_before_running_any_stage(self):
        self.write("baselines/rc32/dist/zugumi.js", b"modified baseline")
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("exact final RC32", record["error"])

    def test_swapping_the_previous_release_into_the_rc30_defect_role_fails_before_browser_work(self):
        self.write("baselines/rc30/dist/zugumi.js", self.baseline_bytes)
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("exact final RC30 regression", record["error"])
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])

    def test_wrong_historical_regression_core_cannot_be_reported_as_a_current_release_comparison(self):
        self.write("baselines/rc29/dist/zugumi.js", self.baseline_bytes)
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("exact final RC29 regression", record["error"])
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])

    def test_catalogue_measurement_edits_fail_even_if_version_and_core_still_match(self):
        path = self.catalogue_paths["chromium"]
        baseline = json.loads(path.read_text())
        baseline["cases"][0]["measurement"] = 12
        path.write_text(json.dumps(baseline))
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertIn("catalogue SHA-256 differs", record["error"])
        self.assertFalse(record["passed"])

    def test_catalogue_identity_is_explicit_even_for_an_allowed_fixture_hash(self):
        path = self.catalogue_paths["chromium"]
        original = path.read_bytes()
        for key, value in (
            ("version", "0.1.0-rc.28"), ("coreSHA256", "unrelated"),
            ("strictEnvironment", False), ("strictEnvironment", 1),
            ("browser", {"engine": "webkit"}),
        ):
            with self.subTest(key=key, value=value):
                baseline = json.loads(original)
                baseline[key] = value
                path.write_text(json.dumps(baseline))
                self.catalogue_hashes["chromium"] = sha256(path.read_bytes()).hexdigest()
                code, commands, record = self.run_fixture()
                self.assertEqual((code, commands), (1, []))
                self.assertIn("catalogue identity", record["error"])

    def test_missing_baseline_receipt_fails_before_starting_browser_work(self):
        self.catalogue_paths["chromium"].unlink()
        code, commands, record = self.run_fixture()
        self.assertEqual((code, commands), (1, []))
        self.assertFalse(record["passed"])
        self.assertIn("FileNotFoundError", record["error"])

    def test_contract_edits_or_removals_fail_the_active_stage_and_stop_the_run(self):
        paths = [self.root / name for name in self.contract_inputs]
        paths += [self.previous / "zugumi.js", self.regression / "zugumi.js", self.rc30_regression / "zugumi.js", self.catalogue_paths["chromium"], self.runtime]
        for path in paths:
            for remove in (False, True):
                with self.subTest(path=path.relative_to(self.root), remove=remove):
                    original = path.read_bytes()

                    def change(command, **kwargs):
                        if remove:
                            path.unlink()
                        else:
                            path.write_bytes(b"changed during acceptance")
                        return subprocess.CompletedProcess(command, 0)

                    try:
                        code, commands, record = self.run_fixture(action=change)
                    finally:
                        path.write_bytes(original)
                    self.assertEqual((code, len(commands)), (1, 1))
                    self.assertFalse(record["passed"])
                    self.assertFalse(record["completeAcceptance"])
                    self.assertEqual(record["steps"][0]["status"], "failed")

    def test_failed_stage_retains_earlier_logs_and_cannot_claim_full_acceptance(self):
        calls = 0

        def fail_second(command, **kwargs):
            nonlocal calls
            calls += 1
            kwargs["stdout"].write("first probe passed\n" if calls == 1 else "second probe failed\n")
            return subprocess.CompletedProcess(command, 0 if calls == 1 else 7)

        output = self.root / "failed-attempt"
        code, commands, record = self.run_fixture(action=fail_second, browsers=(), output=output)
        self.assertEqual((code, len(commands)), (7, 2))
        self.assertTrue(record["fullAcceptanceRequested"])
        self.assertFalse(record["completeAcceptance"])
        self.assertFalse(record["passed"])
        self.assertEqual([step["status"] for step in record["steps"]], ["passed", "failed"])
        for step in record["steps"]:
            self.assertEqual(step["logSHA256"], sha256((output / step["log"]).read_bytes()).hexdigest())

    def test_new_source_inputs_invalidate_the_run_instead_of_evading_the_initial_hash_map(self):
        for name in ("src/added.ts", "tests/added.py", "fixtures/added/example.mmd", "comparison/added.js"):
            with self.subTest(name=name):
                def add_input(command, **kwargs):
                    self.write(name, "New input after the initial inventory\n")
                    return subprocess.CompletedProcess(command, 0)

                try:
                    code, commands, record = self.run_fixture(action=add_input, browsers=())
                finally:
                    (self.root / name).unlink()
                self.assertEqual((code, len(commands)), (1, 1))
                self.assertFalse(record["passed"])
                self.assertFalse(record["completeAcceptance"])
                self.assertEqual(record["steps"][0]["status"], "failed")
                self.assertIn("inputs changed during", record["error"])

    def test_interrupt_preserves_a_failed_active_stage_and_returns_130(self):
        def interrupt(command, **kwargs):
            kwargs["stdout"].write("interrupted probe\n")
            raise KeyboardInterrupt()

        code, commands, record = self.run_fixture(action=interrupt, browsers=())
        self.assertEqual((code, len(commands)), (130, 1))
        self.assertEqual(record["status"], "interrupted")
        self.assertEqual(record["steps"][0]["status"], "failed")
        self.assertIn("logSHA256", record["steps"][0])
        self.assertFalse(record["completeAcceptance"])

    def test_existing_output_is_preserved_even_when_the_new_baseline_is_wrong(self):
        output = self.root / "earlier-attempt"
        output.mkdir()
        receipt = output / "acceptance.json"
        original = b'{"passed":true,"sourceCommit":"earlier"}\n'
        receipt.write_bytes(original)
        self.write("baselines/rc32/dist/zugumi.js", b"wrong")
        with self.assertRaisesRegex(ValueError, "new output directory"):
            self.run_fixture(output=output)
        self.assertEqual(receipt.read_bytes(), original)
        self.assertEqual(list(output.iterdir()), [receipt])

    def test_existing_dangling_output_symlink_is_not_followed(self):
        target = self.root / "not-created"
        output = self.root / "linked-attempt"
        output.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "new output directory"):
            self.run_fixture(output=output)
        self.assertTrue(output.is_symlink())
        self.assertFalse(target.exists())

    def test_unknown_stage_keeps_a_failed_new_receipt_without_running_commands(self):
        code, commands, record = self.run_fixture(arguments=("--only", "unknown-stage"))
        self.assertEqual((code, commands), (1, []))
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])
        self.assertIn("Unknown acceptance stage", record["error"])


if __name__ == "__main__":
    unittest.main()
