"""Exercise the independent critical-frame reader with synthetic saved shapes."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence_critical_activation_receipts import (
    SVG, CONTROL_NAMES, COMPACT_CONTROL_NAMES, critical_activation_conditions, critical_frame_measurements,
    normalize_critical_frame_extension, validate_critical_frame_pair,
    normalize_critical_frame_bevel_extension, validate_critical_frame_bevel_pair,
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


def recapture(root, previous):
    measured = capture(root)
    measured["markers"] = deepcopy(previous["markers"])
    return measured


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


def compact_sample(*, shift=-55, trim=4.75, header_shift=7.25):
    before, _, _, _ = sample()
    before.set("font-size", "12px")
    preceding = next(node for node in before.iter() if node.get("class") == "actor-line")
    preceding.set("x1", "40")
    preceding.set("x2", "40")
    for name, x1, x2, y, text in (("i0", 40, 121, 96, "check"), ("i3", 121, 300, 209, "reserve")):
        ET.SubElement(before, SVG + "text", dict(x=str((x1+x2)/2), y=str(y-20), **{"class": "messageText"})).text = text
        ET.SubElement(before, SVG + "line", dict(x1=str(x1), x2=str(x2), y1=str(y), y2=str(y),
            **{"data-et": "message", "data-id": name, "class": "messageLine0", "stroke": "black",
               "stroke-width": "1", "marker-end": "url(#arrow)"}))
    after = deepcopy(before)
    for node in after.iter():
        classes = node.get("class", "").split()
        if "loopLine" in classes:
            for key in ("x1", "x2"):
                if float(node.get(key)) == 100:
                    node.set(key, str(100 + shift))
            for key in ("y1", "y2"):
                if float(node.get(key)) == 100:
                    node.set(key, str(100 + header_shift))
        if "labelBox" in classes:
            points = [float(value) for value in node.get("points").split()]
            node.set("points", " ".join(str(value + shift - (trim if index in (2, 4) else 0))
                         if index % 2 == 0 else str(value + header_shift) for index, value in enumerate(points)))
        if "labelText" in classes:
            node.set("x", str(130 + shift))
            node.set("y", str(float(node.get("y")) + header_shift))
    old, new = capture(before), capture(after)
    for root, measured in ((before, old), (after, new)):
        nodes = list(root.iter())[1:]
        messages = [node for node in nodes if node.get("data-et") == "message"]
        measured["markers"] = [
            dict(index=nodes.index(messages[0]), end="marker-end", inkBounds=dict(left=70, right=115, top=89, bottom=103)),
            dict(index=nodes.index(messages[1]), end="marker-end", inkBounds=dict(left=288, right=303, top=202, bottom=216)),
        ]
    return before, after, old, new


def compact_marker_sample(*, end="marker-end", first=True):
    before, after, old, new = compact_sample()
    for root, measured in ((before, old), (after, new)):
        nodes = list(root.iter())[1:]
        marker_owner = next(node for node in nodes if node.get("data-et") == "message")
        marker_owner.set(end, marker_owner.attrib.pop("marker-end"))
        measured["markers"][0]["end"] = end
        if not first:
            marker_owner.attrib.pop("data-et")
        refreshed = capture(root)
        measured["members"] = refreshed["members"]
    return before, after, old, new


class CriticalFrameReceiptTests(unittest.TestCase):
    def test_producer_reports_measured_checkpoint_not_new_release(self):
        from inspect_sequence_critical_activation_clearance import receipt_versions

        for current in ("0.1.0-rc.40", "0.1.0-rc.41"):
            with self.subTest(current=current):
                checkpoint = "0.1.0-rc.40"
                self.assertEqual(
                    receipt_versions(current, {"before": checkpoint, "after": current}),
                    dict(version=current, runtimeVersion=current,
                         baselineRuntimeVersion=checkpoint, baselineVersion=checkpoint),
                )

    def test_bounded_left_extension(self):
        before, after, old, new = sample()
        summary = validate_critical_frame_pair(before, after, old, new, require)
        self.assertEqual(summary, dict(frame="i8", shiftPx=-59.75, clearedActivationContacts=2, activationClearancePx=2.25))

    def test_matrix_is_declared_without_importing_the_producer(self):
        self.assertEqual(len(critical_activation_conditions()), 24)
        self.assertEqual(len(CONTROL_NAMES), 34)
        self.assertEqual(COMPACT_CONTROL_NAMES - CONTROL_NAMES,
                         {"insufficient-bevel", "late-bevel-collapse", "late-keyword-x"})

    def test_required_type_controls_use_the_supported_physical_size_on_each_paper(self):
        conditions = critical_activation_conditions()
        for paper, points in (("A4", 12), ("A5", 9)):
            _, request = conditions[f"critical-narrow-{paper}-required-type"]
            self.assertEqual(request["theme"]["sizes"], dict(groupPt=points))
            self.assertEqual(request["theme"]["requiredProperties"], ["sizes.groupPt"])

    def test_compact_bevel_keeps_the_text_rectangle_and_minimum_gutters(self):
        before, after, old, new = compact_sample()
        summary = validate_critical_frame_bevel_pair(before, after, old, new, require)
        self.assertEqual(summary, dict(frame="i8", shiftPx=-55, bevelTrimPx=4.75,
            remainingBevelPx=4.25, clearedActivationContacts=2, activationClearancePx=2.25,
            retainedMarkerContacts=0, headerShiftPx=7.25))
        with self.assertRaises(ValueError):
            validate_critical_frame_pair(before, after, old, new, require)

    def test_compact_bevel_does_not_admit_extra_trim_or_a_smaller_lifeline_gutter(self):
        for shift, trim in ((-55, 5), (-56, 4.75), (-54, 5.75), (-55, 4.5), (-55, 0), (-55, 7)):
            with self.subTest(shift=shift, trim=trim):
                with self.assertRaises(ValueError):
                    validate_critical_frame_bevel_pair(*compact_sample(shift=shift, trim=trim), require)

    def test_compact_bevel_does_not_change_the_lower_corner_or_keyword_inset(self):
        for changed_index in (0, 6, 8, 3, 5, 7):
            before, after, old, new = compact_sample()
            tab = next(node for node in after.iter() if node.get("class") == "labelBox")
            points = [float(value) for value in tab.get("points").split()]
            points[changed_index] += 1
            tab.set("points", " ".join(map(str, points)))
            with self.subTest(index=changed_index), self.assertRaises(ValueError):
                validate_critical_frame_bevel_pair(before, after, old, recapture(after, new), require)
        before, after, old, new = compact_sample()
        next(node for node in after.iter() if node.get("class") == "labelText").set("x", "76")
        with self.assertRaises(ValueError):
            validate_critical_frame_bevel_pair(before, after, old, recapture(after, new), require)

    def test_compact_bevel_rejects_normal_type_and_unrelated_saved_changes(self):
        for mutation in (lambda root: root.set("font-size", "16px"),
                         lambda root: root.set("viewBox", "1 0 600 470"),
                         lambda root: next(node for node in root.iter() if node.get("class") == "loopText").set("y", "161"),
                         lambda root: next(node for node in root.iter() if node.get("class") == "activation0").set("height", "341")):
            before, after, old, new = compact_sample()
            mutation(after)
            with self.assertRaises(ValueError):
                validate_critical_frame_bevel_pair(before, after, old, recapture(after, new), require)

    def test_compact_header_clears_the_original_incoming_marker_envelope(self):
        before, after, old, new = compact_marker_sample()
        summary = validate_critical_frame_bevel_pair(before, after, old, new, require)
        self.assertEqual(summary["retainedMarkerContacts"], 0)
        self.assertEqual(summary["headerShiftPx"], 7.25)
        changed = deepcopy(new)
        changed["markers"][0]["inkBounds"]["right"] += 1
        with self.assertRaises(ValueError):
            validate_critical_frame_bevel_pair(before, after, old, changed, require)
        for parameters in (dict(end="marker-start"), dict(first=False)):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                validate_critical_frame_bevel_pair(*compact_marker_sample(**parameters), require)

    def test_compact_header_uses_only_the_minimum_downward_shift(self):
        for shift in (0, 6, 8, 100):
            with self.subTest(shift=shift), self.assertRaises(ValueError):
                validate_critical_frame_bevel_pair(*compact_sample(header_shift=shift), require)

    def test_compact_header_stays_before_unchanged_first_branch_ink_and_conditions(self):
        for field in ("event-label", "condition", "event-marker"):
            before, after, old, new = compact_sample()
            for root in (before, after):
                if field == "event-label":
                    labels = [node for node in root.iter() if node.get("class") == "messageText"]
                    labels[1].set("y", "143")
                elif field == "condition":
                    next(node for node in root.iter() if node.get("class") == "loopText").set("y", "113")
            if field == "event-marker":
                for measurement in (old, new):
                    measurement["markers"][1]["inkBounds"].update(top=140, bottom=154)
            old, new = recapture(before, old), recapture(after, new)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "first branch or condition interval"):
                validate_critical_frame_bevel_pair(before, after, old, new, require)

    def test_compact_header_cannot_move_a_divider_or_only_part_of_its_upper_frame(self):
        for mutation in ("divider", "right-top", "keyword-y", "tab-y"):
            before, after, old, new = compact_sample()
            lines = [node for node in after.iter() if node.get("class") == "loopLine"]
            if mutation == "divider":
                lines[4].set("y1", "251")
                lines[4].set("y2", "251")
            elif mutation == "right-top":
                lines[1].set("y1", "100")
            elif mutation == "keyword-y":
                next(node for node in after.iter() if node.get("class") == "labelText").set("y", "119")
            else:
                tab = next(node for node in after.iter() if node.get("class") == "labelBox")
                points = [float(value) for value in tab.get("points").split()]
                points[5] -= 1
                tab.set("points", " ".join(map(str, points)))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_critical_frame_bevel_pair(before, after, old, recapture(after, new), require)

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

    def test_compact_direct_inputs_do_not_reuse_the_a4_mutations(self):
        before, after, _, _ = compact_sample()
        paper = dict(widthPt=118 * 72 / 25.4, heightPt=180 * 72 / 25.4, plannedScale=1)
        for kind, expected_font, expected_x in (("small-keyword", "16px", None), ("occupied-gap", None, "24")):
            changed = deepcopy(before)
            if expected_font:
                next(node for node in changed.iter() if node.get("class") == "labelText").set("font-size", expected_font)
            else:
                ET.SubElement(changed, SVG + "rect", dict(x=expected_x, y="110", width="20", height="5", fill="#000"))
            validate_critical_control_input(before, after, changed, paper, paper, kind, require, compact=True)
            with self.assertRaises(ValueError):
                validate_critical_control_input(before, after, changed, paper, paper, kind, require)
        changed = deepcopy(before)
        tab = next(node for node in changed.iter() if node.get("class") == "labelBox")
        tab.set("points", "100 100 162 100 162 123 161 130 100 130")
        validate_critical_control_input(before, after, changed, paper, paper, "insufficient-bevel", require, compact=True)
        with self.assertRaises(ValueError):
            validate_critical_control_input(before, after, changed, paper, paper, "insufficient-bevel", require)

    def test_compact_bevel_input_binds_svgpoint_float32_coordinates_exactly(self):
        before, after, _, _ = compact_sample()
        tab = next(node for node in before.iter() if node.get("class") == "labelBox")
        tab.set("points", "73.48412793897384 94 128.8999246003508 94 128.8999246003508 113.00007629394531 120.4999246003508 120.00007629394531 73.48412793897384 120.00007629394531")
        changed = deepcopy(before)
        target = next(node for node in changed.iter() if node.get("class") == "labelBox")
        target.set("points", "73.484130859375 94 121.49992370605469 94 121.49992370605469 113.00007629394531 120.49992370605469 120.00007629394531 73.484130859375 120.00007629394531")
        paper = dict(widthPt=118 * 72 / 25.4, heightPt=180 * 72 / 25.4, plannedScale=1)
        validate_critical_control_input(before, after, changed, paper, paper, "insufficient-bevel", require, compact=True)
        target.set("points", target.get("points").replace("73.484130859375", "73.485130859375", 1))
        with self.assertRaises(ValueError):
            validate_critical_control_input(before, after, changed, paper, paper, "insufficient-bevel", require, compact=True)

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
