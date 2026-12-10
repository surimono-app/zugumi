"""The ER drawing comparison must preserve meaningful SVG differences."""

from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'),
               str(Path(__file__).resolve().parent)]
from inspect_er_layout_width_budget_public import canonical_er_svg, conditions, without_width_budget


def drawing(path='M0 0 C1 0 8 0 10 0', *, color='black', label='Identifier', identifier='first'):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" id="{identifier}">'
            f'<defs><marker id="{identifier}-marker"><path d="M0 0 L1 1" fill="{color}"/></marker></defs>'
            f'<path d="{path}" marker-end="url(#{identifier}-marker)" stroke="{color}"/>'
            f'<text>{label}</text></svg>')


class ErWidthBudgetPublicEquivalenceTests(unittest.TestCase):
    def test_matrix_has_exactly_fifty_unique_conditions_and_protected_controls(self):
        rows = conditions()
        self.assertEqual(len(rows), 50)
        self.assertEqual(len({row['id'] for row in rows}), 50)
        self.assertEqual(sum(row.get('forbidBudget', False) for row in rows), 6)
        self.assertEqual(sum(row['requireBudget'] for row in rows), 4)

    def test_only_proven_straight_monotone_cubic_controls_are_equivalent(self):
        expected = canonical_er_svg(drawing())
        self.assertEqual(expected, canonical_er_svg(drawing('M0 0 C2 0 6 0 10 0')))
        for path in ('M0 0 C2 1 6 0 10 0', 'M0 0 C2 0 6 0 11 0',
                     'M0 0 C8 0 2 0 10 0', 'M0 0 C-2 0 6 0 10 0'):
            with self.subTest(path=path):
                self.assertNotEqual(expected, canonical_er_svg(drawing(path)))

    def test_generated_identifiers_keep_their_resolved_marker_references(self):
        self.assertEqual(canonical_er_svg(drawing(identifier='first')),
                         canonical_er_svg(drawing(identifier='second')))
        broken = drawing().replace('url(#first-marker)', 'url(#unknown)')
        self.assertNotEqual(canonical_er_svg(drawing()), canonical_er_svg(broken))

    def test_text_whitespace_marker_paint_and_stroke_remain_strict(self):
        expected = canonical_er_svg(drawing())
        for raw in (drawing(label='OtherIdentifier'), drawing(label=' Identifier'),
                    drawing(color='red'), drawing().replace('stroke="black"', 'stroke="blue"')):
            with self.subTest(raw=raw):
                self.assertNotEqual(expected, canonical_er_svg(raw))

    def test_only_the_new_trial_metadata_is_removed_without_mutating_the_input(self):
        native = dict(considered=1, trials=[dict(strategy='standard', widthPt=400,
                                               erWidthBudget=dict(requiredWidthPt=500))])
        self.assertEqual(without_width_budget(native),
                         dict(considered=1, trials=[dict(strategy='standard', widthPt=400)]))
        self.assertIn('erWidthBudget', native['trials'][0])
        changed = dict(native, unknownField=1)
        self.assertIn('unknownField', without_width_budget(changed))


if __name__ == '__main__':
    unittest.main()
