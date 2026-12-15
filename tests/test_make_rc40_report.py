"""RC40 reports require frozen complete acceptance and saved role-specific facts."""

from copy import deepcopy
from hashlib import sha256
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc40_report as report
from verify_frozen_acceptance import source_inputs


def er_row():
    floors = [dict(text=role, role=role, fontPt=size)
              for role, size in (("body", 8.4), ("heading", 9), ("relationship", 7.8))]
    padding = dict(complete=True, minimumClearancePt=dict(left=.14, right=.2, top=1.99, bottom=2.1),
                   minimumTitleClearancePt=dict(left=20, right=20, top=2, bottom=2))
    return dict(native=dict(sourceDirection="LR", selectedDirection="LR"),
                textFloors=deepcopy(floors), reopenedTextFloors=deepcopy(floors),
                padding=deepcopy(padding), reopenedPadding=deepcopy(padding),
                reopenedTables=dict(tables=[dict(rows=[dict(cells=[
                    dict(kind="attribute-comment", lines=["Complete", "comment", "rows"]),
                ])])]))


def rank_row(count=4):
    row = er_row()
    row.update(rankWidthCount=count, fourTableCount=count,
               reopenedTables=dict(tables=[dict(name=name) for name in ("ACCOUNT", "LEDGER", "ARCHIVE", "REVIEW")]))
    return row


def plain_branch_row(count=3):
    row = er_row()
    row.update(plainBranchCount=count,
               reopenedTables=dict(tables=[dict(name=name) for name in ("OPERATOR", "AUDIT_EVENT", "DOCUMENT")]))
    return row


