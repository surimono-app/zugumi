"""Keep RC31 reports bound to complete acceptance and honest physical metrics."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc31_report as report


class Rc31ReportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc31-report-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.evidence = self.root / "acceptance"
        self.output = self.root / "review"
        self.output.mkdir()
        root_patch = patch.object(report, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        portable_patch = patch.object(report, "portable", side_effect=lambda svg: svg)
        portable_patch.start()
        self.addCleanup(portable_patch.stop)
        for spec in report.SPECIMENS:
            self.write(spec["path"], "fictional manuscript: " + spec["path"] + "\n")
        self.write("dist/zugumi.js", b"fixture current RC31 browser build")
        self.core = report.digest(self.root / "dist/zugumi.js")
        for name in ("dist/index.js", "scripts/reproduce_rc31.py", "scripts/make_rc31_report.py",
                     "tests/inspect_er_cell_padding.py", "tests/inspect_box_padding.py", "src/fixture.ts"):
            self.write(name, "fixture input: " + name)
        self.write("package.json", json.dumps({"version": report.VERSION}))
        self.write("evidence/bundle-contents.json", "{}")
        self.write("comparison/vendor/mermaid-12.2.0.min.js", "fixture renderer")
        self.records = {}
        for engine in report.ENGINES:
            self.records[engine] = {}
            for kind, name in (("er", "er-cell-padding"), ("box", "box-padding")):
                folder = self.evidence / name / engine
                folder.mkdir(parents=True)
                record = dict(coreSHA256=self.core, passed=True, failures=[], pageErrors=[], externalRequests=[], cases={})
                if kind == "er":
                    controls = {"positive": {"accepted": True, "secondAccepted": False, "secondUnchanged": True}}
                    controls.update({f"guard-{i}": {"accepted": False, "unchanged": True, "attributesRestored": True} for i in range(12)})
                    record.update(baselineCoreSHA256=report.RC30_CORE, browser={"engine": engine},
                                  strictEnvironment=True, paddingProbe=None, conditions=53, directControls=controls)
                else:
                    record.update(previousSHA256=report.RC30_CORE, environment={"engine": engine}, targetOnly=False,
                                  direct={"passed": True, "failures": [], "cases": [{"name": f"guard-{i}", "passed": True} for i in range(14)]})
                for spec in (item for item in report.SPECIMENS if item["kind"] == kind):
                    source = (self.root / spec["path"]).read_text()
                    for paper in report.PAPERS:
                        key = spec["case"] + "-" + paper
                        pair = dict(source=source, sourceSHA256=sha256(source.encode()).hexdigest(),
                                    family="class", options=spec["options"])
                        for phase in ("before", "after"):
                            filename = key + "-" + phase + ".svg"
                            svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="200pt" viewBox="0 0 133.333 266.667"><text>Verified text</text></svg>'
                            (folder / filename).write_text(svg)
                            padding = 2 if phase == "after" else -.25
                            row = dict(ok=True, sourcePreserved=True, dimensions={"widthPt": 100, "heightPt": 200},
                                       fits=True, diagnostics=[], svgSHA256=sha256(svg.encode()).hexdigest())
                            if kind == "er":
                                measured = {"units": "pt-at-delivered-svg-size", "complete": True,
                                            "minimumClearancePt": {side: padding for side in report.SIDES}}
                                row.update(svgFile=filename, sourceFile=spec["path"], sourceSHA256=pair["sourceSHA256"],
                                           request={"paper": paper, "fit": "auto", "orientation": "auto"},
                                           native={"smallestTextPt": 9}, padding=measured, reopenedPadding=deepcopy(measured))
                            else:
                                box = 11 if spec["case"] == "class-explicit-10" and phase == "after" else 4
                                row.update(svg=filename, native={"smallestTextPt": 9}, smallestTextPt=9,
                                           minBoxPt=box, minInkPt=box+.5, unknown=[], nodes=[],
                                           labels=[{"box": {side: box for side in report.SIDES},
                                                    "ink": {side: box+.5 for side in report.SIDES}}])
                            pair[phase] = row
                        record["cases"][key] = pair
                count = 53 if kind == "er" else 46
                for index in range(count-len(record["cases"])):
                    record["cases"][f"unchanged-control-{index}"] = {
                        "before": {"ok": True, "fits": True}, "after": {"ok": True, "fits": True},
                    }
                self.records[engine][kind] = (folder / f"{name}-{engine}.json", record)
        self.flush()
        self.catalogue_hashes = {}
        self.comparisons = {}
        for engine in report.ENGINES:
            before = dict(version=report.BASELINE_VERSION, coreSHA256=report.RC30_CORE,
                          strictEnvironment=True, browser={"engine": engine}, cases=[])
            after = dict(version=report.VERSION, coreSHA256=self.core, strictEnvironment=True,
                         browser={"engine": engine}, pageErrors=[], externalRequests=[], cases=[])
            baseline = report.catalogue_baseline(engine)
            self.write(baseline.relative_to(self.root), json.dumps(before))
            current = self.evidence / f"development-{engine}.json"
            current.write_text(json.dumps(after))
            self.catalogue_hashes[engine] = report.digest(baseline)
            comparison = dict(passed=True, comparable=True, regressions=[], validationErrors=[], newPasses=[],
                              before=before, after=after,
                              recordSHA256={"before": report.digest(baseline), "after": report.digest(current)},
                              counts={"sharedDocuments": 360, "sharedConditions": 720, "retainedDiagnosticConditions": 24})
            (self.evidence / f"catalogue-comparison-{engine}.json").write_text(json.dumps(comparison))
            self.comparisons[engine] = comparison
        hashes_patch = patch.object(report, "RC30_CATALOGUE_SHA256", self.catalogue_hashes)
        hashes_patch.start()
        self.addCleanup(hashes_patch.stop)
        identities = {
            name: report.digest(self.root / name)
            for name in ("package.json", "dist/zugumi.js", "dist/index.js", "scripts/reproduce_rc31.py",
                         "scripts/make_rc31_report.py", "tests/inspect_er_cell_padding.py", "tests/inspect_box_padding.py",
                         "src/fixture.ts")
        }
        identities.update(bundleAudit=report.digest(self.root / "evidence/bundle-contents.json"),
                          hostMermaid=report.digest(self.root / "comparison/vendor/mermaid-12.2.0.min.js"),
                          previousCore=report.RC30_CORE, historicalRegressionCore=report.RC29_REGRESSION_CORE,
                          runtimeArchive="a"*64,
                          **{f"catalogueBaseline-{engine}": self.catalogue_hashes[engine] for engine in report.ENGINES})
        names = report.required_stages()
        stage_baselines = {name: report.baseline_for_stage(name, self.core) for name in names}
        steps = []
        for name in names:
            log = self.evidence / "logs" / (name + ".log")
            log.parent.mkdir(exist_ok=True)
            log.write_text(name + ": verified fixture\n")
            steps.append(dict(name=name, status="passed", exitCode=0, baseline=stage_baselines[name],
                              log="logs/" + log.name, logSHA256=report.digest(log)))
        self.acceptance = dict(kind="rc31-browser-acceptance", version=report.VERSION, passed=True,
                               completeAcceptance=True, fullAcceptanceRequested=True, status="passed",
                               coreSHA256=self.core, baselineVersion=report.BASELINE_VERSION,
                               baselineCoreSHA256=report.RC30_CORE,
                               regressionBaselineVersion=report.RC29_REGRESSION_VERSION,
                               regressionCoreSHA256=report.RC29_REGRESSION_CORE,
                               requiredStages=names, selectedStages=names, steps=steps,
                               stageBaselines=stage_baselines, inputSHA256=identities,
                               runtimeArchiveSHA256="a"*64, runnerSHA256=identities["scripts/reproduce_rc31.py"])
        self.save_acceptance()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else value.encode())

    def flush(self):
        for records in self.records.values():
            for path, record in records.values():
                path.write_text(json.dumps(record))

    def save_acceptance(self):
        (self.evidence / "acceptance.json").write_text(json.dumps(self.acceptance))

    def select(self):
        return report.selected_drawings(self.evidence, self.output, self.core, {})

    def test_selects_32_drawings_and_separates_text_box_from_glyph_metrics(self):
        selected = self.select()
        paths = [row["file"] for item in selected for engine in item["browsers"].values()
                 for paper in engine.values() for row in paper.values()]
        self.assertEqual(len(selected), 4)
        self.assertEqual(len(set(paths)), 32)
        self.assertTrue(all((self.output / name).is_file() for name in paths))
        er = selected[0]["browsers"]["chromium"]["A5"]["before"]["clearance"]
        self.assertEqual(er["bboxMinimumPt"], -.25)
        self.assertIsNone(er["inkMinimumPt"])
        explicit = selected[2]
        self.assertEqual(explicit["requestOptions"], {"appearance": {"paddingPt": 10}})
        measured = explicit["browsers"]["webkit"]["A4"]["after"]["clearance"]
        self.assertEqual((measured["bboxMinimumPt"], measured["inkMinimumPt"]), (11, 11.5))

    def test_proof_plan_includes_both_engines_at_their_own_current_sizes(self):
        selected = self.select()
        for paper in report.PAPERS:
            jobs = report.proof_jobs(selected, paper)
            self.assertEqual(len(jobs), 8)
            self.assertEqual([engine for engine, _, _ in jobs], ["chromium"]*4 + ["webkit"]*4)
            for engine, item, row in jobs:
                self.assertIs(row, item["browsers"][engine][paper]["after"])

    def test_complete_acceptance_validates_all_22_logs_inputs_and_baseline_roles(self):
        inputs = {}
        receipt = report.load_acceptance(self.evidence, self.core, inputs)
        self.assertEqual(len(receipt["steps"]), 22)
        self.assertIn("src/fixture.ts", inputs)
        self.assertIn("acceptance/logs/er-cell-padding-chromium.log", inputs)
        self.assertEqual(set(report.load_comparisons(self.evidence, self.core, inputs)), set(report.ENGINES))

    def test_full_flag_does_not_hide_a_missing_or_duplicate_required_stage(self):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                old = deepcopy(self.acceptance)
                self.acceptance["steps"].pop()
                if duplicate:
                    self.acceptance["steps"].append(deepcopy(self.acceptance["steps"][0]))
                self.save_acceptance()
                with self.assertRaisesRegex(ValueError, "22 distinct"):
                    report.load_acceptance(self.evidence, self.core, {})
                self.acceptance = old

    def test_partial_acceptance_is_never_enough_to_prepare_a_report(self):
        self.acceptance["completeAcceptance"] = False
        self.save_acceptance()
        with self.assertRaisesRegex(ValueError, "complete successful"):
            report.load_acceptance(self.evidence, self.core, {})

    def test_historical_regression_cannot_be_presented_as_an_rc30_improvement(self):
        self.acceptance["stageBaselines"]["class-authored-titles-chromium"] = {
            "role": "previous-release", "version": report.BASELINE_VERSION, "coreSHA256": report.RC30_CORE,
        }
        self.save_acceptance()
        with self.assertRaisesRegex(ValueError, "mix release improvements"):
            report.load_acceptance(self.evidence, self.core, {})

    def test_changed_source_or_stage_log_invalidates_completed_acceptance(self):
        for name in ("src/fixture.ts", "acceptance/logs/box-padding-webkit.log"):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(b"changed after successful acceptance")
                with self.assertRaisesRegex(ValueError, "changed"):
                    report.load_acceptance(self.evidence, self.core, {})
                path.write_bytes(original)

    def test_a_producer_missing_from_the_frozen_hashes_is_rejected(self):
        del self.acceptance["inputSHA256"]["scripts/make_rc31_report.py"]
        self.save_acceptance()
        with self.assertRaisesRegex(ValueError, "do not cover"):
            report.load_acceptance(self.evidence, self.core, {})

    def test_stale_catalogue_bytes_are_rejected_even_with_matching_build_fields(self):
        path = self.evidence / "development-webkit.json"
        record = json.loads(path.read_text())
        record["cases"] = [{"changed": True}]
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "records changed"):
            report.load_comparisons(self.evidence, self.core, {})

    def test_a_wrong_browser_catalogue_is_not_hidden_by_valid_file_hashes(self):
        path = self.evidence / "development-webkit.json"
        record = json.loads(path.read_text())
        record["browser"]["engine"] = "chromium"
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "browser identity"):
            report.load_comparisons(self.evidence, self.core, {})

    def test_stale_webkit_and_partial_focused_controls_are_rejected(self):
        record = self.records["webkit"]["box"][1]
        record["coreSHA256"] = "d"*64
        self.flush()
        with self.assertRaisesRegex(ValueError, "builds do not match"):
            self.select()
        record["coreSHA256"] = self.core
        record["direct"]["cases"].pop()
        self.flush()
        with self.assertRaisesRegex(ValueError, "full box and rollback"):
            self.select()

    def test_source_and_explicit_request_options_are_checked_for_both_engines(self):
        pair = self.records["webkit"]["box"][1]["cases"]["class-explicit-10-A4"]
        pair["options"] = {"appearance": {"paddingPt": 16}}
        self.flush()
        with self.assertRaisesRegex(ValueError, "explicit request options differ"):
            self.select()

    def test_wrong_er_source_identity_cannot_select_another_manuscript(self):
        row = self.records["webkit"]["er"][1]["cases"]["comment-branch-A4"]["after"]
        row["sourceSHA256"] = "e"*64
        self.flush()
        with self.assertRaisesRegex(ValueError, "manuscript or default ER"):
            self.select()

    def test_changed_svg_and_receipt_dimension_mismatch_are_rejected(self):
        path, record = self.records["webkit"]["er"]
        row = record["cases"]["comment-branch-A5"]["after"]
        svg_path = path.parent / row["svgFile"]
        original = svg_path.read_bytes()
        svg_path.write_text("<svg/>")
        with self.assertRaisesRegex(ValueError, "saved SVG changed"):
            self.select()
        svg_path.write_bytes(original)
        row["dimensions"]["widthPt"] = 101
        self.flush()
        with self.assertRaisesRegex(ValueError, "physical dimensions differ"):
            self.select()

    def test_svg_paths_and_log_paths_cannot_escape_their_evidence_directory(self):
        path, record = self.records["webkit"]["er"]
        row = record["cases"]["comment-branch-A5"]["after"]
        outside = path.parent.parent / "outside.svg"
        outside.write_bytes((path.parent / row["svgFile"]).read_bytes())
        row["svgFile"] = "../outside.svg"
        self.flush()
        with self.assertRaisesRegex(ValueError, "leaves its evidence directory"):
            self.select()
        self.acceptance["steps"][0]["log"] = "../outside.log"
        self.save_acceptance()
        with self.assertRaisesRegex(ValueError, "leaves its evidence directory"):
            report.load_acceptance(self.evidence, self.core, {})

    def test_reopened_er_metrics_and_nonfinite_values_cannot_look_successful(self):
        row = self.records["webkit"]["er"][1]["cases"]["comment-branch-A5"]["after"]
        row["reopenedPadding"]["minimumClearancePt"]["top"] += 1
        self.flush()
        with self.assertRaisesRegex(ValueError, "reopening changed"):
            self.select()
        row["reopenedPadding"] = deepcopy(row["padding"])
        row["padding"]["minimumClearancePt"]["top"] = float("nan")
        self.flush()
        with self.assertRaisesRegex(ValueError, "finite physical"):
            self.select()

    def test_font_embedding_must_preserve_all_displayed_characters(self):
        with patch.object(report, "portable", side_effect=lambda svg: svg.replace("Verified text", "Different text")):
            with self.assertRaisesRegex(ValueError, "embedding changed displayed text"):
                self.select()

    def test_reader_discloses_box_ink_distinction_and_every_recorded_overflow(self):
        _, box = self.records["webkit"]["box"]
        box["cases"]["unchanged-control-0"] = {
            "before": {"ok": True, "fits": True},
            "after": {"ok": True, "fits": False, "dimensions": {"widthPt": 150, "heightPt": 912},
                      "diagnostics": [{"code": "paper.overflow"}]},
        }
        self.flush()
        selected = self.select()
        focused = report.focused_summary(report.focused_records(self.evidence, self.core, {}))
        self.assertEqual(len(focused["webkit"]["box"]["overflows"]), 1)
        with patch.object(report, "font_css", return_value=""):
            report.html(self.output, self.core, selected, self.comparisons, focused, "../acceptance", proofs=False)
        page = (self.output / "index.html").read_text()
        self.assertIn("Canvas glyph bounds", page)
        self.assertIn("-0.250", page)
        self.assertIn("paper.overflow", page)
        self.assertIn("912.00", page)
        self.assertIn("not new RC31 improvements", page)
        self.assertIn("unchanged control", page)
        self.assertNotIn('href="proof-A4.pdf"', page)
        self.assertNotIn('href="proofs.json"', page)


if __name__ == "__main__":
    unittest.main()
