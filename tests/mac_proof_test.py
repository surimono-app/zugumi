"""Run with python3 -m unittest discover -s tests -p mac_proof_test.py."""

import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mac_proof as proof


class MacProofTest(unittest.TestCase):
    """Use test doubles for Apple PDF measurements; do not produce a Mac result."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "実機 試験"
        self.directory.mkdir()
        (self.directory / "index").mkdir()
        self.source = (ROOT / "fixtures/field-notes.mmd").read_bytes()
        known = {
            "fixtureSHA256": hashlib.sha256(proof.calibration.build_pdf()).hexdigest(),
            "pages": [
                dict(zip(proof.calibration.FIELDS, row))
                for row in proof.calibration.EXPECTED
            ],
        }
        (self.directory / "scanner-check.json").write_text(json.dumps(known))
        self.raw = {
            "schema": 1,
            "route": "WKWebView.printOperation",
            "platform": "macOS",
            "systemVersion": "synthetic",
            "webKitVersion": "synthetic",
            "inputSHA256": proof.input_hashes(ROOT),
            "cases": [],
        }
        for name, (paper, scale) in proof.CASES.items():
            pdf = self.directory / (name + ".pdf")
            # Only the byte-binding and validator are under test in these cases.
            shutil.copyfile(
                ROOT / f"evidence/specimens/print-sumikei-{paper.lower()}.pdf", pdf
            )
            svg = self.directory / (name + ".svg")
            shutil.copyfile(
                ROOT / f"evidence/specimens/print-sumikei-{paper.lower()}.svg", svg
            )
            png = self.directory / (name + ".png")
            shutil.copyfile(
                ROOT / f"evidence/specimens/print-sumikei-{paper.lower()}.png", png
            )
            index = self.directory / "index" / (name + ".pdf")
            shutil.copyfile(pdf, index)
            w, h = proof.inspect_original(svg)
            row = {
                "hostIndex": {
                    "labelOffsetsPt": [
                        {"label": label, "dx": 0, "dy": 0}
                        for label in (
                            "観察記録を募る",
                            "誌面を組む",
                            "冊子を綴じる",
                            "観察会で配る",
                        )
                    ],
                    "centerHit": True,
                    "outsideMiss": True,
                    "cleanFinalPdf": True,
                    "number": 1,
                    "pageIndex": 0,
                    "pointSize": [w, h],
                    "rectPt": [43, 43, w, h],
                    "pdfSHA256": proof.digest(index),
                },
                "id": name,
                "paper": paper,
                "scale": scale,
                "ok": True,
                "fits": True,
                "sourcePreserved": True,
                "timingsMs": dict.fromkeys(
                    ("load", "render", "savePdf", "inspectAndRasterize", "exportIndex"),
                    1,
                ),
                "sourceSHA256": hashlib.sha256(self.source).hexdigest(),
                "svgSHA256": proof.digest(svg),
                "pdfSHA256": proof.digest(pdf),
                "pngSHA256": proof.digest(png),
                "glyphsMeasured": 120,
                "glyphsOutsidePaper": 0,
                "glyphsOutsideMargins": 0,
                "fonts": {"node": "Test JP", "edge": "Test JP", "group": "Test JP"},
                "nativePageCount": 1,
                "pageSizePt": list(proof.PAPERS[paper]),
                "extractedText": " ".join(proof.LABELS),
                "minimumTextPt": 7.545,
                "minimumStrokePt": 0.509,
                "shownTextOperations": 20,
                "paintedStrokes": 18,
                "unmeasuredOperations": 0,
                "jsPageIsolated": True,
            }
            self.raw["cases"].append(row)
        self.raw["rejection"] = {
            "sourcePreserved": True,
            "svgCount": 0,
            "diagnostics": ["source-unsupported"],
        }

    def verify(self):
        (self.directory / "native.json").write_text(
            json.dumps(self.raw), encoding="utf-8"
        )
        return proof.verify(self.directory, ROOT)

    def test_all_cases(self):
        summary = self.verify()
        self.assertEqual(summary["nativePdf"], "passed")
        self.assertEqual(summary["physicalPaper"], "pending")
        self.assertEqual(len(summary["cases"]), 4)

    def test_requires_correct_measurement_of_nested_forms_and_hairlines(self):
        path = self.directory / "scanner-check.json"
        known = json.loads(path.read_text())
        known["pages"][1]["minimumTextPt"] = 12
        path.write_text(json.dumps(known))
        with self.assertRaisesRegex(ValueError, "校正"):
            self.verify()

    def test_resume_only_same_bundles(self):
        self.raw["inputSHA256"]["dist/zugumi.js"] = "0" * 64
        with self.assertRaisesRegex(proof.ProofError, "入力"):
            self.verify()

    def test_pdf_sha_binds_native_reading(self):
        (self.directory / "a4-100.pdf").write_bytes(b"%PDF-changed")
        with self.assertRaisesRegex(proof.ProofError, "SHA"):
            self.verify()

    def test_does_not_mark_missing_glyphs_as_pass(self):
        self.raw["cases"][0]["extractedText"] = " ".join(proof.LABELS[:-1])
        with self.assertRaisesRegex(proof.ProofError, "日本語"):
            self.verify()

    def test_physical_dimensions_and_paper(self):
        for key, value in [
            ("minimumTextPt", 7.49999),
            ("minimumStrokePt", 0.49999),
            ("minimumStrokePt", float("nan")),
            ("shownTextOperations", 0),
            ("pageSizePt", list(proof.PAPERS["A5"])),
            ("nativePageCount", 2),
            ("unmeasuredOperations", 1),
            ("glyphsOutsideMargins", 1),
            ("glyphsMeasured", 0),
            ("jsPageIsolated", False),
        ]:
            with self.subTest(key=key):
                first = self.raw["cases"][0]
                old, first[key] = first[key], value
                with self.assertRaises(proof.ProofError):
                    self.verify()
                first[key] = old

    def test_rejection_keeps_source_and_does_not_save_a_page(self):
        self.raw["rejection"]["diagnostics"] = ["font.unavailable"]
        with self.assertRaisesRegex(proof.ProofError, "source-unsupported"):
            self.verify()
        self.raw["rejection"]["diagnostics"] = ["source-unsupported"]
        (self.directory / "rejected.pdf").write_bytes(b"%PDF-")
        with self.assertRaisesRegex(proof.ProofError, "拒否"):
            self.verify()

    def test_zero_viewbox_and_unresolved_arrow_do_not_pass_as_an_original(self):
        svg = self.directory / "a4-100.svg"
        xml = svg.read_text()
        for replacement in (
            re.sub('viewBox="[^"]+"', 'viewBox="0 0 0 500"', xml, count=1),
            xml.replace('marker-end="url(#', 'marker-end="url(#absent-', 1),
        ):
            with self.subTest():
                svg.write_text(replacement)
                self.raw["cases"][0]["svgSHA256"] = proof.digest(svg)
                with self.assertRaises(proof.ProofError):
                    self.verify()

    def test_without_pdf_hit_test_the_original_cannot_pass(self):
        self.raw["cases"][0]["hostIndex"] = {"centerHit": False}
        with self.assertRaisesRegex(proof.ProofError, "索引"):
            self.verify()

    def test_equal_size_displaced_anchor_fails_actual_text_location(self):
        self.raw["cases"][0]["hostIndex"]["labelOffsetsPt"][0]["dx"] = 10.5
        with self.assertRaisesRegex(proof.ProofError, "座標"):
            self.verify()

    def test_duplicate_or_missing_case_is_incomplete(self):
        self.raw["cases"][1] = self.raw["cases"][0].copy()
        with self.assertRaises(proof.ProofError):
            self.verify()

    def test_truncated_original_svg_fails_even_if_hash_matches(self):
        svg = self.directory / "a4-100.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><text>配布部数を記録する</text></svg>'
        )
        self.raw["cases"][0]["svgSHA256"] = proof.digest(svg)
        with self.assertRaisesRegex(proof.ProofError, "原図"):
            self.verify()

    @unittest.skipIf(platform.system() == "Darwin", "Linux preflight branch")
    def test_non_darwin_refuses_and_preserves_named_output(self):
        marker = self.directory / "keep.txt"
        marker.write_text("preserve")
        run = subprocess.run(
            [sys.executable, ROOT / "scripts/mac_proof.py", "--output", self.directory],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("macOS", run.stderr)
        self.assertEqual(marker.read_text(), "preserve")
        self.assertFalse((self.directory / "report.json").exists())


if __name__ == "__main__":
    unittest.main()
