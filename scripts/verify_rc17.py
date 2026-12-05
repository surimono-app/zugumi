"""Bind RC17 refinements to their authored sources, actual SVG and delivery bytes.

RC16 is the immutable comparison build. Historical receipts are never counted as
current rendering checks. Geometry helpers are reused, while release-dependent
inventory, source and archive bindings are explicit in this verifier.
"""

import argparse
from collections import Counter
from hashlib import sha256
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import isfinite
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import verify_rc16 as prior
from browser_env import ROOT, PIN, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from record_fit_examples import signature
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / 'evidence/rc17'
RELEASE = '0.1.0-rc.17'
RC16_CORE_SHA256 = '43318bfa64294ad09901503331d00ef4ddfc7d7700052451a61ee3ca830bb6fd'
RC16_ZIP_SHA256 = 'ae8f7287b77c4527936d56a98cbfe505f125858bfa7e6942d64552c8dfe082d9'
RC16_VERIFICATION_SHA256 = '2788ec22f25527efb82d1481c53bec75edcc8709de29d69bd04f1e0315a7d49d'
RC17_CORE_SHA256 = 'fc19a5d282eb6f5f2f2395125bfb35ae6b8ce4b655c8607eadffcf0d3ec99a70'
ENGINES = ('chromium', 'webkit')
PAPERS = {'A4', 'A5'}
require, sha = prior.require, prior.sha
validate_inventory = prior.validate_inventory
validate_environment = prior.validate_environment
NUMBER = r'-?(?:\d*\.\d+|\d+)(?:e[-+]?\d+)?'


def read(name):
    return json.loads((OUT / (name + '.json')).read_text())


def receipt(name, core, engine=None, baseline=False, strict=False):
    record = read(name)
    require(record['coreSHA256'] == core, name + ': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'), name + ': runtime/network')
    if baseline:
        require(record.get('beforeSHA256', record.get('previousSHA256')) == RC16_CORE_SHA256, name + ': RC16 reference')
    env = record.get('environment', record.get('browser'))
    if engine and isinstance(env, dict):
        validate_environment(env, engine)
    elif engine:
        require(env == PIN[engine], name + ': browser version')
    if strict:
        require(record['strictEnvironment'], name + ': strict environment')
    return record


def archived_verification():
    path = ROOT / 'evidence/rc16/verification.json'
    require(sha(path) == RC16_VERIFICATION_SHA256, 'baseline: archived RC16 verification bytes')
    record = json.loads(path.read_text())
    require(record['bundleSHA256']['dist/zugumi.js'] == RC16_CORE_SHA256, 'baseline: verified RC16 core')
    return record


def driver(name):
    sys.path.insert(0, str(ROOT / 'tests'))
    return import_module(name)


def source_inventory(record, specifications, label):
    expected = {spec['id']: sha(ROOT / spec['path']) for spec in specifications}
    require(record['sourceSHA256'] == expected, label + ': exact authored source bytes')
    return expected


def validate_diagnostics(actual, expected, label):
    codes = [item['code'] if isinstance(item, dict) else item for item in actual]
    require(Counter(codes) == Counter(expected), label + ': exact diagnostic inventory')


def numeric(value, label):
    match = re.fullmatch(r'(' + NUMBER + r')(?:px|pt)?', str(value), re.I)
    require(match is not None, label + ': numeric SVG value')
    result = float(match.group(1))
    require(isfinite(result), label + ': finite SVG value')
    return result


def validate_saved_flow_svg(raw, row, label):
    """Reinspect serialized SVG; a clean JSON audit cannot bless altered paint.

    These flow diagrams serialize explicit presentation attributes and no
    transforms. Browser hit tests still supply glyph and ink geometry; this
    check independently binds their result to the bytes later printed.
    """
    root = ET.fromstring(raw)
    layout, audit = row['layout'], row['svgAudit']
    tag = lambda element: element.tag.rsplit('}', 1)[-1]
    parent = {child: item for item in root.iter() for child in item}
    all_ids = [item.get('id') for item in root.iter() if item.get('id')]
    require(len(all_ids) == len(set(all_ids)), label + ': saved SVG duplicate IDs')
    identified = {item.get('id'): item for item in root.iter() if item.get('id')}
    require(tag(root) == 'svg' and not any(tag(item) in ('script', 'foreignObject') for item in root.iter()), label + ': static saved SVG')

    def visible(element):
        while element is not None:
            require(not element.get('transform') and not element.get('style'), label + ': uninspected SVG transform/style')
            require(element.get('display') != 'none' and element.get('visibility') not in ('hidden', 'collapse'), label + ': hidden saved SVG content')
            for key in ('opacity', 'fill-opacity', 'stroke-opacity'):
                if element.get(key) is not None:
                    require(numeric(element.get(key), label) > 0, label + ': invisible saved SVG content')
            element = parent.get(element)

    def inventory(attribute, expected):
        elements = [item for item in root.iter() if item.get(attribute) is not None]
        validate_inventory([item.get(attribute) for item in elements], expected, label + ' saved SVG ' + attribute)
        for item in elements:
            visible(item)
        return {item.get(attribute): item for item in elements}

    nodes = inventory('data-node', [item['id'] for item in layout['nodes']])
    groups = inventory('data-group', [item['id'] for item in layout['groups']])
    edges = inventory('data-edge', [item['id'] for item in layout['edges']])
    edge_labels = inventory('data-edge-label', [item['id'] for item in layout['edges'] if item.get('label')])
    painted_nodes = {item['id']: item for item in audit['nodePaint']}
    drawn_edges = {item['id']: item for item in audit['edges']}

    def check_lines(element, lines):
        texts = [item for item in element.iter() if tag(item) == 'text']
        require(len(texts) == 1, label + ': saved SVG text owner')
        visible(texts[0])
        spans = [item for item in texts[0].iter() if tag(item) == 'tspan']
        require([''.join(item.itertext()) for item in spans] == lines, label + ': saved SVG authored text/line breaks')

    for node in layout['nodes']:
        element = nodes[node['id']]
        require(element.get('data-parent') == node.get('parent'), label + ': saved SVG parent')
        shapes = [item for item in element.iter() if item.get('data-zg-rule') == 'node']
        require(len(shapes) == 1, label + ': saved SVG node outline')
        shape, paint = shapes[0], painted_nodes[node['id']]
        visible(shape)
        require(tag(shape) == paint['tag'] and shape.get('stroke') == paint['stroke'] and shape.get('fill') == paint['fill'], label + ': saved SVG node paint')
        require(abs(numeric(shape.get('stroke-width'), label) - paint['strokeWidth']) < .00001, label + ': saved SVG node outline weight')
        check_lines(element, node['label']['lines'])
    for group in layout['groups']:
        check_lines(groups[group['id']], group['label']['lines'])

    def marker_type(path, endpoint):
        value = path.get('marker-' + endpoint)
        if not value or value == 'none':
            return 'none', None
        match = re.fullmatch(r'url\(#([^)]*)\)', value)
        require(match is not None and match.group(1) in identified, label + ': saved SVG marker reference')
        marker = identified[match.group(1)]
        require(tag(marker) == 'marker' and len(marker) == 1, label + ': saved SVG marker definition')
        for dimension in ('markerWidth', 'markerHeight'):
            require(abs(numeric(marker.get(dimension), label) - layout['markerSize']) < .001, label + ': saved SVG marker size')
        shape = marker[0]
        kind = 'arrow_circle' if tag(shape) == 'circle' else 'arrow_point' if shape.get('d', '').strip().endswith('Z') else 'arrow_cross'
        return kind, match.group(1)

    for edge in layout['edges']:
        element, audited = edges[edge['id']], drawn_edges[edge['id']]
        require((element.get('data-start'), element.get('data-end')) == (edge['start'], edge['end']), label + ': saved SVG endpoints')
        paths = [item for item in element.iter() if item.get('data-zg-rule') == 'edge']
        require(len(paths) == 1, label + ': saved SVG path inventory')
        path = paths[0]
        visible(path)
        require(path.get('d') == audited['path'], label + ': saved SVG route differs from inspected path')
        numbers = [float(value) for value in re.findall(NUMBER, path.get('d', ''), re.I)]
        expected = [value for point in edge['points'] for value in (point['x'], point['y'])]
        require(len(numbers) == len(expected) and all(isfinite(a) and abs(a-b) <= .0011 for a, b in zip(numbers, expected)), label + ': saved SVG route differs from layout')
        require(path.get('stroke-dasharray') == audited['dash'] and abs(numeric(path.get('stroke-width'), label)-audited['strokeWidth']) < .00001, label + ': saved SVG edge stroke')
        for endpoint, field in (('start', 'arrowStart'), ('end', 'arrowEnd')):
            kind, identifier = marker_type(path, endpoint)
            require(kind == edge[field] == audited[endpoint + 'MarkerType'] and identifier == audited[endpoint + 'Marker'], label + ': saved SVG arrow meaning')
        if edge.get('label'):
            check_lines(edge_labels[edge['id']], edge['label']['lines'])

    texts = [item for item in root.iter() if tag(item) == 'text']
    actual_text = sorted(value for item in texts if (value := re.sub(r'\s+', '', ''.join(item.itertext()))))
    require(actual_text == audit['text'], label + ': saved SVG complete text inventory')
    viewport = [float(value) for value in root.get('viewBox', '').split()]
    require(len(viewport) == 4 and all(isfinite(value) for value in viewport) and min(viewport[2:]) > 0, label + ': saved SVG viewport')
    require(all(abs(a-b) < .001 for a, b in zip(viewport, audit['viewBox'])), label + ': saved SVG inspected viewport')
    require(root.get('width', '').endswith('pt') and root.get('height', '').endswith('pt'), label + ': saved SVG physical units')
    width, height = numeric(root.get('width'), label), numeric(root.get('height'), label)
    require(abs(width-row['placement']['after']['widthPt']) < .001 and abs(height-row['placement']['after']['heightPt']) < .001, label + ': saved SVG physical dimensions')
    scale = height / viewport[3]
    require(abs(width/viewport[2]-scale) < .001, label + ': saved SVG distorted scale')
    fonts = []
    for item in root.iter():
        if tag(item) not in ('text', 'tspan') or not (item.text or '').strip():
            continue
        visible(item)
        size = item.get('font-size')
        require(size is not None and size.endswith('px'), label + ': saved SVG explicit text size')
        fonts.append(numeric(size, label) * scale)
    require(fonts and min(fonts) >= 7.49 and abs(min(fonts)-audit['minTextPt']) < .02, label + ': saved SVG physical font floor')


