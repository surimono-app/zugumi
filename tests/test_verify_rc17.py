"""RC17 evidence must describe the actual preserved drawing, not only totals."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from verify_rc17 import (
    RC16_CORE_SHA256, receipt, validate_dense_pair, validate_diagnostics,
    validate_saved_flow_svg, validate_saved_drawing, validate_loop_pair,
    canonical_note_path, validate_native_pair, validate_native_paper,
    validate_saved_native_svg,
)
from benchmark_dense_returns import layout_identity, validate_identity_pair


def dense_layout(count=500, after=False):
    strategies = ['original', 'compact', 'compact-width', 'balanced-type', 'minimum-type'] if count == 80 else ['original', 'minimum-type']
    trials = [{'strategy': strategy, 'fits': False, 'bodyPt': 9 if strategy != 'minimum-type' else 8,
               'score': 100+i+(1.25 if after else 0), 'crossings': 0, 'contacts': 0,
               'bends': count*2+4, 'detours': count-1, 'lanes': 1,
               'wordSplits': int(after), 'selected': i == 0}
              for i, strategy in enumerate(strategies)]
    if count == 80 and after:
        trials.insert(1, {**trials[0], 'strategy': 'rewrap', 'selected': False})
    assessment = {'strategy': 'original', 'fits': False, 'bodyPt': 9, 'smallestTextPt': 7.5,
                  'detours': count-1, 'crampedNodes': 0, 'singleGlyphLines': 0,
                  'wordSplits': int(after), 'overviewScale': .05,
                  'score': 100+(1.25 if after else 0),
                  'scoreParts': {'wrapping': 1.25 if after else 0, 'overflow': 50,
                                 'typography': 25, 'routing': 20, 'proportions': 5, 'turns': 0},
                  'lanes': 1, 'crossings': 0, 'contacts': 0, 'bends': count*2+4,
                  'shortApproaches': 0, 'candidates': len(trials), 'trials': trials}
    return {'nodes': [{'id': 'a', 'label': '照合', 'lines': ['照', '合'], 'x': 10, 'y': 20}],
            'edges': [{'id': f'e{i}', 'start': 'a', 'end': 'a', 'markerEnd': 'arrow',
                       'points': [{'x': 10, 'y': 20}, {'x': 30+i, 'y': 20}],
                       'printFit': {'mustRemainPartOfDrawing': True}}
                      for i in range(count)],
            'width': 100, 'height': 100, 'printFit': assessment}


def dense(after=False, count=500):
    return {'ok': True, 'sourcePreserved': True, 'fits': False,
            'svgInventory': {'nodes': 1, 'edges': count, 'groups': 0},
            'negativeControls': {'missingNode': True, 'missingEdge': True},
            'diagnostics': [{'code': 'paper.overflow', 'path': 'paper.widthPt', 'message': '本文超過'}],
            'smallestTextPt': 7.5, **layout_identity(json.dumps(dense_layout(count, after))),
            'verifiedSvgSamples': 8, 'elapsedMs': [901, 902, 903, 904, 905, 906, 907],
            'medianMs': 904, 'maxMs': 907, 'timerGapMs': [902, 903, 904, 905, 906, 907, 908],
            'medianTimerGapMs': 905, 'maxTimerGapMs': 908}


def native():
    return {'sourcePreserved': True, 'fits': False, 'text': '受付注文通知',
            'actors': 3, 'messages': [{'from': 0, 'to': 1}, {'from': 1, 'to': 2}],
            'diagnostics': [{'code': 'paper.overflow', 'path': 'paper.widthPt',
                             'expected': 118*72/25.4, 'actual': 350, 'message': '本文超過'}],
            'native': {'considered': 3, 'smallestTextPt': 9, 'overlappingLabels': 0,
                       'outsideLabels': 0, 'overfullLabels': 0},
            'dimensions': {'widthPt': 350, 'heightPt': 100}, 'minPaintPt': 9,
            'geometry': [['line', '0', '0', '10', '10']]}


class Rc17AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report = json.loads((ROOT / 'evidence/rc16/routing/routing-readability-chromium.json').read_text())
        cls.row = report['cases']['request-path-A4']['after']
        cls.svg = (ROOT / 'evidence/rc16/routing' / cls.row['svgFile']).read_text()

    def test_receipt_rejects_wrong_core_baseline_and_network(self):
        record = {'coreSHA256': 'a' * 64, 'beforeSHA256': RC16_CORE_SHA256,
                  'externalRequests': [], 'pageErrors': []}
        with patch('verify_rc17.read', return_value=record):
            self.assertIs(receipt('x', 'a' * 64, baseline=True), record)
            with self.assertRaisesRegex(ValueError, 'stale core'):
                receipt('x', 'b' * 64)
            record['beforeSHA256'] = 'c' * 64
            with self.assertRaisesRegex(ValueError, 'RC16 reference'):
                receipt('x', 'a' * 64, baseline=True)
            record['pageErrors'] = ['failure']
            with self.assertRaisesRegex(ValueError, 'runtime/network'):
                receipt('x', 'a' * 64)

    def test_saved_svg_matches_the_inspected_original(self):
        validate_saved_flow_svg(self.svg, self.row, 'original')

    def test_saved_svg_cannot_change_path_while_receipt_remains_clean(self):
        root = ET.fromstring(self.svg)
        edge = next(el for el in root.iter() if el.get('data-zg-rule') == 'edge')
        edge.set('d', edge.get('d').replace('73.000', '74.000', 1))
        with self.assertRaisesRegex(ValueError, 'saved SVG route'):
            validate_saved_flow_svg(ET.tostring(root, encoding='unicode'), self.row, 'changed')

    def test_saved_svg_cannot_drop_or_hide_a_node(self):
        for mutation in ('remove', 'hide'):
            root = ET.fromstring(self.svg)
            node = next(el for el in root.iter() if el.get('data-node'))
            if mutation == 'remove':
                next(parent for parent in root.iter() if node in list(parent)).remove(node)
            else:
                node.set('display', 'none')
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_saved_flow_svg(ET.tostring(root, encoding='unicode'), self.row, 'node')

    def test_saved_svg_cannot_change_text_marker_or_font(self):
        for mutation in ('text', 'marker', 'font'):
            root = ET.fromstring(self.svg)
            if mutation == 'marker':
                next(el for el in root.iter() if el.get('data-zg-rule') == 'edge').set('marker-end', 'none')
            else:
                text = next(el for el in root.iter() if el.tag.endswith('tspan') and el.text)
                if mutation == 'text':
                    text.text = text.text[1:]
                else:
                    text.set('font-size', '4px')
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_saved_flow_svg(ET.tostring(root, encoding='unicode'), self.row, 'paint')

    def test_hash_binding_rejects_substituted_printed_drawing(self):
        raw, printed = '<svg>measured route</svg>', '<svg>changed route</svg>'
        digest = lambda value: sha256(value.encode()).hexdigest()
        with self.assertRaisesRegex(ValueError, 'reproducible'):
            validate_saved_drawing(raw, printed, digest(raw), digest(printed), 'print', portable=lambda value: value)

    def test_required_diagnostics_cannot_be_removed_or_duplicated(self):
        validate_diagnostics(['paper-fold-unavailable'], ['paper-fold-unavailable'], 'fold')
        for actual in ([], ['paper-fold-unavailable', 'paper-fold-unavailable'], ['paper.overflow']):
            with self.subTest(actual=actual), self.assertRaisesRegex(ValueError, 'diagnostic'):
                validate_diagnostics(actual, ['paper-fold-unavailable'], 'fold')

    def test_dense_geometry_and_all_timing_samples_are_bound(self):
        before = dense()
        validate_dense_pair(before, dense(after=True), 500, 'dense')
        for key, value in [('drawingSHA256', 'e' * 64), ('layoutSHA256', before['layoutSHA256']),
                           ('verifiedSvgSamples', 7),
                           ('medianMs', 1), ('maxTimerGapMs', 1), ('smallestTextPt', 7),
                           ('diagnostics', []), ('fits', True)]:
            after = dense(after=True)
            after[key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                validate_dense_pair(before, after, 500, 'dense')

    def test_dense_missing_svg_or_nonfinite_timings_cannot_pass(self):
        before = dense()
        mutations = [lambda r: r['svgInventory'].update(edges=499),
                     lambda r: r['negativeControls'].update(missingEdge=False),
                     lambda r: r['elapsedMs'].__setitem__(0, float('nan')),
                     lambda r: r['timerGapMs'].__setitem__(0, float('inf'))]
        for mutate in mutations:
            after = dense(after=True)
            mutate(after)
            with self.assertRaises(ValueError):
                validate_dense_pair(before, after, 500, 'dense')

    def test_dense_nonfinite_font_cannot_validate_even_when_identities_match(self):
        for value in (float('nan'), float('inf')):
            row = dense()
            row['smallestTextPt'] = value
            after = dense(after=True)
            after['smallestTextPt'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_dense_pair(row, after, 500, 'dense')

    def test_dense_assessment_changes_do_not_exclude_any_nested_drawing_data(self):
        for count in (80, 500):
            before = layout_identity(json.dumps(dense_layout(count)))
            after = layout_identity(json.dumps(dense_layout(count, after=True)))
            validate_identity_pair(before, after, count)
            self.assertEqual(before['drawingSHA256'], after['drawingSHA256'])
            self.assertNotEqual(before['layoutSHA256'], after['layoutSHA256'])
            mutations = {
                'coordinate': lambda r: r['edges'][0]['points'][0].update(x=11),
                'text': lambda r: r['nodes'][0].update(label='照'),
                'line': lambda r: r['nodes'][0].update(lines=['照合']),
                'endpoint': lambda r: r['edges'][0].update(end='b'),
                'arrow': lambda r: r['edges'][0].update(markerEnd='circle'),
                'nested printFit': lambda r: r['edges'][0]['printFit'].update(mustRemainPartOfDrawing=False),
            }
            for name, mutate in mutations.items():
                layout = dense_layout(count, after=True)
                mutate(layout)
                with self.subTest(count=count, mutation=name), self.assertRaisesRegex(ValueError, 'drawing geometry'):
                    validate_identity_pair(before, layout_identity(json.dumps(layout)), count)

    def test_dense_print_metadata_only_accepts_the_observed_word_penalty(self):
        for count in (80, 500):
            before = dense(count=count)
            validate_dense_pair(before, dense(after=True, count=count), count, 'dense')
            mutations = {
                'physical type': lambda r: r.update(bodyPt=8),
                'floor': lambda r: r.update(smallestTextPt=7),
                'fit': lambda r: r.update(fits=True),
                'scale': lambda r: r.update(overviewScale=.04),
                'routing': lambda r: r.update(bends=r['bends']+2),
                'word audit': lambda r: r.update(wordSplits=2),
                'total score': lambda r: r.update(score=r['score']+1),
                'other score': lambda r: r['scoreParts'].update(overflow=51),
                'trial fit': lambda r: r['trials'][0].update(fits=True),
                'trial font': lambda r: r['trials'][0].update(bodyPt=8),
                'trial score': lambda r: r['trials'][0].update(score=1),
                'selected': lambda r: r['trials'][-1].update(selected=True),
                'count': lambda r: r.update(candidates=r['candidates']-1),
                'missing trial': lambda r: r['trials'].pop(),
                'duplicate trial': lambda r: r['trials'].append(deepcopy(r['trials'][-1])),
                'trial order': lambda r: r['trials'].reverse(),
                'unknown field': lambda r: r.update(unknown=True),
            }
            if count == 80:
                mutations['rewrap font'] = lambda r: r['trials'][1].update(bodyPt=8)
                mutations['rewrap selected'] = lambda r: r['trials'][1].update(selected=True)
                mutations['rewrap changed result'] = lambda r: r['trials'][1].update(contacts=1)
            for name, mutate in mutations.items():
                after = dense(after=True, count=count)
                mutate(after['printFit'])
                with self.subTest(count=count, mutation=name), self.assertRaisesRegex(ValueError, 'Dense print assessment'):
                    validate_dense_pair(before, after, count, 'dense')

    def test_loop_edge_cannot_gain_bends_hidden_by_another_improvement(self):
        before = deepcopy(self.row)
        after = deepcopy(before)
        edge = after['layout']['edges'][0]
        first, last = edge['points'][0], edge['points'][-1]
        middle = (first['y'] + last['y']) / 2
        edge['points'] = [first, {'x': first['x'], 'y': middle},
                          {'x': first['x'] + 4, 'y': middle},
                          {'x': first['x'] + 4, 'y': last['y']}, last]
        with self.assertRaisesRegex(ValueError, 'individual edge'):
            validate_loop_pair(before, after, 'auto', 'edge')

    def test_cubic_note_controls_only_normalize_identical_monotone_lines(self):
        for path in ('M0,0 C2,0 8,0 10,0', 'M0 0 C1 0 9 0 10 0'):
            self.assertEqual(canonical_note_path(path), [['M', 0, 0], ['L', 10, 0]])
        paths = ('M0,0 C2,1 8,0 10,0', 'M0,0 C-1,0 8,0 10,0',
                 'M0,0 C9,0 8,0 10,0', 'M0,0 C2,0 12,0 10,0',
                 'M0,0 C0,0 0,0 0,0', 'M0,0 Q2,0 10,0')
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(canonical_note_path(path), path)

    def test_native_meaning_font_and_diagnostics_cannot_be_weakened(self):
        before = native()
        validate_native_pair(before, deepcopy(before), 'native')
        for field, value in [('sourcePreserved', False), ('text', '受付通知'),
                             ('actors', 2), ('messages', []), ('minPaintPt', 7.5),
                             ('diagnostics', [])]:
            after = deepcopy(before)
            after[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_native_pair(before, after, 'native')

    def test_physical_dimensions_reject_false_fit_or_hidden_overflow(self):
        row = native()
        validate_native_paper(row, 'A5', 'native')
        for changed in ({'fits': True, 'diagnostics': []}, {'diagnostics': []}):
            with self.assertRaises(ValueError):
                validate_native_paper({**row, **changed}, 'A5', 'native')
        invalid = deepcopy(row)
        invalid['diagnostics'][0]['actual'] -= 10
        with self.assertRaisesRegex(ValueError, 'actual paper diagnosis'):
            validate_native_paper(invalid, 'A5', 'native')

    def test_native_custom_floor_keeps_near_floor_diagnosis(self):
        row = native()
        row['native']['smallestTextPt'] = 9.999975
        issue = {'code': 'paper.below-minimum', 'path': 'svg.body', 'expected': 10,
                 'actual': 9.999975, 'message': '指定下限を確認'}
        row['diagnostics'].append(issue)
        validate_native_paper(row, 'A5', 'custom', minimum=10)
        row['diagnostics'].remove(issue)
        with self.assertRaisesRegex(ValueError, 'physical diagnostics'):
            validate_native_paper(row, 'A5', 'custom', minimum=10)

    def test_fixed_native_geometry_cannot_change_behind_matching_text(self):
        before = native()
        before['native']['considered'] = 1
        after = deepcopy(before)
        after['geometry'][0][-1] = '11'
        with self.assertRaisesRegex(ValueError, 'fixed native geometry'):
            validate_native_pair(before, after, 'fixed', fixed=True)

    def test_saved_native_physical_units_cannot_be_substituted(self):
        raw = '<svg xmlns="http://www.w3.org/2000/svg" width="60pt" height="30pt" viewBox="0 0 80 40"><text font-size="12px">受付</text></svg>'
        row = {'geometry': [], 'text': ['受付'], 'actorRows': [], 'edges': [],
               'dimensions': {'widthPt': 60, 'heightPt': 30}, 'labelCount': 1, 'minPaintPt': 9}
        validate_saved_native_svg(raw, row, 'native')
        with self.assertRaisesRegex(ValueError, 'physical units'):
            validate_saved_native_svg(raw.replace('60pt', '60px').replace('30pt', '30px'), row, 'native')


if __name__ == '__main__':
    unittest.main()
