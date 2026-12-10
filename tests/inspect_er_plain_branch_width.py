"""Check a plain two-rank branch against the frozen pre-change RC40 renderer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_evidence_inputs import er_input_hashes
from er_layout_width_budget_receipts import validate_pair_width_budgets
from er_width_budget_controls import direct_controls as width_budget_controls
from er_width_budget_measurements import capture_width_budget_trials, verify_captured_trials
from inspect_er_cell_padding import MEASURE
from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_plain_branch_controls import direct_controls
from er_comment_branch_contract import TEXT_FLOORS
from inspect_er_horizontal_clearance import NAME_BOUNDS

BASELINE_CORE = '0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df'
BASELINE_VERSION = '0.1.0-rc.40'
TARGET = 'fixtures/rc32-er-cases/branch-unbroken-control.mmd'

# Bind live/reopened geometry to the XML attributes in the delivered drawing.
# Text ownership and paint have separate source-bound checks. Include every
# element in document order so an added wrapper or a reordered path cannot
# silently change the meaning of an otherwise matching attribute inventory.
GEOMETRY = r'''() => {
 const svg = document.querySelector('svg');
 const fields = new Set(['id', 'class', 'd', 'transform', 'x', 'y', 'x1', 'x2', 'y1', 'y2',
   'dx', 'dy', 'cx', 'cy', 'r', 'rx', 'ry', 'width', 'height', 'points', 'viewBox',
   'markerWidth', 'markerHeight', 'refX', 'refY', 'orient', 'markerUnits',
   'textLength', 'lengthAdjust', 'preserveAspectRatio', 'style']);
 const elements = [svg, ...svg.querySelectorAll('*')];
 const indices = new Map(elements.map((element, index) => [element, index]));
 return elements.map(element => ({
   tag: element.localName,
   parent: indices.get(element.parentElement) ?? -1,
   attributes: Object.fromEntries([...element.attributes]
     .filter(attribute => fields.has(attribute.name)).map(attribute => [attribute.name, attribute.value]))
 }));
}'''


def conditions():
    rows = [dict(id=f'long-word-{paper}-{fit}-{floor}', sourceFile=TARGET,
                 paper=paper, fit=fit, orientation='preserve', minFontSizePt=floor,
                 improve=paper == 'A4' and fit == 'auto')
            for paper in ('A4', 'A5') for fit, floor in (('auto', 8), ('auto', 10), ('fixed', 8))]
    for name, extra in (
        ('appearance', {'appearance': {'paddingPt': 12}}),
        ('required-padding', {'theme': {'schemaVersion': 1, 'id': 'plain-branch-protected', 'version': '1',
                                     'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}}),
    ):
        rows.append(dict(id='long-word-' + name, sourceFile=TARGET, paper='A4', fit='auto',
                         orientation='preserve', minFontSizePt=8, improve=False, **extra))
    for name, path in (
        ('ordinary', 'fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd'),
        ('mirrored', 'fixtures/rc32-er-cases/branch-rl.mmd'),
        ('keys', 'fixtures/rc32-er-cases/branch-keys.mmd'),
        ('comments', 'fixtures/rc33-er-cases/four-table-comments.mmd'),
        ('authored-break', 'fixtures/rc33-er-cases/four-table-authored-break-control.mmd'),
        ('heavy-rule', 'fixtures/rc33-er-cases/four-table-heavy-rule-control.mmd'),
        ('continuation', 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd'),
        ('extreme-chain', 'fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd'),
    ):
        for paper in ('A4', 'A5'):
            rows.append(dict(id=f'{name}-{paper}', sourceFile=path, paper=paper, fit='auto',
                             orientation='preserve', minFontSizePt=8, improve=False))
    return rows


def validate_pair(pair, improved):
    before, after, request = pair['before'], pair['after'], pair['request']
    inspect_pair(before, after, pair['sourceFile'], fixed=request['fit'] == 'fixed')
    assert before['sourcePreserved'] and after['sourcePreserved']
    assert after['native']['sourceDirection'] == before['native']['sourceDirection']
    assert actual_floor(after) >= request['minFontSizePt'] - .01
    for key in ('markerInkTextContacts', 'opaqueOccludedInkSamples'):
        assert after['visibility'][key] <= before['visibility'][key], key
    assert len(after['visibility']['captionConflicts']) <= len(before['visibility']['captionConflicts'])
    assert not after['visibility']['unknown']
    assert after['visibility']['idsUnique'] and after['visibility']['labelsMapped']
    assert len(after['visibility']['markers']) == len(before['visibility']['markers'])
    for a, b in zip(before['visibility']['markers'], after['visibility']['markers']):
        for key in ('edgeId', 'side', 'markerClass', 'definition', 'units', 'refX', 'refY'):
            assert same_geometry(a[key], b[key]), ('marker', key)
        assert same_geometry([x['paint'] for x in a['parts']], [x['paint'] for x in b['parts']])
    if improved:
        assert not before['fits'] or actual_floor(before) < 8.99, 'Baseline no longer reproduces loss of ordinary type or overflow'
        assert after['fits'] and not any(d['code'] == 'paper.overflow' for d in after['diagnostics']), 'A4 rank allocation still overflows'
        assert actual_floor(after) >= max(8.99, request['minFontSizePt'] - .01), 'A4 improvement reduced ordinary body type'
        assert after['plainBranchCount'] == 3, 'New rank allocation was not selected'
        assert after['padding']['complete']
        assert min(after['padding']['minimumClearancePt'].values()) >= 1.98
        assert min(after['padding']['minimumTitleClearancePt'].values()) >= 1.98
        assert not after['branchRoutes']['crossings'] and after['branchRoutes']['horizontalTangents']
        tables = {table['name']: table for table in after['tables']}
        assert set(tables) == {'OPERATOR', 'AUDIT_EVENT', 'DOCUMENT'}
        hub, upper, lower = (tables[name]['box'] for name in ('OPERATOR', 'AUDIT_EVENT', 'DOCUMENT'))
        assert hub['x'] + hub['width'] < min(upper['x'], lower['x'])
        assert upper['y'] + upper['height'] < lower['y']
        long_name = tables['OPERATOR']['rows'][1]['cells'][1]
        assert long_name['lines'] == ['UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS']
    elif (pair['sourceFile'] == 'fixtures/rc32-er-cases/branch-keys.mmd'
          and request == dict(paper='A5', fit='auto', orientation='preserve', minFontSizePt=8)):
        from er_compound_branch_receipts import validate_compound_branch_geometry
        def require(condition, message):
            assert condition, message
        validate_compound_branch_geometry(before, after, require)
    else:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics'):
            assert same_geometry(before[field], after[field]), 'Protected drawing changed: ' + field
        assert not after['plainBranchCount'], 'Protected drawing used the new allocation'


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    rows = conditions()
    if args.target_only:
        rows = [row for row in rows if row['improve']]
    baseline = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert baseline == BASELINE_CORE
    baseline_module = sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest()
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    inputs = er_input_hashes(ROOT, [row['sourceFile'] for row in rows])
    for name in ('tests/inspect_er_plain_branch_width.py', 'tests/er_plain_branch_controls.py', 'tests/browser_er_plain_branch.ts', 'tests/inspect_er_four_table_fit.py', 'tests/browser_er_width_budget.ts', 'tests/er_width_budget_controls.py', 'scripts/er_layout_width_budget_receipts.py', 'tests/er_width_budget_measurements.py', 'scripts/er_width_trial_receipts.py'):
        inputs[name] = sha256((ROOT / name).read_bytes()).hexdigest()
    cases, failures, errors, controls, control_inputs, versions = {}, [], [], {}, {}, {}
    width_controls, width_control_inputs = {}, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                if phase == 'before':
                    assert versions[phase] == BASELINE_VERSION
                else:
                    assert versions[phase] == json.loads((ROOT / 'package.json').read_text())['version']
                for case in rows:
                    source = (ROOT / case['sourceFile']).read_text()
                    request = {k: v for k, v in case.items() if k not in ('id', 'sourceFile', 'improve')}
                    pair = cases.setdefault(case['id'], dict(source=source, sourceFile=case['sourceFile'],
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request))
                    if phase == 'after':
                        with capture_width_budget_trials(page) as captured:
                            row = page.evaluate(MEASURE, dict(source=source, **request))
                        row['widthBudgetMeasurements'] = verify_captured_trials(
                            context, args.output, case['id'], row, captured, source, request)
                    else:
                        row = page.evaluate(MEASURE, dict(source=source, **request))
                    assert row['ok'], (case['id'], phase, row['diagnostics'])
                    svg = row.pop('svg')
                    row.update(page.evaluate(TABLES))
                    row.update(row['dimensions'])
                    row.update(identifierBounds=page.evaluate(NAME_BOUNDS), textFloors=page.evaluate(TEXT_FLOORS))
                    row.update(padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES), geometry=page.evaluate(GEOMETRY), visibility=page.evaluate(PROBE, svg),
                        actualSmallestTextPt=actual_floor(row), plainBranchCount=page.locator('[data-zg-er-plain-branch]').count())
                    path = args.output / 'svg' / f"{case['id']}-{phase}.svg"
                    path.write_text(svg)
                    row.update(sourceFile=case['sourceFile'], sourceSHA256=pair['sourceSHA256'], request=request,
                               svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
                    with context.new_page() as saved:
                        saved.on('pageerror', lambda error: errors.append(str(error)))
                        saved.goto(path.resolve().as_uri())
                        saved.evaluate('document.fonts.ready')
                        for name, script, expected in (
                            ('Tables', TABLES, {k: row[k] for k in ('coordinateSpace', 'tables', 'captions')}),
                            ('Padding', PADDING, row['padding']), ('BranchRoutes', BRANCH_ROUTES, row['branchRoutes']),
                            ('Identifiers', NAME_BOUNDS, row['identifierBounds']), ('TextFloors', TEXT_FLOORS, row['textFloors']),
                            ('Geometry', GEOMETRY, row['geometry'])):
                            row['reopened' + name] = saved.evaluate(script)
                            assert same_geometry(row['reopened' + name], expected), (case['id'], phase, name)
                        if case['sourceFile'] == TARGET and request['fit'] == 'auto' and not ('theme' in request or 'appearance' in request):
                            image = args.output / f"{case['id']}-{phase}.png"
                            saved.locator('svg').screenshot(path=str(image))
                            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
                    pair[phase] = row
                    if phase == 'after':
                        try:
                            validate_pair(pair, case['improve'])
                            def require(condition, message):
                                assert condition, message
                            validate_pair_width_budgets(pair, require, required=case['id'] in ('long-word-A5-auto-8', 'long-word-A5-auto-10'))
                        except AssertionError as error:
                            failures.append(dict(case=case['id'], reason=str(error)))
                if phase == 'after' and not args.target_only:
                    drawing = (args.output / cases['long-word-A4-fixed-8']['before']['svgFile']).read_text()
                    controls, control_inputs = direct_controls(page, args.output, (ROOT / TARGET).read_text(), drawing)
                    width_controls, width_control_inputs = width_budget_controls(
                        page, args.output, (ROOT / TARGET).read_text(), drawing, topology='three-table-branch')
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == baseline
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == baseline_module
    assert all(sha256((ROOT / name).read_bytes()).hexdigest() == checksum for name, checksum in inputs.items())
    result = dict(kind='er-plain-branch-width-comparison', version=versions['after'], baselineVersion=versions['before'],
        coreSHA256=core, moduleSHA256=module,
        baselineCoreSHA256=baseline, baselineModuleSHA256=baseline_module,
        inputSHA256=inputs, browser=environment, strictEnvironment=True,
        conditions=len(rows), targetOnly=args.target_only, passed=not failures and not errors and not network,
        cases=cases, failures=failures, pageErrors=errors, externalRequests=network,
        directControls=controls, directControlInputs=control_inputs,
        widthBudgetControls=width_controls, widthBudgetControlInputs=width_control_inputs)
    write_json(args.output / f'er-plain-branch-width-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(rows), controls=len(controls), passed=result['passed'], failures=failures,
        target={name: dict(before=pair['before']['dimensions'], after=pair['after']['dimensions'],
                          floor=pair['after']['actualSmallestTextPt']) for name, pair in cases.items() if name == 'long-word-A4-auto-8'})), flush=True)
    if not args.record_failure:
        assert result['passed'], failures or errors or network


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--record-failure', action='store_true')
    parser.add_argument('--strict-environment', action='store_true',
                        help='Compatible with the release runner; this check always requires the pinned environment')
    run(parser.parse_args())