def validate_saved_drawing(raw, printed, measured_sha, printed_sha, label, portable=None):
    if portable is None:
        from make_development_reader import portable
    require(sha256(raw.encode()).hexdigest() == measured_sha, label + ': exact measured raw SVG')
    require(sha256(printed.encode()).hexdigest() == printed_sha, label + ': exact printed SVG')
    require(printed == portable(raw), label + ': reproducible printed SVG')


def validate_flow_row(row, spec, label, current, enforce_preferences=True):
    summary = prior.validate_routing_row(row, spec, label, current=False)
    inspector = driver('inspect_routing_readability')
    require(row['metrics'] == inspector.route_metrics(row['layout'], spec), label + ': recomputed per-edge routing metrics')
    if current:
        require(not row['issues'] and not row['findings'] and not row['svgAudit']['outsideEdges'], label + ': actual SVG/route findings')
        require(row['fits'] or row['paper'] in spec.get('allowPaperOverflow', []), label + ': undeclared paper limit')
        require(abs(row['placement']['additionalScale']-1) < .001, label + ': hidden diagram shrink')
        if enforce_preferences:
            prior.validate_route_preferences(row['layout'], spec, label, enforce=True)
        require(not spec['routing'].get('requireFold') or row['layout'].get('fold'), label + ': authored folding')
    return summary


def validate_painted_pair(before, after, label, allow_nominal=False):
    require(before['ok'] and after['ok'] and before['sourcePreserved'] and after['sourcePreserved'], label + ': output/source')
    require(signature(before['layout']) == signature(after['layout']), label + ': complete graph meaning')
    require(before['svgAudit']['text'] == after['svgAudit']['text'], label + ': complete displayed text')
    require(before['svgAudit']['nodePaint'] == after['svgAudit']['nodePaint'], label + ': authored node paint')
    require(not before['fits'] or after['fits'], label + ': new paper limit')
    require(after['crossings'] <= before['crossings'], label + ': crossing regression')
    require(after['diagnostics'] == before['diagnostics'], label + ': diagnostics changed')
    if allow_nominal:
        prior.validate_type_pair(before['svgAudit']['typeByRole'], after['svgAudit']['typeByRole'], label)
    else:
        for role, value in before['svgAudit']['typeByRole'].items():
            require(after['svgAudit']['typeByRole'].get(role, 0) >= value-.01, label + ': physical role font shrank')


def validate_loop_pair(before, after, mode, label):
    old = {edge['id']: edge for edge in before['layout']['edges']}
    new = {edge['id']: edge for edge in after['layout']['edges']}
    validate_inventory(new, old, label + ' edge IDs')
    for id_, edge in new.items():
        require((edge['start'], edge['end']) == (old[id_]['start'], old[id_]['end']) and prior.edge_bends(edge) <= prior.edge_bends(old[id_]), label + ': individual edge gained bends or changed endpoints')
    validate_painted_pair(before, after, label)
    if mode == 'fixed':
        require(after['layout'] == before['layout'], label + ': fixed layout changed')


def validate_dense_pair(before, after, count, label, samples=7):
    from benchmark_dense_returns import validate_identity_pair, validate_sample
    summaries = ('elapsedMs', 'medianMs', 'maxMs', 'timerGapMs', 'medianTimerGapMs', 'maxTimerGapMs')
    for row in (before, after):
        validate_sample({**row, 'elapsedMs': row['medianMs'], 'maxTimerGapMs': row['maxTimerGapMs']}, count)
        require(row['verifiedSvgSamples'] == samples+1, label + ': every timed/warmup SVG audited')
        require(all(re.fullmatch(r'[0-9a-f]{64}', row[field]) is not None for field in ('layoutSHA256', 'drawingSHA256')), label + ': full layout and complete drawing hashes')
        for values_key, median_key, maximum_key in (('elapsedMs', 'medianMs', 'maxMs'), ('timerGapMs', 'medianTimerGapMs', 'maxTimerGapMs')):
            values = row[values_key]
            require(len(values) == samples and all(isinstance(value, (float, int)) and isfinite(value) and value >= 0 for value in values), label + ': complete finite timing samples')
            require(abs(median(values)-row[median_key]) < .001 and abs(max(values)-row[maximum_key]) < .001, label + ': recomputed timing summary')
    validate_identity_pair({key: value for key, value in before.items() if key not in summaries},
                           {key: value for key, value in after.items() if key not in summaries}, count)
    require(after['medianMs'] < max(1500, before['medianMs']*2.5) and after['maxMs'] < max(5000, before['maxMs']*2.5), label + ': rendering time bound')


def saved_flow(folder, key, phase, engine, row, required=True):
    if not required and 'svgFile' not in row:
        return
    require(row['svgFile'] == f'{key}-{phase}-{engine}.svg', key + ': saved SVG filename')
    raw = (OUT / folder / row['svgFile']).read_text()
    require(sha256(raw.encode()).hexdigest() == row['svgSHA256'], key + ': saved SVG bytes')
    validate_saved_flow_svg(raw, row, key + '-' + phase)


def check_japanese_wrap(engine, core):
    inspector = driver('inspect_japanese_wrap')
    specs = inspector.documents()
    require(len(specs) == 9, 'Japanese wrapping: eight new and one existing source')
    report = receipt('japanese-wrap/japanese-wrap-' + engine, core, engine, baseline=True, strict=True)
    hashes = source_inventory(report, specs, 'Japanese wrapping')
    expected = {f'{spec["id"]}-{paper}-{mode}': (spec, paper, mode)
                for spec in specs for paper in PAPERS for mode in ('fixed', 'auto')}
    validate_inventory(report['cases'], expected, 'Japanese wrapping conditions')
    require(not report['failures'], 'Japanese wrapping: capture failures')
    totals = {'before': 0, 'after': 0}
    improved = []
    for key, pair in report['cases'].items():
        spec, paper, mode = expected[key]
        require(pair['spec'] == spec and pair['paper'] == paper and pair['mode'] == mode and pair['sourceSHA256'] == hashes[spec['id']], key + ': wrapping source/options')
        for phase in ('before', 'after'):
            row = pair[phase]
            require(row['paper'] == paper and row['fitMode'] == mode, key + ': physical paper/typography')
            validate_flow_row(row, spec, key + '-' + phase, current=phase == 'after', enforce_preferences=False)
            measured = inspector.wrapping_audit(row, spec)
            require(row['wrappingAudit'] == measured, key + ': recomputed word/line audit')
            require(all(value['sourceMatches'] and value['hardBreaksPreserved'] for value in measured['labels'].values()), key + ': authored characters/hard breaks')
            saved_flow('japanese-wrap', key, phase, engine, row)
            if mode == 'auto':
                totals[phase] += measured['protectedSplits']
        before, after = pair['before'], pair['after']
        validate_painted_pair(before, after, key)
        require(not pair['comparisonFindings'] and not inspector.compare(before, after, mode), key + ': wrapping comparison')
        require(after['wrappingAudit']['protectedSplits'] <= before['wrappingAudit']['protectedSplits'], key + ': protected words regressed')
        if mode == 'auto':
            require(after['wrappingAudit']['protectedSplits'] == 0 and after['svgAudit']['typeByRole']['node'] >= 8.99, key + ': automatic wrapping must keep the expected words at normal type size')
        if after['wrappingAudit']['protectedSplits'] < before['wrappingAudit']['protectedSplits']:
            improved.append(key)
    controls = inspector.negative_controls()
    require(report['negativeControls'] == controls and len(controls) == 6 and all(controls.values()), 'Japanese wrapping: actual negative controls')
    require(totals['after'] < totals['before'], 'Japanese wrapping: no measured word improvement')
    return {'sources': len(specs), 'conditions': len(expected), 'autoProtectedSplits': totals,
            'improved': improved, 'negativeControls': list(controls)}


