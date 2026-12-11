"""Read final upper-continuation SVGs against RC40 and current separate output.

This focused collector does not authorize release acceptance. It distinguishes
observed finite layouts, required success and exact retained controls.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_evidence_inputs import er_input_hashes
from er_staggered_continuation_cases import TARGET, POLICY, conditions
from er_staggered_continuation_controls import direct_controls, validate_controls
from inspect_er_staggered_branch import MEASURE
from inspect_er_paper_fit import TABLES, actual_floor, same_geometry, semantic_tables
from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
from inspect_er_visibility import PROBE
from inspect_er_plain_branch_width import GEOMETRY
from inspect_er_horizontal_clearance import NAME_BOUNDS
from er_comment_branch_contract import TEXT_FLOORS

BASELINE_CORE = 'a154852bfff740a615efaf53291e77acec2057dfd9d250204b81d63b5f16ef3d'
BASELINE_MODULE = '3cc30daa268edc55043286c8af869dfa9ad7be02f092ae1144b18275e374595c'
BASELINE_SOURCE = '5217d5c3ca6ae482d3d95a35e493c04549756190'
MARK = '[data-zg-er-staggered-continuation]'
STAGGERED = (ROOT / 'tests/browser_er_staggered_geometry.js').read_text()
PAINT = (ROOT / 'tests/browser_er_staggered_paint.js').read_text()


def check_applied(row, request):
    assert row['continuationCount'] == 4 and row['fits'], 'Four complete tables must fit both dimensions'
    assert row['native']['erRankPolicy'] == POLICY and row['native']['erStaggeredApplied']
    assert actual_floor(row) >= request['minFontSizePt'] - .01
    assert row['padding']['complete']
    for field in ('minimumClearancePt', 'minimumTitleClearancePt'):
        assert min(row['padding'][field].values()) >= 1.98, field
    assert not row['branchRoutes']['crossings'] and row['branchRoutes']['horizontalTangents']
    assert not row['routes']['crossingPairs'] and not row['routes']['nodeTraversals']
    assert not row['staggeredGeometry']['traversals'] and not row['staggeredGeometry']['tableContacts']
    assert not row['visibility']['unknown'] and row['visibility']['idsUnique'] and row['visibility']['labelsMapped']
    assert not row['visibility']['captionConflicts']
    assert row['visibility']['markerInkTextContacts'] == row['visibility']['opaqueOccludedInkSamples'] == 0
    for field in ('visibleTextContacts', 'visibleOtherRouteContacts', 'visibleOtherMarkerContacts', 'outsideViewBox'):
        assert row['paintAudit'][field] == 0, field
    assert row['native']['sourceDirection'] == row['native']['selectedDirection'] == 'LR'
    tables = {table['name']: table for table in row['tables']}
    assert set(tables) == {'ACCOUNT', 'LEDGER', 'ARCHIVE', 'REVIEW'}
    hub, upper, lower, terminal = (tables[name]['box'] for name in ('ACCOUNT', 'LEDGER', 'ARCHIVE', 'REVIEW'))
    center = lambda box: box['x'] + box['width'] / 2
    assert center(hub) < min(map(center, (upper, lower)))
    assert center(terminal) > max(map(center, (upper, lower)))
    assert terminal['y'] + terminal['height'] < upper['y']
    assert upper['y'] + upper['height'] < hub['y']
    assert hub['y'] + hub['height'] < lower['y']
    identifier = tables['ACCOUNT']['rows'][1]['cells'][1]
    assert identifier['lines'] == ['organizationidentifierwithoutanylegalwordboundary']
    assert len(row['staggeredGeometry']['paths']) == 3
    assert all(len(path['points']) == 6 for path in row['staggeredGeometry']['paths'])


def validate_pair(pair, case):
    previous, control, after = (pair[phase] for phase in ('previous', 'control', 'after'))
    request = pair['request']
    assert all(row['sourcePreserved'] and not row['broken'] for row in (previous, control, after))
    assert previous['text'] == control['text'] == after['text']
    assert previous['edges'] == control['edges'] == after['edges']
    assert semantic_tables(previous) == semantic_tables(control) == semantic_tables(after)
    assert all(row['native']['sourceDirection'] == after['native']['sourceDirection'] for row in (previous, control))
    if request['fit'] != 'fixed':
        assert actual_floor(after) >= request['minFontSizePt'] - .01, 'Automatic type floor was lost'
    assert not previous['fits'] or after['fits']
    assert not control['fits'] or after['fits']
    # Adding an explicit policy must not alter the default renderer.
    for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'textFloors',
                  'identifierBounds', 'visibility', 'actualSmallestTextPt'):
        assert same_geometry(previous[field], control[field]), 'Default RC40 output changed: ' + field
    if request.get('erRankPolicy') == POLICY:
        assert after['native']['erRankPolicy'] == POLICY
        assert after['native']['erStaggeredApplied'] is (after['continuationCount'] == 4)
    else:
        assert after['continuationCount'] == 0
    if case['expectation'] == 'apply':
        assert after['continuationCount'] == 4, 'Nominated A5 / 10 pt layout was not selected'
    if case['expectation'] == 'retain':
        assert after['continuationCount'] == 0, 'A protected layout was changed'
    if after['continuationCount']:
        check_applied(after, request)
    else:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'textFloors',
                      'identifierBounds', 'visibility', 'actualSmallestTextPt'):
            assert same_geometry(control[field], after[field]), 'Refused request changed preceding output: ' + field
        native = lambda row: {key: value for key, value in row['native'].items()
                              if key not in ('erRankPolicy', 'erStaggeredApplied')}
        assert same_geometry(native(control), native(after)), 'Refused native metadata changed'


def observe(page, context, output, case, phase, source, request, errors):
    row = page.evaluate(MEASURE, dict(source=source, **request))
    assert row['ok'], (case['id'], phase, row['diagnostics'])
    svg = row.pop('svg')
    row.update(page.evaluate(TABLES))
    row.update(row['dimensions'])
    row.update(identifierBounds=page.evaluate(NAME_BOUNDS), textFloors=page.evaluate(TEXT_FLOORS),
               padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES),
               geometry=page.evaluate(GEOMETRY), continuationCount=page.locator(MARK).count())
    row['actualSmallestTextPt'] = actual_floor(row)
    if row['continuationCount']:
        row['staggeredGeometry'] = page.evaluate(STAGGERED)
    row['visibility'] = page.evaluate(PROBE, svg)
    if row['continuationCount']:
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
        row['reopenedContinuationCount'] = saved.locator(MARK).count()
        assert row['reopenedContinuationCount'] == row['continuationCount']
        if row['continuationCount']:
            row['reopenedStaggeredGeometry'] = saved.evaluate(STAGGERED)
            assert same_geometry(row['reopenedStaggeredGeometry'], row['staggeredGeometry'])
            reopened = saved.locator('svg').evaluate('(svg)=>svg.outerHTML')
            row['reopenedPaintAudit'] = page.evaluate(PAINT, reopened)
            assert same_geometry(row['paintAudit'], row['reopenedPaintAudit'])
        if case['sourceFile'] == TARGET and case['id'].startswith('upper-') and request['minFontSizePt'] == 10:
            image = output / f"{case['id']}-{phase}.png"
            saved.locator('svg').screenshot(path=str(image))
            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
    return row


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    rows = conditions()
    if args.target_only:
        rows = [row for row in rows if row['id'] == 'upper-A5-10']
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == BASELINE_CORE
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == BASELINE_MODULE
    inputs = er_input_hashes(ROOT, [row['sourceFile'] for row in rows] + [
        'tests/inspect_er_staggered_continuation.py', 'tests/er_staggered_continuation_cases.py',
        'tests/inspect_er_staggered_branch.py', 'tests/browser_er_staggered_geometry.js',
        'tests/browser_er_staggered_paint.js', 'tests/inspect_er_four_table_fit.py',
        'tests/er_staggered_continuation_controls.py', 'tests/browser_er_staggered_continuation.ts',
        'tests/browser_er_continuation_paint.js', 'tests/browser_er_continuation_ports.js'])
    cases, failures, errors, versions, controls = {}, [], [], {}, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (('previous', args.previous_dist), ('control', args.dist), ('after', args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                for case in rows:
                    source = (ROOT / case['sourceFile']).read_text()
                    request = {key: value for key, value in case.items() if key not in ('id', 'sourceFile', 'expectation')}
                    pair = cases.setdefault(case['id'], dict(source=source, sourceFile=case['sourceFile'],
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request, expectation=case['expectation']))
                    actual_request = ({**request, 'erRankPolicy': 'separate'} if phase != 'after' else request)
                    pair[phase] = observe(page, context, args.output, case, phase, source, actual_request, errors)
                    if phase == 'after':
                        try:
                            validate_pair(pair, case)
                        except (AssertionError, KeyError) as error:
                            failures.append(dict(case=case['id'], reason=str(error)))
                    print(json.dumps(dict(browser=args.browser, phase=phase, case=case['id'],
                        fits=pair[phase]['fits'], continuation=pair[phase]['continuationCount'])), flush=True)
                if phase == 'after' and not args.target_only:
                    target = cases['upper-A5-10']
                    drawing = (args.output / target['control']['svgFile']).read_text()
                    controls = direct_controls(page, args.output, drawing, target['source'], ROOT)
                    failures.extend(validate_controls(controls))
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module
    changed = [name for name, checksum in inputs.items() if sha256((ROOT / name).read_bytes()).hexdigest() != checksum]
    if changed:
        failures.append(dict(phase='collection', reason='Source changed during collection', files=changed))
    result = dict(kind='er-staggered-continuation-comparison', version=versions['after'], baselineVersion=versions['previous'],
        baselineSourceCommit=BASELINE_SOURCE, baselineAccepted=False,
        coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=BASELINE_CORE, baselineModuleSHA256=BASELINE_MODULE,
        inputSHA256=inputs, browser=environment, strictEnvironment=True, conditions=len(rows), targetOnly=args.target_only,
        passed=not failures and not errors and not network, cases=cases, failures=failures, pageErrors=errors,
        externalRequests=network, directControls=controls, completeReleaseAcceptance=False)
    write_json(args.output / f'er-staggered-continuation-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(rows), passed=result['passed'], failures=failures)), flush=True)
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
    run(parser.parse_args())
