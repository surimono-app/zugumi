"""Behavioral controls for catalogue regression comparisons."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_catalogues import compare_catalogues


def fixture():
    return {
        "version": "0.1.0-rc.27", "coreSHA256": "a" * 64,
        "browser": {
            "engine": "chromium", "chromium": "158.0.8127.0",
            "playwrightPython": "1.62.0", "pillowPython": "13.0.0",
            "fonts": {"Noto Sans CJK JP": {
                "family": "Noto Sans CJK JP", "index": 0,
                "postScriptName": "NotoSansCJKjp-Regular", "sha256": "f" * 64,
            }},
        },
        "strictEnvironment": True, "mode": "proof", "theme": "sumikei",
        "externalRequests": [], "pageErrors": [],
        "cases": [{
            "id": "sequence", "sourceSHA256": "c" * 64,
            "papers": {paper: {
                "ok": True, "fits": True, "sourcePreserved": True,
                "diagnostics": [], "minPt": 12.0, "widthPt": 200.0,
                "heightPt": 400.0, "missing": [], "outside": [], "broken": [],
            } for paper in ("A4", "A5")},
        }],
    }


def pair():
    before = fixture()
    after = deepcopy(before)
    after.update(version="0.1.0-rc.28", coreSHA256="b" * 64)
    return before, after


class CatalogueComparisonTests(unittest.TestCase):
    def test_identical_outcomes_pass_across_different_versions_and_cores(self):
        before, after = pair()
        report = compare_catalogues(before, after)
        self.assertTrue(report["passed"])
        self.assertEqual(report["counts"]["sharedConditions"], 2)
        self.assertEqual(report["regressions"], [])

    def test_retained_known_diagnostics_do_not_count_as_new_failures(self):
        before, after = pair()
        for record in (before, after):
            record["cases"][0]["papers"]["A5"] = {
                "ok": False, "sourcePreserved": True,
                "diagnostics": [{"code": "paper.overflow", "path": "paper", "message": "Known limit"}],
            }
        after["cases"][0]["papers"]["A5"]["diagnostics"][0]["message"] = "The known limit, reworded"
        report = compare_catalogues(before, after)
        self.assertTrue(report["passed"])
        self.assertEqual(report["counts"]["retainedDiagnosticConditions"], 1)

    def test_success_to_failure_and_new_warning_are_reported(self):
        before, after = pair()
        after["cases"][0]["papers"]["A5"] = {
            "ok": False, "sourcePreserved": True,
            "diagnostics": [{"code": "paper.overflow", "path": "paper"}],
        }
        report = compare_catalogues(before, after)
        kinds = {row["kind"] for row in report["regressions"]}
        self.assertFalse(report["passed"])
        self.assertIn("drawing-failed", kinds)
        self.assertIn("new-diagnostics", kinds)

    def test_new_diagnostics_keep_multiplicity_but_ignore_wording(self):
        before, after = pair()
        diagnostic = {"code": "native-label-readability", "path": "source", "message": "old"}
        before["cases"][0]["papers"]["A5"]["diagnostics"] = [diagnostic]
        after["cases"][0]["papers"]["A5"]["diagnostics"] = [diagnostic, {**diagnostic, "message": "second"}]
        report = compare_catalogues(before, after)
        added = next(row for row in report["regressions"] if row["kind"] == "new-diagnostics")
        self.assertEqual(added["added"], [{"code": "native-label-readability", "path": "source", "count": 1}])

    def test_new_missing_outside_broken_and_lost_fit_are_regressions(self):
        before, after = pair()
        changed = after["cases"][0]["papers"]["A5"]
        changed.update(fits=False, missing=["Order"], outside=["Result"], broken=["marker-2"])
        report = compare_catalogues(before, after)
        self.assertEqual({row["kind"] for row in report["regressions"]}, {
            "paper-fit-lost", "new-missing", "new-outside", "new-broken",
        })

    def test_retained_nonempty_geometry_findings_do_not_become_new_findings(self):
        before, after = pair()
        for record in (before, after):
            record["cases"][0]["papers"]["A5"]["outside"] = ["known"]
        report = compare_catalogues(before, after)
        self.assertTrue(report["passed"])

    def test_font_tolerance_is_explicit_and_shrink_is_not_a_height_improvement(self):
        before, after = pair()
        changed = after["cases"][0]["papers"]["A5"]
        changed.update(minPt=11.97, heightPt=300)
        self.assertTrue(compare_catalogues(before, after)["passed"])
        changed["minPt"] = 11.90
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertEqual(report["heightImprovements"], [])
        self.assertIn("minimum-font-reduced", {row["kind"] for row in report["regressions"]})

    def test_height_improvement_and_new_clean_pass_are_separate(self):
        before, after = pair()
        after["cases"][0]["papers"]["A4"]["heightPt"] = 300
        before["cases"][0]["papers"]["A5"] = {
            "ok": False, "sourcePreserved": True,
            "diagnostics": [{"code": "paper.overflow", "path": "paper"}],
        }
        report = compare_catalogues(before, after)
        self.assertTrue(report["passed"])
        self.assertEqual(report["heightImprovements"][0]["savedPt"], 100)
        self.assertEqual(report["newPasses"][0]["paper"], "A5")

    def test_changed_source_is_not_reported_as_a_renderer_improvement(self):
        before, after = pair()
        after["cases"][0]["sourceSHA256"] = "d" * 64
        after["cases"][0]["papers"]["A5"]["heightPt"] = 100
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertTrue(report["validationErrors"])
        self.assertEqual(report["heightImprovements"], [])

    def test_reduced_anchor_coverage_is_not_a_comparable_render(self):
        before, after = pair()
        before["cases"][0]["anchors"] = ["check", "complete"]
        after["cases"][0]["anchors"] = ["check"]
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertFalse(report["comparable"])
        self.assertIn("anchors", " ".join(report["validationErrors"]))
        self.assertEqual(report["counts"]["sharedConditions"], 0)
        after["cases"][0]["anchors"] = ["check", "complete"]
        self.assertTrue(compare_catalogues(before, after)["passed"])

    def test_environment_or_request_mismatch_is_not_comparable(self):
        for change in (
            lambda r: r["browser"].update(chromium="159.0.0.0"),
            lambda r: r["browser"]["fonts"]["Noto Sans CJK JP"].update(sha256="e" * 64),
            lambda r: r.update(mode="view"),
            lambda r: r.update(theme="shoseki"),
        ):
            before, after = pair(); change(after)
            report = compare_catalogues(before, after)
            self.assertFalse(report["comparable"])
            self.assertFalse(report["passed"])
            self.assertEqual(report["heightImprovements"], [])

    def test_font_cache_filename_does_not_change_font_identity(self):
        before, after = pair()
        before["browser"]["fonts"]["Noto Sans CJK JP"]["filename"] = "original.ttc"
        after["browser"]["fonts"]["Noto Sans CJK JP"]["filename"] = "copied.ttc"
        self.assertTrue(compare_catalogues(before, after)["passed"])

    def test_known_overflow_still_reports_new_missing_text_in_its_inspection(self):
        before, after = pair()
        for record in (before, after):
            inspected = record["cases"][0]["papers"]["A5"]
            inspected["fits"] = False
            record["cases"][0]["papers"]["A5"] = {
                "ok": False, "sourcePreserved": True,
                "diagnostics": [{"code": "paper.overflow", "path": "paper"}],
                "overflowInspection": inspected,
            }
        after["cases"][0]["papers"]["A5"]["overflowInspection"]["missing"] = ["label"]
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertEqual(report["regressions"], [{
            "id": "sequence", "paper": "A5", "context": "overflow-inspection",
            "kind": "new-missing", "added": ["label"],
        }])

    def test_retained_failure_cannot_drop_its_overflow_inspection(self):
        before, after = pair()
        inspected = deepcopy(before["cases"][0]["papers"]["A5"])
        for record in (before, after):
            record["cases"][0]["papers"]["A5"] = {
                "ok": False, "sourcePreserved": True,
                "diagnostics": [{"code": "paper.overflow", "path": "paper"}],
            }
        before["cases"][0]["papers"]["A5"]["overflowInspection"] = inspected
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertFalse(report["comparable"])
        self.assertIn("overflowInspection", " ".join(report["validationErrors"]))
        # A newly successful proof no longer needs a separate overflow view.
        after["cases"][0]["papers"]["A5"] = deepcopy(inspected)
        report = compare_catalogues(before, after)
        self.assertTrue(report["passed"])
        self.assertEqual(report["newPasses"], [{"id": "sequence", "paper": "A5"}])

    def test_duplicate_removed_and_new_ids_are_distinguished(self):
        before, after = pair()
        after["cases"].append(deepcopy(after["cases"][0]))
        self.assertFalse(compare_catalogues(before, after)["passed"])
        before, after = pair()
        after["cases"][0]["id"] = "replacement"
        report = compare_catalogues(before, after)
        self.assertFalse(report["passed"])
        self.assertEqual(report["removedIds"], ["sequence"])
        self.assertEqual(report["addedIds"], ["replacement"])
        before, after = pair()
        extra = deepcopy(after["cases"][0]); extra["id"] = "new-case"
        after["cases"].append(extra)
        self.assertTrue(compare_catalogues(before, after)["passed"])

    def test_missing_paper_or_measurement_cannot_silently_pass(self):
        before, after = pair()
        del after["cases"][0]["papers"]["A5"]
        self.assertFalse(compare_catalogues(before, after)["passed"])
        before, after = pair()
        del after["cases"][0]["papers"]["A5"]["minPt"]
        self.assertFalse(compare_catalogues(before, after)["passed"])

    def test_nonfinite_and_boolean_measurements_are_rejected(self):
        for invalid in (float("nan"), float("inf"), True, -1):
            before, after = pair()
            after["cases"][0]["papers"]["A5"]["minPt"] = invalid
            self.assertFalse(compare_catalogues(before, after)["passed"])

    def test_record_identity_and_external_activity_are_validated(self):
        for change in (
            lambda r: r.pop("version"),
            lambda r: r.update(coreSHA256="wrong"),
            lambda r: r.update(pageErrors=["uncaught exception"]),
            lambda r: r.update(externalRequests=["https://example.invalid/font"]),
            lambda r: r["cases"][0]["papers"]["A5"].update(sourcePreserved=False),
        ):
            before, after = pair(); change(after)
            self.assertFalse(compare_catalogues(before, after)["passed"])

    def test_expected_versions_and_bundle_hashes_reject_stale_records(self):
        before, after = pair()
        report = compare_catalogues(before, after,
            before_version="0.1.0-rc.27", after_version="0.1.0-rc.28",
            before_core="a" * 64, after_core="b" * 64)
        self.assertTrue(report["passed"])
        for expected in ({"after_version": "0.1.0-rc.29"}, {"after_core": "e" * 64}):
            self.assertFalse(compare_catalogues(before, after, **expected)["passed"])


if __name__ == "__main__":
    unittest.main()
