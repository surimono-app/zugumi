"""Recorded evidence must remain bound to complete plans and unchanged bytes.

All rendering rows in these fixtures are fictional schema controls. These unit
tests do not execute browsers or contribute product acceptance evidence.
"""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc35 as release
import verify_frozen_acceptance as verifier
from rc35_receipts import MINIMUM_AUXILIARY, MINIMUM_CASES


class AcceptanceFixture:
    def __init__(self, parent):
        self.root = parent / "source"
        self.evidence = parent / "acceptance"
        self.root.mkdir()
        self.evidence.mkdir()
        for name, content in {
            "package.json": json.dumps({"name": "zugumi", "version": release.VERSION}),
            "bun.lock": "fictional frozen dependency lock\n",
            "src/index.ts": "// fictional unit-test source\n",
            "integration/surimono/bridge.js": "// fictional host bridge input\n",
            "scripts/reproduce_rc35.py": "# fictional unit-test runner\n",
            "scripts/frozen_acceptance.py": "# fictional unit-test executor\n",
            "scripts/browser-lock.json": (verifier.ROOT / "scripts/browser-lock.json").read_text(),
            "comparison/vendor/mermaid-12.2.0.min.js": "// fictional host engine\n",
        }.items():
            self.write(self.root / name, content)
        audit = {}
        for name in sorted(verifier.REQUIRED_ASSETS):
            path = self.root / "dist" / name
            self.write(path, "// fictional built asset " + name + "\n")
            audit[name] = {"sha256": verifier.digest(path), "bytes": path.stat().st_size}
        self.write(self.root / "evidence/bundle-contents.json", json.dumps({"files": audit}))
        self.identities = {name: verifier.digest(path) for name, path in verifier.local_inputs(self.root).items()}
        self.identities["runtimeArchive"] = "a" * 64
        for engine, value in release.CATALOGUE_SHA256.items():
            self.identities["catalogueBaseline-" + engine] = value
        for role, value in {"previous": release.BASELINE_CORE, **release.HISTORICAL_CORES}.items():
            self.identities["baseline-" + role + "/zugumi.js"] = value
        self.core = self.identities["dist/zugumi.js"]
        self.stages = verifier.expected_stages(self.root, self.evidence)
        self.lock = json.loads((self.root / "scripts/browser-lock.json").read_text())
        steps = []
        for stage in self.stages:
            family, engine = stage.name.rsplit("-", 1)
            environment = {
                "engine": engine, engine: self.lock[engine],
                "playwrightPython": self.lock["playwrightPython"], "pillowPython": self.lock["pillowPython"],
                "fonts": {name: {"family": name, "sha256": checksum, **self.lock["fontFaces"][name]}
                          for name, checksum in self.lock["fonts"].items()},
            }
            baseline = release.stage_baseline(stage.baseline, self.core)
            data = dict(passed=True, coreSHA256=self.core, environment=environment,
                        version=release.VERSION, strictEnvironment=True, failures=[])
            if stage.baseline != "current":
                data["beforeSHA256"] = baseline["coreSHA256"]
            if family in MINIMUM_CASES:
                data["cases"] = [{"fictional": True}] * MINIMUM_CASES[family]
            for key, count in MINIMUM_AUXILIARY.get(family, {}).items():
                data[key] = [{"fictional": True}] * count
            if family == "module":
                data.update(moduleSHA256=self.identities["dist/index.js"], exports=["fictional"] * 19,
                            missingOptionalEngine=[{"fictional": True}])
            elif family in ("example", "browser-api"):
                data["assetSHA256" if family == "example" else "bundleSHA256"] = {"dist/zugumi.js": self.core}
                if family == "browser-api":
                    data["checks"] = [{"pass": True, "fictional": True}] * 26
            elif family == "request-validation":
                data.update(controls=[{"passed": True, "fictional": True}] * 20,
                            accepted=[{"passed": True, "fictional": True}] * 7,
                            unhandledRejections=[])
            elif family == "runtime":
                data.update(
                    archiveSHA256=self.identities["runtimeArchive"], hostMermaidSHA256=self.identities["hostMermaid"],
                    runtime={"version": release.VERSION, "scripts": {"dist/zugumi.js": self.core}},
                    outcome={"version": release.VERSION, "bridge": True,
                             "rows": [{"sourcePreserved": True, "terminalLabel": True, "fictional": True}] * 3},
                    cyclicProof=[{"fictional": True}] * 4, heightThroughHost={"sourcePreserved": True},
                )
            elif family == "catalogue-comparison":
                data.update(
                    comparable=True,
                    before={"coreSHA256": release.BASELINE_CORE, "version": release.BASELINE_VERSION,
                            "strictEnvironment": True},
                    after={"coreSHA256": self.core, "version": release.VERSION, "strictEnvironment": True},
                    recordSHA256={"before": release.CATALOGUE_SHA256[engine],
                                  "after": verifier.digest(self.evidence / f"development-{engine}.json")},
                    counts={"beforeDocuments": 360, "afterDocuments": 360,
                            "sharedDocuments": 360, "sharedConditions": 720},
                )
            self.write(self.evidence / stage.artifact, json.dumps(data))
            log, drawing = "logs/" + stage.name + ".log", "drawings/" + stage.name + ".svg"
            self.write(self.evidence / log, "Fictional unit-test stage, no browser run\n")
            self.write(self.evidence / drawing, '<svg xmlns="http://www.w3.org/2000/svg"><text>fictional</text></svg>')
            hashes = {name: verifier.digest(self.evidence / name) for name in (stage.artifact, log, drawing)}
            steps.append(dict(name=stage.name, status="passed", exitCode=0, baseline=baseline,
                              log=log, logSHA256=hashes[log], filesSHA256=hashes,
                              artifactsSHA256={stage.artifact: hashes[stage.artifact]}))
        names = [stage.name for stage in self.stages]
        self.receipt = dict(
            kind="rc35-browser-acceptance", version=release.VERSION, baselineVersion=release.BASELINE_VERSION,
            baselineCoreSHA256=release.BASELINE_CORE, passed=True, status="passed", completeAcceptance=True,
            fullAcceptanceRequested=True, physicalPrinterChecked=False, macosWKWebViewChecked=False,
            inputSHA256=self.identities, coreSHA256=self.core, runtimeArchiveSHA256=self.identities["runtimeArchive"],
            runnerSHA256=self.identities["scripts/reproduce_rc35.py"],
            executorSHA256=self.identities["scripts/frozen_acceptance.py"], requiredStages=names,
            selectedStages=names, steps=steps,
            stageBaselines={stage.name: release.stage_baseline(stage.baseline, self.core) for stage in self.stages},
        )
        self.save()

    @staticmethod
    def write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def save(self):
        self.write(self.evidence / "acceptance.json", json.dumps(self.receipt))

    def rewrite_stage(self, index, change):
        stage, step = self.stages[index], self.receipt["steps"][index]
        path = self.evidence / stage.artifact
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))
        checksum = verifier.digest(path)
        step["filesSHA256"][stage.artifact] = checksum
        step["artifactsSHA256"][stage.artifact] = checksum
        self.save()


class VerifyFrozenAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-verify-acceptance-")
        self.addCleanup(temporary.cleanup)
        self.fixture = AcceptanceFixture(Path(temporary.name))

    def verify(self):
        return verifier.verify_acceptance(self.fixture.evidence, self.fixture.root)

    def test_complete_record_is_read_without_changing_bytes(self):
        before = verifier.inventory(self.fixture.evidence)
        self.assertEqual(self.verify(), self.fixture.receipt)
        self.assertEqual(len(self.fixture.stages), 44)
        self.assertEqual(before, verifier.inventory(self.fixture.evidence))

    def test_truncated_receipt_cannot_keep_complete_acceptance(self):
        self.fixture.receipt["steps"].pop()
        self.fixture.save()
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.verify()

    def test_changed_or_added_drawing_is_rejected(self):
        for added in (False, True):
            with self.subTest(added=added):
                name = "added" if added else self.fixture.stages[0].name
                path = self.fixture.evidence / "drawings" / (name + ".svg")
                original = path.read_bytes() if path.exists() else None
                path.write_text("changed drawing")
                with self.assertRaisesRegex(ValueError, "inventory or bytes"):
                    self.verify()
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_added_or_changed_source_is_rejected(self):
        for added in (False, True):
            with self.subTest(added=added):
                path = self.fixture.root / "src" / ("new.ts" if added else "index.ts")
                original = path.read_bytes() if path.exists() else None
                path.write_text("changed source")
                with self.assertRaisesRegex(ValueError, "Frozen"):
                    self.verify()
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_stale_stage_fails_even_after_recorded_hashes_are_rewritten(self):
        self.fixture.rewrite_stage(0, lambda data: data.update(coreSHA256="b" * 64))
        with self.assertRaisesRegex(ValueError, "current core bundle"):
            self.verify()

    def test_symlink_evidence_cannot_alias_a_regular_drawing(self):
        path = self.fixture.evidence / "linked.svg"
        path.symlink_to(self.fixture.evidence / "drawings" / (self.fixture.stages[0].name + ".svg"))
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            self.verify()

    def test_wrong_historical_pin_is_rejected(self):
        self.fixture.receipt["inputSHA256"]["baseline-rc29/zugumi.js"] = "c" * 64
        self.fixture.save()
        with self.assertRaisesRegex(ValueError, "Pinned baseline"):
            self.verify()

    def test_current_distribution_must_match_the_audit(self):
        (self.fixture.root / "dist/zugumi.js").write_text("unexpected bundle")
        with self.assertRaisesRegex(ValueError, "Distribution differs"):
            self.verify()

    def test_dependency_lock_is_also_a_frozen_input(self):
        (self.fixture.root / "bun.lock").write_text("another dependency graph")
        with self.assertRaisesRegex(ValueError, "Frozen acceptance input changed: bun.lock"):
            self.verify()

    def test_host_integration_source_is_also_a_frozen_input(self):
        (self.fixture.root / "integration/surimono/bridge.js").write_text("another host bridge")
        with self.assertRaisesRegex(ValueError, "Frozen acceptance input changed: integration/"):
            self.verify()

    def test_stage_log_inventory_cannot_be_dropped(self):
        step = self.fixture.receipt["steps"][0]
        del step["filesSHA256"][step["log"]]
        self.fixture.save()
        with self.assertRaisesRegex(ValueError, "log identity"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
