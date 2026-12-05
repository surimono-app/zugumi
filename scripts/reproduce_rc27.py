"""Reproduce RC27 captures, printed samples and verification from the RC26 ZIP.

Requires the pinned Bun dependencies, Python packages, browsers and Japanese
fonts described in scripts/browser-lock.json. No dependency download is performed.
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
from make_sequence_self_reader import manuscripts, BASELINE_CASES

BASE_ARCHIVE = '4f848aa45715b2e2adeea2b532849122b36c5f3d88af78b3315a9c058e0bc2d5'
BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
OUT = ROOT / 'evidence/rc27'
ENGINES = ('chromium', 'webkit')


def run(*arguments):
    command = [str(value) for value in arguments]
    print('Running:', ' '.join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def python(script, *arguments):
    run(sys.executable, ROOT / script, *arguments)


def extract_baseline(archive, destination):
    from check_archive import file_sha256
    if file_sha256(archive) != BASE_ARCHIVE:
        raise ValueError('The original RC26 source ZIP is required; its SHA-256 differs.')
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
        raise ValueError('The baseline renderer differs from RC26.')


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


def capture(baseline, message_baseline):
    if sha256((message_baseline / 'zugumi.js').read_bytes()).hexdigest() != 'ce5cf93d57fb49aac0b29d34aff58817b01a96e30ee29af8beb5a787c22317fb':
        raise ValueError('Direct controls require the actual RC25 renderer.')
    python('scripts/update_sequence_self_navigation.py')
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
        python('tests/inspect_sequence_rc27_comparison.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / 'sequence')
        python('tests/inspect_sequence_lanes_direct.py', '--browser', engine,
               '--output', OUT / 'sequence')
        python('tests/inspect_sequence_recovery_controls.py', '--browser', engine,
               '--output', OUT / 'sequence')
        python('tests/inspect_sequence_rc27_theme.py', '--browser', engine,
               '--previous-dist', baseline,
               '--output', OUT / 'sequence' / f'theme-contract-{engine}.json')
        python('tests/inspect_sequence_refinement_height.py', '--browser', engine,
               '--output', OUT / 'height-controls')
        python('tests/inspect_sequence_message_controls.py', '--browser', engine,
               '--previous-dist', message_baseline, '--output', OUT / 'message-controls')
        python('tests/inspect_sequence_rc27_search_controls.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT)
        python('tests/inspect_sequence_message_themes.py', '--browser', engine,
               '--previous-dist', message_baseline, '--output', OUT / f'message-themes-{engine}.json')
        python('tests/inspect_sequence_message_markers.py', '--browser', engine, '--output', OUT/'marker-controls')
        python('tests/inspect_sequence_self_controls.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT/'self-controls')
        python('tests/inspect_sequence_self_themes.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT)




def assemble(baseline, runtime):
    select_reader_cases()
    ids = [argument for name in BASELINE_CASES for argument in ('--only', name)]
    python('scripts/check_development_print.py', '--browser', 'chromium',
           '--strict-environment', '--mode', 'view', '--dist', baseline,
           '--output', OUT / 'cases/before-chromium.json',
           '--artwork', OUT / 'cases/before-svg', *ids)
    python('scripts/make_sequence_self_reader.py')
    python('scripts/print_sequence_self_cases.py')
    python('scripts/package_sequence_self_manuscripts.py')
    python('scripts/package_runtime.py', runtime)


def verify(baseline, previous, runtime):
    for engine in ENGINES:
        python('tests/inspect_rc27_catalogue_selection.py', '--browser', engine,
               '--output', OUT / f'catalogue-selection-{engine}.json')
        python('tests/inspect_sequence_self_reader.py', '--browser', engine,
               '--strict-environment', '--page', OUT / 'index.html', '--output', OUT / f'reader-{engine}.json')
        python('tests/inspect_sequence_rc27_caption_delivery.py', '--browser', engine,
               '--evidence', OUT, '--output', OUT / 'sequence' / f'delivery-refinement-{engine}.json')
        python('tests/inspect_sequence_rc27_message_delivery.py', '--browser', engine,
               '--evidence', OUT, '--output', OUT / 'sequence' / f'message-delivery-{engine}.json')
        python('tests/inspect_runtime_delivery.py', runtime, '--browser', engine,
               '--strict-environment', '--host-mermaid', ROOT / 'comparison/vendor/mermaid-12.2.0.min.js',
               '--output', OUT / f'runtime-{engine}.json')
    # Run paired timings serially after functional browser captures have ended.
    for engine in ENGINES:
        python('scripts/benchmark_typography.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / f'typography-timing-{engine}.json')
        python('scripts/benchmark_sequence_refinement.py', '--browser', engine,
               '--previous-dist', baseline, '--output', OUT / f'sequence-refinement-timing-{engine}.json')
    python('scripts/verify_rc27.py', '--previous', previous, '--runtime', runtime)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True, help='Original RC26 source ZIP')
    parser.add_argument('--runtime', type=Path, required=True, help='RC27 runtime ZIP to create or verify')
    parser.add_argument('--message-baseline', type=Path, required=True, help='Actual RC25 dist for overlapping direct-control inputs')
    parser.add_argument('--phase', choices=('all', 'capture', 'assemble', 'verify'), default='all',
                        help='Resume a phase; final verification rejects stale or missing captures')
    args = parser.parse_args()
    previous, runtime = args.previous.resolve(), args.runtime.resolve()
    with TemporaryDirectory(prefix='zugumi-rc26-') as temporary:
        baseline = Path(temporary) / 'dist'
        extract_baseline(previous, baseline)
        if args.phase in ('all', 'capture'):
            capture(baseline, args.message_baseline.resolve())
        if args.phase in ('all', 'assemble'):
            assemble(baseline, runtime)
        if args.phase in ('all', 'verify'):
            verify(baseline, previous, runtime)
