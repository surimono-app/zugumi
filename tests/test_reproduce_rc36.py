"""RC36 keeps historical controls and binds new positive evidence exactly.

Receipt fixtures in these tests are synthetic metadata, not browser acceptance.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shlex
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_public_handoff as packager
import rc36_receipts
import reproduce_rc35 as previous
import reproduce_rc36 as release
import verify_frozen_acceptance as verifier
from reproduce_rc34 import Stage
from test_verify_frozen_acceptance import AcceptanceFixture


class ReleasePlanTests(unittest.TestCase):
    def setUp(self):
        self.root = Path("/fictional-source")
        self.output = self.root / "evidence/rc36/new"
        self.controls = {role: self.root / role for role in ("previous", *release.HISTORICAL_CORES)}
        self.stages = list(release.stages(self.controls, self.output, release.ENGINES,
                                        self.root / "runtime.zip", self.root / release.CATALOGUE_PATH))

    def test_both_browsers_keep_all_retained_stages_and_add_three_features(self):
        self.assertEqual(len(self.stages), 50)
        self.assertEqual(len({stage.name for stage in self.stages}), 50)
        self.assertEqual(len({stage.artifact for stage in self.stages}), 50)
        inherited_controls = {"previous": self.controls["rc34"],
                              **{name: self.controls[name] for name in previous.HISTORICAL_CORES}}
        retained = list(previous.stages(inherited_controls, self.output, release.ENGINES,
                                       self.root / "runtime.zip", self.root / release.CATALOGUE_PATH))
        actual = {stage.name: stage for stage in self.stages}
        for stage in retained:
            with self.subTest(stage=stage.name):
                current = actual[stage.name]
                if stage.name.startswith("catalogue-comparison-"):
                    self.assertEqual(current.baseline, "previous")
                    values = list(current.command)
                    self.assertEqual(values[values.index("--before-version") + 1], release.BASELINE_VERSION)
                    self.assertEqual(values[values.index("--after-version") + 1], release.VERSION)
                    self.assertEqual(values[values.index("--before-bundle") + 1], self.controls["previous"] / "zugumi.js")
                else:
                    self.assertEqual(current.command, stage.command)
                    self.assertEqual(current.baseline, "rc34" if stage.baseline == "previous" else stage.baseline)

    def test_previous_and_historical_roles_cannot_be_confused(self):
        self.assertEqual(release.stage_baseline("previous", "c" * 64)["coreSHA256"], release.BASELINE_CORE)
        self.assertEqual(release.stage_baseline("rc34", "c" * 64)["coreSHA256"], previous.BASELINE_CORE)
        self.assertEqual(release.stage_baseline("current", "c" * 64)["version"], release.VERSION)
        with self.assertRaisesRegex(ValueError, "Unknown baseline"):
            release.stage_baseline("rc28", "c" * 64)

    def test_command_rewrite_requires_one_existing_value(self):
        for command in (("run",), ("run", "--value"), ("--value", "a", "--value", "b")):
            with self.subTest(command=command), self.assertRaises(ValueError):
                release.replace_argument(command, "--value", "updated")

    def test_generic_verifier_builds_the_selected_release_plan(self):
        planned = verifier.expected_stages(self.root, self.output, release=release)
        self.assertEqual([stage.name for stage in planned], [stage.name for stage in self.stages])
        first = list(planned[0].command)
        self.assertEqual(first[first.index("--previous-dist") + 1], self.root / "baselines/rc35/dist")
        self.assertEqual(len(verifier.expected_stages(self.root, self.output)), 44)

    def test_rc35_receipt_cannot_be_relabelled_as_rc36_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = AcceptanceFixture(Path(directory))
            with self.assertRaisesRegex(ValueError, "kind"):
                verifier.verify_acceptance(fixture.evidence, fixture.root, release=release)

    def test_handoff_selects_exactly_registered_release_contracts(self):
        self.assertIs(packager.release_module("rc36"), release)
        self.assertIs(packager.release_module(release.VERSION), release)
        self.assertIs(packager.release_module("rc35"), previous)
        with self.assertRaisesRegex(ValueError, "No continuation contract"):
            packager.release_module("../../another-module")
        self.assertEqual(len(packager.pinned_baselines(release)), 7)

    def test_generated_handoff_command_contains_each_exact_baseline(self):
        guide = packager.continuation_guide({"head": "a" * 40}, "history.zip", "runtime.zip", release=release)
        command = guide.split("python scripts/reproduce_rc36.py", 1)[1].split("```", 1)[0]
        arguments = shlex.split(command.replace(chr(92) + "\n", " "))
        expected = {"--previous-dist": "baselines/rc35/dist",
                    **{"--" + name + "-regression-dist": "baselines/" + name + "/dist"
                       for name in release.HISTORICAL_CORES}}
        for key, value in expected.items():
            self.assertEqual(arguments.count(key), 1)
            self.assertEqual(arguments[arguments.index(key) + 1], value)
        self.assertNotIn("+", arguments)
        self.assertIn("evidence/rc36/acceptance-final/acceptance.json", guide)
        self.assertIn(release.CATALOGUE_PATH, guide)

    def test_selected_release_freezes_the_python_selection_and_exclusion_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            for name in ("python-source-selection.json", "python-source-exclusions.json"):
                (root / "scripts" / name).write_text('{}')
            current = verifier.source_inputs(root, release=release)
            historical = verifier.source_inputs(root, release=previous)
            self.assertEqual(set(current) - set(historical),
                             {"scripts/python-source-selection.json", "scripts/python-source-exclusions.json"})


class FeatureReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="rc36-receipt-")
        self.addCleanup(self.temporary.cleanup)
        self.output = Path(self.temporary.name)
        self.family = "sequence-page-height"
        self.stage = Stage(self.family + "-chromium", (),
                           self.family + "/chromium/" + self.family + "-chromium.json", "previous")
        self.path = self.output / self.stage.artifact
        self.path.parent.mkdir(parents=True)
        self.lock = json.loads((Path(__file__).resolve().parents[1] / "scripts/browser-lock.json").read_text())
        environment = {"engine": "chromium", **{name: self.lock[name] for name in
                       ("chromium", "playwrightPython", "pillowPython")},
                       "fonts": {name: {"family": name, "sha256": value, **self.lock["fontFaces"][name]}
                                 for name, value in self.lock["fonts"].items()}}
        source = "sequenceDiagram\nparticipant A\nA->>A: fictional receipt fixture\n"
        source_file = "fixtures/rc36-sequence-height-cases/synthetic.mmd"
        source_hash = sha256(source.encode()).hexdigest()
        self.identities = {"dist/zugumi.js": "a" * 64,
                           rc36_receipts.FEATURE_PRODUCERS[self.family]: "c" * 64,
                           source_file: source_hash}
        self.baseline = {"coreSHA256": "b" * 64, "version": release.BASELINE_VERSION}
        cases = {}
        for index in range(rc36_receipts.MINIMUM_CASES[self.family]):
            paper = "A4" if index % 2 == 0 else "A5"
            pair = dict(source=source, sourceFile=source_file, sourceSHA256=source_hash,
                        request=dict(paper=paper, paperFit="auto"))
            for phase in ("before", "after"):
                filename = f"{index}-{phase}.svg"
                saved = self.path.parent / filename
                saved.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>Fictional metadata test</text></svg>')
                pair[phase] = dict(sourcePreserved=True, fits=True, widthPt=100, heightPt=120,
                                   svgFile=filename, svgSHA256=sha256(saved.read_bytes()).hexdigest())
            cases[str(index)] = pair
        self.data = dict(passed=True, environment=environment, version=release.VERSION,
                         coreSHA256="a" * 64, beforeSHA256="b" * 64,
                         producerSHA256="c" * 64, cases=cases, failures=[])

    def validate(self):
        self.path.write_text(json.dumps(self.data))
        rc36_receipts.validate_stage_receipt(self.stage, self.output, self.identities,
                                           self.baseline, release.VERSION, self.lock)

    def test_complete_source_bound_saved_drawings_are_accepted(self):
        self.validate()

    def test_missing_or_truncated_feature_rows_cannot_pass(self):
        for rows in ({}, {"0": self.data["cases"]["0"]}):
            with self.subTest(rows=rows):
                self.data["cases"] = rows
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    self.validate()

    def test_a_changed_producer_cannot_reuse_the_stage(self):
        self.data["producerSHA256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "producer"):
            self.validate()

    def test_source_text_and_fixture_identity_must_agree(self):
        self.data["cases"]["0"]["source"] += "A->>A: unrecorded\n"
        with self.assertRaisesRegex(ValueError, "frozen fixture"):
            self.validate()

    def test_every_phase_must_preserve_source(self):
        self.data["cases"]["0"]["after"]["sourcePreserved"] = False
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.validate()

    def test_svg_bytes_cannot_change_after_the_producer(self):
        (self.path.parent / "0-after.svg").write_text("different drawing")
        with self.assertRaisesRegex(ValueError, "SVG differs"):
            self.validate()

    def test_saved_svg_cannot_escape_the_stage_directory(self):
        self.data["cases"]["0"]["after"]["svgFile"] = "../../outside.svg"
        with self.assertRaises(ValueError):
            self.validate()

    def test_nonphysical_sizes_are_not_successful_receipts(self):
        original = deepcopy(self.data)
        for value in (True, 0, -1, float("inf"), float("nan")):
            with self.subTest(value=value):
                self.data = deepcopy(original)
                self.data["cases"]["0"]["after"]["heightPt"] = value
                with self.assertRaisesRegex(ValueError, "finite and positive"):
                    self.validate()

    def test_one_paper_cannot_stand_in_for_both(self):
        for pair in self.data["cases"].values():
            pair["request"]["paper"] = "A4"
        with self.assertRaisesRegex(ValueError, "Both paper"):
            self.validate()

    def use_er_controls(self):
        family = "er-unbroken-padding"
        self.stage = Stage(family + "-chromium", (), self.stage.artifact, "previous")
        self.identities[rc36_receipts.FEATURE_PRODUCERS[family]] = "c" * 64
        self.data["directControls"] = {
            name: dict(accepted=False, unchanged=True, attributesRestored=True,
                       trips=1 if "rollback" in name else 0)
            for name in rc36_receipts.ER_CONTROL_NAMES
        }
        self.data["directControls"]["positive"] = dict(accepted=True, unchanged=False,
            secondAccepted=False, secondUnchanged=True, trips=0)

    def test_complete_er_rollback_and_repeat_controls_are_accepted(self):
        self.use_er_controls()
        self.validate()

    def test_missing_er_fault_controls_cannot_pass(self):
        self.use_er_controls()
        del self.data["directControls"]["namespace-rollback"]
        with self.assertRaisesRegex(ValueError, "controls are missing"):
            self.validate()

    def test_er_fault_must_reach_its_injected_failure(self):
        self.use_er_controls()
        self.data["directControls"]["late-measurement-rollback"]["trips"] = 0
        with self.assertRaisesRegex(ValueError, "reach its fault"):
            self.validate()

    def test_rejected_er_candidate_must_restore_attributes(self):
        self.use_er_controls()
        self.data["directControls"]["namespace-rollback"]["attributesRestored"] = False
        with self.assertRaisesRegex(ValueError, "complete prior drawing"):
            self.validate()

    def test_er_candidate_cannot_keep_mutating_on_repeat(self):
        self.use_er_controls()
        self.data["directControls"]["positive"]["secondAccepted"] = True
        with self.assertRaisesRegex(ValueError, "repeated application"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
