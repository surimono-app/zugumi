"""Capture RC17 regression records against the immutable RC16 renderer.

Each phase reuses the established source and SVG inspectors and writes fresh
records under the requested output directory. Fixed and automatic folds are
measured separately in both builds. Branch-shape results also record each
edge's endpoints and polyline, so an aggregate bend count cannot hide a local
regression.

The budget phase measures latency and timer gaps and must run after all other
browser jobs have stopped. Reader, PDF, self-loop, Japanese-wrap and packaged
runtime receipts are produced by their dedicated delivery drivers.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from browser_env import ROOT, write_json
from measure_rc16_regressions import capture_auto_folds, capture_folds
from verify_rc17 import RC16_CORE_SHA256

PHASES = ('catalogue', 'routing', 'branch-shapes', 'folds', 'native', 'budget')


def capture_branch_shapes(browser, output, dist, previous):
    """Annotate the shared branch producer with exact RC16/RC17 edge routes."""
    import proof_branch_shapes

    sources = {
        sha256(proof_branch_shapes.manuscript(shape, direction, depth).encode()).hexdigest():
        f'{shape}-{direction}-{depth}'
        for shape in proof_branch_shapes.SHAPES
        for direction in ('TB', 'BT', 'LR', 'RL')
        for depth in (0, 2)
    }
    if len(sources) != len(proof_branch_shapes.SHAPES) * 8:
        raise ValueError('Branch manuscripts do not have unique source bytes.')
    original_render = proof_branch_shapes.render
    annotations, versions = {}, {}

    def annotated_render(page, source, **options):
        result = original_render(page, source, **options)
        if page not in versions:
            versions[page] = page.evaluate('Zugumi.version')
        version = versions[page]
        if version not in ('0.1.0-rc.16', '0.1.0-rc.17'):
            raise ValueError('Expected the RC16 or RC17 branch renderer.')
        phase = 'rc16' if version == '0.1.0-rc.16' else 'rc17'
        checksum = sha256(source.encode()).hexdigest()
        key = sources[checksum] + '-' + options['paper']
        if phase in annotations.get(key, {}):
            raise ValueError('Duplicate branch-shape condition: ' + key)
        annotations.setdefault(key, {})[phase] = {
            'sourceSHA256': checksum,
            'ok': result['ok'],
            'sourcePreserved': result['source'] == source,
            'edgesGeometry': [
                {name: edge[name] for name in ('id', 'start', 'end', 'points')}
                for edge in result['layout']['edges']
            ],
        }
        return result

    proof_branch_shapes.render = annotated_render
    try:
        proof_branch_shapes.collect(argparse.Namespace(
            browser=browser, output=output, dist=dist, previous_dist=previous,
            before_label='rc16', after_label='rc17',
        ))
    finally:
        proof_branch_shapes.render = original_render
    target = output / f'branch-shapes-{browser}.json'
    record = json.loads(target.read_text())
    if set(record['cases']) != set(annotations):
        raise ValueError('Branch geometry annotations are incomplete.')
    for key, pair in record['cases'].items():
        if set(annotations[key]) != {'rc16', 'rc17'}:
            raise ValueError('Missing branch-shape reference or current result: ' + key)
        for phase in ('rc16', 'rc17'):
            pair[phase].update(annotations[key][phase])
    write_json(target, record)


def run(args):
    dist = args.dist.resolve()
    previous = args.previous_dist.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    checksum = lambda path: sha256(path.read_bytes()).hexdigest()
    core = checksum(dist / 'zugumi.js')

    def frozen():
        if checksum(previous / 'zugumi.js') != RC16_CORE_SHA256:
            raise ValueError('Expected the immutable verified RC16 reference build.')
        if checksum(dist / 'zugumi.js') != core:
            raise ValueError('The current renderer changed; freeze it and repeat this phase.')

    def command(script, *options, dist_option='--dist'):
        frozen()
        print(args.browser, phase, script, flush=True)
        result = subprocess.run([
            sys.executable, str(ROOT / script), '--browser', args.browser,
            dist_option, str(dist), *map(str, options),
        ], cwd=ROOT)
        frozen()
        if result.returncode:
            raise RuntimeError(f'{script}: exit {result.returncode}')

    frozen()
    for phase in PHASES if args.phase == 'all' else (args.phase,):
        print(args.browser, phase, 'starting for', core, flush=True)
        if phase == 'catalogue':
            options = ['--output', output / f'cases/current-{args.browser}.json',
                       '--strict-environment']
            if args.browser == 'chromium':
                options += ['--artwork', output / 'cases/current-svg']
            command('scripts/check_development_print.py', *options)
        elif phase == 'routing':
            options = ['--previous-dist', previous, '--output', output / 'routing']
            if args.browser == 'chromium':
                options.append('--artwork')
            command('tests/inspect_routing_readability.py', *options)
            command('evidence/rc16/local-directions/run.py', '--before', previous,
                    '--output', output / 'local-directions', dist_option='--after')
        elif phase == 'branch-shapes':
            capture_branch_shapes(args.browser, output / 'flow', dist, previous)
        elif phase == 'folds':
            for renderer, label in ((previous, '-before'), (dist, '')):
                capture_folds(args.browser, output / f'flow/folds{label}-{args.browser}.json', renderer)
                frozen()
                capture_auto_folds(args.browser, output / f'flow/folds-auto{label}-{args.browser}.json', renderer)
                frozen()
        elif phase == 'native':
            # The orientation producer also tests the current comparison and
            # engineering hosts. Those pages load ROOT/dist rather than an
            # arbitrary consumer copy, so require identical current bytes.
            if checksum(ROOT / 'dist/zugumi.js') != core:
                raise ValueError('Native orientation UI requires the same core in ROOT/dist.')
            for script in ('inspect_git_tags.py', 'inspect_class_compartments.py',
                           'inspect_small_native_paper.py'):
                command('tests/' + script, '--previous-dist', previous, '--output', output / 'flow')
            command('tests/inspect_sequence_density.py', '--previous-dist', previous,
                    '--output', output / 'native')
            options = ['--previous-dist', previous, '--output', output / 'native']
            if args.browser == 'chromium':
                options.append('--artwork')
            command('tests/inspect_native_refinements.py', *options)
            command('tests/inspect_native_orientation.py', '--previous-dist', previous,
                    '--output', output / 'orientation')
        elif phase == 'budget':
            command('scripts/benchmark_routing_readability.py', '--previous-dist', previous,
                    '--output', output / f'flow/performance-{args.browser}.json')
            command('scripts/benchmark_routing_readability.py', '--previous-dist', previous,
                    '--stress', '--output', output / f'flow/stress-{args.browser}.json')
            command('scripts/benchmark_dense_returns.py', '--previous-dist', previous,
                    '--output', output / f'flow/dense-performance-{args.browser}.json')
        frozen()
        print(args.browser, phase, 'completed for', core, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc17')
    parser.add_argument('--phase', choices=(*PHASES, 'all'), default='all')
    run(parser.parse_args())