def check_self_loops(engine, core):
    inspector = driver('inspect_self_loop_banks')
    specs = inspector.documents()
    require(len(specs) == 13, 'self loops: twelve new and one existing source')
    report = receipt('self-loops/self-loop-banks-' + engine, core, engine, baseline=True, strict=True)
    source_inventory(report, specs, 'self loops')
    expected = {f'{spec["id"]}-{paper}-{mode}': (spec, paper, mode)
                for spec in specs for paper in PAPERS for mode in ('fixed', 'auto')}
    validate_inventory(report['cases'], expected, 'self-loop conditions')
    require(not report['failures'], 'self loops: capture failures')
    totals = {'before': 0, 'after': 0}
    improved = []
    for key, pair in report['cases'].items():
        spec, paper, mode = expected[key]
        require(pair['spec'] == spec and pair['paper'] == paper and pair['paperFit'] == mode, key + ': loop source/options')
        for phase in ('before', 'after'):
            row = pair[phase]
            require(row['paper'] == paper, key + ': physical paper')
            validate_flow_row(row, spec, key + '-' + phase, current=phase == 'after', enforce_preferences=mode == 'auto')
            measured = inspector.loop_metrics(row['layout'])
            require(row['selfLoops'] == measured, key + ': recomputed self-loop banks')
            if mode == 'auto':
                totals[phase] += measured['pairs']
                saved_flow('self-loops', key, phase, engine, row)
                if phase == 'after':
                    require(measured['pairs'] <= spec['selfLoops']['maxPairs'], key + ': crowded departure face')
                    limit = spec['selfLoops'].get('maxLeadDifferencePx')
                    if limit is not None:
                        lengths = [item['departureLengthPx'] for item in measured['loops']]
                        require(max(lengths)-min(lengths) <= limit+.001, key + ': unequal return departure margins')
        before, after = pair['before'], pair['after']
        validate_loop_pair(before, after, mode, key)
        require(not pair['comparisonFindings'] and not inspector.compare(before, after, automatic=mode == 'auto'), key + ': self-loop comparison')
        if mode == 'auto':
            require(after['selfLoops']['pairs'] <= before['selfLoops']['pairs'], key + ': loop banks regressed')
            if after['selfLoops']['pairs'] < before['selfLoops']['pairs']:
                improved.append(key)
    controls = inspector.negative_controls(report['cases'], {spec['id']: spec for spec in specs})
    require(report['negativeControls'] == controls and set(controls) == {'sameFace', 'missingCondition', 'ordinaryBend', 'wrongMarker'}, 'self loops: recomputed negative controls')
    require(all(item['detected'] and item['findings'] for item in controls.values()), 'self loops: negative control failed')
    require(totals['after'] < totals['before'], 'self loops: no bank separation improvement')
    return {'sources': len(specs), 'conditions': len(expected), 'autoSameFacePairs': totals,
            'improved': improved, 'negativeControls': list(controls)}


def check_routing(engine, core):
    inspector = driver('inspect_routing_readability')
    declarations = inspector.documents()
    report = receipt('routing/routing-readability-' + engine, core, engine, baseline=True, strict=True)
    require(not report['baselineOnly'] and not report['failures'], 'routing: complete current comparison')
    hashes = source_inventory(report, declarations, 'routing')
    expected = {row['key']: row for row in inspector.conditions(declarations)}
    validate_inventory(report['cases'], expected, 'routing conditions')
    sums = {phase: {'bends': 0, 'microJogs': 0, 'focusedStraightCount': 0, 'returnExitCount': 0, 'safeFallbackCount': 0}
            for phase in ('before', 'after')}
    for key, pair in report['cases'].items():
        condition, spec = expected[key], expected[key]['spec']
        require(all(pair[field] == value for field, value in condition.items()) and pair['sourceSHA256'] == hashes[spec['id']], key + ': routing source/options')
        for phase in ('before', 'after'):
            row = pair[phase]
            require(row['paper'] == condition['paper'], key + ': physical paper')
            metrics = validate_flow_row(row, spec, key + '-' + phase, current=phase == 'after')
            validate_diagnostics(row['diagnostics'], condition['requiredDiagnostics'], key)
            for field in sums[phase]:
                sums[phase][field] += metrics[field]
            saved_flow('routing', key, phase, engine, row, required=engine == 'chromium')
        before, after = pair['before'], pair['after']
        validate_painted_pair(before, after, key, allow_nominal=True)
        require(not condition['forbidFold'] or not after['layout'].get('fold'), key + ': unavailable fold remains diagnosed')
        classification = prior.validate_type_pair(before['svgAudit']['typeByRole'], after['svgAudit']['typeByRole'], key)
        require(pair['typeComparison'] == {'beforePt': before['svgAudit']['typeByRole'], 'afterPt': after['svgAudit']['typeByRole'], 'classification': classification}, key + ': physical type classification')
        for fallback in spec['routing'].get('safeFallbackEdges', []):
            selected = lambda row: next(edge for edge in row['layout']['edges'] if edge['start'] == fallback['start'] and edge['end'] == fallback['end'])
            require(selected(before)['points'] == selected(after)['points'], key + ': retained safe fallback')
    controls = inspector.negative_controls(report['cases'], {spec['id']: spec for spec in declarations})
    require(report['negativeControls'] == controls and set(controls) == {'insertedJog', 'wrongReturnExit', 'wrongDrawnMarker'}, 'routing: recomputed negative controls')
    require(all(item['detected'] and item['failures'] for item in controls.values()), 'routing: negative controls must fail')
    return {'sources': len(declarations), 'conditions': len(expected), 'before': sums['before'], 'after': sums['after'], 'negativeControls': list(controls)}


def check_catalogue(engine, core):
    report = receipt('cases/current-' + engine, core, engine, strict=True)
    require(report['version'] == RELEASE and report['mode'] == 'proof', 'catalogue: release/proof mode')
    declared = {row['id']: row for row in documents()}
    validate_inventory([row['id'] for row in report['cases']], declared, 'catalogue')
    current = {row['id']: row for row in report['cases']}
    old_path = ROOT / f'evidence/rc16/cases/current-{engine}.json'
    require(sha(old_path) == archived_verification()['evidenceSHA256'][f'cases/current-{engine}.json'], 'catalogue: immutable RC16 receipt')
    old_record = json.loads(old_path.read_text())
    require(old_record['coreSHA256'] == RC16_CORE_SHA256, 'catalogue: RC16 core')
    old = {row['id']: row for row in old_record['cases']}
    require(set(old) <= set(current), 'catalogue: existing manuscript removed')
    additions = {spec['id'] for name in ('inspect_japanese_wrap', 'inspect_self_loop_banks') for spec in driver(name).documents()}
    require(additions <= set(current) and len(set(current)-set(old)) >= 20, 'catalogue: new wrap/loop manuscripts missing')
    counts = {'warningFree': 0, 'authorWarnings': 0, 'paperLimits': 0, 'inputDiagnostics': 0}
    limits, warnings, diagnostics, improved = [], [], [], []
    for id_, row in current.items():
        spec = declared[id_]
        for field in ('path', 'anchors', 'type', 'expectedDiagnostics', 'allowPaperOverflow', 'expectedWarnings'):
            require(row[field] == spec[field], id_ + ': declared ' + field)
        require(row['sourceSHA256'] == sha(ROOT / spec['path']), id_ + ': current source')
        if id_ in old:
            require(row['sourceSHA256'] == old[id_]['sourceSHA256'], id_ + ': original manuscript changed')
        require(set(row['papers']) == PAPERS, id_ + ': both papers')
        source = (ROOT / spec['path']).read_text()
        budget = prior.prior.candidate_budget(row['type'], source)
        for paper, item in row['papers'].items():
            key = id_ + '-' + paper
            if spec['expectedWarnings'].get(paper):
                require(id_ in old and row['type'].startswith('C4') and 'UpdateRelStyle(' in source, key + ': authored warning')
                state = prior.prior.prior.validate_author_warning(item, old[id_]['papers'][paper], key, paper, budget)
            else:
                state = prior.prior.validate_page(item, key, paper, spec['expectedDiagnostics'].get(paper, ()), paper in spec['allowPaperOverflow'], budget)
            if state in ('printed', 'author-warning'):
                counts['authorWarnings' if state == 'author-warning' else 'warningFree'] += 1
                if engine == 'chromium':
                    require(item['svgSHA256'] == sha(OUT / 'cases/current-svg' / f'{key}.svg'), key + ': current saved SVG')
                if id_ in old and not old[id_]['papers'][paper]['ok']:
                    improved.append(key)
                if state == 'author-warning':
                    warnings.append(key)
            elif state == 'paper-limit':
                if id_ in old:
                    require(not old[id_]['papers'][paper]['ok'], key + ': new paper limit')
                counts['paperLimits'] += 1
                limits.append(key)
            else:
                counts['inputDiagnostics'] += 1
                diagnostics.append(key)
    return report, {'documents': len(current), 'declarations': len({row['type'] for row in current.values()}),
                    'paperProofs': len(current)*2, 'outcomes': counts, 'knownPaperLimits': limits,
                    'expectedAuthorWarnings': warnings, 'expectedSourceDiagnostics': diagnostics, 'improved': improved}


