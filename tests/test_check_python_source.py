"""The public-source Python gate must not omit tests or accept partial runs."""

from copy import deepcopy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_python_source as gate


class PythonSourceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.source = Path(self.temporary.name) / 'source'
        (self.source / 'tests').mkdir(parents=True)
        (self.source / 'package.json').write_text('{"version":"0.1.0-test"}\n')
        (self.source / 'tests/test_current.py').write_text('value = 1\n')
        self.ids = [row['id'] for row in gate.historical_exclusions()] + [
            'test_current.Current.test_first', 'test_current.Current.test_second']
        self.selection = gate.make_selection(self.source, self.ids)

    def test_current_counts_come_from_exact_discovery_with_the_locked_47(self):
        selected, excluded = gate.selection_entries(self.selection, self.source)
        self.assertEqual((49, 2, 47), (self.selection['discoveredTests'], len(selected), len(excluded)))
        self.assertEqual(([], []), gate.exact_partition(self.ids, selected, excluded))
        self.assertTrue(all(row['status'] == 'excluded-not-run' for row in excluded))

    def test_wrong_id_with_unchanged_count_cannot_match_discovery(self):
        changed = deepcopy(self.selection)
        changed['selectedTestIds'][0] = 'test_current.Current.test_nonexistent'
        selected, excluded = gate.selection_entries(changed, self.source)
        with self.assertRaisesRegex(ValueError, 'exactly partition'):
            gate.exact_partition(self.ids, selected, excluded)

    def test_new_discovered_tests_cannot_be_silently_omitted(self):
        selected, excluded = gate.selection_entries(self.selection, self.source)
        with self.assertRaisesRegex(ValueError, 'unlisted'):
            gate.exact_partition(self.ids + ['test_current.Current.test_new'], selected, excluded)

    def test_historical_exclusions_and_reasons_cannot_be_reassigned(self):
        for field, value in [('id', self.ids[-1]), ('reason', 'new optional exclusion')]:
            with self.subTest(field=field):
                changed = deepcopy(self.selection)
                changed['excludedHistoricalTests'][0][field] = value
                with self.assertRaisesRegex(ValueError, 'exclusions or their reasons changed'):
                    gate.selection_entries(changed, self.source)

    def test_removed_historical_test_requires_a_new_explicit_policy(self):
        with self.assertRaisesRegex(ValueError, 'locked historical test'):
            gate.make_selection(self.source, self.ids[1:])

    def test_changed_test_bytes_make_the_selection_stale(self):
        (self.source / 'tests/test_current.py').write_text('value = 2\n')
        with self.assertRaisesRegex(ValueError, 'test sources are stale'):
            gate.selection_entries(self.selection, self.source)

    def test_changed_release_makes_the_selection_stale(self):
        (self.source / 'package.json').write_text('{"version":"0.1.0-next"}\n')
        with self.assertRaisesRegex(ValueError, 'release version is stale'):
            gate.selection_entries(self.selection, self.source)

    def test_duplicate_ids_and_inconsistent_counts_are_rejected(self):
        for change in ['duplicate', 'count', 'boolean-count']:
            with self.subTest(change=change):
                changed = deepcopy(self.selection)
                if change == 'duplicate':
                    changed['selectedTestIds'][1] = changed['selectedTestIds'][0]
                else:
                    changed['selectedTests'] = True if change == 'boolean-count' else 776
                with self.assertRaises(ValueError):
                    gate.selection_entries(changed, self.source)

    def test_symlinked_python_source_is_rejected(self):
        path = self.source / 'tests/test_current.py'
        target = self.source / 'actual.py'
        path.rename(target)
        path.symlink_to(target)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            gate.source_test_files(self.source)


