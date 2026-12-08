"""Record independently checked RC39 source and SDK bytes after source freeze.

All counts are read from the exact execution receipts and checked against their
logs, committed selection and actual distribution. The complete browser receipt
must identify the same accepted source. Results are staged outside the source in
a fresh directory. No build, browser execution or publication occurs here.
"""

import argparse
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

VERSION = '0.1.0-rc.39'
RELEASE = 'rc39'
HISTORICAL_EXCLUSIONS = 47
UNAVAILABLE_INPUTS = 10


def require(value, message):
    if not value:
        raise ValueError(message)


def ordinary(path, directory=False):
    path = Path(path).absolute()
    require(not path.is_symlink() and not any(p.is_symlink() for p in path.parents), 'Linked evidence input')
    require(path.is_dir() if directory else path.is_file() and stat.S_ISREG(path.stat().st_mode),
            'Expected an ordinary evidence ' + ('directory' if directory else 'file'))
    return path.resolve()


def digest(path):
    value = sha256()
    with ordinary(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(ordinary(path).read_text())


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def inventory(directory):
    result = {}
    for path in sorted(ordinary(directory, True).rglob('*')):
        require(not path.is_symlink(), 'Linked evidence inventory')
        if not path.is_dir():
            result[path.relative_to(directory).as_posix()] = dict(bytes=path.stat().st_size, sha256=digest(path))
    return result


def evidence_file(parent, name):
    require(isinstance(name, str) and name and not Path(name).is_absolute()
            and '\\' not in name and all(p not in ('', '.', '..') for p in name.split('/')),
            'Unsafe supporting artifact path')
    return ordinary(parent / name)


def validate_python(row, selection, *, head, tree, selection_sha, runner_sha, exclusions_sha):
    require(row.get('kind') == 'zugumi-current-source-python-check' and row.get('passed') is True
            and row.get('version') == selection.get('version') == VERSION
            and row.get('sourceCommit') == head and row.get('sourceTreeSHA') == tree,
            'Python gate identifies another committed source')
    require(row.get('selectionSHA256') == selection_sha and row.get('runnerSHA256') == runner_sha
            and row.get('exclusionsSHA256') == exclusions_sha,
            'Python gate used different maintained source inputs')
    selected = selection['selectedTestIds']
    excluded = selection['excludedHistoricalTests']
    require(len(excluded) == HISTORICAL_EXCLUSIONS and len(selected) == len(set(selected))
            and row.get('selectedTestIds') == row.get('executedTestIds') == selected
            and [{key: entry[key] for key in ('id', 'reason')} for entry in row['excludedHistoricalTests']] == excluded
            and row.get('testsRun') == row.get('successfulTests') == row.get('selectedTests')
                == selection['selectedTests'] == len(selected)
            and row.get('discoveredTests') == selection['discoveredTests'] == len(selected) + len(excluded),
            'Current Python scope or ordered execution is incomplete')
    require(row.get('sourceAndDistributionUnchanged') is True and row.get('untrackedEvidenceFiles') == []
            and row.get('originalFullHistoryRecovered') is False
            and row.get('completeHistoricalSuitePassed') is False,
            'Python gate source or historical scope differs')
    for key in ('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses',
                'selectionMissingFromDiscovery', 'discoveryMissingFromSelection'):
        require(row.get(key) == [], 'Unsuccessful Python execution: ' + key)


def bun_totals(log):
    passed = re.findall(r'\n\s+(\d+) pass\n', log)
    assertions = re.findall(r'\n\s+(\d+) expect\(\) calls\n', log)
    failed = re.findall(r'\n\s+(\d+) fail\n', log)
    require(len(passed) == len(assertions) == len(failed) == 1 and failed == ['0']
            and int(passed[0]) > 0 and int(assertions[0]) > 0,
            'Bun execution log lacks one complete passing summary')
    return int(passed[0]), int(assertions[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'combined', 'sdk-record', 'sdk-log', 'sdk-archive'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--acceptance', type=Path, required=True, help='Complete final frozen browser acceptance directory')
    parser.add_argument('--inherited-provenance', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='Fresh staged release-evidence directory')
    args = parser.parse_args()
    root = ordinary(args.source, True)
    candidate = args.output.absolute()
    output = ordinary(candidate.parent, True) / candidate.name
    require(not output.exists() and not output.is_symlink(), 'Choose a fresh staged output directory')
    require(not output.is_relative_to(root), 'Stage the record set outside the source checkout')
    output.mkdir()
    require(read(root / 'package.json')['version'] == VERSION, 'Source package version differs')
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        environment.pop(name, None)
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root, env=environment, text=True).strip()
    head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
    require(not git('status', '--porcelain', '--untracked-files=no'), 'Committed source must remain clean')
    combined = read(args.combined)
    wrapper = ordinary(args.combined.parent / 'verify_rc39_source.py')
    require(digest(wrapper) == combined.get('producerSHA256'), 'Source execution wrapper differs')
    driver = combined.get('pythonDriver', {})
    driver_log = evidence_file(args.combined.parent, driver.get('log'))
    require(driver.get('exitCode') == 0 and digest(driver_log) == driver.get('logSHA256'), 'Python driver log differs')
    build_path, python_path = ordinary(combined['build']['file']), ordinary(combined['python']['file'])
    build, python, sdk = read(build_path), read(python_path), read(args.sdk_record)
    require(digest(build_path) == combined['build']['sha256'] and digest(python_path) == combined['python']['sha256'],
            'Aggregate source receipt is stale')
    require(all(record.get('passed') is True for record in (combined, build, python))
            and combined.get('trackedGitClean') is True
            and combined.get('sourceCommit') == build.get('head') == head
            and combined.get('sourceTree') == build.get('tree') == tree,
            'Independent source receipts identify another source commit or tree')
    require(build.get('exactDistribution') is True and build.get('referenceUnchanged') is True
            and build.get('trackedBefore') == build.get('trackedAfter') == '',
            'Independent source or distribution changed during the build')
    distribution = inventory(root / 'dist')
    declarations = sum(name.startswith('types/') and name.endswith('.d.ts') for name in distribution)
    require(distribution == build.get('distribution') and build.get('fileCount') == len(distribution)
            and build.get('declarationCount') == declarations
            and build.get('bundleAuditSHA256') == digest(root / 'evidence/bundle-contents.json'),
            'Independent build does not match the current audited distribution')
    distribution_modes = {name: '100755' if (root / 'dist' / name).stat().st_mode & 0o111 else '100644' for name in distribution}
    require(distribution_modes == build.get('distributionModes'), 'Distribution executable modes differ')
    selection = read(root / 'scripts/python-source-selection.json')
    validate_python(python, selection, head=head, tree=tree,
        selection_sha=digest(root / 'scripts/python-source-selection.json'),
        runner_sha=digest(root / 'scripts/check_python_source.py'),
        exclusions_sha=digest(root / 'scripts/python-source-exclusions.json'))
    artifacts = python.get('artifacts', {})
    require(set(artifacts) == {'log', 'inventory'}, 'Python log and full inventory are required')
    python_artifacts = {}
    for name, row in artifacts.items():
        path = evidence_file(python_path.parent, row['file'])
        require(path.stat().st_size == row['bytes'] and digest(path) == row['sha256'], 'Python supporting artifact differs')
        python_artifacts[name] = path
    audited = read(python_artifacts['inventory'])
    require(audited.get('distribution') == {'dist/' + name: row for name, row in distribution.items()}
            and audited.get('untrackedEvidenceFiles') == [], 'Python inventory describes another distribution')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / 'scripts'))
    verifier = importlib.import_module('verify_frozen_acceptance')
    release = importlib.import_module('reproduce_rc39')
    accepted = verifier.verify_acceptance(args.acceptance, root=root, release=release)
    require(accepted.get('sourceCommit') == head and accepted.get('coreSHA256') == distribution['zugumi.js']['sha256'],
            'Browser acceptance identifies another source or distribution')
    acceptance_hash = digest(args.acceptance / 'acceptance.json')
    exporter = importlib.import_module('export_public_source')
    tracked = {entry.path: dict(mode=entry.mode, gitBlob=entry.oid, bytes=entry.size, sha256=digest(root / entry.path))
               for entry, kind in exporter.entries_at(root, head) if kind == 'blob'}
    require(audited.get('trackedSource') == tracked, 'Python inventory describes another committed source tree')
    steps = build.get('steps', [])
    require(len(steps) == 3 and {row['name'] for row in steps} == {'check', 'build', 'bundle-audit'},
            'All independent source commands are required exactly once')
    build_logs = {}
    for step in steps:
        path = ordinary(step['log'])
        require(step['exitCode'] == 0 and digest(path) == step['logSHA256'], 'Source command did not pass')
        build_logs[step['name']] = path
    log = build_logs['check'].read_text()
    units, assertions = bun_totals(log)
    require(units == combined['build']['unitTests'] and assertions == combined['build']['unitAssertions'],
            'Bun totals differ from the actual independent execution')
    core, module = distribution['zugumi.js']['sha256'], distribution['index.js']['sha256']
    require(sdk.get('version') == VERSION and sdk.get('coreSHA256') == core and sdk.get('moduleSHA256') == module
            and sdk.get('publishedToRegistry') is False and sdk.get('archiveSHA256') == digest(args.sdk_archive)
            and sdk.get('bytes') == ordinary(args.sdk_archive).stat().st_size
            and sdk.get('isolatedNodeImport', {}).get('version') == VERSION
            and {'renderDiagram', 'renderStandardDiagram'} <= set(sdk['isolatedNodeImport'].get('exports', []))
            and sorted(sdk.get('typescript', [])) == ['Bundler', 'NodeNext'], 'SDK consumer identity differs')
    require(read(args.sdk_log) == sdk, 'SDK execution log differs from its emitted receipt')
    inherited_path = ordinary(args.inherited_provenance or root / 'evidence/rc36/source-logs/inherited-python-provenance.json')
    inherited = read(inherited_path)
    missing = inherited['unavailableHistoricalFixtures']
    require(len(missing) == len(set(missing)) == UNAVAILABLE_INPUTS
            and inherited.get('originalFullHistoryRecovered') is False
            and inherited.get('completeHistoricalSuitePassed') is False, 'Inherited historical scope differs')
    jobs = [(args.combined, 'source-logs/' + Path(args.combined).name),
            (build_path, 'source-logs/' + build_path.name),
            *[(path, 'source-logs/' + path.name) for path in build_logs.values()],
            (python_path, 'python-source-checks/execution.json'),
            (python_artifacts['log'], 'python-source-checks/execution.log'),
            (python_artifacts['inventory'], 'python-source-checks/execution.inventory.json'),
            *[(root / 'scripts' / name, 'python-source-checks/' + name) for name in
              ('check_python_source.py', 'python-source-selection.json', 'python-source-exclusions.json')],
            (inherited_path, 'source-logs/inherited-python-provenance.json'),
            (args.sdk_record, 'source-logs/package-check.raw.json'), (args.sdk_log, 'source-logs/package-check.log'),
            (wrapper, 'source-logs/verify_rc39_source.py'),
            (driver_log, 'source-logs/independent-python-driver.log'),
            (Path(__file__), 'source-logs/make_source_records_final.py')]
    require(len({name for _, name in jobs}) == len(jobs), 'Source record destination names collide')
    original = {str(ordinary(path)): digest(path) for path, _ in jobs}
    names = ('source-logs', 'python-source-checks', 'source-checks.json', 'package-check.json')
    existing = [output / name for name in names if (output / name).exists() or (output / name).is_symlink()]
    for path in existing:
        ordinary(path, path.is_dir())
    require(not existing, 'Fresh staging contains existing source records')
    with tempfile.TemporaryDirectory(prefix='.rc39-source-records-', dir=output.parent) as temporary:
        staging = Path(temporary)
        for path, name in jobs:
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            require(digest(target) == original[str(ordinary(path))], 'Source record copy differs')
        (staging / 'python-source-checks/README.md').write_text(f'''# Current-source Python verification

The maintained runner discovered {python['discoveredTests']} tests and executed all
{python['selectedTests']} selected IDs in their recorded order. The same {HISTORICAL_EXCLUSIONS}
individually locked historical methods are excluded; no skips or expected failures
count as success. Source, distribution and Git identity stayed unchanged.

`execution.json`, its log and inventory, and the copied runner/selection/exclusion
files preserve the actual result. Recorded workspace paths are provenance, not
paths required on a recipient's machine. The unchanged inherited record at
`../source-logs/inherited-python-provenance.json` names {UNAVAILABLE_INPUTS} unavailable
original inputs. It is not a new historical-suite execution or recovered history.
''')
        sdk_result = {**sdk, 'passed': True, 'originalReceipt': 'source-logs/package-check.raw.json',
            'originalReceiptSHA256': digest(args.sdk_record), 'executionLog': 'source-logs/package-check.log',
            'executionLogSHA256': digest(args.sdk_log)}
        save(staging / 'package-check.json', sdk_result)
        warnings, information = re.search(r'Found (\d+) warnings', log), re.search(r'Found (\d+) infos', log)
        result = dict(kind=RELEASE + '-source-checks', version=VERSION, passed=True,
            coreSHA256=core, moduleSHA256=module, sourceCommit=head, sourceTree=tree,
            acceptanceReceiptSHA256=acceptance_hash,
            scope='Independent clean committed source execution; fresh public-tree retrieval is recorded separately.',
            bunTests=units, bunAssertions=assertions,
            lint=dict(passed=True, errors=0, warnings=int(warnings[1]) if warnings else 0,
                      information=int(information[1]) if information else 0),
            typecheckPassed=True, buildPassed=True, bundleAuditPassed=True,
            distributionFiles=len(distribution), typeDeclarations=declarations, distributionBytesReproduced=True,
            distributionModesReproduced=True, trackedSourceModesVerified=True,
            python={key: python[key] for key in ('passed', 'discoveredTests', 'selectedTests', 'testsRun',
                'successfulTests', 'failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses',
                'sourceAndDistributionUnchanged')}, historicalPythonMethodsExcluded=HISTORICAL_EXCLUSIONS,
            unavailableOriginalHistoricalInputs=UNAVAILABLE_INPUTS, historicalPythonSuitePassed=False,
            originalRecoveredHistoryIncluded=False, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
            producerSHA256=digest(Path(__file__)),
            records={p.relative_to(staging).as_posix(): digest(p) for folder in
                     ('source-logs', 'python-source-checks') for p in sorted((staging / folder).iterdir())})
        save(staging / 'source-checks.json', result)
        require(all(digest(Path(path)) == checksum for path, checksum in original.items())
                and inventory(root / 'dist') == distribution and git('rev-parse', 'HEAD') == head
                and digest(args.acceptance / 'acceptance.json') == acceptance_hash
                and not git('status', '--porcelain', '--untracked-files=no'), 'Source verification input changed')
        installed = []
        try:
            for name in names:
                require(not (output / name).exists(), 'Source record target appeared during preparation')
                os.replace(staging / name, output / name)
                installed.append(name)
        except Exception:
            for name in reversed(installed):
                os.replace(output / name, staging / name)
            raise
    print(json.dumps({key: result[key] for key in ('passed', 'coreSHA256', 'sourceCommit', 'bunTests',
        'bunAssertions', 'distributionFiles', 'typeDeclarations')}))


if __name__ == '__main__':
    main()
