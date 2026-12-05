"""Saved table reinspection rejects altered row ownership, paint and geometry."""

from copy import deepcopy
import unittest

from inspect_saved_er_paper_fit import compare_measurements


class SavedErTableTests(unittest.TestCase):
    def test_rounding_only_is_allowed_but_row_role_paint_and_box_changes_are_rejected(self):
        original = {'coordinateSpace': 'svg-root', 'tables': [{'name': 'ACCOUNT',
                    'rows': [{'index': 0, 'cells': [{'kind': 'attribute-keys', 'text': 'PK',
                    'box': {'x': 2.0, 'y': 5.0, 'width': 8.0, 'height': 9.0},
                    'paint': [['PK', 'rgb(0, 0, 0)', 'sans-serif', '400', 'normal', 'none']]}]}]}],
                    'captions': []}
        measured = deepcopy(original)
        measured['tables'][0]['rows'][0]['cells'][0]['box']['x'] += .00001
        self.assertLess(compare_measurements(original, measured, 'fixture'), .0001)
        for mutation in ('box', 'row', 'role', 'paint', 'missing', 'nan', 'type'):
            bad = deepcopy(original)
            row = bad['tables'][0]['rows'][0]
            cell = row['cells'][0]
            if mutation == 'box':
                cell['box']['y'] += .1
            elif mutation == 'row':
                row['index'] = 1
            elif mutation == 'role':
                cell['kind'] = 'attribute-name'
            elif mutation == 'paint':
                cell['paint'][0][1] = 'rgb(255, 255, 255)'
            elif mutation == 'missing':
                cell.pop('text')
            elif mutation == 'nan':
                cell['box']['width'] = float('nan')
            else:
                row['index'] = False
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                compare_measurements(original, bad, 'fixture')


if __name__ == '__main__':
    unittest.main()