class PythonSourceExecutionTests(unittest.TestCase):
    def prepare(self, mutation='none'):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        source = work / 'source'
        for folder in ('tests', 'scripts', 'src', 'dist'):
            (source / folder).mkdir(parents=True)
        (source / 'package.json').write_text('{"version":"0.1.0-test"}\n')
        (source / '.gitignore').write_text('dist/\n__pycache__/\n')
        (source / 'src/main.ts').write_text('export const value = 1;\n')
        for name in ('zugumi.js', 'index.js'):
            (source / 'dist' / name).write_text('export const value = 1;\n')
        for name in ('check_python_source.py', 'python-source-exclusions.json'):
            shutil.copyfile(ROOT / 'scripts' / name, source / 'scripts' / name)
        (source / 'scripts/browser-lock.json').write_text('{}\n')
        ids = [row['id'] for row in gate.historical_exclusions()] + ['test_current.Current.test_selected']
        target = work / 'executed.txt'
        if mutation == 'source':
            target = source / 'src/main.ts'
        elif mutation == 'distribution':
            target = source / 'dist/index.js'
        body = f'''from pathlib import Path
import unittest
IDS = {ids!r}
class Current(unittest.TestCase):
    def __init__(self, identity):
        super().__init__('runTest')
        self.identity = identity
    def id(self):
        return self.identity
    def runTest(self):
        Path({str(target)!r}).write_text('selected test executed')
def load_tests(loader, standard, pattern):
    return unittest.TestSuite(Current(identity) for identity in IDS)
'''
        (source / 'tests/test_current.py').write_text(body)
        for command in [
            ['git', 'init', '-q'], ['git', 'add', '.'],
            ['git', '-c', 'user.name=Source Gate Test', '-c', 'user.email=gate@example.invalid',
             'commit', '-qm', 'Create isolated source-gate fixture'],
        ]:
            subprocess.run(command, cwd=source, check=True, capture_output=True)
        selection = gate.make_selection(source, ids)
        manifest = work / 'selection.json'
        manifest.write_text(json.dumps(selection))
        # This fixture never runs a dependency-backed test. The stub exposes
        # only the version query, keeping CLI rejection tests self-contained.
        bin_path = work / 'bin'
        bin_path.mkdir()
        bun = bin_path / 'bun'
        bun.write_text('#!/bin/sh\n[ "$1" = "--version" ] || exit 2\nprintf "1.3.14\\n"\n')
        bun.chmod(0o755)
        environment = {**os.environ, 'PATH': str(bin_path) + os.pathsep + os.environ.get('PATH', ''),
                       'PYTHONOPTIMIZE': '0', 'PYTHONDONTWRITEBYTECODE': '1'}
        return work, source, manifest, environment

    def execute(self, prepared, optimized=False):
        work, source, manifest, environment = prepared
        output = work / 'result.json'
        command = [sys.executable, *(['-O'] if optimized else []), str(source / 'scripts/check_python_source.py'),
                   '--source', str(source), '--selection', str(manifest), '--output', str(output)]
        result = subprocess.run(command, env=environment, text=True, capture_output=True)
        self.assertTrue(output.is_file(), result.stderr)
        return result, json.loads(output.read_text())

    def test_clean_public_source_runs_every_selected_id_and_preserves_bytes(self):
        prepared = self.prepare()
        result, record = self.execute(prepared)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(record['passed'])
        self.assertTrue(record['sourceAndDistributionUnchanged'])
        self.assertEqual((48, 1, 1), (record['discoveredTests'], record['testsRun'], record['successfulTests']))
        self.assertEqual(47, len(record['excludedHistoricalTests']))
        self.assertTrue((prepared[0] / 'executed.txt').is_file())

    def test_old_wrong_id_control_rejects_before_any_selected_test_executes(self):
        prepared = self.prepare()
        manifest = prepared[2]
        data = json.loads(manifest.read_text())
        data['selectedTestIds'][0] = 'test_current.Current.test_does_not_exist'
        manifest.write_text(json.dumps(data))
        result, record = self.execute(prepared)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(record['passed'])
        self.assertEqual(record['testsRun'], 0)
        self.assertIn('exactly partition', record['runnerError'])
        self.assertFalse((prepared[0] / 'executed.txt').exists())

    def test_optimized_python_cannot_turn_assertion_tests_into_success(self):
        result, record = self.execute(self.prepare(), optimized=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(record['testsRun'], 0)
        self.assertIn('without optimization', record['runnerError'])

    def test_dirty_tracked_source_is_rejected_before_execution(self):
        prepared = self.prepare()
        (prepared[1] / 'src/main.ts').write_text('dirty source')
        result, record = self.execute(prepared)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(record['testsRun'], 0)
        self.assertIn('Tracked source must be clean', record['runnerError'])

    def test_successful_tests_cannot_hide_source_or_distribution_mutations(self):
        for mutation in ('source', 'distribution'):
            with self.subTest(mutation=mutation):
                result, record = self.execute(self.prepare(mutation))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(record['successfulTests'], 1)
                self.assertFalse(record['passed'])
                self.assertFalse(record['sourceAndDistributionUnchanged'])
                self.assertIn('preservationError', record)

    def test_distribution_symlink_and_untracked_source_are_rejected(self):
        for change in ('symlink', 'untracked'):
            with self.subTest(change=change):
                prepared = self.prepare()
                source = prepared[1]
                if change == 'symlink':
                    target = source / 'dist/index.js'
                    target.unlink()
                    target.symlink_to(source / 'dist/zugumi.js')
                else:
                    (source / 'src/extra.ts').write_text('untracked source')
                result, record = self.execute(prepared)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(record['testsRun'], 0)

    def test_skips_and_expected_failures_never_count_as_complete_success(self):
        class Cases(unittest.TestCase):
            @unittest.skip('deliberate negative control')
            def test_skip(self):
                pass

            @unittest.expectedFailure
            def test_expected_failure(self):
                self.fail('deliberate negative control')

            @unittest.expectedFailure
            def test_unexpected_success(self):
                pass

        for name in ('test_skip', 'test_expected_failure', 'test_unexpected_success'):
            with self.subTest(name=name):
                test = Cases(name)
                identity = test.id()
                result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=gate.ExactResult).run(unittest.TestSuite([test]))
                with self.assertRaises(ValueError):
                    gate.require_success(result, [identity])


if __name__ == '__main__':
    unittest.main()
