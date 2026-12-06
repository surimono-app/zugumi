"""Reject stale or incomplete release records before producing RC33 proofs."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import make_rc33_report as report


class AcceptanceIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zugumi-rc33-report-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.evidence = self.root / 'evidence/rc33/accepted'
        self.evidence.mkdir(parents=True)
        self.root_patch = patch.object(report, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        local = ['package.json', 'dist/zugumi.js', 'dist/index.js', 'scripts/reproduce_rc33.py',
                 'scripts/make_rc33_report.py', 'tests/test_make_rc33_report.py',
                 'tests/inspect_sequence_participant_wrap.py',
                 'tests/inspect_er_four_table_fit.py', 'tests/inspect_er_cycle_fit.py', 'src/index.ts']
        for name in local:
            self.write(name, name + '\n')
        self.core = report.digest(self.root / 'dist/zugumi.js')
        self.frozen = {name: report.digest(self.root / name) for name in local}
        aliases = {'bundleAudit': 'evidence/bundle-contents.json',
                   'hostMermaid': 'comparison/vendor/mermaid-12.2.0.min.js',
                   **{f'catalogueBaseline-{e}': f'evidence/rc32/acceptance-2/development-{e}.json'
                      for e in report.ENGINES}}
        for name, path in aliases.items():
            self.write(path, '{}\n')
            self.frozen[name] = report.digest(self.root / path)
        self.frozen.update(previousCore=report.RC32_CORE, rc31RegressionCore=report.RC31_REGRESSION_CORE, rc30RegressionCore=report.RC30_REGRESSION_CORE,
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
        self.receipt = dict(kind='rc33-browser-acceptance',version=report.VERSION,
            status='passed',passed=True,completeAcceptance=True,fullAcceptanceRequested=True,
            coreSHA256=self.core,baselineCoreSHA256=report.RC32_CORE,baselineVersion=report.BASELINE_VERSION,
            rc31RegressionCoreSHA256=report.RC31_REGRESSION_CORE,rc31RegressionVersion=report.RC31_REGRESSION_VERSION,
            rc30RegressionCoreSHA256=report.RC30_REGRESSION_CORE,rc30RegressionVersion=report.RC30_REGRESSION_VERSION,
            regressionCoreSHA256=report.RC29_REGRESSION_CORE,regressionBaselineVersion=report.RC29_REGRESSION_VERSION,
            runtimeArchiveSHA256='a'*64,requiredStages=names,selectedStages=names,steps=steps,
            stageBaselines=baselines,inputSHA256=self.frozen,
            runnerSHA256=self.frozen['scripts/reproduce_rc33.py'])

    def write(self, name, content):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def check(self):
        (self.evidence/'acceptance.json').write_text(json.dumps(self.receipt))
        return report.load_acceptance(self.evidence, self.core, {})

    def test_complete_acceptance_binds_all_four_baselines_and_outputs(self):
        self.assertTrue(self.check()['completeAcceptance'])
        self.assertEqual(len(self.receipt['steps']), 34)

    def test_partial_run_cannot_produce_complete_report(self):
        self.receipt['fullAcceptanceRequested'] = False
        with self.assertRaisesRegex(ValueError, 'complete successful'):
            self.check()

    def test_duplicate_stage_cannot_replace_missing_stage(self):
        self.receipt['steps'][-1] = deepcopy(self.receipt['steps'][0])
        with self.assertRaisesRegex(ValueError, '34 distinct'):
            self.check()

    def test_historical_defect_control_cannot_be_reported_as_new_baseline(self):
        self.receipt['rc30RegressionCoreSHA256'] = report.RC32_CORE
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

    def test_acceptance_receipt_cannot_change_between_read_and_registration(self):
        original = report.remember
        changed = False

        def replace_receipt_before_registration(path, inputs, expected=None):
            nonlocal changed
            if Path(path).name == 'acceptance.json' and not changed:
                changed = True
                updated = json.loads(Path(path).read_text())
                updated['laterNote'] = 'Changed while validating the original receipt'
                Path(path).write_text(json.dumps(updated))
            return original(path, inputs, expected)

        with patch.object(report, 'remember', side_effect=replace_receipt_before_registration):
            with self.assertRaisesRegex(ValueError, 'identified input changed'):
                self.check()
        self.assertTrue(changed)



class FocusedReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zugumi-rc33-focused-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.evidence = self.root / 'accepted'
        self.core = 'b' * 64
        self.root_patch = patch.object(report, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.records = {}
        for engine in report.ENGINES:
            for kind, name, producer, identity, environment in (
                ('sequence', 'sequence-participant-wrap', 'inspect_sequence_participant_wrap.py',
                 'beforeSHA256', 'environment'),
                ('er', 'er-four-table-fit', 'inspect_er_four_table_fit.py',
                 'baselineCoreSHA256', 'browser'),
                ('er-cycle', 'er-cycle-fit', 'inspect_er_cycle_fit.py',
                 'baselineCoreSHA256', 'browser'),
            ):
                path = self.root / 'tests' / producer
                path.parent.mkdir(exist_ok=True)
                path.write_text('Frozen producer: ' + producer)
                if kind == 'sequence':
                    direct = {name: dict(kind='candidate-failure', trips=1, unchanged=True,
                                         result={'sourcePreserved': True})
                              for name in report.SEQUENCE_DIRECT_NAMES if name != 'authored-init' and not name.startswith('native-')}
                    direct.update({name: dict(kind='native-boxes', applied=False, unchanged=True, trips=1)
                                   for name in report.SEQUENCE_DIRECT_NAMES if name.startswith('native-')})
                    for control in direct:
                        if control.startswith('native-') and control.endswith('-positive'):
                            direct[control].update(applied=True, unchanged=False)
                        elif control.startswith('native-') and control.endswith('-idempotent'):
                            direct[control].update(applied=True)
                    direct['authored-init'] = dict(kind='source-refusal', ok=False,
                        sourcePreserved=True, diagnostics=[{'code': 'unsupported-directive'}])
                else:
                    direct = {name: dict(accepted=False, unchanged=True, attributesRestored=True, trips=1)
                              for name in report.FOCUSED_DIRECT_NAMES[kind]}
                    direct['positive'] = dict(accepted=True, unchanged=False,
                                               secondAccepted=False, secondUnchanged=True)
                row = dict(coreSHA256=self.core, **{identity: report.RC32_CORE},
                    **{environment: {'engine': engine}}, failures=[], pageErrors=[], externalRequests=[],
                    directControls=direct,
                    cases={str(i): {} for i in range(report.FOCUSED_CASE_COUNTS[kind])})
                row['producerSHA256' if kind == 'sequence' else 'generatorSHA256'] = report.digest(path)
                if kind != 'sequence':
                    row.update(passed=True, strictEnvironment=True)
                self.records[engine, kind] = (name, row)

    def record(self, kind, engine='chromium'):
        return self.records[engine, kind][1]

    def check(self, inputs=None):
        for (engine, kind), (name, row) in self.records.items():
            path = self.evidence / name / engine / (name + '-' + engine + '.json')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(row))
        return report.focused_records(self.evidence, self.core, {} if inputs is None else inputs)

    def test_complete_current_and_safeguard_records_are_accepted(self):
        result = self.check()
        self.assertEqual(set(result), set(report.ENGINES))
        self.assertEqual(report.focused_summary(result)['chromium']['sequence']['directControls'], 19)

    def test_repeated_read_cannot_replace_the_original_stage_hash(self):
        inputs = {}
        self.check(inputs)
        frozen = dict(inputs)
        self.record('sequence')['laterNote'] = 'Changed between accepted reads'
        with self.assertRaisesRegex(ValueError, 'previously read input changed'):
            self.check(inputs)
        self.assertEqual(inputs, frozen)

    def test_a_partial_target_run_cannot_replace_full_controls(self):
        self.record('er')['cases'].pop('0')
        with self.assertRaisesRegex(ValueError, 'full before/after'):
            self.check()

    def test_missing_failure_control_is_rejected(self):
        self.record('sequence')['directControls'].pop('post-render-failure')
        with self.assertRaisesRegex(ValueError, 'full direct'):
            self.check()

    def test_failure_injection_must_execute(self):
        self.record('sequence')['directControls']['measurement-failure']['trips'] = 0
        with self.assertRaisesRegex(ValueError, 'candidate failure'):
            self.check()

    def test_fallback_must_preserve_the_preceding_drawing(self):
        self.record('sequence')['directControls']['render-failure']['unchanged'] = False
        with self.assertRaisesRegex(ValueError, 'candidate failure'):
            self.check()

    def test_authored_directive_must_remain_explicitly_refused(self):
        self.record('sequence')['directControls']['authored-init']['ok'] = True
        with self.assertRaisesRegex(ValueError, 'authored directive'):
            self.check()

    def test_native_box_refusal_cannot_change_the_input(self):
        self.record('sequence')['directControls']['native-tab-shape']['unchanged'] = False
        with self.assertRaisesRegex(ValueError, 'native-box refusal'):
            self.check()

    def test_native_box_failure_must_be_exercised(self):
        self.record('sequence')['directControls']['native-write-failure']['trips'] = 0
        with self.assertRaisesRegex(ValueError, 'native-box failure injection'):
            self.check()

    def test_cycle_must_include_the_return_route_controls(self):
        self.record('er-cycle')['directControls'].pop('return-x-reversal')
        with self.assertRaisesRegex(ValueError, 'full direct'):
            self.check()

    def test_er_refusal_must_restore_namespace_attributes(self):
        self.record('er')['directControls']['namespace-rollback']['attributesRestored'] = False
        with self.assertRaisesRegex(ValueError, 'root attributes'):
            self.check()

    def test_er_late_write_failure_must_be_exercised(self):
        self.record('er')['directControls']['late-route-rollback']['trips'] = 0
        with self.assertRaisesRegex(ValueError, 'failure injection'):
            self.check()

    def test_er_positive_must_be_idempotent(self):
        self.record('er')['directControls']['positive']['secondUnchanged'] = False
        with self.assertRaisesRegex(ValueError, 'idempotence'):
            self.check()

    def test_an_unexpected_browser_or_changed_producer_is_rejected(self):
        self.record('er')['browser']['engine'] = 'chromium-substitute'
        with self.assertRaisesRegex(ValueError, 'browser identity'):
            self.check()
        self.record('er')['browser']['engine'] = 'chromium'
        (self.root / 'tests/inspect_er_four_table_fit.py').write_text('Changed after verification')
        with self.assertRaisesRegex(ValueError, 'producer changed'):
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

    def test_reopened_sequence_box_insets_must_match(self):
        row = dict(savedAudit={'complete': True, 'wordSplits': 0},
                   participantInsetPt=3, fragmentTabInsetPt=2,
                   savedBoxAudit={'participantInsetPt': 1, 'fragmentTabInsetPt': 2})
        with self.assertRaisesRegex(ValueError, 'reopening changed sequence box'):
            report.measurements(row, 'sequence', 'sample')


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
