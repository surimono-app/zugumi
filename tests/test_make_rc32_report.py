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
                 'scripts/make_rc32_report.py', 'tests/inspect_sequence_caption_space.py',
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

    def check(self):
        (self.evidence/'acceptance.json').write_text(json.dumps(self.receipt))
        return report.load_acceptance(self.evidence, self.core, {})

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


if __name__ == '__main__':
    unittest.main()
