"""Proof summaries keep vertical ER repairs separate from horizontal gutters."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from make_rc38_report import measurement_text, selected_measurements, selected_request


class ProofMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(family="er-identifier-clearance", orientation="auto")
        padding = dict(complete=True, minimumClearancePt=dict(left=.14, right=.2, top=1.99, bottom=2.1),
                       minimumTitleClearancePt=dict(left=20, right=20, top=2.0, bottom=2.0))
        self.row = dict(native=dict(smallestTextPt=9, sourceDirection="TB", selectedDirection="TB"),
                        padding=deepcopy(padding), reopenedPadding=deepcopy(padding))

    def test_report_keeps_small_horizontal_gap_separate_from_repaired_vertical_gap(self):
        minimum, measured = selected_measurements(self.spec, self.row)
        self.assertEqual(minimum, 9)
        self.assertEqual(measured["minimumVerticalClearancePt"], 1.99)
        self.assertEqual(measured["minimumHorizontalClearancePt"], .14)
        caption = measurement_text(dict(measurements=measured))
        self.assertIn("Vertical cell/title clearance 1.990 pt", caption)
        self.assertIn("horizontal clearance 0.140 pt", caption)

    def test_the_exact_theme_host_scale_and_orientation_are_kept(self):
        self.assertEqual(selected_request(self.spec, "A5"), dict(paper="A5", fit="auto", orientation="auto"))
        spec = dict(family="sequence-self-label-variants", theme="benigara", scale=.75)
        self.assertEqual(selected_request(spec, "A4"),
                         dict(paper="A4", paperFit="auto", theme="benigara", plannedScale=.75, appearance=None))

    def test_reopened_measurement_must_agree_with_the_live_gutter(self):
        self.row["reopenedPadding"]["minimumClearancePt"]["top"] += .2
        with self.assertRaisesRegex(ValueError, "Live and saved"):
            selected_measurements(self.spec, self.row)

    def test_incomplete_or_nonphysical_measurements_do_not_enter_proof(self):
        for value in (None, True, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                row = deepcopy(self.row)
                row["reopenedPadding"]["minimumClearancePt"]["left"] = value
                selected_measurements(self.spec, row)


if __name__ == "__main__":
    unittest.main()
