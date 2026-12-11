"""Read source-bound evidence for the bounded compound-key ER fallback."""

import ast
from copy import deepcopy
from hashlib import sha256
import math
import re
import json
from rc39_receipts import same_geometry
from rc40_er_receipts import records_equal
from rc40_er_saved import validate_saved_er_phase
from rc40_receipt_common import bind_pairs, file_reader

BASELINE_CORE = 'ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3'
BASELINE_MODULE = 'b31cea570bdf1de6d3f3b61f3ed1f0333cf33d05dd00690e58a09af5873c0cce'
TARGET = 'fixtures/rc32-er-cases/branch-keys.mmd'
RENAMED = 'fixtures/rc40-er-compound-branch/renamed-keys.mmd'
TARGETS = {f'{name}-A5-auto-{floor}' for name in ('compound', 'renamed') for floor in (8, 10)}


def compound_branch_conditions():
    result = {}
    for name, path in (('compound', TARGET), ('renamed', RENAMED)):
        result.update({f'{name}-{paper}-{fit}-{floor}': (path, dict(paper=paper, fit=fit,
            orientation='preserve', minFontSizePt=floor)) for paper in ('A4', 'A5')
            for fit, floor in (('auto', 8), ('auto', 10), ('fixed', 8))})
        result[name + '-appearance'] = (path, dict(paper='A5', fit='auto', orientation='preserve',
            minFontSizePt=8, appearance={'paddingPt': 12}))
        result[name + '-required-padding'] = (path, dict(paper='A5', fit='auto', orientation='preserve',
            minFontSizePt=8, theme={'schemaVersion': 1, 'id': 'compound-branch-protected', 'version': '1',
                'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}))
        result[name + '-auto-direction'] = (path, dict(paper='A5', fit='auto', orientation='auto', minFontSizePt=8))
    controls = {
        'ordinary': 'fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd',
        'mirrored': 'fixtures/rc32-er-cases/branch-rl.mmd',
        'long-word': 'fixtures/rc32-er-cases/branch-unbroken-control.mmd',
        'comments': 'fixtures/rc33-er-cases/four-table-comments.mmd',
        'heavy-rule': 'fixtures/rc32-er-cases/branch-heavy-rule-control.mmd',
        'continuation': 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd',
        'extreme-chain': 'fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd',
    }
    result.update({f'{name}-{paper}': (path, dict(paper=paper, fit='auto', orientation='preserve', minFontSizePt=8))
                   for name, path in controls.items() for paper in ('A4', 'A5')})
    return result


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_compound_branch_geometry(before, after, require, *, floor=8):
    require(before.get('fits') is False, 'Compound-key baseline no longer reproduces overflow')
    require(after.get('fits') is True and not any(d.get('code') == 'paper.overflow' for d in after.get('diagnostics', [])),
            'Compound-key branch still overflows its A5 body')
    for field, available in (('widthPt', 118 * 72 / 25.4), ('heightPt', 180 * 72 / 25.4)):
        value = after.get('dimensions', {}).get(field)
        require(finite(value) and 0 < value <= available + .01, 'Compound-key output exceeds A5: ' + field)
    require(after.get('plainBranchCount') == 3, 'Compound-key stacked allocation is absent or partial')
    require(all(after.get('native', {}).get(key) == 'LR' for key in ('sourceDirection', 'selectedDirection')),
            'Compound-key source direction changed')
    tables = after.get('tables', [])
    require(len(tables) == 3 and all(table.get('layout') == 'stacked' for table in tables),
            'Compound-key table inventory or record layout differs')
    for table in tables:
        box = table.get('box', {})
        require(all(finite(box.get(key)) for key in ('x', 'y', 'width', 'height'))
                and box['width'] > 0 and box['height'] > 0, 'Compound-key table bounds are incomplete')
    ordered = sorted(tables, key=lambda table: table['box']['x'])
    hub = ordered[0]['box']
    leaves = sorted(ordered[1:], key=lambda table: table['box']['y'])
    require(hub['x'] + hub['width'] < min(table['box']['x'] for table in leaves),
            'Compound-key branch lost its left-to-right ranks')
    upper, lower = (table['box'] for table in leaves)
    require(upper['y'] + upper['height'] < lower['y'], 'Compound-key leaves overlap')
    original = sorted(before.get('tables', []), key=lambda table: table['box']['x'])
    require(len(original) == 3 and len({table.get('name') for table in tables}) == 3,
            'Compound-key original table inventory is incomplete')
    require(ordered[0].get('name') == original[0].get('name')
            and [table.get('name') for table in leaves] == [table.get('name') for table in sorted(original[1:], key=lambda table: table['box']['y'])],
            'Compound-key ownership or original leaf order changed')
    compound = [cell for table in tables for row in table.get('rows', []) for cell in row.get('cells', [])
                if cell.get('kind') == 'attribute-keys' and re.fullmatch(r'(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))+', cell.get('text', ''))]
    require(compound, 'Compound-key fallback has no complete compound key')
    values = [cell.get('fontPt') for table in tables for row in table.get('rows', [])
              for cell in row.get('cells', []) if cell.get('text', '').strip()]
    require(values and all(finite(value) and value >= max(8.99, floor - .01) for value in values),
            'Compound-key body type fell below its ordinary or requested size')
    require(finite(after.get('actualSmallestTextPt')) and abs(after['actualSmallestTextPt'] - min(values)) <= .01,
            'Compound-key body type summary differs')
    padding = after.get('padding', {})
    require(padding.get('complete') is True and same_geometry(padding, after.get('reopenedPadding')),
            'Compound-key saved glyph gutters differ')
    for key in ('minimumClearancePt', 'minimumTitleClearancePt'):
        values = padding.get(key)
        require(isinstance(values, dict) and set(values) == {'left', 'right', 'top', 'bottom'}
                and all(finite(value) and value >= 1.98 for value in values.values()),
                'Compound-key physical gutters are incomplete or too small')
    visibility = after.get('visibility', {})
    require(visibility.get('markerInkTextContacts') == 0 and visibility.get('opaqueOccludedInkSamples') == 0
            and visibility.get('captionConflicts') == [], 'Compound-key marker or caption contacts remain')
    routes, branch = after.get('routes', {}), after.get('branchRoutes', {})
    require(routes.get('crossingPairs') == [] and routes.get('nodeTraversals') == []
            and branch.get('crossings') == [] and branch.get('horizontalTangents') is True
            and same_geometry(branch, after.get('reopenedBranchRoutes')), 'Compound-key route geometry is unproved')


def flow_xml(element):
    """Retain namespaces, attributes, text and ownership without prefix spelling."""
    return (element.tag, sorted(element.attrib.items()), element.text or '', element.tail or '',
            [flow_xml(child) for child in element])


def normalized_flow_input(raw, before, require):
    """Permit only the probe's documented removal of outer paper placement."""
    expected = deepcopy(raw)
    scaled = [child for child in expected if child.tag == '{http://www.w3.org/2000/svg}g'
              and child.get('transform', '').startswith('scale(')]
    require(len(scaled) <= 1, 'Compound-key flow input has ambiguous outer placement')
    if scaled:
        transform = re.fullmatch(r'scale\(([^)]+)\)', scaled[0].get('transform', ''))
        require(transform is not None, 'Compound-key flow input has an unsupported outer scale')
        try:
            scale = float(transform[1])
            values = [float(value) for value in re.split(r'[\s,]+', expected.get('viewBox', '').strip())]
            current = [float(value) for value in re.split(r'[\s,]+', before.get('viewBox', '').strip())]
            dimensions = [float(before.get(axis, '')[:-2]) if before.get(axis, '').endswith('px') else None
                          for axis in ('width', 'height')]
        except ValueError as error:
            raise ValueError('Compound-key flow placement is malformed') from error
        require(finite(scale) and scale > 0 and len(values) == len(current) == 4
                and all(finite(value) for value in values + current)
                and all(abs(actual - value / scale) <= .000001 for actual, value in zip(current, values))
                and all(finite(actual) and abs(actual - value / scale) <= .000001
                        for actual, value in zip(dimensions, values[2:])),
                'Compound-key flow input changed its outer placement')
        for attribute in ('viewBox', 'width', 'height'):
            expected.set(attribute, before.get(attribute))
        scaled[0].attrib.pop('transform')
    for parent in expected.iter():
        for child in list(parent):
            if child.tag == '{http://www.w3.org/2000/svg}rect' and child.get('data-zg-role') == 'paper':
                parent.remove(child)
    expected.set('{http://www.w3.org/1999/xlink}href', '#retained-flow-input')
    require(flow_xml(before) == flow_xml(expected),
            'Compound-key flow input differs from the source-bound fixed drawing')


def validate_compound_flow(data, require, read, *, raw_root, identities):
    inputs, direct = data.get('flowInputs'), data.get('directControlInputs')
    fixed = data.get('cases', {}).get('compound-A5-fixed-8', {})
    require(isinstance(inputs, dict) and isinstance(direct, dict)
            and inputs.get('sourceSHA256') == fixed.get('sourceSHA256') == identities.get(TARGET)
            and isinstance(fixed.get('source'), str)
            and sha256(fixed['source'].encode()).hexdigest() == inputs['sourceSHA256']
            and inputs.get('rawSVGSHA256') == fixed.get('before', {}).get('svgSHA256')
            and all(inputs.get(key) == direct.get(key) and isinstance(inputs.get(key), str)
                    for key in ('rawSVGFile', 'rawSVGSHA256', 'probeFile', 'probeSHA256')),
            'Compound-key flow source, fixed drawing or compiled probe differs')
    require(inputs.get('parameters') == dict(paperName='A5', probeName='ZugumiErCompoundBranchFlowProbe',
            probeEntry='tests/browser_er_compound_branch.ts'), 'Compound-key flow request differs')
    script_source = 'tests/er_compound_branch_controls.py'
    require(inputs.get('scriptSourceSHA256') == identities.get(script_source)
            and isinstance(inputs.get('scriptSourceSHA256'), str), 'Compound-key flow script source differs')
    source_bytes = read(inputs.get('scriptSourceFile'), inputs.get('scriptSourceSHA256'), svg=False)
    try:
        assignments = [node.value for node in ast.parse(source_bytes).body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == 'FLOW_SCRIPT' for target in node.targets)]
        script = ast.literal_eval(assignments[0]) if len(assignments) == 1 else None
    except (SyntaxError, ValueError, TypeError) as error:
        raise ValueError('Compound-key flow script literal is unreadable') from error
    require(isinstance(script, str) and data.get('flowScriptSHA256') == sha256(script.encode()).hexdigest(),
            'Compound-key executed flow script differs from its frozen source')
    controls = data.get('flowControls')
    require(isinstance(controls, dict) and set(controls) == {'positive', 'stacked-disabled', 'column-exception'},
            'Compound-key fallback ordering controls are incomplete')
    common = None
    for name, row in controls.items():
        positive = name == 'positive'
        require(isinstance(row, dict) and type(row.get('stacked')) is int and type(row.get('trips')) is int,
                'Compound-key flow counters are incomplete')
        require(row.get('accepted') is positive and row.get('unchanged') is (not positive),
                'Compound-key fallback ordering decision differs')
        if positive:
            require(row.get('stacked') == 3 and row.get('layouts') == ['stacked'] * 3 + ['columns'] * 3 + ['stacked'] * 6
                    and row.get('secondAccepted') is False and row.get('secondUnchanged') is True and row['trips'] == 0,
                    'Compound-key column refusal, complete fallback or idempotence was not reached')
        else:
            require(row.get('attributesRestored') is True and row.get('stacked') == 0,
                    'Compound-key forbidden fallback changed the input')
            expected = ['columns'] * 3 if name == 'stacked-disabled' else ['stacked'] * 3 + ['columns']
            require(row.get('layouts') == expected and row.get('trips') == (1 if name == 'column-exception' else 0),
                    'Compound-key fallback ignored opt-in or retried after an exception')
        before, after = (read(row.get(phase + 'SVGFile'), row.get(phase + 'SVGSHA256'))
                         for phase in ('before', 'after'))
        if common is None:
            normalized_flow_input(raw_root, before, require)
            common = (row['beforeSVGSHA256'], flow_xml(before))
        require((row['beforeSVGSHA256'], flow_xml(before)) == common,
                'Compound-key flow controls do not share one unmodified input')
        nodes = lambda root: [element for element in root.iter()
            if element.tag == '{http://www.w3.org/2000/svg}g' and 'node' in element.get('class', '').split()]
        old_nodes, new_nodes = nodes(before), nodes(after)
        require(len(old_nodes) == len(new_nodes) == 3
                and [node.get('id') for node in old_nodes] == [node.get('id') for node in new_nodes]
                and all('data-zg-er-plain-branch' not in element.attrib for element in before.iter()),
                'Compound-key flow table ownership or original layout differs')
        marked = [element for element in after.iter() if 'data-zg-er-plain-branch' in element.attrib]
        require(len(marked) == row['stacked'] and (marked == new_nodes if positive else not marked)
                and all(node.get('data-zg-er-plain-branch') == 'true'
                        and node.get('data-zg-er-row-layout') == 'stacked' for node in marked),
                'Compound-key flow stacked claim differs from saved tables')
        require(row.get('attributesRestored') is (before.attrib == after.attrib),
                'Compound-key flow namespace restoration differs from saved attributes')
        require((row['beforeSVGSHA256'] == row['afterSVGSHA256']) is row['unchanged'],
                'Compound-key flow restoration differs from its saved bytes')
        if not positive:
            require(flow_xml(before) == flow_xml(after), 'Compound-key refused flow changed saved XML')


def validate_compound_branch_data(data, identities, require, read, *, expected_version='0.1.0-rc.40'):
    from er_plain_branch_receipts import validate_plain_branch_controls, validate_saved_plain_branch_geometry
    require(data.get('kind') == 'er-compound-branch-comparison' and data.get('passed') is True
            and data.get('version') == expected_version and data.get('baselineVersion') == '0.1.0-rc.40'
            and data.get('strictEnvironment') is True and data.get('targetOnly') is False
            and all(data.get(field) == [] for field in ('failures', 'pageErrors', 'externalRequests')),
            'Compound-key comparison did not complete')
    require(data.get('baselineCoreSHA256') == BASELINE_CORE == identities.get('baseline-rc40-pre-a5/zugumi.js')
            and data.get('baselineModuleSHA256') == BASELINE_MODULE == identities.get('baseline-rc40-pre-a5/index.js'),
            'Compound-key pre-A5 checkpoint differs')
    require(data.get('coreSHA256') == identities.get('dist/zugumi.js')
            and data.get('moduleSHA256') == identities.get('dist/index.js'), 'Compound-key candidate build differs')
    expected = compound_branch_conditions()
    required = {name for name in identities if name.startswith('src/') and name.endswith('.ts')}
    required.update(path for path, _request in expected.values())
    required.update({'package.json', 'bun.lock', 'scripts/browser_env.py', 'scripts/browser-lock.json',
        'scripts/er_compound_branch_receipts.py', 'tests/inspect_er_compound_branch.py',
        'tests/er_compound_branch_controls.py', 'tests/browser_er_compound_branch.ts', 'tests/er_plain_branch_controls.py',
        'tests/inspect_er_plain_branch_width.py', 'tests/inspect_er_four_table_fit.py', 'tests/inspect_er_cell_padding.py',
        'tests/inspect_er_paper_fit.py', 'tests/inspect_er_visibility.py', 'tests/browser_er_visibility.js',
        'tests/inspect_er_horizontal_clearance.py', 'tests/er_comment_branch_contract.py', 'tests/er_evidence_inputs.py',
        'comparison/vendor/mermaid-12.2.0.min.js'})
    hashes = data.get('inputSHA256')
    require(isinstance(hashes, dict) and required <= set(hashes)
            and all(name in identities and value == identities[name] for name, value in hashes.items()),
            'Compound-key runtime or measurement source differs')
    cases, roots = bind_pairs(data, expected, identities, require, read)
    for name, pair in cases.items():
        before, after = pair['before'], pair['after']
        records_equal(before, after, require)
        for phase in ('before', 'after'):
            row, root = pair[phase], roots[name][phase]
            projected = pair
            if name.startswith('heavy-rule-'):
                suffix = ' classDef heavy stroke-width:4px\n class OPERATOR heavy\n'
                require(pair['source'].endswith(suffix), 'Heavy-rule compound control source differs')
                projected = {**pair, 'source': pair['source'][:-len(suffix)]}
            validate_saved_er_phase(root, row, projected, require)
            validate_saved_plain_branch_geometry(root, row, require)
            require(same_geometry(row.get('tables'), row.get('reopenedTables', {}).get('tables'))
                    and same_geometry(row.get('identifierBounds'), row.get('reopenedIdentifiers')),
                    'Compound-key reopened source-owned geometry differs')
            marked = [element for element in root.iter() if 'data-zg-er-plain-branch' in element.attrib]
            require(type(row.get('plainBranchCount')) is int and row['plainBranchCount'] == len(marked)
                    and all(element.get('data-zg-er-plain-branch') == 'true' and element.get('data-zg-er-row-layout') == 'stacked' for element in marked),
                    'Compound-key layout count differs from its saved SVG')
        if name in TARGETS:
            validate_compound_branch_geometry(before, after, require, floor=pair['request']['minFontSizePt'])
        else:
            for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'plainBranchCount'):
                require(same_geometry(before.get(field), after.get(field)), 'Protected compound-key output changed: ' + field)
    validate_plain_branch_controls(data, require, read, case_name='compound-A5-fixed-8')
    require(data['directControlInputs'].get('parameters') == dict(paperName='A5', probeName='ZugumiErCompoundBranchProbe',
            probeEntry='tests/browser_er_compound_branch.ts', cardinalityFrom='OPERATOR |o..o{ AUDIT_EVENT',
            cardinalityTo='OPERATOR ||..o{ AUDIT_EVENT'), 'Compound-key direct control parameters differ')
    validate_compound_flow(data, require, read, raw_root=roots['compound-A5-fixed-8']['before'], identities=identities)
    return cases, roots


def validate_compound_branch_stage(stage, output, identities, *, expected_version='0.1.0-rc.40'):
    path = output / stage.artifact
    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ': ' + message)
    require(stage.baseline == 'rc40-pre-a5', 'Compound-key stage has no pre-A5 checkpoint role')
    return validate_compound_branch_data(json.loads(path.read_text()), identities, require,
                                        file_reader(path.parent, require), expected_version=expected_version)


if __name__ == '__main__':
    import argparse
    from hashlib import sha256
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--dist', type=Path, required=True)
    parser.add_argument('--previous-dist', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.receipt.read_text())
    identities = {path.relative_to(args.source).as_posix(): sha256(path.read_bytes()).hexdigest()
                  for path in (args.source / 'src').rglob('*.ts')}
    identities.update({name: sha256((args.source / name).read_bytes()).hexdigest() for name in data['inputSHA256']})
    for role, folder in (('dist', args.dist), ('baseline-rc40-pre-a5', args.previous_dist)):
        for name in ('zugumi.js', 'index.js'):
            identities[f'{role}/{name}'] = sha256((folder / name).read_bytes()).hexdigest()
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    cases, _roots = validate_compound_branch_data(data, identities, require, file_reader(args.receipt.parent, require))
    print(json.dumps(dict(passed=True, conditions=len(cases), directControls=len(data['directControls']),
                         flowControls=len(data['flowControls']), coreSHA256=data['coreSHA256'])))
