"""A release cannot be accepted with mixed inputs, missing output, or skipped stages."""

from contextlib import ExitStack, redirect_stdout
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
import reproduce_rc34 as runner


class Rc34AcceptanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc34-runner-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.number = 0
        self.dist = {}
        self.cores = {}
        for role in ("previous", *runner.HISTORICAL_CORES):
            self.dist[role] = self.root / role
            content = ("fictional " + role).encode()
            self.write(role + "/zugumi.js", content)
            self.cores[role] = sha256(content).hexdigest()
        self.write("package.json", json.dumps({"version": runner.VERSION}))
        self.write("src/example.ts", "export const fictional = true;\n")
        self.write("fixtures/example.mmd", "flowchart LR\nA --> B\n")
        self.write("scripts/example.py", "# Fictional measurement helper\n")
        self.write("comparison/vendor/mermaid-12.2.0.min.js", "fictional provider")
        audit = {}
        for name in ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"):
            data = ("fictional current " + name).encode()
            self.write("dist/" + name, data)
            audit[name] = {"sha256": sha256(data).hexdigest()}
        self.write("evidence/bundle-contents.json", json.dumps({"files": audit}))
        self.catalogues = {}
        for engine in runner.ENGINES:
            file = f"evidence/rc33/acceptance-2/development-{engine}.json"
            self.write(file, json.dumps({"version": runner.BASELINE_VERSION,
                       "coreSHA256": self.cores["previous"], "strictEnvironment": True,
                       "browser": {"engine": engine}}))
            self.catalogues[engine] = sha256((self.root / file).read_bytes()).hexdigest()
        self.runtime = self.root / "runtime.zip"
        scripts = {"dist/" + name: row["sha256"] for name, row in audit.items() if name != "index.js"}
        with ZipFile(self.runtime, "w") as archive:
            archive.writestr("runtime.json", json.dumps({"version": runner.VERSION, "scripts": scripts,
                             "mermaid": {"sha256": sha256(b"fictional provider").hexdigest()}}))
            for name in scripts:
                archive.write(self.root / name, name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def run_case(self, *, extra=(), action=None, engines=(), output=None):
        self.number += 1
        output = output or self.root / f"attempt-{self.number}"
        argv = ["reproduce_rc34.py", "--previous-dist", str(self.dist["previous"]),
                "--runtime", str(self.runtime), "--output", str(output)]
        for role in runner.HISTORICAL_CORES:
            argv += ["--" + role + "-regression-dist", str(self.dist[role])]
        for engine in engines:
            argv += ["--browser", engine]
        argv += list(extra)
        executed = []
        real_run = subprocess.run
        with ExitStack() as stack:
            stack.enter_context(patch.object(runner, "ROOT", self.root))
            stack.enter_context(patch.object(shared, "ROOT", self.root))
            stack.enter_context(patch.object(runner, "BASELINE_CORE", self.cores["previous"]))
            stack.enter_context(patch.object(runner, "HISTORICAL_CORES", {
                role: self.cores[role] for role in runner.HISTORICAL_CORES
            }))
            stack.enter_context(patch.object(runner, "CATALOGUE_SHA256", self.catalogues))
            stack.enter_context(patch.object(runner.sys, "argv", argv))
            commands = {tuple(str(part) for part in stage.command): stage
                        for stage in runner.stages(self.dist, output, runner.ENGINES, self.runtime)}

            def dispatch(command, **kwargs):
                if command[0] == "git":
                    return real_run(command, **kwargs)
                stage = commands[tuple(command)]
                target = output / stage.artifact
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps({"passed": True, "fictionalProducer": stage.name}))
                executed.append(stage)
                code = action(stage, target, output) if action else 0
                return subprocess.CompletedProcess(command, code or 0)

            stack.enter_context(patch.object(runner.subprocess, "run", side_effect=dispatch))
            stack.enter_context(redirect_stdout(io.StringIO()))
            code = runner.main()
        return code, executed, json.loads((output / "acceptance.json").read_text())

    def test_complete_run_requires_both_browsers_and_each_distinct_stage(self):
        code, stages, record = self.run_case()
        self.assertEqual(code, 0)
        self.assertEqual(len(stages), 38)
        self.assertTrue(record["passed"])
        self.assertTrue(record["completeAcceptance"])
        self.assertEqual(record["requiredStages"], [stage.name for stage in stages])
        self.assertEqual(len({stage.artifact for stage in stages}), 38)
        self.assertEqual(record["stageBaselines"]["state-terminals-webkit"]["role"], "previous-release")
        self.assertEqual(record["stageBaselines"]["c4-authored-captions-chromium"]["role"], "previous-release")
        self.assertEqual(record["stageBaselines"]["er-cycle-fit-chromium"]["version"], "0.1.0-rc.32")
        self.assertEqual(record["stageBaselines"]["runtime-chromium"]["role"], "current-build")
        self.assertIn("src/example.ts", record["inputSHA256"])

    def test_partial_success_is_not_complete_acceptance(self):
        for arguments, engines in ((("--only", "state-terminals-chromium"), ()), ((), ("webkit",))):
            with self.subTest(arguments=arguments, engines=engines):
                code, stages, record = self.run_case(extra=arguments, engines=engines)
                self.assertEqual(code, 0)
                self.assertTrue(record["passed"])
                self.assertFalse(record["completeAcceptance"])
                self.assertLess(len(stages), len(record["requiredStages"]))

    def test_source_changes_and_new_fixtures_stop_the_current_run(self):
        for name in ("src/example.ts", "fixtures/new-example.mmd", "scripts/example.py"):
            with self.subTest(name=name):
                def alter(stage, target, output):
                    self.write(name, "changed during the run")
                code, stages, record = self.run_case(action=alter)
                self.assertEqual((code, len(stages)), (1, 1))
                self.assertFalse(record["passed"])
                self.assertFalse(record["completeAcceptance"])
                self.assertEqual(record["steps"][0]["status"], "failed")
                self.assertIn("changed", record["error"])

    def test_missing_false_malformed_and_escaped_receipts_fail(self):
        for mode in ("missing", "false", "malformed", "list", "symlink"):
            with self.subTest(mode=mode):
                def alter(stage, target, output):
                    if mode in ("missing", "symlink"):
                        target.unlink()
                        if mode == "symlink":
                            target.symlink_to(self.root / "package.json")
                    else:
                        target.write_text({"false": '{"passed":false}', "malformed": "[", "list": "[]"}[mode])
                code, stages, record = self.run_case(action=alter)
                self.assertEqual((code, len(stages)), (1, 1))
                self.assertFalse(record["passed"])

    def test_an_earlier_receipt_cannot_change_during_a_later_stage(self):
        first = None

        def alter(stage, target, output):
            nonlocal first
            if first is None:
                first = target
            else:
                first.write_text('{"passed":true,"changed":true}')

        code, stages, record = self.run_case(action=alter)
        self.assertEqual((code, len(stages)), (1, 2))
        self.assertFalse(record["completeAcceptance"])
        self.assertIn("earlier receipt changed", record["error"])

    def test_process_failure_is_retained_and_existing_output_is_never_reused(self):
        output = self.root / "failed-output"
        code, stages, record = self.run_case(action=lambda *_: 9, output=output)
        self.assertEqual((code, len(stages)), (1, 1))
        self.assertEqual(record["steps"][0]["exitCode"], 9)
        before = (output / "acceptance.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "never overwritten"):
            self.run_case(output=output)
        self.assertEqual((output / "acceptance.json").read_bytes(), before)

    def test_zero_exit_cannot_override_explicit_partial_or_failed_receipt(self):
        for fields in ({"partial": True}, {"status": "failed"}, {"failures": ["failed safeguard"]},
                       {"pageErrors": ["rendering error"]}, {"externalRequests": ["unexpected connection"]}):
            with self.subTest(fields=fields):
                def alter(stage, target, output):
                    target.write_text(json.dumps({"passed": True, **fields}))
                code, stages, record = self.run_case(action=alter)
                self.assertEqual((code, len(stages)), (1, 1))
                self.assertFalse(record["completeAcceptance"])
                self.assertEqual(record["steps"][0]["status"], "failed")

    def test_wrong_baseline_stops_before_running_a_browser(self):
        (self.dist["rc32"] / "zugumi.js").write_text("wrong build")
        code, stages, record = self.run_case()
        self.assertEqual((code, stages), (1, []))
        self.assertIn("pinned rc32", record["error"])
        self.assertFalse(record["passed"])


if __name__ == "__main__":
    unittest.main()
