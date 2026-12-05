"""Protect RC29 provenance and immutable acceptance runs without browsers."""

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
import reproduce_rc29 as runner


class OptionalSourceCommitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-optional-git-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def git(self, repository, *args):
        return subprocess.check_output([
            "git", "-C", str(repository), "-c", "user.name=Zugumi Test",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
            *args,
        ], text=True, stderr=subprocess.PIPE).strip()

    def repository(self, name, *, commit=True):
        directory = self.root / name
        directory.mkdir()
        self.git(directory, "init", "--quiet", "-b", "main")
        if commit:
            (directory / "README.md").write_text("Fictional source archive\n")
            self.git(directory, "add", "README.md")
            self.git(directory, "commit", "--quiet", "-m", "Fixture source")
        return directory

    def test_exact_repository_root_returns_its_actual_commit(self):
        repository = self.repository("source checkout")
        self.assertEqual(runner.optional_source_commit(repository), self.git(repository, "rev-parse", "HEAD"))

    def test_archive_without_git_metadata_has_no_source_commit(self):
        self.assertIsNone(runner.optional_source_commit(self.root))

    def test_unborn_repository_has_no_source_commit(self):
        self.assertIsNone(runner.optional_source_commit(self.repository("unborn", commit=False)))

    def test_archive_inside_another_repository_does_not_inherit_its_commit(self):
        enclosing = self.repository("unrelated")
        archive = enclosing / "extracted-compact-source"
        archive.mkdir()
        self.assertIsNotNone(runner.optional_source_commit(enclosing))
        self.assertIsNone(runner.optional_source_commit(archive))

    def test_git_binary_is_optional(self):
        with patch.object(runner.subprocess, "run", side_effect=FileNotFoundError("git is not installed")):
            self.assertIsNone(runner.optional_source_commit(self.root))


