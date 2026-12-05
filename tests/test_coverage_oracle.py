"""Deliberately damage printed SVGs to check that the manuscript oracle rejects them."""

import sys
import unittest
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import browser_session, clean_consumer, render
from check_coverage_manuscripts import inspect_result, read_cases
from coverage_geometry import examine_svg


def damage(result, edit):
    changed = deepcopy(result)
    root = ET.fromstring(changed["svg"])
    edit(root)
    changed["svg"] = ET.tostring(root, encoding="unicode", default_namespace=None)
    return changed


class PrintedManuscriptOracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        (context, _, _) = cls.resources.enter_context(browser_session(strict=True))
        cls.page = cls.resources.enter_context(clean_consumer(context))
        cases, cls.texts, _ = read_cases()
        cls.cases = {c["id"]: c for c in cases}
        cls.output = {
            name: render(
                cls.page, cls.texts[name], mode="proof", theme="sumikei", paper="A5"
            )
            for name in ("mark-ends", "parallel-ink", "mixed-type-siblings")
        }
        for name, result in cls.output.items():
            if not result["ok"]:
                raise AssertionError((name, result["diagnostics"]))
            examine_svg(cls.cases[name], result)

    def test_removing_only_an_arrowhead_fails(self):
        cid = "mark-ends"

        def edit(root):
            path = root.find(".//*[@marker-start]")
            del path.attrib["marker-start"]

        with self.assertRaisesRegex(ValueError, "端記号"):
            examine_svg(self.cases[cid], damage(self.output[cid], edit))

    def test_swapping_conditions_on_two_parallel_edges_fails(self):
        cid = "parallel-ink"
        wrong = deepcopy(self.cases[cid])
        left, right = wrong["edges"][:2]
        left["label"], right["label"] = right["label"], left["label"]
        with self.assertRaisesRegex(ValueError, "条件文の不一致"):
            examine_svg(wrong, self.output[cid])

    def test_missing_one_of_two_parallel_paths_fails_even_if_node_count_matches(self):
        cid = "parallel-ink"

        def edit(root):
            parent = root.find(".//*[@data-edge]/..")
            parent.remove(parent.find("*[@data-edge]"))

        with self.assertRaisesRegex(ValueError, "接続数"):
            examine_svg(self.cases[cid], damage(self.output[cid], edit))

    def test_small_gap_beneath_larger_type_fails(self):
        cid = "mixed-type-siblings"

        def edit(root):
            shape = root.find(".//*[@data-group='shelf']/*[@data-zg-rule='group']")
            shape.set("height", str(float(shape.get("height")) - 12))

        with self.assertRaisesRegex(ValueError, "読み終わり側"):
            inspect_result(
                self.page,
                self.cases[cid],
                damage(self.output[cid], edit),
                self.texts[cid],
                "sumikei",
                False,
                None,
            )

    def test_numbers_and_labels_can_match_while_glyphs_are_outside_the_node(self):
        cid = "mixed-type-siblings"

        def edit(root):
            label = root.find(".//*[@data-node='duplicate']//*[@data-zg-role='node']")
            span = next(iter(label))
            span.set("x", str(float(span.get("x")) + 80))

        with self.assertRaisesRegex(ValueError, "実フォントの文字が領域外"):
            inspect_result(
                self.page,
                self.cases[cid],
                damage(self.output[cid], edit),
                self.texts[cid],
                "sumikei",
                False,
                None,
            )


if __name__ == "__main__":
    unittest.main()
