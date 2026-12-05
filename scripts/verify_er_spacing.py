"""Reject ER clearance receipts that do not preserve readable, attached records."""

from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys

from browser_env import ROOT
from verify_rc17 import require, validate_environment
from verify_rc20 import contained_file
from verify_rc21 import validate_er_record_pair, er_cell_issues, saved_er
from verify_rc22 import validate_visibility_observation, validate_visibility_svg, validate_pixel_proof, validate_parallel_association

sys.path.insert(0, str(ROOT / 'tests'))
from inspect_er_spacing import BASE_CORE, MIN_CLEARANCE_PT, MEASURE, TABLES, SPACING, manuscripts
from inspect_saved_er_paper_fit import compare_measurements


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def number(value):
    return type(value) in (int, float) and isfinite(value)


def valid_box(box, label):
    require(set(box) == {'x', 'y', 'width', 'height'} and all(number(x) for x in box.values())
            and box['width'] >= 0 and box['height'] >= 0, label + ': finite box')
    return box


def spacing_metrics(observation, label='ER spacing'):
    require(observation['units'] == 'css-px-at-intrinsic-svg-size'
            and observation['pointPerPixel'] == .75, label + ': physical coordinate unit')
    require(observation['tables'], label + ': missing tables')
    metrics = []
    for table in observation['tables']:
        outer = valid_box(table['box'], label)
        require(number(table['outerStroke']) and table['outerStroke'] > 0, label + ': outer ink width')
        for row in table['rows']:
            row_box = valid_box(row['box'], label)
            y = row_box['y'] + row_box['height'] / 2
            raw = [(outer['x'], table['outerStroke']), (outer['x'] + outer['width'], table['outerStroke'])]
            for rule in table['rules']:
                box = valid_box(rule['box'], label)
                require(number(rule['stroke']) and rule['stroke'] > 0, label + ': painted rule')
                if box['width'] < .1 and box['height'] > 2 and box['y'] <= y <= box['y'] + box['height']:
                    raw.append((box['x'], rule['stroke']))
            boundaries = []
            for position, stroke in sorted(raw):
                if boundaries and abs(position - boundaries[-1][0]) < .01:
                    boundaries[-1] = (boundaries[-1][0], max(stroke, boundaries[-1][1]))
                else:
                    boundaries.append((position, stroke))
            require(len(boundaries) >= 2, label + ': missing painted columns')
            for cell in row['cells']:
                box = valid_box(cell['box'], label)
                if not cell['text'].strip():
                    continue
                center = box['x'] + box['width'] / 2
                left = [x for x in boundaries if x[0] <= center]
                right = [x for x in boundaries if x[0] > center]
                require(left and right, label + ': text center outside its table')
                l, r = left[-1], right[0]
                metrics.append(dict(table=table['name'], row=row['index'], kind=cell['kind'], text=cell['text'],
                                    leftPt=(box['x'] - l[0] - l[1] / 2) * .75,
                                    rightPt=(r[0] - r[1] / 2 - box['x'] - box['width']) * .75))
    require(metrics, label + ': empty text measurement')
    return metrics


def spacing_failures(observation, minimum=MIN_CLEARANCE_PT, label='ER spacing'):
    return [row for row in spacing_metrics(observation, label)
            if min(row['leftPt'], row['rightPt']) < minimum - .025]


def relation_bindings(observation, label='ER relations'):
    # Native classic ER paths stop 6.25 CSS px before the table so the marker
    # has space. Permit its observed 0.05 px rounding, not a detached path.
    relations = observation['relations']
    require(len(relations) == 2 and len({row['id'] for row in relations}) == 2,
            label + ': exact two distinct relationships')
    names = {row['name'] for row in observation['tables']}
    result = []
    for row in relations:
        for key in ('start', 'end'):
            end = row[key]
            require(end['table'] in names and number(end['distance']) and 0 <= end['distance'] <= 6.3,
                    label + ': disconnected endpoint')
        require(row['start']['table'] != row['end']['table'], label + ': collapsed relationship')
        result.append((row['id'], row['start']['table'], row['end']['table']))
    return sorted(result)


def check_saved(path, row, source, label):
    artwork = contained_file(path.parent, row['svgFile'], label)
    require(digest(artwork) == row['svgSHA256'], label + ': changed SVG bytes')
    saved_er(path, row, source, label)
    require(not er_cell_issues(row['reopened'], label + ' reopened'), label + ': saved record association')
    for field in ('tables', 'captions'):
        compare_measurements(row[field], row['reopened'][field], label + ': reopened ' + field)
    actual, reopened = spacing_metrics(row['spacing'], label), spacing_metrics(row['reopened']['spacing'], label)
    require(len(actual) == len(reopened), label + ': reopened text count')
    for a, b in zip(actual, reopened):
        require(all(a[k] == b[k] for k in ('table', 'row', 'kind', 'text')),
                label + ': reopened text ownership')
        require(max(abs(a[k] - b[k]) for k in ('leftPt', 'rightPt')) < .05,
                label + ': reopened physical clearance differs')
    require(relation_bindings(row['spacing'], label) == relation_bindings(row['reopened']['spacing'], label),
            label + ': reopened relationship endpoints')
    if 'pngFile' in row:
        require(digest(contained_file(path.parent, row['pngFile'], label)) == row['pngSHA256'], label + ': changed screenshot')


