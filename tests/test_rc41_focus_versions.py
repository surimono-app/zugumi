"""Keep inherited RC40 readers strict when RC41 explicitly reuses their gates.

The release chooses the candidate version; the historical baseline identities
remain pinned. Real saved-browser integration uses the separate explicit-input
inspect_rc41_focus_versions.py command, outside the source unit-test gate.
"""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reproduce_rc34 import Stage
import rc40_receipts
import rc41_receipts

FAMILIES = (
    ('er-rank-width', 'er_rank_width_receipts', 'rank_width', 'previous', 'Rank-width accepted baseline differs'),
    ('er-plain-branch-width', 'er_plain_branch_receipts', 'plain_branch', 'rc40-checkpoint', 'Plain-branch checkpoint baseline differs'),
    ('er-compound-branch', 'er_compound_branch_receipts', 'compound_branch', 'rc40-pre-a5', 'Compound-key pre-A5 checkpoint differs'),
    ('er-staggered-branch', 'er_staggered_branch_receipts', 'staggered_branch', 'previous', 'Staggered ER accepted baseline differs'),
    ('sequence-critical-activation-clearance', 'sequence_critical_activation_receipts', 'critical_activation',
     'rc40-checkpoint', 'Critical-frame source checkpoint differs'),
)
RC40, RC41 = '0.1.0-rc.40', '0.1.0-rc.41'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def minimal_receipt(family, version):
    return dict(kind=family if family.startswith('sequence-') else family + '-comparison', passed=True,
                version=version, runtimeVersion=version, baselineVersion=RC40, baselineRuntimeVersion=RC40,
                strictEnvironment=True, developmentOnly=False, targetOnly=False, browser='chromium',
                failures=[], pageErrors=[], externalRequests=[])


class RetainedFocusVersionTests(unittest.TestCase):
    def test_defaults_still_require_rc40_and_do_not_change_the_input(self):
        for family, module_name, stem, _role, baseline_message in FAMILIES:
            validate = getattr(importlib.import_module(module_name), 'validate_' + stem + '_data')
            data = minimal_receipt(family, RC40)
            before = deepcopy(data)
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, baseline_message):
                validate(data, {}, require, lambda *_a, **_k: None)
            self.assertEqual(data, before)

    def test_explicit_rc41_reaches_the_unchanged_historical_baseline_check(self):
        for family, module_name, stem, _role, baseline_message in FAMILIES:
            validate = getattr(importlib.import_module(module_name), 'validate_' + stem + '_data')
            data = minimal_receipt(family, RC41)
            before = deepcopy(data)
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, baseline_message):
                validate(data, {}, require, lambda *_a, **_k: None, expected_version=RC41)
            self.assertEqual(data, before)

    def test_rc40_and_rc41_receipts_cannot_be_interchanged(self):
        for family, module_name, stem, _role, baseline_message in FAMILIES:
            validate = getattr(importlib.import_module(module_name), 'validate_' + stem + '_data')
            for actual, expected in ((RC41, RC40), (RC40, RC41)):
                with self.subTest(family=family, actual=actual, expected=expected), self.assertRaises(ValueError) as error:
                    validate(minimal_receipt(family, actual), {}, require, lambda *_a, **_k: None,
                             expected_version=expected)
                self.assertNotIn(baseline_message, str(error.exception))

    def test_critical_frame_runtime_and_baseline_runtime_remain_separate(self):
        module = importlib.import_module('sequence_critical_activation_receipts')
        for field, value in (('runtimeVersion', RC40), ('baselineRuntimeVersion', RC41)):
            data = minimal_receipt('sequence-critical-activation-clearance', RC41)
            data[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'execution is incomplete'):
                module.validate_critical_activation_data(data, {}, require, lambda *_a, **_k: None,
                                                         expected_version=RC41)

    def test_stage_wrappers_forward_an_explicit_version_to_their_saved_readers(self):
        for family, module_name, stem, role, _baseline_message in FAMILIES:
            module = importlib.import_module(module_name)
            with self.subTest(family=family), tempfile.TemporaryDirectory() as folder:
                output = Path(folder)
                receipt = minimal_receipt(family, RC41)
                (output / 'receipt.json').write_text(json.dumps(receipt))
                stage = Stage(family + '-chromium', (), 'receipt.json', role)
                with patch.object(module, 'validate_' + stem + '_data', return_value='validated') as read:
                    if hasattr(module, 'validate_stage_width_budgets'):
                        with patch.object(module, 'validate_stage_width_budgets'):
                            result = getattr(module, 'validate_' + stem + '_stage')(stage, output, {}, expected_version=RC41)
                    else:
                        result = getattr(module, 'validate_' + stem + '_stage')(stage, output, {}, expected_version=RC41)
                self.assertEqual(result, 'validated')
                self.assertEqual(read.call_args.kwargs, {'expected_version': RC41})
                self.assertEqual(read.call_args.args[0], receipt)

    def test_rc41_dispatch_preserves_generic_checks_and_threads_candidate_version(self):
        for family, _module_name, stem, role, _baseline_message in FAMILIES:
            with self.subTest(family=family), patch.object(rc40_receipts, 'validate_retained_receipt') as generic, \
                 patch.object(rc40_receipts, 'validate_retained_er_stage') as legacy, \
                 patch.object(rc40_receipts, 'validate_' + stem + '_stage') as focus:
                stage = Stage(family + '-chromium', (), 'receipt.json', role)
                rc41_receipts.validate_stage_receipt(stage, Path('/fictional-evidence'), {}, {}, RC41, {})
                generic.assert_called_once()
                legacy.assert_called_once()
                self.assertEqual(generic.call_args.args[4], RC41)
                self.assertEqual(focus.call_args.kwargs, {'expected_version': RC41})


if __name__ == '__main__':
    unittest.main()