def check_dense_performance(engine, core):
    from benchmark_routing_readability import stress_sources
    report = receipt('flow/dense-performance-' + engine, core, engine, baseline=True, strict=True)
    require(report['versions'] == {'before': '0.1.0-rc.16', 'after': RELEASE}, 'dense performance: runtime versions')
    require(report['mode'] == 'view' and report['paper'] == 'A5' and report['paperFit'] == 'auto' and report['samples'] == 7 and report['warmups'] == 1 and report['timerIntervalMs'] == 16 and report['clock'] == 'browser performance.now()', 'dense performance: protocol')
    validate_inventory(report['cases'], {'80', '500'}, 'dense performance conditions')
    expected = {str(count): sha256(stress_sources()[f'{count}-view']['source'].encode()).hexdigest() for count in (80, 500)}
    require(report['sourceSHA256'] == expected, 'dense performance: source bytes')
    for key, pair in report['cases'].items():
        validate_dense_pair(pair['before'], pair['after'], int(key), key)
    heavy = report['cases']['500']
    require(heavy['after']['medianMs'] < heavy['before']['medianMs'], 'dense performance: 500-edge median did not improve')
    return {'sources': 2, 'samplesPerSource': 7, 'verifiedSvgSamplesPerSource': 8,
            'drawingLayoutUnchanged': True, 'assessmentMetadataChecked': True, 'cases': report['cases']}


def canonical_note_path(raw):
    """Accept a cubic as a line only when both controls stay on its segment."""
    if not raw or re.search(r'[^MC\d\s.,e+\-]', raw):
        return raw
    result, point = [], None
    for command, values in re.findall(r'([MC])([^MC]*)', raw):
        try:
            values = [float(value) for value in re.split(r'[\s,]+', values.strip())]
        except ValueError:
            return raw
        if not all(isfinite(value) for value in values):
            return raw
        if command == 'M' and len(values) == 2:
            point = values
            result.append(['M', *values])
            continue
        if command != 'C' or len(values) != 6 or point is None:
            return raw
        end = values[4:]
        dx, dy = end[0]-point[0], end[1]-point[1]
        square = dx*dx + dy*dy
        if square == 0:
            return raw
        projections = []
        for x, y in (values[:2], values[2:4]):
            ox, oy = x-point[0], y-point[1]
            projection = (dx*ox + dy*oy) / square
            if abs(dx*oy-dy*ox) > 1e-7 or not 0 <= projection <= 1:
                return raw
            projections.append(projection)
        if projections[0] > projections[1]:
            return raw
        result.append(['L', *end])
        point = end
    return result


def validate_saved_native_svg(raw, row, label):
    root = ET.fromstring(raw)
    tag = lambda element: element.tag.rsplit('}', 1)[-1]
    parents = {child: parent for parent in root.iter() for child in parent}

    def ancestors(element):
        while element is not None:
            yield element
            element = parents.get(element)

    def outside_defs(element):
        return not any(tag(parent) == 'defs' for parent in ancestors(element))

    def fingerprint(element):
        return (tag(element), sorted((key, value) for key, value in element.attrib.items() if key != 'id'),
                (element.text or '').strip(), [fingerprint(child) for child in element])

    ids = {element.get('id'): element for element in root.iter() if element.get('id')}

    def marker(element, endpoint, expected):
        value = element.get('marker-' + endpoint)
        if not value or value == 'none':
            require(expected is None, label + ': saved native missing arrow')
            return
        match = re.fullmatch(r'url\(["\']?#([^"\')]+)["\']?\)', value)
        require(match is not None and match.group(1) in ids, label + ': saved native marker reference')
        require(expected is not None, label + ': saved native unexpected arrow')
        expected_shapes = ET.fromstring('<g>' + expected + '</g>')
        require([fingerprint(child) for child in ids[match.group(1)]] == [fingerprint(child) for child in expected_shapes], label + ': saved native arrow meaning')

    attrs = ['d', 'points', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'width', 'height', 'rx', 'ry', 'cx', 'cy', 'r', 'transform']
    geometry = []
    for element in root.iter():
        if tag(element) not in ('path', 'rect', 'line', 'polygon', 'polyline', 'circle', 'ellipse') or not outside_defs(element):
            continue
        values = [element.get(attribute) for attribute in attrs]
        if any('statediagram-note' in parent.get('class', '').split() for parent in ancestors(element)):
            values[0] = canonical_note_path(values[0])
        geometry.append([tag(element), *values])
    expected_geometry = [[item[0], json.loads(item[1]) if isinstance(item[1], str) and item[1].startswith('[[') else item[1], *item[2:]] for item in row['geometry']]
    require(geometry == expected_geometry, label + ': saved native geometry differs from inspected drawing')
    texts = [element for element in root.iter() if tag(element) == 'text' and outside_defs(element)]
    actual_text = [re.sub(r'\s+', '', ''.join(element.itertext())) for element in texts]
    actual_text = ''.join(actual_text) if isinstance(row['text'], str) else sorted(value for value in actual_text if value)
    require(actual_text == row['text'], label + ': saved native complete text')
    actors = []
    for element in root.iter():
        if tag(element) == 'g' and element.get('data-et') == 'participant':
            actors.append({'id': element.get('data-id'), 'lines': [''.join(text.itertext()) for text in element.iter()
                            if tag(text) == 'text' and 'actor' in text.get('class', '').split()]})
    require(sorted(actors, key=lambda item: item['id']) == row['actorRows'], label + ': saved native actor names/line breaks')
    if 'messages' in row:
        lifelines = [element for element in root.iter() if tag(element) == 'line' and 'actor-line' in element.get('class', '').split()]
        require(len(lifelines) == row['actors'], label + ': saved native participant count')
        edges = [element for element in root.iter() if tag(element) in ('path', 'line') and {'messageLine0', 'messageLine1'} & set(element.get('class', '').split())]
        expected_edges = row['messages']
    else:
        edges = [element for element in root.iter() if tag(element) == 'path' and element.get('data-edge') == 'true']
        expected_edges = row['edges']
        validate_inventory([element.get('data-id') for element in edges], [edge['id'] for edge in expected_edges], label + ': saved native state edge IDs')
        by_id = {element.get('data-id'): element for element in edges}
        edges = [by_id[edge['id']] for edge in expected_edges]
    require(len(edges) == len(expected_edges), label + ': saved native connection count')
    for element, expected in zip(edges, expected_edges):
        marker(element, 'start', expected['start'])
        marker(element, 'end', expected['end'])
        require(element.get('stroke-dasharray', root.get('stroke-dasharray', 'none')) == expected['dash'], label + ': saved native edge dash')
    viewport = [float(value) for value in root.get('viewBox', '').split()]
    require(len(viewport) == 4 and min(viewport[2:]) > 0, label + ': saved native viewport')
    require(root.get('width', '').endswith('pt') and root.get('height', '').endswith('pt'), label + ': saved native physical units')
    height = numeric(root.get('height'), label)
    require(abs(height-row['dimensions']['heightPt']) < .001 and abs(numeric(root.get('width'), label)-row['dimensions']['widthPt']) < .001, label + ': saved native physical dimensions')
    fonts = []
    for element in root.iter():
        if tag(element) not in ('text', 'tspan') or not outside_defs(element) or not (element.text or '').strip():
            continue
        chain = list(ancestors(element))
        require(all(parent.get('display') != 'none' and parent.get('visibility') not in ('hidden', 'collapse') for parent in chain), label + ': saved native hidden text')
        size = next((parent.get('font-size') for parent in chain if parent.get('font-size')), None)
        require(size is not None and size.endswith('px'), label + ': saved native explicit font')
        scale = height / viewport[3]
        for parent in chain:
            transform = parent.get('transform', '')
            for operation, values in re.findall(r'([a-zA-Z]+)\(([^)]*)\)', transform):
                numbers = [float(value) for value in re.findall(NUMBER, values)]
                require(operation in ('translate', 'scale') and len(numbers) in (1, 2), label + ': uninspected native text transform')
                if operation == 'scale':
                    scale *= abs(numbers[-1])
        fonts.append(numeric(size, label)*scale)
    require(fonts and len(fonts) == row['labelCount'] and min(fonts) >= 7.99 and abs(min(fonts)-row['minPaintPt']) < .02, label + ': saved native actual font floor')


def validate_native_pair(before, after, label, fixed=False, floor=8):
    fields = ('text', 'messages', 'actors') if 'messages' in after else ('text', 'edges')
    prior.prior.validate_pair(before, after, label, fields, floor=floor, budget=1 if fixed else 3)
    require(after['native']['overlappingLabels'] == 0 and not after.get('broken'), label + ': actual native geometry findings')
    require(isfinite(after['minPaintPt']) and after['minPaintPt'] >= floor-.01, label + ': actual native physical type')
    if 'orientationPolicy' in after['native']:
        require(after['native']['selectedDirection'] == after['native']['sourceDirection'], label + ': authored native direction')
    if fixed:
        require(after['geometry'] == before['geometry'], label + ': fixed native geometry changed')


