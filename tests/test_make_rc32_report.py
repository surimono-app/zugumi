"""Reject stale or incomplete release records before producing RC32 proofs."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import make_rc32_report as report


class AcceptanceIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zugumi-rc32-report-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.evidence = self.root / 'evidence/rc32/accepted'
        self.evidence.mkdir(parents=True)
        self.root_patch = patch.object(report, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        local = ['package.json', 'dist/zugumi.js', 'dist/index.js', 'scripts/reproduce_rc32.py',
                 'scripts/make_rc32_report.py', 'tests/test_make_rc32_report.py',
                 'tests/inspect_sequence_caption_space.py',
                 'tests/inspect_er_branch_fit.py', 'src/index.ts']
        for name in local:
            self.write(name, name + '\n')
        self.core = report.digest(self.root / 'dist/zugumi.js')
        self.frozen = {name: report.digest(self.root / name) for name in local}
        aliases = {'bundleAudit': 'evidence/bundle-contents.json',
                   'hostMermaid': 'comparison/vendor/mermaid-12.2.0.min.js',
                   **{f'catalogueBaseline-{e}': f'evidence/rc31/acceptance-1/development-{e}.json'
                      for e in report.ENGINES}}
        for name, path in aliases.items():
            self.write(path, '{}\n')
            self.frozen[name] = report.digest(self.root / path)
        self.frozen.update(previousCore=report.RC31_CORE, rc30RegressionCore=report.RC30_REGRESSION_CORE,
                           historicalRegressionCore=report.RC29_REGRESSION_CORE, runtimeArchive='a'*64)
        folders = ('src/', 'tests/', 'scripts/', 'fixtures/', 'examples/', 'comparison/')
        self.sources = {name: self.root/name for name in self.frozen if name.startswith(folders)}
        self.inventory_patch = patch.object(report, 'source_input_paths', lambda: self.sources)
        self.inventory_patch.start()
        self.addCleanup(self.inventory_patch.stop)
        names = report.required_stages()
        baselines = {name: report.baseline_for_stage(name, self.core) for name in names}
        steps = []
        for name in names:
            log = self.evidence / 'logs' / (name + '.log')
            log.parent.mkdir(exist_ok=True)
            log.write_text('Passed ' + name)
            artifacts = {}
            for relative in report.artifact_paths_for_stage(name):
                path = self.evidence / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({'stage': name}) + '\n')
                artifacts[relative] = report.digest(path)
            steps.append(dict(name=name,status='passed',exitCode=0,baseline=baselines[name],
                              log=log.relative_to(self.evidence).as_posix(),logSHA256=report.digest(log),
                              artifactsSHA256=artifacts))
        self.receipt = dict(kind='rc32-browser-acceptance',version=report.VERSION,
            status='passed',passed=True,completeAcceptance=True,fullAcceptanceRequested=True,
            coreSHA256=self.core,baselineCoreSHA256=report.RC31_CORE,baselineVersion=report.BASELINE_VERSION,
            rc30RegressionCoreSHA256=report.RC30_REGRESSION_CORE,rc30RegressionVersion=report.RC30_REGRESSION_VERSION,
            regressionCoreSHA256=report.RC29_REGRESSION_CORE,regressionBaselineVersion=report.RC29_REGRESSION_VERSION,
            runtimeArchiveSHA256='a'*64,requiredStages=names,selectedStages=names,steps=steps,
            stageBaselines=baselines,inputSHA256=self.frozen,
            runnerSHA256=self.frozen['scripts/reproduce_rc32.py'])

    def write(self, name, content):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def check(self, amendment=None):
        (self.evidence/'acceptance.json').write_text(json.dumps(self.receipt))
        return report.load_acceptance(self.evidence, self.core, {}, amendment)

    def amendment(self):
        self.check()
        changes = {}
        for name in report.AMENDABLE_REPORT_INPUTS:
            original = self.root/name
            archived = self.write('evidence/rc32/report-attempt-1/' + Path(name).name + '.original', original.read_text())
            original.write_text(original.read_text() + '# Reviewed PDF postprocessing correction\n')
            changes[name] = dict(beforeSHA256=self.frozen[name], afterSHA256=report.digest(original),
                                 beforeFile=archived.relative_to(self.root).as_posix())
        log = self.write('evidence/rc32/report-amendment-tests.log', 'Ran 30 tests in 0.3s\n\nOK\n')
        self.amendment_value = dict(kind='rc32-report-postprocessing-amendment', schema=1,
            scope='pdf-visible-character-accounting', reason='Exclude the nonprinting blank-row sentinel only.',
            acceptanceSHA256=report.digest(self.evidence/'acceptance.json'),
            acceptanceInputsSHA256=report.acceptance_input_digest(self.frozen),
            coreSHA256=self.core, moduleSHA256=self.frozen['dist/index.js'], runtimeArchiveSHA256='a'*64,
            browserAcceptanceRerun=False, changes=changes,
            validation=dict(command=report.AMENDMENT_TEST_COMMAND, passed=True, exitCode=0, testsRun=30,
                            log=log.relative_to(self.root).as_posix(), logSHA256=report.digest(log)))
        return self.save_amendment()

    def save_amendment(self):
        return self.write('evidence/rc32/report-amendment.json', json.dumps(self.amendment_value))

    def test_complete_acceptance_binds_all_three_baselines_and_outputs(self):
        self.assertTrue(self.check()['completeAcceptance'])
        self.assertEqual(len(self.receipt['steps']), 28)

    def test_partial_run_cannot_produce_complete_report(self):
        self.receipt['fullAcceptanceRequested'] = False
        with self.assertRaisesRegex(ValueError, 'complete successful'):
            self.check()

    def test_duplicate_stage_cannot_replace_missing_stage(self):
        self.receipt['steps'][-1] = deepcopy(self.receipt['steps'][0])
        with self.assertRaisesRegex(ValueError, '28 distinct'):
            self.check()

    def test_historical_defect_control_cannot_be_reported_as_new_baseline(self):
        self.receipt['rc30RegressionCoreSHA256'] = report.RC31_CORE
        with self.assertRaisesRegex(ValueError, 'distinguish'):
            self.check()

    def test_modified_source_is_rejected_after_a_completed_run(self):
        (self.root/'src/index.ts').write_text('Changed after acceptance')
        with self.assertRaisesRegex(ValueError, 'accepted input changed'):
            self.check()

    def test_new_fixture_invalidates_the_accepted_inventory(self):
        self.sources['fixtures/new.mmd'] = self.write('fixtures/new.mmd', 'flowchart LR\nA-->B')
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            self.check()

    def test_changed_stage_output_is_rejected(self):
        name = next(iter(self.receipt['steps'][0]['artifactsSHA256']))
        (self.evidence/name).write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError, 'accepted output changed'):
            self.check()

    def test_missing_output_hash_is_rejected(self):
        self.receipt['steps'][0]['artifactsSHA256'] = {}
        with self.assertRaisesRegex(ValueError, 'output inventory differs'):
            self.check()

    def test_changed_log_is_rejected(self):
        (self.evidence/self.receipt['steps'][0]['log']).write_text('A different run')
        with self.assertRaisesRegex(ValueError, 'stage log changed'):
            self.check()

    def test_output_symlink_cannot_escape_accepted_directory(self):
        name = next(iter(self.receipt['steps'][0]['artifactsSHA256']))
        path = self.evidence/name
        data = path.read_bytes()
        outside = self.root/'outside.json'
        outside.write_bytes(data)
        path.unlink()
        path.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'leaves the evidence directory'):
            self.check()

    def test_changed_stage_baseline_role_is_rejected(self):
        name = self.receipt['steps'][0]['name']
        self.receipt['stageBaselines'][name] = {'role': 'current-build'}
        with self.assertRaisesRegex(ValueError, 'wrong role'):
            self.check()

    def test_explicit_amendment_binds_original_and_current_producers(self):
        path = self.amendment()
        original_receipt = (self.evidence/'acceptance.json').read_bytes()
        result = self.check(path)
        self.assertEqual((self.evidence/'acceptance.json').read_bytes(), original_receipt)
        self.assertEqual(result['inputSHA256'], self.frozen)
        self.assertEqual(result['reportPostprocessingAmendment']['sha256'], report.digest(path))
        self.assertFalse(result['reportPostprocessingAmendment']['browserAcceptanceRerun'])

    def test_changed_report_without_explicit_amendment_remains_rejected(self):
        self.amendment()
        with self.assertRaisesRegex(ValueError, 'accepted input changed'):
            self.check()

    def test_amendment_identity_and_scope_are_exact(self):
        self.amendment()
        original = deepcopy(self.amendment_value)
        for key, value, error in (
            ('scope', 'any-input', 'scope'),
            ('browserAcceptanceRerun', True, 'scope'),
            ('acceptanceSHA256', '0'*64, 'another acceptance'),
            ('acceptanceInputsSHA256', '0'*64, 'another acceptance'),
            ('coreSHA256', '0'*64, 'another runtime'),
            ('moduleSHA256', '0'*64, 'another runtime'),
            ('runtimeArchiveSHA256', '0'*64, 'another runtime'),
        ):
            with self.subTest(key=key):
                self.amendment_value = deepcopy(original)
                self.amendment_value[key] = value
                with self.assertRaisesRegex(ValueError, error):
                    self.check(self.save_amendment())

    def test_amendment_cannot_add_or_omit_an_allowed_path(self):
        self.amendment()
        original = deepcopy(self.amendment_value)
        for extra in (True, False):
            with self.subTest(extra=extra):
                self.amendment_value = deepcopy(original)
                changes = self.amendment_value['changes']
                if extra:
                    changes['src/index.ts'] = deepcopy(next(iter(changes.values())))
                else:
                    del changes['tests/test_make_rc32_report.py']
                with self.assertRaisesRegex(ValueError, 'two declared'):
                    self.check(self.save_amendment())

    def test_amendment_old_and_new_hashes_are_exact(self):
        self.amendment()
        original = deepcopy(self.amendment_value)
        for key, error in (('beforeSHA256', 'old input hash'), ('afterSHA256', 'new input hash')):
            with self.subTest(key=key):
                self.amendment_value = deepcopy(original)
                self.amendment_value['changes']['scripts/make_rc32_report.py'][key] = '0'*64
                with self.assertRaisesRegex(ValueError, error):
                    self.check(self.save_amendment())

    def test_amendment_cannot_claim_an_unchanged_input(self):
        self.amendment()
        change = self.amendment_value['changes']['scripts/make_rc32_report.py']
        change['afterSHA256'] = change['beforeSHA256']
        with self.assertRaisesRegex(ValueError, 'specific changed old/new'):
            self.check(self.save_amendment())

    def test_amendment_requires_retained_original_bytes(self):
        path = self.amendment()
        before = self.amendment_value['changes']['scripts/make_rc32_report.py']['beforeFile']
        (self.root/before).write_text('An unrelated producer')
        with self.assertRaisesRegex(ValueError, 'Archived original'):
            self.check(path)

    def test_amendment_original_cannot_escape_repository(self):
        self.amendment()
        self.amendment_value['changes']['scripts/make_rc32_report.py']['beforeFile'] = '../outside.py'
        with self.assertRaisesRegex(ValueError, 'leaves the evidence directory'):
            self.check(self.save_amendment())

    def test_amendment_requires_the_focused_test_command_and_success(self):
        self.amendment()
        original = deepcopy(self.amendment_value)
        for key, value in (('command', ['echo', 'OK']), ('passed', False), ('exitCode', 1), ('testsRun', 0)):
            with self.subTest(key=key):
                self.amendment_value = deepcopy(original)
                self.amendment_value['validation'][key] = value
                with self.assertRaisesRegex(ValueError, 'successful focused'):
                    self.check(self.save_amendment())

    def test_amendment_test_log_hash_and_count_are_verified(self):
        path = self.amendment()
        log = self.root/self.amendment_value['validation']['log']
        log.write_text('Ran 29 tests in 0.3s\n\nOK\n')
        with self.assertRaisesRegex(ValueError, 'test log changed'):
            self.check(path)
        self.amendment_value['validation']['logSHA256'] = report.digest(log)
        with self.assertRaisesRegex(ValueError, 'test result differs'):
            self.check(self.save_amendment())

    def test_amendment_never_relaxes_runtime_runner_or_probe_inputs(self):
        path = self.amendment()
        for name in ('src/index.ts', 'dist/zugumi.js', 'dist/index.js', 'scripts/reproduce_rc32.py',
                     'tests/inspect_sequence_caption_space.py', 'tests/inspect_er_branch_fit.py'):
            with self.subTest(name=name):
                target = self.root/name
                before = target.read_bytes()
                target.write_text('Changed after browser acceptance')
                try:
                    with self.assertRaisesRegex(ValueError, 'accepted input changed'):
                        self.check(path)
                finally:
                    target.write_bytes(before)

    def test_amendment_never_relaxes_source_inventory(self):
        path = self.amendment()
        self.sources['fixtures/new.mmd'] = self.write('fixtures/new.mmd', 'flowchart LR\nA-->B')
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            self.check(path)

    def test_amendment_never_relaxes_accepted_outputs(self):
        path = self.amendment()
        name = next(iter(self.receipt['steps'][0]['artifactsSHA256']))
        (self.evidence/name).write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError, 'accepted output changed'):
            self.check(path)


class FocusedRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zugumi-rc32-focused-report-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.patch = patch.object(report, 'ROOT', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.evidence = self.root/'accepted'
        self.records = {}
        for engine in report.ENGINES:
            for kind,name,env,baseline,producer,count,names in (
                ('sequence','sequence-caption-space','environment','beforeSHA256','producerSHA256',32,report.SEQUENCE_DIRECT_NAMES),
                ('er','er-branch-fit','browser','baselineCoreSHA256','generatorSHA256',53,report.ER_DIRECT_NAMES),
            ):
                script = self.root/('tests/inspect_sequence_caption_space.py' if kind=='sequence' else 'tests/inspect_er_branch_fit.py')
                script.parent.mkdir(exist_ok=True)
                script.write_text('frozen producer')
                direct = {}
                for control in names:
                    positive = control in ('positive','nested-positive')
                    direct[control] = dict(applied=positive,accepted=positive,unchanged=not positive,
                        idempotent=positive,secondAccepted=False,secondUnchanged=True,attributesRestored=True,trips=1)
                row = dict(coreSHA256='b'*64,failures=[],pageErrors=[],externalRequests=[],passed=True,
                           strictEnvironment=True,cases={str(i):{} for i in range(count)})
                row[env]={'engine':engine}
                row[baseline]=report.RC31_CORE
                row[producer]=report.digest(script)
                row['direct' if kind=='sequence' else 'directControls']=direct
                path=self.evidence/name/engine/f'{name}-{engine}.json'
                path.parent.mkdir(parents=True)
                self.records[(engine,kind)]=(path,row)

    def check(self):
        for path,row in self.records.values():
            path.write_text(json.dumps(row))
        return report.focused_records(self.evidence,'b'*64,{})

    def test_complete_self_nested_and_er_controls_are_accepted(self):
        self.assertEqual(set(self.check()),set(report.ENGINES))

    def test_unexpected_refusal_of_nested_positive_is_rejected(self):
        self.records[('chromium','sequence')][1]['direct']['nested-positive']['applied']=False
        with self.assertRaisesRegex(ValueError,'positive control'):
            self.check()

    def test_success_flag_cannot_hide_failed_rollback(self):
        self.records[('webkit','er')][1]['directControls']['namespace-rollback']['unchanged']=False
        with self.assertRaisesRegex(ValueError,'restore the original'):
            self.check()

    def test_unexercised_fault_injection_is_rejected(self):
        self.records[('webkit','sequence')][1]['direct']['nested-measurement-failure']['trips']=0
        with self.assertRaisesRegex(ValueError,'did not execute'):
            self.check()

    def test_missing_comparison_is_rejected(self):
        self.records[('chromium','er')][1]['cases'].pop('52')
        with self.assertRaisesRegex(ValueError,'full before/after'):
            self.check()

    def test_changed_producer_is_rejected(self):
        self.records[('chromium','sequence')][1]['producerSHA256']='c'*64
        with self.assertRaisesRegex(ValueError,'producer changed'):
            self.check()

    def test_missing_direct_case_is_rejected(self):
        self.records[('webkit','er')][1]['directControls'].pop('heavy-relation')
        with self.assertRaisesRegex(ValueError,'full direct'):
            self.check()


class PhysicalMeasurementTests(unittest.TestCase):
    def test_nonfinite_or_boolean_measurements_are_rejected(self):
        for value in (float('nan'), float('inf'), True, '9'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                report.finite(value, 'physical size', positive=True)

    def test_saved_sequence_audit_must_be_complete(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            report.measurements({'savedAudit': {'complete': False}}, 'sequence', 'sample')

    def test_reopened_er_cell_geometry_must_match(self):
        sides = dict(left=2, right=2, top=2, bottom=2)
        row = {'padding': {'complete': True, 'minimumClearancePt': sides},
               'reopenedPadding': {'complete': True, 'minimumClearancePt': {**sides,'left':1}}}
        with self.assertRaisesRegex(ValueError, 'reopening changed'):
            report.measurements(row, 'er', 'sample')


class PrintedCharacterTests(unittest.TestCase):
    def test_blank_row_placeholder_can_be_absent_from_pdf_extraction(self):
        self.assertEqual(report.printed_characters('OrderService\n\u200b\nis active', 1),
                         report.printed_characters('OrderService\nis active', 1))

    def test_unrecognized_zero_width_space_still_counts(self):
        self.assertEqual(report.printed_characters('A\u200bB') - report.printed_characters('AB'),
                         {'\u200b': 1})
        self.assertEqual(report.printed_characters('A\u200b\u200b\u200bB', 2) - report.printed_characters('AB', 2),
                         {'\u200b': 1})

    def test_visible_text_and_repeated_characters_still_require_full_coverage(self):
        expected = report.printed_characters('確認: (AAB) → ready?')
        for missing in ('確', ':', '(', 'A', '→', '?'):
            with self.subTest(missing=missing):
                delivered = '確認: (AAB) → ready?'.replace(missing, '', 1)
                self.assertEqual(expected - report.printed_characters(delivered), {missing: 1})

    def test_no_other_format_character_is_silently_removed(self):
        self.assertEqual(report.printed_characters('a\u200c\u200d\ufeffb'),
                         {'a': 1, '\u200c': 1, '\u200d': 1, '\ufeff': 1, 'b': 1})


if __name__ == '__main__':
    unittest.main()
