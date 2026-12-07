"""Known browser host language may complete only an absent SVG root language."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_rc24 import canonical_svg_signature


class CanonicalSvgLanguageTests(unittest.TestCase):
    @staticmethod
    def svg(attributes="", child=""):
        return f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}><g {child}><text>InventoryTransactionReady</text></g></svg>'

    def test_missing_root_matches_the_known_japanese_browser_host(self):
        self.assertEqual(canonical_svg_signature(self.svg()), canonical_svg_signature(self.svg('lang="ja"')))

    def test_an_explicit_different_language_is_preserved(self):
        self.assertNotEqual(canonical_svg_signature(self.svg()), canonical_svg_signature(self.svg('lang="en"')))
        self.assertEqual(canonical_svg_signature(self.svg(), inherited_language="en"),
                         canonical_svg_signature(self.svg('lang="en"'), inherited_language="en"))

    def test_explicit_empty_language_is_not_replaced(self):
        self.assertNotEqual(canonical_svg_signature(self.svg()), canonical_svg_signature(self.svg('lang=""')))

    def test_xml_language_prevents_root_completion_even_when_empty(self):
        for value in ("", "ja", "en"):
            raw = self.svg(f'xml:lang="{value}"')
            self.assertEqual(canonical_svg_signature(raw), canonical_svg_signature(raw, inherited_language=None))
            self.assertNotEqual(canonical_svg_signature(raw), canonical_svg_signature(self.svg('lang="ja"')))

    def test_child_language_is_preserved_and_never_completed(self):
        self.assertNotEqual(canonical_svg_signature(self.svg(child='lang="ja"')),
                            canonical_svg_signature(self.svg(child='lang="en"')))
        self.assertNotEqual(canonical_svg_signature(self.svg()),
                            canonical_svg_signature(self.svg(child='lang="ja"')))

    def test_none_retains_strict_attribute_comparison(self):
        self.assertNotEqual(canonical_svg_signature(self.svg(), inherited_language=None),
                            canonical_svg_signature(self.svg('lang="ja"'), inherited_language=None))


if __name__ == "__main__":
    unittest.main()
