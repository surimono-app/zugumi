"""Show that optional ER width explanations preserve the starting candidate's drawing.

This comparison is intentionally against the implementation session's starting
renderer, not an older release that still needs the existing layout repairs.
Only the new native-trial erWidthBudget metadata may differ. Saved SVGs preserve
all source text, paint, marker definitions and geometry; their comparison removes
generated ID spelling and only provably straight monotone cubic controls.
"""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'),
               str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from er_comment_branch_contract import TEXT_FLOORS
from er_evidence_inputs import er_input_hashes
from er_layout_width_budget_receipts import validate_pair_width_budgets
from inspect_er_cell_padding import MEASURE
from inspect_er_paper_fit import TABLES, actual_floor, same_geometry
from inspect_er_plain_branch_width import GEOMETRY
from verify_rc17 import canonical_note_path
from verify_rc24 import canonical_svg_signature


BASELINE_SOURCE = '8889bc74dd5bc28b7e9450afcea50c90b39f2580'
BASELINE_OUTPUTS = {
    'zugumi.js': '95922f382a667dfacc1d77198f6bae397e4bfc0d16eafbbbabfda8cced005160',
    'index.js': '741394f3d0a32275efcefd9d2a3f4282f8fb48dce3b8e57b462d2e43ada42019',
    'beautiful-1.1.3.js': '42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8',
    'surimono-bridge.js': '0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5',
}
TARGETS = {
    'branch': 'fixtures/rc32-er-cases/branch-unbroken-control.mmd',
    'continuation': 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd',
}


def digest(value):
    return sha256(value.encode()).hexdigest()


def json_digest(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False))


def canonical_er_svg(raw):
    """Keep complete SVG identity while removing proven no-op random controls."""
    root = ET.fromstring(raw)
    for element in root.iter():
        if element.tag.rsplit('}', 1)[-1] != 'path':
            continue
        path = canonical_note_path(element.get('d'))
        if isinstance(path, list):
            element.set('d', json.dumps(path, separators=(',', ':'), allow_nan=False))
    return canonical_svg_signature(ET.tostring(root, encoding='unicode'))


def without_width_budget(native):
    value = deepcopy(native)
    for trial in value.get('trials', []):
        trial.pop('erWidthBudget', None)
    return value


def conditions():
    rows = []
    for topology, path in TARGETS.items():
        for paper in ('A4', 'A5'):
            for floor in (8, 10):
                for fit in ('auto', 'fixed'):
                    rows.append(dict(id=f'{topology}-{paper}-{fit}-{floor}', sourceFile=path,
                        request=dict(paper=paper, fit=fit, orientation='preserve', minFontSizePt=floor),
                        requireBudget=paper == 'A5' and fit == 'auto'))
                for scale in (.75, 1.25):
                    rows.append(dict(id=f'{topology}-{paper}-scale-{scale}-{floor}', sourceFile=path,
                        request=dict(paper=paper, fit='auto', orientation='preserve',
                                     minFontSizePt=floor, plannedScale=scale), requireBudget=False))
        protected = (
            ('padding', dict(appearance=dict(paddingPt=12))),
            ('required-padding', dict(theme=dict(schemaVersion=1, id='width-budget-protected',
                version='1', sizes=dict(paddingPt=12), requiredProperties=['sizes.paddingPt']))),
            ('auto-direction', dict(orientation='auto')),
        )
        for name, extra in protected:
            rows.append(dict(id=f'{topology}-{name}', sourceFile=path,
                request=dict(paper='A5', fit='auto', minFontSizePt=8, orientation='preserve') | extra,
                requireBudget=False, forbidBudget=True))
    controls = (
        ('branch-reverse', 'fixtures/rc32-er-cases/branch-rl.mmd'),
        ('branch-styled', 'fixtures/rc32-er-cases/branch-styled.mmd'),
        ('branch-comment', 'fixtures/rc36-er-cases/unbroken-lr.mmd'),
        ('continuation-reverse', 'fixtures/rc33-er-cases/four-table-rl.mmd'),
        ('continuation-styled', 'fixtures/rc33-er-cases/four-table-styled.mmd'),
        ('continuation-comment', 'fixtures/rc33-er-cases/four-table-comments.mmd'),
    )
    for name, path in controls:
        for paper in ('A4', 'A5'):
            rows.append(dict(id=f'{name}-{paper}', sourceFile=path,
                request=dict(paper=paper, fit='auto', orientation='preserve', minFontSizePt=8),
                requireBudget=False))
    return rows


EQUIVALENT_FIELDS = (
    'ok', 'sourcePreserved', 'fits', 'diagnostics', 'dimensions', 'edges',
    'broken', 'text', 'routes', 'coordinateSpace', 'tables', 'captions',
    'textFloors', 'actualSmallestTextPt',
)


