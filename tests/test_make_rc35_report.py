"""Keep release illustrations bound to accepted rows and exact paper sizes."""

from base64 import b64decode
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc35_report as report


class ReportIllustrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="zugumi-rc35-report-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.evidence = self.root / "accepted # condition"
        self.output = self.root / "report"
        self.output.mkdir()
        self.specs = (report.SPECS[0], report.SPECS[-1])
        self.records = {}
        for spec in self.specs:
            source = (report.ROOT / spec["source"]).read_bytes()
            path = self.root / spec["source"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source)
            for engine in report.ENGINES:
                folder = self.evidence / spec["family"] / engine
                folder.mkdir(parents=True)
                cases = {}
                sequence = spec["family"] == "sequence-inline-activation"
                for paper in report.PAPERS:
                    pair = dict(request=dict(paper=paper))
                    if sequence:
                        pair.update(source=source.decode(), sourceFile=spec["source"],
                                    sourceSHA256=report.digest(path))
                        pair["request"].update(paperFit="auto", theme="sumikei",
                                               plannedScale=1, appearance=None)
                    for phase in ("before", "after"):
                        height = 530 if sequence and paper == "A5" else 100
                        filename = f"svg/{spec['id']}-{paper}-{phase}.svg"
                        raw = (f'<svg xmlns="http://www.w3.org/2000/svg" width="100pt" '
                               f'height="{height}pt" viewBox="0 0 133.333 {height / .75}">'
                               '<rect x="0" y="0" width="20" height="20"/>'
                               '<text x="10" y="30" font-family="Noto Sans CJK JP" '
                               f'font-size="12">確認 {spec["id"]} {engine} {paper} {phase}</text></svg>')
                        svg = folder / filename
                        svg.parent.mkdir(exist_ok=True)
                        svg.write_text(raw)
                        fits = height == 100
                        diagnostics = [] if fits else [dict(code="paper.overflow", path="paper.heightPt",
                            actual=height, expected=(report.PAPER[paper][1] - 30) * 72 / 25.4)]
                        row = dict(sourcePreserved=True, svgFile=filename, svgSHA256=report.digest(svg),
                                   widthPt=100, heightPt=height, fits=fits, diagnostics=diagnostics)
                        if sequence:
                            row.update(minTextPt=9, savedAudit=dict(complete=True, wordSplits=0),
                                       frameMembers=[], activations=[])
                        else:
                            row.update(sourceFile=spec["source"], sourceSHA256=report.digest(path),
                                rawSource=source.decode(), actualSmallestTextPt=9,
                                native=dict(c4Geometry=dict(complete=True, captionNodeContacts=0)),
                                captionNodeClearancePx=4,
                                reopened=dict(complete=True, source=True, lockedNativeAnchor=True,
                                              lockedStyle=True))
                        pair[phase] = row
                    cases[spec["case"] + "-" + paper + ("-auto" if sequence else "")] = pair
                self.records[spec["family"], engine] = dict(cases=cases, controls=[{}])
        self.patches = [patch.object(report, "ROOT", self.root), patch.object(report, "SPECS", self.specs)]
        for change in self.patches:
            change.start()
            self.addCleanup(change.stop)

    def pair(self, sequence=False, paper="A5", engine="chromium"):
        spec = self.specs[1 if sequence else 0]
        return self.records[spec["family"], engine]["cases"][spec["case"] + "-" + paper + ("-auto" if sequence else "")]

    def save(self):
        for (family, engine), record in self.records.items():
            (self.evidence / family / engine / f"{family}-{engine}.json").write_text(json.dumps(record))

    def select(self):
        self.save()
        return report.select_drawings(self.evidence, self.output)

    def test_selected_sources_and_svg_rows_keep_their_own_identities(self):
        selected = self.select()
        self.assertEqual(len(selected), 2)
        for item, spec in zip(selected, self.specs):
            self.assertEqual((self.output / item["source"]).read_bytes(), (self.root / spec["source"]).read_bytes())
            self.assertEqual(item["sourceSHA256"], report.digest(self.output / item["source"]))
            for engine in report.ENGINES:
                for paper in report.PAPERS:
                    for phase in ("before", "after"):
                        row = item["browsers"][engine][paper][phase]
                        self.assertEqual(report.digest(self.output / row["file"]), row["svgSHA256"])
                        raw = (self.output / row["file"]).read_text()
                        self.assertIn(f"{engine} {paper} {phase}", raw)
                        self.assertIn(f'height="{row["heightPt"]}pt"', raw)
                        self.assertNotEqual(row["rawSvgSHA256"], row["svgSHA256"])
        raw = (self.output / selected[0]["browsers"]["chromium"]["A5"]["after"]["file"]).read_text()
        data = re.search(r"data:font/woff;base64,([^)]*)", raw)[1]
        with TTFont(BytesIO(b64decode(data))) as font:
            self.assertTrue({ord("確"), ord("認")} <= set(font.getBestCmap()))
        self.assertIn('font-family:"Noto Sans CJK JP"', raw)

    def test_changed_source_bytes_cannot_keep_the_old_receipt(self):
        (self.root / self.specs[0]["source"]).write_text("Changed manuscript")
        with self.assertRaisesRegex(ValueError, "source differs"):
            self.select()

    def test_source_path_and_content_must_both_match_the_selected_sequence(self):
        self.pair(sequence=True)["sourceFile"] = "fixtures/unrelated.mmd"
        with self.assertRaisesRegex(ValueError, "source differs"):
            self.select()

    def test_an_extra_host_scale_cannot_enter_the_c4_comparison(self):
        self.pair()["request"]["plannedScale"] = .75
        with self.assertRaisesRegex(ValueError, "request differs"):
            self.select()

    def test_incomplete_saved_sequence_audit_cannot_be_reported_as_verified(self):
        self.pair(sequence=True)["after"]["savedAudit"]["complete"] = False
        with self.assertRaisesRegex(ValueError, "audit is incomplete"):
            self.select()

    def test_c4_source_and_locked_caption_audit_must_be_complete(self):
        self.pair()["after"]["reopened"]["lockedNativeAnchor"] = False
        with self.assertRaisesRegex(ValueError, "audit is incomplete"):
            self.select()

    def test_changed_svg_bytes_are_rejected_before_embedding(self):
        row = self.pair()["after"]
        folder = self.evidence / self.specs[0]["family"] / "chromium"
        (folder / row["svgFile"]).write_text("Different SVG")
        with self.assertRaisesRegex(ValueError, "SVG bytes changed"):
            self.select()

    def test_an_svg_path_cannot_escape_the_selected_stage(self):
        self.pair()["after"]["svgFile"] = "../../../../outside.svg"
        with self.assertRaisesRegex(ValueError, "leaves the evidence directory"):
            self.select()

    def test_svg_dimensions_must_match_the_receipted_dimensions(self):
        self.pair()["after"]["widthPt"] = 99
        with self.assertRaisesRegex(ValueError, "physical dimensions differ"):
            self.select()

    def test_a_fit_flag_cannot_hide_a_physically_overflowing_drawing(self):
        self.pair(sequence=True)["after"]["fits"] = True
        with self.assertRaisesRegex(ValueError, "paper fit differs"):
            self.select()

    def test_a_retained_overflow_requires_its_recorded_diagnostic(self):
        self.pair(sequence=True)["after"]["diagnostics"] = []
        with self.assertRaisesRegex(ValueError, "overflow diagnostic differs"):
            self.select()

    def test_font_embedding_cannot_change_geometry_while_keeping_text(self):
        original = report.portable
        with patch.object(report, "portable", side_effect=lambda raw: original(raw).replace('width="20"', 'width="10"')):
            with self.assertRaisesRegex(ValueError, "embedding changed drawing"):
                self.select()

    def test_font_embedding_must_actually_embed_the_japanese_face(self):
        with patch.object(report, "portable", side_effect=lambda raw: raw):
            with self.assertRaisesRegex(ValueError, "embedded font"):
                self.select()

    def test_pdf_content_preserves_size_and_replaces_overflow_with_a_diagnostic(self):
        selected = self.select()
        for paper in report.PAPERS:
            printed = []
            for item in selected:
                for engine in report.ENGINES:
                    row = item["browsers"][engine][paper]["after"]
                    body, svg = report.proof_content(self.output, paper, row)
                    if row["fits"]:
                        self.assertEqual(svg, (self.output / row["file"]).read_text())
                        self.assertEqual(body, '<div class="art">' + svg + '</div>')
                        printed.append(True)
                    else:
                        self.assertIsNone(svg)
                        self.assertNotIn("<svg", body)
                        self.assertIn("Paper limit retained", body)
                        self.assertIn("530.00", body)
                        self.assertIn("paper.overflow", body)
                        printed.append(False)
            self.assertEqual(sum(printed), 4 if paper == "A4" else 2)

    def test_reader_links_resolve_with_special_characters_in_evidence_paths(self):
        selected = self.select()
        for name in ("examples/browser.html", "docs/releases/rc35.md", "docs/development.md"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("Review target")
        (self.evidence / "acceptance.json").write_text("{}")
        (self.output / "report.json").write_text("{}")
        counts = dict(sharedDocuments=360, sharedConditions=720, retainedDiagnosticConditions=4)
        for engine in report.ENGINES:
            comparison = dict(counts=counts, regressions=[], newPasses=[{}])
            for folder in (self.evidence, self.output):
                (folder / f"catalogue-comparison-{engine}.json").write_text(json.dumps(comparison))
            path = self.evidence / "request-validation" / engine
            path.mkdir(parents=True)
            (path / f"request-validation-{engine}.json").write_text(json.dumps(dict(accepted=[{}] * 4, controls=[{}] * 14)))
        report.make_reader(self.evidence, self.output, dict(steps=[{}] * 44, coreSHA256="a" * 64), selected, False)
        links = []

        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag in ("a", "img"):
                    links.extend(value for name, value in attrs if name in ("href", "src"))

        Links().feed((self.output / "index.html").read_text())
        self.assertTrue(links)
        for link in links:
            parsed = urlsplit(link)
            if not parsed.scheme:
                self.assertFalse(parsed.fragment, link)
                self.assertTrue((self.output / unquote(parsed.path)).is_file(), link)


class ReportOutputTests(unittest.TestCase):
    def test_a_report_cannot_write_inside_the_frozen_acceptance_directory(self):
        with tempfile.TemporaryDirectory(prefix="zugumi-rc35-output-") as folder:
            evidence = Path(folder) / "accepted"
            evidence.mkdir()
            output = evidence / "report"
            arguments = ["make_rc35_report.py", "--evidence", str(evidence), "--output", str(output)]
            receipt = dict(inputSHA256={"scripts/make_rc35_report.py": report.digest(report.__file__)})
            (evidence / "acceptance.json").write_text("{}")
            with patch.object(sys, "argv", arguments), patch.object(report, "verify_acceptance", return_value=receipt):
                with self.assertRaisesRegex(ValueError, "outside the frozen evidence"):
                    report.main()
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
