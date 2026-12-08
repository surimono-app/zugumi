"""Compare unbroken ER identifier clearance with the immutable RC35 renderer.

The positive cases must gain physical cell clearance without splitting the
identifier. The long LR chain remains an explicit geometric-limit control.
Every before/after SVG is reopened and measured independently after saving.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE, PADDING, direct_controls
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import (BRANCH_ROUTES, RECORD_GUTTERS, TEXT_FLOORS,
    legacy_comment_branch_condition, inspect_legacy_comment_branch, measure_comment_branch, reopen_comment_branch)

BASELINE_CORE = '5833fc01519af2683ec8b809f08c17dea2cef0fa0fa60a4dbb08af6b6ab43bcd'
BASELINE_VERSION = '0.1.0-rc.35'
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


def inspect_vertical_clearance(before, after):
    """A vertical-only repair must keep columns and text rows unchanged."""
    assert after['verticallyPaddedTableCount'] == len(after['tables']), 'partial vertical repair'
    assert after['padding']['complete'], 'incomplete physical cell measurement'
    cell, title = after['padding']['minimumClearancePt'], after['padding']['minimumTitleClearancePt']
    assert min(cell['top'], cell['bottom'], title['top'], title['bottom']) >= 1.48, 'insufficient vertical cell clearance'
    old = before['padding']['minimumClearancePt']
    assert cell['left'] >= old['left'] - .02 and cell['right'] >= old['right'] - .02, 'horizontal cell clearance worsened'
    assert abs(after['dimensions']['widthPt'] - before['dimensions']['widthPt']) < .02, 'vertical repair changed width'
    assert after['fits'] == before['fits'], 'vertical repair changed fit'
    assert same_geometry(after['diagnostics'], before['diagnostics']), 'vertical repair changed diagnostics'
    for previous, current in zip(before['tables'], after['tables']):
        assert previous['name'] == current['name'], 'table order changed'
        assert abs(previous['box']['x'] - current['box']['x']) < .02, 'table horizontal placement changed'
        assert abs(previous['box']['width'] - current['box']['width']) < .02, 'table width changed'
        assert previous['title']['lines'] == current['title']['lines'], 'heading rows changed'
        for old_row, new_row in zip(previous['rows'], current['rows']):
            for old_cell, new_cell in zip(old_row['cells'], new_row['cells']):
                assert old_cell['lines'] == new_cell['lines'], 'cell text rows changed'
                assert abs(old_cell['box']['x'] - new_cell['box']['x']) < .02, 'cell horizontal placement changed'
                assert abs(old_cell['box']['width'] - new_cell['box']['width']) < .02, 'cell ink width changed'


def inspect_comparison(before, after, condition, key, spec):
    fixed, extra, name = condition['fit'] == 'fixed', condition['extra'], condition['name']
    if after.get('commentBranchTableCount'):
        inspect_legacy_comment_branch(before, after, condition, spec)
        return
    inspect_pair(before, after, key, fixed=fixed)
    assert before['sourceSHA256'] == after['sourceSHA256'], 'source changed'
    assert before['native']['sourceDirection'] == after['native']['sourceDirection'], 'authored direction changed'
    assert after['native']['smallestTextPt'] >= before['native']['smallestTextPt'] - .01, 'text shrank'
    assert actual_floor(after) >= actual_floor(before) - .01, 'measured text shrank'
    inspect_visibility(before, after)
    inspect_names(after, spec['unbrokenNames'])
    # RC39 may borrow a verified inner table gap for full padding. The earlier
    # vertical-only fallback still keeps every horizontal coordinate and row.
    retained_a5 = condition['paper'] == 'A5' and name in ('unbroken-auto', 'unbroken-lr', 'unbroken-tb') and not extra
    vertical_repair = after.get('verticallyPaddedTableCount', 0) > 0
    full_repair = after.get('paddedTableCount', 0) == len(after['tables']) and bool(after['tables'])
    protected = fixed or name == 'unbroken-limit' or (retained_a5 and not vertical_repair and not full_repair) or 'appearance' in extra or 'theme' in extra
    if vertical_repair:
        inspect_vertical_clearance(before, after)
    if protected:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits'):
            assert same_geometry(before[field], after[field]), 'protected geometry changed: ' + field
        assert before['diagnostics'] == after['diagnostics'], 'protected diagnostic changed'
    expected_improvement = not fixed and not extra and name != 'unbroken-limit' and not retained_a5
    if expected_improvement:
        assert after['paddedTableCount'] == len(after['tables']), 'padding candidate was not applied'
        assert after['padding']['complete'], 'incomplete physical cell measurement'
        assert min(after['padding']['minimumClearancePt'].values()) >= MIN_CLEARANCE_PT - .02, 'insufficient physical cell clearance'
        assert min(before['padding']['minimumClearancePt'].values()) < MIN_CLEARANCE_PT - .02, 'baseline no longer reproduces the clearance defect'
        assert after['fits'], 'padding improvement does not fit the requested paper'
        assert after['diagnostics'] == before['diagnostics'], 'padding improvement added a diagnostic'
    if after['paddedTableCount']:
        assert full_repair and after['padding']['complete'], 'partial or unmeasured full cell padding'
        assert min(after['padding']['minimumClearancePt'].values()) >= MIN_CLEARANCE_PT - .02, 'insufficient full cell clearance'
        assert abs(after['dimensions']['widthPt'] - before['dimensions']['widthPt']) < .02, 'table layout widened'
        title = after['padding']['minimumTitleClearancePt']
        old_title = before['padding']['minimumTitleClearancePt']
        assert min(title['top'], title['bottom']) >= MIN_CLEARANCE_PT - .02, 'heading vertical clearance'
        assert min(title['left'], title['right']) >= min(old_title['left'], old_title['right']) - .05, 'heading horizontal clearance worsened'
    if extra.get('minFontSizePt'):
        assert actual_floor(after) >= extra['minFontSizePt'] - .01, 'explicit physical font floor changed'
    if name == 'unbroken-limit' and not fixed:
        assert not after['fits'], 'impossible unbroken LR chain was reported to fit'
        assert after['native']['selectedDirection'] == 'LR', 'unbroken chain rotated'
        assert any(d['code'] == 'paper.overflow' for d in after['diagnostics']), 'width overflow was hidden'
        bound = sum(item['minimumWidthAt8Pt'] for item in after['identifierBounds']
                    if item['text'] in spec['unbrokenNames'])
        body_width = (210 - 30 if condition['paper'] == 'A4' else 148 - 30) * 72 / 25.4
        assert bound > body_width, 'recorded geometric lower bound no longer exceeds paper width'
        after['widthLowerBound'] = dict(fontPt=8, identifierWidthSumPt=bound,
                                      bodyWidthPt=body_width, sourceDirection='LR',
                                      excludes='Other columns, table rules, gutters and relationship routes')


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE_CORE, 'Expected the actual immutable RC35 renderer'
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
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
                    assert versions[phase] == BASELINE_VERSION, 'RC35 runtime identity differs'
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
                        original = (args.output / records['unbroken-reference-tb-A5-auto']['before']['svgFile']).read_text()
                        controls = direct_controls(page, args.output, sources['unbroken-reference-tb']['source'], original)
                    except AssertionError as error:
                        failures.append(dict(case='direct-controls', phase=phase, reason=str(error)))
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core, 'Current build changed during verification'
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module, 'Current module changed during verification'
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == before_core, 'Historical build changed during verification'
    result = dict(kind='er-unbroken-cell-padding-comparison', version=versions['after'], baselineVersion=versions['before'],
                  coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=before_core, browser=environment,
                  strictEnvironment=True, minimumClearancePt=MIN_CLEARANCE_PT, passed=not failures and not errors and not network,
                  conditions=len(records), cases=records, directControls=controls, pageErrors=errors,
                  externalRequests=network, failures=failures, targetOnly=args.target_only,
                  producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  measurementSHA256=sha256((MEASURE + PADDING + TABLES + NAME_BOUNDS + PROBE + RECORD_GUTTERS + TEXT_FLOORS + BRANCH_ROUTES).encode()).hexdigest())
    write_json(args.output / f'er-unbroken-padding-{args.browser}.json', result)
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
    run(parser.parse_args())
