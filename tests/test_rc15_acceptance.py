"""A final receipt must reject missing cases, stale code and changed meaning."""
from copy import deepcopy
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_rc15 import RC14_CORE_SHA256, OUT, audit_receipt_cores, candidate_budget, inherited_receipts, prior, receipt, validate_inventory, validate_pair, validate_clearance


def row():
    return {'ok': True, 'fits': True, 'sourcePreserved': True, 'diagnostics': [],
            'text': ['利用者', '保存する'], 'edges': ['利用者->保存先'],
            'native': {'considered': 3, 'smallestTextPt': 8.25,
                       'overlappingLabels': 0, 'outsideLabels': 0, 'overfullLabels': 0}}


class Rc15AcceptanceTests(unittest.TestCase):
    def test_er_is_the_only_family_with_an_extra_description_candidate(self):
        self.assertEqual(candidate_budget('erDiagram', 'erDiagram'), 4)
        self.assertEqual(candidate_budget('erDiagram', '%% zugumi: orientation=auto\nerDiagram'), 5)
        self.assertEqual(candidate_budget('classDiagram', '%% zugumi: orientation=auto\nclassDiagram'), 4)
        self.assertEqual(candidate_budget('sequenceDiagram', 'sequenceDiagram'), 3)

    def test_missing_or_duplicate_case_cannot_be_hidden_by_success_summary(self):
        validate_inventory({'a': {}, 'b': {}}, {'a', 'b'}, 'case')
        with self.assertRaisesRegex(ValueError, 'inventory'):
            validate_inventory({'a': {}}, {'a', 'b'}, 'case')
        with self.assertRaisesRegex(ValueError, 'inventory'):
            validate_inventory([{'id': 'a'}, {'id': 'a'}], {'a', 'b'}, 'case')

    def test_visible_text_and_relationship_endpoints_are_both_checked(self):
        before = row(); after = deepcopy(before)
        validate_pair(before, after, 'sample', ('text', 'edges'))
        after['edges'] = ['保存先->利用者']
        with self.assertRaisesRegex(ValueError, 'edges'):
            validate_pair(before, after, 'sample', ('text', 'edges'))

    def test_no_new_paper_limit_or_too_small_font_can_pass(self):
        before = row(); after = deepcopy(before); after['fits'] = False
        after['diagnostics'] = [{'code': 'paper.overflow'}]
        with self.assertRaisesRegex(ValueError, 'paper limit'):
            validate_pair(before, after, 'sample', ('text',))
        after = deepcopy(before); after['native']['smallestTextPt'] = 7.6
        with self.assertRaisesRegex(ValueError, 'font'):
            validate_pair(before, after, 'sample', ('text',))

    def test_explicit_remaining_limit_is_not_relabelled_as_success(self):
        before = row(); before['fits'] = False
        before['diagnostics'] = [{'code': 'paper.overflow'}]
        after = deepcopy(before)
        validate_pair(before, after, 'sample', ('text',))
        after['diagnostics'] = []
        with self.assertRaisesRegex(ValueError, 'diagnostic'):
            validate_pair(before, after, 'sample', ('text',))

    def test_clearance_rejects_real_boundary_or_heading_contact(self):
        valid = [{'frameGap': 3.0, 'headingGap': 4.0}]
        validate_clearance(valid, 'c4')
        for item in [{'frameGap': 0, 'headingGap': 9}, {'frameGap': 9, 'headingGap': 0}]:
            with self.assertRaisesRegex(ValueError, 'clearance'):
                validate_clearance([item], 'c4')

    def test_unmeasured_caption_inventory_is_not_accepted_as_clear(self):
        with self.assertRaisesRegex(ValueError, 'caption inventory'):
            validate_clearance([], 'c4')

    def test_receipt_rejects_stale_core_and_wrong_reference(self):
        record = {'coreSHA256': 'a'*64, 'beforeSHA256': RC14_CORE_SHA256,
                  'externalRequests': [], 'pageErrors': []}
        with patch('verify_rc15.read', return_value=record):
            self.assertIs(receipt('sample', 'a'*64, baseline=True), record)
            with self.assertRaisesRegex(ValueError, 'stale core'):
                receipt('sample', 'b'*64, baseline=True)
            record['beforeSHA256'] = 'c'*64
            with self.assertRaisesRegex(ValueError, 'RC14 reference'):
                receipt('sample', 'a'*64, baseline=True)

    def test_receipt_rejects_hidden_runtime_or_network_failure(self):
        for field in ('pageErrors', 'externalRequests'):
            record = {'coreSHA256': 'a'*64, field: ['unexpected failure']}
            with patch('verify_rc15.read', return_value=record):
                with self.assertRaisesRegex(ValueError, 'runtime/network'):
                    receipt('sample', 'a'*64)

    def test_inherited_helpers_restore_historical_reference_even_on_failure(self):
        old = prior.OUT, prior.RC13_CORE_SHA256
        with self.assertRaisesRegex(ValueError, 'deliberate'):
            with inherited_receipts():
                self.assertEqual((prior.OUT, prior.RC13_CORE_SHA256), (OUT, RC14_CORE_SHA256))
                raise ValueError('deliberate')
        self.assertEqual((prior.OUT, prior.RC13_CORE_SHA256), old)

    def test_unknown_stale_experiment_cannot_enter_final_evidence(self):
        with TemporaryDirectory() as folder, patch('verify_rc15.OUT', Path(folder)):
            (Path(folder)/'accidental-copy.json').write_text(json.dumps({'coreSHA256':'b'*64}))
            with self.assertRaisesRegex(ValueError, 'stale final evidence'):
                audit_receipt_cores('a'*64)

    def test_explicit_failed_typography_reference_is_identified_separately(self):
        with TemporaryDirectory() as folder, patch('verify_rc15.OUT', Path(folder)):
            target = Path(folder)/'charts/typography-before.json'
            target.parent.mkdir()
            target.write_text(json.dumps({'coreSHA256':'b'*64,'failures':[{'id':'known'}]}))
            historical = audit_receipt_cores('a'*64)
            self.assertEqual(set(historical), {'charts/typography-before.json'})
            target.write_text(json.dumps({'coreSHA256':'b'*64,'failures':[]}))
            with self.assertRaisesRegex(ValueError, 'failed typography reference'):
                audit_receipt_cores('a'*64)


if __name__ == '__main__':
    unittest.main()
