"""Physical PDF checks must use visible ink, including clipped SVG artwork."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_rc19 as release
from make_development_reader import portable


class PdfPhysicalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.output = self.root / 'evidence/rc19'
        (self.output / 'cases/current-svg').mkdir(parents=True)
        (self.output / 'figures').mkdir()
        measurements = self.output / 'cases/current-chromium.json'
        measurements.write_text('{}')
        self.source = 'b' * 64
        self.report = {'measurementsSHA256': sha256(measurements.read_bytes()).hexdigest(),
                       'books': {}, 'physicalPrinterChecked': False}
        self.measured = {'cases': [{'id': 'physical-fixture', 'type': 'stateDiagram-v2',
                                   'sourceSHA256': self.source,
                                   'anchors': ['AuthenticationService'], 'papers': {}}]}
        raw = ('<svg xmlns="http://www.w3.org/2000/svg" width="140pt" height="60pt" '
               'viewBox="0 0 140 60"><rect x="0" y="0" width="140" height="60" '
               'fill="none" stroke="black"/><text x="10" y="20" font-size="9px" '
               'font-family="Noto Sans CJK JP">AuthenticationService</text></svg>')
        printed = portable(raw)
        self.svg_hash = sha256(printed.encode()).hexdigest()
        self.raw_hash = sha256(raw.encode()).hexdigest()
        for paper in ('A4', 'A5'):
            (self.output / 'cases/current-svg' / f'physical-fixture-{paper}.svg').write_text(raw)
            (self.output / 'figures' / f'physical-fixture-{paper}.svg').write_text(printed)
            self.measured['cases'][0]['papers'][paper] = {
                'ok': True, 'diagnostics': [], 'minPt': 9, 'svgSHA256': self.raw_hash,
            }
            self.pdf(paper)

    def pdf(self, paper, *, clipped=False, rounded_background=False, dot=None,
            width_delta=0):
        width, height = {'A4': (210, 297), 'A5': (148, 210)}[paper]
        width, height = width * 72 / 25.4 + width_delta, height * 72 / 25.4
        target = self.output / f'paper-{paper}.pdf'
        with fitz.open() as pdf:
            page = pdf.new_page(width=width, height=height)
            # Chromium can paint the white HTML background a fractional point
            # narrower than the normalized MediaBox. It is still background.
            background = fitz.Rect(0, 0, width - (.75 if rounded_background else 0), height)
            page.draw_rect(background, color=None, fill=(1, 1, 1))
            page.draw_rect(fitz.Rect(70, 70, 210, 130), color=(0, 0, 0), width=.5)
            page.draw_line((70, 105), (210, 105), color=(0, 0, 0), width=.5)
            page.insert_text((80, 90), 'AuthenticationService', fontsize=9)
            if clipped:
                # Like Mermaid's lifelines, this path continues far past the
                # viewport, but the PDF clipping rectangle makes it invisible.
                content = page.get_contents()[-1]
                extra = (f'\nq\n70 {height - 130} 140 60 re W n\n0 G .5 w\n'
                         f'100 {height - 75} m 100 {height - 2000} l S\nQ\n')
                pdf.update_stream(content, pdf.xref_stream(content) + extra.encode())
            if dot:
                positions = {
                    'left': (10, 75), 'right': (width - 12, 75),
                    'top': (90, 41.2), 'bottom': (90, height - 40),
                }
                x, y = positions[dot]
                page.draw_rect(fitz.Rect(x, y, x + 2, y + 2), color=None, fill=(0, 0, 0))
            pdf.save(target)
        entry = {'page': 1, 'id': 'physical-fixture', 'type': 'stateDiagram-v2',
                 'sourceSHA256': self.source, 'outcome': 'drawn',
                 'anchors': ['AuthenticationService'], 'svgSHA256': self.svg_hash,
                 'measuredSvgSHA256': self.raw_hash, 'marginsMm': [20, 20, 20, 20],
                 'minTextPt': 9}
        # Rebind the changed PDF hash deliberately: rejecting only stale hashes
        # would not prove that actual margins or MediaBox were inspected.
        self.report['books'][paper] = {
            'path': f'evidence/rc19/paper-{paper}.pdf',
            'sha256': sha256(target.read_bytes()).hexdigest(), 'pages': [entry],
        }

    def validate(self):
        with patch.object(release, 'ROOT', self.root), patch.object(release, 'OUT', self.output), \
                patch.object(release, 'receipt', return_value=self.report), \
                patch('make_typography_reader.manuscripts', return_value=[{'id': 'physical-fixture'}]):
            release.check_printed('a' * 64, self.measured)

    def test_normal_physical_papers_are_accepted(self):
        self.validate()

    def test_clipped_path_does_not_become_invisible_margin_overflow(self):
        for paper in ('A4', 'A5'):
            self.pdf(paper, clipped=True)
        self.validate()

    def test_fractionally_narrower_white_background_is_not_ink(self):
        self.pdf('A5', rounded_background=True)
        self.validate()

    def test_ink_in_each_body_margin_is_rejected_after_pdf_hash_is_rebound(self):
        for edge in ('left', 'right', 'top', 'bottom'):
            with self.subTest(edge=edge):
                self.pdf('A5', clipped=True, dot=edge)
                with self.assertRaisesRegex(ValueError, 'actual diagram enters page margin'):
                    self.validate()

    def test_actual_paper_size_is_checked_after_pdf_hash_is_rebound(self):
        self.pdf('A5', width_delta=2)
        with self.assertRaisesRegex(ValueError, 'actual page size'):
            self.validate()


if __name__ == '__main__':
    unittest.main()
