"""Verify v1's schedule, immutable RC42 controls and dual archive roles offline."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_v1 as release
import v1_receipts as reader
import frozen_acceptance_resume as resume
import verify_frozen_acceptance as verifier
from compare_catalogues import compare_catalogues


class StableRunnerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name).resolve()
        self.controls = {r: self.output / r for r in ("previous", *release.HISTORICAL_CORES,
                                                       *release.ADDITIONAL_BASELINES)}
        self.runtime = self.output / "zugumi-1.0.0-runtime.zip"
        self.host = self.output / "zugumi-1.0.0-runtime-host.zip"
        self.cat = release.ROOT / release.CATALOGUE_PATH
        self.old = json.loads((self.cat / "acceptance.json").read_bytes())
        self.stages = list(release.stages(self.controls, self.output, release.ENGINES, self.runtime,
                                          self.cat, self.host))
        self.ids = {"dist/zugumi.js": "e" * 64}
        self.ids.update({"baseline-previous/" + n: v for n, v in release.PREVIOUS_JS.items()})
        self.ids.update({"baseline-rc41/" + n: v for n, v in release.inherited.PREVIOUS_JS.items()})
        self.ids.update(release.ADDITIONAL_CATALOGUE_SHA256)
        self.ids.update({"catalogueBaseline-" + e: v for e, v in release.CATALOGUE_SHA256.items()})

    def test_real_predecessor_and_every_ordered_stage(self):
        self.assertEqual(release.digest(self.cat / "acceptance.json"), release.ACCEPTANCE_SHA256)
        self.assertEqual(self.old["version"], "0.1.0-rc.42")
        self.assertEqual(self.old["coreSHA256"], release.BASELINE_CORE)
        self.assertEqual(self.old["sourceCommit"], "3d59f6c0a3d3f2eb33a30ed937d623e98b6b152e")
        for name, value in release.PREVIOUS_JS.items():
            self.assertEqual(self.old["inputSHA256"]["dist/" + name], value)
        self.assertEqual(len({s.artifact for s in self.stages}), 102)
        for i, engine in enumerate(release.ENGINES):
            rows = self.stages[51*i:51*(i+1)]
            self.assertEqual([s.name for s in rows[:3]], [f+"-"+engine for f in
                             ("gantt-milestones", "requirement-fields", "offline-recipient")])
            self.assertEqual([s.name for s in rows[3:-1]], self.old["requiredStages"][47*i:47*(i+1)])
            self.assertEqual(rows[-1].name, "rc42-catalogue-comparison-" + engine)
            self.assertEqual(rows[3].command.count("--candidate-version"), 1)
            self.assertEqual(rows[3].command[-2:], ("--candidate-version", "1.0.0"))
            self.assertIn(self.host, rows[2].command)
            self.assertIn(self.runtime, rows[2].command)
            self.assertEqual(sum(self.host in s.command for s in rows), 1)
            self.assertIn(self.runtime, next(s for s in rows if s.name == "runtime-"+engine).command)
            self.assertEqual(release.digest(self.cat / f"development-{engine}.json"), release.CATALOGUE_SHA256[engine])
            for s in rows[3:-1]:
                original = self.old["stageBaselines"][s.name]
                expected = dict(original)
                if original["role"] == "current-build":
                    expected.update(version="1.0.0", coreSHA256=self.ids["dist/zugumi.js"])
                elif original["role"] == "previous-release":
                    expected.update(role="historical-regression")
                self.assertEqual(release.stage_baseline(s.baseline, self.ids["dist/zugumi.js"]), expected)
            for s in (s for s in rows if "catalogue-comparison" in s.name):
                self.assertEqual(s.command[s.command.index("--before-bundle")+1], self.controls[s.baseline] / "zugumi.js")
                self.assertEqual(s.command[s.command.index("--after-version")+1], "1.0.0")
                reference = {"rc39": 39, "rc40-frozen": 40, "rc41": 41, "previous": 42}[s.baseline]
                self.assertEqual(s.command[s.command.index("--before-version") + 1], f"0.1.0-rc.{reference}")
                self.assertEqual(s.command[s.command.index("--before") + 1],
                                 release.ROOT / f"evidence/rc{reference}/acceptance-2/development-{engine}.json")

    def test_full_and_subset_cli(self):
        flags = dict(previous="previous-dist", **{"rc40-checkpoint":"checkpoint-dist", "rc40-pre-a5":"pre-a5-dist",
                     "rc40-frozen":"frozen-rc40-dist"})
        args = ["runner", "--output", str(self.output / "run"), "--runtime", str(self.runtime), "--host-runtime", str(self.host)]
        for role, path in self.controls.items():
            args += ["--"+flags.get(role, role+"-regression-dist"), str(path)]
        for extra, count, full in (([], 102, True), (["--only", "offline-recipient-webkit"], 1, False)):
            with patch.object(sys, "argv", args + extra), patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                self.assertEqual(release.main(), 0)
            options = run.call_args.kwargs
            self.assertEqual(len(options["selected"]), count)
            self.assertIs(options["resumable"], full)
            self.assertIs(options["full_requested"], full)
            self.assertEqual(options["plan_context"]["hostRuntime"], str(self.host))

    def test_dispatch_preserves_public_identity_and_projects_rc41_only_locally(self):
        inherited_stages = [s for s in self.stages if s.name in self.old["requiredStages"]]
        for role in sorted({s.baseline for s in inherited_stages}):
            stage = next(s for s in inherited_stages if s.baseline == role)
            public = release.stage_baseline(stage.baseline, self.ids["dist/zugumi.js"])
            original = dict(self.ids)
            with patch.object(reader.inherited, "validate_v1_retained") as retained:
                reader.validate_stage_receipt(stage, self.output, self.ids, public, release.VERSION, {})
            local, _, ids, baseline, version, _ = retained.call_args.args
            self.assertEqual(version, "1.0.0")
            self.assertEqual(local.baseline, "previous" if stage.baseline == "rc41" else stage.baseline)
            self.assertEqual(ids["baseline-previous/zugumi.js"], release.inherited.BASELINE_CORE)
            if role == "rc41":
                self.assertEqual(baseline, release.inherited.stage_baseline("previous", self.ids["dist/zugumi.js"]))
            else:
                self.assertIs(baseline, public)
            engine = stage.name.rsplit("-", 1)[1]
            self.assertEqual(ids["catalogueBaseline-" + engine], release.inherited.CATALOGUE_SHA256[engine])
            self.assertEqual(self.ids, original)

    def test_rejects_substitution_and_unknown_names_before_artifact_io(self):
        stage = self.stages[3]
        baseline = release.stage_baseline(stage.baseline, self.ids["dist/zugumi.js"])
        for candidate, ids, row, version in (
            (stage, self.ids, baseline, release.BASELINE_VERSION),
            (stage, self.ids, {**baseline, "role": "previous-release"}, release.VERSION),
            (stage, {**self.ids, "baseline-previous/index.js":"0"*64}, baseline, release.VERSION),
            (replace(stage, name="unknown-chromium"), self.ids, baseline, release.VERSION),
        ):
            with self.assertRaises(ValueError):
                reader.validate_stage_receipt(candidate, self.output, ids, row, version, {})

    def test_missing_rc41_shipping_is_rejected_with_a_validation_error(self):
        del self.ids["baseline-rc41/index.js"]
        with self.assertRaisesRegex(ValueError, "RC41 shipping"):
            reader.retained_inputs(self.ids)

    def write_primary_comparison(self, engine, directory, core):
        # Only the before bytes are authenticated observations. The after bytes
        # exercise the comparison protocol without claiming a new drawing.
        filename = f"development-{engine}.json"
        before = json.loads((self.cat / filename).read_bytes())
        after = {**before, "version": release.VERSION, "coreSHA256": core}
        (directory / filename).write_text(json.dumps(after))
        result = compare_catalogues(before, after, before_version=release.BASELINE_VERSION,
                                    after_version=release.VERSION, before_core=release.BASELINE_CORE, after_core=core)
        result["recordSHA256"] = {"before": release.CATALOGUE_SHA256[engine],
                                  "after": release.digest(directory / filename)}
        (directory / f"rc42-catalogue-comparison-{engine}.json").write_text(json.dumps(result))

    def test_both_primary_comparisons_recompute_the_saved_report(self):
        core = self.ids["dist/zugumi.js"]
        for index, engine in ((50, "chromium"), (101, "webkit")):
            stage = self.stages[index]
            baseline = release.stage_baseline("previous", core)
            key = "catalogueBaseline-" + engine
            self.write_primary_comparison(engine, self.output, core)
            with patch.object(reader, "validate_generic", wraps=reader.validate_generic) as generic, \
                    patch.object(reader, "reread_catalogue", wraps=reader.reread_catalogue) as reread:
                reader.validate_stage_receipt(stage, self.output, self.ids, baseline, release.VERSION, {})
            generic.assert_called_once_with(replace(stage, name="catalogue-comparison-"+engine), self.output,
                                            self.ids, baseline, release.VERSION, {})
            reread.assert_called_once_with(stage, self.output, self.ids, baseline, release.VERSION, key,
                                           release.CATALOGUE_SHA256[engine])
            self.assertIs(generic.call_args.args[2], self.ids)
            self.assertEqual(baseline, {"role":"previous-release", "version":"0.1.0-rc.42",
                                        "coreSHA256":release.BASELINE_CORE})
            with self.assertRaisesRegex(ValueError, "baseline catalogue receipt"):
                reader.validate_stage_receipt(stage, self.output, {**self.ids,key:release.inherited.CATALOGUE_SHA256[engine]},
                                              baseline, release.VERSION, {})
            with self.assertRaisesRegex(ValueError, "public baseline"):
                reader.validate_stage_receipt(stage, self.output, self.ids,
                                              {**baseline, "role":"historical-regression"}, release.VERSION, {})
            path = self.output / stage.artifact
            report = json.loads(path.read_bytes())
            report.update(resolvedDiagnostics=["fabricated"])
            path.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "independent re-read"):
                reader.validate_stage_receipt(stage, self.output, self.ids, baseline, release.VERSION, {})

    def test_public_reader_validates_complete_resumed_102_stage_manifest(self):
        # The fixture exercises the real verifier, inventory, baseline map,
        # two catalogue readers and portable resume validator. A semantic
        # double stands in for the remaining 100 browser artifacts.
        root = self.output / "source"
        evidence = self.output / "result"
        evidence.mkdir()
        def save(path, data):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
        for name in (*release.inherited.REQUIRED_AUXILIARY_INPUTS, release.ACCEPTANCE_PATH,
                     "scripts/browser-lock.json", "scripts/reproduce_v1.py", "scripts/frozen_acceptance.py"):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(release.ROOT / name, target)
        for engine in release.ENGINES:
            name = f"development-{engine}.json"
            shutil.copyfile(self.cat / name, root / release.CATALOGUE_PATH / name)
        save(root / "package.json", {"version": release.VERSION})
        save(root / "comparison/vendor/mermaid-12.2.0.min.js", "fictional provider")
        audit = {}
        for name in release.PREVIOUS_JS:
            save(root / "dist" / name, "fictional " + name)
            audit[name] = {"sha256": release.digest(root / "dist" / name)}
        save(root / "evidence/bundle-contents.json", {"files":audit})
        ids = {k:release.digest(p) for k,p in verifier.local_inputs(root, release).items()}
        ids.update(runtimeArchive="a"*64, hostRuntimeArchive="b"*64)
        for key, value in self.old["inputSHA256"].items():
            if key.startswith("baseline-"):
                ids[key.replace("baseline-previous/", "baseline-rc41/")] = value
        ids.update({"baseline-previous/"+k:v for k,v in release.PREVIOUS_JS.items()})
        ids.update(release.ADDITIONAL_CATALOGUE_SHA256)
        ids.update({"catalogueBaseline-"+e:v for e,v in release.CATALOGUE_SHA256.items()})
        core = ids["dist/zugumi.js"]
        stages = list(release.stages(self.controls, evidence, release.ENGINES, self.runtime, self.cat, self.host))
        names = [s.name for s in stages]
        baselines = {s.name: release.stage_baseline(s.baseline,core) for s in stages}
        for engine in release.ENGINES:
            self.write_primary_comparison(engine, evidence, core)
        steps = []
        for stage in stages:
            artifact = evidence / stage.artifact
            if not artifact.exists():
                save(artifact, {"fixture": stage.name})
            log = f"logs/{stage.name}.log"
            save(evidence / log, "fictional stage")
            files = {k: release.digest(evidence/k) for k in (stage.artifact, log)}
            steps.append(dict(name=stage.name, status="passed", exitCode=0, baseline=baselines[stage.name],
                              log=log, logSHA256=files[log], filesSHA256=files,
                              artifactsSHA256={stage.artifact:files[stage.artifact]}))
        environment = self.old["resumeProtocol"]["environment"]
        source = dict(commit="1"*40, tree="2"*40)
        context = dict(source=str(release.ROOT), output=str(evidence), python=sys.executable,
                       runtime=str(self.runtime), hostRuntime=str(self.host), catalogue=str(self.cat),
                       distributions={r:str(p) for r,p in self.controls.items()})
        plan = resume.stage_plan(stages)
        protocol = dict(schemaVersion=1, runId="1"*32, source=source, plan=plan, planSHA256=resume.fingerprint(plan),
                        planContext=context, inputSHA256=resume.fingerprint(ids), environment=environment,
                        environmentSHA256=resume.fingerprint(environment))
        history = dict(sequence=1, completedStages=51, completedStageNames=names[:51],
                       previousHistorySHA256=resume.fingerprint([]), previousStatus="paused",
                       completedFilesSHA256=resume.fingerprint(resume.prefix_inventory(steps[:51])),
                       previousReceiptSHA256="a"*64, quarantineManifestSHA256="b"*64, quarantinedFilesSHA256={},
                       resumedAt="2040-01-01T00:00:00Z", resumeId="3"*32, unfinishedStage=None,
                       **{k:protocol[k] for k in ("runId","source","inputSHA256","planSHA256","environmentSHA256")})
        record = dict(kind="v1-browser-acceptance", version=release.VERSION, baselineVersion=release.BASELINE_VERSION,
                      baselineCoreSHA256=release.BASELINE_CORE, status="passed", passed=True, completeAcceptance=True,
                      fullAcceptanceRequested=True, macosWKWebViewChecked=False, physicalPrinterChecked=False,
                      inputSHA256=ids, sourceCommit=source["commit"], coreSHA256=core,
                      runtimeArchiveSHA256=ids["runtimeArchive"], runnerSHA256=ids["scripts/reproduce_v1.py"],
                      executorSHA256=ids["scripts/frozen_acceptance.py"], steps=steps, stageBaselines=baselines,
                      requiredStages=names, selectedStages=names, resumeProtocol=protocol, resumeHistory=[history])
        def validate(stage, directory, identities, baseline, version, lock):
            if stage.name.startswith("rc42-catalogue-comparison-"):
                return reader.validate_stage_receipt(stage, directory, identities, baseline, version, lock)
            if stage.name in ("catalogue-chromium", "catalogue-webkit"):
                self.assertEqual(json.loads((directory / stage.artifact).read_bytes())["coreSHA256"], core)
            else:
                self.assertEqual(json.loads((directory / stage.artifact).read_bytes()), {"fixture":stage.name})
        path = evidence / "acceptance.json"
        save(path, record)
        with patch.object(release, "validate_stage_receipt", side_effect=validate) as checked:
            result = reader.verify(evidence, root)
            self.assertEqual(checked.call_count, 102)
            self.assertEqual(result, record)
            self.assertEqual(result["stageBaselines"]["rc41-catalogue-comparison-webkit"]["role"],
                             "historical-regression")
            for mutate, reason in (
                (lambda r: r.update(kind="rc42-browser-acceptance"), "completion differs: kind"),
                (lambda r: r["stageBaselines"]["rc41-catalogue-comparison-webkit"].update(role="previous-release"),
                 "stage baseline map differs"),
                (lambda r: r["inputSHA256"].pop("hostRuntimeArchive"), "input inventory differs"),
                (lambda r: r["inputSHA256"].pop("rc41Catalogue-chromium"), "additional catalogue differs"),
                (lambda r: r["inputSHA256"].pop("baseline-rc41/zugumi.js"), "Pinned baseline differs"),
            ):
                bad = deepcopy(record)
                mutate(bad)
                save(path, bad)
                with self.assertRaisesRegex(ValueError, reason):
                    reader.verify(evidence, root)

    def test_changed_predecessor_after_a_successful_read_is_rejected(self):
        path = self.output / release.ACCEPTANCE_PATH
        path.parent.mkdir(parents=True)
        path.write_bytes((self.cat / "acceptance.json").read_bytes())
        self.assertEqual(release.predecessor(self.output)["coreSHA256"], release.BASELINE_CORE)
        path.write_text("{}")
        with self.assertRaises(ValueError):
            release.predecessor(self.output)

    def test_inherited_shipping_must_match_the_terminal_even_for_noncore_inputs(self):
        historical = {key: value for key, value in self.old["inputSHA256"].items()
                      if key.startswith(("baseline-", "catalogueBaseline-")) or "Catalogue-" in key}
        def bind(controls, engines, path, paths, identities):
            paths.update({key: self.output / key for key in historical})
            identities.update(historical)
        historical["baseline-rc33/index.js"] = "0" * 64
        with patch.object(release.inherited, "bind_baselines", bind), self.assertRaisesRegex(ValueError, "RC42 terminal"):
            release.bind_baselines(self.controls, release.ENGINES, self.cat, {}, {})

    def test_baseline_binding_preserves_the_exact_inventory_and_rc42_catalogue(self):
        historical = {key:value for key,value in self.old["inputSHA256"].items()
                      if key.startswith(("baseline-", "catalogueBaseline-")) or "Catalogue-" in key}
        def bind(controls, engines, catalogue, paths, identities):
            self.assertEqual(controls["previous"], self.controls["rc41"])
            paths.update({key:self.output / key for key in historical})
            identities.update(historical)
        previous = self.controls["previous"]
        previous.mkdir()
        shipping = {}
        for name in release.PREVIOUS_JS:
            (previous / name).write_text("fixture " + name)
            shipping[name] = release.digest(previous / name)
        expected = {k.replace("baseline-previous/", "baseline-rc41/").replace("catalogueBaseline-", "rc41Catalogue-"):v
                    for k,v in historical.items()}
        expected.update({"baseline-previous/"+k:v for k,v in shipping.items()})
        expected.update({"catalogueBaseline-"+e:v for e,v in release.CATALOGUE_SHA256.items()})
        with patch.object(release.inherited, "bind_baselines", bind), patch.object(release, "PREVIOUS_JS", shipping):
            paths, identities = {}, {}
            release.bind_baselines(self.controls, release.ENGINES, self.cat, paths, identities)
            self.assertEqual(identities, expected)
            self.assertEqual(set(paths), set(expected))
            for name in shipping:
                self.assertEqual(paths["baseline-previous/"+name], previous/name)
                self.assertEqual(paths["baseline-rc41/"+name], self.output/"baseline-previous"/name)
            for engine in release.ENGINES:
                self.assertEqual(paths["catalogueBaseline-"+engine], self.cat / f"development-{engine}.json")
                self.assertEqual(paths["rc41Catalogue-"+engine], self.output/("catalogueBaseline-"+engine))
            engine = "chromium"
            path = self.output / "development-chromium.json"
            row = json.loads((self.cat/path.name).read_bytes())
            for changed in (dict(version="1.0.0"), dict(coreSHA256="0"*64), dict(browser={"engine":"webkit"}),
                            dict(strictEnvironment=False)):
                path.write_text(json.dumps({**row, **changed}))
                with self.assertRaisesRegex(ValueError, "catalogue differs"):
                    release.bind_baselines(self.controls, [engine, "webkit"], self.output, {}, {})
                with patch.dict(release.CATALOGUE_SHA256, {engine:release.digest(path)}), \
                        self.assertRaisesRegex(ValueError, "catalogue identity differs"):
                    release.bind_baselines(self.controls, release.ENGINES, self.output, {}, {})

    def test_host_and_bundled_archive_script_and_provider_modes(self):
        scripts = {"dist/"+name: name.encode() for name in release.PREVIOUS_JS if name != "index.js"}
        provider = "dist/mermaid-12.2.0.min.js"
        hashes = {k:sha256(v).hexdigest() for k,v in scripts.items()}
        hashes["hostMermaid"] = sha256(b"provider").hexdigest()
        for path, mode, files in ((self.runtime, "bundled", {**scripts,provider:b"provider"}),
                                  (self.host, "provided-by-host", scripts)):
            manifest = dict(version="1.0.0", mermaid=dict(version="12.2.0", delivery=mode, sha256=hashes["hostMermaid"]),
                            scripts={k:sha256(v).hexdigest() for k,v in files.items()})
            with ZipFile(path, "w") as archive:
                archive.writestr("runtime.json", json.dumps(manifest))
                for name, data in files.items():
                    archive.writestr(name, data)
            release.check_runtime_mode(path, mode, hashes)
        root = self.output / "source"
        root.mkdir()
        (root / "package.json").write_text(json.dumps({"version": release.VERSION}))
        with patch.object(release, "ROOT", root), patch.object(release, "acceptance_inputs",
                return_value=({"runtimeArchive": self.runtime}, {**hashes, "runtimeArchive": release.digest(self.runtime)})), \
                patch.object(release, "predecessor", return_value={"inputSHA256": {"hostMermaid": hashes["hostMermaid"]}}), \
                patch.object(release, "bind_baselines") as bind:
            paths, identities = release.prepare_inputs(self.controls, release.ENGINES, self.cat, self.runtime, self.host)
            self.assertEqual(paths, {"runtimeArchive": self.runtime, "hostRuntimeArchive": self.host})
            self.assertEqual(identities["runtimeArchive"], release.digest(self.runtime))
            self.assertEqual(identities["hostRuntimeArchive"], release.digest(self.host))
            bind.assert_called_once_with(self.controls, release.ENGINES, self.cat, paths, identities)
            original = release.check_runtime_mode
            def replace_after_check(path, mode, inputs):
                original(path, mode, inputs)
                if path == self.host:
                    with path.open("ab") as stream:
                        stream.write(b"changed during admission")
            with patch.object(release, "check_runtime_mode", replace_after_check), \
                    self.assertRaisesRegex(ValueError, "archive changed"):
                release.prepare_inputs(self.controls, release.ENGINES, self.cat, self.runtime, self.host)
        with self.assertRaises(ValueError):
            release.check_runtime_mode(self.host, "bundled", hashes)
        with ZipFile(self.host, "a") as archive:
            archive.writestr(provider, b"provider")
        with self.assertRaises(ValueError):
            release.check_runtime_mode(self.host, "provided-by-host", hashes)


if __name__ == "__main__":
    unittest.main()
