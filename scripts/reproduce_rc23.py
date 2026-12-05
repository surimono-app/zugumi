"""Reproduce RC23 captures, printed samples and verification from the RC22 ZIP.

Requires the pinned Bun dependencies, Python packages, browsers and Japanese
fonts described in browser-lock.json. No dependency download is performed.
The final source ZIP is packaged separately after review and a Git commit.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from browser_env import ROOT, write_json
from make_compact_labels_reader import manuscripts, BASELINE_CASES

BASE_ARCHIVE = '5182d79726651caa9008527b2f092ac58b91b7babeeda187da614448a42c687d'
BASE_CORE = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
OUT = ROOT / 'evidence/rc23'
ENGINES = ('chromium', 'webkit')


def run(*arguments):
    command = [str(value) for value in arguments]
    print('Running:', ' '.join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def python(script, *arguments):
    run(sys.executable, ROOT / script, *arguments)


def extract_baseline(archive, destination):
    if sha256(archive.read_bytes()).hexdigest() != BASE_ARCHIVE:
        raise ValueError('The original RC22 source ZIP is required; its SHA-256 differs.')
    with ZipFile(archive) as zipped:
        prefix = 'zugumi/dist/'
        for name in zipped.namelist():
            if not name.startswith(prefix) or name.endswith('/'):
                continue
            relative = PurePosixPath(name.removeprefix(prefix))
            if relative.is_absolute() or '..' in relative.parts or '\\' in str(relative):
                raise ValueError('Invalid distribution path in the baseline archive.')
            target = destination / str(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zipped.read(name))
    if sha256((destination / 'zugumi.js').read_bytes()).hexdigest() != BASE_CORE:
        raise ValueError('The baseline renderer differs from RC22.')


def select_reader_cases(engines=ENGINES):
    """Use the exact complete-catalogue observations; never redraw the PDF subset."""
    identifiers = [row['id'] for row in manuscripts()]
    for engine in engines:
        catalogue = json.loads((OUT / f'development-{engine}.json').read_text())
        indexed = {row['id']: row for row in catalogue['cases']}
        if len(indexed) != len(catalogue['cases']):
            raise ValueError('Duplicate source IDs in the complete catalogue.')
        write_json(OUT / f'cases/current-{engine}.json',
                   {**catalogue, 'cases': [indexed[name] for name in identifiers]})
    full = json.loads((OUT / 'development-chromium.json').read_text())
    indexed = {row['id']: row for row in full['cases']}
    if len(indexed) != len(full['cases']):
        raise ValueError('Duplicate source IDs in the complete catalogue.')
    selected = [indexed[name] for name in identifiers]
    destination = OUT / 'cases/current-svg'
    destination.mkdir(parents=True, exist_ok=True)
    expected = set()
    for row in selected:
        for result in row['papers'].values():
            if not result['ok']:
                continue
            name = result['svgFile']
            if Path(name).name != name:
                raise ValueError('Invalid measured SVG name.')
            source = OUT / 'development-svg-chromium' / name
            if sha256(source.read_bytes()).hexdigest() != result['svgSHA256']:
                raise ValueError('Measured SVG differs: ' + name)
            shutil.copyfile(source, destination / name)
            expected.add(name)
    # A prior successful drawing must not survive for a now-diagnosed case.
    for old in destination.glob('*.svg'):
        if old.name not in expected:
            old.unlink()


def capture(baseline):
    python('scripts/make_preview_fonts.py')
    python('scripts/make_engineering_font.py')
    run('bun', 'run', 'check')
    run('bun', 'run', 'build')
    python('tests/inspect_bundle.py')
    for engine in ENGINES:
        python('scripts/check_development_print.py', '--browser', engine,
               '--strict-environment', '--output', OUT / f'development-{engine}.json',
               '--artwork', OUT / f'development-svg-{engine}')
        python('tests/inspect_saved_label_readability.py', '--browser', engine,
               '--record', OUT / f'development-{engine}.json',
               '--artwork', OUT / f'development-svg-{engine}',
               '--output', OUT / f'saved-label-readability-{engine}.json')
        python('tests/inspect_er_paper_fit.py', '--browser', engine,
               '--previous-dist', baseline, '--baseline-release', 'rc22',
               '--output', OUT / 'er', '--artwork')
        python('tests/inspect_saved_er_paper_fit.py', '--browser', engine,
               '--record', OUT / 'er' / f'er-paper-fit-{engine}.json',
               '--output', OUT / 'er' / f'saved-paper-fit-{engine}.json')
        python('tests/inspect_er_spacing.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / 'er')
        python('tests/inspect_er_parallel_controls.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / 'er-controls')
        python('tests/inspect_sequence_identifiers.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / 'sequence')
        python('tests/inspect_sequence_theme_contract.py', '--browser', engine,
               '--previous-dist', baseline,
               '--output', OUT / 'sequence' / f'theme-contract-{engine}.json')


def assemble(baseline, runtime):
    select_reader_cases()
    ids = [argument for name in BASELINE_CASES for argument in ('--only', name)]
    python('scripts/check_development_print.py', '--browser', 'chromium',
           '--strict-environment', '--mode', 'view', '--dist', baseline,
           '--output', OUT / 'cases/before-chromium.json',
           '--artwork', OUT / 'cases/before-svg', *ids)
    python('scripts/make_compact_labels_reader.py')
    python('scripts/print_compact_labels_cases.py')
    python('scripts/package_compact_labels_manuscripts.py')
    python('scripts/package_runtime.py', runtime)


def verify(baseline, previous, runtime):
    for engine in ENGINES:
        python('tests/inspect_compact_labels_reader.py', '--browser', engine,
               '--strict-environment', '--output', OUT / f'reader-{engine}.json')
        python('tests/inspect_er_spacing_delivery.py', '--browser', engine,
               '--output', OUT / 'er' / f'delivery-spacing-{engine}.json')
        python('tests/inspect_sequence_identifiers_delivery.py', '--browser', engine,
               '--output', OUT / 'sequence' / f'delivery-identifiers-{engine}.json')
        python('tests/inspect_runtime_delivery.py', runtime, '--browser', engine,
               '--strict-environment', '--host-mermaid', ROOT / 'comparison/vendor/mermaid-12.2.0.min.js',
               '--output', OUT / f'runtime-{engine}.json')
    # Run paired timings serially after functional browser captures have ended.
    for engine in ENGINES:
        python('scripts/benchmark_typography.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / f'typography-timing-{engine}.json')
        python('scripts/benchmark_compact_labels.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / f'compact-labels-timing-{engine}.json')
    python('scripts/verify_rc23.py', '--previous', previous, '--runtime', runtime)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True, help='Original RC22 source ZIP')
    parser.add_argument('--runtime', type=Path, required=True, help='RC23 runtime ZIP to create or verify')
    parser.add_argument('--phase', choices=('all', 'capture', 'assemble', 'verify'), default='all',
                        help='Resume a phase; final verification rejects stale or missing captures')
    args = parser.parse_args()
    previous, runtime = args.previous.resolve(), args.runtime.resolve()
    with TemporaryDirectory(prefix='zugumi-rc22-') as temporary:
        baseline = Path(temporary) / 'dist'
        extract_baseline(previous, baseline)
        if args.phase in ('all', 'capture'):
            capture(baseline)
        if args.phase in ('all', 'assemble'):
            assemble(baseline, runtime)
        if args.phase in ('all', 'verify'):
            verify(baseline, previous, runtime)