class FrozenReportTests(unittest.TestCase):
    def test_shared_specimen_titles_do_not_claim_a_single_paper(self):
        # These titles head both proof books, including the retained overflow pages.
        # The current paper badge and the per-paper notes supply the actual outcome.
        for specimen in report.SPECS:
            with self.subTest(specimen=specimen["id"]):
                sizes = set(re.findall(r"\bA[45]\b", specimen["title"]))
                self.assertTrue(not sizes or sizes == set(report.PAPERS), specimen["title"])

    def test_focused_or_partial_success_cannot_create_a_report(self):
        identities = dict(kind="rc40-browser-acceptance", version=report.VERSION,
                          baselineVersion=report.BASELINE_VERSION, baselineCoreSHA256=report.BASELINE_CORE,
                          passed=True, completeAcceptance=True, fullAcceptanceRequested=True,
                          status="passed", macosWKWebViewChecked=False, physicalPrinterChecked=False)
        for bad in (dict(kind="sequence-same-row-headings", passed=True),
                    identities | dict(completeAcceptance=False),
                    identities | dict(fullAcceptanceRequested=False)):
            with self.subTest(receipt=bad), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                evidence = root / "evidence"
                evidence.mkdir()
                (evidence / "acceptance.json").write_text(json.dumps(bad))
                output = root / "report"
                with patch.object(report, "make_pdfs") as pdf, self.assertRaises(ValueError):
                    report.build_report(evidence, output, with_pdf=True)
                self.assertFalse(output.exists())
                pdf.assert_not_called()

    def test_report_source_and_every_shared_dependency_must_be_frozen(self):
        hashes = {name: report.digest(report.ROOT / name)
                  for name in (report.GENERATOR, *report.GENERATOR_DEPENDENCIES)}
        self.assertEqual(set(report.bind_report_source(dict(inputSHA256=hashes))),
                         set(report.GENERATOR_DEPENDENCIES))
        for name in hashes:
            with self.subTest(changed=name), self.assertRaises(ValueError):
                report.bind_report_source(dict(inputSHA256=hashes | {name: "0" * 64}))

    def test_complete_verification_uses_rc40_and_requires_the_full_plan_and_source_commit(self):
        receipt = dict(steps=[{}] * 86, sourceCommit="1" * 40)
        with patch.object(report, "verify_acceptance", return_value=receipt) as verify, \
                patch.object(report, "bind_report_source", return_value={}) as bind:
            self.assertEqual(report.accepted_report_inputs(Path("evidence")), (receipt, {}))
            verify.assert_called_once_with(Path("evidence"), release=report.release)
            bind.assert_called_once_with(receipt)
        for bad in (receipt | dict(steps=[{}] * 66), receipt | dict(steps=[{}] * 76),
                    receipt | dict(steps=[{}] * 78), receipt | dict(steps=[{}] * 82), receipt | dict(steps=[{}] * 83),
                    receipt | dict(sourceCommit="main"), receipt | dict(sourceCommit=None)):
            with self.subTest(receipt=bad), patch.object(report, "verify_acceptance", return_value=bad), \
                    patch.object(report, "bind_report_source") as bind, self.assertRaises(ValueError):
                report.accepted_report_inputs(Path("evidence"))
            bind.assert_not_called()

    def test_full_stage_count_cannot_hide_an_omitted_family_or_representative(self):
        receipt = dict(steps=[{}] * 86, sourceCommit="1" * 40)
        for family in report.REPORT_FAMILIES:
            incomplete_plan = tuple(stage for stage in report.release.NEW_FOCUSED_STAGES if stage[0] != family)
            incomplete_specs = tuple(spec for spec in report.SPECS if spec["family"] != family)
            for target, name, value in ((report.release, "NEW_FOCUSED_STAGES", incomplete_plan),
                                        (report, "SPECS", incomplete_specs)):
                with self.subTest(family=family, omitted=name), patch.object(target, name, value), \
                        patch.object(report, "verify_acceptance", return_value=receipt), \
                        patch.object(report, "bind_report_source") as bind, \
                        self.assertRaisesRegex(ValueError, "all ten"):
                    report.accepted_report_inputs(Path("evidence"))
                bind.assert_not_called()

    def test_report_and_tests_are_in_both_frozen_source_inventories(self):
        required = {report.GENERATOR, "tests/test_make_rc40_report.py", *report.GENERATOR_DEPENDENCIES}
        self.assertLessEqual(required, set(report.release.source_input_paths()))
        self.assertLessEqual(required, set(source_inputs(report.ROOT, release=report.release)))

    def test_symlinked_output_cannot_write_into_the_source_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            alias = Path(temp) / "checkout"
            alias.symlink_to(report.ROOT, target_is_directory=True)
            with patch.object(report, "accepted_report_inputs") as verify, self.assertRaisesRegex(ValueError, "source checkout"):
                report.build_report(Path(temp) / "evidence", alias / "uncreated-review-output")
            verify.assert_not_called()

    def test_reader_links_use_the_accepted_commit_and_local_receipt(self):
        receipt = dict(steps=[{}] * 86, sourceCommit="a" * 40, coreSHA256="b" * 64)
        comparison = dict(counts=dict(sharedDocuments=360, sharedConditions=720,
                                     retainedDiagnosticConditions=20), regressions=[], newPasses=[])
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(report, "checked_json", return_value=comparison), \
                patch.object(report, "remaining_controls", return_value=""), \
                patch.object(report, "font_css", return_value=""):
            output = Path(temp)
            report.make_reader(Path("/unused-evidence"), output, receipt, [], {}, False)
            html = (output / "index.html").read_text()
        prefix = "https://github.com/surimono-app/zugumi/blob/" + receipt["sourceCommit"]
        self.assertIn('href="' + prefix + '/docs/rc40-acceptance.md"', html)
        self.assertIn('href="' + prefix + '/examples/browser.html">Browser example source', html)
        self.assertIn('href="acceptance.json"', html)
        self.assertIn("PDF proof books were not requested", html)
        self.assertIn("Ten focused comparison families", html)
        self.assertIn("86 stages: 66 retained stages and twenty new focused stages", html)
        self.assertNotIn("/unused-evidence", html)
        self.assertNotIn("Offline playground", html)


