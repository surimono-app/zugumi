"""Measure RC15 acceptance families against one frozen current and RC14 build.

Run Chromium and WebKit independently. The budget phase should run alone when
using its wall-clock timings; all other phase records are tied to both hashes.
Reader, print and packaged-runtime checks are produced by their own drivers.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from browser_env import ROOT
from verify_rc15 import RC14_CORE_SHA256, validate_generated


def run(args):
    dist, previous = args.dist.resolve(), args.previous_dist.resolve()
    out = ROOT / 'evidence/rc15'
    checksum = lambda path: sha256(path.read_bytes()).hexdigest()
    core = checksum(dist / 'zugumi.js')
    if checksum(previous / 'zugumi.js') != RC14_CORE_SHA256:
        raise ValueError('Expected the verified RC14 reference build.')

    def command(script, *options, use_dist=None, expected=(0,)):
        print(args.browser, args.phase, script, flush=True)
        result = subprocess.run([sys.executable, str(ROOT / script), '--browser', args.browser,
                                 '--dist', str(use_dist or dist), *map(str, options)], cwd=ROOT)
        if result.returncode not in expected:
            raise RuntimeError(f'{script}: exit {result.returncode}')
        if checksum(dist / 'zugumi.js') != core or checksum(previous / 'zugumi.js') != RC14_CORE_SHA256:
            raise ValueError('A renderer changed during measurement; freeze and repeat this phase.')

    if args.phase in ('baseline', 'all'):
        command('scripts/check_generated_native.py', '--output', out / f'generated/baseline-{args.browser}.json',
                '--strict-environment', use_dist=previous, expected=(0, 1))
    if args.phase in ('catalogue', 'render', 'all'):
        options = ['--output', out / f'cases/current-{args.browser}.json', '--strict-environment']
        if args.browser == 'chromium':
            options += ['--artwork', out / 'cases/current-svg']
        command('scripts/check_development_print.py', *options)
        command('scripts/check_generated_native.py', '--output', out / f'generated/current-{args.browser}.json',
                '--strict-environment', expected=(0, 1))
        current = json.loads((out / f'generated/current-{args.browser}.json').read_text())
        baseline = json.loads((out / f'generated/baseline-{args.browser}.json').read_text())
        print(args.browser, 'generated corpus:', validate_generated(current, baseline, core), flush=True)
    if args.phase in ('regression', 'render', 'all'):
        commands = [
            ('scripts/proof_branch_shapes.py', 'flow', ['--before-label', 'rc14', '--after-label', 'rc15']),
            ('tests/inspect_git_tags.py', 'flow', []),
            ('tests/inspect_class_compartments.py', 'flow', []),
            ('tests/inspect_small_native_paper.py', 'flow', []),
            ('tests/inspect_native_readability.py', 'native', []),
            ('tests/inspect_long_members.py', 'native', []),
            ('tests/inspect_c4_paper.py', 'c4', []),
            ('tests/inspect_c4_relation_labels.py', 'c4', []),
            ('tests/inspect_c4_routes.py', 'c4', []),
            ('tests/inspect_c4_caption_groups.py', 'c4', []),
            ('tests/inspect_class_reflow.py', 'native', []),
            ('tests/inspect_native_orientation.py', 'orientation', []),
            ('tests/inspect_er_compact.py', 'er', []),
            ('tests/inspect_sequence_columns.py', 'sequence', []),
        ]
        for script, folder, extra in commands:
            command(script, '--previous-dist', previous, '--output', out / folder, *extra)
        command('tests/inspect_sequence_actor_geometry.py', '--output', out / 'sequence')
        command('tests/inspect_orientation_routes.py', '--output', out / 'routes')
    if args.phase in ('features', 'render', 'all'):
        for script, folder in [
            ('tests/inspect_class_words.py', 'class'),
            ('tests/inspect_er_readability.py', 'er'),
            ('tests/inspect_sequence_density.py', 'sequence'),
            ('tests/inspect_c4_clearance.py', 'c4'),
        ]:
            command(script, '--previous-dist', previous, '--output', out / folder)
    if args.phase in ('charts', 'render', 'all'):
        command('tests/inspect_chart_formats.py', '--output', out / 'charts')
        command('tests/inspect_chart_typography.py', '--output', out / f'charts/typography-{args.browser}.json')
        command('tests/inspect_treemap_visibility.py', '--output', out / f'charts/treemap-visibility-{args.browser}.json')
    if args.phase in ('themes', 'all'):
        command('tests/inspect_theme_scale.py', '--previous-dist', previous, '--output', out / 'themes')
    if args.phase in ('budget', 'all'):
        command('tests/inspect_c4_caption_budget.py', '--previous-dist', previous, '--output', out / 'c4')
        if args.browser == 'chromium':
            command('scripts/benchmark_native_readability.py', '--previous-dist', previous,
                    '--output', out / 'native/performance-chromium.json')
    print(args.browser, args.phase, 'completed for', core, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    p.add_argument('--dist', type=Path, default=ROOT / 'dist')
    p.add_argument('--previous-dist', type=Path, required=True)
    p.add_argument('--phase', choices=('baseline', 'catalogue', 'regression', 'features', 'charts', 'render', 'themes', 'budget', 'all'), default='all')
    run(p.parse_args())
