"""Reject stale or mismatched evidence before a release report can present it."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc30_report as report


class ReportEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc30-report-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.evidence = self.root / "acceptance"
        self.output = self.root / "review"
        self.output.mkdir()
        self.core = "c" * 64
        self.original_root = report.ROOT
        for spec in report.SPECIMENS:
            target = self.root / spec["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text((self.original_root / spec["path"]).read_text())
        self.root_patch = patch.object(report, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.portable_patch = patch.object(report, "portable", side_effect=lambda text: text)
        self.portable_patch.start()
        self.addCleanup(self.portable_patch.stop)
        self.records = {}
        for engine in report.ENGINES:
            self.records[engine] = {}
            for kind, name, baseline_key in (
                ("sequence", "sequence-caption-replies", "beforeSHA256"),
                ("class", "class-authored-titles", "previousSHA256"),
            ):
                folder = self.evidence / name / engine
                folder.mkdir(parents=True)
                record = dict(coreSHA256=self.core, **{baseline_key: report.RC29_CORE},
                              environment={"engine": engine}, failures=[], pageErrors=[],
                              externalRequests=[], cases={}, passed=True, targetOnly=False,
                              direct={"passed": True})
                for spec in (item for item in report.SPECIMENS if item["kind"] == kind):
                    source = (self.root / spec["path"]).read_text()
                    for old, new in spec.get("replacements", {}).items():
                        source = source.replace(old, new)
                    for paper in report.PAPERS:
                        key = spec["case"] + "-" + paper + ("-auto" if kind == "sequence" else "")
                        pair = dict(source=source, sourceSHA256=sha256(source.encode()).hexdigest())
                        for phase in ("before", "after"):
                            svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="200pt" '
                                   'viewBox="0 0 133.333 266.667"><text>Verified text</text></svg>')
                            filename = key + "-" + phase + ".svg"
                            (folder / filename).write_text(svg)
                            row = dict(sourcePreserved=True, svgSHA256=sha256(svg.encode()).hexdigest(),
                                       dimensions={"widthPt": 100, "heightPt": 200}, fits=True, diagnostics=[])
                            if kind == "sequence":
                                row.update(svgFile=filename, minTextPt=9, captionContactCount=0,
                                           savedAudit={"wordSplits": 0}, messageInkContacts=[])
                            else:
                                row.update(svg=filename, native={"smallestTextPt": 9}, nodeOverlaps=0,
                                           nodes=[{"intrusion": 0}], authoredHeaders=[{"rows": [{"text": "Access"}, {"text": "Request"}]}])
                            pair[phase] = row
                        record["cases"][key] = pair
                self.records[engine][kind] = (folder / f"{name}-{engine}.json", record)
        self.flush()

    def flush(self):
        for records in self.records.values():
            for path, record in records.values():
                path.write_text(json.dumps(record))

    def select(self):
        return report.selected_drawings(self.evidence, self.output, self.core, {})

    def test_selects_all_32_browser_paper_and_phase_drawings(self):
        selected = self.select()
        self.assertEqual(len(selected), 4)
        paths = [row["file"] for item in selected for browser in item["browsers"].values()
                 for paper in browser.values() for row in paper.values()]
        self.assertEqual(len(set(paths)), 32)
        self.assertTrue(all((self.output / path).is_file() for path in paths))
        whole_word = next(item for item in selected if item["id"] == "sequence-whole-word")
        self.assertIn("reservationsservice", (self.output / whole_word["source"]).read_text())

    def test_rejects_a_stale_webkit_build_even_when_chromium_matches(self):
        self.records["webkit"]["class"][1]["coreSHA256"] = "d" * 64
        self.flush()
        with self.assertRaisesRegex(ValueError, "builds do not match"):
            self.select()

    def test_rejects_a_changed_webkit_svg(self):
        path, record = self.records["webkit"]["sequence"]
        row = record["cases"]["seq-lane-left-both-A5-auto"]["after"]
        (path.parent / row["svgFile"]).write_text("<svg/>")
        with self.assertRaisesRegex(ValueError, "saved SVG changed"):
            self.select()

    def test_rejects_svg_paths_outside_their_receipt_directory(self):
        path, record = self.records["webkit"]["sequence"]
        row = record["cases"]["seq-lane-left-both-A5-auto"]["after"]
        outside = path.parent.parent / "outside.svg"
        outside.write_bytes((path.parent / row["svgFile"]).read_bytes())
        row["svgFile"] = "../outside.svg"
        self.flush()
        with self.assertRaisesRegex(ValueError, "leaves its evidence directory"):
            self.select()

    def test_rejects_a_source_mismatch_in_either_browser(self):
        record = self.records["webkit"]["class"][1]
        record["cases"]["authored-japanese-A4"]["source"] += "\n%% different source"
        self.flush()
        with self.assertRaisesRegex(ValueError, "manuscript differs"):
            self.select()

    def test_rejects_receipt_dimensions_that_do_not_match_the_svg(self):
        record = self.records["webkit"]["class"][1]
        record["cases"]["authored-lr-A5"]["after"]["dimensions"]["widthPt"] = 101
        self.flush()
        with self.assertRaisesRegex(ValueError, "physical dimensions differ"):
            self.select()

    def test_requires_full_focused_controls(self):
        self.records["webkit"]["class"][1]["direct"] = None
        self.flush()
        with self.assertRaisesRegex(ValueError, "full class and rollback"):
            self.select()

    def test_font_embedding_must_preserve_every_displayed_character(self):
        with patch.object(report, "portable", side_effect=lambda svg: svg.replace("Verified text", "Changed text")):
            with self.assertRaisesRegex(ValueError, "embedding changed displayed text"):
                self.select()

    def test_incomplete_acceptance_cannot_authorize_a_report_or_pdf(self):
        receipt = dict(passed=True, completeAcceptance=False, version="0.1.0-rc.30",
                       coreSHA256=self.core, baselineCoreSHA256=report.RC29_CORE)
        (self.evidence / "acceptance.json").write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "complete successful"):
            report.load_acceptance(self.evidence, self.core, {})

    def test_html_without_pdf_proofs_does_not_link_uncreated_files(self):
        selected = self.select()
        comparisons = {engine: dict(counts={"sharedDocuments": 360, "sharedConditions": 720,
                                            "retainedDiagnosticConditions": 22}, regressions=[], newPasses=[])
                       for engine in report.ENGINES}
        with patch.object(report, "font_css", return_value=""):
            report.html(self.output, self.core, selected, comparisons, "../acceptance", proofs=False)
        page = (self.output / "index.html").read_text()
        self.assertNotIn('href="proof-A4.pdf"', page)
        self.assertNotIn('href="proofs.json"', page)
        self.assertIn("unchanged control", page)
        self.assertIn("Compare WebKit on A4", page)


if __name__ == "__main__":
    unittest.main()