def check(path, core, engine, release='0.1.0-rc.23'):
    path = Path(path)
    record = json.loads(path.read_text())
    require(record['release'] == release and record['beforeRelease'] == '0.1.0-rc.22'
            and record['coreSHA256'] == core and record['beforeSHA256'] == BASE_CORE, 'ER spacing: release/core')
    validate_environment(record['environment'], engine)
    require(record['strictEnvironment'] and record['externalRequests'] == record['pageErrors'] == [], 'ER spacing: offline pinned run')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_er_spacing.py')
            and record['measurementSHA256'] == sha256((MEASURE + '\n' + TABLES + '\n' + SPACING).encode()).hexdigest(),
            'ER spacing: current producer')
    require(record['visibilityProbeSHA256'] == digest(ROOT / 'tests/browser_er_visibility.js')
            and record['visibilityHelperSHA256'] == digest(ROOT / 'tests/inspect_er_visibility.py'),
            'ER spacing: actual visibility observer')
    require(record['measurementModulesSHA256'] == {n:digest(ROOT/n) for n in (
        'tests/inspect_native_orientation.py', 'tests/inspect_orientation_routes.py', 'tests/inspect_er_paper_fit.py')},
        'ER spacing: measurement dependencies')
    require(record['minimumHorizontalClearancePt'] == MIN_CLEARANCE_PT, 'ER spacing: weakened clearance target')
    specs = {x['id']: x for x in manuscripts()}
    require(record['sourceInventory'] == [dict(id=x['id'],sourceFile=x['sourceFile'],sourceSHA256=sha256(x['source'].encode()).hexdigest(),
                expectReflow=x['expectReflow'],expectA5Fit=x['expectA5Fit']) for x in specs.values()], 'ER spacing: exact authored source inventory')
    expected = {id_ + '-' + paper + '-' + fit: (id_, paper, fit) for id_ in specs
                for paper, fit in [('A4', 'auto'), ('A5', 'auto'), ('A5', 'fixed')]}
    require(set(record['cases']) == set(expected), 'ER spacing: exact paper/fit cases')
    results, fixes = {}, []
    for key, pair in record['cases'].items():
        id_, paper, fit = expected[key]
        spec, before, after = specs[id_], pair['before'], pair['after']
        validate_er_record_pair(before, after, key, fixed=fit == 'fixed')
        for phase, row in pair.items():
            require(row['sourceFile'] == spec['sourceFile'] and row['sourceSHA256'] == digest(spec['path']), key + ': actual source')
            require(row['request'] == dict(paper=paper, fit=fit, orientation='preserve'), key + ': actual request')
            check_saved(path, row, spec['source'], key + ' ' + phase)
            target = phase == 'after' and paper == 'A5' and fit == 'auto' and spec['expectReflow']
            validate_visibility_observation(row, key + ' ' + phase, clear=target,
                                            previous=before if phase == 'after' else None)
            validate_visibility_svg(contained_file(path.parent,row['svgFile'],key).read_text(),row,key)
            if paper == 'A5' and fit == 'auto':
                validate_pixel_proof(path,row,key+' '+phase,clear=target)
            if target:
                validate_parallel_association(row,key,clear=True)
        require(relation_bindings(before['spacing'], key) == relation_bindings(after['spacing'], key), key + ': endpoint association changed')
        old_bad, new_bad = spacing_failures(before['spacing']), spacing_failures(after['spacing'])
        a5_target = paper == 'A5' and fit == 'auto' and spec['expectReflow']
        if a5_target:
            require(not new_bad, key + ': attribute too close to a painted rule')
            require(after['fits'] and not after['diagnostics'], key + ': promised A5 fit')
            if old_bad:
                fixes.append(key)
        if fit == 'fixed' or not spec['expectReflow']:
            for a, b in zip(spacing_metrics(before['spacing']), spacing_metrics(after['spacing'])):
                require(max(abs(a[k] - b[k]) for k in ('leftPt', 'rightPt')) < .05, key + ': retained authored/fixed geometry')
        results[key] = dict(beforeFailingCells=len(old_bad), afterFailingCells=len(new_bad),
                            minimumBeforePt=min(min(x['leftPt'], x['rightPt']) for x in spacing_metrics(before['spacing'])),
                            minimumAfterPt=min(min(x['leftPt'], x['rightPt']) for x in spacing_metrics(after['spacing'])))
    require('er-visible-parallel-lr-A5-auto' in fixes and 'er-visibility-parallel-rl-A5-auto' in fixes,
            'ER spacing: real RC22 failure did not become readable')
    negatives = record['negativeControls']
    require(set(negatives) == {'collapsed-padding', 'key-in-next-row', 'disconnected-route'}, 'ER spacing: negative control inventory')
    require(spacing_failures(negatives['collapsed-padding']['spacing']), 'ER spacing: collapsed padding was not detected')
    require(any(x['issue'] == 'wrong-row' for x in er_cell_issues(negatives['key-in-next-row'], 'negative key row')),
            'ER spacing: displaced key was not detected')
    try:
        relation_bindings(negatives['disconnected-route']['spacing'], 'negative disconnected route')
    except ValueError:
        pass
    else:
        raise ValueError('ER spacing: disconnected path was not detected')
    for name, row in negatives.items():
        require(row['mutation'] == name and digest(contained_file(path.parent, row['svgFile'], name)) == row['svgSHA256'],
                name + ': actual negative-control artifact')
    return dict(sources=len(specs), conditions=len(expected), reopenedSVGs=len(expected)*2,
                negativeControls=sorted(negatives), improvedConditions=fixes, cases=results, recordSHA256=digest(path))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    parser.add_argument('--browser', required=True, choices=('chromium','webkit'))
    parser.add_argument('--core', default=digest(ROOT / 'dist/zugumi.js'))
    parser.add_argument('--release', default='0.1.0-rc.23')
    args = parser.parse_args()
    print(json.dumps(check(args.record, args.core, args.browser, args.release), ensure_ascii=False, indent=2))
