"""Exercise the independent critical-frame reader with synthetic saved shapes."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence_critical_activation_receipts import (
    SVG, CONTROL_NAMES, critical_activation_conditions, critical_frame_measurements,
    normalize_critical_frame_extension, validate_critical_frame_pair,
    validate_critical_control_input, same_critical_frame_measurement,
    _saved_source_text, TARGET,
)
from sequence_keyword_geometry import signature


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture(root):
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    records = []
    for index, node in enumerate(nodes):
        kind = node.tag.removeprefix(SVG)
        if kind not in ("text", "line", "rect", "polygon"):
            continue
        number = lambda name: float(node.get(name))
        if kind == "line":
            x1, y1, x2, y2 = [number(name) for name in ("x1", "y1", "x2", "y2")]
            box = [min(x1, x2), min(y1, y2), abs(x2-x1), abs(y2-y1)]
        elif kind == "rect":
            box = [number(name) for name in ("x", "y", "width", "height")]
        elif kind == "polygon":
            points = [float(value) for value in node.get("points").split()]
            x, y = points[::2], points[1::2]
            box = [min(x), min(y), max(x)-min(x), max(y)-min(y)]
        else:
            width = 40 if node.get("class") == "labelText" else 80
            box = [number("x")-width/2, number("y")-5, width, 10]
        stroke = float(node.get("stroke-width", "0")) if node.get("stroke", "none") != "none" else 0
        spread = stroke * (4 if kind == "polygon" else 1) / 2
        x, y, width, height = box
        lineage, current = [], parents.get(node)
        while current is not root:
            lineage.append([current.tag.removeprefix(SVG), dict(current.attrib)])
            current = parents.get(current)
        records.append(dict(index=index, signature=signature(node), ancestors=lineage, glyphBounds=box,
            matrix=[1, 0, 0, 1, 0, 0], inkBounds=dict(left=x-spread, right=x+width+spread, top=y-spread, bottom=y+height+spread),
            paint="synthetic-black"))
    return dict(rootAttributes=dict(root.attrib), members=records, markers=[])


def sample():
    root = ET.Element(SVG + "svg", dict(width="450pt", height="352.5pt", viewBox="0 0 600 470", fill="black", stroke="none"))
    def add(parent, tag, **attributes):
        return ET.SubElement(parent, SVG + tag, {key.replace("_", "-"): str(value) for key, value in attributes.items()})
    for index, x in enumerate((30, 121, 300, 400, 470, 540)):
        add(root, "line", x1=x, x2=x, y1=20, y2=450, **{"class": "actor-line", "name": "P" + str(index), "stroke": "black", "stroke-width": 1})
    add(root, "rect", x=115, y=70, width=12, height=340, **{"class": "activation0", "fill": "white", "stroke": "black", "stroke-width": 1})
    frame = add(root, "g", data_et="control-structure", data_id="i8")
    for x1, y1, x2, y2 in ((100,100,350,100), (350,100,350,400), (100,400,350,400), (100,100,100,400), (100,250,350,250)):
        add(frame, "line", x1=x1, y1=y1, x2=x2, y2=y2, **{"class": "loopLine", "stroke": "black", "stroke-width": 1, "stroke-dasharray": "2,2"})
    add(frame, "polygon", points="100 100 170 100 170 123 161 130 100 130", **{"class": "labelBox", "fill": "white", "stroke": "black", "stroke-width": 1})
    add(frame, "text", x=130, y=119, **{"class": "labelText", "text-anchor": "middle"}).text = "critical"
    add(frame, "text", x=230, y=160, **{"class": "loopText"}).text = "[ready]"
    add(frame, "text", x=230, y=280, **{"class": "sectionTitle"}).text = "[recover]"
    after = deepcopy(root)
    shift = -59.75
    for node in after.iter():
        classes = node.get("class", "").split()
        if "loopLine" in classes:
            for key in ("x1", "x2"):
                if float(node.get(key)) == 100:
                    node.set(key, str(100 + shift))
        if "labelBox" in classes:
            points = [float(value) for value in node.get("points").split()]
            node.set("points", " ".join(str(value+shift if index % 2 == 0 else value) for index, value in enumerate(points)))
        if "labelText" in classes:
            node.set("x", str(130+shift))
    return root, after, capture(root), capture(after)


class CriticalFrameReceiptTests(unittest.TestCase):
    def test_bounded_left_extension(self):
        before, after, old, new = sample()
        summary = validate_critical_frame_pair(before, after, old, new, require)
        self.assertEqual(summary, dict(frame="i8", shiftPx=-59.75, clearedActivationContacts=2, activationClearancePx=2.25))

    def test_matrix_is_declared_without_importing_the_producer(self):
        self.assertEqual(len(critical_activation_conditions()), 19)
        self.assertEqual(len(CONTROL_NAMES), 34)

    def test_stale_root_or_missing_obstacle_is_rejected(self):
        root, _, measured, _ = sample()
        for change in (lambda data: data["rootAttributes"].update(width="451pt"), lambda data: data["members"].pop()):
            data = deepcopy(measured)
            change(data)
            with self.assertRaises(ValueError):
                critical_frame_measurements(root, data, require)

    def test_stale_shape_and_stroke_bounds_are_rejected(self):
        root, _, measured, _ = sample()
        for key in ("glyphBounds", "inkBounds", "matrix"):
            data = deepcopy(measured)
            if key == "inkBounds":
                data["members"][0][key]["left"] += 2
            else:
                data["members"][0][key][0] += 2
            with self.assertRaises(ValueError):
                critical_frame_measurements(root, data, require)

    def test_every_unapproved_saved_mutation_is_rejected(self):
        mutations = (
            lambda root: root.set("opacity", ".5"),
            lambda root: next(node for node in root.iter() if node.get("class") == "activation0").set("height", "341"),
            lambda root: next(node for node in root.iter() if node.get("class") == "sectionTitle").set("y", "281"),
            lambda root: next(node for node in root.iter() if node.get("class") == "loopLine").set("stroke-dasharray", "9,1"),
            lambda root: next(node for node in root.iter() if node.get("class") == "labelText").set("x", "71.25"),
            lambda root: next(node for node in root.iter() if node.get("data-et") == "control-structure").set("data-id", "i9"),
        )
        for mutate in mutations:
            before, after, old, _ = sample()
            mutate(after)
            with self.assertRaises(ValueError):
                validate_critical_frame_pair(before, after, old, capture(after), require)

    def test_remaining_activation_contact_is_rejected(self):
        before, _, old, _ = sample()
        with self.assertRaises(ValueError):
            validate_critical_frame_pair(before, before, old, old, require)

    def test_the_two_transactions_can_be_composed_without_waiving_borders(self):
        before, after, _, new = sample()
        condition = next(node for node in before.iter() if node.get("class") == "loopText")
        condition.set("y", "150")
        normalized, summary = normalize_critical_frame_extension(before, after, new, require)
        self.assertEqual(summary["shiftPx"], -59.75)
        self.assertEqual(next(node for node in normalized.iter() if node.get("class") == "loopText").get("y"), "160")
        self.assertEqual(next(node for node in normalized.iter() if node.get("class") == "loopLine").get("x1"), "100")

    def test_contact_claim_cannot_override_new_ink(self):
        before, after, old, _ = sample()
        obstacle = ET.SubElement(before, SVG + "rect", dict(x="60", y="98", width="20", height="5", fill="black"))
        after.append(deepcopy(obstacle))
        with self.assertRaises(ValueError):
            validate_critical_frame_pair(before, after, capture(before), capture(after), require)

    def test_namespace_change_cannot_be_hidden_by_updated_measurements(self):
        before, after, old, _ = sample()
        after.set("{urn:critical-frame-test}changed", "bad")
        with self.assertRaises(ValueError):
            validate_critical_frame_pair(before, after, old, capture(after), require)

    def test_direct_input_cannot_substitute_another_original_or_paper(self):
        before, after, _, _ = sample()
        paper = dict(widthPt=510.23622047244095, heightPt=756.8503937007874, plannedScale=1)
        validate_critical_control_input(before, after, before, paper, paper, "available", require)
        validate_critical_control_input(before, after, after, paper, paper, "idempotent", require)
        with self.assertRaises(ValueError):
            validate_critical_control_input(before, after, after, paper, paper, "late-write-failure", require)
        with self.assertRaises(ValueError):
            validate_critical_control_input(before, after, before, {**paper, "widthPt": 200}, paper, "available", require)

    def test_reopened_geometry_cannot_hide_a_member_change(self):
        _, _, old, _ = sample()
        reopened = deepcopy(old)
        reopened["members"][0]["inkBounds"]["left"] += 1
        self.assertFalse(same_critical_frame_measurement(old, reopened))
        live, reopened = deepcopy(old), deepcopy(old)
        live["members"][0]["paint"] = 'url("file:///one/host.html#arrow")'
        reopened["members"][0]["paint"] = 'url("file:///two/host.html#arrow")'
        self.assertTrue(same_critical_frame_measurement(live, reopened))
        reopened["members"][0]["paint"] = 'url("file:///two/host.html#wrong-arrow")'
        self.assertFalse(same_critical_frame_measurement(live, reopened))

    def test_source_reply_arrow_does_not_become_part_of_the_participant(self):
        root, _, _, _ = sample()
        source = (Path(__file__).resolve().parents[1] / TARGET).read_text()
        aliases = ("受付窓口", "認証基盤", "注文受付", "在庫管理", "決済処理", "配送手配")
        for index, alias in enumerate(aliases):
            group = ET.SubElement(root, SVG + "g", {"data-et": "participant", "data-id": "P" + str(index)})
            ET.SubElement(group, SVG + "text", {"class": "actor"}).text = alias
        next(node for node in root.iter() if node.get("class") == "loopText").text = "[ReservationService is ready]"
        next(node for node in root.iter() if node.get("class") == "sectionTitle").text = "[ReconciliationService is ready]"
        for left, right, dashed, text in (("P0", "P1", False, "check"), ("P1", "P2", False, "reserve"),
                                        ("P2", "P1", True, "result"), ("P1", "P2", False, "repair"),
                                        ("P2", "P1", True, "result"), ("P1", "P0", True, "complete")):
            ET.SubElement(root, SVG + "text", {"class": "messageText"}).text = text
            ET.SubElement(root, SVG + "line", {"data-et": "message", "data-from": left, "data-to": right,
                                               "class": "messageLine1" if dashed else "messageLine0"})
        _saved_source_text(root, source, require)
        with self.assertRaises(ValueError):
            _saved_source_text(root, source.replace("P2-->>P1", "P2->>P1", 1), require)


if __name__ == "__main__":
    unittest.main()
