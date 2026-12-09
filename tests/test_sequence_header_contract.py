"""Reject stale or unrelated geometry in saved joint keyword/header repairs."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence_header_contract import (SVG, header_measurements, validate_joint_header_pair,
                                      validate_joint_header_controls, validate_initial_owned_keyword_contact)
from sequence_keyword_geometry import signature


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawing():
    return ET.fromstring('''<svg xmlns="http://www.w3.org/2000/svg" width="300pt" height="375pt"
      viewBox="0 0 400 500" font-size="16px" fill="black" stroke="none">
      <g data-et="control-structure" data-id="i7">
        <line class="loopLine" x1="10" y1="100" x2="300" y2="100"/>
        <line class="loopLine" x1="10" y1="300" x2="300" y2="300"/>
        <line class="loopLine" x1="10" y1="100" x2="10" y2="300"/>
        <line class="loopLine" x1="300" y1="100" x2="300" y2="300"/>
        <polygon class="labelBox" points="10 100 60 100 60 113 51.6 120 10 120"/>
        <text class="labelText" x="35" y="113">critical</text>
        <rect x="79" y="104" width="62" height="26" data-zg-sequence-caption-background="paper" fill="white"/>
        <text class="loopText" x="110" y="125">[ready</text>
        <text class="loopText" x="110" y="149"> now]</text>
        <text class="sectionTitle" x="110" y="220">[retry]</text>
      </g>
      <g data-et="control-structure" data-id="i8">
        <line class="loopLine" x1="0" y1="40" x2="310" y2="40"/>
        <line class="loopLine" x1="0" y1="320" x2="310" y2="320"/>
        <line class="loopLine" x1="0" y1="40" x2="0" y2="320"/>
        <line class="loopLine" x1="310" y1="40" x2="310" y2="320"/>
        <polygon class="labelBox" points="0 40 50 40 50 53 41.6 60 0 60"/>
        <text class="labelText" x="25" y="53">opt</text>
        <text class="loopText" x="110" y="65">[ready now]</text>
      </g>
      <line data-et="message" data-id="i4" x1="40" x2="250" y1="200" y2="200"/>
    </svg>''')


def measured(root):
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    records = []
    for index, element in enumerate(nodes):
        if element.get("class") not in ("loopText", "sectionTitle") and "data-zg-sequence-caption-background" not in element.attrib:
            continue
        lineage, parent, owner = [], parents[element], None
        while parent is not root:
            lineage.append([parent.tag.removeprefix(SVG), dict(parent.attrib)])
            if owner is None and parent.get("data-et") == "control-structure":
                owner = parent.get("data-id")
            parent = parents[parent]
        x, y = float(element.get("x")), float(element.get("y"))
        box = ([x, y, float(element.get("width")), float(element.get("height"))] if element.tag == SVG + "rect"
               else [x-30, y-20, 60, 24])
        records.append(dict(index=index, owner=owner, signature=signature(element), ancestors=lineage,
                            glyphBounds=box, inkBounds=dict(left=box[0], top=box[1], right=box[0]+box[2], bottom=box[1]+box[3]),
                            paint="fixed source glyph and patch appearance"))
    return dict(rootAttributes=dict(root.attrib), members=records)


def moved():
    root = drawing()
    frame = root.find(SVG + "g")
    for element in frame:
        if element.get("class") == "loopText" or "data-zg-sequence-caption-background" in element.attrib:
            element.set("y", str(float(element.get("y")) + 35))
        elif element.get("class") == "labelBox":
            element.set("points", "10 100 80 100 80 126 71.6 133 10 133")
        elif element.get("class") == "labelText":
            element.set("x", "40")
            element.set("y", "119")
    return root


def keyword_measurement(root):
    frames = []
    for frame in root.findall(SVG + "g"):
        word = next(e for e in frame if e.get("class") == "labelText")
        tab = next(e for e in frame if e.get("class") == "labelBox")
        lineage = [["g", dict(frame.attrib)]]
        frames.append(dict(id=frame.get("data-id"), keyword=signature(word), polygon=signature(tab),
            keywordAncestors=lineage, polygonAncestors=lineage,
            glyphBounds=[80, 104, 20, 24] if frame.get("data-id") == "i7" else [20, 42, 20, 16],
            nativeToPt=.75, fontSizePx=16, textHalfStrokePx=0, tabHalfStrokePx=0))
    return dict(rootAttributes=dict(root.attrib), frames=frames)


class SavedJointHeaderTests(unittest.TestCase):
    def validate(self, after=None, before=None, before_measurement=None, after_measurement=None):
        before = drawing() if before is None else before
        after = moved() if after is None else after
        return validate_joint_header_pair(before, after,
            measured(before) if before_measurement is None else before_measurement,
            measured(after) if after_measurement is None else after_measurement, require)

    def test_complete_rows_and_paper_patch_translate_with_one_source_owner(self):
        self.assertEqual(self.validate(), {"i7": 35})

    def test_initial_contact_requires_the_first_condition_and_its_own_saved_keyword(self):
        root = drawing()
        self.assertTrue(validate_initial_owned_keyword_contact(root, measured(root), keyword_measurement(root), "i7", require))
        with self.assertRaisesRegex(ValueError, "different source"):
            validate_initial_owned_keyword_contact(root, measured(root), keyword_measurement(root), "i8", require)
        stale = keyword_measurement(root)
        stale["frames"][0]["keyword"][0][1]["x"] = "36"
        with self.assertRaisesRegex(ValueError, "coordinates or paint"):
            validate_initial_owned_keyword_contact(root, measured(root), stale, "i7", require)
        later = next(e for e in root.iter() if e.get("class") == "sectionTitle")
        later.set("y", "125")
        with self.assertRaisesRegex(ValueError, "different source"):
            validate_initial_owned_keyword_contact(root, measured(root), keyword_measurement(root), "i7", require)

    def test_retained_side_clearance_includes_the_saved_border_stroke(self):
        before, after = drawing(), moved()
        for root in (before, after):
            group = root.find(SVG + "g")
            for e in group:
                if e.get("class") == "loopLine":
                    e.set("stroke", "black"); e.set("stroke-width", "4px")
                elif e.get("class") == "loopText":
                    e.set("x", "44")
                elif "data-zg-sequence-caption-background" in e.attrib:
                    e.set("x", "13.9")
        with self.assertRaisesRegex(ValueError, "retained header interval"):
            self.validate(after, before)

    def test_repeated_text_does_not_authorize_a_different_owners_rows(self):
        root = moved()
        first, second = root.findall(SVG + "g")
        second.set("data-id", "i7")
        with self.assertRaisesRegex(ValueError, "source owner"):
            self.validate(root)
        root = moved()
        first, second = root.findall(SVG + "g")
        first.set("data-id", "i8")
        with self.assertRaisesRegex(ValueError, "source owner"):
            self.validate(root)

    def test_every_row_and_patch_must_share_the_exact_positive_translation(self):
        for mutation in ("first-row", "second-row", "patch", "upward", "unchanged"):
            with self.subTest(mutation=mutation):
                root = drawing() if mutation == "unchanged" else moved()
                group = root.find(SVG + "g")
                members = [e for e in group if e.get("class") == "loopText" or "data-zg-sequence-caption-background" in e.attrib]
                if mutation in ("first-row", "second-row", "patch"):
                    target = members[{"patch": 0, "first-row": 1, "second-row": 2}[mutation]]
                    target.set("y", str(float(target.get("y")) + 1))
                elif mutation == "upward":
                    for element in members: element.set("y", str(float(element.get("y")) - 40))
                with self.assertRaises(ValueError): self.validate(root)

    def test_remeasurement_cannot_authorize_changed_x_text_font_patch_or_other_ink(self):
        for mutation in ("x", "text", "font", "patch-width", "patch-fill", "message-time", "border", "root-size", "section-row"):
            with self.subTest(mutation=mutation):
                root = moved()
                row = next(e for e in root.iter() if e.get("class") == "loopText")
                patch = next(e for e in root.iter() if "data-zg-sequence-caption-background" in e.attrib)
                if mutation == "x": row.set("x", "111")
                elif mutation == "text": row.text = "[changed"
                elif mutation == "font": row.set("font-size", "15px")
                elif mutation == "patch-width": patch.set("width", "63")
                elif mutation == "patch-fill": patch.set("fill", "black")
                elif mutation == "message-time": next(e for e in root.iter() if e.get("data-et") == "message").set("y1", "181")
                elif mutation == "border": next(e for e in root.iter() if e.get("class") == "loopLine").set("x2", "301")
                elif mutation == "root-size": root.set("width", "299pt")
                else: next(e for e in root.iter() if e.get("class") == "sectionTitle").set("y", "221")
                with self.assertRaises(ValueError): self.validate(root)

    def test_stale_glyph_snapshots_cannot_authorize_saved_coordinate_or_owner_mutations(self):
        for mutation in ("y", "x", "text", "font", "owner", "patch", "root", "transform"):
            with self.subTest(mutation=mutation):
                root = moved()
                snapshot = measured(root)
                row = next(e for e in root.iter() if e.get("class") == "loopText")
                if mutation in ("x", "y"): row.set(mutation, str(float(row.get(mutation)) + 1))
                elif mutation == "text": row.text = "changed"
                elif mutation == "font": row.set("font-size", "1px")
                elif mutation == "owner": root.find(SVG + "g").set("data-id", "i999")
                elif mutation == "patch": next(e for e in root.iter() if e.tag == SVG + "rect").set("height", "27")
                elif mutation == "root": root.set("viewBox", "0 0 500 500")
                else: row.set("transform", "translate(0 1)")
                with self.assertRaises(ValueError): self.validate(root, after_measurement=snapshot)

    def test_stale_or_nonfinite_measured_bounds_and_paint_are_rejected(self):
        for mutation in ("stale-y", "x", "width", "ink", "paint", "nan", "infinity", "missing", "extra", "index", "owner"):
            with self.subTest(mutation=mutation):
                snapshot = measured(moved())
                row = snapshot["members"][1]
                if mutation == "stale-y": row["glyphBounds"][1] -= 35
                elif mutation == "x": row["glyphBounds"][0] += 1
                elif mutation == "width": row["glyphBounds"][2] += 1
                elif mutation == "ink": row["inkBounds"]["bottom"] += 1
                elif mutation == "paint": row["paint"] = "changed"
                elif mutation == "nan": row["glyphBounds"][1] = float("nan")
                elif mutation == "infinity": row["inkBounds"]["top"] = float("inf")
                elif mutation == "missing": snapshot["members"].pop()
                elif mutation == "extra": snapshot["members"].append(deepcopy(row))
                elif mutation == "index": row["index"] += 1
                else: row["owner"] = "i999"
                with self.assertRaises(ValueError): self.validate(after_measurement=snapshot)

    def test_added_removed_or_unsupported_caption_members_are_rejected(self):
        for mutation in ("added", "removed", "child", "patch-type", "transform"):
            with self.subTest(mutation=mutation):
                before, after = drawing(), moved()
                frame = after.find(SVG + "g")
                row = next(e for e in frame if e.get("class") == "loopText")
                if mutation == "added": frame.append(deepcopy(row))
                elif mutation == "removed": frame.remove(row)
                elif mutation == "child": ET.SubElement(next(e for e in before.iter() if e.get("class") == "loopText"), SVG + "tspan").text = "extra"
                elif mutation == "patch-type": next(e for e in before.iter() if e.tag == SVG + "rect").set("data-zg-sequence-caption-background", "unknown")
                else: next(e for e in before.iter() if e.get("class") == "loopText").set("transform", "translate(0 1)")
                with self.assertRaises(ValueError): self.validate(after, before)

    def test_missing_joint_fault_inventory_cannot_be_counted_as_a_pass(self):
        for value in (None, {}, [], {"nested-triple-control:available": {"passed": True}}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "control matrix"):
                    validate_joint_header_controls({"jointDirectControls": value}, {}, require, lambda *_: None)

    def test_fresh_measurements_cannot_authorize_crossing_the_retained_event_band(self):
        for delta in (50, 150):
            with self.subTest(delta=delta):
                root = moved()
                frame = root.find(SVG + "g")
                for element in frame:
                    if element.get("class") == "loopText" or "data-zg-sequence-caption-background" in element.attrib:
                        element.set("y", str(float(element.get("y")) + delta))
                with self.assertRaisesRegex(ValueError, "retained header interval"):
                    self.validate(root)

    def test_only_the_first_condition_can_move_even_if_later_rows_use_the_same_class(self):
        before, after = drawing(), moved()
        for root in (before, after):
            section = next(element for element in root.iter() if element.get("class") == "sectionTitle")
            section.set("class", "loopText")
        self.validate(after, before)
        section = [element for element in after.iter() if element.get("class") == "loopText"][2]
        section.set("y", str(float(section.get("y")) + 35))
        with self.assertRaises(ValueError):
            self.validate(after, before)

    def test_existing_time_compaction_is_measured_without_allowing_unknown_transforms(self):
        before, after = drawing(), moved()
        for root in (before, after):
            root.set("data-zg-sequence-height", "empty-bands")
            event = next(element for element in root.iter() if element.get("data-et") == "message")
            event.set("y1", "225")
            event.set("y2", "225")
            event.set("transform", "translate(0,-25)")
        self.validate(after, before)
        for transform in ("translate(0,-45)", "translate(1,-25)", "translate(0,1)", "scale(.5)"):
            with self.subTest(transform=transform):
                old, new = deepcopy(before), deepcopy(after)
                for root in (old, new):
                    next(element for element in root.iter() if element.get("data-et") == "message").set("transform", transform)
                with self.assertRaises(ValueError):
                    self.validate(new, old)


if __name__ == "__main__":
    unittest.main()
