"""Keep the focused RC23 timing inventory and both producer identities bound."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import benchmark_compact_labels as focused
import benchmark_typography as shared
import test_typography_timing as legacy
from verify_typography_timing import validate_record

EXPECTED = (
    ('er', 'er-visibility-cases', 'er-visible-parallel-lr'),
    ('er', 'er-spacing-cases', 'er-spacing-comments-lr'),
    ('er', 'er-spacing-cases', 'er-spacing-styled-lr'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-acronym-both'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
    ('sequence', 'sequence-identifier-cases', 'seq-identifier-par-active'),
)


class CompactLabelsTimingTests(unittest.TestCase):
    def setUp(self):
        # Reuse only the existing synthetic receipt fixture. Its independent
        # validation tests and original eight cases remain unchanged.
        fixture = legacy.TypographyTimingTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root, self.hash = fixture.root, fixture.hash
        self.record = deepcopy(fixture.record)
        (self.root / 'scripts/benchmark_compact_labels.py').write_text('focused producer')
        self.record['scriptSHA256'] = self.hash('scripts/benchmark_compact_labels.py')
        self.record['sharedProducerSHA256'] = self.hash('scripts/benchmark_typography.py')
        templates = {row['family']: row for row in fixture.record['cases'].values()}
        self.record['cases'] = {}
        for index, (family, folder, name) in enumerate(EXPECTED):
            relative = f'fixtures/{folder}/{name}.mmd'
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / relative).read_bytes())
            row = deepcopy(templates[family])
            row.update(id=name, family=family, sourcePath=relative, sourceSHA256=self.hash(relative),
                       sampleOrder=[(['after', 'before'] if (index + sample) % 2 else ['before', 'after'])
                                    for sample in range(4)])
            self.record['cases'][name] = row
        self.options = dict(root=self.root, browser='chromium', case_specs=EXPECTED,
                            producer_path='scripts/benchmark_compact_labels.py')

    def test_wrapper_and_shared_default_inventories(self):
        self.assertEqual(focused.CASES, EXPECTED)
        self.assertEqual(len(shared.CASES), 8)
        self.assertEqual(len(shared.manuscripts(ROOT)), 8)
        self.assertEqual([row['id'] for row in shared.manuscripts(ROOT, EXPECTED)],
                         [name for _, _, name in EXPECTED])

    def test_wrapper_delegates_only_its_cases_and_producer_identity(self):
        arguments = object()
        with patch.object(focused, 'benchmark') as run:
            focused.run(arguments)
        run.assert_called_once_with(arguments, case_specs=EXPECTED, producer_path=Path(focused.__file__))

    def test_complete_focused_record_retains_all_raw_sample_checks(self):
        self.assertIs(validate_record(self.record, **self.options), self.record)
        row = self.record['cases'][EXPECTED[0][2]]
        row['after']['samples'][1]['sourcePreserved'] = False
        with self.assertRaisesRegex(ValueError, 'source/render result'):
            validate_record(self.record, **self.options)

    def test_wrapper_and_shared_producer_bytes_are_both_required(self):
        for key in ('scriptSHA256', 'sharedProducerSHA256'):
            bad = deepcopy(self.record)
            bad[key] = '0' * 64
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_record(bad, **self.options)
        bad = deepcopy(self.record)
        del bad['sharedProducerSHA256']
        with self.assertRaises(ValueError):
            validate_record(bad, **self.options)
        (self.root / 'scripts/benchmark_typography.py').write_text('changed common measurement')
        with self.assertRaisesRegex(ValueError, 'shared producer'):
            validate_record(self.record, **self.options)

    def test_missing_or_substituted_case_is_rejected(self):
        bad = deepcopy(self.record)
        del bad['cases'][EXPECTED[-1][2]]
        with self.assertRaisesRegex(ValueError, 'case inventory'):
            validate_record(bad, **self.options)
        bad = deepcopy(self.record)
        row = bad['cases'][EXPECTED[-1][2]]
        row['sourcePath'] = 'fixtures/sequence-refinement-cases/seq-self-six.mmd'
        with self.assertRaisesRegex(ValueError, 'source identity'):
            validate_record(bad, **self.options)

    def test_default_verifier_does_not_accept_the_focused_receipt(self):
        with self.assertRaises(ValueError):
            validate_record(self.record, root=self.root, browser='chromium')


if __name__ == '__main__':
    unittest.main()
