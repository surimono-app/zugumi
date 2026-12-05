"""Verify acceptance orchestration and input identity without starting browsers."""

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
import reproduce_rc28 as runner


class ReproduceRc28Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-runner-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.output = self.root / "result"
        self.previous = self.root / "previous"
        self.previous.mkdir()
        (self.previous / "zugumi.js").write_bytes(b"fixture RC27 core")
        self.baseline_sha = sha256(b"fixture RC27 core").hexdigest()
        (self.root / "package.json").write_text('{"version":"0.1.0-rc.28"}')
        (self.root / "dist").mkdir()
        self.audit = {}
        for name in ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"):
            data = ("fixture " + name).encode()
            (self.root / "dist" / name).write_bytes(data)
            self.audit[name] = {"sha256": sha256(data).hexdigest()}
        (self.root / "evidence").mkdir()
        (self.root / "evidence/bundle-contents.json").write_text(json.dumps({"files": self.audit}))
        self.vendor = self.root / "comparison/vendor/mermaid-12.2.0.min.js"
        self.vendor.parent.mkdir(parents=True)
        self.vendor.write_bytes(b"fixture Mermaid")
        self.runtime = self.root / "runtime.zip"
        self.make_runtime()
        self.receipt = self.output / "acceptance-run-chromium.json"

    def make_runtime(self, version="0.1.0-rc.28", altered_bytes=False, extra_mermaid=False):
        scripts = {"dist/" + name: row["sha256"] for name, row in self.audit.items() if name != "index.js"}
        mermaid_sha = sha256(self.vendor.read_bytes()).hexdigest()
        if extra_mermaid:
            scripts["dist/mermaid-12.2.0.min.js"] = mermaid_sha
        with ZipFile(self.runtime, "w") as archive:
            archive.writestr("runtime.json", json.dumps({
                "version": version, "scripts": scripts, "mermaid": {"sha256": mermaid_sha},
            }))
            for name in scripts:
                data = self.vendor.read_bytes() if name.endswith("mermaid-12.2.0.min.js") else (self.root / name).read_bytes()
                archive.writestr(name, b"different bytes" if altered_bytes and name == "dist/zugumi.js" else data)

    def run_fixture(self, action=None):
        argv = ["reproduce_rc28.py", "--previous-dist", str(self.previous), "--runtime", str(self.runtime),
                "--output", str(self.output), "--browser", "chromium"]
        stages = [("first", ["fixture-first"]), ("second", ["fixture-second"])]
        if action is None:
            action = lambda command, **kwargs: subprocess.CompletedProcess(command, 0)
        with patch.object(runner, "ROOT", self.root), patch.object(runner, "RC27_CORE", self.baseline_sha), \
             patch.object(runner.sys, "argv", argv), patch.object(runner, "commands", return_value=iter(stages)), \
             patch.object(runner.subprocess, "run", side_effect=action) as called, redirect_stdout(io.StringIO()):
            code = runner.main()
        return code, called.call_count, json.loads(self.receipt.read_text())

    def previous_success(self):
        self.output.mkdir(exist_ok=True)
        self.receipt.write_text('{"passed":true,"startedAt":"earlier run"}')

    def test_success_binds_all_build_scripts_and_runtime_bytes(self):
        code, calls, record = self.run_fixture()
        self.assertEqual((code, calls), (0, 2))
        self.assertTrue(record["passed"])
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["runtimeArchiveSHA256"], sha256(self.runtime.read_bytes()).hexdigest())
        for name, row in self.audit.items():
            self.assertEqual(record["inputSHA256"]["dist/" + name], row["sha256"])
        self.assertEqual(record["selectedStages"], ["first", "second"])
        self.assertTrue(all(step["status"] == "passed" and step["exitCode"] == 0 for step in record["steps"]))

    def test_runtime_version_and_payload_must_match_current_build_before_any_stage(self):
        for values in ({"version": "0.1.0-rc.27"}, {"altered_bytes": True}):
            with self.subTest(values=values):
                self.previous_success()
                self.make_runtime(**values)
                code, calls, record = self.run_fixture()
                self.assertEqual((code, calls), (1, 0))
                self.assertFalse(record["passed"])
                self.assertEqual(record["status"], "failed")
                self.assertNotEqual(record["startedAt"], "earlier run")

    def test_self_contained_runtime_may_include_the_matching_vendored_mermaid(self):
        self.make_runtime(extra_mermaid=True)
        self.assertEqual(self.run_fixture()[0], 0)

    def test_startup_exception_and_interrupt_replace_stale_success(self):
        for error, expected in ((OSError("controlled startup failure"), 1), (KeyboardInterrupt(), 130)):
            with self.subTest(error=type(error).__name__):
                self.previous_success()

                def fail(command, **kwargs):
                    pending = json.loads(self.receipt.read_text())
                    self.assertFalse(pending["passed"])
                    self.assertEqual(pending["steps"][0]["status"], "running")
                    raise error

                code, calls, record = self.run_fixture(fail)
                self.assertEqual((code, calls), (expected, 1))
                self.assertFalse(record["passed"])
                self.assertEqual(record["steps"][0]["status"], "failed")
                self.assertIsNone(record["steps"][0]["exitCode"])
                self.assertIn(type(error).__name__, record["error"])

    def test_nonzero_stage_stops_following_stages_and_records_actual_exit(self):
        code, calls, record = self.run_fixture(lambda command, **kwargs: subprocess.CompletedProcess(command, 7))
        self.assertEqual((code, calls), (7, 1))
        self.assertFalse(record["passed"])
        self.assertEqual(record["steps"][0]["exitCode"], 7)
        self.assertEqual(record["status"], "failed")

    def test_changed_noncore_asset_or_runtime_aborts_after_the_current_stage(self):
        for target in ("dist/index.js", "dist/surimono-bridge.js", "runtime.zip"):
            with self.subTest(target=target):
                path = self.root / target
                original = path.read_bytes()

                def change(command, **kwargs):
                    path.write_bytes(b"changed during acceptance")
                    return subprocess.CompletedProcess(command, 0)

                code, calls, record = self.run_fixture(change)
                self.assertEqual((code, calls), (1, 1))
                self.assertFalse(record["passed"])
                self.assertIn("inputs changed", record["error"])
                path.write_bytes(original)

    def test_stale_audit_and_invalid_baseline_cannot_retain_an_old_pass(self):
        for target in (self.root / "dist/index.js", self.previous / "zugumi.js"):
            with self.subTest(target=target):
                original = target.read_bytes()
                target.write_bytes(b"unexpected input")
                self.previous_success()
                code, calls, record = self.run_fixture()
                self.assertEqual((code, calls), (1, 0))
                self.assertFalse(record["passed"])
                target.write_bytes(original)

    def test_stage_inventory_keeps_the_browser_example_and_catalogue_comparison(self):
        names = [name for name, _ in runner.commands(self.previous, self.output, ["chromium"], self.runtime, "bun")]
        self.assertIn("example-chromium", names)
        self.assertIn("catalogue-comparison-chromium", names)
        self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
