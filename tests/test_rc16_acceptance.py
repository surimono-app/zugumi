"""The RC16 verifier must reject stale evidence and weakened routing claims."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_rc16 import RC15_CORE_SHA256, receipt, validate_flow_pair, validate_inventory, validate_ordinary_edges, validate_performance_pair, validate_route_preferences, validate_stress_pair, validate_type_pair


def flow():
    return {'fits': True, 'diagnostics': [], 'signature': 'source-meaning',
            'nodes': 3, 'edges': 3, 'groups': 0, 'shapes': [['a', 'rect']],
            'bends': 4, 'crossings': 0, 'contacts': 0, 'smallestTextPt': 7.5}


def timing():
    return {'ok': True, 'sourcePreserved': True, 'stableSamples': True, 'signature': 'source-meaning',
            'fits': True, 'diagnostics': [], 'smallestTextPt': 7.5,
            'nodes':3,'edges':2,'groups':0,'verifiedSvgSamples':8,
            'svgInventory':{'nodes':3,'edges':2,'groups':0},
            'negativeControls':{'missingNode':True,'missingEdge':True},
            'elapsedMs': [20, 21, 22, 23, 24, 25, 26], 'medianMs': 23, 'maxMs': 26}


def stress(count=500):
    refused = count > 500
    return {'sourceEdges':count, 'mode':'view', 'sourcePreserved':True,
            'ok':not refused, 'svgPresent':not refused, 'layoutEdges':0 if refused else count,
            'svgEdges':0 if refused else count, 'elapsedMs':1000, 'maxTimerGapMs':1002,
            'diagnostics':[{'code':'source-edge-limit' if refused else 'paper.overflow',
                            'message':'線は500本まで', 'engine':'print'}]}


class Rc16AcceptanceTests(unittest.TestCase):
    def test_inventory_rejects_missing_extra_and_duplicate_sources(self):
        validate_inventory(['a', 'b'], ['a', 'b'], 'sources')
        for observed in (['a'], ['a', 'b', 'c'], ['a', 'a']):
            with self.assertRaisesRegex(ValueError, 'inventory'):
                validate_inventory(observed, ['a', 'b'], 'sources')

    def test_receipt_rejects_old_core_and_non_rc15_baseline(self):
        record = {'coreSHA256': 'a'*64, 'beforeSHA256': RC15_CORE_SHA256,
                  'externalRequests': [], 'pageErrors': []}
        with patch('verify_rc16.read', return_value=record):
            self.assertIs(receipt('x', 'a'*64, baseline=True), record)
            with self.assertRaisesRegex(ValueError, 'stale core'):
                receipt('x', 'b'*64)
            record['beforeSHA256'] = 'c'*64
            with self.assertRaisesRegex(ValueError, 'RC15 reference'):
                receipt('x', 'a'*64, baseline=True)

    def test_runtime_or_external_network_failure_is_not_hidden(self):
        for field in ('pageErrors', 'externalRequests'):
            with patch('verify_rc16.read', return_value={'coreSHA256': 'a'*64, field:['failure']}):
                with self.assertRaisesRegex(ValueError, 'runtime/network'):
                    receipt('x', 'a'*64)

    def test_flow_pair_preserves_meaning_shapes_and_minimum_font(self):
        before = flow()
        validate_flow_pair(before, deepcopy(before), 'edge')
        for field, replacement in [('signature', 'changed'), ('edges', 2), ('shapes', []), ('smallestTextPt', 7.3)]:
            after = deepcopy(before); after[field] = replacement
            with self.assertRaises(ValueError):
                validate_flow_pair(before, after, 'edge')

    def test_flow_accepts_nominal_type_after_enlargement_but_keeps_geometry_gate(self):
        before = flow(); before.update(bodyPt=10.8, smallestTextPt=9)
        after = deepcopy(before); after.update(bodyPt=9, smallestTextPt=7.5)
        validate_flow_pair(before, after, 'normal-size', no_more_bends=True)
        after['crossings'] = 1
        with self.assertRaisesRegex(ValueError, 'crossings'):
            validate_flow_pair(before, after, 'normal-size', no_more_bends=True)
        after.update(crossings=0, bodyPt=8.5)
        with self.assertRaisesRegex(ValueError, 'font'):
            validate_flow_pair(before, after, 'normal-size')

    def test_flow_geometry_cannot_trade_crossings_for_fewer_bends(self):
        before = flow(); after = deepcopy(before)
        after.update(bends=2, crossings=1)
        with self.assertRaisesRegex(ValueError, 'crossings'):
            validate_flow_pair(before, after, 'edge')
        after.update(crossings=0, contacts=1)
        with self.assertRaisesRegex(ValueError, 'contacts'):
            validate_flow_pair(before, after, 'edge')

    def test_ordinary_edge_regression_cannot_be_offset_by_another_improved_edge(self):
        edge = lambda id_,points: {'id':id_,'start':id_+'a','end':id_+'b','points':[{'x':x,'y':y} for x,y in points]}
        before = {'edges':2,'bends':4,'edgesGeometry':[edge('a',[(0,0),(0,10)]),
                  edge('b',[(20,0),(20,3),(23,3),(23,7),(26,7),(26,10)])]}
        after = {'edges':2,'bends':4,'edgesGeometry':[edge('a',[(0,0),(0,4),(3,4),(3,10)]),
                 edge('b',[(20,0),(20,3),(26,3),(26,10)])]}
        validate_ordinary_edges(before,deepcopy(before),'ordinary')
        with self.assertRaisesRegex(ValueError, 'individual ordinary edge'):
            validate_ordinary_edges(before,after,'ordinary')

    def test_ordinary_geometry_cannot_omit_the_same_straight_edge_in_both_versions(self):
        row = {'edges':2,'bends':0,'edgesGeometry':[{'id':'a','start':'x','end':'y',
                'points':[{'x':0,'y':0},{'x':0,'y':10}]}]}
        with self.assertRaisesRegex(ValueError, 'geometry count'):
            validate_ordinary_edges(row,deepcopy(row),'ordinary')

    def test_return_routing_may_add_necessary_bends_without_hiding_a_new_limit(self):
        before = flow(); after = deepcopy(before); after['bends'] = 6
        validate_flow_pair(before, after, 'return')
        with self.assertRaisesRegex(ValueError, 'bends'):
            validate_flow_pair(before, after, 'ordinary', no_more_bends=True)
        after['fits'] = False; after['diagnostics'] = [{'code':'paper.overflow'}]
        with self.assertRaisesRegex(ValueError, 'paper'):
            validate_flow_pair(before, after, 'return')

    def test_performance_recomputes_median_and_max_from_all_samples(self):
        before = timing(); after = deepcopy(before)
        validate_performance_pair(before, after, 'timing', samples=7)
        after['elapsedMs'] = [20, 21, 22, 23, 24, 25, 7000]
        with self.assertRaisesRegex(ValueError, 'samples'):
            validate_performance_pair(before, after, 'timing', samples=7)
        after['maxMs'] = 7000
        with self.assertRaisesRegex(ValueError, 'time bound'):
            validate_performance_pair(before, after, 'timing', samples=7)

    def test_performance_cannot_count_missing_relationships_as_a_speedup(self):
        before = timing(); after = deepcopy(before); after['signature'] = 'missing edge'
        with self.assertRaisesRegex(ValueError, 'meaning'):
            validate_performance_pair(before, after, 'timing', samples=7)

    def test_performance_checks_stability_of_every_measured_sample(self):
        before = timing(); after = deepcopy(before); after['stableSamples'] = False
        with self.assertRaisesRegex(ValueError, 'sample stability'):
            validate_performance_pair(before, after, 'timing', samples=7)

    def test_performance_rejects_incomplete_svg_even_when_the_model_is_complete(self):
        before = timing(); after = deepcopy(before); after['svgInventory']['edges'] = 1
        with self.assertRaisesRegex(ValueError, 'SVG integrity'):
            validate_performance_pair(before,after,'svg',samples=7)
        after = deepcopy(before); after['negativeControls']['missingNode'] = False
        with self.assertRaisesRegex(ValueError, 'missing-SVG'):
            validate_performance_pair(before,after,'svg',samples=7)

    def test_routing_recomputes_straightness_without_trusting_reported_totals(self):
        spec = {'direction': 'TB', 'routing': {'straightEdges': [['a', 'b']], 'returnExits': []}}
        layout = {'markerSize': 5, 'edges': [{'id': 'e', 'start': 'a', 'end': 'b',
                  'points': [{'x': 10, 'y': 10}, {'x': 10, 'y': 30}]}]}
        self.assertEqual(validate_route_preferences(layout, spec, 'route')['focusedStraightCount'], 1)
        layout['edges'][0]['points'] = [{'x': 10, 'y': 10}, {'x': 10, 'y': 18},
                                     {'x': 14, 'y': 18}, {'x': 14, 'y': 30}]
        with self.assertRaisesRegex(ValueError, 'required straight'):
            validate_route_preferences(layout, spec, 'route')

    def test_return_exit_uses_each_declared_direction_and_rejects_sideways_exit(self):
        sides = {'TB': (0, 10), 'BT': (0, -10), 'LR': (10, 0), 'RL': (-10, 0)}
        for direction, (dx, dy) in sides.items():
            spec = {'direction': direction, 'routing': {'straightEdges': [],
                    'returnExits': [{'start': 'b', 'end': 'a', 'direction': direction}]}}
            layout = {'markerSize': 5, 'edges': [{'id': 'e', 'start': 'b', 'end': 'a',
                      'points': [{'x': 20, 'y': 20}, {'x': 20 + dx, 'y': 20 + dy}]}]}
            self.assertEqual(validate_route_preferences(layout, spec, 'return')['returnExitCount'], 1)
            layout['edges'][0]['points'][1] = {'x': 20 + dy, 'y': 20 + dx}
            with self.assertRaisesRegex(ValueError, 'return exit'):
                validate_route_preferences(layout, spec, 'return')

    def test_type_can_return_from_enlarged_to_nominal_but_cannot_shrink_normal_text(self):
        self.assertEqual(validate_type_pair({'node':10.8, 'edge':9}, {'node':9, 'edge':7.5}, 'type'), 'normal-size-selection')
        with self.assertRaisesRegex(ValueError, 'normal-size type shrank'):
            validate_type_pair({'node':9, 'edge':7.5}, {'node':8.5, 'edge':7.5}, 'type')
        with self.assertRaisesRegex(ValueError, 'type floor'):
            validate_type_pair({'node':9, 'edge':7.5}, {'node':9, 'edge':7.3}, 'type')

    def test_safe_fallback_requires_a_measurable_margin_constraint(self):
        spec = {'direction':'RL', 'routing':{'straightEdges':[],
                'returnExits':[{'start':'retry','end':'begin','direction':'RL'}],
                'safeFallbackEdges':[{'start':'retry','end':'begin','preserveExitSide':'bottom','requireUnchanged':True}]}}
        layout = {'width':50,'height':50,'markerSize':5,
                  'nodes':[{'id':'retry','x':3,'y':3,'width':10,'height':10,'paint':{'strokeWidth':0}}],
                  'edges':[{'id':'r','start':'retry','end':'begin','points':[{'x':8,'y':13},{'x':8,'y':18.3}]}]}
        self.assertEqual(validate_route_preferences(layout,spec,'fallback')['safeFallbackCount'],1)
        layout['nodes'][0]['x']=8
        with self.assertRaisesRegex(ValueError, 'margin constraint'):
            validate_route_preferences(layout,spec,'fallback')

    def test_stress_rejects_missing_edges_and_relaxed_500_edge_limit(self):
        before = stress(); after = deepcopy(before)
        validate_stress_pair(before,after,500,'view','limit')
        after['svgEdges'] = 499
        with self.assertRaisesRegex(ValueError, 'all edges'):
            validate_stress_pair(before,after,500,'view','limit')
        before = stress(501); after = deepcopy(before)
        validate_stress_pair(before,after,501,'view','refusal')
        after.update(ok=True,svgPresent=True)
        with self.assertRaisesRegex(ValueError, 'edge limit'):
            validate_stress_pair(before,after,501,'view','refusal')

    def test_stress_rejects_undefined_timing_and_long_event_loop_blockage(self):
        before = stress(); after = deepcopy(before); after['maxTimerGapMs'] = float('nan')
        with self.assertRaisesRegex(ValueError, 'clocks'):
            validate_stress_pair(before,after,500,'view','stress')
        after['maxTimerGapMs'] = 4000
        with self.assertRaisesRegex(ValueError, 'timing bound'):
            validate_stress_pair(before,after,500,'view','stress')


if __name__ == '__main__':
    unittest.main()
