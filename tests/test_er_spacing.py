"""Independent clearance acceptance rejects lost ink space and detached paths."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from verify_er_spacing import spacing_metrics, spacing_failures, relation_bindings


def observation():
    table = dict(name='ACCOUNT', box=dict(x=0,y=0,width=100,height=40), outerStroke=2,
        rules=[dict(box=dict(x=50,y=10,width=0,height=30),stroke=2)],
        rows=[dict(index=0,box=dict(x=0,y=10,width=100,height=30),
            cells=[dict(kind='attribute-name',text='accountIdentifier',box=dict(x=3,y=15,width=44,height=12))])])
    ledger = deepcopy(table)
    ledger['name'] = 'LEDGER'
    ledger['box']['x'] = 150
    ledger['rules'][0]['box']['x'] = 200
    ledger['rows'][0]['box']['x'] = 150
    ledger['rows'][0]['cells'][0]['box']['x'] = 153
    return dict(units='css-px-at-intrinsic-svg-size',pointPerPixel=.75,tables=[table,ledger],
        relations=[dict(id=str(i),start=dict(table='ACCOUNT',distance=0),end=dict(table='LEDGER',distance=0)) for i in range(2)])


class ErSpacingAcceptanceTests(unittest.TestCase):
    def test_preserves_clearance_after_removing_half_stroke(self):
        result = spacing_metrics(observation())
        self.assertEqual([r['leftPt'] for r in result],[1.5,1.5])
        self.assertEqual([r['rightPt'] for r in result],[1.5,1.5])
        self.assertEqual(spacing_failures(observation()),[])

    def test_counts_painted_stroke_not_geometric_centerline(self):
        row = observation()
        row['tables'][0]['outerStroke'] = 4
        self.assertEqual(len(spacing_failures(row)),1)
        self.assertEqual(spacing_metrics(row)[0]['leftPt'],.75)

    def test_rejects_finite_but_visually_tight_padding(self):
        row = observation()
        row['tables'][0]['rows'][0]['cells'][0]['box']['x'] = 1.5
        self.assertEqual(len(spacing_failures(row)),1)

    def test_rejects_text_crossing_a_rule(self):
        row = observation()
        row['tables'][0]['rows'][0]['cells'][0]['box']['width'] = 48
        self.assertLess(spacing_metrics(row)[0]['rightPt'],0)

    def test_unpainted_or_missing_geometry_is_not_an_improvement(self):
        row = observation()
        row['tables'][0]['outerStroke'] = 0
        with self.assertRaises(ValueError):
            spacing_metrics(row)

    def test_duplicate_rules_cannot_hide_the_thicker_ink(self):
        row = observation()
        row['tables'][0]['rules'].append(dict(box=dict(x=50,y=10,width=0,height=30),stroke=4))
        self.assertEqual(spacing_metrics(row)[0]['rightPt'],.75)

    def test_nan_geometry_is_rejected(self):
        row = observation()
        row['tables'][0]['rows'][0]['cells'][0]['box']['width'] = float('nan')
        with self.assertRaises(ValueError):
            spacing_metrics(row)

    def test_preserves_two_directional_relationships(self):
        self.assertEqual(relation_bindings(observation()),[('0','ACCOUNT','LEDGER'),('1','ACCOUNT','LEDGER')])

    def test_disconnected_endpoint_is_not_a_semantic_match(self):
        row = observation()
        row['relations'][0]['start']['distance'] = 50
        with self.assertRaises(ValueError):
            relation_bindings(row)

    def test_duplicate_relationship_identity_is_rejected(self):
        row = observation()
        row['relations'][1]['id'] = '0'
        with self.assertRaises(ValueError):
            relation_bindings(row)

    def test_both_ends_in_one_table_is_rejected(self):
        row = observation()
        row['relations'][0]['end']['table'] = 'ACCOUNT'
        with self.assertRaises(ValueError):
            relation_bindings(row)


if __name__ == '__main__':
    unittest.main()
