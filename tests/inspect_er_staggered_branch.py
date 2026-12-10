"""Compare explicit staggered LR records with accepted RC39 and current separate output."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_evidence_inputs import er_input_hashes
from er_staggered_branch_cases import TARGET, conditions
from er_staggered_branch_controls import direct_controls
from inspect_er_cell_padding import MEASURE as BASE_MEASURE
from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
from inspect_er_paper_fit import TABLES, actual_floor, same_geometry, semantic_tables
from inspect_er_visibility import PROBE
from inspect_er_plain_branch_width import GEOMETRY
from inspect_er_horizontal_clearance import NAME_BOUNDS
from er_comment_branch_contract import TEXT_FLOORS

BASELINE_CORE = '9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2'
BASELINE_MODULE = 'f0aac092d311941db3ac13d764595e7d9c1bde19bcee1a7b0297760811a353bd'
BASELINE_VERSION = '0.1.0-rc.39'
MEASURE = BASE_MEASURE.replace('minFontSizePt,appearance,theme', 'minFontSizePt,erRankPolicy,appearance,theme').replace(
    'paperFit:fit,minFontSizePt,appearance', 'paperFit:fit,minFontSizePt,erRankPolicy,appearance')
assert 'paperFit:fit,minFontSizePt,erRankPolicy' in MEASURE
STAGGERED = (ROOT / 'tests/browser_er_staggered_geometry.js').read_text()
PAINT = (ROOT / 'tests/browser_er_staggered_paint.js').read_text()


def validate_pair(pair, case):
    before, control, after = (pair[phase] for phase in ('before', 'candidateControl', 'after'))
    request = pair['request']
    assert all(row['sourcePreserved'] and not row['broken'] for row in (before, control, after))
    assert before['text'] == control['text'] == after['text']
    assert before['edges'] == control['edges'] == after['edges']
    assert semantic_tables(before) == semantic_tables(control) == semantic_tables(after)
    assert before['native']['sourceDirection'] == control['native']['sourceDirection'] == after['native']['sourceDirection']
    assert after['native']['selectedDirection'] == control['native']['selectedDirection']
    assert actual_floor(after) >= request['minFontSizePt'] - .01
    assert not before['fits'] or after['fits']
    assert not control['fits'] or after['fits']
    count = after['staggeredBranchCount']
    if request.get('erRankPolicy') == 'staggered':
        assert after['native']['erRankPolicy'] == 'staggered'
        assert after['native']['erStaggeredApplied'] is (count == 3)
    else:
        assert 'erRankPolicy' not in after['native'] and 'erStaggeredApplied' not in after['native']
    applied = case['improve'] or (case['id'].startswith('long-word-scale-') and count == 3)
    if applied:
        assert count == 3 and after['fits']
        assert not before['fits'] or actual_floor(before) < actual_floor(after) - .01
        assert after['padding']['complete']
        for field in ('minimumClearancePt', 'minimumTitleClearancePt'):
            assert min(after['padding'][field].values()) >= 1.98, field
        assert not after['branchRoutes']['crossings'] and after['branchRoutes']['horizontalTangents']
        assert not after['routes']['crossingPairs'] and not after['routes']['nodeTraversals']
        assert not after['staggeredGeometry']['traversals'] and not after['staggeredGeometry']['tableContacts']
        assert not after['visibility']['unknown'] and after['visibility']['idsUnique'] and after['visibility']['labelsMapped']
        assert not after['visibility']['captionConflicts']
        assert after['visibility']['markerInkTextContacts'] == 0 and after['visibility']['opaqueOccludedInkSamples'] == 0
        for field in ('visibleTextContacts', 'visibleOtherRouteContacts', 'visibleOtherMarkerContacts', 'outsideViewBox'):
            assert after['paintAudit'][field] == 0, field
        tables = {table['name']: table for table in after['tables']}
        assert set(tables) == {'OPERATOR', 'AUDIT_EVENT', 'DOCUMENT'}
        hub, upper, lower = (tables[name]['box'] for name in ('OPERATOR', 'AUDIT_EVENT', 'DOCUMENT'))
        assert hub['x'] + hub['width'] / 2 < min(box['x'] + box['width'] / 2 for box in (upper, lower))
        assert upper['y'] + upper['height'] < hub['y'] and hub['y'] + hub['height'] < lower['y']
        identifier = tables['OPERATOR']['rows'][1]['cells'][1]
        assert identifier['lines'] == ['UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS']
    else:
        assert count == 0
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'textFloors',
                      'identifierBounds', 'visibility', 'actualSmallestTextPt'):
            assert same_geometry(control[field], after[field]), 'Protected current drawing changed: ' + field
        native = lambda row: {key: value for key, value in row['native'].items() if key not in ('erRankPolicy', 'erStaggeredApplied')}
        assert same_geometry(native(control), native(after)), 'Protected native metadata changed'


def observe(page, context, output, case, phase, source, request, errors):
    row = page.evaluate(MEASURE, dict(source=source, **request))
    assert row['ok'], (case['id'], phase, row['diagnostics'])
    svg = row.pop('svg')
    row.update(page.evaluate(TABLES))
    row.update(row['dimensions'])
    row.update(identifierBounds=page.evaluate(NAME_BOUNDS), textFloors=page.evaluate(TEXT_FLOORS),
        padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES), geometry=page.evaluate(GEOMETRY),
        staggeredBranchCount=page.locator('[data-zg-er-staggered-branch]').count())
    row['actualSmallestTextPt'] = actual_floor(row)
    if row['staggeredBranchCount']:
        row['staggeredGeometry'] = page.evaluate(STAGGERED)
    row['visibility'] = page.evaluate(PROBE, svg)
    if row['staggeredBranchCount']:
        row['paintAudit'] = page.evaluate(PAINT, svg)
    path = output / 'svg' / f"{case['id']}-{phase}.svg"
    path.write_text(svg)
    row.update(sourceFile=case['sourceFile'], sourceSHA256=sha256(source.encode()).hexdigest(), request=request,
               svgFile=path.relative_to(output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
    with context.new_page() as saved:
        saved.on('pageerror', lambda error: errors.append(str(error)))
        saved.goto(path.resolve().as_uri())
        saved.evaluate('document.fonts.ready')
        for field, script, expected in (
            ('Tables', TABLES, {key: row[key] for key in ('coordinateSpace', 'tables', 'captions')}),
            ('Padding', PADDING, row['padding']), ('BranchRoutes', BRANCH_ROUTES, row['branchRoutes']),
            ('Geometry', GEOMETRY, row['geometry']), ('Identifiers', NAME_BOUNDS, row['identifierBounds']),
            ('TextFloors', TEXT_FLOORS, row['textFloors'])):
            row['reopened' + field] = saved.evaluate(script)
            assert same_geometry(row['reopened' + field], expected), (case['id'], phase, 'reopened', field)
        row['reopenedStaggeredBranchCount'] = saved.locator('[data-zg-er-staggered-branch]').count()
        assert row['reopenedStaggeredBranchCount'] == row['staggeredBranchCount']
        if row['staggeredBranchCount']:
            row['reopenedStaggeredGeometry'] = saved.evaluate(STAGGERED)
            assert same_geometry(row['reopenedStaggeredGeometry'], row['staggeredGeometry'])
            reopened = saved.locator('svg').evaluate('(svg)=>svg.outerHTML')
            row['reopenedPaintAudit'] = page.evaluate(PAINT, reopened)
            assert same_geometry(row['paintAudit'], row['reopenedPaintAudit'])
        if case['sourceFile'] == TARGET and request['fit'] == 'auto' and not ('theme' in request or 'appearance' in request):
            image = output / f"{case['id']}-{phase}.png"
            saved.locator('svg').screenshot(path=str(image))
            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
    return row


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    rows = conditions()
    if args.target_only:
        rows = [row for row in rows if row['improve']]
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == BASELINE_CORE
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == BASELINE_MODULE
    inputs = er_input_hashes(ROOT, [row['sourceFile'] for row in rows])
    for name in ('tests/inspect_er_staggered_branch.py', 'tests/er_staggered_branch_cases.py',
        'tests/er_staggered_branch_controls.py', 'tests/browser_er_staggered_branch.ts',
        'tests/browser_er_staggered_geometry.js', 'tests/browser_er_staggered_paint.js',
        'scripts/er_staggered_branch_receipts.py', 'tests/inspect_er_four_table_fit.py'):
        inputs[name] = sha256((ROOT / name).read_bytes()).hexdigest()
    cases, failures, errors, versions, controls, control_inputs = {}, [], [], {}, {}, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (('before', args.previous_dist), ('candidateControl', args.dist), ('after', args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                assert versions[phase] == (BASELINE_VERSION if phase == 'before' else json.loads((ROOT / 'package.json').read_text())['version'])
                for case in rows:
                    source = (ROOT / case['sourceFile']).read_text()
                    request = {key: value for key, value in case.items() if key not in ('id', 'sourceFile', 'improve')}
                    pair = cases.setdefault(case['id'], dict(source=source, sourceFile=case['sourceFile'],
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request))
                    actual_request = ({key: value for key, value in request.items() if key != 'erRankPolicy'} if phase == 'before' else
                        {**request, 'erRankPolicy': 'separate'} if phase == 'candidateControl' else request)
                    pair[phase] = observe(page, context, args.output, case, phase, source, actual_request, errors)
                    if phase == 'after':
                        try:
                            validate_pair(pair, case)
                        except AssertionError as error:
                            failures.append(dict(case=case['id'], reason=str(error)))
                    print(json.dumps(dict(browser=args.browser, phase=phase, case=case['id'],
                        fits=pair[phase]['fits'], staggered=pair[phase]['staggeredBranchCount'])), flush=True)
                if phase == 'after' and not args.target_only:
                    direct_inputs = {}
                    for floor, key in ((8, 'long-word-A5-auto-8'), (9, 'long-word-fixed'), (10, 'long-word-A5-auto-10')):
                        row = cases[key]['candidateControl']
                        direct_inputs[floor] = ((args.output / row['svgFile']).read_text(), cases[key]['source'], row)
                    controls, control_inputs = direct_controls(page, args.output, direct_inputs, ROOT)
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == BASELINE_CORE
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == BASELINE_MODULE
    changed_inputs = [name for name, checksum in inputs.items()
                      if sha256((ROOT / name).read_bytes()).hexdigest() != checksum]
    if changed_inputs:
        failures.append(dict(phase='collection', reason='Source changed during collection', files=changed_inputs))
    result = dict(kind='er-staggered-branch-comparison', version=versions['after'], baselineVersion=versions['before'],
        coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=BASELINE_CORE, baselineModuleSHA256=BASELINE_MODULE,
        inputSHA256=inputs, browser=environment, strictEnvironment=True, conditions=len(rows), targetOnly=args.target_only,
        passed=not failures and not errors and not network, cases=cases, failures=failures, pageErrors=errors,
        externalRequests=network, directControls=controls, directControlInputs=control_inputs)
    write_json(args.output / f'er-staggered-branch-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(rows), controls=len(controls), passed=result['passed'], failures=failures)), flush=True)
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
    parser.add_argument('--strict-environment', action='store_true', help='This check always uses the pinned environment')
    run(parser.parse_args())
