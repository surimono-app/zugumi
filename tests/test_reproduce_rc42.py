"""Fictional controls for the RC42 release boundary. No browser is executed."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc42 as release
import frozen_acceptance_resume as resume
from compare_catalogues import compare_catalogues
from er_staggered_continuation_receipts import validate_continuation_data
import rc42_receipts as reader
from reproduce_rc34 import Stage
from verify_frozen_acceptance import expected_stages


def synthetic_gate(distributions, output, engine):
    return Stage("block-connector-clearance-" + engine, (), "fiction-" + engine + ".json", "previous")


def refuse_synthetic_gate(*_args):
    raise ValueError("Synthetic gate has no release evidence")


class ReleaseBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.output = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.js = {name: sha256(name.encode()).hexdigest() for name in release.inherited.FROZEN_JS}
        self.hashes = {engine: sha256(engine.encode()).hexdigest() for engine in release.ENGINES}
        self.stack.enter_context(patch.multiple(release, PREVIOUS_JS=self.js, BASELINE_CORE=self.js["zugumi.js"],
            CATALOGUE_PATH="evidence/rc41/fictional", CATALOGUE_SHA256=self.hashes,
            FAMILY_GATES={"block-connector-clearance": (synthetic_gate, refuse_synthetic_gate)}))
        self.controls = {role: self.output / role for role in ("previous", *release.HISTORICAL_CORES,
                                                               *release.ADDITIONAL_BASELINES)}
        self.runtime = self.output / "fictional-runtime.zip"
        self.catalogue = self.output / "fictional-rc41"
        self.identities = {"baseline-previous/" + key: value for key, value in self.js.items()}
        self.identities["dist/zugumi.js"] = "7" * 64
        self.stages = list(release.stages(self.controls, self.output, release.ENGINES, self.runtime, self.catalogue))

    def cli_arguments(self):
        args = ["reproduce_rc42.py", "--previous-dist", str(self.controls["previous"]),
                "--checkpoint-dist", str(self.controls[release.CHECKPOINT_ROLE]),
                "--pre-a5-dist", str(self.controls[release.PRE_A5_ROLE]),
                "--frozen-rc40-dist", str(self.controls[release.inherited.FROZEN_ROLE]),
                "--runtime", str(self.runtime), "--output", str(self.output / "run")]
        for role in release.HISTORICAL_CORES:
            args.extend(("--" + role + "-regression-dist", str(self.controls[role])))
        return args

    def test_cli_full_plan_preserves_control_roles_and_resume_options(self):
        args = self.cli_arguments() + ["--browser", "webkit", "--browser", "chromium",
               "--previous-catalogue-dir", str(self.catalogue), "--resume", "--max-stages", "3"]
        with patch.object(sys, "argv", args), patch.object(release, "run_frozen_acceptance", return_value=75) as run:
            self.assertEqual(release.main(), 75)
        options = run.call_args.kwargs
        self.assertTrue(options["full_requested"] and options["resumable"] and options["resume"])
        self.assertEqual(options["max_stages"], 3)
        self.assertEqual(options["selected"], options["required"])
        self.assertEqual([s.name for s in options["required"]], [s.name for s in self.stages])
        self.assertEqual(options["previous_version"], release.BASELINE_VERSION)
        self.assertEqual(options["previous_core"], release.BASELINE_CORE)
        self.assertEqual(options["plan_context"]["distributions"], {k:str(v) for k, v in self.controls.items()})
        self.assertEqual(options["plan_context"]["runtime"], str(self.runtime))
        self.assertEqual(options["plan_context"]["catalogue"], str(self.catalogue))

    def test_cli_subsets_are_partial_and_partial_resume_is_rejected(self):
        stage_name = "block-connector-clearance-webkit"
        for extra, count in ((["--only", stage_name], 1), (["--browser", "chromium"], 47)):
            with self.subTest(extra=extra), patch.object(sys, "argv", self.cli_arguments() + extra), \
                    patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                self.assertEqual(release.main(), 0)
                options = run.call_args.kwargs
                self.assertFalse(options["full_requested"] or options["resumable"] or options["resume"])
                self.assertEqual(len(options["selected"]), count)
                self.assertEqual(len(options["required"]), 94)
                self.assertEqual(options["plan_context"]["catalogue"], str(release.ROOT / release.CATALOGUE_PATH))
        for extra in (["--only", stage_name, "--resume"], ["--browser", "webkit", "--max-stages", "2"],
                      ["--only", "unknown"], ["--max-stages", "0"]):
            with self.subTest(extra=extra), patch.object(sys, "argv", self.cli_arguments() + extra), \
                    patch.object(release, "run_frozen_acceptance") as run, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    release.main()
                run.assert_not_called()
        self.assertFalse((self.output / "run").exists())

    def test_family_reader_runs_only_after_the_generic_browser_and_build_checks(self):
        lock = json.loads((release.ROOT / "scripts/browser-lock.json").read_bytes())
        for engine in release.ENGINES:
            stage = next(s for s in self.stages if s.name == "block-connector-clearance-" + engine)
            baseline = release.stage_baseline("previous", self.identities["dist/zugumi.js"])
            environment = {key: lock[key] for key in (engine, "playwrightPython", "pillowPython")}
            environment.update(engine=engine, fonts={family: dict(family=family, sha256=value, **lock["fontFaces"][family])
                                                    for family, value in lock["fonts"].items()})
            data = dict(passed=True, version=release.VERSION, baselineVersion=release.BASELINE_VERSION,
                        coreSHA256=self.identities["dist/zugumi.js"], baselineCoreSHA256=release.BASELINE_CORE,
                        strictEnvironment=True, browser=environment, failures=[], pageErrors=[], externalRequests=[])
            family_reader = Mock()
            def validate(record):
                (self.output / stage.artifact).write_text(json.dumps(record))
                return reader.validate_stage_receipt(stage, self.output, self.identities, baseline, release.VERSION, lock)
            with patch.dict(release.FAMILY_GATES, {"block-connector-clearance": (synthetic_gate, family_reader)}):
                validate(data)
                family_reader.assert_called_once_with(stage, self.output, self.identities, baseline, release.VERSION, lock)
                other = next(name for name in release.ENGINES if name != engine)
                for changes in ({"partial": True}, {"targetOnly": True}, {"coreSHA256": release.BASELINE_CORE},
                                {"browser": {**environment, "engine": other}}, {"developmentOnly": True},
                                {"partial": 1}, {"targetOnly": "false"}, {"version": release.BASELINE_VERSION},
                                {"baselineCoreSHA256": self.identities["dist/zugumi.js"]}, {"passed": False},
                                {"strictEnvironment": False}, {"pageErrors": ["error"]}):
                    with self.subTest(engine=engine, changes=changes), self.assertRaises(ValueError):
                        validate({**data, **changes})
                for field in ("version", "baselineVersion", "strictEnvironment", "failures", "externalRequests"):
                    with self.subTest(omitted=field), self.assertRaises(ValueError):
                        validate({key: value for key, value in data.items() if key != field})
                family_reader.assert_called_once()

    def test_preserves_the_complete_historical_plan_and_adds_distinct_comparisons(self):
        self.assertEqual(len(self.stages), 94)
        self.assertEqual(len({s.artifact for s in self.stages}), 94)
        for engine in release.ENGINES:
            inherited = list(release.inherited.stages({**self.controls, "previous": self.controls["rc39"]},
                self.output, (engine,), self.runtime, release.ROOT / release.inherited.CATALOGUE_PATH))
            keep = [row for row in self.stages if row.name.endswith("-" + engine)
                    and not row.name.startswith(("rc41-catalogue-comparison-", "block-connector-clearance-"))]
            self.assertEqual(len(keep), 45)
            for before, after in zip(inherited, keep, strict=True):
                expected = before
                if "catalogue-comparison-" in before.name:
                    expected = replace(expected, command=release.replace_argument(before.command,
                                       "--after-version", release.VERSION))
                if expected.baseline == "previous":
                    expected = replace(expected, baseline="rc39")
                self.assertEqual(after, expected)

            comparisons = [s for s in self.stages if "catalogue-comparison-" in s.name and s.name.endswith(engine)]
            self.assertEqual({s.baseline for s in comparisons}, {"rc39", "rc40-frozen", "previous"})
            for stage in comparisons:
                command = stage.command
                self.assertEqual(command[command.index("--after") + 1], self.output / f"development-{engine}.json")
                self.assertEqual(command[command.index("--before-bundle") + 1],
                                 self.controls[stage.baseline] / "zugumi.js")
                version = release.stage_baseline(stage.baseline, "unused")["version"]
                self.assertEqual(command[command.index("--before-version") + 1], version)
        self.assertEqual([s.name for s in expected_stages(release.ROOT, self.output, release)],
                         [s.name for s in self.stages])

    def test_92_common_stages_cannot_make_a_complete_release_without_the_family(self):
        self.assertEqual(sum(len(list(release.common_stages(self.controls, self.output, engine,
                             self.runtime, self.catalogue))) for engine in release.ENGINES), 92)
        with patch.object(release, "FAMILY_GATES", {}), self.assertRaisesRegex(ValueError, "registered"):
            expected_stages(release.ROOT, self.output, release)
        with patch.object(release, "PREVIOUS_JS", {}), self.assertRaisesRegex(ValueError, "pins"):
            reader.verify(self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_resume_rejects_old_identity_and_fabricated_or_incomplete_plan(self):
        self.assertEqual(resume.protocol_release(release.VERSION), "rc42")
        def check(record):
            resume.validate_resume_record(record, self.stages, self.output, {}, expected_version=release.VERSION)
        with self.assertRaisesRegex(ValueError, "Resume release differs"):
            check(dict(kind="rc41-browser-acceptance", version=release.inherited.VERSION))
        with self.assertRaisesRegex(ValueError, "requires its frozen full-plan protocol"):
            resume.validate_completed_resume({}, self.output, release)
        for omit in ("block-connector-clearance-webkit", "catalogue-comparison-webkit",
                     "rc40-catalogue-comparison-chromium", "rc41-catalogue-comparison-webkit"):
            names = [row.name for row in self.stages if row.name != omit]
            with self.subTest(omit=omit), self.assertRaisesRegex(ValueError, "exact full ordered plan"):
                check(dict(kind="rc42-browser-acceptance", version=release.VERSION, completeAcceptance=True,
                           fullAcceptanceRequested=True, requiredStages=names, selectedStages=names))

    def test_rc42_protocol_reads_its_own_initial_record_and_rc41_refuses_it(self):
        ids = {"dist/zugumi.js": "1" * 64, "runtimeArchive": "2" * 64}
        names = [stage.name for stage in self.stages]
        plan = resume.stage_plan(self.stages)
        environment = {"synthetic": True}
        source = {"commit": "1" * 40, "tree": "2" * 40}
        record = dict(kind="rc42-browser-acceptance", version=release.VERSION,
                      requiredStages=names, selectedStages=names, fullAcceptanceRequested=True,
                      inputSHA256=ids, coreSHA256=ids["dist/zugumi.js"], runtimeArchiveSHA256=ids["runtimeArchive"],
                      macosWKWebViewChecked=False, physicalPrinterChecked=False, steps=[], resumeHistory=[],
                      sourceCommit=source["commit"], resumeProtocol=dict(schemaVersion=1, runId="1" * 32,
                      plan=plan, planSHA256=resume.fingerprint(plan), inputSHA256=resume.fingerprint(ids),
                      environment=environment, environmentSHA256=resume.fingerprint(environment), source=source))
        self.assertEqual(resume.validate_resume_record(record, self.stages, self.output, ids,
                         expected_version=release.VERSION), ([], None, {}))
        with self.assertRaisesRegex(ValueError, "Resume release differs"):
            resume.validate_resume_record(record, self.stages, self.output, ids, expected_version=release.inherited.VERSION)

    def test_additional_consumer_and_native_inputs_are_sealed(self):
        from verify_frozen_acceptance import source_inputs
        root = self.output / "root"
        required = ["tests/consumer-surface/" + name for name in ("consumer.mts", "runtime.mjs", "predecessor.json")]
        required += ["integration/macos/" + name for name in
                     ("Proof.swift", "upstream/RenderedDiagram.swift", "PDFMetrics.c", "PDFMetrics.h", "proof.js")]
        required += ["evidence/rc41/supplement/inventory.json", "evidence/rc41/supplement/sdk/prepared.json"]
        for name in required:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("synthetic reference")
        with patch.object(release, "ROOT", root), patch.object(release.inherited, "source_input_paths", return_value={}):
            candidate = release.source_input_paths()
            self.assertEqual(set(required), set(candidate))
            self.assertEqual(candidate, source_inputs(root, release))
            self.assertTrue(set(required).isdisjoint(set(release.inherited.SOURCE_ROOT_FILES)))
            for name in required:
                (root / name).unlink()
                with self.assertRaisesRegex(ValueError, "Missing required"):
                    release.source_input_paths()
                (root / name).write_text("synthetic replacement")
            (root / required[0]).unlink()
            (root / required[0]).symlink_to(root / required[1])
            with self.assertRaisesRegex(ValueError, "Missing required"):
                release.source_input_paths()
            with self.assertRaisesRegex(ValueError, "regular file"):
                source_inputs(root, release)

    def test_public_reader_rejects_old_receipt_omitted_comparison_and_fabricated_steps(self):
        from verify_frozen_acceptance import local_inputs
        source, evidence = self.output / "source", self.output / "evidence"
        evidence.mkdir()
        def save(name, content):
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            return release.digest(path)
        audit = {name: {"sha256": save("dist/" + name, "candidate " + name)} for name in self.js}
        save("evidence/bundle-contents.json", json.dumps({"files": audit}))
        save("comparison/vendor/mermaid-12.2.0.min.js", "fictional")
        save("scripts/browser-lock.json", "{}")
        save("scripts/reproduce_rc42.py", "# synthetic runner")
        save("scripts/frozen_acceptance.py", "# synthetic executor")
        save("package.json", json.dumps(dict(version=release.VERSION)))
        for name in release.REQUIRED_AUXILIARY_INPUTS:
            save(name, "fictional input")
        ids = {name: release.digest(path) for name, path in local_inputs(source, release=release).items()}
        ids.update(release.ADDITIONAL_CATALOGUE_SHA256)
        ids.update({"catalogueBaseline-" + engine: self.hashes[engine] for engine in release.ENGINES})
        ids.update({"baseline-previous/" + name: value for name, value in self.js.items()})
        ids.update({"baseline-" + role + "/zugumi.js": value for role, value in release.HISTORICAL_CORES.items()})
        for role, definition in release.ADDITIONAL_BASELINES.items():
            for name, value in definition["javascriptSHA256"].items():
                ids["baseline-" + role + "/" + name] = value
        ids["runtimeArchive"] = "e" * 64
        names = [stage.name for stage in self.stages]
        record = dict(kind="rc42-browser-acceptance", version=release.VERSION, baselineVersion=release.BASELINE_VERSION,
                      baselineCoreSHA256=release.BASELINE_CORE, passed=True, completeAcceptance=True,
                      fullAcceptanceRequested=True, status="passed", macosWKWebViewChecked=False,
                      physicalPrinterChecked=False, inputSHA256=ids, coreSHA256=ids["dist/zugumi.js"],
                      runtimeArchiveSHA256=ids["runtimeArchive"], runnerSHA256=ids["scripts/reproduce_rc42.py"],
                      executorSHA256=ids["scripts/frozen_acceptance.py"], requiredStages=names, selectedStages=names,
                      steps=[])
        for changes, message in (({"version": release.inherited.VERSION}, "completion differs: version"),
                                 ({"requiredStages": names[:-1]}, "full ordered RC42"),
                                 ({"selectedStages": [n for n in names if n != "rc41-catalogue-comparison-webkit"]},
                                  "full ordered RC42"), ({}, "missing or truncated")):
            with self.subTest(message=message):
                (evidence / "acceptance.json").write_text(json.dumps({**record, **changes}))
                with self.assertRaisesRegex(ValueError, message):
                    reader.verify(evidence, source)

    def test_rc41_pins_are_required_before_reading_any_stage(self):
        stage = self.stages[0]
        baseline = release.stage_baseline(stage.baseline, "new")
        for name in self.js:
            changed = {**self.identities, "baseline-previous/" + name: "0" * 64}
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "four accepted"):
                reader.validate_stage_receipt(stage, self.output, changed, baseline, release.VERSION, {})
        with self.assertRaisesRegex(ValueError, "release or engine"):
            reader.validate_stage_receipt(stage, self.output, self.identities, baseline, release.inherited.VERSION, {})

    def test_retained_reader_consumes_only_original_rc39_inputs(self):
        stage = next(row for row in self.stages if row.name == "er-staggered-branch-chromium")
        baseline = release.stage_baseline(stage.baseline, "new")
        ids = {**self.identities, "baseline-rc39/index.js": "3" * 64, "rc39Catalogue-chromium": "4" * 64,
               "catalogueBaseline-chromium": self.hashes["chromium"]}
        with patch.object(reader.inherited, "validate_stage_receipt") as old:
            reader.validate_stage_receipt(stage, self.output, ids, baseline, release.VERSION, {})
            projected_stage, _, projected, old_baseline, version, _ = old.call_args.args
            self.assertEqual(projected_stage.baseline, "previous")
            self.assertEqual(old_baseline, release.inherited.stage_baseline("previous", "unused"))
            self.assertEqual(version, release.VERSION)
            self.assertEqual(projected["baseline-previous/index.js"], "3" * 64)
            self.assertNotIn("baseline-previous/zugumi.js", projected)
            self.assertEqual(projected["catalogueBaseline-chromium"], "4" * 64)
            self.assertEqual(ids["baseline-previous/index.js"], self.js["index.js"])
        with self.assertRaisesRegex(ValueError, "cannot substitute RC41"):
            reader.validate_stage_receipt(replace(stage, baseline="previous"), self.output, ids,
                release.stage_baseline("previous", "new"), release.VERSION, {})

    def test_input_binding_reads_all_four_shipping_files_and_renames_rc39(self):
        directory = self.controls["previous"]
        directory.mkdir()
        self.catalogue.mkdir()
        for name in self.js:
            (directory / name).write_text(name)
        for engine in release.ENGINES:
            path = self.catalogue / f"development-{engine}.json"
            path.write_text(json.dumps(dict(version=release.BASELINE_VERSION, coreSHA256=release.BASELINE_CORE,
                                           strictEnvironment=True, browser=dict(engine=engine))))
            self.hashes[engine] = release.digest(path)

        def bind_old(distributions, engines, directory, paths, identities):
            self.assertEqual(distributions["previous"], self.controls["rc39"])
            self.assertEqual(directory, release.ROOT / release.inherited.CATALOGUE_PATH)
            for key in ("baseline-previous/index.js", "baseline-rc40-frozen/index.js", "catalogueBaseline-webkit"):
                paths[key], identities[key] = self.output / "fictional", "1" * 64

        with patch.object(release.inherited, "bind_baselines", side_effect=bind_old):
            paths, identities = {}, {}
            release.bind_baselines(self.controls, release.ENGINES, self.catalogue, paths, identities)
            self.assertEqual(paths.keys(), identities.keys())
            self.assertEqual(identities["baseline-rc39/index.js"], "1" * 64)
            self.assertEqual(identities["baseline-rc40-frozen/index.js"], "1" * 64)
            self.assertEqual(identities["rc39Catalogue-webkit"], "1" * 64)
            self.assertEqual(identities["catalogueBaseline-webkit"], self.hashes["webkit"])
            for name, value in self.js.items():
                self.assertEqual(identities["baseline-previous/" + name], value)
                (directory / name).write_text("altered")
                with self.subTest(asset=name), self.assertRaisesRegex(ValueError, "distribution differs"):
                    release.bind_baselines(self.controls, release.ENGINES, self.catalogue, {}, {})
                (directory / name).write_text(name)
            (directory / "unclaimed.js").touch()
            with self.assertRaisesRegex(ValueError, "exactly four"):
                release.bind_baselines(self.controls, release.ENGINES, self.catalogue, {}, {})

    def test_legacy_cli_routes_only_rc42_evidence_to_the_frozen_reader(self):
        import verify_candidate
        record = {"version": release.VERSION, "steps": self.stages}
        with patch.object(reader, "verify", return_value=record) as verify, redirect_stdout(io.StringIO()) as message:
            self.assertIs(verify_candidate.verify_release(release.VERSION, acceptance=self.output), record)
            self.assertIn("frozen browser evidence for 0.1.0-rc.42 (94 stages)", message.getvalue())
            self.assertIn("Delivery archive verification is a separate gate", message.getvalue())
            verify.assert_called_once_with(self.output)
            for options in ({}, {"previous": self.runtime, "runtime": self.runtime},
                            {"acceptance": self.output, "runtime": self.runtime}):
                with self.assertRaisesRegex(ValueError, "--acceptance"):
                    verify_candidate.verify_release(release.VERSION, **options)
            with self.assertRaisesRegex(ValueError, "--acceptance"):
                verify_candidate.verify_release(release.inherited.VERSION, acceptance=self.output)
            verify.assert_called_once()

    def test_rc41_continuation_reader_requires_explicit_rc42_version(self):
        require = resume.require
        row = dict(kind="er-staggered-continuation-comparison", version=release.VERSION, passed=True,
                   strictEnvironment=True, targetOnly=False, failures=[], pageErrors=[], externalRequests=[],
                   completeReleaseAcceptance=False)
        with self.assertRaisesRegex(ValueError, "execution did not complete"):
            validate_continuation_data(row, {}, require, None)
        with self.assertRaisesRegex(ValueError, "checkpoint identity differs"):
            validate_continuation_data(row, {}, require, None, expected_version=release.VERSION)

    def test_all_three_comparisons_recompute_the_complete_saved_record(self):
        core = self.identities["dist/zugumi.js"]
        for engine in release.ENGINES:
            current = self.output / f"development-{engine}.json"
            observation = dict(ok=True, sourcePreserved=True, diagnostics=[], fits=True, minPt=10,
                               widthPt=12, heightPt=15, missing=[], outside=[], broken=[])
            cases = [dict(id=str(n), sourceSHA256="f"*64, papers=dict(A4=observation, A5=observation))
                     for n in range(360)]
            row = dict(mode="proof", theme="fictional", strictEnvironment=True, version=release.VERSION, coreSHA256=core,
                       pageErrors=[], externalRequests=[], cases=cases, browser={"engine":engine, engine:"test",
                       "playwrightPython":"test", "pillowPython":"test", "fonts":{"test":dict(family="test",
                       postScriptName="test", index=0, sha256="f"*64)}})
            current.write_text(json.dumps(row))
            for stage in [s for s in self.stages if "catalogue-comparison-" in s.name and s.name.endswith(engine)]:
                baseline = release.stage_baseline(stage.baseline, core)
                before = {**row, "version": baseline["version"], "coreSHA256": baseline["coreSHA256"]}
                prior = self.output / (stage.baseline + "-" + engine + ".json")
                prior.write_text(json.dumps(before))
                stage = replace(stage, command=release.replace_argument(stage.command, "--before", prior))
                hash_before = release.digest(prior)
                pins, key = {
                    "rc39": (release.inherited.CATALOGUE_SHA256, "rc39Catalogue-"),
                    "rc40-frozen": (release.inherited.FROZEN_CATALOGUE_SHA256, "rc40Catalogue-"),
                    "previous": (release.CATALOGUE_SHA256, "catalogueBaseline-"),
                }[stage.baseline]
                ids = {**self.identities, key + engine: hash_before}
                report = compare_catalogues(before, row)
                self.assertTrue(report["passed"], report["validationErrors"])
                report["recordSHA256"] = {"before": hash_before, "after": release.digest(current)}
                artifact = self.output / stage.artifact
                with self.subTest(stage=stage.name), patch.dict(pins, {engine: hash_before}):
                    artifact.write_text(json.dumps(report))
                    reader.validate_stage_receipt(stage, self.output, ids, baseline, release.VERSION, {})
                    report["newPasses"] = ["invented"]
                    artifact.write_text(json.dumps(report))
                    with self.assertRaisesRegex(ValueError, "independent re-read"):
                        reader.validate_stage_receipt(stage, self.output, ids, baseline, release.VERSION, {})


if __name__ == "__main__":
    unittest.main()
