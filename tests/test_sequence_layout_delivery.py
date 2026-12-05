"""Final image checks distinguish clean layouts from the retained A4 control."""

from copy import deepcopy
import unittest

from inspect_sequence_layout_delivery import check_case, glyph_pixel_region


def clean_case():
    return {
        'requiresClear': True,
        'visibility': {'svgUnchanged': True, 'captionContacts': [],
                       'frameContacts': [], 'backgroundContacts': []},
        'sourceAudit': {'complete': True, 'wordSplits': 0},
        'loadedFonts': [{'status': 'loaded'}],
        'embeddedFonts': [{'bytes': 128}],
        'imagePixelProof': {'identity': {'differentPixels': 0},
                            'glyphs': [{'captionHiddenPixels': 12, 'inkHiddenPixels': 0}]},
    }


class SequenceImageGate(unittest.TestCase):
    def test_clean_image_and_explicit_limited_control(self):
        check_case(clean_case())
        control = clean_case()
        control['requiresClear'] = False
        control['sourceAudit']['wordSplits'] = 6
        control['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = 1
        check_case(control)

    def test_semantic_geometry_cannot_be_hidden_by_caption_background(self):
        for field in ('captionContacts', 'frameContacts', 'backgroundContacts'):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                row = clean_case(); row['visibility'][field] = [{'kind': 'activation'}]
                check_case(row)

    def test_a_missing_glyph_or_changed_identity_image_fails(self):
        for mutation in ('missing glyph', 'interfering paint', 'identity drift', 'unloaded font'):
            with self.subTest(mutation=mutation), self.assertRaises(AssertionError):
                row = clean_case()
                if mutation == 'missing glyph': row['imagePixelProof']['glyphs'][0]['captionHiddenPixels'] = 0
                if mutation == 'interfering paint': row['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = 1
                if mutation == 'identity drift': row['imagePixelProof']['identity']['differentPixels'] = 1
                if mutation == 'unloaded font': row['loadedFonts'][0]['status'] = 'unloaded'
                check_case(row)

    def test_clean_result_cannot_masquerade_as_a_retained_limitation(self):
        row = deepcopy(clean_case()); row['requiresClear'] = False
        with self.assertRaises(AssertionError):
            check_case(row)


class GlyphPixelRegion(unittest.TestCase):
    def test_fractional_glyph_bounds_exclude_adjacent_lifeline_rows(self):
        self.assertEqual(glyph_pixel_region(100.25, 270.829, 18.5, 47.369,
                                           (1200, 1600)),
                         [100, 271, 119, 318])

    def test_half_pixel_bounds_include_left_and_exclude_right_centers(self):
        self.assertEqual(glyph_pixel_region(10.5, 20.5, 3, 2, (100, 100)),
                         [10, 20, 13, 22])

    def test_selection_matches_pixel_centers_and_clips_to_image(self):
        for bounds in ((2.2, 3.8, 4.4, 5.1), (-1.2, -0.8, 5, 4),
                       (8.2, 7.9, 4, 4), (4.49, 4.49, .02, .02)):
            with self.subTest(bounds=bounds):
                x, y, width, height = bounds
                left, top, right, bottom = glyph_pixel_region(*bounds, (10, 10))
                actual = {(column, row) for column in range(left, right)
                          for row in range(top, bottom)}
                expected = {(column, row) for column in range(10) for row in range(10)
                            if x <= column + .5 < x + width
                            and y <= row + .5 < y + height}
                self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
