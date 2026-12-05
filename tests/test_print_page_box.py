"""Physical paper normalization must never rescale diagram paint."""
import sys
from pathlib import Path
import unittest

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from print_readability_cases import normalize_page_size


class PrintPageBox(unittest.TestCase):
    def test_changes_only_media_box_and_preserves_paint_streams(self):
        for size, width, height in [('A4', 210, 297), ('A5', 148, 210)]:
            with self.subTest(size=size), fitz.open() as doc:
                page = doc.new_page(width=width * 72 / 25.4 + .47, height=height * 72 / 25.4 - .31)
                page.insert_text((50, 90), 'AuthenticationService', fontsize=9)
                page.draw_line((50, 110), (200, 110), width=.6)
                streams = [doc.xref_stream(xref) for xref in page.get_contents()]
                before = page.get_text('dict')['blocks'][0]['lines'][0]['spans'][0]
                normalize_page_size(page, size)
                self.assertAlmostEqual(page.rect.width, width * 72 / 25.4, places=4)
                self.assertAlmostEqual(page.rect.height, height * 72 / 25.4, places=4)
                self.assertEqual([doc.xref_stream(xref) for xref in page.get_contents()], streams)
                after = page.get_text('dict')['blocks'][0]['lines'][0]['spans'][0]
                self.assertEqual(after['text'], before['text'])
                self.assertEqual(after['size'], before['size'])
                self.assertEqual(after['bbox'][0], before['bbox'][0])
                self.assertAlmostEqual(page.get_drawings()[0]['width'], .6, places=6)


if __name__ == '__main__':
    unittest.main()
