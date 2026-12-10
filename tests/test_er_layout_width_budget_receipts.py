"""Reject width explanations whose arithmetic, source or trial binding changed."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from er_layout_width_budget_receipts import validate_budget, validate_pair_width_budgets


SOURCE = """erDiagram
direction LR
A ||--o{ B : sends
A ||--o{ C : keeps
A {
 string uninterruptedidentifier PK
}
B {
 string firstIdentifier FK
}
C {
 string secondIdentifier
}
"""
REQUEST = dict(paper="A5", fit="auto", orientation="preserve", minFontSizePt=8)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def specimen():
    tables = [dict(name=name, rank=rank, minimumWidthPt=width, wholeWordMinimumPt=word,
                   records=[dict(type="string", name=identifier, keys=keys, comment="")],
                   fonts=[dict(family='"Noto Sans CJK JP"', sizePt=9, weight="400", style="normal", role="body")])
              for name, rank, width, word, identifier, keys in (
                  ("A", 0, 270, 260, "uninterruptedidentifier", "PK"),
                  ("B", 1, 60, 20, "firstIdentifier", "FK"),
                  ("C", 1, 55, 20, "secondIdentifier", ""))]
    available = 118 * 72 / 25.4
    return dict(version=1, model="separate-horizontal-ranks", scope="refused-stacked-record-trial", topology="three-table-branch",
                source=SOURCE, direction="LR", units="pt", plannedScale=1,
                requestedMinFontSizePt=8, measuredMinBodyPt=9, tables=tables,
                ranks=[dict(index=0, tableNames=["A"], minimumWidthPt=270),
                       dict(index=1, tableNames=["B", "C"], minimumWidthPt=60)],
                corridors=[dict(index=0, minimumWidthPt=90, policyMinimumPt=66,
                                captionMinimumPt=90, markerMinimumPt=45)],
                outerAllowancePt=15.75, availableWidthPt=available, requiredWidthPt=435.75,
                shortfallPt=435.75 - available)


def pair():
    return dict(source=SOURCE, request=deepcopy(REQUEST),
                after=dict(native=dict(trials=[dict(rendered=True, strategy="wrapped",
                                                   selected=True, erWidthBudget=specimen())])))


class WidthBudgetReceiptTests(unittest.TestCase):
    def test_accepts_one_complete_source_bound_refusal(self):
        value = specimen()
        self.assertIs(validate_budget(value, SOURCE, REQUEST, require), value)
        self.assertEqual(len(validate_pair_width_budgets(pair(), require, required=True)), 1)

    def test_checks_a_continuation_without_inventing_another_hub(self):
        value = specimen()
        source = SOURCE + "B ||--o{ D : audits\nD {\n string thirdIdentifier\n}\n"
        value.update(source=source, topology="four-table-continuation")
        value["tables"].append(dict(name="D", rank=2, minimumWidthPt=50, wholeWordMinimumPt=20,
                                    records=[dict(type="string", name="thirdIdentifier", keys="", comment="")],
                                    fonts=deepcopy(value["tables"][0]["fonts"])))
        value["ranks"].append(dict(index=2, tableNames=["D"], minimumWidthPt=50))
        value["corridors"][0]["policyMinimumPt"] = 48
        value["corridors"].append(dict(index=1, minimumWidthPt=48, policyMinimumPt=48,
                                       captionMinimumPt=40, markerMinimumPt=45))
        value["requiredWidthPt"] += 98
        value["shortfallPt"] += 98
        validate_budget(value, source, REQUEST, require)
        value["tables"][-1]["rank"] = 0
        with self.assertRaisesRegex(ValueError, "rank"):
            validate_budget(value, source, REQUEST, require)

    def test_rejects_wrong_source_model_direction_topology_and_units(self):
        for field, replacement in (("source", SOURCE.replace("keeps", "deletes")),
                                   ("model", "all-possible-layouts"), ("direction", "TB"),
                                   ("topology", "four-table-continuation"), ("units", "px"),
                                   ("version", True)):
            with self.subTest(field=field):
                value = specimen(); value[field] = replacement
                with self.assertRaises(ValueError):
                    validate_budget(value, SOURCE, REQUEST, require)

    def test_rejects_changed_request_floor_scale_or_paper(self):
        for update in (dict(minFontSizePt=10), dict(plannedScale=.75), dict(paper="A4"),
                       dict(fit="fixed"), dict(orientation="auto"), dict(appearance={"paddingPt": 12}),
                       dict(theme={"requiredProperties": ["sizes.paddingPt"]})):
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate_budget(specimen(), SOURCE, {**REQUEST, **update}, require)

    def test_refuses_missing_duplicate_or_invented_table_and_record_ownership(self):
        mutations = [lambda b: b["tables"].pop(),
                     lambda b: b["tables"][1].update(name="A"),
                     lambda b: b["tables"][1].update(name="OTHER"),
                     lambda b: b["tables"][0]["records"][0].update(name="otheridentifier"),
                     lambda b: b["tables"][0]["records"][0].update(keys="FK"),
                     lambda b: b["tables"][1]["records"].clear(),
                     lambda b: b["tables"][0].update(rank=1)]
        for mutation in mutations:
            value = specimen(); mutation(value)
            with self.assertRaises(ValueError):
                validate_budget(value, SOURCE, REQUEST, require)

    def test_rejects_fontless_nonfinite_boolean_or_negative_measurements(self):
        mutations = [lambda b: b["tables"][0].update(fonts=[]),
                     lambda b: b["tables"][0]["fonts"][0].update(family=""),
                     lambda b: b["tables"][0]["fonts"][0].update(sizePt=float("inf")),
                     lambda b: b["tables"][0].update(minimumWidthPt=float("nan")),
                     lambda b: b["tables"][0].update(wholeWordMinimumPt=-1),
                     lambda b: b["tables"][0].update(wholeWordMinimumPt=280),
                     lambda b: b.update(measuredMinBodyPt=True),
                     lambda b: b.update(plannedScale=0)]
        for mutation in mutations:
            value = specimen(); mutation(value)
            with self.assertRaises(ValueError):
                validate_budget(value, SOURCE, REQUEST, require)

    def test_recomputes_rank_corridor_and_total_values(self):
        mutations = [lambda b: b["ranks"][1].update(minimumWidthPt=59),
                     lambda b: b["ranks"][1].update(tableNames=["B"]),
                     lambda b: b["ranks"][1].update(tableNames=["B", "B"]),
                     lambda b: b["corridors"].clear(),
                     lambda b: b["corridors"][0].update(minimumWidthPt=80),
                     lambda b: b["corridors"][0].update(markerMinimumPt=100),
                     lambda b: b["corridors"][0].update(policyMinimumPt=65),
                     lambda b: b["corridors"][0].update(captionMinimumPt=float("inf")),
                     lambda b: b.update(outerAllowancePt=15),
                     lambda b: b.update(requiredWidthPt=430),
                     lambda b: b.update(shortfallPt=100),
                     lambda b: b.update(availableWidthPt=335)]
        for mutation in mutations:
            value = specimen(); mutation(value)
            with self.assertRaises(ValueError):
                validate_budget(value, SOURCE, REQUEST, require)

    def test_a_budget_cannot_be_attached_to_an_unrendered_trial(self):
        value = pair(); value["after"]["native"]["trials"][0]["rendered"] = False
        with self.assertRaisesRegex(ValueError, "unrendered"):
            validate_pair_width_budgets(value, require)

    def test_a_budget_cannot_be_moved_to_an_unrelated_trial_strategy(self):
        for strategy in ("standard", "compact", "direction", "er-readable", "unknown"):
            value = pair(); value["after"]["native"]["trials"][0]["strategy"] = strategy
            with self.subTest(strategy=strategy), self.assertRaisesRegex(ValueError, "strategy"):
                validate_pair_width_budgets(value, require)

    def test_known_refusal_requires_a_budget_but_other_trials_may_omit_it(self):
        value = pair(); value["after"]["native"]["trials"][0].pop("erWidthBudget")
        self.assertEqual(validate_pair_width_budgets(value, require), [])
        with self.assertRaisesRegex(ValueError, "no width budget"):
            validate_pair_width_budgets(value, require, required=True)

    def test_a_trial_below_the_requested_floor_cannot_explain_a_refusal_at_that_floor(self):
        value = specimen(); value["requestedMinFontSizePt"] = 10
        with self.assertRaises(ValueError):
            validate_budget(value, SOURCE, {**REQUEST, "minFontSizePt": 10}, require)


if __name__ == "__main__":
    unittest.main()
