"""Verify the compound-key fallback after a plain ER column layout refuses."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_evidence_inputs import er_input_hashes
from inspect_er_cell_padding import MEASURE
from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import TEXT_FLOORS
from inspect_er_horizontal_clearance import NAME_BOUNDS
from inspect_er_plain_branch_width import GEOMETRY
from er_plain_branch_controls import direct_controls
from er_compound_branch_controls import FLOW_SCRIPT, flow_controls

BASELINE_VERSION = '0.1.0-rc.40'
BASELINE_CORE = 'ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3'
BASELINE_MODULE = 'b31cea570bdf1de6d3f3b61f3ed1f0333cf33d05dd00690e58a09af5873c0cce'
TARGET = 'fixtures/rc32-er-cases/branch-keys.mmd'
RENAMED = 'fixtures/rc40-er-compound-branch/renamed-keys.mmd'


def conditions():
    rows = []
    for name, path in (('compound', TARGET), ('renamed', RENAMED)):
        for paper in ('A4', 'A5'):
            for fit, floor in (('auto', 8), ('auto', 10), ('fixed', 8)):
                rows.append(dict(id=f'{name}-{paper}-{fit}-{floor}', sourceFile=path, paper=paper,
                                 fit=fit, orientation='preserve', minFontSizePt=floor,
                                 improve=paper == 'A5' and fit == 'auto'))
        for label, extra in (
            ('appearance', {'appearance': {'paddingPt': 12}}),
            ('required-padding', {'theme': {'schemaVersion': 1, 'id': 'compound-branch-protected',
                'version': '1', 'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}}),
            ('auto-direction', {'orientation': 'auto'}),
        ):
            row = dict(id=f'{name}-{label}', sourceFile=path, paper='A5', fit='auto',
                       orientation='preserve', minFontSizePt=8, improve=False)
            row.update(extra)
            rows.append(row)
    for name, path in (
        ('ordinary', 'fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd'),
        ('mirrored', 'fixtures/rc32-er-cases/branch-rl.mmd'),
        ('long-word', 'fixtures/rc32-er-cases/branch-unbroken-control.mmd'),
        ('comments', 'fixtures/rc33-er-cases/four-table-comments.mmd'),
        ('heavy-rule', 'fixtures/rc32-er-cases/branch-heavy-rule-control.mmd'),
        ('continuation', 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd'),
        ('extreme-chain', 'fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd'),
    ):
        for paper in ('A4', 'A5'):
            rows.append(dict(id=f'{name}-{paper}', sourceFile=path, paper=paper, fit='auto',
                             orientation='preserve', minFontSizePt=8, improve=False))
    return rows


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def validate_pair(pair, improved):
    from er_compound_branch_receipts import validate_compound_branch_geometry
    before, after, request = pair['before'], pair['after'], pair['request']
    inspect_pair(before, after, pair['sourceFile'], fixed=request['fit'] == 'fixed')
    assert before['sourcePreserved'] and after['sourcePreserved']
    assert after['native']['sourceDirection'] == before['native']['sourceDirection']
    assert actual_floor(after) >= request['minFontSizePt'] - .01
    assert not after['visibility']['unknown']
    assert after['visibility']['idsUnique'] and after['visibility']['labelsMapped']
    for field in ('markerInkTextContacts', 'opaqueOccludedInkSamples'):
        assert after['visibility'][field] <= before['visibility'][field]
    assert len(after['visibility']['captionConflicts']) <= len(before['visibility']['captionConflicts'])
    assert len(after['visibility']['markers']) == len(before['visibility']['markers'])
    for a, b in zip(before['visibility']['markers'], after['visibility']['markers']):
        for key in ('edgeId', 'side', 'markerClass', 'definition', 'units', 'refX', 'refY'):
            assert same_geometry(a[key], b[key]), ('marker', key)
        assert same_geometry([x['paint'] for x in a['parts']], [x['paint'] for x in b['parts']])
    if improved:
        validate_compound_branch_geometry(before, after, require, floor=request['minFontSizePt'])
    else:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'plainBranchCount'):
            assert same_geometry(before[field], after[field]), 'Protected drawing changed: ' + field


def expected_runtime_version(phase, candidate):
    """Bind the saved checkpoint and current build to their own releases."""
    require(phase in ('before', 'after'), 'Unexpected compound branch comparison phase')
    return BASELINE_VERSION if phase == 'before' else candidate


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    rows = conditions()
    if args.target_only:
        rows = [row for row in rows if row['improve']]
    baseline = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    baseline_module = sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest()
    assert (baseline, baseline_module) == (BASELINE_CORE, BASELINE_MODULE)
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    inputs = er_input_hashes(ROOT, [row['sourceFile'] for row in rows])
    for path in ('tests/inspect_er_compound_branch.py', 'tests/inspect_er_plain_branch_width.py',
                 'tests/inspect_er_four_table_fit.py', 'scripts/er_compound_branch_receipts.py',
                 'tests/er_plain_branch_controls.py', 'tests/browser_er_compound_branch.ts',
                 'tests/er_compound_branch_controls.py'):
        inputs[path] = sha256((ROOT / path).read_bytes()).hexdigest()
    candidate_version = json.loads((ROOT / 'package.json').read_text())['version']
    cases, failures, errors, versions, controls, control_inputs, flow, flow_inputs = {}, [], [], {}, {}, {}, {}, {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                expected = expected_runtime_version(phase, candidate_version)
                require(versions[phase] == expected,
                        f"Compound branch {phase} runtime {versions[phase]!r} differs from {expected!r}")
                for case in rows:
                    source = (ROOT / case['sourceFile']).read_text()
                    request = {k: v for k, v in case.items() if k not in ('id', 'sourceFile', 'improve')}
                    pair = cases.setdefault(case['id'], dict(source=source, sourceFile=case['sourceFile'],
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request))
                    row = page.evaluate(MEASURE, dict(source=source, **request))
                    assert row['ok'], (case['id'], phase, row['diagnostics'])
                    svg = row.pop('svg')
                    row.update(page.evaluate(TABLES))
                    row.update(row['dimensions'])
                    row.update(identifierBounds=page.evaluate(NAME_BOUNDS), textFloors=page.evaluate(TEXT_FLOORS))
                    row.update(padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES),
                        geometry=page.evaluate(GEOMETRY), visibility=page.evaluate(PROBE, svg),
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
                        if case['sourceFile'] in (TARGET, RENAMED) and request['fit'] == 'auto' and not ('theme' in request or 'appearance' in request):
                            image = args.output / f"{case['id']}-{phase}.png"
                            saved.locator('svg').screenshot(path=str(image))
                            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
                    pair[phase] = row
                    if phase == 'after':
                        try:
                            validate_pair(pair, case['improve'])
                        except AssertionError as error:
                            failures.append(dict(case=case['id'], reason=str(error)))
                if phase == 'after' and not args.target_only:
                    drawing = (args.output / cases['compound-A5-fixed-8']['before']['svgFile']).read_text()
                    controls, control_inputs = direct_controls(page, args.output, (ROOT / TARGET).read_text(), drawing,
                        probe_entry='tests/browser_er_compound_branch.ts', probe_name='ZugumiErCompoundBranchProbe',
                        paper='A5', cardinality_from='OPERATOR |o..o{ AUDIT_EVENT', cardinality_to='OPERATOR ||..o{ AUDIT_EVENT')
                    flow = flow_controls(page, args.output, (ROOT / TARGET).read_text(), drawing)
                    script_source = args.output / 'compound-flow-control-source.py'
                    script_source.write_bytes((ROOT / 'tests/er_compound_branch_controls.py').read_bytes())
                    flow_inputs = {key: control_inputs[key] for key in
                                   ('sourceSHA256', 'rawSVGFile', 'rawSVGSHA256', 'probeFile', 'probeSHA256')}
                    flow_inputs.update(scriptSourceFile=script_source.name,
                        scriptSourceSHA256=sha256(script_source.read_bytes()).hexdigest(),
                        parameters=dict(paperName='A5', probeName='ZugumiErCompoundBranchFlowProbe',
                                        probeEntry='tests/browser_er_compound_branch.ts'))
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == baseline
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == baseline_module
    assert all(sha256((ROOT / name).read_bytes()).hexdigest() == checksum for name, checksum in inputs.items())
    result = dict(kind='er-compound-branch-comparison', version=versions['after'], baselineVersion=versions['before'],
        coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=baseline, baselineModuleSHA256=baseline_module,
        inputSHA256=inputs, browser=environment, strictEnvironment=True, conditions=len(rows),
        targetOnly=args.target_only, passed=not failures and not errors and not network,
        cases=cases, failures=failures, pageErrors=errors, externalRequests=network,
        directControls=controls, directControlInputs=control_inputs,
        flowControls=flow, flowInputs=flow_inputs, flowScriptSHA256=sha256(FLOW_SCRIPT.encode()).hexdigest())
    write_json(args.output / f'er-compound-branch-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(rows), controls=len(controls), passed=result['passed'], failures=failures,
        targets={name: dict(before=pair['before']['dimensions'], after=pair['after']['dimensions'],
                           floor=pair['after']['actualSmallestTextPt']) for name, pair in cases.items() if '-A5-auto-' in name})), flush=True)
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
    parser.add_argument('--strict-environment', action='store_true')
    run(parser.parse_args())