def validate_native_paper(row, paper, label, minimum=8):
    """Recompute physical limits, including an explicitly requested font floor."""
    millimetres = {'A4': (180, 267), 'A5': (118, 180)}[paper]
    bounds = dict(zip(('widthPt', 'heightPt'), [value*72/25.4 for value in millimetres]))
    dimensions = row['dimensions']
    require(all(isfinite(dimensions[key]) and dimensions[key] > 0 for key in bounds), label + ': finite native dimensions')
    overflow = {key for key in bounds if dimensions[key]-bounds[key] > 2.220446049250313e-16*8*max(dimensions[key], bounds[key])}
    require(row['fits'] == (not overflow), label + ': physical native fit differs from dimensions')
    expected = {('paper.overflow', 'paper.' + key) for key in overflow}
    body = row['native']['smallestTextPt']
    require(isfinite(body), label + ': finite native typography')
    if body + .00001 < minimum:
        expected.add(('paper.below-minimum', 'svg.body'))
    validate_inventory([(item['code'], item['path']) for item in row['diagnostics']], expected, label + ' physical diagnostics')
    for item in row['diagnostics']:
        if item['code'] == 'paper.overflow':
            axis = item['path'].split('.')[-1]
            require(abs(item['actual']-dimensions[axis]) < .001 and abs(item['expected']-bounds[axis]) < .001, label + ': actual paper diagnosis')
        else:
            require(item['expected'] == minimum and abs(item['actual']-body) < .001, label + ': actual custom minimum diagnosis')


def check_native_refinements(engine, core):
    inspector = driver('inspect_native_refinements')
    specs = inspector.manuscripts()
    require(len(specs) == 9, 'native refinements: complete source inventory')
    report = receipt('native/native-refinements-' + engine, core, engine, baseline=True)
    expected = {spec['id'] + '-' + paper: spec for spec in specs for paper in PAPERS}
    validate_inventory(report['cases'], expected, 'native refinement conditions')
    improved, limits = [], []
    for key, pair in report['cases'].items():
        spec = expected[key]
        for phase in ('before', 'after'):
            row = pair[phase]
            require(row['sourceSHA256'] == sha256(spec['source'].encode()).hexdigest() and row['type'] == spec['type'], key + ': native authored source/type')
            require(row['sourcePreserved'] and row['svgFile'] == f'svg/{key}-{phase}-{engine}.svg', key + ': native source and saved path')
            raw = (OUT / 'native' / row['svgFile']).read_text()
            require(sha256(raw.encode()).hexdigest() == row['svgSHA256'], key + ': native saved SVG bytes')
            validate_saved_native_svg(raw, row, key + '-' + phase)
            validate_native_paper(row, key.rsplit('-', 1)[1], key + '-' + phase)
        before, after = pair['before'], pair['after']
        validate_native_pair(before, after, key)
        if after['fits'] and not before['fits']:
            improved.append(key)
        if not after['fits']:
            require(key.rsplit('-', 1)[1] in spec.get('allowPaperOverflow', []), key + ': undeclared native paper limit')
            limits.append(key)
    validate_inventory(report['fixed'], [spec['id'] for spec in specs], 'native fixed controls')
    for key, pair in report['fixed'].items():
        validate_native_pair(pair['before'], pair['after'], key, fixed=True)
        for phase, row in pair.items():
            validate_native_paper(row, 'A5', key + ' fixed ' + phase)
    validate_inventory(report['customFloor'], [spec['id'] for spec in specs[:2]], 'native custom minimum controls')
    for key, row in report['customFloor'].items():
        baseline = report['cases'][key + '-A5']['before']
        fields = ('text', 'messages', 'actors') if 'messages' in row else ('text', 'edges')
        require(row['sourcePreserved'] and all(row[field] == baseline[field] for field in fields), key + ': custom minimum meaning')
        require(row['minPaintPt'] >= 9.99 and row['native']['smallestTextPt'] >= 9.999 and 1 <= row['native']['considered'] <= 3, key + ': custom native minimum')
        validate_native_paper(row, 'A5', key + ' custom minimum', minimum=10)
    twelve = report['cases']['sequence-readable-twelve-limit-A5']['after']
    require(twelve['fits'] and not twelve['diagnostics'] and twelve['minPaintPt'] >= 8.99 and len(twelve['actorRows']) == 12, 'native: twelve actors must fit A5 at 9 pt')
    require(all(len(actor['lines']) == 2 and all(len(line) == 2 for line in actor['lines']) for actor in twelve['actorRows']), 'native: twelve authored names use two readable lines')
    review = report['cases']['state-review-lr-preserve-A4']['after']
    require(review['fits'] and not review['diagnostics'] and review['minPaintPt'] >= 8.99, 'native: long state names must fit A4 at 9 pt')
    return {'sources': len(specs), 'conditions': len(expected), 'fixedControls': len(specs),
            'customMinimumControls': len(report['customFloor']), 'improved': improved, 'knownPaperLimits': limits}


def check_sequence_density(engine, core):
    inspector = driver('inspect_sequence_density')
    source = inspector.manuscripts()
    report = receipt('native/sequence-density-' + engine, core, engine, baseline=True)
    validate_inventory(report['cases'], {name + '-' + paper for name in source for paper in PAPERS}, 'sequence density')
    require(report['sourceSHA256'] == {name: sha256(text.encode()).hexdigest() for name, text in source.items()} and not report['failures'], 'sequence density: source identity/failures')
    improved, limited = [], []
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        prior.prior.validate_pair(before, after, key, ('text', 'actors', 'messages'))
        for phase, row in pair.items():
            validate_native_paper(row, key.rsplit('-', 1)[1], key + '-' + phase)
        require(after['native']['overlappingLabels'] == 0, key + ': sequence label overlap')
        if after['fits'] and not before['fits']:
            improved.append(key)
        if not after['fits']:
            limited.append(key)
    for key, floor in (('twelve-limit-A5', 9), ('sequence-eight-handoff-A5', 8)):
        row = report['cases'][key]['after']
        require(row['fits'] and not row['diagnostics'] and row['native']['smallestTextPt'] >= floor-.01, key + ': readable A5 participants')
    for key, floor, budget in (('fixed', 8, 1), ('customFloor', 10, 3)):
        row = report[key]
        baseline = report['cases']['sequence-eight-handoff-A5']['before']
        require(row['sourcePreserved'] and all(row[field] == baseline[field] for field in ('text', 'actors', 'messages')), key + ': sequence control meaning')
        require(row['native']['smallestTextPt'] >= floor-.001 and 1 <= row['native']['considered'] <= budget, key + ': sequence control minimum/budget')
        validate_native_paper(row, 'A5', key, minimum=floor)
    return {'sources': len(source), 'conditions': len(report['cases']), 'improved': improved, 'knownPaperLimits': limited, 'fixedAndCustomMinimumPreserved': True}


def check_branch_shapes(engine, core):
    from proof_branch_shapes import SHAPES, manuscript
    report = read('flow/branch-shapes-' + engine)
    require(report['bundles'] == {'rc16': RC16_CORE_SHA256, 'rc17': core}, 'branch shapes: frozen renderers')
    validate_environment(report['environment'], engine)
    require(report['browser'] == PIN[engine] and not report['externalRequests'], 'branch shapes: fixed offline browser')
    require(sha(ROOT / 'scripts/proof_branch_shapes.py') == archived_verification()['reviewFilesSHA256']['scripts/proof_branch_shapes.py'], 'branch shapes: unchanged inspection corpus')
    expected = {f'{shape}-{direction}-{depth}-{paper}' for shape in SHAPES for direction in ('TB', 'BT', 'LR', 'RL') for depth in (0, 2) for paper in PAPERS}
    validate_inventory(report['cases'], expected, 'branch shapes')
    totals = {'before': 0, 'after': 0}
    for key, pair in report['cases'].items():
        shape, direction, depth, _ = key.split('-')
        checksum = sha256(manuscript(shape, direction, int(depth)).encode()).hexdigest()
        require(set(pair) == {'rc16', 'rc17'} and all(row['sourceSHA256'] == checksum and row['ok'] and row['sourcePreserved'] for row in pair.values()), key + ': exact branch manuscript')
        prior.validate_flow_pair(pair['rc16'], pair['rc17'], key, no_more_bends=True)
        prior.validate_ordinary_edges(pair['rc16'], pair['rc17'], key)
        totals['before'] += pair['rc16']['bends']
        totals['after'] += pair['rc17']['bends']
    return {'outputs': len(expected), 'ordinaryBends': totals}


