"""RC39 adds exact new comparisons without changing earlier defect baselines."""

from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc38 as previous
import reproduce_rc39 as release
import rc39_receipts as receipts
import verify_frozen_acceptance as verifier
from test_verify_frozen_acceptance import AcceptanceFixture


class ReleasePlanTests(unittest.TestCase):
    def test_retains_all_sixty_stages_with_exact_original_commands(self):
        root = Path("/fictional-source")
        output = root / "evidence/rc39/new"
        controls = {role: root / role for role in ("previous", *release.HISTORICAL_CORES)}
        current = list(release.stages(controls, output, release.ENGINES, root / "runtime.zip",
                                      root / release.CATALOGUE_PATH))
        inherited = {"previous": controls["rc37"],
                     **{role: controls[role] for role in previous.HISTORICAL_CORES}}
        old = list(previous.stages(inherited, output, release.ENGINES, root / "runtime.zip",
                                   root / release.CATALOGUE_PATH))
        self.assertEqual(len(old), 60)
        self.assertEqual(len(current), 66)
        self.assertEqual(len({stage.name for stage in current}), 66)
        self.assertEqual(len({stage.artifact for stage in current}), 66)
        by_name = {stage.name: stage for stage in current}
        for before in old:
            with self.subTest(stage=before.name):
                after = by_name[before.name]
                if before.name.startswith("catalogue-comparison-"):
                    self.assertEqual(after.baseline, "previous")
                    values = list(after.command)
                    self.assertEqual(values[values.index("--before-version") + 1], previous.VERSION)
                    self.assertEqual(values[values.index("--after-version") + 1], release.VERSION)
                    self.assertEqual(values[values.index("--before-bundle") + 1],
                                     controls["previous"] / "zugumi.js")
                else:
                    self.assertEqual(after.command, before.command)
                    self.assertEqual(after.baseline, "rc37" if before.baseline == "previous" else before.baseline)
        self.assertEqual(set(by_name) - {stage.name for stage in old}, {
            family + "-" + engine for family, _ in release.NEW_FOCUSED_STAGES for engine in release.ENGINES})

    def test_pins_identify_the_actual_committed_rc38_catalogues(self):
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.38")
        self.assertEqual(release.BASELINE_CORE, "6ab9ef5677f90ace1e32d8ab81b63f8265d28294c6df2b1fee6635df9a2b4411")
        self.assertEqual(release.HISTORICAL_CORES["rc37"], previous.BASELINE_CORE)
        self.assertEqual(len(release.HISTORICAL_CORES), 9)
        root = Path(__file__).resolve().parents[1]
        for engine, checksum in release.CATALOGUE_SHA256.items():
            path = root / release.CATALOGUE_PATH / f"development-{engine}.json"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), checksum)

    def test_earlier_acceptance_cannot_be_relabelled_as_rc39(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = AcceptanceFixture(Path(directory))
            with self.assertRaisesRegex(ValueError, "kind"):
                verifier.verify_acceptance(fixture.evidence, fixture.root, release=release)

    def test_all_advertised_targets_are_in_the_full_request_matrices(self):
        sequence = receipts.feature_conditions("sequence-scaled-clearance")
        er = receipts.feature_conditions("er-horizontal-clearance")
        keywords = receipts.feature_conditions("sequence-keyword-tab-clearance")
        self.assertEqual(len(sequence), 48)
        self.assertEqual(len(er), 24)
        self.assertEqual(len(keywords), 24)
        self.assertTrue(receipts.SEQUENCE_TARGETS <= set(sequence))
        self.assertTrue(receipts.ER_TARGETS <= set(er))
        self.assertTrue(receipts.KEYWORD_TARGETS <= set(keywords))
        self.assertEqual(sequence["self-tight-sumikei-scale-125-A5-auto"][1],
                         dict(paper="A5", paperFit="auto", theme="sumikei", plannedScale=1.25, appearance=None))
        self.assertEqual(er["unbroken-auto-A5-auto-option-23"][1],
                         dict(paper="A5", fit="auto", orientation="auto", plannedScale=.8))

    def test_required_handoff_notes_are_part_of_the_release_contract(self):
        self.assertEqual(release.HANDOFF_DOCUMENTS, {
            "delivery/NEXT-STEPS.md": "docs/next-steps.md",
            "delivery/REMAINING-LIMITS.md": "evidence/rc39/remaining-layout-limits.md",
        })


if __name__ == "__main__":
    unittest.main()
