"""Compare direction-preserving state identifier fitting with the rc.19 bundle."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_native_orientation import MEASURE
from inspect_state_refinements import STATE_EXTRA
from inspect_state_typography import LABELS, split_identifiers, inspect_pair


def manuscripts():
    folder = ROOT / 'fixtures/state-identifier-fit-cases'
    rows = [{**case, 'source': (folder / (case['id'] + '.mmd')).read_text()}
            for case in json.loads((folder / 'manifest.json').read_text())['cases']]
    for group, case_id, anchors in [
        ('state-refinement-cases', 'state-compact-identifiers', ['AuthenticationService', 'TokenValidator']),
        ('state-typography-cases', 'state-identifier-rl', ['AuthenticationServiceAccountRegistration', 'AccountTokenValidation'])
    ]:
        rows.insert(0, {'id': case_id, 'source': (ROOT / 'fixtures' / group / (case_id + '.mmd')).read_text(), 'anchors': anchors})
    return rows


def inspect_readability(row, key):
    audit = row['native'].get('readability')
    assert audit and audit['complete'] and not audit['wordSplits'] and not audit['stackedLabels'], (key, 'unreadable identifier', audit)
    assert not row['splitIdentifiers'], (key, 'nonword identifier split', row['splitIdentifiers'])


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    records, fixed, floors, errors = {}, {}, {}, []
    corpus = manuscripts()
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for case in corpus:
                    for paper, fit in [('A4', 'auto'), ('A5', 'auto'), ('A5', 'fixed')]:
                        key = case['id'] + '-' + paper
                        row = page.evaluate(MEASURE, dict(source=case['source'], paper=paper, fit=fit, orientation=case.get('orientation', 'preserve')))
                        assert row['ok'], (key, phase, fit, row)
                        row.update(page.evaluate(STATE_EXTRA))
                        row.update(page.evaluate(LABELS))
                        anchors = [] if 'authored' in case['id'] else case['anchors']
                        row['splitIdentifiers'] = split_identifiers(row, anchors)
                        svg = row.pop('svg')
                        stem = '-'.join((key, fit, phase, args.browser))
                        file = args.output / 'svg' / (stem + '.svg')
                        file.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                   svgFile='svg/' + file.name, svgSHA256=sha256(svg.encode()).hexdigest())
                        collection = fixed if fit == 'fixed' else records
                        collection.setdefault(key, {})[phase] = row
                        if phase == 'after':
                            old = collection[key]['before']
                            inspect_pair(old, row, key, fixed=fit == 'fixed', orientation=case.get('orientation', 'preserve'))
                            assert old['paint'] == row['paint'], (key, 'paint or shapes')
                            if fit == 'fixed':
                                assert old['labelRows'] == row['labelRows'], (key, 'authored fixed rows')
                            elif 'unbroken' not in case['id']:
                                inspect_readability(row, key)
                            else:
                                old_splits = {(v['label'], v['at']) for v in old['splitIdentifiers']}
                                new_splits = {(v['label'], v['at']) for v in row['splitIdentifiers']}
                                assert new_splits <= old_splits, (key, 'worsened unbreakable label')
                            if args.artwork and paper == 'A5' and fit == 'auto':
                                page.locator('svg').screenshot(path=args.output / (stem + '.png'))
                if phase == 'after':
                    for case in corpus[:2]:
                        row = page.evaluate(MEASURE, dict(source=case['source'], paper='A5', orientation='preserve', minFontSizePt=10))
                        row.update(page.evaluate(STATE_EXTRA))
                        svg = row.pop('svg')
                        file = args.output / 'svg' / (case['id'] + '-A5-floor10-' + args.browser + '.svg')
                        file.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                   svgFile='svg/' + file.name, svgSHA256=sha256(svg.encode()).hexdigest())
                        assert row['minPaintPt'] >= 10 - .01, (case['id'], 'custom font floor')
                        floors[case['id']] = row
        assert not errors and not network, (errors, network)
    for case_id in ['state-compact-identifiers', 'state-identifier-rl', 'state-fit-camel-lr', 'state-fit-camel-rl', 'state-fit-acronym-lr', 'state-fit-snake-rl', 'state-fit-edge-lr', 'state-fit-description-lr', 'state-fit-implicit-rl', 'state-fit-declared-lr', 'state-fit-mixed-declarations-rl']:
        target = records[case_id + '-A5']['after']
        assert target['fits'] and not target['diagnostics'], (case_id, 'A5 fit', target['diagnostics'])
    for paper in ('A4', 'A5'):
        row = records['state-fit-authored-rl-' + paper]['after']
        labels = {label['text']: label['rows'] for label in row['labelRows']}
        assert labels['AuthenticationServiceAccountRegistration'] == ['Authentication', 'ServiceAccountRegistration'], ('authored line changed', labels)
        assert labels['AccountTokenValidation'] == ['AccountToken', 'Validation'], ('authored line changed', labels)
    for case in corpus:
        if case.get('readableLabel'):
            for paper in ('A4', 'A5'):
                row = records[case['id'] + '-' + paper]['after']
                label = next(r for r in row['labelRows'] if r['text'] == case['readableLabel'])
                assert row['fits'] and len(label['rows']) <= 2, (case['id'], paper, 'narrow Japanese label', label)
    unbroken = records['state-fit-unbroken-lr-A5']['after']
    assert any(d['code'] in ('paper.overflow', 'native-label-readability') for d in unbroken['diagnostics']), 'unbreakable constraint hidden'
    result = dict(environment=env, coreSHA256=sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(),
                  beforeSHA256=sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest(),
                  cases=records, fixed=fixed, customFloor=floors, externalRequests=network, pageErrors=errors)
    write_json(args.output / ('state-identifier-fit-' + args.browser + '.json'), result)
    print(json.dumps({'browser': args.browser, 'cases': len(records), 'fixed': len(fixed), 'fontFloors': len(floors)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--artwork', action='store_true')
    run(parser.parse_args())