def check_folds(engine, core):
    from check_folded_papers import specimens
    require(sha(ROOT / 'scripts/check_folded_papers.py') == archived_verification()['reviewFilesSHA256']['scripts/check_folded_papers.py'], 'folds: unchanged semantic/SVG inspector')
    sources = specimens()
    expected = {key + '-' + paper for key in sources for paper in PAPERS}
    settings = {'off', 'linear', 'branches', 'linear-elongated', 'branches-elongated'}
    outcomes = {}
    for typography in ('fixed', 'auto'):
        stem = 'flow/folds-' + ('auto-' if typography == 'auto' else '')
        reports = [receipt(stem + 'before-' + engine, RC16_CORE_SHA256, engine), receipt(stem + engine, core, engine)]
        rows = []
        for report in reports:
            require(report['paperFit'] == typography and report['strictEnvironment'], 'folds: explicit automatic/fixed typography')
            require(report['documents'] == len(sources) and report['combinations'] == len(expected)*len(settings), 'folds: complete combinations')
            validate_inventory([row['case'] + '-' + row['paper'] for row in report['records']], expected, 'fold conditions')
            rows.append({row['case'] + '-' + row['paper']: row for row in report['records']})
            for row in report['records']:
                require(row['sourceSHA256'] == sha256(sources[row['case']][1].encode()).hexdigest() and set(row['results']) == settings, 'folds: source/options')
        require([report['version'] for report in reports] == ['0.1.0-rc.16', RELEASE], 'folds: measured versions')
        for key, row in rows[1].items():
            for mode, current in row['results'].items():
                before = rows[0][key]['results'][mode]
                require(all(current[field] == before[field] for field in ('semanticSignature', 'nodes', 'edges', 'arrows')), key + ': folded meaning')
                require(not before['fits'] or current['fits'], key + ': new folded paper limit')
                require(current['minTextPt'] >= 7.49 and current['crossings'] <= before['crossings'], key + ': folded type/crossings')
                if typography == 'fixed':
                    require(current['minTextPt'] >= before['minTextPt']-.001, key + ': fixed typography')
                else:
                    require(current['sourcePreserved'] and current['bodyPt'] >= min(9, before['bodyPt'])-.01, key + ': automatic source/normal-size type')
                require(not current['diagnostics'] if current['fits'] else {item['code'] for item in current['diagnostics']} == {'paper.overflow'}, key + ': explicit fold diagnostics')
        recomputed = {setting: sum(bool(row['results'][setting]['fold']) for row in reports[1]['records']) for setting in settings}
        require(reports[1]['folded'] == recomputed, 'folds: recomputed selected totals')
        outcomes[typography] = {'sources': len(sources), 'paperModes': len(expected)*len(settings), 'folded': recomputed}
    return outcomes


def check_native_smoke(engine, core):
    result = {}
    historical = archived_verification()
    for name, count in (('git-release-tags', 12), ('class-compartments', 8), ('small-native-paper', 8)):
        inspector = 'tests/inspect_' + ('git_tags' if name == 'git-release-tags' else name.replace('-', '_')) + '.py'
        require(sha(ROOT / inspector) == historical['reviewFilesSHA256'][inspector], name + ': unchanged inspection corpus')
        reference = 'flow/' + name + '-' + engine + '.json'
        require(sha(ROOT / 'evidence/rc16' / reference) == historical['evidenceSHA256'][reference], name + ': RC16 case reference')
        expected = json.loads((ROOT / 'evidence/rc16' / reference).read_text())['cases']
        report = receipt('flow/' + name + '-' + engine, core, engine, baseline=True)
        validate_inventory(report['cases'], expected, name)
        require(len(expected) == count, name + ': source count')
        for key, pair in report['cases'].items():
            before, after = pair['before'], pair['after']
            require(after['fits'] and after['text'] == before['text'], key + ': native text/paper')
            if name == 'git-release-tags':
                require(not after['diagnostics'] and after['overlaps'] == 0 and after['graph'] == before['graph'], key + ': Git meaning')
                if key.startswith('vertical-tags-'):
                    require(after['polygons'] == before['polygons'], key + ': rotated tags')
            elif name == 'class-compartments':
                require(after['sourcePreserved'] and not after['infringements'] and after['links'] == before['links'], key + ': class compartments')
            else:
                require(after['originalSource'] and not after['diagnostics'] and all(after[field] == before[field] for field in ('markers', 'connections', 'relations')), key + ': native source/symbols')
                require(after['native']['overlappingLabels'] == 0 and after['isolatedTaskGlyphs'] == 0 and after['native']['smallestTextPt'] >= before['native']['smallestTextPt']-.001, key + ': native labels/type')
        result[name] = count
    return result


def check_orientation(engine, core):
    from check_generated_native import cases
    report = receipt('orientation/orientation-' + engine, core, engine, baseline=True)
    sources = {row['id']: row for row in cases() if row['type'] in ('classDiagram', 'stateDiagram-v2', 'erDiagram')}
    validate_inventory(report['cases'], {key + '-' + paper for key in sources for paper in PAPERS}, 'orientation conditions')
    improved = []
    for key, variants in report['cases'].items():
        require(set(variants) == {'before-preserve', 'after-preserve', 'after-auto'}, key + ': orientation variants')
        spec = sources[key.rsplit('-', 1)[0]]
        for policy in ('preserve', 'auto'):
            row = variants['after-' + policy]
            budget = (4 if spec['type'] == 'erDiagram' else 3) + int(policy == 'auto')
            prior.prior.validate_pair(variants['before-preserve'], row, key + '-' + policy, ('text', 'edges'), budget=budget)
            require(not row['broken'], key + ': SVG references')
            native = row['native']
            require(native['orientationPolicy'] == policy and native['orientationStatus'] in ('preserved', 'compared', 'not-needed'), key + ': orientation audit')
            if policy == 'preserve':
                require(native['selectedDirection'] == native['sourceDirection'], key + ': authored native direction')
            if policy == 'auto' and spec['id'].endswith('-lr'):
                require(row['fits'], key + ': horizontal opt-in fit')
            if policy == 'auto' and row['fits'] and not variants['after-preserve']['fits']:
                improved.append(key)
    fixed, minimum = report['fixed'], report['largerMinimum']
    require(fixed['sourcePreserved'] and fixed['native']['selectedDirection'] == 'LR' and fixed['native']['considered'] == 1 and fixed['native']['orientationStatus'] == 'fixed', 'orientation: fixed direction')
    require(minimum['sourcePreserved'] and minimum['native']['smallestTextPt'] >= 9.999, 'orientation: custom minimum')
    validate_inventory(report['skipped'], {'source-limit', 'ambiguous-source', 'label-limit', 'candidate-unavailable'}, 'orientation bounded fallback')
    for status, row in report['skipped'].items():
        require(row['ok'] and row['sourcePreserved'] and row['native']['orientationStatus'] == status and row['native']['considered'] <= 4, 'orientation fallback: ' + status)
        if status != 'candidate-unavailable':
            require(row['native'].get('selectedDirection') in (None, 'LR'), 'orientation fallback direction: ' + status)
    validate_inventory(report['ui'], {'recipeV6', 'v5PreservesDirection', 'reload', 'conditionalPaper', 'fixedRespected', 'unsupportedDiagnosed', 'engineeringControl', 'mobileWidth'}, 'orientation user controls')
    require(all(report['ui'].values()), 'orientation: UI checks failed')
    return {'sourcePaperCases': len(report['cases']), 'renderedComparisons': len(report['cases'])*3, 'optInImprovements': improved, 'ui': report['ui']}


def check_local_directions(engine, core):
    path = ROOT / 'evidence/rc16/local-directions/run.py'
    require(sha(path) == archived_verification()['evidenceSHA256']['local-directions/run.py'], 'local directions: immutable inspection corpus')
    specification = spec_from_file_location('rc17_local_direction_reference', path)
    inspector = module_from_spec(specification)
    specification.loader.exec_module(inspector)
    specs = {spec['id']: spec for spec in inspector.declarations()}
    report = receipt('local-directions/local-directions-' + engine, core, engine, baseline=True, strict=True)
    require(len(specs) == 16 and report['options'] == {'paper': 'A5', 'paperFit': 'auto', 'mode': 'view'} and not report['failures'], 'local directions: complete successful scope')
    validate_inventory(report['cases'], specs, 'local direction inventory')
    source_inventory(report, list(specs.values()), 'local directions')
    totals = {'before': 0, 'after': 0}
    for key, pair in report['cases'].items():
        spec = specs[key]
        require(pair['spec'] == spec and not pair['regressions'] and (ROOT / spec['path']).read_text() == spec['source'], key + ': authored local direction source')
        ordinary = {}
        for phase in ('before', 'after'):
            row = pair[phase]
            require(row['paper'] == 'A5', key + ': local A5 paper')
            validate_flow_row(row, spec, key + '-' + phase, current=phase == 'after')
            require(row['groupDirections'] == spec['authoredGroupDirections'] == {group['id']: group['direction'] for group in row['layout']['groups']}, key + ': local group directions')
            require(all(group.get('parent') == spec['parents'].get(group['id']) for group in row['layout']['groups']), key + ': group hierarchy')
            require(row['independentContacts'] == inspector.contacts(row['layout']), key + ': recomputed independent contacts')
            saved_flow('local-directions', key, phase, engine, row)
            selected = [edge for edge in row['layout']['edges'] if [edge['start'], edge['end']] in spec['ordinaryPairs']]
            validate_inventory([(edge['start'], edge['end']) for edge in selected], [tuple(pair) for pair in spec['ordinaryPairs']], key + ' ordinary pairs')
            ordinary[phase] = {edge['id']: prior.edge_bends(edge) for edge in selected}
            require(ordinary[phase] == {edge['id']: edge['bends'] for edge in row['ordinaryEdges']}, key + ': recomputed ordinary bends')
            totals[phase] += sum(ordinary[phase].values())
        before, after = pair['before'], pair['after']
        validate_painted_pair(before, after, key, allow_nominal=True)
        require(set(ordinary['after']) == set(ordinary['before']) and all(bends <= ordinary['before'][edge] for edge, bends in ordinary['after'].items()), key + ': individual ordinary edge regression')
        require(not after['diagnostics'] and len(after['independentContacts']) <= len(before['independentContacts']) and after['layout']['printFit']['contacts'] <= before['layout']['printFit']['contacts'], key + ': contact/diagnostic regression')
    return {'sources': len(specs), 'paper': 'A5', 'ordinaryBends': totals, 'producerSHA256': sha(path)}


