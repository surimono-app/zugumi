"""Compare the optional isolated ER width candidate with final RC36.

The accepted saved SVG must reduce comment rows and height without reducing
type or cell clearance. Connected layouts retain their preceding geometry
unless a separately measured, complete cell-padding repair improves every
side within the same paper width. Fixed, explicit and unsupported layouts,
and failed additional candidates, retain RC36.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE as BASE_MEASURE, PADDING
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_unbroken_padding import inspect_visibility, inspect_vertical_clearance
from inspect_er_visibility import PROBE

BASELINE_CORE = '3b8a685623ad9e2cae3b91ff49ed2460013e70b9ec5a58205dd64784b9d528b8'
BASELINE_VERSION = '0.1.0-rc.36'
MIN_CLEARANCE_PT = 1.5

INNER_MEASURE = BASE_MEASURE.replace(
    'plannedScale=1,failSecondary=false', "plannedScale=1,mode='view',failSecondary=false",
).replace("mode:'view',allowOverflow:true", "mode,allowOverflow:mode==='view'").replace(
    "availableFonts:['Noto Sans CJK JP']", "availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']",
)
MEASURE = r'''async args => {
 const actual=globalThis.mermaid, nativeBBox=SVGGraphicsElement.prototype.getBBox;
 const calls={initialize:0,parse:0,render:0}, faults={render:0,measurement:0};
 const counted={...actual,
  initialize(...a){calls.initialize++;return actual.initialize(...a)},
  parse(...a){calls.parse++;return actual.parse(...a)},
  render(...a){calls.render++;if(args.failCandidate==='render'&&calls.render===5){faults.render++;throw Error('Injected fifth ER render failure')}return actual.render(...a)}
 };
 globalThis.mermaid=counted;
 if(args.failCandidate==='measurement')SVGGraphicsElement.prototype.getBBox=function(...a){
  if(calls.render===5&&!faults.measurement&&this.localName==='svg'&&this.querySelector('[data-zg-er-cell-padding]')){
   faults.measurement++;throw Error('Injected optional ER final measurement failure');
  }return nativeBBox.apply(this,a)
 };
 try {
  const request={...args,...(args.themeName?{theme:Zugumi.builtinThemes[args.themeName]}:{})};
  const result=await (''' + INNER_MEASURE + r''')(request);
  return {...result,providerCalls:calls,injectedFaults:faults};
 } finally {globalThis.mermaid=actual;SVGGraphicsElement.prototype.getBBox=nativeBBox}
}'''

ROWS = r'''() => [...document.querySelectorAll('g.node')].map(node=>({
 name:node.querySelector('g.label.name text')?.textContent,
 comments:[...node.querySelectorAll('g.label.attribute-comment text')].map(text=>({
  text:text.textContent,rows:[...text.querySelectorAll(':scope > tspan.row')].map(row=>row.textContent)
 }))
}))'''


def manuscripts():
    specs = {name: f'fixtures/rc37-er-single-table-cases/{name}.mmd'
             for name in ('audit-table', 'event-log', 'authored-rows', 'two-tables', 'no-comments', 'long-identifier')}
    specs.update({'unbroken-name': 'fixtures/rc31-er-cases/unbroken-name-control.mmd',
                  'unbroken-reference': 'fixtures/rc36-er-cases/unbroken-reference-tb.mmd'})
    return {name: dict(source=(ROOT / path).read_text(), sourceFile=path,
                       orientation='auto' if name == 'unbroken-name' else 'preserve')
            for name, path in specs.items()}


def conditions(sources, target_only):
    result = [dict(name=name, paper=paper, fit=fit, suffix=fit, extra={})
              for name in sources for paper in ('A4', 'A5')
              for fit in (('auto',) if target_only else ('auto', 'fixed'))]
    if target_only:
        return result
    options = [
        ('padding', {'appearance': {'paddingPt': 12}}),
        ('required-padding', {'theme': {'schemaVersion': 1, 'id': 'er-single-table-padding', 'version': '1',
                                      'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}}),
        ('font-floor', {'minFontSizePt': 10}),
        ('scale-08', {'plannedScale': .8}),
        ('scale-12', {'plannedScale': 1.2}),
        ('benigara', {'themeName': 'benigara'}),
        ('custom-theme', {'theme': {'schemaVersion': 1, 'id': 'er-single-table-colors', 'version': '1',
                                  'colors': {'paper': '#f5f0e8', 'ink': '#263849', 'rule': '#536577'}}}),
        ('strict-proof', {'mode': 'proof'}),
        ('candidate-render-failure', {'failCandidate': 'render'}),
        ('candidate-measure-failure', {'failCandidate': 'measurement'}),
    ]
    result += [dict(name='audit-table', paper='A5', fit='auto', suffix=suffix, extra=extra)
               for suffix, extra in options]
    return result


def comment_rows(row):
    return sum(len(comment['rows']) for table in row['commentRows'] for comment in table['comments']
               if comment['text'].strip())


def fixed_table_geometry(tables):
    """Compare source, paint and drawn geometry separately from glyph boxes.

    An HTML host can inherit lang=ja while a standalone SVG has no inherited
    language. Noto's localized glyph metrics can differ without moving the
    saved table paths. The reopened SVG is the authority for cell clearance.
    """
    def cell(value):
        return {key: item for key, item in value.items() if key != 'box'}
    return [{**table, 'title': cell(table['title']),
             'rows': [{**row, 'cells': [cell(item) for item in row['cells']]}
                      for row in table['rows']]} for table in tables]


def inspect_connected_full_padding(before, after):
    """A known connected control may gain complete padding, not arbitrary reflow.

    Source records, character paint, route ownership and visible marker ink are
    checked by compare's common guards. These additional facts replace only
    the obsolete exact-coordinate condition for the original A5 regression.
    """
    count = len(after['tables'])
    assert count == len(before['tables']) == 3, 'connected padding changed the table set'
    assert after['paddedTableCount'] == after['reopenedPaddedTableCount'] == count, 'partial or unsaved connected padding'
    assert after['innerGapTableCount'] == after['reopenedInnerGapTableCount'] > 0, 'connected padding lacks its saved inner-gap repair'
    assert before['padding']['complete'] and after['padding']['complete'], 'connected padding measurement is incomplete'
    for field in ('minimumClearancePt', 'minimumTitleClearancePt'):
        assert min(after['padding'][field].values()) >= MIN_CLEARANCE_PT - .02, 'connected padding lacks all-side physical clearance'
    old = before['padding']['minimumClearancePt']
    assert min(old['left'], old['right']) < MIN_CLEARANCE_PT - .02, 'connected baseline no longer demonstrates tight horizontal space'
    assert abs(after['widthPt'] - before['widthPt']) < .02, 'connected padding changed the paper width'
    assert after['fits'] == before['fits'] is True, 'connected padding changed the established paper fit'
    assert after['commentRowCount'] <= before['commentRowCount'], 'connected padding added comment rows'
    for previous, current in zip(before['tables'], after['tables']):
        assert previous['name'] == current['name'], 'connected padding changed table order'
        assert previous['title']['lines'] == current['title']['lines'], 'connected padding changed heading rows'
        paint = lambda cell: [(char, *run[1:]) for run in cell['paint'] for char in run[0]]
        assert paint(previous['title']) == paint(current['title']), 'connected padding changed heading paint'
        assert current['title']['fontPt'] >= previous['title']['fontPt'] - .01, 'connected padding reduced heading type'
        for old_record, record in zip(previous['rows'], current['rows']):
            for old_cell, cell in zip(old_record['cells'], record['cells']):
                if old_cell['fontPt']:
                    assert cell['fontPt'] >= old_cell['fontPt'] - .01, 'connected padding reduced individual cell type'
                if cell['kind'] == 'attribute-name' and cell['text'] == 'paymentattemptidentifier':
                    assert cell['lines'] == [cell['text']], 'connected padding split the unbroken identifier'


def compare(before, after, condition, key):
    fixed, extra, name = condition['fit'] == 'fixed', condition['extra'], condition['name']
    inspect_pair(before, after, key, fixed=fixed)
    inspect_visibility(before, after)
    assert before['sourceSHA256'] == after['sourceSHA256'], 'source identity changed'
    assert before['diagnostics'] == after['diagnostics'], 'diagnostics changed'
    assert actual_floor(after) >= actual_floor(before) - .01, 'physical text became smaller'
    assert after['native']['smallestTextPt'] >= before['native']['smallestTextPt'] - .01, 'reported type became smaller'
    assert after['providerCalls']['parse'] == 1, 'source parsed more than once'
    assert after['providerCalls']['render'] <= 5, 'native render budget exceeded'
    assert after['native']['considered'] == after['providerCalls']['render'], 'trial count differs from actual renders'
    selected = [trial for trial in after['native']['trials'] if trial['selected']]
    assert len(selected) == 1, 'selected trial is ambiguous'
    improved = selected[0]['strategy'] == 'er-single-table-width'
    protected = (fixed or name not in ('audit-table', 'event-log')
                 or (name == 'audit-table' and condition['paper'] == 'A4')
                 or 'appearance' in extra or condition['suffix'] == 'required-padding'
                 or 'failCandidate' in extra)
    vertical_repair = (name == 'unbroken-name' and not fixed and not extra
                       and after.get('verticallyPaddedTableCount', 0) > 0)
    full_repair = (name == 'unbroken-name' and condition['paper'] == 'A5' and not fixed and not extra
                   and after.get('paddedTableCount', 0) == len(after['tables'])
                   and after.get('innerGapTableCount', 0) > 0)
    if vertical_repair:
        inspect_vertical_clearance(before, after)
    if full_repair:
        inspect_connected_full_padding(before, after)
        assert not improved, 'connected padding selected an isolated-table width candidate'
    if protected and not vertical_repair and not full_repair:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'commentRows'):
            assert same_geometry(before[field], after[field]), 'protected geometry changed: ' + field
        assert not improved, 'protected layout selected the new width candidate'
    expected_improvement = (name in ('audit-table', 'event-log') and condition['paper'] == 'A5'
                            and not protected and (not extra or condition['suffix'] == 'strict-proof'))
    if expected_improvement:
        assert improved, 'measured single-table width candidate was not selected'
    if improved:
        assert after['fits'] and not after['diagnostics'], 'single-table result does not fit cleanly'
        assert after['heightPt'] < before['heightPt'] - .5, 'no measured height improvement'
        assert after['commentRowCount'] < before['commentRowCount'], 'comment rows did not decrease'
        assert after['paddedTableCount'] == 1, 'accepted isolated table lacks cell padding'
        assert after['padding']['complete'], 'cell clearance is incomplete'
        assert min(after['padding']['minimumClearancePt'].values()) >= MIN_CLEARANCE_PT - .02, 'physical cell clearance is too small'
        assert min(after['padding']['minimumTitleClearancePt'].values()) >= MIN_CLEARANCE_PT - .02, 'heading clearance is too small'
        body_width = (118 if condition['paper'] == 'A5' else 180) * 72 / 25.4
        assert after['widthPt'] <= body_width + .02, 'result exceeds the requested paper body'
    if 'minFontSizePt' in extra:
        assert actual_floor(after) >= extra['minFontSizePt'] - .01, 'explicit font floor changed'
    if extra.get('failCandidate'):
        assert after['injectedFaults'][extra['failCandidate']] == 1, 'optional failure was not actually exercised'
        assert after['providerCalls']['render'] == before['providerCalls']['render'] + 1, 'failed candidate accounting differs'


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE_CORE, 'Expected final RC36 distribution'
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    producer = sha256(Path(__file__).read_bytes()).hexdigest()
    sources = manuscripts()
    if args.target_only:
        sources = {name: sources[name] for name in ('audit-table', 'event-log', 'unbroken-name')}
    requests = conditions(sources, args.target_only)
    records, failures, errors, versions = {}, [], [], {}
    with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                if phase == 'before':
                    assert versions[phase] == BASELINE_VERSION, 'Baseline version differs'
                for condition in requests:
                    spec = sources[condition['name']]
                    source = spec['source']
                    key = f"{condition['name']}-{condition['paper']}-{condition['suffix']}"
                    request = dict(source=source, paper=condition['paper'], fit=condition['fit'],
                                   orientation=spec['orientation'], **condition['extra'])
                    row = page.evaluate(MEASURE, request)
                    pair = records.setdefault(key, dict(source=source, sourceFile=spec['sourceFile'],
                                                       sourceSHA256=sha256(source.encode()).hexdigest(),
                                                       request={k: v for k, v in request.items() if k != 'source'}))
                    pair[phase] = row
                    if not row['ok']:
                        failures.append(dict(case=key, phase=phase, reason='Render failed', diagnostics=row['diagnostics']))
                        continue
                    row.update(page.evaluate(TABLES))
                    row.update(row['dimensions'])
                    row['padding'] = page.evaluate(PADDING)
                    row['commentRows'] = page.evaluate(ROWS)
                    row['commentRowCount'] = comment_rows(row)
                    row['minTextPt'] = actual_floor(row)
                    row['paddedTableCount'] = page.locator('[data-zg-er-cell-padding]').count()
                    row['verticallyPaddedTableCount'] = page.locator('[data-zg-er-row-padding]').count()
                    row['innerGapTableCount'] = page.locator('[data-zg-er-inner-gap]').count()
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
                        row['reopenedRows'] = saved.evaluate(ROWS)
                        row['reopenedPaddedTableCount'] = saved.locator('[data-zg-er-cell-padding]').count()
                        row['reopenedInnerGapTableCount'] = saved.locator('[data-zg-er-inner-gap]').count()
                        assert same_geometry(fixed_table_geometry(row['tables']),
                                             fixed_table_geometry(row['reopenedTables']['tables'])), (key, phase, 'saved records or drawn table geometry changed')
                        assert same_geometry(row['commentRows'], row['reopenedRows']), (key, phase, 'saved comment rows changed')
                        row['livePadding'] = row['padding']
                        row['liveTables'] = row['tables']
                        row['liveAndSavedGlyphGeometryEqual'] = same_geometry(row['padding'], row['reopenedPadding'])
                        row.update(row['reopenedTables'])
                        row['padding'] = row['reopenedPadding']
                        row['minTextPt'] = actual_floor(row)
                        row['measurementAuthority'] = 'reopened-standalone-svg'
                        if args.artwork and condition['fit'] == 'auto' and not condition['extra']:
                            png = args.output / f'{key}-{phase}.png'
                            saved.locator('svg').screenshot(path=str(png))
                            row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                    if phase == 'after':
                        try:
                            compare(pair['before'], row, condition, key)
                        except AssertionError as error:
                            failures.append(dict(case=key, phase=phase, reason=str(error)))
                    print(json.dumps(dict(browser=args.browser, phase=phase, case=key,
                                          fits=row['fits'], heightPt=row['heightPt'], rows=row['commentRowCount'])), flush=True)
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core, 'Current build changed'
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module, 'Current module changed'
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == before_core, 'Baseline changed'
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer, 'Producer changed'
    for spec in sources.values():
        assert (ROOT / spec['sourceFile']).read_text() == spec['source'], 'Fixture changed'
    result = dict(kind='er-single-table-width-comparison', version=versions['after'], baselineVersion=versions['before'],
                  coreSHA256=core, moduleSHA256=module, beforeSHA256=before_core, baselineCoreSHA256=before_core,
                  browser=environment, environment=environment, strictEnvironment=args.strict_environment,
                  passed=not failures and not errors and not network, conditions=len(records), cases=records,
                  pageErrors=errors, externalRequests=network, failures=failures, targetOnly=args.target_only,
                  producerSHA256=producer, generatorSHA256=producer,
                  measurementSHA256=sha256((MEASURE + PADDING + TABLES + ROWS + PROBE).encode()).hexdigest())
    write_json(args.output / f'er-single-table-width-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(records), passed=result['passed'], failures=failures)), flush=True)
    assert result['passed'], failures or errors or network


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--strict-environment', action='store_true')
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--artwork', action='store_true')
    run(parser.parse_args())
