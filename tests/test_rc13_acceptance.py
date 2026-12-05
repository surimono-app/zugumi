"""RC13 receipts must preserve failures and bind visible output to source labels."""

from copy import deepcopy
from hashlib import sha256
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import PIN
from check_generated_native import cases
from verify_rc13 import validate_environment, validate_generated, validate_page


def environment():
    return {
        'engine': 'chromium', 'chromium': PIN['chromium'],
        'playwrightPython': PIN['playwrightPython'], 'pillowPython': PIN['pillowPython'],
        'fonts': {name: {'family': name, 'sha256': checksum, **PIN['fontFaces'][name]}
                  for name, checksum in PIN['fonts'].items()},
    }


def page():
    return {'ok': True, 'fits': True, 'sourcePreserved': True, 'diagnostics': [],
            'missing': [], 'outside': [], 'broken': [], 'minPt': 9,
            'labels': 5, 'widthPt': 100, 'heightPt': 100,
            'reportedWidthPt': 100, 'reportedHeightPt': 100, 'issues': []}


def generated():
    docs = []
    for doc in cases():
        docs.append({'id': doc['id'], 'type': doc['type'], 'labels': doc['labels'],
                     'sourceSHA256': sha256(doc['source'].encode()).hexdigest(),
                     'papers': {size: page() for size in ('A4', 'A5')}})
    return {'coreSHA256': 'candidate', 'strictEnvironment': True, 'browser': environment(),
            'externalRequests': [], 'pageErrors': [], 'cases': docs,
            'labelAssertionsPlanned': 448, 'labelAssertionsRun': 448,
            'failures': [], 'passed': True}


def overflow(record):
    row = record['cases'][0]
    inspection = row['papers']['A5']
    inspection['fits'] = False
    inspection['widthPt'] = inspection['reportedWidthPt'] = 500
    row['papers']['A5'] = {'ok': False, 'sourcePreserved': True,
                           'diagnostics': [{'code': 'paper.overflow'}],
                           'issues': ['paper.overflow'], 'overflowInspection': inspection}
    record['failures'] = [{'id': row['id'], 'paper': 'A5', 'issues': ['paper.overflow']}]
    record['passed'] = False


class Rc13AcceptanceTests(unittest.TestCase):
    def test_success_requires_real_paper_bounds(self):
        item = page()
        item['widthPt'] = item['reportedWidthPt'] = 500
        with self.assertRaisesRegex(ValueError, 'width'):
            validate_page(item, 'sample', 'A5')

    def test_small_font_is_not_a_success(self):
        item = page()
        item['minPt'] = 7.3
        with self.assertRaisesRegex(ValueError, 'font'):
            validate_page(item, 'sample', 'A4')

    def test_expected_source_error_is_explicit(self):
        item = {'ok': False, 'sourcePreserved': True, 'diagnostics': [{'code': 'c4-repeated-relation'}]}
        self.assertEqual(validate_page(item, 'sample', 'A4', ('c4-repeated-relation',)), 'diagnosed')
        with self.assertRaises(ValueError):
            validate_page(item, 'sample', 'A4')

    def test_different_source_error_is_rejected(self):
        item = {'ok': False, 'sourcePreserved': True, 'diagnostics': [{'code': 'unknown'}]}
        with self.assertRaises(ValueError):
            validate_page(item, 'sample', 'A4', ('c4-repeated-relation',))

    def test_environment_checks_font_face_and_hash(self):
        env = environment()
        validate_environment(env, 'chromium')
        env['fonts']['Noto Sans CJK JP']['index'] = 2
        with self.assertRaises(ValueError):
            validate_environment(env, 'chromium')

    def test_generated_checks_every_authored_label(self):
        record = generated()
        self.assertEqual(validate_generated(record, deepcopy(record), 'candidate')['labelAssertions'], 448)
        record['cases'][0]['labels'].pop()
        with self.assertRaises(ValueError):
            validate_generated(record, generated(), 'candidate')

    def test_generated_known_overflow_remains_a_failure(self):
        baseline, record = generated(), generated()
        overflow(baseline)
        overflow(record)
        result = validate_generated(record, baseline, 'candidate')
        self.assertEqual(len(result['knownPaperOverflows']), 1)
        self.assertFalse(record['passed'])

    def test_generated_overflow_cannot_hide_missing_text(self):
        baseline, record = generated(), generated()
        overflow(baseline)
        overflow(record)
        record['cases'][0]['papers']['A5']['overflowInspection']['missing'] = ['C01']
        with self.assertRaisesRegex(ValueError, 'missing'):
            validate_generated(record, baseline, 'candidate')

    def test_generated_new_overflow_is_a_regression(self):
        record = generated()
        overflow(record)
        with self.assertRaisesRegex(ValueError, 'new paper overflow'):
            validate_generated(record, generated(), 'candidate')

    def test_stale_candidate_is_not_accepted(self):
        with self.assertRaisesRegex(ValueError, 'core'):
            validate_generated(generated(), generated(), 'final-core')


if __name__ == '__main__':
    unittest.main()
