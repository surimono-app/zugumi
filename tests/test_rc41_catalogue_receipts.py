"""Exercise the RC41 receipt reader, not a new browser run.

The candidate here is a temporary copy of a historical catalogue with a
fictional build identity. Never treat these comparisons as release evidence.
"""

from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_catalogues import compare_catalogues
import reproduce_rc41 as release
from verify_frozen_acceptance import expected_stages


class CatalogueReceiptTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="zugumi-rc41-catalogue-")
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name).resolve()
        self.stages = {stage.name: stage for stage in expected_stages(release.ROOT, self.output, release)}
        self.identities = {"dist/zugumi.js": "a" * 64, **release.ADDITIONAL_CATALOGUE_SHA256,
                           **{"catalogueBaseline-" + key: value for key, value in release.CATALOGUE_SHA256.items()}}

    def comparison(self, engine, prefix="", change=None):
        self.stage = self.stages[f"{prefix}catalogue-comparison-{engine}"]
        self.baseline = release.stage_baseline(self.stage.baseline, self.identities["dist/zugumi.js"])
        command = self.stage.command
        before = command[command.index("--before") + 1]
        after = command[command.index("--after") + 1]
        candidate = json.loads((release.ROOT / release.FROZEN_CATALOGUE_PATH / after.name).read_text())
        candidate.update(version=release.VERSION, coreSHA256=self.identities["dist/zugumi.js"])
        if change:
            change(candidate)
        after.write_text(json.dumps(candidate))
        comparison = compare_catalogues(json.loads(before.read_text()), candidate)
        comparison["recordSHA256"] = {"before": release.digest(before), "after": release.digest(after)}
        return comparison

    def validate(self, comparison):
        (self.output / self.stage.artifact).write_text(json.dumps(comparison))
        release.validate_stage_receipt(self.stage, self.output, self.identities, self.baseline, release.VERSION, {})

    def test_both_comparisons_accept_the_same_saved_results_in_both_engines(self):
        for engine in release.ENGINES:
            accepted = self.comparison(engine)
            self.validate(accepted)
            checkpoint = self.comparison(engine, "rc40-")
            self.validate(checkpoint)
            self.assertEqual(accepted["recordSHA256"]["after"], checkpoint["recordSHA256"]["after"])

    def test_accepted_baseline_regression_cannot_be_hidden_by_a_clean_summary(self):
        def lose_fit(candidate):
            paper = next(row for case in candidate["cases"] for row in case["papers"].values()
                         if row["ok"] and row["fits"])
            paper["fits"] = False

        comparison = self.comparison("chromium", change=lose_fit)
        self.assertFalse(comparison["passed"])
        self.assertEqual(comparison["regressions"][0]["kind"], "paper-fit-lost")
        comparison.update(passed=True, regressions=[])
        with self.assertRaisesRegex(ValueError, "independent re-read"):
            self.validate(comparison)

    def test_neither_summary_can_drop_diagnostics_or_invent_improvements(self):
        for prefix in ("", "rc40-"):
            with self.subTest(prefix=prefix):
                comparison = self.comparison("webkit", prefix)
                self.assertGreater(comparison["counts"]["retainedDiagnosticConditions"], 0)
                comparison["counts"]["retainedDiagnosticConditions"] = 0
                comparison["newPasses"].append({"id": "invented", "paper": "A5"})
                with self.assertRaisesRegex(ValueError, "independent re-read"):
                    self.validate(comparison)

    def test_extra_manuscript_is_not_the_frozen_360_document_plan(self):
        def add_case(candidate):
            candidate["cases"].append({**candidate["cases"][0], "id": "unplanned"})

        for prefix in ("", "rc40-"):
            with self.subTest(prefix=prefix):
                comparison = self.comparison("chromium", prefix, add_case)
                self.assertTrue(comparison["passed"])  # The general comparator permits additions.
                self.assertEqual(comparison["counts"]["afterDocuments"], 361)
                with self.assertRaisesRegex(ValueError, "360 manuscripts"):
                    self.validate(comparison)

    def test_alternate_accepted_catalogue_requires_the_actual_pinned_bytes(self):
        comparison = self.comparison("webkit")
        alternate = self.output / "accepted" / "development-webkit.json"
        alternate.parent.mkdir()
        alternate.write_bytes((release.ROOT / release.CATALOGUE_PATH / alternate.name).read_bytes())
        self.stage = replace(self.stage, command=release.replace_argument(self.stage.command, "--before", alternate))
        self.validate(comparison)
        alternate.write_bytes(alternate.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "pinned catalogue bytes"):
            self.validate(comparison)

    def test_partial_candidate_flags_cannot_be_lost_in_a_clean_comparison(self):
        for flag in ("partial", "targetOnly", "developmentOnly"):
            with self.subTest(flag=flag):
                comparison = self.comparison("chromium", change=lambda row: row.update({flag: True}))
                self.assertTrue(comparison["passed"])
                with self.assertRaisesRegex(ValueError, "partial catalogue"):
                    self.validate(comparison)

    def test_both_roles_require_the_same_planned_current_record(self):
        for prefix in ("", "rc40-"):
            with self.subTest(prefix=prefix):
                comparison = self.comparison("webkit", prefix)
                other = self.output / "alternate.json"
                other.write_bytes((self.output / "development-webkit.json").read_bytes())
                self.stage = replace(self.stage, command=release.replace_argument(self.stage.command, "--after", other))
                with self.assertRaisesRegex(ValueError, "current catalogue path"):
                    self.validate(comparison)

    def test_accepted_and_unaccepted_roles_are_not_interchangeable(self):
        for prefix, wrong_role in (("", release.FROZEN_ROLE), ("rc40-", "previous")):
            with self.subTest(prefix=prefix):
                comparison = self.comparison("webkit", prefix)
                self.stage = replace(self.stage, baseline=wrong_role)
                with self.assertRaisesRegex(ValueError, "catalogue must remain"):
                    self.validate(comparison)

    def test_comparison_cannot_substitute_a_boolean_for_a_number(self):
        for prefix in ("", "rc40-"):
            with self.subTest(prefix=prefix):
                comparison = self.comparison("chromium", prefix)
                comparison["schemaVersion"] = True
                with self.assertRaisesRegex(ValueError, "independent re-read"):
                    self.validate(comparison)


if __name__ == "__main__":
    unittest.main()
