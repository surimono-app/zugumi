"""RC37 proof claims must use reopened drawings at their accepted dimensions."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from make_rc37_report import selected_measurements, selected_request
from make_rc36_report import validate_paper_fit


class SelectedProofMeasurementsTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(family="er-single-table-width", orientation="preserve")
        self.row = dict(minTextPt=9, commentRowCount=16, paddedTableCount=1,
                        commentRows=[dict(text="Fictional complete comment", rows=["Fictional complete comment"])],
                        reopenedRows=[dict(text="Fictional complete comment", rows=["Fictional complete comment"])],
                        reopenedPadding=dict(complete=True, minimumClearancePt=dict(left=2.1, right=2.2)),
                        native=dict(sourceDirection="TB", selectedDirection="TB"))

    def test_er_proof_preserves_the_original_direction_request(self):
        self.assertEqual(selected_request(self.spec, "A5"), dict(paper="A5", fit="auto", orientation="preserve"))

    def test_proof_uses_the_saved_cell_clearance_and_physical_type(self):
        minimum, measured = selected_measurements(self.spec, self.row)
        self.assertEqual(minimum, 9)
        self.assertEqual(measured["minimumCellClearancePt"], dict(left=2.1, right=2.2))
        self.assertEqual(measured["commentRows"], 16)
        self.assertEqual(measured["sourceDirection"], measured["selectedDirection"])

    def test_live_comments_cannot_replace_different_saved_comments(self):
        self.row["reopenedRows"][0]["text"] = "Different saved content"
        with self.assertRaisesRegex(ValueError, "comments differ"):
            selected_measurements(self.spec, self.row)

    def test_missing_saved_padding_cannot_enter_the_proof(self):
        self.row["reopenedPadding"]["complete"] = False
        with self.assertRaisesRegex(ValueError, "Saved ER padding"):
            selected_measurements(self.spec, self.row)

    def test_nonphysical_text_or_incomplete_comment_count_cannot_pass(self):
        original = deepcopy(self.row)
        for field, values in (("minTextPt", (True, 0, -1, float("nan"), float("inf"))),
                              ("commentRowCount", (True, -1, 1.5, None))):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.row = {**deepcopy(original), field: value}
                    selected_measurements(self.spec, self.row)

    def test_a_wider_single_table_still_must_fit_the_actual_a5_body(self):
        row = dict(widthPt=334.5, heightPt=275, fits=True, diagnostics=[])
        with self.assertRaisesRegex(ValueError, "physical dimensions"):
            validate_paper_fit(row, "A5")
        row["widthPt"] = 314
        validate_paper_fit(row, "A5")


if __name__ == "__main__":
    unittest.main()
