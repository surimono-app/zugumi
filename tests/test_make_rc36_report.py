"""The current proof reader requires saved, source-bound layout measurements."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from make_rc36_report import selected_measurements, selected_request


class SelectedProofMeasurementsTests(unittest.TestCase):
    def test_sequence_proofs_use_default_margins_without_presentation_overrides(self):
        spec = dict(family="sequence-page-height")
        self.assertEqual(selected_request(spec, "A5"), dict(paper="A5", paperFit="auto",
            theme="sumikei", plannedScale=1, appearance=None, marginMm=15, minFontSizePt=8))

    def test_er_proof_keeps_the_fixture_direction_policy(self):
        spec = dict(family="er-unbroken-padding", orientation="preserve")
        self.assertEqual(selected_request(spec, "A5"),
                         dict(paper="A5", fit="auto", orientation="preserve"))

    def test_er_report_reads_reopened_clearance_not_live_only_measurement(self):
        row = dict(native=dict(smallestTextPt=9, sourceDirection="TB", selectedDirection="TB"),
            paddedTableCount=3, padding=dict(complete=True, minimumClearancePt=dict(left=99)),
            reopenedPadding=dict(complete=True, minimumClearancePt=dict(left=2.1, right=2.2)))
        minimum, measured = selected_measurements(dict(family="er-unbroken-padding"), row)
        self.assertEqual(minimum, 9)
        self.assertEqual(measured["minimumCellClearancePt"], dict(left=2.1, right=2.2))
        self.assertEqual(measured["selectedDirection"], "TB")

    def test_er_live_success_cannot_replace_a_missing_saved_audit(self):
        row = dict(native=dict(smallestTextPt=9), padding=dict(complete=True))
        with self.assertRaisesRegex(ValueError, "Saved ER padding audit"):
            selected_measurements(dict(family="er-unbroken-padding"), row)

    def test_sequence_live_success_cannot_replace_incomplete_saved_text(self):
        row = dict(native=dict(readability=dict(complete=True)), savedAudit=dict(complete=False))
        with self.assertRaisesRegex(ValueError, "Saved sequence audit"):
            selected_measurements(dict(family="sequence-page-height"), row)

    def test_nonphysical_type_size_cannot_enter_a_proof(self):
        for value in (0, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                selected_measurements(dict(family="er-unbroken-padding"),
                    dict(native=dict(smallestTextPt=value), reopenedPadding=dict(complete=True)))


if __name__ == "__main__":
    unittest.main()
