"""RC41 readers retain inherited evidence and require complete frozen acceptance."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc41_report as report
from print_layout_specimens import PAPER
from make_rc36_report import proof_content
from release_proofs import make_pdfs
from verify_frozen_acceptance import source_inputs


def receipt():
    return dict(steps=[{}] * 90, sourceCommit="a" * 40, coreSHA256="b" * 64,
                inputSHA256={"dist/index.js": "c" * 64})


def specimen_pair(spec, paper, engine="chromium"):
    name = spec["case"].format(paper=paper)
    source_file, request, expectation = report.continuation_conditions()[name]
    source = (report.ROOT / source_file).read_bytes()
    pair = dict(request=request, expectation=expectation, source=source.decode(),
                sourceFile=source_file, sourceSHA256=sha256(source).hexdigest())
    for phase in ("previous", "control", "after"):
        applied = phase == "after" and name.startswith("upper-") and (request["minFontSizePt"] == 10 or engine == "webkit")
        width, height = (320, 460) if applied else (700, 130)
        body = dict(zip(("widthPt", "heightPt"), ((value - 30) * 72 / 25.4 for value in PAPER[paper])))
        dimensions = dict(widthPt=width, heightPt=height)
        diagnostics = [dict(code="paper.overflow", path="paper." + key, actual=value, expected=body[key])
                       for key, value in dimensions.items() if value > body[key]]
        floors = [dict(role=role, text=role, fontPt=request["minFontSizePt"] - .0005)
                  for role in ("body", "heading", "relationship")]
        padding = dict(complete=True, minimumClearancePt=dict(left=2.4, right=2.4, top=2.4, bottom=2.4),
                       minimumTitleClearancePt=dict(left=3, right=3, top=3, bottom=3))
        pair[phase] = dict(ok=True, sourcePreserved=True, broken=[], sourceFile=source_file,
            sourceSHA256=pair["sourceSHA256"], request=request if phase == "after" else {**request, "erRankPolicy": "separate"},
            fits=not diagnostics, diagnostics=diagnostics, native=dict(sourceDirection="LR", selectedDirection="LR"),
            continuationCount=4 if applied else 0, reopenedContinuationCount=4 if applied else 0,
            reopenedTables=dict(tables=[dict(name=name) for name in ("ACCOUNT", "LEDGER", "ARCHIVE", "REVIEW")]),
            textFloors=deepcopy(floors), reopenedTextFloors=deepcopy(floors),
            padding=deepcopy(padding), reopenedPadding=deepcopy(padding), **dimensions)
    return pair


def write_evidence(root):
    for engine in report.ENGINES:
        directory = root / report.FAMILY / engine
        (directory / "svg").mkdir(parents=True)
        cases = {}
        for spec in report.NEW_SPECS:
            for paper in report.PAPERS:
                name = spec["case"].format(paper=paper)
                pair = specimen_pair(spec, paper, engine)
                for phase in ("previous", "control", "after"):
                    row = pair[phase]
                    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{row["widthPt"]}pt" '
                           f'height="{row["heightPt"]}pt" viewBox="0 0 {row["widthPt"]} {row["heightPt"]}">'
                           '<text x="4" y="14">Complete record</text></svg>')
                    path = directory / "svg" / f"{name}-{phase}.svg"
                    path.write_text(svg)
                    row.update(svgFile=path.relative_to(directory).as_posix(), svgSHA256=report.digest(path))
                cases[name] = pair
        record = dict(version=report.VERSION, baselineVersion=report.release.previous.VERSION,
            baselineAccepted=False, baselineSourceCommit=report.release.FROZEN_COMMIT,
            baselineCoreSHA256=report.release.FROZEN_JS["zugumi.js"],
            baselineModuleSHA256=report.release.FROZEN_JS["index.js"],
            coreSHA256=receipt()["coreSHA256"], moduleSHA256=receipt()["inputSHA256"]["dist/index.js"],
            browser=dict(engine=engine), cases=cases)
        (directory / f"{report.FAMILY}-{engine}.json").write_text(json.dumps(record))


class FrozenReportTests(unittest.TestCase):
    def test_focused_and_partial_receipts_never_create_output_or_invoke_pdf(self):
        base = dict(kind="rc41-browser-acceptance", version=report.VERSION,
            baselineVersion=report.BASELINE_VERSION, baselineCoreSHA256=report.BASELINE_CORE,
            passed=True, completeAcceptance=True, fullAcceptanceRequested=True, status="passed",
            macosWKWebViewChecked=False, physicalPrinterChecked=False)
        for bad in (dict(kind="er-staggered-continuation-comparison", passed=True),
                    base | dict(completeAcceptance=False), base | dict(fullAcceptanceRequested=False),
                    base | dict(status="paused"), base | dict(kind="rc40-browser-acceptance")):
            with self.subTest(receipt=bad), tempfile.TemporaryDirectory() as temp:
                evidence = Path(temp) / "evidence"
                evidence.mkdir()
                (evidence / "acceptance.json").write_text(json.dumps(bad))
                output = Path(temp) / "report"
                with patch.object(report, "select_drawings") as select, patch.object(report, "make_pdfs") as pdf, \
                        self.assertRaises(ValueError):
                    report.build_report(evidence, output, with_pdf=True)
                self.assertFalse(output.exists())
                select.assert_not_called()
                pdf.assert_not_called()

    def test_verifier_uses_rc41_and_all_ninety_stages_before_binding_report_source(self):
        valid = receipt()
        with patch.object(report, "verify_acceptance", return_value=valid) as verify, \
                patch.object(report, "bind_report_source", return_value={}) as bind:
            self.assertEqual(report.accepted_report_inputs(Path("evidence")), (valid, {}))
        verify.assert_called_once_with(Path("evidence"), release=report.release)
        bind.assert_called_once_with(valid)
        for changes in (dict(steps=[{}] * 86), dict(steps=[{}] * 89), dict(steps=[{}] * 91),
                        dict(steps=None), dict(sourceCommit="main"), dict(sourceCommit=None)):
            with self.subTest(changes=changes), patch.object(report, "verify_acceptance", return_value=valid | changes), \
                    patch.object(report, "bind_report_source") as bind, self.assertRaises(ValueError):
                report.accepted_report_inputs(Path("evidence"))
            bind.assert_not_called()

    def test_report_source_and_all_dependencies_must_exist_in_the_frozen_inputs(self):
        hashes = {name: report.digest(report.ROOT / name)
                  for name in (report.GENERATOR, *report.GENERATOR_DEPENDENCIES)}
        self.assertEqual(set(report.bind_report_source(dict(inputSHA256=hashes))), set(report.GENERATOR_DEPENDENCIES))
        for name in hashes:
            for missing in (False, True):
                changed = dict(hashes)
                if missing:
                    changed.pop(name)
                else:
                    changed[name] = "0" * 64
                with self.subTest(name=name, missing=missing), self.assertRaises(ValueError):
                    report.bind_report_source(dict(inputSHA256=changed))
        with self.assertRaisesRegex(ValueError, "Frozen report inputs"):
            report.bind_report_source({})

    def test_report_and_tests_are_present_in_both_frozen_source_inventories(self):
        required = {report.GENERATOR, "tests/test_make_rc41_report.py", *report.GENERATOR_DEPENDENCIES}
        self.assertLessEqual(required, set(report.release.source_input_paths()))
        self.assertLessEqual(required, set(source_inputs(report.ROOT, release=report.release)))

    def test_missing_specimens_cannot_hide_behind_the_stage_count(self):
        for specs in (report.SPECS[1:], report.SPECS[:-1], (*report.SPECS[:-1], report.SPECS[0])):
            with patch.object(report, "SPECS", specs), patch.object(report, "verify_acceptance", return_value=receipt()), \
                    patch.object(report, "bind_report_source") as bind, self.assertRaisesRegex(ValueError, "twenty specimens"):
                report.accepted_report_inputs(Path("evidence"))
            bind.assert_not_called()

    def test_output_cannot_enter_checkout_or_frozen_evidence_through_a_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            evidence = base / "evidence"
            evidence.mkdir()
            (base / "checkout").symlink_to(report.ROOT, target_is_directory=True)
            (base / "alias").symlink_to(evidence, target_is_directory=True)
            for output in (base / "checkout" / "uncreated-report", base / "alias" / "report"):
                with self.subTest(output=output), patch.object(report, "accepted_report_inputs") as verify, \
                        self.assertRaises(ValueError):
                    report.build_report(evidence, output)
                verify.assert_not_called()

    def test_pdf_delegation_requires_both_complete_books_and_rechecks_the_freeze(self):
        self.assertIs(report.make_pdfs, make_pdfs)
        comparisons = {role: {engine: dict(counts=dict(sharedConditions=720, retainedDiagnosticConditions=0),
                                          regressions=[], newPasses=[])
                             for engine in report.ENGINES}
                       for role in ("accepted RC39", "frozen RC40 (unaccepted)")}
        selected = [dict(id=spec["id"]) for spec in report.SPECS]
        for mode in ("complete", "missing-pages", "source-changed"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                evidence, output = Path(temp) / "evidence", Path(temp) / "report"
                evidence.mkdir()
                (evidence / "acceptance.json").write_text(json.dumps(receipt()))
                for engine in report.ENGINES:
                    for prefix in ("", "rc40-"):
                        (evidence / f"{prefix}catalogue-comparison-{engine}.json").write_text("{}")
                books = {paper: dict(pageCount=46 if mode != "missing-pages" else 45) for paper in report.PAPERS}
                results = [(receipt(), {}), ValueError("Frozen source changed") if mode == "source-changed" else (receipt(), {})]
                with patch.object(report, "accepted_report_inputs", side_effect=results) as verify, \
                        patch.object(report, "select_drawings", return_value=selected), \
                        patch.object(report, "focused_summary", return_value={}), \
                        patch.object(report, "make_reader", return_value=comparisons), \
                        patch.object(report, "make_pdfs", return_value=books) as pdf:
                    if mode == "complete":
                        result = report.build_report(evidence, output, with_pdf=True)
                        self.assertEqual(result["expectedProofPages"], 92)
                        self.assertEqual(result["acceptedStageCount"], 90)
                        self.assertTrue((output / "report.json").exists())
                    else:
                        with self.assertRaisesRegex(ValueError, "92 pages" if mode == "missing-pages" else "source changed"):
                            report.build_report(evidence, output, with_pdf=True)
                        self.assertFalse((output / "report.json").exists())
                pdf.assert_called_once_with(output, selected, receipt()["coreSHA256"], release_name="rc41", version=report.VERSION)
                self.assertEqual(verify.call_count, 1 if mode == "missing-pages" else 2)


class RepresentativeTests(unittest.TestCase):
    def test_selection_retains_all_twenty_and_declares_exactly_ninety_two_proof_pages(self):
        self.assertEqual(report.SPECS[:20], report.retained.SPECS)
        self.assertEqual(len(report.SPECS), 23)
        self.assertEqual({item["case"] for item in report.NEW_SPECS},
                         {"upper-{paper}-10", "upper-{paper}-8", "lower-{paper}-10"})
        self.assertEqual(len(report.SPECS) * len(report.ENGINES) * len(report.PAPERS), 92)
        for spec in report.SPECS[:20]:
            self.assertEqual(report.comparison_baseline(spec), report.retained.comparison_baseline(spec))
        for spec in report.NEW_SPECS:
            baseline = report.comparison_baseline(spec)
            self.assertEqual(baseline["role"], "unaccepted-checkpoint")
            self.assertEqual(baseline["sourceCommit"], report.release.FROZEN_COMMIT)
            self.assertEqual(baseline["coreSHA256"], report.release.FROZEN_JS["zugumi.js"])
            self.assertIn("unaccepted", baseline["label"])

    def test_exact_new_conditions_and_source_cannot_be_substituted(self):
        for spec in report.NEW_SPECS:
            for paper in report.PAPERS:
                key = spec["case"].format(paper=paper)
                pair = specimen_pair(spec, paper)
                self.assertIs(report.selected_case(spec, paper, dict(cases={key: pair})), pair)
                mutations = (lambda p: p.update(request={**p["request"], "minFontSizePt": 9}),
                             lambda p: p.update(expectation="unsupported"),
                             lambda p: p.update(source=p["source"] + "\n"),
                             lambda p: p.update(sourceSHA256="0" * 64),
                             lambda p: p.update(sourceFile="fixtures/another.mmd"),
                             lambda p: p.pop("control"))
                for index, mutate in enumerate(mutations):
                    altered = deepcopy(pair)
                    mutate(altered)
                    with self.subTest(case=key, mutation=index), self.assertRaises(ValueError):
                        report.selected_case(spec, paper, dict(cases={key: altered}))
                with self.assertRaisesRegex(ValueError, "missing"):
                    report.selected_case(spec, paper, dict(cases={key + "-other": pair}))

    def test_saved_type_gutters_and_complete_four_table_count_are_required(self):
        spec = report.NEW_SPECS[0]
        pair = specimen_pair(spec, "A5")
        row = pair["after"]
        minimum, measured = report.selected_measurements(row, pair["request"])
        self.assertAlmostEqual(minimum, 9.9995)
        self.assertEqual(measured["continuationTables"], 4)
        self.assertEqual(measured["minimumVerticalClearancePt"], 2.4)
        for mutate in (lambda r: r.update(continuationCount=True), lambda r: r.update(continuationCount=3),
                       lambda r: r.update(reopenedContinuationCount=0),
                       lambda r: r["reopenedTables"]["tables"].pop(),
                       lambda r: r["native"].update(selectedDirection="TB"),
                       lambda r: r["reopenedTextFloors"][0].update(fontPt=float("nan")),
                       lambda r: r["reopenedPadding"].update(complete=False)):
            altered = deepcopy(row)
            mutate(altered)
            with self.assertRaises(ValueError):
                report.selected_measurements(altered, pair["request"])
        for floors in ("textFloors", "reopenedTextFloors"):
            row[floors][0]["fontPt"] = 8
        with self.assertRaisesRegex(ValueError, "type floor"):
            report.selected_measurements(row, pair["request"])

    def test_three_phases_engine_difference_and_refusal_keep_physical_dimensions(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            evidence, output = base / "evidence", base / "report"
            write_evidence(evidence)
            (output / "figures").mkdir(parents=True)
            with patch.object(report, "embed_drawing", side_effect=lambda raw, dimensions: raw):
                selected = report.select_continuation_drawings(evidence, output, receipt())
            self.assertEqual(len(selected), 3)
            self.assertEqual(len(list((output / "figures").glob("*.svg"))), 36)
            for item in selected:
                for engine in report.ENGINES:
                    for paper in report.PAPERS:
                        phases = item["browsers"][engine][paper]
                        self.assertEqual(set(phases), {"previous", "control", "after"})
                        self.assertEqual(phases["previous"]["version"], "0.1.0-rc.40")
                        self.assertEqual(phases["control"]["version"], report.VERSION)
                        self.assertEqual(phases["control"]["request"]["erRankPolicy"], "separate")
                        self.assertEqual(phases["after"]["request"]["erRankPolicy"], "staggered-continuation")
                        self.assertEqual(phases["previous"]["widthPt"], 700)
                        self.assertIn('width="700pt"', (output / phases["previous"]["file"]).read_text())
            upper8 = selected[1]["browsers"]
            self.assertFalse(upper8["chromium"]["A5"]["after"]["fits"])
            self.assertTrue(upper8["webkit"]["A5"]["after"]["fits"])
            lower = selected[2]["browsers"]
            for engine in report.ENGINES:
                self.assertFalse(lower[engine]["A5"]["after"]["fits"])
                self.assertEqual(lower[engine]["A5"]["after"]["measurements"]["continuationTables"], 0)
                content, drawing = proof_content(output, "A5", lower[engine]["A5"]["after"])
                self.assertIsNone(drawing)
                self.assertIn("Paper limit retained", content)
                self.assertNotIn("<svg", content)

    def test_bad_checkpoint_candidate_or_saved_svg_is_rejected(self):
        changes = (dict(baselineAccepted=True), dict(baselineSourceCommit="0" * 40),
                   dict(baselineCoreSHA256="0" * 64), dict(coreSHA256="0" * 64),
                   dict(moduleSHA256="0" * 64), dict(browser=dict(engine="webkit")))
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            evidence, output = base / "evidence", base / "report"
            write_evidence(evidence)
            (output / "figures").mkdir(parents=True)
            path = evidence / report.FAMILY / "chromium" / f"{report.FAMILY}-chromium.json"
            original = json.loads(path.read_text())
            for changeset in changes:
                path.write_text(json.dumps(original | changeset))
                with self.subTest(changes=changeset), self.assertRaisesRegex(ValueError, "identity differs"):
                    report.select_continuation_drawings(evidence, output, receipt())
            path.write_text(json.dumps(original))
            svg = evidence / report.FAMILY / "chromium" / original["cases"]["upper-A4-10"]["previous"]["svgFile"]
            svg.write_text(svg.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "SVG bytes changed"):
                report.select_continuation_drawings(evidence, output, receipt())

    def test_inherited_selector_is_reused_without_mutating_its_constants(self):
        original_specs = deepcopy(report.retained.SPECS)
        old = [dict(id=spec["id"]) for spec in original_specs]
        new = [dict(id=spec["id"]) for spec in report.NEW_SPECS]
        with patch.object(report.retained, "select_drawings", return_value=old) as inherited, \
                patch.object(report, "select_continuation_drawings", return_value=new) as continuation:
            selected = report.select_drawings(Path("evidence"), Path("report"), receipt())
        self.assertEqual(selected, old + new)
        self.assertEqual(report.retained.SPECS, original_specs)
        self.assertEqual(report.retained.VERSION, "0.1.0-rc.40")
        inherited.assert_called_once_with(Path("evidence"), Path("report"))
        continuation.assert_called_once_with(Path("evidence"), Path("report"), receipt())

    def test_reader_identifies_all_three_phases_and_both_catalogue_baselines(self):
        comparison = dict(counts=dict(sharedConditions=720, retainedDiagnosticConditions=20), regressions=[], newPasses=[])
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            evidence, output = base / "evidence", base / "report"
            write_evidence(evidence)
            (output / "figures").mkdir(parents=True)
            with patch.object(report, "embed_drawing", side_effect=lambda raw, dimensions: raw):
                selected = report.select_continuation_drawings(evidence, output, receipt())
            with patch.object(report, "checked_json", return_value=comparison), \
                    patch.object(report.retained, "remaining_controls", return_value=""), \
                    patch.object(report, "font_css", return_value="") as fonts:
                report.make_reader(evidence, output, receipt(), selected, {}, True)
            html = (output / "index.html").read_text()
            for value in ("Frozen RC40 checkpoint (unaccepted)", "RC41 separate control", "RC41 opt-in",
                          "accepted RC39", "frozen RC40 (unaccepted)", "92 pages in total", "diagnostic page",
                          "0.1.0-rc.41", "scripts/reproduce_rc41.py", "Continuation allocation 0 tables"):
                self.assertIn(value, html)
            self.assertIn("/blob/" + receipt()["sourceCommit"] + "/docs/rc41-acceptance.md", html)
            self.assertNotIn(str(evidence), html)
            fonts.assert_called_once()


if __name__ == "__main__":
    unittest.main()