def check_performance(engine, core):
    from benchmark_routing_readability import sources, stress_sources
    report = receipt('flow/performance-' + engine, core, engine, baseline=True, strict=True)
    corpus = sources()
    validate_inventory(report['cases'], corpus, 'performance sources')
    require(report['sourceSHA256'] == {key: sha256(value.encode()).hexdigest() for key, value in corpus.items()}, 'performance: exact source bytes')
    require(report['warmups'] == 1 and report['samples'] == 7 and report['paper'] == 'A5' and report['mode'] == 'view' and report['paperFit'] == 'auto' and report['marginMm'] == 15 and report['plannedScale'] == 1 and report['clock'] == 'browser performance.now()', 'performance: complete protocol')
    for key, pair in report['cases'].items():
        prior.validate_performance_pair(pair['before'], pair['after'], key, report['samples'])
    stress = receipt('flow/stress-' + engine, core, engine, baseline=True, strict=True)
    require(stress['versions'] == {'before': '0.1.0-rc.16', 'after': RELEASE}, 'stress: runtime versions')
    require(stress['paper'] == 'A5' and stress['samples'] == 1 and stress['timerIntervalMs'] == 16 and stress['edgeLimit'] == 500 and stress['fallbacks'] == ['mermaid'] and stress['clock'] == 'browser performance.now()', 'stress: unchanged protocol/edge limit')
    stress_corpus = stress_sources()
    validate_inventory(stress['cases'], stress_corpus, 'stress conditions')
    require(stress['sourceSHA256'] == {key: sha256(row['source'].encode()).hexdigest() for key, row in stress_corpus.items()}, 'stress: authored source bytes')
    for key, pair in stress['cases'].items():
        spec = stress_corpus[key]
        prior.validate_stress_pair(pair['before'], pair['after'], spec['sourceEdges'], spec['mode'], key)
    return {'sources': len(corpus), 'samplesPerSource': 7,
            'medianRangeMs': [min(pair['after']['medianMs'] for pair in report['cases'].values()), max(pair['after']['medianMs'] for pair in report['cases'].values())],
            'maximumMs': max(pair['after']['maxMs'] for pair in report['cases'].values()),
            'stress': {'conditions': len(stress_corpus), 'samplesPerCondition': 1, 'sourceEdgeLimit': 500,
                       'maximumElapsedMs': max(pair['after']['elapsedMs'] for pair in stress['cases'].values()),
                       'maximumTimerGapMs': max(pair['after']['maxTimerGapMs'] for pair in stress['cases'].values()), 'atLimit': stress['cases']['500-view']}}


def check_reader(engine, core):
    from make_refinement_reader import REPORTED, manuscripts
    report = read('reader-' + engine)
    validate_environment(report['browser'], engine)
    require(report['strictEnvironment'] and not report['pageErrors'] and not report['externalRequests'], 'reader: fixed offline browser')
    require(report['pageSHA256'] == sha(OUT / 'index.html') and report['fontSHA256'] == sha(ROOT / 'evidence/rc10/systems/editor-font.js'), 'reader: current page/font bytes')
    require(report['measurementsSHA256'] == sha(OUT / 'cases/current-chromium.json'), 'reader: current measurement bytes')
    specs = manuscripts()
    require(report['cases'] == len(specs) == 33 and report['search'], 'reader: complete catalogue/search')
    require(report['typeFilter'] == ['flowchart', 'sequenceDiagram', 'stateDiagram-v2'], 'reader: all relevant types')
    validate_inventory([(row['width'], row['fontPx'], row['paper']) for row in report['layout']],
                       {(width, font, paper) for width, font in ((1440, 16), (390, 16), (320, 32)) for paper in PAPERS}, 'reader viewport/type size')
    require(all(row['horizontalOverflow'] <= 1 and not row['missingGlyphs'] for row in report['layout']), 'reader: overflow/glyphs')
    match = re.search(r'<script(?=[^>]*\bid=["\']records["\'])[^>]*>(.*?)</script>', (OUT / 'index.html').read_text(), re.S)
    require(match is not None, 'reader: source payload')
    payload = json.loads(match.group(1))
    require(list(payload) == [spec['id'] for spec in specs], 'reader: exact manuscript order')
    require({key for key, row in payload.items() if row['baselineFigures']} == set(REPORTED), 'reader: exact baseline manuscript set')
    measured = receipt('cases/current-chromium', core, 'chromium', strict=True)
    current = {row['id']: row for row in measured['cases']}
    baseline = receipt('cases/before-chromium', RC16_CORE_SHA256, 'chromium', strict=True)
    require(baseline['version'] == '0.1.0-rc.16' and baseline['mode'] == 'view' and baseline['theme'] == 'sumikei', 'reader: explicit RC16 view baseline')
    validate_inventory([row['id'] for row in baseline['cases']], REPORTED, 'reader baseline sources')
    old = {row['id']: row for row in baseline['cases']}
    comparisons = set()
    for spec in specs:
        key = spec['id']
        row, source = payload[key], current[key]
        require(row['type'] == spec['type'] and set(row['papers']) == PAPERS and source['sourceSHA256'] == sha(spec['sourcePath']), key + ': reader exact source/type')
        require(set(row['baselineFigures']) == (PAPERS if key in REPORTED else set()), key + ': reader baseline papers')
        for paper, result in row['papers'].items():
            item = source['papers'][paper]
            require(result['ok'] == item['ok'] and result['printable'] == (item['ok'] and not item['diagnostics']), key + ': reader outcome')
            require(result['diagnostics'] == [diagnostic['message'] for diagnostic in item['diagnostics']], key + ': reader must retain exact diagnosis')
            if item['ok']:
                require(result['image'] == f'figures/{key}-{paper}.svg', key + ': reader current drawing path')
                raw = (OUT / 'cases/current-svg' / f'{key}-{paper}.svg').read_text()
                portable = (OUT / result['image']).read_text()
                validate_saved_drawing(raw, portable, item['svgSHA256'], sha(OUT / result['image']), key)
            else:
                require(result['image'] is None and not result['printable'], key + ': reader failed proof cannot present a drawing')
            if key not in REPORTED:
                continue
            previous, declaration = row['baselineFigures'][paper], old[key]
            before = declaration['papers'][paper]
            prior.prior.validate_visible(before, key + ' RC16 ' + paper)
            require(not before['diagnostics'] if before['fits'] else {item['code'] for item in before['diagnostics']} == {'paper.overflow'}, key + ': honest baseline paper diagnostic')
            require(previous['sourceSHA256'] == declaration['sourceSHA256'] == source['sourceSHA256'], key + ': unchanged baseline source')
            require(previous['coreSHA256'] == RC16_CORE_SHA256 and previous['diagnostics'] == [item['message'] for item in before['diagnostics']], key + ': baseline core/diagnostics')
            require(previous['image'] == 'figures/before-' + before['svgFile'], key + ': baseline figure path')
            raw = (OUT / 'cases/before-svg' / before['svgFile']).read_text()
            require(previous['rawSHA256'] == before['svgSHA256'], key + ': exact measured baseline SVG')
            validate_saved_drawing(raw, (OUT / previous['image']).read_text(), previous['rawSHA256'], previous['svgSHA256'], key + ' baseline')
            if result['image']:
                comparisons.update((key, paper, width) for width in (1440, 390, 320))
    validate_inventory([(row['id'], row['paper'], row['width']) for row in report['baselineComparisons']], comparisons, 'reader baseline views')
    for row in report['baselineComparisons']:
        require(row['image'] == payload[row['id']]['baselineFigures'][row['paper']]['image'], 'reader: inspected before image')
        current_area, before_area = row['displayAreas']['current'], row['displayAreas']['before']
        require(len(current_area) == len(before_area) == 2 and all(a > 0 and b > 0 and abs(a-b) < .1 for a, b in zip(current_area, before_area)), 'reader: equal before/after display areas')
    return {'manuscripts': len(specs), 'responsiveViews': len(report['layout']), 'baselineSources': len(REPORTED),
            'baselineViews': len(comparisons), 'diagnosedCardsPreserved': sum(not item['ok'] for row in payload.values() for item in row['papers'].values())}


