"""Check opposing self-loop banks without changing ordinary routes or authored meaning."""

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path

from inspect_routing_readability import (
    ROOT, browser_session, check_row, clean_consumer, digest, measure, vector_side,
    write_json,
)

FOLDER = ROOT / 'fixtures/self-loop-cases'


def documents():
    rows = [{**row, 'path': f'fixtures/self-loop-cases/{row["id"]}.mmd'}
            for row in json.loads((FOLDER / 'manifest.json').read_text())['cases']]
    prior = json.loads((ROOT / 'fixtures/routing-readability-cases/manifest.json').read_text())['cases']
    original = next(row for row in prior if row['id'] == 'route-self-loops')
    rows.append({**original, 'path': 'fixtures/routing-readability-cases/route-self-loops.mmd',
                 'selfLoops': {'nodes': ['review'], 'maxPairs': 0}})
    return rows


def loop_metrics(layout):
    sides = Counter()
    loops = []
    for edge in layout['edges']:
        if edge['start'] != edge['end']:
            continue
        side = vector_side(*edge['points'][:2])
        sides[(edge['start'], side)] += 1
        loops.append({'id': edge['id'], 'node': edge['start'], 'side': side,
                      'bends': len(edge['points']) - 2,
                      'departureLengthPx': math.hypot(edge['points'][1]['x'] - edge['points'][0]['x'],
                                                      edge['points'][1]['y'] - edge['points'][0]['y']),
                      'label': ''.join(edge.get('label', {}).get('lines', []))})
    return {'pairs': sum(n * (n - 1) // 2 for n in sides.values()), 'loops': loops}


def inspect(row, spec, *, automatic, require_spread):
    failures = check_row(row, spec, expect_improvement=automatic and require_spread)
    if not row['ok']:
        return failures
    layout = row['layout']
    signature = [[e['start'], e['end'], e['arrowStart'], e['arrowEnd'],
                  ''.join(e.get('label', {}).get('lines', []))] for e in layout['edges']]
    if signature != spec['edges']:
        failures.append('authored edge relation or condition changed')
    loops = loop_metrics(layout)
    if automatic and require_spread and loops['pairs'] > spec['selfLoops']['maxPairs']:
        failures.append('self-loops still crowd the same departure face')
    difference = spec['selfLoops'].get('maxLeadDifferencePx')
    if automatic and require_spread and difference is not None:
        for node in spec['selfLoops']['nodes']:
            lengths = [loop['departureLengthPx'] for loop in loops['loops'] if loop['node'] == node]
            if max(lengths) - min(lengths) > difference + .001:
                failures.append('near self-loop retained an avoidable long departure')
    return failures


def compare(before, after, *, automatic):
    if not before['ok'] or not after['ok']:
        return []
    failures = []
    old = {e['id']: e for e in before['metrics']['edgeMetrics']}
    for edge in after['metrics']['edgeMetrics']:
        if edge['bends'] > old[edge['id']]['bends']:
            failures.append('edge acquired an extra bend: ' + edge['id'])
    if after['crossings'] > before['crossings']:
        failures.append('unrelated line crossings increased')
    if before['fits'] and not after['fits']:
        failures.append('previously fitting source no longer fits')
    if after['svgAudit']['minTextPt'] + .01 < before['svgAudit']['minTextPt']:
        failures.append('physical text shrank')
    for key in ('text', 'nodePaint'):
        if after['svgAudit'][key] != before['svgAudit'][key]:
            failures.append('drawn ' + key + ' changed')
    if after['diagnostics'] != before['diagnostics']:
        failures.append('diagnostics changed')
    groups = lambda row: [(g['id'], g.get('parent'), g['label']['lines'])
                          for g in row['layout']['groups']]
    if groups(after) != groups(before):
        failures.append('group identity, parent or heading changed')
    if not automatic and after['layout'] != before['layout']:
        failures.append('fixed composition changed')
    return failures


def negative_controls(cases, specs):
    original = cases['loop-two-tb-A5-auto']['after']
    spec = specs['loop-two-tb']
    controls = {}
    crowded = deepcopy(original)
    loops = [e for e in crowded['layout']['edges'] if e['start'] == e['end']]
    delta = {axis: loops[0]['points'][1][axis] - loops[0]['points'][0][axis]
             for axis in ('x', 'y')}
    loops[1]['points'][1] = {axis: loops[1]['points'][0][axis] + delta[axis]
                            for axis in ('x', 'y')}
    errors = inspect(crowded, spec, automatic=True, require_spread=True)
    controls['sameFace'] = {'detected': any('crowd' in e for e in errors), 'findings': errors}
    lost = deepcopy(original)
    next(e for e in lost['layout']['edges'] if e['start'] == e['end'])['label']['lines'] = []
    errors = inspect(lost, spec, automatic=True, require_spread=True)
    controls['missingCondition'] = {'detected': any('condition changed' in e for e in errors), 'findings': errors}
    bent = deepcopy(original)
    edge = next(e for e in bent['metrics']['edgeMetrics'] if e['start'] != e['end'])
    edge['bends'] += 2
    errors = compare(original, bent, automatic=True)
    controls['ordinaryBend'] = {'detected': any('extra bend' in e for e in errors), 'findings': errors}
    marker = deepcopy(original)
    marker['svgAudit']['edges'][0]['endMarkerType'] = 'arrow_cross'
    errors = inspect(marker, spec, automatic=True, require_spread=True)
    controls['wrongMarker'] = {'detected': any('marker meaning' in e for e in errors), 'findings': errors}
    return controls


def run(args):
    specs = [s for s in documents() if not args.only or s['id'] in args.only]
    if args.only and {s['id'] for s in specs} != set(args.only):
        raise ValueError('Unknown self-loop manuscript')
    paths = {'before': args.previous_dist, 'after': args.dist}
    hashes = {phase: digest(path / 'zugumi.js') for phase, path in paths.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    cases, errors, failures = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase, dist in paths.items():
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for spec in specs:
                    for paper in ('A4', 'A5'):
                        for mode in ('auto', 'fixed'):
                            key = f'{spec["id"]}-{paper}-{mode}'
                            row, svg = measure(page, spec, paper, {'paperFit': mode, 'paperFold': 'off'})
                            record = cases.setdefault(key, {'spec': spec, 'paper': paper, 'paperFit': mode})
                            record[phase] = row
                            if row['ok']:
                                row['selfLoops'] = loop_metrics(row['layout'])
                            row['findings'] = inspect(row, spec, automatic=mode == 'auto', require_spread=phase == 'after')
                            if phase == 'after':
                                failures.extend(key + ': ' + issue for issue in row['findings'])
                            if svg and args.artwork and mode == 'auto':
                                name = f'{key}-{phase}-{args.browser}'
                                (args.output / (name + '.svg')).write_text(svg)
                                page.locator('svg').screenshot(path=str(args.output / (name + '.png')))
                                row['svgFile'], row['pngFile'] = name + '.svg', name + '.png'
                            print(args.browser, phase, key, row.get('selfLoops', {}).get('pairs'), flush=True)
        for key, record in cases.items():
            record['comparisonFindings'] = compare(record['before'], record['after'], automatic=record['paperFit'] == 'auto')
            failures.extend(key + ': ' + issue for issue in record['comparisonFindings'])
        controls = negative_controls(cases, {s['id']: s for s in specs}) if not args.only else {}
        if controls and not all(c['detected'] for c in controls.values()):
            failures.append('self-loop negative control missed')
        for phase, dist in paths.items():
            assert hashes[phase] == digest(dist / 'zugumi.js'), 'bundle changed during capture'
        record = {'browser': env, 'strictEnvironment': True, 'coreSHA256': hashes['after'],
                  'beforeSHA256': hashes['before'], 'sourceSHA256': {s['id']: digest(ROOT / s['path']) for s in specs},
                  'cases': cases, 'negativeControls': controls, 'externalRequests': network,
                  'pageErrors': errors, 'failures': failures}
        write_json(args.output / f'self-loop-banks-{args.browser}.json', record)
    print('conditions', len(cases), 'failures', failures, flush=True)
    assert not errors and not network, (errors, network)
    assert not failures, failures
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc17/self-loops')
    parser.add_argument('--artwork', action='store_true')
    parser.add_argument('--only', action='append', default=[])
    run(parser.parse_args())
