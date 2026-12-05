"""A physical proof must print the measured route, even when its text is unchanged."""

from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from make_development_reader import portable
from print_readability_cases import verified_svg


def source(route):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="60pt" '
            f'viewBox="0 0 100 60"><path d="{route}" fill="none" stroke="#222"/>'
            '<text x="10" y="12" font-family="Noto Sans CJK JP" font-size="12">受付</text></svg>')


CURRENT = source("M11 20 L11 50")
OLD = source("M10 20 L10 30 L12 30 L12 50")


class PrintSvgIdentityTest(unittest.TestCase):
    def write(self, directory, raw=CURRENT, drawn=CURRENT):
        artwork = Path(directory) / "raw"
        artwork.mkdir()
        filename = "route-A5.svg"
        (artwork / filename).write_text(raw)
        figure = Path(directory) / filename
        figure.write_text(portable(drawn))
        result = {"svgFile": filename, "svgSHA256": sha256(CURRENT.encode()).hexdigest()}
        return artwork, result, figure

    def test_accepts_the_same_measured_svg_with_reproducible_font_embedding(self):
        with TemporaryDirectory() as directory:
            artwork, result, figure = self.write(directory)
            self.assertEqual(verified_svg(artwork, result, figure), portable(CURRENT))

    def test_rejects_old_routing_with_identical_text_page_size_and_font_size(self):
        old, current = (ElementTree.fromstring(svg) for svg in (OLD, CURRENT))
        self.assertEqual(old.attrib, current.attrib)
        self.assertEqual(ElementTree.tostring(old[-1]), ElementTree.tostring(current[-1]))
        with TemporaryDirectory() as directory:
            artwork, result, figure = self.write(directory, drawn=OLD)
            with self.assertRaisesRegex(AssertionError, "print SVG differs"):
                verified_svg(artwork, result, figure)

    def test_rejects_a_replaced_raw_svg_even_if_its_print_copy_matches(self):
        with TemporaryDirectory() as directory:
            artwork, result, figure = self.write(directory, raw=OLD, drawn=OLD)
            with self.assertRaisesRegex(AssertionError, "measured SVG hash"):
                verified_svg(artwork, result, figure)


if __name__ == "__main__":
    unittest.main()
