"""Reproduce RC29 browser acceptance against the preserved MIT RC28 build.

Each run uses a new output directory. Earlier attempts and their logs remain
intact, including when a build, browser, or comparison fails partway through.
The historical catalogue observations remain evidence of their original RC28
bundle; only the current catalogue and focused comparisons execute here.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from reproduce_rc28 import ROOT, acceptance_inputs, digest, input_hashes, write_receipt

VERSION = '0.1.0-rc.29'
RC28_CORE = '679e1f4b15d93735463e7925969185b98b830296b52616674b7c1f8b7fbae683'
RC28_CATALOGUE_CORE = '881883361c9608c7f9d71d919b9d8f2f76df17b4501698371463f4fb334774fe'


def optional_source_commit(repository):
    """A compact source archive has no Git metadata; an enclosing repo is unrelated."""
    try:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=repository, text=True, capture_output=True)
        if top.returncode or Path(top.stdout.strip()).resolve() != Path(repository).resolve():
            return None
        head = subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=repository, text=True, capture_output=True)
        return head.stdout.strip() if head.returncode == 0 else None
    except OSError:
        return None


def stages(previous, output, engines, runtime):
    def python(script, *arguments):
        return [sys.executable, ROOT / script, *arguments]
    for engine in engines:
        for name, script in [
            ('er-authored-titles', 'tests/inspect_er_authored_titles.py'),
            ('near-port', 'tests/inspect_near_port_alignment.py'),
            ('sequence-natural-columns', 'tests/inspect_sequence_natural_columns.py'),
        ]:
            yield f'{name}-{engine}', python(script, '--browser', engine, '--previous-dist', previous,
                                            '--dist', ROOT / 'dist', '--output', output / name / engine)
        yield f'request-isolation-{engine}', python('tests/inspect_request_isolation.py', '--browser', engine,
                                                  '--strict-environment', '--dist', ROOT / 'dist', '--output', output / 'request-isolation' / engine)
        yield f'module-{engine}', python('tests/inspect_module_browser.py', '--browser', engine,
                                       '--strict-environment', '--output', output / 'module')
        yield f'example-{engine}', python('tests/inspect_browser_example.py', '--browser', engine,
                                        '--strict-environment', '--output', output / 'example' / engine)
        yield f'runtime-{engine}', python('tests/inspect_runtime_delivery.py', runtime, '--browser', engine,
                                        '--strict-environment', '--host-mermaid', ROOT / 'comparison/vendor/mermaid-12.2.0.min.js',
                                        '--output', output / f'runtime-{engine}.json')
        yield f'catalogue-{engine}', python('scripts/check_development_print.py', '--browser', engine,
                                          '--strict-environment', '--output', output / f'development-{engine}.json',
                                          '--artwork', output / f'development-svg-{engine}')
        yield f'catalogue-comparison-{engine}', python('scripts/compare_catalogues.py',
            '--before', ROOT / f'evidence/rc28/development-{engine}.json',
            '--after', output / f'development-{engine}.json', '--before-version', '0.1.0-rc.28',
            '--after-version', VERSION, '--after-bundle', ROOT / 'dist/zugumi.js',
            '--output', output / f'catalogue-comparison-{engine}.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--output', type=Path, help='A new directory for this run; never overwrites previous evidence.')
    parser.add_argument('--browser', choices=['chromium', 'webkit'], action='append')
    parser.add_argument('--only', help='Run one stage explicitly; its receipt is not full acceptance.')
    args = parser.parse_args()
    output = (args.output or ROOT / 'evidence/rc29' / datetime.now(timezone.utc).strftime('run-%Y%m%dT%H%M%S%fZ')).resolve()
    if output.exists():
        raise ValueError('Choose a new output directory so earlier evidence cannot be overwritten: ' + str(output))
    output.mkdir(parents=True)
    logs = output / 'logs'
    logs.mkdir()
    engines = list(dict.fromkeys(args.browser or ['chromium', 'webkit']))
    all_stages = list(stages(args.previous_dist.resolve(), output, engines, args.runtime.resolve()))
    selected = [(name, command) for name, command in all_stages if not args.only or name == args.only]
    record = dict(kind='rc29-browser-acceptance', version=VERSION, startedAt=datetime.now(timezone.utc).isoformat(),
                  passed=False, status='preparing', steps=[], selectedStages=[name for name, _ in selected],
                  completeAcceptance=not args.only and set(engines) == {'chromium', 'webkit'},
                  runnerSHA256=digest(Path(__file__)), baselineCoreSHA256=RC28_CORE,
                  catalogueBaselineNote='Retained RC28 catalogue measurements use the initial RC28 bundle. The MIT amendment changed only its leading original-code license comment; its executable payload equality is recorded separately.')
    receipt = output / 'acceptance.json'
    write_receipt(receipt, record)
    active, log = None, None
    try:
        if not selected:
            raise ValueError('Unknown acceptance stage')
        if json.loads((ROOT / 'package.json').read_text())['version'] != VERSION:
            raise ValueError('This runner is pinned to ' + VERSION)
        previous = args.previous_dist.resolve()
        if digest(previous / 'zugumi.js') != RC28_CORE:
            raise ValueError('The actual MIT-amended RC28 distribution is required')
        paths, identities = acceptance_inputs(args.runtime.resolve(), VERSION)
        paths['previousCore'] = previous / 'zugumi.js'
        identities['previousCore'] = RC28_CORE
        for engine in engines:
            name = f'catalogueBaseline-{engine}'
            paths[name] = ROOT / f'evidence/rc28/development-{engine}.json'
            baseline = json.loads(paths[name].read_text())
            if baseline.get('coreSHA256') != RC28_CATALOGUE_CORE or baseline.get('version') != '0.1.0-rc.28':
                raise ValueError('Unexpected historical catalogue baseline: ' + engine)
            identities[name] = digest(paths[name])
        amendment = json.loads((ROOT / 'evidence/rc28/license-mit/payload-comparison.json').read_text())
        core_amendment = next((entry for entry in amendment.get('files', []) if entry.get('file') == 'zugumi.js'), {})
        if (amendment.get('passed') is not True or
            core_amendment.get('beforeSHA256') != RC28_CATALOGUE_CORE or
            core_amendment.get('afterSHA256') != RC28_CORE or
            core_amendment.get('executablePayloadIdentical') is not True):
            raise ValueError('The MIT amendment must connect the recorded catalogue bundle to the focused baseline')
        paths['licenseAmendmentComparison'] = ROOT / 'evidence/rc28/license-mit/payload-comparison.json'
        identities['licenseAmendmentComparison'] = digest(paths['licenseAmendmentComparison'])
        # Browser probes import production source and shared measurement code.
        # Bind those inputs as well as the shipped JavaScript so a concurrent
        # edit cannot silently change the test performed midway through a run.
        for folder, patterns in [('src', ('*.ts',)), ('tests', ('*.ts', '*.py')),
                                 ('scripts', ('*.ts', '*.py', 'browser-lock.json')),
                                 ('fixtures', ('*.mmd', '*.json')),
                                 ('examples', ('*.html', '*.js', '*.css'))]:
            for pattern in patterns:
                for path in (ROOT / folder).rglob(pattern):
                    name = path.relative_to(ROOT).as_posix()
                    paths[name] = path
                    identities[name] = digest(path)
        source_commit = optional_source_commit(ROOT)
        record.update(status='running', coreSHA256=identities['dist/zugumi.js'], inputSHA256=identities,
                      runtimeArchiveSHA256=identities['runtimeArchive'], sourceCommit=source_commit)
        write_receipt(receipt, record)
        for name, command in selected:
            if input_hashes(paths) != identities:
                raise RuntimeError('Acceptance inputs changed; rebuild and start a new run')
            print('START', name, flush=True)
            log = logs / f'{name}.log'
            active = dict(name=name, status='running', exitCode=None, log=log.relative_to(output).as_posix())
            record['steps'].append(active)
            write_receipt(receipt, record)
            with log.open('w') as stream:
                result = subprocess.run([str(part) for part in command], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            active.update(status='passed' if result.returncode == 0 else 'failed', exitCode=result.returncode, logSHA256=digest(log))
            if result.returncode:
                record.update(status='failed', finishedAt=datetime.now(timezone.utc).isoformat())
                write_receipt(receipt, record)
                print('FAIL', name, '\n' + '\n'.join(log.read_text().splitlines()[-24:]), flush=True)
                return result.returncode
            if input_hashes(paths) != identities:
                raise RuntimeError('Acceptance inputs changed during ' + name)
            write_receipt(receipt, record)
            print('PASS', name, flush=True)
        record.update(passed=True, status='passed', finishedAt=datetime.now(timezone.utc).isoformat())
        write_receipt(receipt, record)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        message = f'{type(error).__name__}: {error}'
        record.update(passed=False, status='interrupted' if isinstance(error, KeyboardInterrupt) else 'failed',
                      error=message, finishedAt=datetime.now(timezone.utc).isoformat())
        if active is not None and active.get('status') == 'running':
            active.update(status='failed', error=message)
            if log and log.exists():
                active['logSHA256'] = digest(log)
        write_receipt(receipt, record)
        print('FAIL', message, flush=True)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == '__main__':
    raise SystemExit(main())
