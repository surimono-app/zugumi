"""Compare vertical ER identifier clearance with the immutable RC37 renderer.

The positive cases must gain vertical cell clearance without splitting the
identifier or reducing horizontal space. The long LR chain remains an explicit geometric-limit control.
Every before/after SVG is reopened and measured independently after saving.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import subprocess
from urllib.parse import unquote, urlparse

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE, PADDING
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import (BRANCH_ROUTES, RECORD_GUTTERS, TEXT_FLOORS,
    legacy_comment_branch_condition, inspect_legacy_comment_branch, measure_comment_branch, reopen_comment_branch)

ROWS = r'''() => [...document.querySelectorAll('g.node')].map(node=>({name:node.querySelector('g.label.name text')?.textContent,rows:[...node.querySelectorAll('text')].map(text=>({text:text.textContent,rows:[...text.querySelectorAll(':scope > tspan.row')].map(row=>row.textContent)}))}))'''

BASELINE_CORE = '4b01cb99d6e0738f47608b875c6dd0ae2e92baf181a8d5e96d5b515d8155e017'
BASELINE_VERSION = '0.1.0-rc.37'
MIN_CLEARANCE_PT = 1.5
UNBROKEN = 'paymentattemptidentifier'

NAME_BOUNDS = r'''() => [...document.querySelectorAll('g.label.attribute-name text')].map(t => {
 const m=t.getScreenCTM(),scale=Math.hypot(m.a,m.b),fontPt=parseFloat(getComputedStyle(t).fontSize)*scale*.75,widthPt=t.getBBox().width*scale*.75;
 return {text:t.textContent,lines:[...t.querySelectorAll(':scope > tspan.row')].map(row=>row.textContent),fontPt,widthPt,minimumWidthAt8Pt:widthPt*8/fontPt};
})'''


def manuscripts():
    specs = {
        'unbroken-auto': ('fixtures/rc31-er-cases/unbroken-name-control.mmd', 'auto', [UNBROKEN]),
        'unbroken-lr': ('fixtures/rc36-er-cases/unbroken-lr.mmd', 'preserve', [UNBROKEN]),
        'unbroken-tb': ('fixtures/rc36-er-cases/unbroken-tb.mmd', 'preserve', [UNBROKEN]),
        'unbroken-reference-tb': ('fixtures/rc36-er-cases/unbroken-reference-tb.mmd', 'preserve', ['reference']),
        'unbroken-limit': ('fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd', 'preserve', ['x' * 110, 'y' * 100]),
    }
    return {name: dict(source=(ROOT / path).read_text(), sourceFile=path, orientation=orientation,
                       unbrokenNames=names) for name, (path, orientation, names) in specs.items()}


def conditions(sources, target_only=False):
    rows = [dict(name=name, paper=paper, fit='auto', extra={})
            for name in sources for paper in ('A4', 'A5')]
    if not target_only:
        rows += [dict(name=name, paper=paper, fit='fixed', extra={})
                 for name in sources for paper in ('A4', 'A5')]
        rows += [dict(name='unbroken-auto', paper='A5', fit='auto', extra=extra) for extra in [
            {'appearance': {'paddingPt': 12}},
            {'theme': {'schemaVersion': 1, 'id': 'unbroken-er-padding', 'version': '1',
                       'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}},
            {'minFontSizePt': 10},
            {'plannedScale': .8},
        ]]
    return rows


def inspect_visibility(before, after):
    old, current = before['visibility'], after['visibility']
    assert current['idsUnique'] and current['labelsMapped'], 'relationship caption identity changed'
    assert not current['unknown'], 'unknown marker geometry'
    for metric in ('markerInkTextContacts', 'opaqueOccludedInkSamples'):
        assert current[metric] <= old[metric], 'new ' + metric
    assert len(current['captionConflicts']) <= len(old['captionConflicts']), 'new caption interference'
    assert len(current['markers']) == len(old['markers']), 'marker count changed'
    for a, b in zip(old['markers'], current['markers']):
        for field in ('edgeId', 'side', 'markerClass', 'definition', 'units', 'refX', 'refY'):
            assert same_geometry(a[field], b[field]), 'marker identity changed: ' + field
        assert same_geometry([part['paint'] for part in a['parts']],
                             [part['paint'] for part in b['parts']]), 'marker paint changed'


def inspect_names(row, names):
    for name in names:
        matches = [item for item in row['identifierBounds'] if item['text'] == name]
        assert len(matches) == 1, 'unbroken identifier missing or duplicated: ' + name
        assert matches[0]['lines'] == [name], 'unbroken identifier was split: ' + name


def inspect_comparison(before, after, condition, key, spec):
    fixed, extra, name = condition['fit'] == 'fixed', condition['extra'], condition['name']
    if after.get('commentBranchTableCount'):
        inspect_legacy_comment_branch(before, after, condition, spec)
        return
    inspect_pair(before, after, key, fixed=fixed)
    inspect_visibility(before, after)
    inspect_names(after, spec['unbrokenNames'])
    assert before['sourceSHA256'] == after['sourceSHA256'], 'source identity changed'
    assert before['native']['sourceDirection'] == after['native']['sourceDirection'], 'authored direction changed'
    assert before['native']['selectedDirection'] == after['native']['selectedDirection'], 'selected direction changed'
    assert after['native']['smallestTextPt'] >= before['native']['smallestTextPt'] - .01, 'reported type became smaller'
    assert actual_floor(after) >= actual_floor(before) - .01, 'measured type became smaller'
    protected = fixed or name == 'unbroken-limit' or 'appearance' in extra or 'theme' in extra
    expected_improvement = not protected and not extra and condition['paper'] == 'A5' and name in ('unbroken-auto', 'unbroken-lr', 'unbroken-tb')
    full_repair = after['paddedTableCount'] == len(after['tables']) and bool(after['tables'])
    if protected or not (after['verticallyPaddedTableCount'] or full_repair):
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits'):
            assert same_geometry(before[field], after[field]), 'retained geometry changed: ' + field
        assert before['diagnostics'] == after['diagnostics'], 'retained diagnostics changed'
    if expected_improvement:
        assert after['verticallyPaddedTableCount'] == len(after['tables']) or full_repair, 'complete cell clearance repair was not applied'
        assert after['padding']['complete'], 'incomplete physical cell measurement'
        assert before['minVerticalClearancePt'] < MIN_CLEARANCE_PT - .02, 'baseline does not reproduce the vertical-clearance defect'
    if after['verticallyPaddedTableCount']:
        assert after['minVerticalClearancePt'] >= MIN_CLEARANCE_PT - .02, 'insufficient vertical cell clearance'
        assert after['minHorizontalClearancePt'] >= before['minHorizontalClearancePt'] - .02, 'horizontal cell clearance became smaller'
        assert abs(after['widthPt'] - before['widthPt']) < .02, 'vertical padding widened the diagram'
        assert after['fits'] == before['fits'], 'vertical padding changed paper fit'
        assert same_geometry(after['diagnostics'], before['diagnostics']), 'vertical padding changed diagnostics'
        assert before['textRows'] == after['textRows'], 'vertical padding changed authored or automatic text rows'
    if full_repair:
        assert after['padding']['complete'], 'incomplete full cell measurement'
        assert after['minVerticalClearancePt'] >= MIN_CLEARANCE_PT - .02, 'insufficient full vertical clearance'
        assert after['minHorizontalClearancePt'] >= MIN_CLEARANCE_PT - .02, 'insufficient full horizontal clearance'
        assert abs(after['widthPt'] - before['widthPt']) < .02, 'full padding widened the diagram'
        assert after['fits'] == before['fits'], 'full padding changed paper fit'
        assert same_geometry(after['diagnostics'], before['diagnostics']), 'full padding changed diagnostics'
    if extra.get('minFontSizePt'):
        assert actual_floor(after) >= extra['minFontSizePt'] - .01, 'explicit physical font floor changed'


def direct_controls(page, output, source, baseline_svg):
    probe=output/'er-identifier-clearance-probe.js'
    subprocess.run(['bun','build',str(ROOT/'tests/browser_er_identifier_clearance.ts'),'--target=browser','--format=iife','--outfile='+str(probe)],check=True,capture_output=True)
    local=Path(unquote(urlparse(page.url).path)).parent/probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    script=r'''({svg:sourceSVG,source,control})=>{
      document.body.innerHTML=sourceSVG;
      const svg=document.querySelector('svg'),root=[...svg.children].find(g=>g.localName==='g'&&/^scale\(/u.test(g.getAttribute('transform')||''));
      if(root){const s=Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]),v=svg.viewBox.baseVal;svg.setAttribute('viewBox',[v.x/s,v.y/s,v.width/s,v.height/s].join(' '));root.removeAttribute('transform');svg.setAttribute('width',(v.width)+'px');svg.setAttribute('height',(v.height)+'px')}
      const path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
      if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
      if(control==='unknown-node-child'){const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('width','2');node.append(rect)}
      if(control==='unknown-transform')node.setAttribute('transform',node.getAttribute('transform')+' rotate(5)');
      if(control==='unknown-marker'){const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"]').remove()}
      if(control==='heavy-rule')node.querySelectorAll('path').forEach(p=>p.style.strokeWidth='4px');
      if(control==='missing-source')source='';
      if(control==='mismatched-record')source=source.replace('paymentRequestIdentifier','otherRequestIdentifier');
      if(control==='authored-comment')source=source.replace('決済を再照会するための受付番号','決済を再照会する<br/>ための受付番号');
      if(control==='duplicate-entity')source+='\n PURCHASE {\n string anotherIdentifier\n }\n';
      if(control==='namespace-rollback')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
      const before=new XMLSerializer().serializeToString(svg),attrs=()=>[...svg.attributes].map(a=>[a.name,a.value,a.namespaceURI]).sort(),beforeAttrs=attrs();
      const native=SVGGraphicsElement.prototype.getBBox;let trips=0;
      if(['late-measurement-rollback','namespace-rollback'].includes(control))SVGGraphicsElement.prototype.getBBox=function(...a){if(this===svg&&this.querySelector('[data-zg-er-row-padding]')){trips++;throw Error('Injected final ER padding measurement failure')}return native.apply(this,a)};
      if(control==='horizontal-measurement-rollback')SVGGraphicsElement.prototype.getBBox=function(...a){const box=native.apply(this,a);if(this.localName==='text'&&svg.querySelector('[data-zg-er-row-padding]')){trips++;return new DOMRect(box.x,box.y,box.width+4,box.height)}return box};
      if(control==='horizontal-nonfinite-rollback')SVGGraphicsElement.prototype.getBBox=function(...a){const box=native.apply(this,a);if(this.localName==='text'&&svg.querySelector('[data-zg-er-row-padding]')){trips++;return {x:box.x,y:box.y,width:NaN,height:box.height}}return box};
      if(control==='initial-root-nonfinite-rollback'||control==='final-root-nonfinite-rollback')SVGGraphicsElement.prototype.getBBox=function(...a){const box=native.apply(this,a);const final=!!svg.querySelector('[data-zg-er-row-padding]');if(this===svg&&final===(control==='final-root-nonfinite-rollback')){trips++;return {x:box.x,y:box.y,width:NaN,height:box.height}}return box};
      let accepted;try{accepted=ZugumiErCellPaddingProbe(svg,source,{...Zugumi.paperPreset('A5'),...(control==='height-limit'?{heightPt:30}:{})})}finally{SVGGraphicsElement.prototype.getBBox=native}
      const after=new XMLSerializer().serializeToString(svg),result={accepted,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attrs()),trips};
      if(control==='positive'){const second=ZugumiErCellPaddingProbe(svg,source,Zugumi.paperPreset('A5'));result.secondAccepted=second;result.secondUnchanged=after===new XMLSerializer().serializeToString(svg)}
      return result;
    }'''
    results={}
    for name in ['positive','missing-source','mismatched-record','authored-comment','duplicate-entity','unknown-route','unknown-node-child','unknown-transform','unknown-marker','heavy-rule','height-limit','late-measurement-rollback','namespace-rollback','horizontal-measurement-rollback','horizontal-nonfinite-rollback','initial-root-nonfinite-rollback','final-root-nonfinite-rollback','commentless-layout','four-table-layout']:
        control_source, control_svg = source, baseline_svg
        if name in ('commentless-layout', 'four-table-layout'):
            control_source = (re.sub(r' "[^"\n]*"', '', source) if name == 'commentless-layout' else
                source + '\n PURCHASE ||--o{ RECEIPT : records\n RECEIPT {\n string receiptIdentifier PK "発行された注文の領収書"\n }\n')
            rendered = page.evaluate(MEASURE, dict(source=control_source, paper='A5', fit='fixed', orientation='preserve'))
            assert rendered['ok'] and rendered['sourcePreserved'], (name, 'control source was not rendered')
            control_svg = rendered['svg']
        row=page.evaluate(script,dict(svg=control_svg,source=control_source,control=name))
        if name=='positive':
            assert row['accepted'] and not row['unchanged'] and not row['secondAccepted'] and row['secondUnchanged'],(name,row)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'],(name,row)
            if name.endswith('rollback'):assert row['trips']>0,(name,row)
        results[name]=row
    return results


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE_CORE, 'Expected the actual immutable RC37 renderer'
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    producer = sha256(Path(__file__).read_bytes()).hexdigest()
    sources = manuscripts()
    if args.target_only:
        sources = {name: sources[name] for name in ('unbroken-auto', 'unbroken-reference-tb')}
    requests = conditions(sources, args.target_only)
    records, failures, errors, controls, versions = {}, [], [], {}, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                if phase == 'after':
                    assert versions[phase] == json.loads((ROOT / 'package.json').read_text())['version'], 'Candidate runtime version differs from package metadata'
                if phase == 'before':
                    assert versions[phase] == BASELINE_VERSION, 'RC37 runtime identity differs'
                for index, condition in enumerate(requests):
                    spec = sources[condition['name']]
                    source = spec['source']
                    key = f"{condition['name']}-{condition['paper']}-{condition['fit']}"
                    if condition['extra']:
                        key += '-option-' + str(index)
                    request = dict(source=source, paper=condition['paper'], fit=condition['fit'],
                                   orientation=spec['orientation'], **condition['extra'])
                    row = page.evaluate(MEASURE, request)
                    records.setdefault(key, dict(source=source, sourceFile=spec['sourceFile'],
                                                 sourceSHA256=sha256(source.encode()).hexdigest(),
                                                 request={k: v for k, v in request.items() if k != 'source'}))[phase] = row
                    if not row['ok']:
                        failures.append(dict(case=key, phase=phase, reason='Render failed', diagnostics=row['diagnostics']))
                        continue
                    row.update(page.evaluate(TABLES))
                    row.update(row['dimensions'])
                    row['padding'] = page.evaluate(PADDING)
                    row['identifierBounds'] = page.evaluate(NAME_BOUNDS)
                    row['paddedTableCount'] = page.locator('[data-zg-er-cell-padding]').count()
                    row['verticallyPaddedTableCount'] = page.locator('[data-zg-er-row-padding]').count()
                    row['commentBranchTableCount'] = page.locator('[data-zg-er-comment-branch]').count()
                    if legacy_comment_branch_condition(condition, spec):
                        measure_comment_branch(page, row, condition['paper'])
                    row['textRows'] = page.evaluate(ROWS)
                    cell, title = row['padding']['minimumClearancePt'], row['padding']['minimumTitleClearancePt']
                    vertical = [cell['top'], cell['bottom'], title['top'], title['bottom']]
                    row['minVerticalClearancePt'] = min(vertical) if all(isinstance(value, (int, float)) for value in vertical) else None
                    horizontal = [cell['left'], cell['right']]
                    row['minHorizontalClearancePt'] = min(horizontal) if all(isinstance(value, (int, float)) for value in horizontal) else None
                    row['request'] = {k: v for k, v in request.items() if k != 'source'}
                    svg = row.pop('svg')
                    path = args.output / 'svg' / f'{key}-{phase}.svg'
                    path.write_text(svg)
                    row.update(sourceFile=spec['sourceFile'], sourceSHA256=sha256(source.encode()).hexdigest(),
                               svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
                    row['visibility'] = page.evaluate(PROBE, svg)
                    with context.new_page() as saved:
                        saved.goto(path.resolve().as_uri())
                        saved.evaluate('document.fonts.ready')
                        row['reopenedPadding'] = saved.evaluate(PADDING)
                        row['reopenedTables'] = saved.evaluate(TABLES)
                        row['reopenedIdentifiers'] = saved.evaluate(NAME_BOUNDS)
                        assert same_geometry(row['padding'], row['reopenedPadding']), (key, phase, 'saved cell clearance changed')
                        assert same_geometry(row['tables'], row['reopenedTables']['tables']), (key, phase, 'saved record geometry changed')
                        assert same_geometry(row['identifierBounds'], row['reopenedIdentifiers']), (key, phase, 'saved identifier rows changed')
                        if legacy_comment_branch_condition(condition, spec):
                            reopen_comment_branch(saved, row)
                        if args.artwork and condition['fit'] == 'auto' and not condition['extra']:
                            png = args.output / f'{key}-{phase}.png'
                            saved.locator('svg').screenshot(path=str(png))
                            row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                    if phase == 'after':
                        try:
                            inspect_comparison(records[key]['before'], row, condition, key, spec)
                        except AssertionError as error:
                            failures.append(dict(case=key, phase=phase, reason=str(error)))
                if phase == 'after' and not args.target_only:
                    try:
                        original = (args.output / records['unbroken-auto-A5-auto']['before']['svgFile']).read_text()
                        controls = direct_controls(page, args.output, sources['unbroken-auto']['source'], original)
                    except AssertionError as error:
                        failures.append(dict(case='direct-controls', phase=phase, reason=str(error)))
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core, 'Current build changed during verification'
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module, 'Current module changed during verification'
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == before_core, 'Historical build changed during verification'
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer, 'Producer changed during verification'
    for spec in sources.values():
        assert (ROOT / spec['sourceFile']).read_text() == spec['source'], 'Fixture changed during verification'
    result = dict(kind='er-identifier-clearance-comparison', version=versions['after'], baselineVersion=versions['before'],
                  coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=before_core, browser=environment,
                  strictEnvironment=True, minimumClearancePt=MIN_CLEARANCE_PT, passed=not failures and not errors and not network,
                  conditions=len(records), cases=records, directControls=controls, pageErrors=errors,
                  externalRequests=network, failures=failures, targetOnly=args.target_only,
                  producerSHA256=producer, generatorSHA256=producer,
                  measurementSHA256=sha256((MEASURE + PADDING + TABLES + NAME_BOUNDS + PROBE + RECORD_GUTTERS + TEXT_FLOORS + BRANCH_ROUTES + ROWS).encode()).hexdigest())
    write_json(args.output / f'er-identifier-clearance-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(records), controls=len(controls),
                          passed=result['passed'], failures=failures)), flush=True)
    assert result['passed'], failures or errors or network


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--artwork', action='store_true')
    parser.add_argument('--strict-environment', action='store_true', help='This focused comparison always uses the pinned strict environment.')
    run(parser.parse_args())
