"""Run the RC14 catalogue and inherited rendering regressions against one frozen build.

New feature matrices are run by their dedicated drivers. `verify_rc14.py`
reconciles all final records, including those matrices, PDF, UI and runtime.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from browser_env import ROOT
from verify_rc14 import RC13_CORE_SHA256, validate_generated


def run(args):
    dist = args.dist.resolve()
    previous = args.previous_dist.resolve()
    out = ROOT / 'evidence/rc14'
    checksum = lambda path: sha256(path.read_bytes()).hexdigest()
    core = checksum(dist / 'zugumi.js')
    if checksum(previous / 'zugumi.js') != RC13_CORE_SHA256:
        raise ValueError('Expected the verified RC13 reference build.')

    def command(script, *options, expected=(0,)):
        print(args.browser, args.phase, script, flush=True)
        result = subprocess.run([sys.executable, str(ROOT / script), '--browser', args.browser,
                                 '--dist', str(dist), *map(str, options)], cwd=ROOT)
        if result.returncode not in expected:
            raise RuntimeError(f'{script}: exit {result.returncode}')
        if checksum(dist / 'zugumi.js') != core:
            raise ValueError('The renderer changed during measurement; freeze and repeat the phase.')

    if args.phase in ('catalogue', 'render', 'all'):
        options = ['--output', out / f'cases/current-{args.browser}.json', '--strict-environment']
        if args.browser == 'chromium': options.extend(['--artwork', out / 'cases/current-svg'])
        command('scripts/check_development_print.py', *options)
        command('scripts/check_generated_native.py', '--output', out / f'generated/current-{args.browser}.json',
                '--strict-environment', expected=(0,1))
        # A generated paper limit is retained as a failure. Only the previously
        # observed limits, with readable/complete view output, pass this gate.
        current = json.loads((out / f'generated/current-{args.browser}.json').read_text())
        baseline = json.loads((out / f'generated/baseline-{args.browser}.json').read_text())
        summary = validate_generated(current, baseline, core)
        print(args.browser, 'generated corpus:', summary, flush=True)
    if args.phase in ('regression', 'render', 'all'):
        commands = [
            ('scripts/proof_branch_shapes.py', 'flow', ['--before-label', 'rc13', '--after-label', 'rc14']),
            ('tests/inspect_git_tags.py', 'flow', []),
            ('tests/inspect_class_compartments.py', 'flow', []),
            ('tests/inspect_small_native_paper.py', 'flow', []),
            ('tests/inspect_native_readability.py', 'native', []),
            ('tests/inspect_long_members.py', 'native', []),
            ('tests/inspect_c4_paper.py', 'c4', []),
            ('tests/inspect_c4_relation_labels.py', 'c4', []),
            ('tests/inspect_c4_routes.py', 'c4', []),
            ('tests/inspect_c4_caption_groups.py', 'c4', []),
        ]
        for script, folder, extra in commands:
            command(script, '--previous-dist', previous, '--output', out / folder, *extra)
    if args.phase in ('budget', 'all'):
        command('tests/inspect_c4_caption_budget.py', '--previous-dist', previous, '--output', out / 'c4')
        if args.browser == 'chromium':
            command('scripts/benchmark_native_readability.py', '--previous-dist', previous,
                    '--output', out / 'native/performance-chromium.json')
    print(args.browser, args.phase, 'completed for', core, flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser', choices=('chromium','webkit'), default='chromium')
    p.add_argument('--dist', type=Path, default=ROOT/'dist')
    p.add_argument('--previous-dist', type=Path, required=True)
    p.add_argument('--phase', choices=('catalogue','regression','render','budget','all'), default='all')
    run(p.parse_args())
