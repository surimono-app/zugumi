"""A width-limit explanation must not claim impossibility from incomplete data."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_er_authored_width_limits import identifier_lower_bound, simple_lr_chain

SOURCE = """erDiagram
direction LR
A ||--o{ B : places
A {
 string purchaseidentifier PK
}
B {
 string trackingidentifier PK
}
"""


def measurements():
    return {
        "native": {"sourceDirection": "LR", "selectedDirection": "LR"},
        "tables": [
            {"name": name, "box": {"x": x, "width": 200},
             "rows": [{"cells": [{"kind": "attribute-name", "text": identifier}]}]}
            for name, x, identifier in (("A", 0, "purchaseidentifier"), ("B", 250, "trackingidentifier"))
        ],
        "identifierBounds": [
            {"text": name, "lines": [name], "widthPt": width, "fontPt": 10}
            for name, width in (("purchaseidentifier", 150), ("trackingidentifier", 125))
        ],
    }


class AuthoredWidthLimitTests(unittest.TestCase):
    def test_normalizes_unbroken_words_to_the_requested_floor(self):
        result = identifier_lower_bound(SOURCE, measurements(), 8, 200)
        self.assertEqual(result["status"], "exceeds-page")
        self.assertAlmostEqual(result["minimumIdentifierWidthPt"], 220)
        self.assertEqual([part["table"] for part in result["parts"]], ["A", "B"])

    def test_sufficient_word_budget_is_not_a_claim_of_layout_feasibility(self):
        result = identifier_lower_bound(SOURCE, measurements(), 8, 230)
        self.assertEqual(result["status"], "not-proven")
        self.assertAlmostEqual(result["minimumIdentifierWidthPt"], 220)

    def test_refuses_branches_cycles_and_unsupported_source(self):
        variants = [
            SOURCE + "A ||--o{ C : sends\nC {\n string thirdIdentifier\n}\n",
            SOURCE + "B ||--o{ A : back\n",
            SOURCE.replace("direction LR", "direction TB"),
            SOURCE.replace("A {", 'A["Alias"] {'),
            SOURCE.replace("purchaseidentifier PK", 'purchaseidentifier PK "line<br/>break"'),
            SOURCE + "B {\n string differentIdentifier\n}\n",
        ]
        for source in variants:
            with self.subTest(source=source):
                self.assertIsNone(simple_lr_chain(source))
                self.assertEqual(identifier_lower_bound(source, measurements(), 8, 100)["status"], "not-proven")

    def test_refuses_missing_duplicate_wrapped_or_nonfinite_measurements(self):
        def edit_native(row):
            row["native"]["selectedDirection"] = "TB"
        mutations = [
            lambda row: row["tables"].pop(),
            lambda row: row["tables"].append(deepcopy(row["tables"][0])),
            lambda row: row["tables"][1]["box"].update(x=10),
            lambda row: row["tables"][1]["box"].update(x=float("nan")),
            lambda row: row["identifierBounds"][0].update(lines=["purchase", "Identifier"]),
            lambda row: row["identifierBounds"][0].update(widthPt=float("inf")),
            lambda row: row["identifierBounds"][0].update(fontPt=0),
            lambda row: row["identifierBounds"].append(deepcopy(row["identifierBounds"][0])),
            edit_native,
        ]
        for mutate in mutations:
            row = measurements()
            mutate(row)
            self.assertEqual(identifier_lower_bound(SOURCE, row, 8, 100)["status"], "not-proven")

    def test_refuses_invalid_requested_budgets(self):
        for floor, width in ((0, 200), (True, 200), (8, -1), (8, float("nan")), (float("inf"), 200)):
            with self.subTest(floor=floor, width=width):
                self.assertEqual(identifier_lower_bound(SOURCE, measurements(), floor, width)["status"], "not-proven")

    def test_omits_camel_case_words_instead_of_overstating_the_bound(self):
        source = SOURCE.replace("trackingidentifier", "trackingIdentifier")
        row = measurements()
        row["tables"][1]["rows"][0]["cells"][0]["text"] = "trackingIdentifier"
        row["identifierBounds"][1].update(text="trackingIdentifier", lines=["tracking", "Identifier"])
        result = identifier_lower_bound(source, row, 8, 200)
        self.assertEqual(result["status"], "not-proven")
        self.assertAlmostEqual(result["minimumIdentifierWidthPt"], 120)


if __name__ == "__main__":
    unittest.main()