def validate_pair(pair, require):
    before, after = pair['before'], pair['after']
    require(before['ok'] and after['ok'] and before['sourcePreserved']
            and after['sourcePreserved'] and not before['broken'] and not after['broken'],
            'Starting-candidate comparison lost source or marker references')
    for field in EQUIVALENT_FIELDS:
        require(same_geometry(before[field], after[field]), 'Observable output changed: ' + field)
    require(same_geometry(without_width_budget(before['native']), without_width_budget(after['native'])),
            'Existing native trial metadata changed')
    require(before['canonicalSVGSHA256'] == after['canonicalSVGSHA256'],
            'Final SVG text, paint, ownership or geometry changed')
    for phase in ('before', 'after'):
        row = pair[phase]
        require(row['liveGeometrySHA256'] == row['reopenedGeometrySHA256']
                and row['reopenedTablesMatch'] and row['reopenedTextFloorsMatch'],
                'Saved SVG does not reproduce its live measurement')
    require(all('erWidthBudget' not in trial for trial in before['native'].get('trials', [])),
            'The starting-candidate baseline unexpectedly contains width budgets')
    budgets = validate_pair_width_budgets(pair, require, required=pair['requireBudget'])
    require(not pair.get('forbidBudget') or not budgets, 'A protected option received a width budget')
    return len(budgets)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    rows = conditions()
    require(len(rows) == 50 and len({row['id'] for row in rows}) == 50, 'Public condition inventory differs')
    if args.case:
        rows = [row for row in rows if row['id'] in args.case]
        require(len(rows) == len(set(args.case)), 'Unknown or duplicate selected condition')
    before_outputs = {name: sha256((args.previous_dist / name).read_bytes()).hexdigest() for name in BASELINE_OUTPUTS}
    require(before_outputs == BASELINE_OUTPUTS, 'Expected all four unchanged starting-candidate JavaScript files')
    after_outputs = {name: sha256((args.dist / name).read_bytes()).hexdigest() for name in BASELINE_OUTPUTS}
    inputs = er_input_hashes(ROOT, [row['sourceFile'] for row in rows] +
                             ['tests/inspect_er_layout_width_budget_public.py'])
    cases, failures, errors, versions = {}, [], [], {}
    budget_count = 0
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                require(versions[phase] == '0.1.0-rc.40', 'Unexpected source version')
                for condition in rows:
                    key = condition['id']
                    source = (ROOT / condition['sourceFile']).read_text()
                    pair = cases.setdefault(key, dict(condition, source=source, sourceSHA256=digest(source)))
                    row = page.evaluate(MEASURE, dict(source=source, **condition['request']))
                    require(row['ok'], key + ': render failed')
                    row.pop('elapsedMs', None)
                    raw = row.pop('svg')
                    row.update(page.evaluate(TABLES))
                    row['textFloors'] = page.evaluate(TEXT_FLOORS)
                    row['actualSmallestTextPt'] = actual_floor(row)
                    live_geometry = page.evaluate(GEOMETRY)
                    path = args.output / 'svg' / f'{key}-{phase}.svg'
                    path.write_text(raw)
                    row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(raw),
                        canonicalSVGSHA256=json_digest(canonical_er_svg(raw)),
                        liveGeometrySHA256=json_digest(live_geometry))
                    with context.new_page() as reopened:
                        reopened.on('pageerror', lambda error: errors.append(str(error)))
                        reopened.goto(path.resolve().as_uri())
                        reopened.evaluate('document.fonts.ready')
                        saved_geometry = reopened.evaluate(GEOMETRY)
                        row.update(reopenedGeometrySHA256=json_digest(saved_geometry),
                            reopenedTablesMatch=same_geometry(reopened.evaluate(TABLES),
                                {field: row[field] for field in ('coordinateSpace', 'tables', 'captions')}),
                            reopenedTextFloorsMatch=same_geometry(reopened.evaluate(TEXT_FLOORS), row['textFloors']))
                    pair[phase] = row
                    if phase == 'after':
                        try:
                            budget_count += validate_pair(pair, require)
                        except (AssertionError, ValueError) as error:
                            failures.append(dict(case=key, reason=str(error)))
                print(json.dumps(dict(browser=args.browser, phase=phase, conditions=len(rows))), flush=True)
    require(all(sha256((args.previous_dist / name).read_bytes()).hexdigest() == checksum
                for name, checksum in before_outputs.items()), 'Starting-candidate inputs changed during execution')
    require(all(sha256((args.dist / name).read_bytes()).hexdigest() == checksum
                for name, checksum in after_outputs.items()), 'Candidate inputs changed during execution')
    require(all(sha256((ROOT / name).read_bytes()).hexdigest() == checksum
                for name, checksum in inputs.items()), 'Source or measurement code changed during execution')
    result = dict(kind='er-width-budget-public-equivalence', version=versions['after'],
        baselineVersion=versions['before'], baselineSourceCommit=BASELINE_SOURCE,
        coreSHA256=after_outputs['zugumi.js'], moduleSHA256=after_outputs['index.js'],
        baselineCoreSHA256=before_outputs['zugumi.js'], baselineModuleSHA256=before_outputs['index.js'],
        candidateJavaScriptSHA256=after_outputs, baselineJavaScriptSHA256=before_outputs,
        inputSHA256=inputs, browser=environment, strictEnvironment=True,
        conditions=len(rows), targetOnly=bool(args.case), savedSVGs=len(rows) * 2,
        reopenedSVGs=len(rows) * 2, widthBudgets=budget_count,
        passed=not failures and not errors and not network, cases=cases, failures=failures,
        pageErrors=errors, externalRequests=network,
        normalization='Generated IDs and their references; only proven straight monotone cubic path controls; known inherited Japanese host language. No source text, paint, ownership or other geometry is removed.')
    write_json(args.output / f'er-width-budget-public-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(rows), savedSVGs=len(rows) * 2,
        widthBudgets=budget_count, passed=result['passed'], failures=failures)), flush=True)
    if not args.record_failure:
        require(result['passed'], str(failures or errors or network))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', action='append')
    parser.add_argument('--record-failure', action='store_true')
    parser.add_argument('--strict-environment', action='store_true',
                        help='Accepted for runner compatibility; pinned environment is always required')
    run(parser.parse_args())
