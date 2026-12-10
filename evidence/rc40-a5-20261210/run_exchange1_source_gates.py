"""Capture actual source gates for one clean work-branch candidate."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import time


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--expected-source', required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if source in output.parents or output.exists():
        raise ValueError('Use a new result directory outside the source')
    sys.path.insert(0, str(source / 'scripts'))
    import check_python_source as checker

    def git(*command):
        return subprocess.check_output(['git', '-C', str(source), *command], text=True).strip()

    def state():
        return dict(commit=git('rev-parse', 'HEAD'), tree=git('rev-parse', 'HEAD^{tree}'),
                    trackedStatus=git('status', '--porcelain', '--untracked-files=no'))

    initial = state()
    checker.require(initial['commit'] == args.expected_source and initial['trackedStatus'] == '',
                    'The expected clean source is required')
    before = checker.inventory(source)
    selection = json.loads((source / 'scripts/python-source-selection.json').read_text())
    selected, excluded = checker.selection_entries(selection, source)
    output.mkdir(parents=True)
    (output / 'source-distribution-inventory.json').write_text(json.dumps(before, indent=2) + '\n')
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    summary = dict(kind='zugumi-exchange-one-source-gates', sourceCommit=initial['commit'],
        sourceTree=initial['tree'], startedAt=now(), passed=False, completeAcceptance=False,
        stages=[], selectionSHA256=digest(source / 'scripts/python-source-selection.json'),
        sourceInventorySHA256=digest(output / 'source-distribution-inventory.json'),
        wrapperSHA256=digest(__file__))
    commands = (
        ('check', ['bun', 'run', 'check']),
        ('build', ['bun', 'run', 'build']),
        ('bundle-audit', [sys.executable, 'tests/inspect_bundle.py']),
        ('python-source', [sys.executable, 'scripts/check_python_source.py', '--source', str(source),
            '--selection', str(source / 'scripts/python-source-selection.json'),
            '--output', str(output / 'python-source-checks.json')]),
    )
    try:
        for name, command in commands:
            checker.require(state() == initial and checker.inventory(source) == before,
                            'Source or distribution changed before ' + name)
            started, clock = now(), time.monotonic()
            print('START ' + name, flush=True)
            log_path = output / (name + '.log')
            with log_path.open('x') as log:
                result = subprocess.run(command, cwd=source, stdout=log, stderr=subprocess.STDOUT)
            row = dict(name=name, command=command, exitCode=result.returncode, log=log_path.name,
                logSHA256=digest(log_path), startedAt=started, finishedAt=now(), seconds=time.monotonic()-clock)
            summary['stages'].append(row)
            checker.require(result.returncode == 0, name + ' failed')
            checker.require(state() == initial and checker.inventory(source) == before,
                            'Source or distribution changed during ' + name)
            print('PASS ' + name, flush=True)
        py = json.loads((output / 'python-source-checks.json').read_text())
        checker.require(py['passed'] is True and py['selectedTestIds'] == py['executedTestIds'] == selected,
                        'The maintained Python selection was not executed exactly')
        checker.require(py['successfulTests'] == py['testsRun'] == len(selected)
                        and py['sourceCommit'] == initial['commit'], 'Python source identity differs')
        log = (output / 'check.log').read_text()
        bun = {}
        for key, pattern in [('tests', r'^\s*(\d+) pass$'), ('failures', r'^\s*(\d+) fail$'),
                             ('assertions', r'^\s*(\d+) expect\(\) calls$')]:
            values = re.findall(pattern, log, re.MULTILINE)
            checker.require(len(values) == 1, 'Ambiguous Bun summary: ' + key)
            bun[key] = int(values[0])
        checker.require(bun['failures'] == 0, 'Bun reported failures')
        summary.update(passed=True, bun=bun,
            python=dict(discovered=py['discoveredTests'], selected=len(selected), executed=py['testsRun'],
                successful=py['successfulTests'], excludedHistorical=len(excluded),
                receiptSHA256=digest(output / 'python-source-checks.json')),
            sourceAndDistributionUnchanged=True,
            javascriptSHA256={p.name:digest(p) for p in sorted((source / 'dist').glob('*.js'))})
    except Exception as error:
        summary['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        summary['finishedAt'] = now()
        (output / 'source-gates-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({key: summary[key] for key in ('passed', 'sourceCommit', 'bun', 'python')}), flush=True)


if __name__ == '__main__':
    main()
