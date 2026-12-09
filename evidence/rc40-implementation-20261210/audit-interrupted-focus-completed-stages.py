"""Audit only the completed prefix of one interrupted RC40 focus.

This temporary reader does not execute a browser, a build, the focus runner, or
the complete-focus verifier. It uses the maintained readers unchanged, binds
all frozen inputs and the full planned selection, and audits only fifteen
completed Chromium stages. It never grants focus or release acceptance.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
EXPECTED_SOURCE = '58d38bc497c5c0bbe0c8b8b29f603e545eb9cde4'
EXPECTED_CORE = 'ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3'
EXPECTED_COMPLETED = 15


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(args):
    source = args.source.absolute()
    require(not source.is_symlink() and not any(p.is_symlink() for p in source.parents),
            'The selected source path contains a symbolic link')
    sys.path.insert(0, str(source / 'scripts'))
    import reproduce_rc40 as release
    from frozen_acceptance import require_assertions_enabled
    from package_oss_handoff import safe_name
    from reproduce_rc28 import acceptance_inputs, digest, input_hashes
    from verify_frozen_acceptance import inventory, local_inputs, regular_directory, regular_file, source_inputs
    from verify_rc40_focus import (
        FAMILIES, FAILURE_FIELDS, IMMUTABLE_MANIFEST_SHA256, JS_FILES, RC39_JS,
        committed_source, control_counts, producer_identity, stable_hash,
    )

    require_assertions_enabled()
    source = regular_directory(source)
    evidence = regular_directory(args.evidence)
    assets = regular_directory(args.assets)
    reference = regular_directory(args.reference)
    checkpoint = regular_directory(args.checkpoint)
    runtime = regular_file(args.runtime)
    focus_runner = regular_file(source / 'scripts/run_rc40_focus.py')
    require(release.ROOT == source and release.VERSION == '0.1.0-rc.40'
            and release.BASELINE_VERSION == '0.1.0-rc.39', 'Selected release readers differ')
    require(evidence != source and source not in evidence.parents, 'Evidence is inside the source checkout')
    receipt_path = regular_file(evidence / 'acceptance.json')
    receipt_hash = digest(receipt_path)
    receipt = json.loads(receipt_path.read_text())
    require(isinstance(receipt, dict), 'Execution receipt is not an object')
    for name, expected in (
        ('kind', 'rc40-browser-acceptance'), ('version', release.VERSION),
        ('baselineVersion', release.BASELINE_VERSION), ('baselineCoreSHA256', release.BASELINE_CORE),
        ('sourceCommit', EXPECTED_SOURCE), ('coreSHA256', EXPECTED_CORE),
        ('status', 'running'), ('passed', False), ('completeAcceptance', False),
        ('fullAcceptanceRequested', False), ('macosWKWebViewChecked', False), ('physicalPrinterChecked', False),
    ):
        actual = receipt.get(name)
        require(actual == expected and (not isinstance(expected, bool) or type(actual) is bool),
                'Interrupted receipt identity or scope differs: ' + name)
    require(not receipt.get('error') and 'finishedAt' not in receipt,
            'The raw interrupted receipt has changed its execution state')
    require(json.loads((source / 'package.json').read_text()).get('version') == release.VERSION,
            'Source package version differs')
    require(set(release.HISTORICAL_CORES) == {'rc' + str(n) for n in range(29, 39)},
            'Historical comparison roles differ')
    distributions = {'previous': reference, release.CHECKPOINT_ROLE: checkpoint, **{
        role: regular_directory(assets / 'baselines' / role / 'dist') for role in release.HISTORICAL_CORES
    }}
    catalogue = regular_directory(source / release.CATALOGUE_PATH)
    required = list(release.stages(distributions, evidence, release.ENGINES, runtime, catalogue))
    selected = [stage for stage in required if stage.name.rsplit('-', 1)[0] in FAMILIES]
    required_names = [stage.name for stage in required]
    selected_names = [stage.name for stage in selected]
    require(len(required_names) == len(set(required_names)) == 82
            and len(selected_names) == len(set(selected_names)) == 32,
            'The maintained 82-stage release or 32-stage focus plan differs')
    require(receipt.get('requiredStages') == required_names and receipt.get('selectedStages') == selected_names,
            'The receipt does not contain the exact ordered plans')
    steps = receipt.get('steps')
    require(isinstance(steps, list) and len(steps) == EXPECTED_COMPLETED + 1,
            'The interrupted execution has a different completed prefix')
    completed_stages = selected[:EXPECTED_COMPLETED]
    completed_steps = steps[:EXPECTED_COMPLETED]
    for stage, step in zip(completed_stages, completed_steps):
        require(isinstance(step, dict) and step.get('name') == stage.name
                and stage.name.endswith('-chromium') and step.get('status') == 'passed'
                and type(step.get('exitCode')) is int and step['exitCode'] == 0 and not step.get('error'),
                'A completed Chromium prefix stage differs: ' + stage.name)
    tail = steps[-1]
    require(tail.get('name') == selected_names[EXPECTED_COMPLETED] == 'er-branch-fit-chromium'
            and tail.get('status') == 'running' and not tail.get('filesSHA256'),
            'The excluded running step differs')
    identities = receipt.get('inputSHA256')
    require(isinstance(identities, dict) and identities and all(isinstance(name, str)
            and isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value)
            for name, value in identities.items()), 'Frozen input inventory is missing or malformed')

    def collect_inputs():
        manifest_path = regular_file(assets / 'MANIFEST.json')
        require(digest(manifest_path) == IMMUTABLE_MANIFEST_SHA256, 'Immutable manifest identity differs')
        manifest = json.loads(manifest_path.read_text())
        for role, directory in distributions.items():
            files = {path.relative_to(directory).as_posix(): regular_file(path)
                     for path in directory.rglob('*.js')}
            require(set(files) == JS_FILES, 'Comparison shipping inventory differs: ' + role)
            for name, path in files.items():
                expected = (RC39_JS[name] if role == 'previous' else
                            release.CHECKPOINT_JS[name] if role == release.CHECKPOINT_ROLE else
                            manifest['files'][f'baselines/{role}/dist/{name}']['sha256'])
                require(digest(path) == expected, 'Pinned comparison bytes differ: ' + role + '/' + name)
        sources = {name: regular_file(path) for name, path in release.source_input_paths().items()}
        require(sources == source_inputs(source, release=release), 'Independent source inventories differ')
        committed_source(source, sources, EXPECTED_SOURCE)
        local = local_inputs(source, release=release)
        paths, hashes = acceptance_inputs(runtime, release.VERSION)
        release.bind_baselines(distributions, release.ENGINES, catalogue, paths, hashes)
        paths.update(sources)
        paths['focusRunner'] = focus_runner
        paths = {name: regular_file(path) for name, path in paths.items()}
        require(all(name in paths and paths[name] == path for name, path in local.items()),
                'Frozen inputs omit or remap a source or audited build asset')
        require(input_hashes(paths) == identities, 'Frozen input inventory or bytes differ')
        return paths, sources

    paths, sources = collect_inputs()
    require(identities['dist/zugumi.js'] == EXPECTED_CORE
            and receipt.get('runtimeArchiveSHA256') == identities['runtimeArchive'],
            'Frozen core or runtime identity differs')
    producer_identity(receipt, identities)
    baselines = {stage.name: release.stage_baseline(stage.baseline, EXPECTED_CORE) for stage in required}
    require(receipt.get('stageBaselines') == baselines, 'Full-plan baseline map differs')
    lock = json.loads(regular_file(source / 'scripts/browser-lock.json').read_text())
    recorded, stage_counts = {}, []
    observed_by_stage = {}
    for stage, step in zip(completed_stages, completed_steps):
        require(step.get('baseline') == baselines[stage.name], 'Stage baseline differs: ' + stage.name)
        files = step.get('filesSHA256')
        require(isinstance(files, dict) and files, 'Completed-stage file inventory is missing: ' + stage.name)
        for name, checksum in files.items():
            require(isinstance(name, str), 'Saved path is not a string')
            safe_name(name)
            require(name not in recorded and name != 'acceptance.json', 'Duplicate saved path: ' + name)
            require(isinstance(checksum, str) and re.fullmatch(r'[0-9a-f]{64}', checksum),
                    'Malformed saved checksum: ' + name)
            recorded[name] = checksum
        log = 'logs/' + stage.name + '.log'
        require(step.get('log') == log and log in files and files[log] == step.get('logSHA256'),
                'Completed-stage log identity differs: ' + stage.name)
        require(stage.artifact in files and step.get('artifactsSHA256') == {stage.artifact: files[stage.artifact]},
                'Completed-stage receipt identity differs: ' + stage.name)
        stage_directory = regular_directory((evidence / stage.artifact).parent)
        prefix = stage_directory.relative_to(evidence).as_posix()
        observed = {prefix + '/' + name: checksum for name, checksum in inventory(stage_directory).items()}
        observed[log] = digest(regular_file(evidence / log))
        require(observed == files, 'Completed-stage inventory or bytes differ: ' + stage.name)
        observed_by_stage[stage.name] = observed
        release.validate_stage_receipt(stage, evidence, identities, baselines[stage.name], release.VERSION, lock)
        data = json.loads(regular_file(evidence / stage.artifact).read_text())
        cases = data.get('cases')
        require(isinstance(cases, (list, dict)) and cases, 'Public condition inventory is missing: ' + stage.name)
        family, engine = stage.name.rsplit('-', 1)
        controls = control_counts(family, data)
        for key in FAILURE_FIELDS:
            require(key not in data or data[key] == [], 'Stage records failed observations: ' + stage.name + '/' + key)
        stage_counts.append(dict(name=stage.name, publicConditions=len(cases),
            directControls=sum(controls.values()), controlCollections=controls,
            baseline=baselines[stage.name], sourceReceiptSHA256=files[stage.artifact],
            savedFileCount=len(files), fileInventorySHA256=stable_hash(files)))
        print(json.dumps(dict(auditedStage=stage.name, publicConditions=len(cases),
                              directControls=sum(controls.values()))), flush=True)

    # Only completed directories and their logs belong to this audit. The raw
    # running stage may have partial files; those files are deliberately excluded.
    for stage in completed_stages:
        stage_directory = regular_directory((evidence / stage.artifact).parent)
        prefix = stage_directory.relative_to(evidence).as_posix()
        observed = {prefix + '/' + name: checksum for name, checksum in inventory(stage_directory).items()}
        log = 'logs/' + stage.name + '.log'
        observed[log] = digest(regular_file(evidence / log))
        require(observed == observed_by_stage[stage.name], 'Completed evidence changed during audit: ' + stage.name)
    final_paths, final_sources = collect_inputs()
    require(final_paths == paths and final_sources == sources, 'Frozen input paths changed during audit')
    require(digest(receipt_path) == receipt_hash, 'Raw interrupted receipt changed during audit')
    public = sum(row['publicConditions'] for row in stage_counts)
    direct = sum(row['directControls'] for row in stage_counts)
    return dict(
        kind='interrupted-focus-completed-stage-audit', completedStagesValid=True,
        plannedFocusComplete=False, completeAcceptance=False, fullAcceptanceRequested=False,
        requiredReleaseStages=82, plannedFocusedStages=32, verifiedCompletedStages=EXPECTED_COMPLETED,
        sourceCommit=EXPECTED_SOURCE, coreSHA256=EXPECTED_CORE, moduleSHA256=identities['dist/index.js'],
        acceptanceSHA256=receipt_hash, rawReceiptSHA256=receipt_hash,
        rawReceiptStatus=receipt['status'], rawReceiptPassed=False, rawEvidencePath=str(evidence),
        scope='Independent saved-evidence audit of fifteen completed Chromium stages only. The running sixteenth stage, all final WebKit stages and complete focus/release acceptance are excluded.',
        publicConditions=public, directControls=direct, stageCounts=stage_counts,
        perEngine={'chromium': dict(stages=EXPECTED_COMPLETED, publicConditions=public, directControls=direct),
                   'webkit': dict(stages=0, publicConditions=0, directControls=0, status='not-audited')},
        excludedStages=[dict(name=name, status=tail['status'] if index == 0 else 'not-recorded')
                        for index, name in enumerate(selected_names[EXPECTED_COMPLETED:])],
        frozenInputCount=len(identities), sourceInputCount=len(sources),
        frozenInputInventorySHA256=stable_hash(identities),
        sourceInputInventorySHA256=stable_hash({name: identities[name] for name in sources}),
        historicalComparisonJavaScriptFiles=40, latestAcceptedComparisonJavaScriptFiles=4,
        unacceptedCheckpointJavaScriptFiles=4, inputsCheckedBeforeAndAfter=True,
        savedFileCount=len(recorded), savedBytes=sum((evidence / name).stat().st_size for name in recorded),
        completedEvidenceInventorySHA256=stable_hash(recorded),
        auditorSHA256=digest(regular_file(Path(__file__))),
        maintainedFocusHelpersSHA256=identities['scripts/verify_rc40_focus.py'],
        stageReaderDispatcherSHA256=identities['scripts/rc40_receipts.py'],
        browserExecuted=False, buildExecuted=False, fullFocusVerifierExecuted=False,
        failures=[], auditedAt=datetime.now(timezone.utc).isoformat(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'assets', 'reference', 'checkpoint', 'runtime', 'evidence', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    output = args.output.absolute()
    require(not output.exists() and not output.is_symlink(), 'Choose a fresh partial-audit output')
    require(not any(parent.is_symlink() for parent in output.parents), 'Output contains a symbolic parent')
    for directory in (args.source.resolve(), args.evidence.resolve()):
        require(output.resolve() != directory and directory not in output.resolve().parents,
                'Partial audit output must remain outside source and raw evidence')
    result = audit(args)
    with output.open('x') as stream:
        stream.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in (
        'kind', 'completedStagesValid', 'plannedFocusComplete', 'completeAcceptance',
        'verifiedCompletedStages', 'publicConditions', 'directControls', 'savedFileCount', 'acceptanceSHA256',
    )}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AssertionError, subprocess.CalledProcessError) as error:
        print(json.dumps(dict(kind='interrupted-focus-completed-stage-audit',
            completedStagesValid=False, plannedFocusComplete=False, completeAcceptance=False,
            error=type(error).__name__ + ': ' + str(error))), flush=True)
        raise SystemExit(1)