class SelectedReportTests(unittest.TestCase):
    def test_remaining_overflow_text_does_not_attribute_protected_controls_to_the_new_allocation(self):
        def read(path):
            if path.parent.parent.name != "er-plain-branch-width":
                return dict(cases={})
            return dict(cases={name: dict(request=dict(paper=paper, fit="auto"), after=dict(fits=False))
                              for name, paper in (("long-word-A5-auto-8", "A5"),
                                                  ("authored-break-A4", "A4"),
                                                  ("extreme-chain-A5", "A5"))})
        with patch.object(report, "checked_json", side_effect=read):
            html = report.remaining_controls(Path("evidence"))
        self.assertEqual(html.count("bounded two-rank target"), len(report.ENGINES))
        self.assertEqual(html.count("protected drawing retains"), 2 * len(report.ENGINES))
        self.assertNotIn("allocation does not fit", html)

    def test_incremental_drawings_identify_the_unaccepted_checkpoint(self):
        for spec in report.SPECS:
            with self.subTest(specimen=spec["id"]):
                baseline = report.comparison_baseline(spec)
                if spec["family"] in report.release.FOCUSED_BASELINES:
                    role = report.release.FOCUSED_BASELINES[spec["family"]]
                    checkpoint = report.release.ADDITIONAL_BASELINES[role]
                    self.assertEqual(baseline["role"], "unaccepted-checkpoint")
                    self.assertEqual(baseline["sourceCommit"], checkpoint["sourceCommit"])
                    self.assertEqual(baseline["coreSHA256"], checkpoint["javascriptSHA256"]["zugumi.js"])
                    self.assertIn("unaccepted", baseline["label"])
                    self.assertNotEqual(baseline["label"], "RC39")
                else:
                    self.assertEqual(baseline["role"], "previous-release")
                    self.assertEqual(baseline["label"], "RC39")
                    self.assertEqual(baseline["coreSHA256"], report.BASELINE_CORE)

    def test_exact_representatives_cover_each_new_family_in_both_papers(self):
        self.assertEqual({spec["family"] for spec in report.SPECS}, set(report.REPORT_FAMILIES))
        self.assertEqual(set(report.REPORT_FAMILIES), set(report.FEATURE_PRODUCERS) | {"er-rank-width", "er-plain-branch-width", "sequence-critical-activation-clearance", "er-compound-branch", "er-staggered-branch"})
        self.assertNotIn("er-rank-width", report.FEATURE_PRODUCERS)
        self.assertEqual(len(report.SPECS), 20)
        self.assertEqual({spec["case"] for spec in report.SPECS if spec["family"] == "er-rank-width"},
                         {"long-word-{paper}-auto-8", "long-word-{paper}-auto-10"})
        self.assertEqual({spec["case"] for spec in report.SPECS if spec["family"] == "er-compound-branch"},
                         {"compound-{paper}-auto-8", "compound-{paper}-auto-10"})
        self.assertLessEqual({name + "-sumikei-{paper}-auto" for name in
                             ("nested-triple-control", "critical-narrow-control", "nested-caption-control")},
                            {spec["case"] for spec in report.SPECS})
        for spec in report.SPECS:
            for paper in report.PAPERS:
                with self.subTest(family=spec["family"], paper=paper):
                    source = (report.ROOT / spec["source"]).read_bytes()
                    pair = dict(request=report.selected_request(spec, paper), source=source.decode(),
                                sourceFile=spec["source"], sourceSHA256=sha256(source).hexdigest())
                    record = dict(cases={spec["case"].format(paper=paper): pair})
                    self.assertIs(report.selected_case(spec, paper, record), pair)
                    self.assertEqual(pair["request"]["paper"], paper)
                    for field, value in (("source", source.decode() + "\n"), ("sourceSHA256", "0" * 64),
                                         ("sourceFile", "fixtures/another.mmd"), ("request", {})):
                        with self.subTest(changed=field), self.assertRaises(ValueError):
                            report.selected_case(spec, paper, dict(cases={
                                spec["case"].format(paper=paper): pair | {field: value}}))

    def test_er_role_floors_and_horizontal_vertical_gutters_are_separate(self):
        minimum, measured = report.selected_measurements(dict(family="er-comment-density"), er_row())
        self.assertEqual(minimum, 7.8)
        self.assertEqual(measured["minimumTypeByRolePt"], dict(body=8.4, heading=9, relationship=7.8))
        self.assertEqual(measured["minimumVerticalClearancePt"], 1.99)
        self.assertEqual(measured["minimumHorizontalClearancePt"], .14)
        self.assertEqual(measured["maximumCommentRows"], 3)
        caption = report.measurement_text(dict(measurements=measured))
        for text in ("body 8.400 pt", "relationship 7.800 pt", "vertical gutter 1.990 pt", "horizontal gutter 0.140 pt"):
            self.assertIn(text, caption)

    def test_saved_type_and_gutter_measurements_cannot_be_missing_or_diverge(self):
        mutations = (
            lambda row: row["reopenedTextFloors"].pop(),
            lambda row: row["reopenedTextFloors"][0].update(fontPt=float("nan")),
            lambda row: row["reopenedTextFloors"][0].update(fontPt=True),
            lambda row: row["reopenedTextFloors"][0].update(fontPt=8),
            lambda row: row["reopenedTextFloors"][0].update(text="Different content"),
            lambda row: row["reopenedPadding"]["minimumClearancePt"].pop("right"),
            lambda row: row["reopenedPadding"]["minimumClearancePt"].update(left=1),
            lambda row: row["padding"].update(complete=False),
            lambda row: row["reopenedPadding"].update(complete=False),
        )
        for family, make_row in (("er-comment-density", er_row), ("er-rank-width", rank_row),
                                ("er-plain-branch-width", plain_branch_row), ("er-compound-branch", plain_branch_row)):
            for index, mutate in enumerate(mutations):
                with self.subTest(family=family, mutation=index), self.assertRaises(ValueError):
                    row = make_row()
                    mutate(row)
                    report.selected_measurements(dict(family=family), row)

    def test_rank_allocation_reports_actual_tables_and_saved_gutters_separately_from_width_bounds(self):
        for count in (0, 4):
            with self.subTest(allocated=count):
                minimum, measured = report.selected_measurements(dict(family="er-rank-width"), rank_row(count))
                self.assertEqual(minimum, 7.8)
                self.assertEqual(measured["rankWidthTables"], count)
                self.assertEqual(measured["minimumVerticalClearancePt"], 1.99)
                self.assertEqual(measured["minimumHorizontalClearancePt"], .14)
                self.assertNotIn("widthConstraint", measured)
                text = report.measurement_text(dict(measurements=measured))
                self.assertIn(f"Rank-width allocation {count} tables", text)
                self.assertIn("saved vertical gutter 1.990 pt", text)
                self.assertIn("saved horizontal gutter 0.140 pt", text)
                self.assertNotIn("impossibility", text)
        mutations = (
            lambda row: row.pop("rankWidthCount"),
            lambda row: row.update(rankWidthCount=True),
            lambda row: row.update(rankWidthCount=-1),
            lambda row: row.update(rankWidthCount=2),
            lambda row: row.update(fourTableCount=3),
            lambda row: row["reopenedTables"]["tables"].pop(),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(mutation=index), self.assertRaises(ValueError):
                row = rank_row()
                mutate(row)
                report.selected_measurements(dict(family="er-rank-width"), row)

    def test_three_table_allocation_requires_the_whole_branch(self):
        for family in ("er-plain-branch-width", "er-compound-branch"):
            for count in (0, 3):
                _, measured = report.selected_measurements(dict(family=family), plain_branch_row(count))
                self.assertEqual(measured["plainBranchTables"], count)
                self.assertEqual(measured["rankWidthTables"], count)
                self.assertNotIn("widthConstraint", measured)
                if family == "er-compound-branch":
                    self.assertEqual(measured["compoundKeyTables"], count)
                    self.assertIn(f"Compound-key stacked allocation {count} tables",
                                  report.measurement_text(dict(measurements=measured)))
            for mutate in (lambda row: row.pop("plainBranchCount"),
                           lambda row: row.update(plainBranchCount=True),
                           lambda row: row.update(plainBranchCount=2),
                           lambda row: row["reopenedTables"]["tables"].pop()):
                with self.subTest(family=family), self.assertRaisesRegex(ValueError, "three-table allocation"):
                    row = plain_branch_row()
                    mutate(row)
                    report.selected_measurements(dict(family=family), row)

    def test_staggered_report_distinguishes_its_layout_from_the_refused_rank_attempt(self):
        for count in (0, 3):
            row = plain_branch_row()
            row["staggeredBranchCount"] = count
            row["native"]["trials"] = [dict(strategy="wrapped", erWidthBudget=dict(
                scope="refused-stacked-record-trial", model="separate-horizontal-ranks", units="pt",
                requestedMinFontSizePt=8, measuredMinBodyPt=9, availableWidthPt=334,
                requiredWidthPt=429, shortfallPt=95))]
            _, measured = report.selected_measurements(dict(family="er-staggered-branch"), row)
            text = report.measurement_text(dict(measurements=measured))
            self.assertIn(f"Explicit staggered allocation {count} tables", text)
            self.assertIn("Refused separate-rank wrapped attempt", text)
            self.assertIn("measured body 9.00 pt, requested floor 8 pt", text)
            self.assertNotIn("widthConstraint", measured)
        for count in (None, True, 1, 2, 4):
            row=plain_branch_row(); row["staggeredBranchCount"]=count
            with self.subTest(count=count), self.assertRaisesRegex(ValueError,"staggered allocation"):
                report.selected_measurements(dict(family="er-staggered-branch"),row)

    def test_critical_specimen_preserves_condition_and_background_on_both_papers(self):
        spec = next(item for item in report.SPECS if item["id"] == "critical-activation-clearance")
        self.assertIn("A4 and A5", spec["note"])
        self.assertIn("condition and its paper background remain unchanged", spec["note"])
        self.assertNotIn("A5 and protected requests retain", spec["note"])

    def test_critical_contact_count_remains_separate_from_caption_clearance(self):
        contacts = [dict(tab="critical", event="activation", kind="keyword"),
                    dict(tab="critical", event="activation", kind="outline")]
        row = dict(savedAudit=dict(complete=True, wordSplits=0), minPaintPt=9,
                   messageInkContacts=[], allCaptionContacts=[], fragmentTabInsetPt=3,
                   savedBoxAudit=dict(fragmentTabInsetPt=3),
                   tabEventContacts=contacts, reopenedTabEventContacts=deepcopy(contacts))
        _, measured = report.selected_measurements(dict(family="sequence-critical-activation-clearance"), row)
        self.assertEqual(measured["captionContacts"], 0)
        self.assertEqual(measured["tabEventContacts"], 2)
        self.assertIn("Keyword-tab/event contacts 2", report.measurement_text(dict(measurements=measured)))
        row["reopenedTabEventContacts"] = []
        with self.assertRaisesRegex(ValueError, "critical-tab event contacts"):
            report.selected_measurements(dict(family="sequence-critical-activation-clearance"), row)

    def test_focused_summary_includes_rank_receipts_and_joint_header_controls(self):
        def read(path):
            family = path.parent.parent.name
            return dict(cases={"a": {}, "b": {}}, directControls={"a": {}, "b": {}},
                        jointDirectControls={"j1": {}, "j2": {}, "j3": {}} if family == "sequence-nested-keyword-tabs" else {},
                        flowControls={"f1": {}, "f2": {}, "f3": {}} if family == "er-compound-branch" else {},
                        directControlsCompact={"c1": {}, "c2": {}} if family == "sequence-critical-activation-clearance" else {})
        with patch.object(report, "checked_json", side_effect=read), patch.object(report, "digest", return_value="a" * 64):
            focused = report.focused_summary(Path("evidence"))
        for engine in report.ENGINES:
            self.assertEqual(set(focused[engine]), set(report.REPORT_FAMILIES))
            self.assertEqual(focused[engine]["er-rank-width"]["conditions"], 2)
            self.assertEqual(focused[engine]["er-rank-width"]["directControls"], 2)
            self.assertEqual(focused[engine]["sequence-nested-keyword-tabs"]["directControls"], 5)
            self.assertEqual(focused[engine]["er-compound-branch"]["directControls"], 5)
            self.assertEqual(focused[engine]["sequence-critical-activation-clearance"]["directControls"], 4)

    def test_saved_heading_rows_and_keyword_insets_must_match_live_values(self):
        headings = dict(applied=True, rows=[dict(lines=["Complete", "heading"])])
        row = dict(savedAudit=dict(complete=True, wordSplits=0), minPaintPt=9,
                   messageInkContacts=[], allCaptionContacts=[], headings=deepcopy(headings),
                   reopenedHeadings=deepcopy(headings), fragmentTabInsetPt=3,
                   savedBoxAudit=dict(fragmentTabInsetPt=3))
        _, measured = report.selected_measurements(dict(family="sequence-same-row-headings"), row)
        self.assertEqual(measured["maximumHeadingRows"], 2)
        self.assertEqual(measured["minimumTabInsetPt"], 3)
        caption = report.measurement_text(dict(measurements=measured))
        self.assertIn("Maximum participant heading rows 2", caption)
        self.assertIn("Keyword-tab inset 3.000 pt", caption)
        row["reopenedHeadings"]["applied"] = False
        with self.assertRaisesRegex(ValueError, "Saved participant headings"):
            report.selected_measurements(dict(family="sequence-same-row-headings"), row)
        row.update(fragmentTabInsetPt=3, savedBoxAudit=dict(fragmentTabInsetPt=3))
        _, measured = report.selected_measurements(dict(family="sequence-nested-keyword-tabs"), row)
        self.assertEqual(measured["minimumTabInsetPt"], 3)
        row["savedBoxAudit"]["fragmentTabInsetPt"] = -2
        with self.assertRaisesRegex(ValueError, "Live and saved keyword insets"):
            report.selected_measurements(dict(family="sequence-nested-keyword-tabs"), row)

    def test_width_bounds_remain_qualified_and_unknown_bounds_do_not_become_claims(self):
        row = er_row()
        row["widthConstraint"] = dict(status="not-proven", model="nonoverlapping-lr-ranks-at-requested-font-floor",
            minimumIdentifierWidthPt=None, availableWidthPt=334.488, requestedFontFloorPt=8)
        _, measured = report.selected_measurements(dict(family="er-authored-width-limits"), row)
        self.assertIn("No width impossibility has been established", report.measurement_text(dict(measurements=measured)))
        row["widthConstraint"].update(status="exceeds-page", minimumIdentifierWidthPt=855)
        _, measured = report.selected_measurements(dict(family="er-authored-width-limits"), row)
        self.assertIn("under the retained LR-rank model", report.measurement_text(dict(measurements=measured)))
        for bound in (None, 300, float("nan")):
            with self.subTest(bound=bound), self.assertRaises(ValueError):
                row["widthConstraint"]["minimumIdentifierWidthPt"] = bound
                report.selected_measurements(dict(family="er-authored-width-limits"), row)


if __name__ == "__main__":
    unittest.main()
