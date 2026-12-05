"""Compare ER heading-preserving paper layout with the actual MIT RC28 build."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlparse

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry

BASELINE = '679e1f4b15d93735463e7925969185b98b830296b52616674b7c1f8b7fbae683'


def manuscripts():
    source = (ROOT / 'fixtures/er-paper-fit-cases/er-fit-authored-break-lr.mmd').read_text()
    return {
        'authored-heading': source,
        'reverse-direction': source.replace('direction LR', 'direction RL'),
        'japanese-heading': source.replace('Customer<br/>Account', '利用者<br/>口座'),
        'two-headings': source.replace('SHIPMENT {', 'SHIPMENT["Shipment<br/>Record"] {'),
        'blank-row-control': source.replace('Customer<br/>Account', 'Customer<br/><br/>Account'),
        'markup-control': source.replace('Customer<br/>Account', 'Customer<br/><b>Account</b>'),
    }


def check_headings(before, after, key):
    current = {table['name']: table for table in after['tables']}
    for old in before['tables']:
        new = current[old['name']]
        if len(old['title']['lines']) > 1:
            assert old['title']['lines'] == new['title']['lines'], (key, 'authored heading rows')
        paints = lambda cell: [(char, *run[1:]) for run in cell['paint'] for char in run[0]]
        assert paints(old['title']) == paints(new['title']), (key, 'heading character paint')
        box, title = new['box'], new['title']['box']
        assert title['x'] >= box['x'] - 1 and title['y'] >= box['y'] - 1, (key, 'heading origin')
        assert title['x'] + title['width'] <= box['x'] + box['width'] + 1, (key, 'heading width')
        assert title['y'] + title['height'] <= box['y'] + box['height'] + 1, (key, 'heading height')


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == BASELINE, 'Expected the original MIT-amended RC28 bundle'
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    records, errors, controls = {}, [], {}
    enhanced = MEASURE.replace('minFontSizePt,failSecondary=false', 'minFontSizePt,appearance,theme,failSecondary=false').replace('paperFit:fit,minFontSizePt,paper:', 'paperFit:fit,minFontSizePt,appearance,theme,paper:')
    cases = manuscripts()
    conditions = [(name, paper, fit, {}) for name in cases for paper in ('A4', 'A5') for fit in ('auto', 'fixed')]
    conditions.extend(('authored-heading', 'A5', 'auto', extra) for extra in [
        {'appearance': {'paddingPt': 12}},
        {'minFontSizePt': 10},
        {'theme': {'schemaVersion': 1, 'id': 'authored-title-ink', 'version': '1', 'colors': {'ink': '#243746', 'rule': '#334455'}}},
    ])
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for index, (name, paper, fit, extra) in enumerate(conditions):
                    key = f'{name}-{paper}-{fit}-{index}'
                    row = page.evaluate(enhanced, dict(source=cases[name], paper=paper, fit=fit, **extra))
                    if not row['ok']:
                        assert name.endswith('-control') and row['sourcePreserved'], (key, phase, row)
                        if phase == 'after':
                            before = records[key]['before']
                            assert not before['ok'] and row['diagnostics'] == before['diagnostics'], (key, 'protected upstream rejection changed')
                        records.setdefault(key, {})[phase] = row
                        continue
                    if phase == 'after':
                        assert records[key]['before']['ok'], (key, 'protected upstream rejection changed')
                    row.update(page.evaluate(TABLES))
                    svg = row.pop('svg')
                    path = args.output / 'svg' / f'{key}-{phase}.svg'
                    path.write_text(svg)
                    row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest(), sourceSHA256=sha256(cases[name].encode()).hexdigest())
                    records.setdefault(key, {})[phase] = row
                    if phase == 'after':
                        before = records[key]['before']
                        inspect_pair(before, row, key, fixed=fit == 'fixed')
                        check_headings(before, row, key)
                        if name.endswith('-control') or 'appearance' in extra:
                            assert all(same_geometry(before[field], row[field]) for field in ('tables', 'captions', 'routes', 'dimensions', 'fits')), (key, 'protected control changed')
                        if extra.get('minFontSizePt'):
                            assert actual_floor(row) >= extra['minFontSizePt'] - .01, (key, 'explicit font floor')
                        if name == 'authored-heading' and fit == 'auto' and not extra:
                            assert not before['fits'] and row['fits'] and not row['diagnostics'], (key, 'paper-fit improvement')
                            assert row['dimensions']['widthPt'] < before['dimensions']['widthPt'], (key, 'width')
                    if name in ('authored-heading', 'japanese-heading') and fit == 'auto' and not extra:
                        page.locator('svg').screenshot(path=str(args.output / f'{name}-{paper}-{phase}.png'))
                if phase == 'after':
                    probe = args.output / 'er-title-probe.js'
                    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_paper_fit.ts'), '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
                    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
                    local.write_bytes(probe.read_bytes())
                    page.add_script_tag(url=local.as_uri())
                    original = next(value['before'] for key, value in records.items() if key.startswith('authored-heading-A5-fixed'))
                    svg = (args.output / original['svgFile']).read_text()
                    for name, text in [('missing-source', None), ('mismatched-source', cases['authored-heading'].replace('Customer<br/>Account', 'Other<br/>Account')), ('source-limit', cases['authored-heading'] + '\n%%' + 'x' * 8193)]:
                        page.evaluate('(value)=>{document.body.innerHTML=value}', svg)
                        result = page.evaluate('({source})=>{const svg=document.querySelector("svg"),before=new XMLSerializer().serializeToString(svg);const accepted=ZugumiErReflowProbe(svg,Zugumi.paperPreset("A5"),source??undefined);return {accepted,unchanged:before===new XMLSerializer().serializeToString(svg)}}', {'source': text})
                        assert result == {'accepted': False, 'unchanged': True}, (name, result)
                        controls[name] = result
                    page.evaluate('(value)=>{document.body.innerHTML=value}', svg)
                    rollback = page.evaluate('''({source})=>{const svg=document.querySelector('svg'),before=new XMLSerializer().serializeToString(svg),original=SVGGraphicsElement.prototype.getBBox;let calls=0;SVGGraphicsElement.prototype.getBBox=function(...args){if(this===svg&&this.querySelector('[data-zg-er-reflow]')){calls++;throw Error('Injected final ER measurement failure')}return original.apply(this,args)};let accepted;try{accepted=ZugumiErReflowProbe(svg,Zugumi.paperPreset('A5'),source)}finally{SVGGraphicsElement.prototype.getBBox=original}return {accepted,calls,restored:before===new XMLSerializer().serializeToString(svg)}}''', {'source': cases['authored-heading']})
                    assert not rollback['accepted'] and rollback['calls'] > 0 and rollback['restored'], rollback
                    controls['late-measurement-rollback'] = rollback
        assert not errors and not network, (errors, network)
    assert core == sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(), 'Build changed during verification'
    result = dict(kind='er-authored-heading-comparison', version=json.loads((ROOT / 'package.json').read_text())['version'], coreSHA256=core, baselineCoreSHA256=BASELINE, browser=environment, passed=True, conditions=len(records), retainedUpstreamRejections=[key for key,value in records.items() if not value['after']['ok']], cases=records, controls=controls, pageErrors=errors, externalRequests=network, generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest())
    write_json(args.output / f'er-authored-titles-{args.browser}.json', result)
    print(json.dumps({'browser': args.browser, 'conditions': len(records), 'controls': len(controls), 'passed': True}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
