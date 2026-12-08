"""Reject missing observations and saved ER drawings with substituted meaning."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_er_saved import validate_saved_er_phase
from er_saved_fixture import SVG, er_fixture


def require(condition, message):
    if not condition:
        raise ValueError(message)


class SavedErEvidenceTests(unittest.TestCase):
    def test_complete_known_drawing_preserves_the_separate_caption_floor(self):
        root, row, pair = er_fixture()
        validate_saved_er_phase(root, row, pair, require)
        self.assertEqual(row["textFloors"][0]["fontPt"], 7.5)

    def test_requested_scale_and_fixed_overflow_remain_valid(self):
        root, row, pair = er_fixture()
        root.set("width", "120pt")
        root.set("height", "60pt")
        root.set("font-size", "15px")
        next(element for element in root.iter() if element.get("font-size") == "10px").set("font-size", "12.5px")
        pair["request"]["plannedScale"] = row["request"]["plannedScale"] = .8
        validate_saved_er_phase(root, row, pair, require)
        root, row, pair = er_fixture()
        root.set("width", "750pt")
        root.set("viewBox", "0 0 1000 100")
        pair["request"]["fit"] = row["request"]["fit"] = "fixed"
        row["fits"] = False
        validate_saved_er_phase(root, row, pair, require)
        row["fits"] = True
        with self.assertRaisesRegex(ValueError, "paper fit"):
            validate_saved_er_phase(root, row, pair, require)

    def test_legacy_role_inventory_is_optional_but_saved_and_observed_fonts_are_not(self):
        root, row, pair = er_fixture()
        del row["textFloors"], row["reopenedTextFloors"]
        validate_saved_er_phase(root, row, pair, require, require_text_floors=False)
        with self.assertRaisesRegex(ValueError, "type measurements"):
            validate_saved_er_phase(root, row, pair, require)
        del row["visibility"]["labels"][0]["fonts"]
        with self.assertRaisesRegex(ValueError, "caption font"):
            validate_saved_er_phase(root, row, pair, require, require_text_floors=False)

    def test_phase_identity_cannot_be_replaced(self):
        for mutation in ("source-file", "source-hash", "paper", "scale"):
            with self.subTest(mutation=mutation):
                root, row, pair = er_fixture()
                if mutation == "source-file": row["sourceFile"] = "fixtures/other.mmd"
                elif mutation == "source-hash": row["sourceSHA256"] = "0" * 64
                elif mutation == "paper": row["request"]["paper"] = "A4"
                else: row["request"]["plannedScale"] = .5
                with self.assertRaisesRegex(ValueError, "phase identity"):
                    validate_saved_er_phase(root, row, pair, require)

    def test_measurement_inventories_and_bounds_cannot_be_omitted(self):
        for mutation in ("fonts", "partial-fonts", "identifiers", "captions", "reopened-captions", "markers",
                         "marker-side", "caption-owner", "table-box", "cell-box", "record-box", "cell-paint", "negative-count"):
            with self.subTest(mutation=mutation):
                root, row, pair = er_fixture()
                if mutation == "fonts": del row["textFloors"], row["reopenedTextFloors"]
                elif mutation == "partial-fonts": row["textFloors"] = row["reopenedTextFloors"] = row["textFloors"][:1]
                elif mutation == "identifiers": row["identifierBounds"] = []
                elif mutation == "captions": row["captions"] = None
                elif mutation == "reopened-captions": row["reopenedTables"]["captions"] = None
                elif mutation == "markers": row["visibility"]["markers"] = []
                elif mutation == "marker-side": row["visibility"]["markers"][0]["side"] = "end"
                elif mutation == "caption-owner": row["visibility"]["labels"][0]["edgeId"] = "other-edge"
                elif mutation == "table-box": del row["tables"][0]["box"]
                elif mutation == "cell-box": row["tables"][0]["rows"][0]["cells"][0]["box"]["width"] = float("nan")
                elif mutation == "record-box": row["tables"][0]["rows"][0]["box"]["height"] = 0
                elif mutation == "cell-paint": row["tables"][0]["rows"][0]["cells"][0]["paint"] = []
                else: row["native"]["outsideLabels"] = -1
                with self.assertRaises(ValueError): validate_saved_er_phase(root, row, pair, require)

    def test_saved_source_scale_and_marker_changes_are_rejected(self):
        for mutation in ("viewport", "viewport-origin", "font", "inner-scale", "title", "record", "caption", "marker", "opacity", "field-lines"):
            with self.subTest(mutation=mutation):
                root, row, pair = er_fixture()
                texts = [element for element in root.iter() if element.tag == SVG + "text"]
                if mutation == "viewport": root.set("viewBox", "0 0 400 200")
                elif mutation == "viewport-origin": root.set("viewBox", "1000000 1000000 200 100")
                elif mutation == "font": root.set("font-size", "6px")
                elif mutation == "inner-scale": root.find(SVG + "g").set("transform", "scale(.5)")
                elif mutation in ("title", "record", "caption"):
                    index = {"title": 1, "record": 3, "caption": 0}[mutation]
                    texts[index][0].text = "CHANGED"
                elif mutation == "marker": root.find(SVG + "defs")[0][0].set("d", "M0,0 L100,100")
                elif mutation == "opacity": root.set("opacity", "0")
                else: row["tables"][0]["rows"][0]["cells"][0]["lines"] = ["str", "ing"]
                with self.assertRaises(ValueError): validate_saved_er_phase(root, row, pair, require)

    def test_source_and_role_floor_are_checked_independently_of_reported_claims(self):
        root, row, pair = er_fixture()
        pair["source"] = pair["source"].replace("string first", "string replaced")
        with self.assertRaisesRegex(ValueError, "source"):
            validate_saved_er_phase(root, row, pair, require)
        root, row, pair = er_fixture()
        next(element for element in root.iter() if element.get("font-size") == "10px").set("font-size", "9px")
        row["textFloors"][0]["fontPt"] = row["reopenedTextFloors"][0]["fontPt"] = 6.75
        row["visibility"]["labels"][0]["fonts"] = [6.75]
        with self.assertRaisesRegex(ValueError, "role-specific"):
            validate_saved_er_phase(root, row, pair, require)

    def test_units_and_coordinate_grammar_are_specific_to_each_svg_attribute(self):
        for mutation in ("font-points", "viewport-points", "transform-points", "opacity-pixels",
                         "root-pixels", "viewport-comma", "transform-comma"):
            with self.subTest(mutation=mutation):
                root, row, pair = er_fixture()
                if mutation == "font-points": root.set("font-size", "12pt")
                elif mutation == "viewport-points": root.set("viewBox", "0pt 0pt 200pt 100pt")
                elif mutation == "transform-points": root.find(SVG + "g").set("transform", "translate(10pt,0pt)")
                elif mutation == "opacity-pixels": root.set("opacity", "1px")
                elif mutation == "root-pixels": root.set("width", "150px")
                elif mutation == "viewport-comma": root.set("viewBox", "0,,0,200,100")
                else: root.find(SVG + "g").set("transform", "translate(10,,0)")
                with self.assertRaises(ValueError): validate_saved_er_phase(root, row, pair, require)


if __name__ == "__main__":
    unittest.main()
