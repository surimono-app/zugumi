"""Recover default-margin sequence page height without changing text or events."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from inspect_sequence_inline_activation import PROVIDER, SVG_EVENTS, compare, verify_events
from inspect_sequence_participant_wrap import capture


BASELINE_CORE = '5833fc01519af2683ec8b809f08c17dea2cef0fa0fa60a4dbb08af6b6ab43bcd'
RECOVERY_TARGETS = (
    'inline-branches', 'explicit-branches', 'authored-condition-rows',
    'inline-branches-theme-benigara', 'inline-branches-theme-shiokaze',
    'inline-branches-scale-075', 'inline-branches-scale-125',
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_recoveries(records, proofs):
    failures = []
    for name in RECOVERY_TARGETS:
        target = records[name + '-A5-auto']
        if target['before']['fits'] or not target['after']['fits'] or target['after']['diagnostics']:
            failures.append([name, 'A5 default 15 mm layout did not recover the RC35 overflow cleanly'])
        if target['after']['captionContactCount'] or target['after']['savedAudit']['wordSplits']:
            failures.append([name, 'Recovered A5 drawing retained touching or fractured captions'])
    if (proofs['before']['ok'] or not proofs['after']['ok'] or not proofs['after']['fits']
            or proofs['after']['diagnostics']
            or proofs['after']['source'] != records['inline-branches-A5-auto']['source']):
        failures.append(['A5 strict proof did not recover the original default-margin source cleanly'])
    return failures


def check_role_preservation(pair, key):
    before, after = pair['before'], pair['after']
    def roles(row):
        result = {}
        for text in row['textSizes']:
            role = text['class']
            result[role] = min(result.get(role, float('inf')), text['sizePt'])
        return result
    old_roles, new_roles = roles(before), roles(after)
    assert all(role in new_roles and size <= new_roles[role] + .01
               for role, size in old_roles.items()), (key, 'smaller role-specific physical type')
    appearance = lambda row: {(text['class'], tuple(text['appearance'])) for text in row['textSizes']}
    assert appearance(before) == appearance(after), (key, 'role-specific style changed')
    contacts = lambda row: {tuple(contact) for contact in row['messageInkContacts']}
    assert contacts(after) <= contacts(before), (key, 'new message ink contact')
    caption_contacts = lambda row: {(c['condition'], c['kind'], c['index']) for c in row['allCaptionContacts']}
    assert caption_contacts(after) <= caption_contacts(before), (key, 'new condition ink contact')
    for phase, row in (('before', before), ('after', after)):
        assert row['savedAudit'] == row['native']['readability'], (key, phase, 'saved SVG audit changed')


def manuscripts():
    rows = []
    for name in ('inline-branches', 'explicit-branches', 'authored-condition-rows', 'japanese-branches'):
        path = ROOT / 'fixtures/rc36-sequence-height-cases' / (name + '.mmd')
        rows.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix()))
    base = rows[0]
    for name in ('benigara', 'shiokaze'):
        theme = json.loads((ROOT / 'fixtures/themes/shiokaze.json').read_text()) if name == 'shiokaze' else name
        rows.append({**base, 'id': 'inline-branches-theme-' + name, 'theme': theme,
                     'conditions': [('A5', 'auto', None), ('A5', 'fixed', None), ('A5', 'auto', 8)]})
    for scale in (.75, 1.25):
        rows.append({**base, 'id': 'inline-branches-scale-' + str(scale).replace('.', ''), 'scale': scale,
                     'conditions': [('A5', 'auto', None), ('A5', 'fixed', None), ('A5', 'auto', 8)]})
    return rows


def run(args):
    if args.output.exists():
        raise ValueError('Use a fresh output directory for each sequence height run')
    if digest(args.previous_dist / 'zugumi.js') != BASELINE_CORE:
        raise ValueError('The sequence height baseline must be the exact final RC35 core')
    hashes = {name: digest(path) for name, path in (
        ('coreSHA256', args.dist / 'zugumi.js'),
        ('beforeSHA256', args.previous_dist / 'zugumi.js'),
        ('producerSHA256', Path(__file__)),
    )}
    args.output.mkdir(parents=True)
    (args.output / 'svg').mkdir()
    records, proofs, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix='zugumi-sequence-page-height-') as temporary:
        temporary = Path(temporary)
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'),
                        '--target', 'browser', '--outfile', str(temporary / 'audit.js')],
                       check=True, capture_output=True)
        (temporary / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (context, environment, network):
            saved = context.new_page()
            saved.goto((temporary / 'host.html').as_uri())
            saved.on('pageerror', lambda error: errors.append(str(error)))
            for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for case in manuscripts():
                        conditions = case.get('conditions', [(paper, fit, padding) for paper in ('A4', 'A5')
                            for fit, padding in (('auto', None), ('fixed', None), ('auto', 8))])
                        for paper, fit, padding in conditions:
                            suffix = 'padding' if padding is not None else fit
                            key = f'{case["id"]}-{paper}-{suffix}'
                            changes = dict(minFontSizePt=8)
                            if padding is not None:
                                changes['appearance'] = dict(paddingPt=padding)
                            theme, scale = case.get('theme', 'sumikei'), case.get('scale', 1)
                            row, _ = capture(page, saved, case['source'], paper, fit, theme, scale,
                                changes, args.output / 'svg' / f'{key}-{phase}.svg', args.output)
                            row['providerEvents'] = page.evaluate(PROVIDER, case['source'])
                            row['svgEvents'] = page.evaluate(SVG_EVENTS)
                            verify_events(row['providerEvents'], row['svgEvents'], key)
                            if suffix == 'auto':
                                png = args.output / f'{key}-{phase}.png'
                                page.locator('svg').screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=digest(png))
                            pair = records.setdefault(key, dict(source=case['source'], sourceFile=case['sourceFile'],
                                sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                request=dict(paper=paper, marginMm=15, paperFit=fit, theme=theme,
                                             plannedScale=scale, minFontSizePt=8, appearance=changes.get('appearance'))))
                            pair[phase] = row
                            if phase == 'after':
                                try:
                                    compare(pair, key, args.output)
                                    check_role_preservation(pair, key)
                                except (AssertionError, ValueError) as error:
                                    failures.append([key, str(error)])
                    result = render(page, manuscripts()[0]['source'], paper='A5', paperFit='auto',
                                    minFontSizePt=8, mode='proof')
                    proofs[phase] = {key: result.get(key) for key in ('ok', 'fits', 'source', 'diagnostics', 'placement')}
                    if result.get('ok'):
                        target = args.output / 'svg' / f'inline-branches-A5-proof-{phase}.svg'
                        target.write_text(result['svg'])
                        proofs[phase].update(svgFile=target.relative_to(args.output).as_posix(), svgSHA256=digest(target))
            saved.close()
            failures.extend(check_recoveries(records, proofs))
            inline = records['inline-branches-A5-auto']['after']
            explicit = records['explicit-branches-A5-auto']['after']
            for field in ('text', 'actors', 'fragments', 'activations', 'actorNames', 'frameMembers', 'blankRows'):
                if inline[field] != explicit[field]:
                    failures.append(['Equivalent inline and explicit activation forms changed meaning', field])
            if errors or network:
                failures.append(['browser environment', errors, network])
            for name, path in (('coreSHA256', args.dist / 'zugumi.js'),
                               ('beforeSHA256', args.previous_dist / 'zugumi.js'),
                               ('producerSHA256', Path(__file__))):
                if digest(path) != hashes[name]:
                    failures.append(['The verified input changed during the browser run', name])
            receipt = dict(kind='sequence-page-height', passed=not failures, environment=environment,
                           **hashes, cases=records, strictProofs=proofs,
                           externalRequests=network, pageErrors=errors, failures=failures)
            write_json(args.output / f'sequence-page-height-{args.browser}.json', receipt)
    print(args.browser, len(records), 'page-height conditions;', len(failures), 'failures', flush=True)
    if failures:
        raise AssertionError(json.dumps(failures, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
