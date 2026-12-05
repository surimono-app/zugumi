"""Check report inputs and HTML output without launching a browser."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc29_report as report


class Rc29ReportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-report-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.evidence = self.root / "acceptance"
        self.output = self.root / "report"
        self.output.mkdir()
        self.core = "fixture current bundle"
        self.sources = {"authored-heading": "erDiagram\nA {}\n", "japanese-heading": "erDiagram\n日本 {}\n"}
        self.flow_source = "flowchart TB\nA --> B\n"
        self.sequence_source = "sequenceDiagram\nA->>B: Message\n"
        self.write("fixtures/rc29-flowchart-cases/near-coincident-branches.mmd", self.flow_source)
        self.write("fixtures/sequence-lane-cases/seq-lane-right-both.mmd", self.sequence_source)
        common = {"passed": True, "coreSHA256": self.core, "baselineCoreSHA256": report.RC28_CORE}
        er, flow = {**common, "cases": {}}, {**common, "records": {}, "sourceSHA256": self.sha(self.flow_source),
                    "additionalFonts": {"Liberation Mono": {"sha256": "fixture font hash"}}}
        sequence = {"coreSHA256": self.core, "beforeSHA256": report.RC28_CORE,
                    "cases": {}, "failures": [], "pageErrors": [], "externalRequests": []}
        for paper in ("A4", "A5"):
            for case, source in self.sources.items():
                er["cases"][f"{case}-{paper}-auto-0"] = self.pair("er-authored-titles", case + paper, source)
            flow["records"][f"TB-Liberation-Mono-{paper}-auto"] = self.pair("near-port", paper, self.flow_source)
            sequence["cases"][f"seq-lane-right-both-{paper}-auto"] = {
                "source": self.sequence_source, "sourceSHA256": self.sha(self.sequence_source),
                **self.pair("sequence-natural-columns", paper, self.sequence_source),
            }
        self.sequence = sequence
        for folder, filename, value in (
            ("er-authored-titles", "er-authored-titles-chromium.json", er),
            ("near-port", "near-port-chromium.json", flow),
            ("sequence-natural-columns", "sequence-natural-columns-chromium.json", sequence),
        ):
            self.write(f"acceptance/{folder}/chromium/{filename}", json.dumps(value))

    @staticmethod
    def sha(value):
        return sha256(value.encode()).hexdigest()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def pair(self, folder, identifier, source):
        result = {}
        for phase in ("before", "after"):
            filename = f"svg/{identifier}-{phase}.svg"
            svg = '<svg xmlns="http://www.w3.org/2000/svg"><text>Fixture</text></svg>'
            self.write(f"acceptance/{folder}/chromium/{filename}", svg)
            dimensions = {"widthPt": 300, "heightPt": 100}
            result[phase] = {"svgFile": filename, "svgSHA256": self.sha(svg), "sourceSHA256": self.sha(source),
                "dimensions": dimensions, "placement": {"after": dimensions}, "fits": True,
                "layout": {"nodes": [{"label": {"font": {"size": 12}}}]},
                "native": {"smallestTextPt": 9}, "minTextPt": 9, "captionContactCount": 0,
                "observation": {"bends": 16, "crossings": 0, "contacts": 2, "overlaps": 0}}
        return result

    def selected(self):
        with ExitStack() as stack:
            stack.enter_context(patch.object(report, "ROOT", self.root))
            stack.enter_context(patch.object(report, "manuscripts", return_value=self.sources))
            stack.enter_context(patch.object(report, "portable_svg", side_effect=lambda svg, font: svg))
            inputs = {}
            return report.selected_drawings(self.evidence, self.output, self.core, inputs), inputs

    def test_sequence_uses_the_producer_filename_and_failure_list_schema(self):
        selected, inputs = self.selected()
        self.assertEqual(len(selected), 4)
        self.assertEqual(sum(name.endswith('.json') for name in inputs), 3)
        self.assertEqual(sum(name.endswith('.svg') for name in inputs), 16)
        self.assertEqual(selected[-1]["sourceSHA256"], self.sha(self.sequence_source))
        self.assertEqual(selected[-1]["papers"]["A5"]["after"]["captionContacts"], 0)
        self.assertEqual((self.output / selected[-1]["source"]).read_text(), self.sequence_source)

    def test_current_manuscript_cannot_replace_the_verified_source(self):
        self.write("fixtures/sequence-lane-cases/seq-lane-right-both.mmd", "sequenceDiagram\nChanged->>B: Message\n")
        with self.assertRaisesRegex(AssertionError, "Sequence manuscript changed"):
            self.selected()

    def test_failed_sequence_receipt_cannot_generate_a_successful_review(self):
        self.sequence["failures"] = [["A5", "caption contact remains"]]
        self.write("acceptance/sequence-natural-columns/chromium/sequence-natural-columns-chromium.json", json.dumps(self.sequence))
        with self.assertRaises(AssertionError):
            self.selected()

    def test_html_escapes_attributes_and_omits_unbuilt_pdf_claims(self):
        selected, _ = self.selected()
        selected[0]["title"] = '<script>alert("title")</script>'
        selected[0]["source"] = 'manuscript" onclick="bad'
        selected[0]["papers"]["A5"]["after"]["file"] = 'drawing" onerror="bad'
        with patch.object(report, "font_css", return_value=""):
            report.html(self.output, self.core, selected, {}, 'attempt" onclick="bad')
        page = (self.output / "index.html").read_text()
        self.assertNotIn('<script>alert', page)
        self.assertNotIn('" onerror="', page)
        self.assertNotIn('" onclick="', page)
        self.assertIn('&quot; onclick=&quot;', page)
        self.assertNotIn('href="proof-A4.pdf"', page)
        self.assertNotIn('href="proofs.json"', page)
        self.assertIn('PDF proofs have not been generated', page)

    def test_proof_font_must_match_the_measured_font_bytes(self):
        font = self.root / "font.ttf"
        font.write_bytes(b"different font bytes")
        with patch.object(report.subprocess, "check_output", return_value=str(font)):
            with self.assertRaisesRegex(ValueError, "proof font differs"):
                report.portable_svg('<svg font-family="Liberation Mono"/>', "recorded font hash")


if __name__ == "__main__":
    unittest.main()
