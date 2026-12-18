"""Synthetic v1 protocol controls. No browser or recipient archive is executed."""

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import frozen_acceptance as executor
import frozen_acceptance_resume as resume
import verify_frozen_acceptance as verifier
from test_frozen_acceptance_resume import Fixture


class StableProtocolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        parent = Path(temporary.name).resolve()
        f = self.f = Fixture(parent, count=2)
        self.version = "1.0.0"
        self.previous = "0.1.0-rc.42"
        lock = json.loads((verifier.ROOT / "scripts/browser-lock.json").read_text())
        for name, content in {
            "package.json": json.dumps({"version": self.version}),
            "scripts/reproduce_v1.py": "# fictional runner\n",
            "scripts/frozen_acceptance.py": Path(executor.__file__).read_text(),
            "comparison/vendor/mermaid-12.2.0.min.js": "// fictional engine\n",
            "scripts/browser-lock.json": json.dumps(lock),
        }.items():
            f.write(f.root / name, content)
        audit = {}
        for name in verifier.REQUIRED_ASSETS:
            path = f.write(f.root / "dist" / name, "fictional " + name)
            audit[name] = {"sha256": verifier.digest(path)}
        f.write(f.root / "evidence/bundle-contents.json", json.dumps({"files": audit}))
        previous = f.write(parent / "previous" / "zugumi.js", "fictional previous")
        f.runner = f.root / "scripts/reproduce_v1.py"
        f.context.update(runtime=str(parent / "zugumi-1.0.0-runtime.zip"),
                         hostRuntime=str(parent / "zugumi-1.0.0-runtime-host.zip"),
                         catalogue=str(parent / "catalogue"), distributions={"previous": str(previous.parent)})
        f.inputs.update(runtimeArchive=f.write(Path(f.context["runtime"]), "bundled"),
                        hostRuntimeArchive=f.write(Path(f.context["hostRuntime"]), "host"))
        f.inputs["baseline-previous/zugumi.js"] = previous
        engines = ("chromium", "webkit")
        distribution = {"files": 1, "filesSHA256": "e" * 64}
        browsers = {}
        for engine in engines:
            metadata = {key: lock[key] for key in (engine, "playwrightPython", "pillowPython")}
            metadata.update(engine=engine, fonts={family: dict(family=family, sha256=value, **lock["fontFaces"][family])
                                                  for family, value in lock["fonts"].items()})
            browsers[engine] = dict(metadata=metadata, executableSHA256="b" * 64, distribution=distribution)
        f.environment = dict(schemaVersion=1, browserTimeoutMs=1, browsers=browsers, settings={}, platform={},
                             libraryOverrides=[], python=dict(executableSHA256="a"*64, version="3", implementation="CPython"),
                             tools={key: dict(version="fictional", sha256="a"*64) for key in ("bun", "fc-match")},
                             packages={key: dict(version=lock[pin], **distribution)
                                       for key, pin in (("playwright", "playwrightPython"), ("Pillow", "pillowPython"))})

        def stages(controls, output, engines, runtime, catalogue, host_runtime):
            for stage in original_stages:
                yield replace(stage, command=(sys.executable, stage.name, "--runtime", runtime, "--host-runtime",
                                              host_runtime, "--output", output / Path(stage.artifact).parent))

        original_stages = tuple(f.stages)
        f.stages = list(stages({}, f.output, engines, Path(f.context["runtime"]), None, Path(f.context["hostRuntime"])))
        self.release = SimpleNamespace(VERSION=self.version, BASELINE_VERSION=self.previous,
            BASELINE_CORE=verifier.digest(previous), HISTORICAL_CORES={}, CATALOGUE_SHA256={}, ENGINES=engines,
            EXTRA_SOURCE_PATTERNS=(), SOURCE_ROOT_FILES=(), stages=stages, ROOT=f.root,
            stage_baseline=f.baseline, validate_stage_receipt=self.read_stage)
        f.sources = verifier.local_inputs(f.root, self.release)

    def read_stage(self, stage, evidence, identities, baseline, version, lock):
        self.assertEqual(version, self.version)
        self.f.validate(stage, evidence, identities, baseline)

    def execute(self, **kwargs):
        return self.f.run(version=self.version, previous_version=self.previous,
                          previous_core=self.release.BASELINE_CORE, **kwargs)

    def verify(self):
        return verifier.verify_acceptance(self.f.output, self.f.root, release=self.release)

    def test_complete_resumed_v1_receipt_and_mutations(self):
        self.assertEqual(self.execute(max_stages=1), 75)
        paused = self.f.receipt.read_bytes()
        self.f.inputs["hostRuntimeArchive"].write_text("changed")
        with self.assertRaises(ValueError):
            self.execute(resume=True)
        self.assertEqual(self.f.receipt.read_bytes(), paused)
        self.f.inputs["hostRuntimeArchive"].write_text("host")
        self.assertEqual(self.execute(resume=True), 0)
        record = self.verify()
        self.assertEqual(record["kind"], "v1-browser-acceptance")
        self.assertEqual(len(record["resumeHistory"]), 1)
        def cross(context):
            context["runtime"], context["hostRuntime"] = context["hostRuntime"], context["runtime"]
        for change in (
            lambda r: r.pop("resumeProtocol"), lambda r: r.update(kind="rc42-browser-acceptance"),
            lambda r: r.update(baselineVersion=self.version), lambda r: r.update(runnerSHA256="f"*64),
            lambda r: r["inputSHA256"].pop("hostRuntimeArchive"),
            lambda r: r["inputSHA256"].update(hostRuntimeArchive=r["runtimeArchiveSHA256"]),
            lambda r: r["resumeProtocol"]["planContext"].pop("hostRuntime"),
            lambda r: cross(r["resumeProtocol"]["planContext"]),
            lambda r: r["resumeProtocol"]["planContext"].update(hostRuntime="relative.zip"),
            lambda r: r["stageBaselines"].clear(), lambda r: r["steps"][0].update(baseline={}),
            lambda r: r.update(selectedStages=[]),
        ):
            altered = deepcopy(record)
            change(altered)
            self.f.receipt.write_text(json.dumps(altered))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify()

    def test_prefix_reader_rejects_missing_host_even_without_external_context(self):
        self.assertEqual(self.execute(max_stages=1), 75)
        record = self.f.read()
        del record["resumeProtocol"]["planContext"]["hostRuntime"]
        with self.assertRaises(ValueError):
            resume.validate_resume_record(record, self.f.stages, self.f.output, record["inputSHA256"],
                                          expected_version=self.version)

    def test_rehashed_different_host_command_is_rejected_at_final_read(self):
        self.assertEqual(self.execute(), 0)
        record = self.f.read()
        protocol = record["resumeProtocol"]
        command = protocol["plan"][0]["command"]
        command[command.index("--host-runtime") + 1] = self.f.context["runtime"]
        protocol["planSHA256"] = resume.fingerprint(protocol["plan"])
        self.f.receipt.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "commands or plan"):
            self.verify()

    def test_legacy_context_cannot_gain_the_host_field(self):
        release = SimpleNamespace(VERSION=self.previous)
        with self.assertRaisesRegex(ValueError, "context"):
            resume.validate_completed_resume({"resumeProtocol": {"planContext": self.f.context}}, self.f.root, release)

    def test_start_rejects_absent_host_or_misbound_archives(self):
        for key, value in (("hostRuntime", None), ("hostRuntime", self.f.context["runtime"]),
                           ("runtime", self.f.context["hostRuntime"])):
            context = dict(self.f.context)
            if value:
                context[key] = value
            else:
                del context[key]
            with self.subTest(context=context), self.assertRaises(ValueError):
                self.execute(plan_context=context)
            self.assertFalse(self.f.output.exists())

    def test_exact_protocol_names_and_context_keys(self):
        old = {"source", "output", "python", "runtime", "catalogue", "distributions"}
        self.assertEqual(resume.plan_context_keys(self.previous), old)
        self.assertEqual(resume.plan_context_keys(self.version), old | {"hostRuntime"})
        self.assertEqual(resume.protocol_release(self.version), "v1")
        for unknown in ("1.0.0-rc.1", "1.0.1", "0.1.0-rc.43"):
            with self.assertRaises(ValueError):
                resume.protocol_release(unknown)

    def test_subset_keeps_release_identity_and_cannot_claim_full_acceptance(self):
        f = self.f
        args = dict(root=f.root, version=self.version, previous_version=self.previous,
                    previous_core=self.release.BASELINE_CORE, runner_path=f.runner, output=f.output,
                    required=f.stages, selected=f.stages[:1], full_requested=False, prepare_inputs=f.prepare,
                    source_paths=lambda: dict(f.sources), baseline_for=f.baseline, validate_receipt=f.validate,
                    plan_context=f.context, scope="Fictional subset")
        def produce(command, *, cwd, stdout, stderr):
            stage = f.stages[0]
            f.write(f.output / stage.artifact, json.dumps(dict(passed=True, stage=stage.name, payload="complete")))
            f.write(f.drawing(stage), "fictional drawing " + stage.name + "\n")
            return SimpleNamespace(returncode=0)
        with patch.object(executor, "optional_source_commit", return_value=None), patch.object(executor.subprocess, "run", produce):
            self.assertEqual(executor.run_frozen_acceptance(**args), 0)
        self.assertEqual(f.read()["kind"], "v1-browser-acceptance")
        self.assertIs(f.read()["completeAcceptance"], False)
        with self.assertRaises(ValueError):
            self.verify()
        for version in (self.version, "1.0.0-rc.1"):
            output = f.output.parent / version
            with self.assertRaises(ValueError):
                executor.run_frozen_acceptance(**{**args, "output": output, "version": version, "full_requested": True})
            self.assertFalse(output.exists())

    def test_same_archive_digest_is_refused_even_under_distinct_paths(self):
        paths, identities = self.f.prepare()
        resume.validate_v1_archives(self.f.context, identities, paths)
        identities["hostRuntimeArchive"] = identities["runtimeArchive"]
        with self.assertRaisesRegex(ValueError, "must have distinct identities"):
            resume.validate_v1_archives(self.f.context, identities, paths)


if __name__ == "__main__":
    unittest.main()