def check_printed(core, measured):
    import fitz
    from make_refinement_reader import manuscripts
    report = receipt('printed', core, 'chromium')
    require(report['measurementsSHA256'] == sha(OUT / 'cases/current-chromium.json'), 'PDF: exact current measurements')
    wanted = [row['id'] for row in manuscripts()]
    sources = {row['id']: row for row in measured['cases'] if row['id'] in wanted}
    require(set(report['books']) == PAPERS, 'PDF: both paper sizes')
    for paper, book in report['books'].items():
        require(book['path'] == f'evidence/rc17/paper-{paper}.pdf' and sha(ROOT / book['path']) == book['sha256'], 'PDF: current file bytes')
        require([row['id'] for row in book['pages']] == wanted and [row['page'] for row in book['pages']] == list(range(1, len(wanted)+1)), 'PDF: page inventory/order')
        with fitz.open(ROOT / book['path']) as pdf:
            require(len(pdf) == len(wanted), 'PDF: actual page count')
            for page in book['pages']:
                source = sources[page['id']]
                item = source['papers'][paper]
                require(page['sourceSHA256'] == source['sourceSHA256'] and page['type'] == source['type'], 'PDF: authored source/type')
                sheet = pdf[page['page']-1]
                region = sheet.rect + (0, 14.5*72/25.4, 0, -13*72/25.4)
                actual_text = ''.join(sheet.get_text(clip=region).split())
                spans = [span for block in sheet.get_text('dict', clip=region)['blocks'] if 'lines' in block
                         for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                require(spans and abs(min(span['size'] for span in spans)-page['minTextPt']) < .001, 'PDF: actual printed font size')
                if item['ok'] and not item['diagnostics']:
                    require(page['outcome'] == 'drawn' and page['anchors'] == source['anchors'], 'PDF: drawn source anchors')
                    require(abs(page['minTextPt']-item['minPt']) < .3 and page['minTextPt'] >= 7.49 and min(page['marginsMm']) > 14.7 and len(sheet.get_drawings()) >= 2, 'PDF: actual drawing/font/margins')
                    raw = (OUT / 'cases/current-svg' / f'{page["id"]}-{paper}.svg').read_text()
                    printed = (OUT / 'figures' / f'{page["id"]}-{paper}.svg').read_text()
                    require(page['measuredSvgSHA256'] == item['svgSHA256'], 'PDF: exact measured drawing')
                    validate_saved_drawing(raw, printed, item['svgSHA256'], page['svgSHA256'], page['id'])
                    anchors = page['anchors']
                else:
                    require(page['outcome'] == 'diagnosed' and page['minTextPt'] >= 9.5, 'PDF: readable diagnosis instead of a fitting claim')
                    require(page['codes'] == [diagnostic['code'] for diagnostic in item['diagnostics']] and page['messages'] == [diagnostic['message'] for diagnostic in item['diagnostics']], 'PDF: exact diagnostic content')
                    anchors = page['messages']
                require(all(''.join(anchor.split()) in actual_text for anchor in anchors), 'PDF: actual preserved text')
    require(report['physicalPrinterChecked'] is False, 'PDF: physical printer unmeasured')
    return report


def check_runtime(core, supplied):
    record = receipt('runtime', core)
    require(record['previousArchiveSHA256'] == RC16_ZIP_SHA256, 'runtime: RC16 archive reference')
    with TemporaryDirectory() as temporary:
        target = Path(temporary) / 'runtime.zip'
        create_runtime(target, host_mermaid=ROOT / 'comparison/vendor/mermaid-12.2.0.min.js')
        require(sha(target) == record['runtimeSHA256'], 'runtime: reproducible archive')
        if supplied is not None:
            require(sha(supplied) == record['runtimeSHA256'], 'runtime: supplied archive')
    for engine in ENGINES:
        row = read('runtime-' + engine)
        require(row['engine'] == engine and row['version'] == PIN[engine] and not row['externalRequests'], 'runtime: fixed offline browser')
        require(row['archiveSHA256'] == record['runtimeSHA256'], 'runtime: tested archive')
        require(row['runtime']['version'] == row['outcome']['version'] == RELEASE and row['runtime']['scripts']['dist/zugumi.js'] == core, 'runtime: release/core')
        require(row['outcome']['bridge'] and [item['engine'] for item in row['outcome']['rows']] == ['print', 'mermaid', 'beautiful'], 'runtime: host bridge/engines')
        require(all(item['sourcePreserved'] and item['terminalLabel'] for item in row['outcome']['rows']), 'runtime: authored source/labels')
        require(len(row['cyclicProof']) == 4 and all(item['fits'] and item['edges'] == 5 for item in row['cyclicProof']), 'runtime: cyclic meaning/themes')
        host = row['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: physical host graph')
        require(abs(host['usableMm']-220) < .025 and abs(host['drawnMm']-220) < .025, 'runtime: physical height')
    return record


def check_implementation_scope():
    historical = archived_verification()['reviewFilesSHA256']
    changed = {'src/native-sequence.ts', 'src/native-state.ts', 'src/standard-diagram.ts',
               'src/request.ts', 'src/native-print.ts'}
    def retained(name):
        return name.startswith('src/') and not name.startswith('src/layout/') and name != 'src/index.ts' and name not in changed
    expected = {name: value for name, value in historical.items() if retained(name)}
    actual = {'src/' + name: value for name, value in file_manifest(ROOT / 'src').items() if retained('src/' + name)}
    require(actual == expected, 'implementation: unreviewed native implementation changed')
    index = (ROOT / 'src/index.ts').read_text().replace(RELEASE, '0.1.0-rc.16')
    require(sha256(index.encode()).hexdigest() == historical['src/index.ts'], 'implementation: public entry changed beyond release version')
    return {'unchangedNativeFiles': len(expected), 'changedNativeFiles': sorted(changed),
            'entryVersionOnly': True, 'historicalVerificationSHA256': RC16_VERIFICATION_SHA256}


def audit_receipt_cores(core):
    references = {'cases/before-chromium.json'} | {f'flow/folds-{kind}before-{engine}.json' for engine in ENGINES for kind in ('', 'auto-')}
    for file in OUT.rglob('*.json'):
        if file.name == 'verification.json':
            continue
        record = json.loads(file.read_text())
        if not isinstance(record, dict) or 'coreSHA256' not in record:
            continue
        relative = file.relative_to(OUT).as_posix()
        require(record['coreSHA256'] == (RC16_CORE_SHA256 if relative in references else core), relative + ': stale evidence core')


def verify(previous=None, runtime=None):
    require(json.loads((ROOT / 'package.json').read_text())['version'] == RELEASE, 'RC17 verifier called for another release')
    if previous is not None:
        require(sha(previous) == RC16_ZIP_SHA256, 'Wrong RC16 source archive')
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    require(core == RC17_CORE_SHA256, 'RC17: unfrozen distribution core')
    checks = {'previousArchiveSHA256': RC16_ZIP_SHA256, 'nativeImplementation': check_implementation_scope()}
    measured = None
    for engine in ENGINES:
        current, catalogue = check_catalogue(engine, core)
        if engine == 'chromium':
            measured = current
        checks[engine] = {'catalogue': catalogue, 'japaneseWrap': check_japanese_wrap(engine, core),
                          'selfLoops': check_self_loops(engine, core), 'routing': check_routing(engine, core),
                          'branchShapes': check_branch_shapes(engine, core), 'folds': check_folds(engine, core),
                          'localDirections': check_local_directions(engine, core), 'nativeSmoke': check_native_smoke(engine, core),
                          'nativeRefinements': check_native_refinements(engine, core), 'sequenceDensity': check_sequence_density(engine, core),
                          'orientation': check_orientation(engine, core), 'reader': check_reader(engine, core),
                          'performance': check_performance(engine, core), 'densePerformance': check_dense_performance(engine, core)}
    require(checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes'], 'catalogue: browser outcomes differ')
    printed = check_printed(core, measured)
    runtime_record = check_runtime(core, runtime)
    audit_receipt_cores(core)
    target = OUT / 'verification.json'
    folders = ('src', 'scripts', 'tests', 'engineering', 'fixtures', 'evidence/rc10/systems', 'distribution')
    result = {'release': RELEASE, 'unit': unit_results(), 'pythonTests': python_checks(), 'guideLinksChecked': local_links(),
              'browserChecks': checks, 'runtimeSHA256': runtime_record['runtimeSHA256'], 'bundleSHA256': bundles,
              'comparisonSHA256': comparison_hashes(), 'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder + '/' + name: value for folder in folders for name, value in file_manifest(ROOT / folder).items()},
              'engineeringBooks': {paper: book['sha256'] for paper, book in printed['books'].items()},
              'historicalEvidence': 'RC1–RC16 records remain historical. All RC17 current receipts bind to the frozen RC17 core. RC16 reference renders preserve the archived authored sources; their core and full archive are pinned separately. Physical printing and macOS WKWebView remain unmeasured.',
              'physicalPrinterChecked': False}
    write_json(target, result)
    print(RELEASE, result['unit'], result['pythonTests'], result['guideLinksChecked'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--runtime', type=Path)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
