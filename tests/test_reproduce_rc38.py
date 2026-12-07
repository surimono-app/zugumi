"""The RC38 plan preserves historical comparisons and adds new exact controls."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc37 as previous
import reproduce_rc38 as release
import rc38_receipts as receipts
import verify_frozen_acceptance as verifier
from test_verify_frozen_acceptance import AcceptanceFixture
import tempfile


class ReleasePlanTests(unittest.TestCase):
    def test_new_plan_retains_all_fifty_six_previous_stages_and_adds_four(self):
        root = Path("/fictional-source")
        output = root / "evidence/rc38/new"
        controls = {role: root / role for role in ("previous", *release.HISTORICAL_CORES)}
        stages = list(release.stages(controls, output, release.ENGINES, root / "runtime.zip",
                                     root / release.CATALOGUE_PATH))
        inherited = {"previous": controls["rc36"],
                     **{role: controls[role] for role in previous.HISTORICAL_CORES}}
        old = list(previous.stages(inherited, output, release.ENGINES, root / "runtime.zip",
                                   root / release.CATALOGUE_PATH))
        self.assertEqual(len(old), 56)
        self.assertEqual(len(stages), 60)
        self.assertEqual(len({stage.name for stage in stages}), 60)
        self.assertEqual(len({stage.artifact for stage in stages}), 60)
        current = {stage.name: stage for stage in stages}
        for before in old:
            with self.subTest(stage=before.name):
                after = current[before.name]
                if before.name.startswith("catalogue-comparison-"):
                    self.assertEqual(after.baseline, "previous")
                    values = list(after.command)
                    self.assertEqual(values[values.index("--before-version") + 1], previous.VERSION)
                    self.assertEqual(values[values.index("--after-version") + 1], release.VERSION)
                    self.assertEqual(values[values.index("--before-bundle") + 1], controls["previous"] / "zugumi.js")
                else:
                    self.assertEqual(after.command, before.command)
                    self.assertEqual(after.baseline, "rc36" if before.baseline == "previous" else before.baseline)
        self.assertEqual(set(current) - {stage.name for stage in old}, {
            family + "-" + engine for family, _ in release.NEW_FOCUSED_STAGES for engine in release.ENGINES})

    def test_pins_match_the_exact_saved_rc37_catalogues(self):
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.37")
        self.assertEqual(release.BASELINE_CORE, "4b01cb99d6e0738f47608b875c6dd0ae2e92baf181a8d5e96d5b515d8155e017")
        self.assertEqual(release.HISTORICAL_CORES["rc36"], previous.BASELINE_CORE)
        self.assertEqual(len(release.HISTORICAL_CORES), 8)
        root = Path(__file__).resolve().parents[1]
        for engine, checksum in release.CATALOGUE_SHA256.items():
            path = root / release.CATALOGUE_PATH / f"development-{engine}.json"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), checksum)

    def test_old_complete_acceptance_cannot_be_relabelled_as_rc38(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = AcceptanceFixture(Path(directory))
            with self.assertRaisesRegex(ValueError, "kind"):
                verifier.verify_acceptance(fixture.evidence, fixture.root, release=release)

    def test_new_conditions_preserve_full_request_matrices(self):
        sequence = receipts.feature_conditions("sequence-self-label-variants")
        er = receipts.feature_conditions("er-identifier-clearance")
        self.assertEqual(len(sequence), 48)
        self.assertEqual(len(er), 24)
        self.assertEqual(sequence["self-tight-benigara-scale-075-A5-padding"][1],
                         dict(paper="A5", paperFit="auto", theme="benigara", plannedScale=.75,
                              appearance={"paddingPt": 8}))
        self.assertEqual(er["unbroken-auto-A5-auto-option-23"][1],
                         dict(paper="A5", fit="auto", orientation="auto", plannedScale=.8))
        self.assertTrue(receipts.ER_TARGETS <= set(er))


if __name__ == "__main__":
    unittest.main()
