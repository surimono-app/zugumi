"""Reject incomplete or contradictory focused evidence before acceptance.

These small fictional observations exercise receipt validation. Actual browser
behavior is measured by the focused producers; no fixture here claims a layout
improvement.
"""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_receipt_common import bind_pairs, file_reader, saved_dimensions, source_input_hashes
from rc40_sequence_receipts import same_row_ancestor_paint, tab_surroundings

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="120pt" viewBox="0 0 100 120"><text>Complete source text</text></svg>'


def require(condition, message):
    if not condition:
        raise ValueError(message)


class SavedFocusedEvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="rc40-receipt-unit-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.row = dict(sourcePreserved=True, fits=True, widthPt=100, heightPt=120,
                        dimensions=dict(widthPt=100, heightPt=120))

    def write(self, name, raw=SVG):
        path = self.directory / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(raw)
        return name, sha256(raw.encode()).hexdigest()

    def test_saved_physical_size_is_positive_and_bound_to_both_summaries(self):
        root = ET.fromstring(SVG)
        saved_dimensions(root, self.row, require)
        mutations = [
            lambda element, row: element.set("width", "0pt"),
            lambda element, row: element.set("height", "-1pt"),
            lambda element, row: element.set("width", "nanpt"),
            lambda element, row: element.set("width", "100px"),
            lambda element, row: element.set("viewBox", "0 0 0 120"),
            lambda element, row: element.set("viewBox", "0 0 inf 120"),
            lambda element, row: element.set("transform", "scale(0)"),
            lambda element, row: element.set("style", "transform:scale(0)"),
            lambda element, row: row.update(widthPt=101),
            lambda element, row: row["dimensions"].update(heightPt=121),
            lambda element, row: row.update(dimensions={}),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                root, row = ET.fromstring(SVG), deepcopy(self.row)
                mutate(root, row)
                with self.assertRaises(ValueError):
                    saved_dimensions(root, row, require)

    def test_browser_subpixel_rounding_does_not_relax_declared_dimensions(self):
        row = deepcopy(self.row)
        row["widthPt"] -= .0117
        saved_dimensions(ET.fromstring(SVG), row, require)
        row["dimensions"]["widthPt"] -= .0117
        with self.assertRaisesRegex(ValueError, "declared summary"):
            saved_dimensions(ET.fromstring(SVG), row, require)

    def test_file_reader_rejects_traversal_alias_duplicates_and_wrong_bytes(self):
        name, checksum = self.write("saved.svg")
        read = file_reader(self.directory, require)
        self.assertEqual(read(name, checksum).tag, "{http://www.w3.org/2000/svg}svg")
        with self.assertRaisesRegex(ValueError, "reuse"):
            read(name, checksum)
        with self.assertRaises(ValueError):
            file_reader(self.directory, require)("../saved.svg", checksum)
        alias = self.directory / "alias.svg"
        alias.symlink_to(self.directory / name)
        with self.assertRaisesRegex(ValueError, "regular file"):
            file_reader(self.directory, require)(alias.name, checksum)
        (self.directory / name).write_text("changed")
        with self.assertRaisesRegex(ValueError, "differs"):
            file_reader(self.directory, require)(name, checksum)

    def fixture(self):
        source, source_file = "sequenceDiagram\nA->>B: exact\n", "fixtures/fictional.mmd"
        identity = sha256(source.encode()).hexdigest()
        request = dict(paper="A5", plannedScale=.75)
        expected = {"required": (source_file, request)}
        pair = dict(source=source, sourceFile=source_file, sourceSHA256=identity, request=request)
        for phase in ("before", "after"):
            filename, checksum = self.write(phase + ".svg")
            pair[phase] = deepcopy(self.row) | dict(svgFile=filename, svgSHA256=checksum)
        return dict(cases={"required": pair}), expected, {source_file: identity}

    def test_complete_named_request_can_be_bound_to_distinct_saved_files(self):
        data, expected, identities = self.fixture()
        cases, roots = bind_pairs(data, expected, identities, require, file_reader(self.directory, require))
        self.assertEqual(set(cases), set(expected))
        self.assertEqual(set(roots["required"]), {"before", "after"})

    def test_missing_case_changed_request_or_recomputed_altered_source_is_rejected(self):
        for mutation in ("missing", "request", "source", "fit"):
            with self.subTest(mutation=mutation):
                data, expected, identities = self.fixture()
                pair = data["cases"]["required"]
                # Freeze the independent expectation before changing a request.
                expected = deepcopy(expected)
                if mutation == "missing":
                    data["cases"].clear()
                elif mutation == "request":
                    pair["request"]["plannedScale"] = True
                elif mutation == "source":
                    pair["source"] += "B->>A: extra\n"
                    pair["sourceSHA256"] = sha256(pair["source"].encode()).hexdigest()
                else:
                    pair["after"]["fits"] = False
                with self.assertRaises(ValueError):
                    bind_pairs(data, expected, identities, require, file_reader(self.directory, require))

    def test_canonical_checksum_cannot_hide_a_different_saved_drawing(self):
        data, expected, identities = self.fixture()
        data["cases"]["required"]["after"]["canonicalSHA256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Canonical"):
            bind_pairs(data, expected, identities, require, file_reader(self.directory, require))

    def test_source_inputs_require_the_exact_frozen_inventory(self):
        identities = {"producer.py": "a" * 64, "measurement.py": "b" * 64}
        source_input_hashes({"inputSHA256": identities}, identities, set(identities), require)
        for hashes in (None, {}, {"producer.py": identities["producer.py"]}, identities | {"unknown": "c" * 64},
                       identities | {"measurement.py": "c" * 64}):
            with self.subTest(hashes=hashes):
                data = {} if hashes is None else {"inputSHA256": hashes}
                with self.assertRaises(ValueError):
                    source_input_hashes(data, identities, set(identities), require)


class KeywordSavedContentTests(unittest.TestCase):
    def pair(self):
        original = '''<svg xmlns="http://www.w3.org/2000/svg" id="first">
          <g data-et="control-structure" data-id="i4"><polygon class="labelBox" points="0 0 50 0 50 20 0 20"/>
          <text class="labelText" x="25" y="13" fill="#000">loop</text></g>
          <line data-et="message" data-id="i2" x1="20" x2="80" y1="60" y2="60" marker-end="url(#arrow)"/>
          <defs><marker id="arrow"><path d="M 0 0 L 1 1"/></marker></defs>
        </svg>'''
        return ET.fromstring(original), ET.fromstring(original)

    def test_allows_only_tab_outline_and_keyword_coordinates(self):
        old, new = self.pair()
        new.set("id", "other-generated-id")
        polygon = next(element for element in new.iter() if element.tag.endswith("}polygon"))
        polygon.set("points", "0 0 50 0 50 33 0 33")
        word = next(element for element in new.iter() if element.tag.endswith("}text"))
        word.set("x", "21")
        word.set("y", "19")
        self.assertEqual(tab_surroundings(old), tab_surroundings(new))

    def test_catches_other_events_text_paint_and_marker_changes(self):
        for mutation in ("event", "text", "paint", "marker", "root"):
            with self.subTest(mutation=mutation):
                old, new = self.pair()
                elements = list(new.iter())
                if mutation == "event":
                    next(e for e in elements if e.get("data-et") == "message").set("y1", "61")
                elif mutation == "text":
                    next(e for e in elements if e.tag.endswith("}text")).text = "opt"
                elif mutation == "paint":
                    next(e for e in elements if e.tag.endswith("}text")).set("fill", "none")
                elif mutation == "marker":
                    next(e for e in elements if e.tag.endswith("}path")).set("d", "M 0 0 L 0 0")
                else:
                    new.set("opacity", "0")
                self.assertNotEqual(tab_surroundings(old), tab_surroundings(new))


class SameRowPaintTests(unittest.TestCase):
    def test_keeps_root_ancestor_and_participant_group_appearance(self):
        raw = '<svg xmlns="http://www.w3.org/2000/svg"><g><g data-et="participant" data-id="P0" data-type="participant"/></g></svg>'
        for target in (0, 1, 2):
            with self.subTest(target=target):
                before, after = ET.fromstring(raw), ET.fromstring(raw)
                list(after.iter())[target].set("opacity", "0")
                self.assertNotEqual(same_row_ancestor_paint(before), same_row_ancestor_paint(after))

    def test_allows_only_known_root_geometry_and_repair_markers(self):
        raw = '<svg xmlns="http://www.w3.org/2000/svg" id="old" height="100pt"><g data-et="participant" data-id="P0"/></svg>'
        before, after = ET.fromstring(raw), ET.fromstring(raw)
        after.set("id", "new")
        after.set("height", "120pt")
        after.set("data-zg-sequence-same-row-headings", "wrapped")
        self.assertEqual(same_row_ancestor_paint(before), same_row_ancestor_paint(after))


if __name__ == "__main__":
    unittest.main()
