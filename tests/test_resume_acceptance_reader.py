"""The completed-evidence reader must understand, not merely ignore, resumes."""

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import frozen_acceptance_resume as resume
from reproduce_rc34 import Stage
from test_frozen_acceptance_resume import Fixture


class CompletedResumeReaderTests(unittest.TestCase):
    VERSION = "0.1.0-rc.40"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-resume-reader-")
        self.addCleanup(temporary.cleanup)
        self.fixture = Fixture(Path(temporary.name))
        root = Path(__file__).resolve().parents[1]
        self.lock = json.loads((root / "scripts/browser-lock.json").read_text())
        self.fixture.write(self.fixture.root / "scripts/browser-lock.json", json.dumps(self.lock))
        self.fixture.context.update(runtime=str(Path(temporary.name) / "runtime.zip"),
                                    catalogue=str(self.fixture.root / "catalogue"),
                                    distributions={"previous": str(Path(temporary.name) / "baseline")})
        package = {"files": 1, "filesSHA256": "a" * 64}
        browsers = {}
        for engine in ("chromium", "webkit"):
            metadata = {name: self.lock[name] for name in (engine, "playwrightPython", "pillowPython")}
            metadata.update(engine=engine, fonts={family: {"family": family, "sha256": checksum,
                                                          **self.lock["fontFaces"][family]}
                                                for family, checksum in self.lock["fonts"].items()})
            browsers[engine] = {"metadata": metadata, "executableSHA256": "b" * 64, "distribution": package}
        self.fixture.environment = {
            "schemaVersion": 1, "browserTimeoutMs": 60000, "browsers": browsers,
            "python": {"executableSHA256": "c" * 64, "version": "3.12", "implementation": "CPython"},
            "packages": {name: {**package, "version": self.lock[key]}
                         for name, key in (("playwright", "playwrightPython"), ("Pillow", "pillowPython"))},
            "tools": {name: {"version": "fictional", "sha256": "d" * 64} for name in ("bun", "fc-match")},
            "settings": {}, "platform": {}, "libraryOverrides": [],
        }
        # Plan reconstruction needs a real interpreter field, not the mock
        # producer's first argument; its dispatch still identifies command[1].
        self.fixture.stages = [Stage(stage.name, (sys.executable, *stage.command[1:]), stage.artifact, stage.baseline)
                               for stage in self.fixture.stages]
        self.assertEqual(self.fixture.run(version=self.VERSION, max_stages=1), 75)
        self.assertEqual(self.fixture.run(version=self.VERSION, resume=True), 0)
        self.record = self.fixture.read()
        def stages(controls, output, engines, runtime, catalogue):
            return [Stage(stage.name, (sys.executable, stage.name, "--output", output / Path(stage.artifact).parent),
                          stage.artifact, stage.baseline) for stage in self.fixture.stages]
        self.release = SimpleNamespace(VERSION=self.VERSION, HISTORICAL_CORES={},
                                       ENGINES=("chromium", "webkit"), ROOT=self.fixture.root, stages=stages)

    def validate(self, record=None):
        resume.validate_completed_resume(self.record if record is None else record, self.fixture.root, self.release)

    def test_complete_resumed_plan_has_valid_portable_metadata(self):
        self.validate()
        # The reader uses original execution paths, not a restored evidence path.
        self.assertEqual(len(self.record["resumeHistory"]), 1)
        self.assertEqual(self.record["resumeHistory"][0]["completedStages"], 1)

    def test_legacy_receipt_stays_readable_but_history_without_protocol_is_rejected(self):
        legacy = deepcopy(self.record)
        legacy.pop("resumeProtocol")
        legacy.pop("resumeHistory")
        self.validate(legacy)
        legacy["resumeHistory"] = []
        with self.assertRaisesRegex(ValueError, "no protocol"):
            self.validate(legacy)

    def test_rehashed_arbitrary_command_is_rejected_by_current_stage_builder(self):
        record = deepcopy(self.record)
        record["resumeProtocol"]["plan"][1]["command"][1] = "unrelated-producer"
        record["resumeProtocol"]["planSHA256"] = resume.fingerprint(record["resumeProtocol"]["plan"])
        with self.assertRaisesRegex(ValueError, "commands or plan"):
            self.validate(record)

    def test_missing_path_role_or_plan_context_is_rejected(self):
        for change in (lambda context: context.pop("runtime"),
                       lambda context: context["distributions"].pop("previous"),
                       lambda context: context.update(output=context["source"] + "/evidence")):
            record = deepcopy(self.record)
            change(record["resumeProtocol"]["planContext"])
            with self.assertRaises(ValueError):
                self.validate(record)

    def test_rehashed_history_cannot_claim_a_different_prefix(self):
        record = deepcopy(self.record)
        record["resumeHistory"][0]["completedStages"] = 2
        with self.assertRaisesRegex(ValueError, "prefix names"):
            self.validate(record)

    def test_history_cannot_claim_failed_or_missing_final_stages(self):
        for update in (lambda value: value["steps"].pop(),
                       lambda value: value["steps"][1].update(status="running", exitCode=None)):
            record = deepcopy(self.record)
            update(record)
            with self.assertRaises(ValueError):
                self.validate(record)

    def test_unknown_browser_version_and_font_are_rejected_after_rehash(self):
        for modify in (lambda env: env["browsers"]["webkit"]["metadata"].update(webkit="different"),
                       lambda env: env["browsers"]["chromium"]["metadata"]["fonts"]["Noto Sans CJK JP"].update(sha256="f" * 64),
                       lambda env: env["packages"]["playwright"].update(version="different")):
            record = deepcopy(self.record)
            protocol = record["resumeProtocol"]
            modify(protocol["environment"])
            protocol["environmentSHA256"] = resume.fingerprint(protocol["environment"])
            for event in record["resumeHistory"]:
                event["environmentSHA256"] = protocol["environmentSHA256"]
            with self.assertRaises(ValueError):
                self.validate(record)

    def test_new_resume_metadata_cannot_reclassify_historical_release(self):
        self.release.VERSION = "0.1.0-rc.39"
        with self.assertRaisesRegex(ValueError, "Unsupported resumable release"):
            self.validate()


    def test_supported_releases_cannot_exchange_completed_receipts(self):
        self.release.VERSION = "0.1.0-rc.41" if self.VERSION.endswith("40") else "0.1.0-rc.40"
        with self.assertRaisesRegex(ValueError, "Resume release differs"):
            self.validate()


class CompletedRC41ResumeReaderTests(CompletedResumeReaderTests):
    VERSION = "0.1.0-rc.41"


if __name__ == "__main__":
    unittest.main()
