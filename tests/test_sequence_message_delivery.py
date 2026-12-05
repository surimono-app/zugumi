"""Guard the explicit retained-contact policy in the image delivery check."""
from copy import deepcopy
import unittest

from inspect_sequence_message_delivery import validate_message_pixels


def clear_row():
    return {
        'id': 'seq-message-middle-active', 'paper': 'A5', 'phase': 'after',
        'expectedContactTexts': [],
        'visibility': {'svgUnchanged': True},
        'sourceAudit': {'complete': True},
        'loadedFonts': [{'status': 'loaded'}],
        'embeddedFonts': [{'bytes': 100}],
        'imagePixelProof': {
            'threshold': 8,
            'identity': {'differentPixels': 0},
            'glyphs': [{'text': 'inspect', 'inkHiddenPixels': 0, 'messageHiddenPixels': 5}],
        },
    }


class MessageDeliveryContract(unittest.TestCase):
    def test_clear_character_accepts_both_independent_controls(self):
        validate_message_pixels(clear_row())

    def test_new_ink_contact_is_not_success(self):
        row = clear_row()
        row['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = 1
        with self.assertRaises(AssertionError):
            validate_message_pixels(row)

    def test_control_must_remove_each_observed_glyph(self):
        row = clear_row()
        row['imagePixelProof']['glyphs'][0]['messageHiddenPixels'] = 0
        with self.assertRaises(AssertionError):
            validate_message_pixels(row)

    def test_identity_and_threshold_remain_fixed(self):
        for field, value in [('threshold', 9), ('identity', {'differentPixels': 1})]:
            row = clear_row()
            row['imagePixelProof'][field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                validate_message_pixels(row)

    def test_residual_contact_cannot_be_added_to_the_allowance(self):
        row = clear_row()
        row['expectedContactTexts'] = ['inspect']
        row['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = 1
        with self.assertRaises(AssertionError):
            validate_message_pixels(row)

    def test_named_limitation_must_still_have_measured_contact(self):
        row = clear_row()
        row.update(id='seq-height-par-branches', expectedContactTexts=['inspected', 'persisted', 'authorize', 'authorized'])
        row['imagePixelProof']['glyphs'] = [
            {'text': text, 'inkHiddenPixels': 3, 'messageHiddenPixels': 5}
            for text in row['expectedContactTexts']
        ]
        validate_message_pixels(row)
        missing = deepcopy(row)
        missing['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = 0
        with self.assertRaises(AssertionError):
            validate_message_pixels(missing)

    def test_negative_pixel_counts_cannot_hide_a_contact(self):
        row = clear_row()
        row['imagePixelProof']['glyphs'][0]['inkHiddenPixels'] = -1
        with self.assertRaises(AssertionError):
            validate_message_pixels(row)

    def test_baseline_control_requires_every_known_contact(self):
        row = clear_row()
        row.update(phase='before', expectedContactTexts=['inspect', 'inspected', 'persist', 'persisted'])
        row['imagePixelProof']['glyphs'] = [
            {'text': text, 'inkHiddenPixels': 3, 'messageHiddenPixels': 5}
            for text in row['expectedContactTexts']
        ]
        validate_message_pixels(row)
        row['imagePixelProof']['glyphs'].pop()
        with self.assertRaises(AssertionError):
            validate_message_pixels(row)


if __name__ == '__main__':
    unittest.main()
