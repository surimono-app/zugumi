"""Both versions must meet the strict theme contract without layout changes."""

from copy import deepcopy
import unittest

from inspect_sequence_layout_theme import validate_pair
from test_sequence_theme_contract import pair as correction_pair


def pair():
    strict = correction_pair()['afterStrict']
    return {'beforeStrict': deepcopy(strict), 'afterStrict': deepcopy(strict)}


class SequenceLayoutThemeGate(unittest.TestCase):
    def test_both_strict_versions_pass(self):
        validate_pair(pair(), 'both strict')

    def test_no_relaxation_or_colour_error_in_either_version(self):
        for phase in ('beforeStrict', 'afterStrict'):
            for kind in ('failed', 'relaxed', 'colour', 'missing activation', 'diagnosis'):
                with self.subTest(phase=phase, kind=kind):
                    changed = pair()
                    row = changed[phase]
                    if kind == 'failed': row['ok'] = False
                    if kind == 'relaxed': row['request']['allowThemeDifferences'] = ['colors.rule']
                    if kind == 'colour': row['activations'][0]['stroke'] = 'rgb(0, 0, 0)'
                    if kind == 'missing activation': row['activations'].pop()
                    if kind == 'diagnosis': row['diagnostics'] = [{'code': 'theme-unapplied'}]
                    with self.assertRaises(AssertionError):
                        validate_pair(changed, kind)

    def test_authored_highlight_and_protected_geometry_are_retained(self):
        for key, value in (
            ('geometry', []), ('text', []), ('semanticFills', []),
            ('placement', {'widthPt': 222, 'heightPt': 315.75}),
        ):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                changed = pair(); changed['afterStrict'][key] = value
                validate_pair(changed, key)


if __name__ == '__main__':
    unittest.main()
