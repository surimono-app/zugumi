"""Failure controls for the final saved, standalone paper diagrams."""

from copy import deepcopy
import unittest
from xml.etree import ElementTree as ET

import paper_export_receipts as paper
import gantt_milestones_receipts as gantt
import requirement_fields_receipts as words


class ExportReceipts(unittest.TestCase):
    def test_rejects_nonfinite_and_changed_dimensions(self):
        row = {"widthPt": 102.5, "heightPt": 60}
        svg = ET.fromstring('<svg width="102.5pt" height="60pt" viewBox="0 0 136.67 80"/>')
        paper.dimensions(svg, row, [0, 0, 136.67, 80])
        for key, value in (("width", "102.5"), ("height", "60px"), ("height", "NaNpt"),
                           ("viewBox", "0 0 136.67 80.001")):
            invalid = deepcopy(svg)
            invalid.set(key, value)
            with self.assertRaises(ValueError):
                paper.dimensions(invalid, row, [0, 0, 136.67, 80])

    def test_crossed_stage_and_baseline(self):
        for mod in (words, gantt):
            stage = mod.build_stage({"previous": paper.ROOT / "prior"}, paper.ROOT, "webkit")
            self.assertEqual((stage.name, stage.baseline), (mod.FAMILY + "-webkit", "previous"))
            self.assertEqual(stage.artifact, f"{stage.name}/{stage.name}.json")
            pins = {"dist/zugumi.js": "a"*64, "dist/index.js": "b"*64,
                    "baseline-previous/zugumi.js": paper.PREVIOUS_CORE}
            baseline = dict(role="previous-release", version="0.1.0-rc.42", coreSHA256=paper.PREVIOUS_CORE)
            for version, ref in (("1.0.0-rc.1", baseline), ("0.1.0-rc.42", baseline),
                                 ("1.0.0", dict(baseline, role="current-build")),
                                 ("1.0.0", dict(baseline, coreSHA256="b"*64))):
                with self.assertRaises(ValueError):
                    mod.read_stage(stage, paper.ROOT, pins, ref, version, {})

    def test_gantt_center_and_rotation_are_independent(self):
        # The rounded square is centered at (10, 15).
        marker = ET.fromstring('<rect x="0" y="5" width="20" height="20" rx="3" ry="3" '
                               'transform="matrix(0.565685 0.565685 -0.565685 0.565685 12.828425 0.857875)"/>')
        gantt.portable(marker, [10, 15])
        for value in ("matrix(1 0 0 1 0 0)", "matrix(0.565685 0.565685 -0.565685 0.565685 0 0)",
                      "matrix(0.565685 0.565685 -0.565685 0.565685 12.828425 NaN)"):
            corrupt = deepcopy(marker)
            corrupt.set("transform", value)
            with self.assertRaises(ValueError):
                gantt.portable(corrupt, [10, 15])
        with self.assertRaises(ValueError):
            gantt.portable(marker, [10, 16])

    def test_rule_update_is_local_to_the_active_shape(self):
        rule = dict(role="shape", color="rgb(255, 255, 255)", widthPt=1.2000000000000002, dash="none")
        result = dict(appearance={"rules": [rule]}, diagnostics=[])
        changed = deepcopy(result)
        changed["appearance"]["rules"][0].update(color="#404b51", dash="4 2.5")
        gantt.appearance(result, changed, True)
        with self.assertRaises(ValueError):
            gantt.appearance(result, changed, False)
        for change in (dict(dash="none"), dict(widthPt=1), dict(color="#404b50")):
            wrong = deepcopy(changed)
            wrong["appearance"]["rules"][0].update(change)
            with self.assertRaises(ValueError):
                gantt.appearance(result, wrong, True)
        changed["diagnostics"].append({"code": "unexpected"})
        with self.assertRaises(ValueError):
            gantt.appearance(result, changed, True)

    def test_native_scales_form_one_cohort(self):
        svg = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg">'
                            '<path data-zg-rule="line"/><text><tspan/></text></svg>')
        for value in ("1", "0.9999999999999999"):
            for node in list(svg.iter())[1:]:
                node.set(words.SCALE, value)
            words.native_scale(svg)
        path = svg[0]
        for value in ("1", "0.999", "nan"):
            path.set(words.SCALE, value)
            with self.assertRaises(ValueError):
                words.native_scale(svg)
        del path.attrib[words.SCALE]
        with self.assertRaises(ValueError):
            words.native_scale(svg)

    def test_fields_require_marks_on_the_receiving_words_only(self):
        source = "requirementDiagram\nrequirement Audit {\n    id: R1\n    text: Keep records\n}\n"
        root = ET.fromstring(
            '<svg xmlns="http://www.w3.org/2000/svg"><g class="node">'
            '<g class="label"><text>&lt;&lt;Requirement&gt;&gt;</text></g>'
            '<g class="label"><text>Audit</text></g>'
            '<g class="label"><text><tspan class="text-inner-tspan">ID:</tspan>'
            '<tspan class="text-inner-tspan" xml:space="preserve"> R1</tspan></text></g>'
            '<g class="label"><text><tspan class="text-inner-tspan">Text:</tspan>'
            '<tspan class="text-inner-tspan" xml:space="preserve"> Keep</tspan>'
            '<tspan class="text-inner-tspan" xml:space="preserve"> records</tspan></text></g>'
            '</g></svg>')
        for node in root.iter():
            if node.tag in (paper.SVG+"text", paper.SVG+"tspan"):
                node.set(words.SCALE, "1")
        words.marked_fields(root, source, 3)
        for change in ("heading", "swap", "default", "text", "split"):
            wrong = deepcopy(root)
            spans = list(wrong.iter(paper.SVG+"tspan"))
            if change == "heading":
                wrong[0][1][0].set(words.SPACE, "preserve")
            if change == "swap":
                spans[0].set(words.SPACE, spans[1].attrib.pop(words.SPACE))
            if change == "default":
                spans[3].set(words.SPACE, "default")
            if change == "text":
                spans[4].text = " changes"
            if change == "split":
                spans[3].text, spans[4].text = " Keep ", "records"
            with self.subTest(change=change), self.assertRaises(ValueError):
                words.marked_fields(wrong, source, 3)

    def test_active_ink_must_be_visible_on_both_sides_inside_the_image(self):
        from PIL import Image, ImageDraw

        # A calendar line, or a one-sided stroke next to it, is insufficient.
        frame = Image.new("RGB", (60, 60), "white")
        pen = ImageDraw.Draw(frame)
        pen.line((30, 0, 30, 59), fill="black")
        for side in ("left", "right"):
            with self.subTest(missing=side), self.assertRaises(ValueError):
                gantt.active_ink(frame, [30, 30], [0, 0, 60, 60])
            x = 21 if side == "left" else 39
            pen.line((x, 26, x, 34), fill="#404b51", width=2)
        gantt.active_ink(frame, [30, 30], [0, 0, 60, 60])
        for center, box in (([30, 30], [0, 0, 60, 59]), ([30, 30], [1, 0, 60, 60]),
                            ([1, 30], [0, 0, 60, 60]), ([30, 0], [0, 0, 60, 60])):
            with self.subTest(center=center, box=box), self.assertRaises(ValueError):
                gantt.active_ink(frame, center, box)

    def test_guard_compares_the_whole_response_and_the_reopened_export(self):
        a = {"version": paper.PREVIOUS, "coreSHA256": paper.PREVIOUS_CORE,
             "result": {"fits": False, "diagnostics": [{"path": "field"}]},
             "files": {"diagram.svg": "a"*64}, "reopened": {"text": ["Field"]}}
        b = dict(deepcopy(a), version=paper.VERSION, coreSHA256="b"*64)
        paper.unchanged(a, b, paper.VERSION, "b"*64)
        for key, value in (("version", paper.PREVIOUS), ("coreSHA256", paper.PREVIOUS_CORE),
                           ("result", {"fits": False, "diagnostics": []}),
                           ("files", {"diagram.svg": "c"*64}), ("reopened", {"text": []}), ("extra", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                paper.unchanged(a, dict(b, **{key: value}), paper.VERSION, "b"*64)
