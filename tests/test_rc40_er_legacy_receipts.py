"""Keep retained ER files bound to their observations at the RC40 boundary.

The small fictional matrix exercises actual SVG parsing and independent saved
text/scale checks. It establishes no product layout or browser result.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rc40_er_legacy_receipts as receipts
from er_saved_fixture import SVG, er_fixture
from reproduce_rc34 import Stage


class RetainedErSavedTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="rc40-retained-er-unit-")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)

    def fixture(self, family):
        self.stage = Stage(family + "-chromium", (), family + "/receipt.json", "previous")
        self.path = self.output / self.stage.artifact
        self.path.parent.mkdir(exist_ok=True)
        root, row, pair = er_fixture()
        del row["textFloors"], row["reopenedTextFloors"]
        self.identities = {"dist/index.js": "a" * 64, pair["sourceFile"]: pair["sourceSHA256"]}
        self.expected = {"fictional-A5-auto": (pair["sourceFile"], deepcopy(pair["request"]))}
        self.pair = deepcopy(pair)
        for phase in ("before", "after"):
            observed = deepcopy(row)
            raw = ET.tostring(root)
            observed.update(svgFile=phase + ".svg", svgSHA256=sha256(raw).hexdigest())
            (self.path.parent / observed["svgFile"]).write_bytes(raw)
            self.pair[phase] = observed
        self.data = dict(moduleSHA256=self.identities["dist/index.js"], conditions=1,
                         cases={"fictional-A5-auto": self.pair})

    def validate(self):
        self.path.write_text(json.dumps(self.data))
        # Only the matrix is fictional. Source binding, file hashing, viewport,
        # text, paint, font and relationship checks use production validators.
        with patch.object(receipts, "feature_conditions", return_value=self.expected):
            receipts.validate_retained_er_stage(self.stage, self.output, self.identities)

    def mutate_saved(self, phase, change):
        row = self.pair[phase]
        path = self.path.parent / row["svgFile"]
        root = ET.fromstring(path.read_bytes())
        change(root)
        raw = ET.tostring(root)
        path.write_bytes(raw)
        row["svgSHA256"] = sha256(raw).hexdigest()

    def test_all_retained_families_bind_complete_older_role_measurements(self):
        for family in sorted(receipts.FAMILIES):
            with self.subTest(family=family):
                self.fixture(family)
                self.validate()

    def test_rehashed_viewport_and_display_title_changes_cannot_keep_a_pass(self):
        for family in sorted(receipts.FAMILIES):
            for phase in ("before", "after"):
                for mutation in ("viewport", "title"):
                    with self.subTest(family=family, phase=phase, mutation=mutation):
                        self.fixture(family)
                        if mutation == "viewport":
                            change = lambda root: root.set("viewBox", "0 0 20000 10000")
                            message = "physical scale"
                        else:
                            def change(root):
                                next(element for element in root.iter(SVG + "tspan")
                                     if element.text == "A").text = "DELETED_RECORD_TITLE"
                            message = "field text"
                        self.mutate_saved(phase, change)
                        with self.assertRaisesRegex(ValueError, message):
                            self.validate()

    def test_phase_identity_and_observed_type_are_mandatory_without_role_inventory(self):
        for phase in ("before", "after"):
            for mutation, message in (("source", "phase identity"), ("request", "phase identity"),
                                      ("caption-font", "caption font"), ("field-font", "field font")):
                with self.subTest(phase=phase, mutation=mutation):
                    self.fixture("er-unbroken-padding")
                    row = self.pair[phase]
                    if mutation == "source":
                        row["sourceSHA256"] = "0" * 64
                    elif mutation == "request":
                        row["request"]["paper"] = "A4"
                    elif mutation == "caption-font":
                        del row["visibility"]["labels"][0]["fonts"]
                    else:
                        row["tables"][0]["title"]["fontPt"] = 1
                    with self.assertRaisesRegex(ValueError, message):
                        self.validate()

    def test_current_module_and_all_named_conditions_are_required(self):
        for mutation, message in (("module", "module"), ("case", "matrix"), ("partial", "subset")):
            with self.subTest(mutation=mutation):
                self.fixture("er-horizontal-clearance")
                if mutation == "module":
                    self.data["moduleSHA256"] = "b" * 64
                elif mutation == "case":
                    self.data["cases"].clear()
                else:
                    self.data["targetOnly"] = True
                with self.assertRaisesRegex(ValueError, message):
                    self.validate()


if __name__ == "__main__":
    unittest.main()