class ReproduceRc29Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc29-runner-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.run_number = 0
        self.baseline_bytes = b"fixture MIT RC28 core"
        self.baseline_sha = sha256(self.baseline_bytes).hexdigest()
        self.catalogue_sha = sha256(b"fixture initial RC28 core").hexdigest()
        self.previous = self.root / "baselines/rc28/dist"
        self.write("baselines/rc28/dist/zugumi.js", self.baseline_bytes)
        self.write("package.json", json.dumps({"version": runner.VERSION}))
        audit = {}
        for name in ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"):
            data = ("fixture " + name).encode()
            self.write("dist/" + name, data)
            audit[name] = {"sha256": sha256(data).hexdigest()}
        self.write("evidence/bundle-contents.json", json.dumps({"files": audit}))
        self.write("comparison/vendor/mermaid-12.2.0.min.js", b"fixture Mermaid")
        for engine in ("chromium", "webkit"):
            self.write(f"evidence/rc28/development-{engine}.json", json.dumps({
                "version": "0.1.0-rc.28", "coreSHA256": self.catalogue_sha,
            }))
        self.amendment = {
            "passed": True,
            "files": [{"file": "zugumi.js", "beforeSHA256": self.catalogue_sha,
                       "afterSHA256": self.baseline_sha, "executablePayloadIdentical": True}],
        }
        self.amendment_path = "evidence/rc28/license-mit/payload-comparison.json"
        self.write(self.amendment_path, json.dumps(self.amendment))
        self.contract_inputs = {
            "src/fixture.ts": "export const fixture = true;\n",
            "tests/fixture.py": "# A fixture browser verifier\n",
            "fixtures/rc29-flowchart-cases/near-coincident-branches.mmd": "flowchart TB\nA --> B\n",
            "fixtures/rc29-flowchart-cases/manifest.json": '{"cases": []}\n',
            "scripts/browser-lock.json": '{"chromium": "fixture"}\n',
            "examples/browser.html": "<!doctype html><title>Fixture consumer</title>\n",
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
        argv = ["reproduce_rc29.py", "--previous-dist", str(self.previous), "--runtime", str(self.runtime),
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
            if action is not None:
                return action(command, **kwargs)
            return subprocess.CompletedProcess(command, 0)

        with patch.object(runner, "ROOT", self.root), patch.object(shared, "ROOT", self.root), \
             patch.object(runner, "RC28_CORE", self.baseline_sha), \
             patch.object(runner, "RC28_CATALOGUE_CORE", self.catalogue_sha), \
             patch.object(runner.sys, "argv", argv), \
             patch.object(runner.subprocess, "run", side_effect=dispatch), redirect_stdout(io.StringIO()):
            code = runner.main()
        return code, commands, json.loads((output / "acceptance.json").read_text())

    def test_compact_archive_can_run_and_binds_its_source_fixtures_and_runtime(self):
        code, commands, record = self.run_fixture()
        self.assertEqual(code, 0)
        self.assertGreater(len(commands), 0)
        self.assertTrue(record["passed"])
        self.assertEqual(record["status"], "passed")
        self.assertIsNone(record["sourceCommit"])
        self.assertFalse(record["completeAcceptance"])
        self.assertEqual(record["baselineCoreSHA256"], self.baseline_sha)
        self.assertEqual(record["runtimeArchiveSHA256"], sha256(self.runtime.read_bytes()).hexdigest())
        for name in self.contract_inputs:
            self.assertEqual(record["inputSHA256"][name], sha256((self.root / name).read_bytes()).hexdigest())
        self.assertEqual(len(record["steps"]), len(commands))
        self.assertTrue(all(step["status"] == "passed" for step in record["steps"]))

    def test_full_acceptance_requires_both_browsers_and_no_stage_filter(self):
        code, _, full = self.run_fixture(browsers=())
        self.assertEqual(code, 0)
        self.assertTrue(full["completeAcceptance"])
        code, commands, partial = self.run_fixture(browsers=(), arguments=("--only", "request-isolation-chromium"))
        self.assertEqual(code, 0)
        self.assertTrue(partial["passed"])
        self.assertFalse(partial["completeAcceptance"])
        self.assertEqual(len(commands), 1)
        self.assertIn("--strict-environment", commands[0])

    def test_mit_amendment_must_link_the_catalogue_and_executed_baseline(self):
        for field, value in (
            ("passed", False), ("passed", 1), ("beforeSHA256", "unrelated catalogue"),
            ("afterSHA256", "unrelated distribution"), ("executablePayloadIdentical", False),
            ("file", "another.js"),
        ):
            with self.subTest(field=field, value=value):
                amendment = json.loads(json.dumps(self.amendment))
                if field == "passed":
                    amendment[field] = value
                else:
                    amendment["files"][0][field] = value
                self.write(self.amendment_path, json.dumps(amendment))
                code, commands, record = self.run_fixture()
                self.assertEqual((code, commands), (1, []))
                self.assertFalse(record["passed"])
                self.assertEqual(record["status"], "failed")
                self.assertIn("MIT amendment must connect", record["error"])

    def test_missing_historical_comparison_records_fail_before_starting_a_stage(self):
        for name in ("evidence/rc28/development-chromium.json", self.amendment_path):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.unlink()
                try:
                    code, commands, record = self.run_fixture()
                finally:
                    path.write_bytes(original)
                self.assertEqual((code, commands), (1, []))
                self.assertFalse(record["passed"])
                self.assertIn("FileNotFoundError", record["error"])

    def test_modified_or_removed_contract_inputs_stop_before_the_next_stage(self):
        for name in self.contract_inputs:
            for remove in (False, True):
                with self.subTest(name=name, remove=remove):
                    path = self.root / name
                    original = path.read_bytes()

                    def change(command, **kwargs):
                        if remove:
                            path.unlink()
                        else:
                            path.write_bytes(b"changed during browser verification")
                        return subprocess.CompletedProcess(command, 0)

                    try:
                        code, commands, record = self.run_fixture(action=change)
                    finally:
                        path.write_bytes(original)
                    self.assertEqual(code, 1)
                    self.assertEqual(len(commands), 1)
                    self.assertFalse(record["passed"])
                    self.assertEqual(record["status"], "failed")
                    self.assertEqual(record["inputSHA256"][name], sha256(original).hexdigest())

    def test_existing_output_is_never_modified_even_when_preflight_would_fail(self):
        output = self.root / "earlier-attempt"
        output.mkdir()
        receipt = output / "acceptance.json"
        receipt.write_bytes(b'{"passed":true,"sourceCommit":"previous"}\n')
        before = receipt.read_bytes()
        (self.previous / "zugumi.js").write_bytes(b"wrong baseline")
        with self.assertRaisesRegex(ValueError, "new output directory"):
            self.run_fixture(output=output)
        self.assertEqual(receipt.read_bytes(), before)
        self.assertEqual(list(output.iterdir()), [receipt])

    def test_unknown_stage_records_a_failed_new_attempt_without_running_commands(self):
        code, commands, record = self.run_fixture(arguments=("--only", "unknown-stage"))
        self.assertEqual((code, commands), (1, []))
        self.assertFalse(record["passed"])
        self.assertFalse(record["completeAcceptance"])
        self.assertIn("Unknown acceptance stage", record["error"])


if __name__ == "__main__":
    unittest.main()
