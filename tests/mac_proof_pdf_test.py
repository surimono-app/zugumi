"""Check known Linux print PDFs with the independent optional Mac-PDF auditor."""

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mac_proof_audit as audit
import mac_proof_calibration as calibration


class PDFProofTest(unittest.TestCase):
    def test_known_strict_boundary_in_real_pdf(self):
        reference = ROOT / "evidence/print-margin-example.pdf"
        reserve = audit.measure(reference, "A5")
        # Impose the real diagram as a PDF Form on a same-size page. Every
        # label is intact while both physical minimums drop below contract.
        with (
            tempfile.TemporaryDirectory() as tmp,
            fitz.open(reference) as src,
            fitz.open() as dest,
        ):
            page = dest.new_page(width=src[0].rect.width, height=src[0].rect.height)
            target = page.rect * 0.975
            target += (
                page.rect.width * 0.0125,
                page.rect.height * 0.0125,
                page.rect.width * 0.0125,
                page.rect.height * 0.0125,
            )
            page.show_pdf_page(target, src, 0)
            small = Path(tmp) / "slightly-reduced.pdf"
            dest.save(small)
            base = audit.measure(small, "A5")
        self.assertFalse(base["strictMinimumsPassed"])
        self.assertTrue(reserve["strictMinimumsPassed"])
        self.assertGreater(reserve["minimumTextPt"], 7.5)
        self.assertGreater(reserve["minimumStrokePt"], 0.5)

    def test_page_furniture_in_margin_is_not_accepted_as_a_body_only_proof(self):
        with self.assertRaisesRegex(audit.ProofError, "本文領域外"):
            audit.measure(ROOT / "evidence/specimens/print-sumikei-a5.pdf", "A5")

    def test_paper_mismatch_is_rejected(self):
        with self.assertRaisesRegex(audit.ProofError, "用紙"):
            audit.measure(ROOT / "evidence/print-margin-example.pdf", "A4")

    def test_calibration_is_a_valid_printable_pdf_with_known_changes(self):
        with fitz.open(stream=calibration.build_pdf(), filetype="pdf") as doc:
            self.assertEqual(len(doc), 4)
            visible = lambda page: [
                s for s in page.get_texttrace() if s["type"] in (0, 1)
            ]
            self.assertAlmostEqual(visible(doc[0])[0]["size"], 8.0, delta=0.0001)
            self.assertEqual("".join(doc[0].get_text().split()), "SCALE")
            self.assertEqual([len(p.get_image_info()) for p in doc], [0, 0, 0, 1])
            self.assertEqual(len(visible(doc[2])), 0)
            for page, expected in zip(doc, calibration.EXPECTED):
                measured = [
                    d["width"] for d in page.get_drawings() if d["type"] in ("s", "fs")
                ]
                self.assertEqual(len(measured), expected[3])
                self.assertAlmostEqual(min(measured), expected[1], delta=0.0001)

    def test_changing_the_calibration_reference_is_detected(self):
        record = {
            "fixtureSHA256": hashlib.sha256(b"other PDF").hexdigest(),
            "pages": [],
        }
        with self.assertRaisesRegex(ValueError, "原稿"):
            calibration.validate(record)


if __name__ == "__main__":
    unittest.main()
