"""RC18 WebKit failures may use only the declared Chromium semantic reference."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_rc19 as release


class SequenceBaselineReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {
            engine: json.loads((ROOT / f'evidence/rc19/sequence/sequence-typography-{engine}.json').read_text())
            for engine in ('chromium', 'webkit')
        }

    def check(self, record, engine='webkit'):
        name = 'sequence/sequence-typography-' + engine
        original_read = release.read
        with patch.object(release, 'read', side_effect=lambda key: record if key == name else original_read(key)):
            return release.check_typography('sequence', engine, release.RC19_CORE_SHA256)

    def reject(self, record, reason):
        with self.assertRaisesRegex(ValueError, reason):
            self.check(record)

    @staticmethod
    def sync_failure_inventory(record):
        # Keep this duplicate receipt consistent while mutating the underlying
        # error. The actual reference/failure contract must reject the change.
        for index, row in enumerate(record['baselineUnavailable']):
            section = 'fixed' if row['fit'] == 'fixed' else 'cases'
            key = row['id'] if section == 'fixed' else row['id'] + '-' + row['paper']
            record['baselineUnavailable'][index] = {
                'id': row['id'], 'paper': row['paper'], 'fit': row['fit'],
                **deepcopy(record[section][key]['before']),
            }

    def test_actual_references_preserve_the_two_distinct_comparison_scopes(self):
        chromium = self.check(self.records['chromium'], 'chromium')
        webkit = self.check(self.records['webkit'])
        self.assertEqual(chromium['recoveredBaselineFailures'], 0)
        self.assertEqual(webkit['recoveredBaselineFailures'], 6)
        self.assertEqual(chromium['fixedGeometryCompared'], chromium['sources'])
        self.assertEqual(webkit['fixedGeometryCompared'], webkit['sources'] - 2)

    def test_reference_cannot_switch_engine_release_phase_report_or_record(self):
        key = 'seq-opt-three-empty-lines-A4'
        other = self.records['chromium']['cases']['seq-authored-four-fragments-A4']['before']
        mutations = [
            {'engine': 'webkit'}, {'coreSHA256': release.RC19_CORE_SHA256},
            {'phase': 'after'}, {'report': '../sequence-typography-chromium.json'},
            {'reportSHA256': '0' * 64}, {'recordSHA256': '0' * 64},
            {'section': 'fixed'},
            {'record': 'seq-authored-four-fragments-A4',
             'recordSHA256': sha256(json.dumps(other, ensure_ascii=False, sort_keys=True,
                                              separators=(',', ':')).encode()).hexdigest()},
        ]
        for change in mutations:
            record = deepcopy(self.records['webkit'])
            for phase in ('before', 'after'):
                record['cases'][key][phase]['semanticReference'].update(change)
            self.sync_failure_inventory(record)
            with self.subTest(change=change):
                self.reject(record, 'reference engine/version|portable reference report|exact reference record|exact baseline row')

    def test_before_and_after_cannot_point_to_different_references(self):
        record = deepcopy(self.records['webkit'])
        record['cases']['seq-opt-three-empty-lines-A5']['after']['semanticReference']['phase'] = 'after'
        self.reject(record, 'comparison reference differs')

    def test_baseline_failure_cannot_gain_diagnostics_source_changes_or_an_svg(self):
        key = 'seq-opt-three-empty-lines-A4'
        changes = [
            {'diagnostics': []},
            {'diagnostics': self.records['webkit']['cases'][key]['before']['diagnostics'] + [
                {'code': 'another-error', 'path': 'source', 'message': 'unexpected', 'engine': 'print'}]},
            {'sourceSHA256': '0' * 64}, {'sourcePath': 'different.mmd'},
            {'svgFile': 'svg/invented-before.svg'},
        ]
        for change in changes:
            record = deepcopy(self.records['webkit'])
            record['cases'][key]['before'].update(deepcopy(change))
            self.sync_failure_inventory(record)
            with self.subTest(change=change):
                self.reject(record, 'upstream baseline failure|failed baseline source|invented SVG')

    def test_the_exception_cannot_cover_another_manuscript(self):
        record = deepcopy(self.records['webkit'])
        key = 'seq-opt-two-short-A4'
        previous = record['cases'][key]['before']
        error = deepcopy(record['cases']['seq-opt-three-empty-lines-A4']['before'])
        error.update(sourceSHA256=previous['sourceSHA256'], sourcePath=previous['sourcePath'])
        record['cases'][key]['before'] = error
        record['cases'][key]['after']['semanticReference'] = deepcopy(error['semanticReference'])
        record['baselineUnavailable'].append({'id': 'seq-opt-two-short', 'paper': 'A4', 'fit': 'auto', **error})
        self.reject(record, 'unexpected failed baseline')

    def test_current_auto_fixed_and_custom_outputs_cannot_hide_failed_rendering(self):
        locations = [('cases', 'seq-opt-three-empty-lines-A4'),
                     ('fixed', 'seq-opt-three-empty-lines'),
                     ('customFloor', 'seq-self-six')]
        for section, key in locations:
            for mutation in ('failed-output', 'unexpected-diagnostic'):
                record = deepcopy(self.records['webkit'])
                row = record[section][key]
                if section != 'customFloor':
                    row = row['after']
                if mutation == 'failed-output':
                    row['ok'] = False
                else:
                    row['diagnostics'].append({'code': 'syntax-error', 'path': 'source',
                                               'message': 'unexpected current failure', 'engine': 'print'})
                with self.subTest(section=section, mutation=mutation), self.assertRaises(ValueError):
                    self.check(record)

    def test_recovery_inventory_and_geometry_scope_cannot_be_inflated(self):
        for mutation in ('missing-error', 'duplicate-error', 'changed-error-copy', 'fixed-claim', 'fixed-count'):
            record = deepcopy(self.records['webkit'])
            if mutation == 'missing-error':
                record['baselineUnavailable'].pop()
            elif mutation == 'duplicate-error':
                record['baselineUnavailable'].append(deepcopy(record['baselineUnavailable'][0]))
            elif mutation == 'changed-error-copy':
                record['baselineUnavailable'][0]['diagnostics'][0]['message'] = 'different failure'
            elif mutation == 'fixed-claim':
                record['fixed']['seq-opt-three-empty-lines']['after']['sameBrowserGeometryCompared'] = True
            else:
                record['fixedGeometryCompared'] += 1
            with self.subTest(mutation=mutation):
                self.reject(record, 'baseline failure inventory|actual baseline error receipt|fixed geometry comparison scope|same-browser fixed count')


if __name__ == '__main__':
    unittest.main()
