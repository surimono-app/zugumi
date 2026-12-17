"""Preserve release coverage and reject cross-release continuation receipts.

Executor fixtures contain invented tiny files; they establish protocol behavior,
not browser or product acceptance.
"""
from contextlib import redirect_stderr
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reproduce_rc40 as previous
import reproduce_rc41 as release
from reproduce_rc39 import replace_argument
from verify_frozen_acceptance import source_inputs
from test_frozen_acceptance_resume import Fixture
import frozen_acceptance_resume as executor


class ReleasePlanTests(unittest.TestCase):
    def plans(self):
        root, output = Path('/fictional-source'), Path('/fictional-evidence')
        controls = {role: root / role for role in ('previous', *release.HISTORICAL_CORES, *release.ADDITIONAL_BASELINES)}
        arguments = (controls, output, release.ENGINES, root / 'runtime.zip', root / release.CATALOGUE_PATH)
        return controls, list(release.stages(*arguments)), list(previous.stages(*arguments))

    def test_preserves_all_86_stages_and_original_baseline_roles(self):
        _, stages, retained = self.plans()
        self.assertEqual(len(stages), 90)
        self.assertEqual(len(retained), 86)
        self.assertEqual(len({stage.name for stage in stages}), 90)
        self.assertEqual(len({stage.artifact for stage in stages}), 90)
        lookup = {stage.name: stage for stage in stages}
        for stage in retained:
            with self.subTest(stage=stage.name):
                command = (replace_argument(stage.command, '--after-version', release.VERSION)
                           if stage.name.startswith('catalogue-comparison-') else stage.command)
                if stage.name.startswith("timeline-title-clearance-"):
                    self.assertNotIn(release.PORTABLE_FLAG, stage.command)
                    command = (*command, release.PORTABLE_FLAG)
                self.assertEqual(lookup[stage.name].command, command)
                self.assertEqual(lookup[stage.name].baseline, stage.baseline)
                self.assertEqual(lookup[stage.name].artifact, stage.artifact)

    def test_renders_once_per_engine_and_compares_the_same_output_twice(self):
        _, stages, _ = self.plans()
        for engine in release.ENGINES:
            render = [row for row in stages if row.name == 'catalogue-' + engine]
            comparisons = [row for row in stages if row.name in ('catalogue-comparison-' + engine, 'rc40-catalogue-comparison-' + engine)]
            self.assertEqual(len(render), 1)
            self.assertEqual(len(comparisons), 2)
            inputs = {row.command[row.command.index('--after') + 1] for row in comparisons}
            self.assertEqual(inputs, {Path('/fictional-evidence') / render[0].artifact})

    def test_new_focus_uses_the_frozen_checkpoint_and_never_target_only(self):
        controls, stages, retained = self.plans()
        additions = [row for row in stages if row.name not in {stage.name for stage in retained}]
        self.assertEqual(len(additions), 4)
        for stage in additions:
            self.assertEqual(stage.baseline, release.FROZEN_ROLE)
            self.assertNotIn('--target-only', stage.command)
            if stage.name.startswith('er-staggered-continuation-'):
                self.assertEqual(stage.command[stage.command.index('--previous-dist') + 1], controls[release.FROZEN_ROLE])

    def test_rc39_remains_accepted_while_rc40_is_explicitly_unaccepted(self):
        self.assertEqual(release.BASELINE_VERSION, '0.1.0-rc.39')
        self.assertEqual(release.BASELINE_CORE, previous.BASELINE_CORE)
        self.assertEqual(release.stage_baseline('previous', 'new'), previous.stage_baseline('previous', 'new'))
        self.assertEqual(release.stage_baseline(release.FROZEN_ROLE, 'new'), dict(
            role='unaccepted-checkpoint', version='0.1.0-rc.40', sourceCommit=release.FROZEN_COMMIT,
            coreSHA256=release.FROZEN_JS['zugumi.js']))
        self.assertEqual(release.stage_baseline('current', 'new')['version'], release.VERSION)

    def test_pinned_recovered_catalogues_and_all_four_shipping_files(self):
        self.assertEqual(set(release.FROZEN_JS), {'zugumi.js', 'index.js', 'beautiful-1.1.3.js', 'surimono-bridge.js'})
        for engine, checksum in release.FROZEN_CATALOGUE_SHA256.items():
            path = release.ROOT / release.FROZEN_CATALOGUE_PATH / ('development-' + engine + '.json')
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), checksum)
            row = json.loads(path.read_text())
            self.assertEqual(row['coreSHA256'], release.FROZEN_JS['zugumi.js'])
            self.assertEqual(row['version'], '0.1.0-rc.40')
            self.assertEqual(release.ADDITIONAL_CATALOGUE_SHA256['rc40Catalogue-' + engine], checksum)
        self.assertLessEqual(previous.ADDITIONAL_BASELINES.items(), release.ADDITIONAL_BASELINES.items())

    def test_frozen_source_includes_new_readers_controls_and_probes(self):
        producer = release.source_input_paths()
        self.assertEqual(producer, source_inputs(release.ROOT, release=release))
        for name in ('scripts/reproduce_rc41.py', 'scripts/rc41_receipts.py',
                     'scripts/er_staggered_continuation_receipts.py', 'tests/browser_er_continuation_ports.js',
                     'tests/browser_er_continuation_paint.js', 'tests/er_staggered_continuation_controls.py',
                     'scripts/timeline_portable_receipts.py'):
            self.assertIn(name, producer)

    def cli(self, root):
        args = ['reproduce_rc41.py', '--previous-dist', str(root / 'rc39'),
                '--checkpoint-dist', str(root / 'checkpoint'), '--pre-a5-dist', str(root / 'pre-a5'),
                '--frozen-rc40-dist', str(root / 'frozen'), '--runtime', str(root / 'runtime.zip'),
                '--output', str(root / 'results')]
        for role in release.HISTORICAL_CORES:
            args += ['--' + role + '-regression-dist', str(root / role)]
        return args

    def test_subset_does_not_request_complete_acceptance_or_resume(self):
        for subset in (['--browser', 'chromium'], ['--only', 'er-staggered-continuation-webkit']):
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(sys, 'argv', self.cli(Path(directory)) + subset), patch.object(release, 'run_frozen_acceptance', return_value=0) as run:
                    self.assertEqual(release.main(), 0)
                self.assertFalse(run.call_args.kwargs['full_requested'])
                self.assertFalse(run.call_args.kwargs['resumable'])

    def test_full_plan_is_resumable_and_engine_order_is_canonical(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self.cli(Path(directory)) + ['--browser', 'webkit', '--browser', 'chromium', '--resume', '--max-stages', '2']
            with patch.object(sys, 'argv', args), patch.object(release, 'run_frozen_acceptance', return_value=75) as run:
                self.assertEqual(release.main(), 75)
            options = run.call_args.kwargs
            self.assertTrue(options['resumable'] and options['resume'] and options['full_requested'])
            self.assertEqual(options['selected'], options['required'])
            self.assertEqual(len(options['required']), 90)
            self.assertEqual(options['max_stages'], 2)

    def test_unknown_stage_and_partial_resume_are_rejected_before_execution(self):
        for extra in (['--only', 'typo'], ['--browser', 'chromium', '--resume'], ['--max-stages', '0']):
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(sys, 'argv', self.cli(Path(directory)) + extra), patch.object(release, 'run_frozen_acceptance') as run, redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        release.main()
                    run.assert_not_called()


class ReleaseResumeTests(unittest.TestCase):
    def fixture(self):
        directory = tempfile.TemporaryDirectory(prefix='zugumi-rc41-resume-')
        self.addCleanup(directory.cleanup)
        return Fixture(Path(directory.name))

    def test_rc41_pause_and_resume_retains_release_identity(self):
        fixture = self.fixture()
        self.assertEqual(fixture.run(version=release.VERSION, max_stages=1), 75)
        self.assertEqual(fixture.read()['kind'], 'rc41-browser-acceptance')
        self.assertEqual(fixture.run(version=release.VERSION, resume=True), 0)
        result = fixture.read()
        self.assertEqual(result['kind'], 'rc41-browser-acceptance')
        self.assertTrue(result['completeAcceptance'])
        event = result['resumeHistory'][0]
        manifest = json.loads((Path(event['quarantineDirectory']) / 'preservation.json').read_text())
        self.assertEqual(manifest['kind'], 'rc41-interrupted-stage-preservation')
        self.assertEqual(fixture.executed, ['stage-0', 'stage-1', 'stage-2'])

    def test_rc41_cannot_resume_a_rc40_receipt(self):
        fixture = self.fixture()
        fixture.paused()
        before = fixture.receipt.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Resume release differs'):
            fixture.run(version=release.VERSION, resume=True)
        self.assertEqual(fixture.receipt.read_bytes(), before)

    def test_rc40_cannot_resume_a_rc41_receipt(self):
        fixture = self.fixture()
        fixture.run(version=release.VERSION, max_stages=1)
        before = fixture.receipt.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Resume release differs'):
            fixture.run(resume=True)
        self.assertEqual(fixture.receipt.read_bytes(), before)

    def test_unknown_release_is_rejected_before_creating_output(self):
        fixture = self.fixture()
        with self.assertRaisesRegex(ValueError, 'Unsupported resumable release'):
            fixture.run(version='0.1.0-rc.43')
        self.assertFalse(fixture.output.exists())


if __name__ == '__main__':
    unittest.main()
