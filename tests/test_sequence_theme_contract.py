"""The theme gate must reject damaged colour, geometry and semantic fills."""
from copy import deepcopy
import unittest

from inspect_sequence_theme_contract import validate_pair


def pair():
    before = {
        'ok': True, 'sourcePreserved': True, 'fits': True,
        'request': {'mode': 'view', 'allowThemeDifferences': ['colors.rule']},
        'geometry': [{'tag': 'rect', 'values': {'x': '15', 'width': '10'}}],
        'placement': {'widthPt': 223.5, 'heightPt': 315.75},
        'text': ['Service', 'begin', 'accepted'],
        'semanticFills': ['rgb(245, 235, 220)'],
        'activations': [dict(stroke='rgb(187, 214, 212)', fill='rgb(219, 233, 232)') for _ in range(2)],
    }
    after = deepcopy(before)
    after.update(theme={'colors': {'rule': '#285560'}}, diagnostics=[], ruleColors=['rgb(40, 85, 96)'])
    after['request'] = {'mode': 'proof', 'allowThemeDifferences': []}
    for activation in after['activations']:
        activation['stroke'] = 'rgb(40, 85, 96)'
    return dict(beforeStrict={'ok': False, 'request': {'mode': 'proof', 'allowThemeDifferences': []}, 'diagnostics': [{'code': 'theme-unapplied', 'path': 'colors.rule'}]},
                beforeRendered=before, afterStrict=after)


class ThemeContractGate(unittest.TestCase):
    def test_valid_correction(self):
        validate_pair(pair(), 'valid')

    def test_rejects_invalid_changes(self):
        mutations = {
            'wrong activation colour': lambda a: a['activations'][0].update(stroke='rgb(187, 214, 212)'),
            'missing nested activation': lambda a: a['activations'].pop(),
            'altered geometry': lambda a: a['geometry'][0]['values'].update(x='16'),
            'altered physical size': lambda a: a['placement'].update(widthPt=222),
            'lost authored highlight': lambda a: a.update(semanticFills=['rgb(255, 255, 255)']),
            'changed activation fill': lambda a: a['activations'][0].update(fill='rgb(255, 255, 255)'),
            'lost text': lambda a: a['text'].pop(),
            'relaxed theme diagnosis': lambda a: a.update(diagnostics=[{'code': 'theme-unapplied'}]),
            'incorrect other rule': lambda a: a['ruleColors'].append('rgb(0, 0, 0)'),
            'relaxed request': lambda a: a['request'].update(allowThemeDifferences=['colors.rule']),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                changed = pair(); mutate(changed['afterStrict'])
                with self.assertRaises(AssertionError):
                    validate_pair(changed, name)

    def test_requires_actual_baseline_failure(self):
        changed = pair(); changed['beforeStrict']['ok'] = True
        with self.assertRaises(AssertionError):
            validate_pair(changed, 'missing baseline reproduction')


if __name__ == '__main__':
    unittest.main()
