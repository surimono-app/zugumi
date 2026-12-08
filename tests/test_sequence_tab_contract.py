"""Reject tab coordinate claims that disagree with saved frame geometry."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence_tab_contract import SVG, validate_saved_keyword_tabs


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frame(parent, identity="i9", left=10, top=100, right=300, bottom=500):
    group = ET.SubElement(parent, SVG + "g", {"data-et": "control-structure", "data-id": identity})
    tab = ET.SubElement(group, SVG + "polygon", {"class": "labelBox",
        "points": f"{left} {top} {left+50} {top} {left+50} {top+23} {left+41.6} {top+30} {left} {top+30}"})
    word = ET.SubElement(group, SVG + "text", {"class": "labelText", "x": str(left+20), "y": str(top+18)})
    word.text = "loop"
    for x1, y1, x2, y2 in ((left, top, right, top), (left, bottom, right, bottom),
                           (left, top, left, bottom), (right, top, right, bottom)):
        ET.SubElement(group, SVG + "line", {"class": "loopLine", "x1": str(x1), "y1": str(y1),
            "x2": str(x2), "y2": str(y2)})
    return group, tab, word


class SavedKeywordGeometryTests(unittest.TestCase):
    def pair(self):
        root = ET.Element(SVG + "svg")
        group, tab, word = frame(root)
        return root, group, tab, word

    def test_known_tab_and_nested_ownership_are_accepted(self):
        root, group, _, _ = self.pair()
        frame(group, "i5", 100, 200, 250, 400)
        self.assertTrue(validate_saved_keyword_tabs(root, require))

    def test_single_keyword_span_can_inherit_or_supply_its_coordinates(self):
        for explicit in (False, True):
            root, _, _, word = self.pair()
            word.text = None
            ET.SubElement(word, SVG + "tspan", {"x": "30", "y": "118"} if explicit else {}).text = "loop"
            self.assertTrue(validate_saved_keyword_tabs(root, require))

    def test_compacted_lower_border_uses_only_its_known_negative_time_shift(self):
        root, group, _, _ = self.pair()
        root.set("data-zg-sequence-height", "empty-bands")
        bottom = group.findall(SVG + "line")[1]
        bottom.set("y1", "600")
        bottom.set("y2", "600")
        bottom.set("transform", "translate(0,-100)")
        self.assertTrue(validate_saved_keyword_tabs(root, require))
        for transform in ("translate(1,-100)", "translate(0,100)", "scale(.9)", "translate(0,nan)"):
            with self.subTest(transform=transform):
                bottom.set("transform", transform)
                with self.assertRaises(ValueError): validate_saved_keyword_tabs(root, require)
        bottom.set("transform", "translate(0,-100)")
        del root.attrib["data-zg-sequence-height"]
        with self.assertRaises(ValueError): validate_saved_keyword_tabs(root, require)

    def test_nonfinite_or_outside_keyword_and_span_coordinates_are_rejected(self):
        for mutation in ("outside-keyword", "nan-x", "inf-y", "coordinate-list", "missing-x", "outside-span",
                         "outside-dx", "outside-dy", "cumulative-offset", "relative-unit", "rotated-span", "unknown-child"):
            with self.subTest(mutation=mutation):
                root, _, _, word = self.pair()
                if mutation == "outside-keyword": word.set("x", "1000000")
                elif mutation == "nan-x": word.set("x", "nan")
                elif mutation == "inf-y": word.set("y", "1e309")
                elif mutation == "coordinate-list": word.set("x", "30 40")
                elif mutation == "missing-x": del word.attrib["x"]
                else:
                    word.text = None
                    child = ET.SubElement(word, SVG + ("textPath" if mutation == "unknown-child" else "tspan"))
                    child.text = "loop"
                    if mutation == "outside-span": child.set("x", "1000000")
                    elif mutation == "outside-dx": child.set("dx", "1000000")
                    elif mutation == "outside-dy": child.set("dy", "1000000")
                    elif mutation == "cumulative-offset": word.set("dx", "15"); child.set("dx", "15")
                    elif mutation == "relative-unit": child.set("dy", "1em")
                    elif mutation == "rotated-span": child.set("rotate", "90")
                with self.assertRaises(ValueError): validate_saved_keyword_tabs(root, require)

    def test_known_notch_is_positive_and_anchored_to_its_own_frame(self):
        points = (
            "0 0 1000000 0 1000000 1000000 0 1000000",
            "10 100 60 100 60 123 9 130 10 130",
            "10 100 10 100 10 123 10 130 10 130",
            "10 100 60 100 60 100 51.6 130 10 130",
            "10 100 60 100 60 123 51.6 130 10 nan",
            "11 100 61 100 61 123 52.6 130 11 130",
            "10 101 60 101 60 124 51.6 131 10 131",
            "10 100 301 100 301 123 292.6 130 10 130",
            "10 100 60 100 60 494 51.6 501 10 501",
        )
        for value in points:
            with self.subTest(points=value):
                root, _, tab, _ = self.pair()
                tab.set("points", value)
                with self.assertRaises(ValueError): validate_saved_keyword_tabs(root, require)

    def test_unknown_borders_ownership_and_transforms_cannot_authorize_tabs(self):
        for mutation in ("duplicate-frame", "duplicate-tab", "orphan-keyword", "diagonal-border", "missing-border",
                         "frame-transform", "keyword-transform", "root-transform", "css-override", "stylesheet"):
            with self.subTest(mutation=mutation):
                root, group, tab, word = self.pair()
                if mutation == "duplicate-frame": frame(root)
                elif mutation == "duplicate-tab": group.append(deepcopy(tab))
                elif mutation == "orphan-keyword": group.remove(word); root.append(word)
                elif mutation == "diagonal-border": group.find(SVG + "line").set("y2", "103")
                elif mutation == "missing-border": group.remove(group.find(SVG + "line"))
                elif mutation == "frame-transform": group.set("transform", "translate(1 0)")
                elif mutation == "keyword-transform": word.set("transform", "translate(1 0)")
                elif mutation == "root-transform": root.set("transform", "scale(0)")
                elif mutation == "css-override": group.set("style", "transform:scale(0)")
                else: ET.SubElement(root, SVG + "style").text = ".labelText { x: 1000000px }"
                with self.assertRaises(ValueError): validate_saved_keyword_tabs(root, require)


if __name__ == "__main__":
    unittest.main()
