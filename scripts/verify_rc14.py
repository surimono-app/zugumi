"""Bind RC14 acceptance evidence to its exact source, SVG, PDF and runtime bytes.

Earlier release evidence is historical. Generated stress cases that still exceed
paper size remain recorded failures; only regressions and missing content are
rejected by that stress-corpus gate. The curated catalogue has stricter gates.
"""

import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from browser_env import PIN, ROOT, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from check_generated_native import cases as generated_cases
from measure_paper_reference import without_orientation
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / 'evidence/rc14'
ENGINES = ('chromium', 'webkit')
PAPERS = {'A4', 'A5'}
RC13_ZIP_SHA256 = '20aec4dfda978e5a320fc58ad2b76cc5da1b74921e6f37b543701be7de91ddaf'
RC13_CORE_SHA256 = '6e23ea0b766fdaf66be2c8ca7c0e2cef0abee4a1615e62bb4a29249dbd1c6229'


def require(condition, description):
    if not condition:
        raise ValueError(description)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((OUT / (name + '.json')).read_text())


def validate_environment(env, engine):
    require(env['engine'] == engine and env[engine] == PIN[engine], f'{engine}: browser environment')
    for key in ('playwrightPython', 'pillowPython'):
        require(env[key] == PIN[key], f'{engine}: {key}')
    for name, checksum in PIN['fonts'].items():
        font = env['fonts'][name]
        require(font['family'] == name and font['sha256'] == checksum, f'{engine}: font {name}')
        require(all(font[k] == v for k, v in PIN['fontFaces'][name].items()), f'{engine}: font face {name}')


def validate_visible(item, label, candidate_budget=3, expected_overlaps=0):
    require(item['ok'] and item['sourcePreserved'], label + ': output/source')
    for key in ('missing', 'outside', 'broken'):
        require(not item[key], label + ': ' + key)
    require(item['labels'] > 0, label + ': visible labels')
    require(item['minPt'] >= 7.5 - 0.001, label + ': font below 7.5 pt')
    for axis in ('Width', 'Height'):
        measured = item[axis.lower() + 'Pt']
        reported = item['reported' + axis + 'Pt']
        require(measured > 0 and abs(measured - reported) < 0.06, label + ': measured ' + axis)
    profile = item.get('profile')
    if profile:
        require(profile['overlappingLabels'] == expected_overlaps and all(profile[k] == 0 for k in ('outsideLabels', 'overfullLabels')), label + ': native geometry')
        require(1 <= profile['considered'] <= candidate_budget, label + ': candidate budget')


def validate_page(item, label, paper, expected_codes=(), allow_overflow=False, candidate_budget=3):
    require(item['sourcePreserved'], label + ': source changed')
    codes = [d['code'] for d in item['diagnostics']]
    if expected_codes:
        require(not item['ok'] and sorted(codes) == sorted(expected_codes), label + ': expected source diagnostic')
        return 'diagnosed'
    if allow_overflow and not item['ok'] and codes and set(codes) == {'paper.overflow'}:
        visible = item.get('overflowInspection', {})
        validate_visible(visible, label + ': overflow inspection', candidate_budget)
        require(not visible['fits'], label + ': overflow must remain a paper failure')
        require(visible['diagnostics'] and all(d['code'] == 'paper.overflow' for d in visible['diagnostics']), label + ': overflow inspection diagnostics')
        return 'paper-limit'
    require(not codes, label + ': unexpected diagnostics ' + str(codes))
    validate_visible(item, label, candidate_budget)
    require(item['fits'], label + ': not in paper')
    width, height = {'A4': (180, 267), 'A5': (118, 180)}[paper]
    require(item['widthPt'] <= width * 72 / 25.4 + 0.06, label + ': width')
    require(item['heightPt'] <= height * 72 / 25.4 + 0.06, label + ': height')
    return 'printed'


def validate_author_warning(item, baseline, label, paper, candidate_budget=3):
    require(item['ok'] and baseline['ok'] and item['fits'] and baseline['fits'], label + ': author warning must retain fitting SVG')
    require(item['diagnostics'] == baseline['diagnostics'] and {d['code'] for d in item['diagnostics']} == {'native-label-geometry'}, label + ': same authored-position warning')
    original = baseline['profile']
    require(original['overlappingLabels'] > 0 and item['profile']['overlappingLabels'] == original['overlappingLabels'], label + ': author overlap must not increase')
    validate_visible(item, label, candidate_budget, original['overlappingLabels'])
    require(item['minPt'] >= baseline['minPt'] - 0.001, label + ': author warning font reduced')
    require(item['labels'] == baseline['labels'] and item['shapes'] == baseline['shapes'], label + ': author warning content count')
    for field in ('widthPt', 'heightPt'):
        require(abs(item[field] - baseline[field]) < 0.06, label + ': author geometry changed')
    width, height = {'A4': (180,267), 'A5': (118,180)}[paper]
    require(item['widthPt'] <= width * 72 / 25.4 + 0.06 and item['heightPt'] <= height * 72 / 25.4 + 0.06, label + ': author warning outside paper')
    return 'author-warning'


def validate_generated(record, baseline, core):
    require(record['coreSHA256'] == core, 'generated: stale core')
    require(record['strictEnvironment'], 'generated: environment must be strict')
    validate_environment(record['browser'], record['browser']['engine'])
    require(not record['externalRequests'] and not record['pageErrors'], 'generated: offline runtime')
    expected = {doc['id']: doc for doc in generated_cases()}
    rows = {doc['id']: doc for doc in record['cases']}
    old = {doc['id']: doc for doc in baseline['cases']}
    require(set(rows) == set(old) == set(expected) and len(rows) == len(record['cases']), 'generated: corpus IDs')
    failures, overflow, asserted = [], [], 0
    for id_, spec in expected.items():
        doc = rows[id_]
        require(doc['type'] == spec['type'] and doc['labels'] == spec['labels'], id_ + ': authored labels')
        require(doc['sourceSHA256'] == sha256(spec['source'].encode()).hexdigest(), id_ + ': source hash')
        require(doc['sourceSHA256'] == old[id_]['sourceSHA256'], id_ + ': baseline source changed')
        require(set(doc['papers']) == PAPERS, id_ + ': papers')
        for paper, item in doc['papers'].items():
            label = id_ + '-' + paper
            if item['ok']:
                validate_page(item, label, paper)
                require(not item['issues'], label + ': unexpected issues')
            else:
                require(item['sourcePreserved'], label + ': source changed')
                codes = [d['code'] for d in item['diagnostics']]
                require(codes and set(codes) == {'paper.overflow'}, label + ': non-paper failure')
                require(set(item['issues']) == {'paper.overflow'}, label + ': hidden failure')
                prior = old[id_]['papers'][paper]
                require(not prior['ok'] and {d['code'] for d in prior['diagnostics']} == {'paper.overflow'}, label + ': new paper overflow')
                visible = item['overflowInspection']
                validate_visible(visible, label + ': overflow inspection')
                require(not visible['fits'], label + ': overflow inspection must retain paper failure')
                require(all(d['code'] == 'paper.overflow' for d in visible['diagnostics']), label + ': view diagnostics')
                failures.append({'id': id_, 'paper': paper, 'issues': item['issues']})
                overflow.append(label)
            asserted += len(spec['labels'])
    require(record['labelAssertionsPlanned'] == record['labelAssertionsRun'] == asserted == 448, 'generated: all-label assertions')
    # Order follows the declared corpus, so compare records by ID and paper.
    key = lambda row: (row['id'], row['paper'])
    require(sorted(record['failures'], key=key) == sorted(failures, key=key), 'generated: failure inventory')
    require(record['passed'] == (not failures), 'generated: success must not hide overflow')
    return {'documents': len(rows), 'paperProofs': len(rows) * 2, 'labelAssertions': asserted,
            'knownPaperOverflows': sorted(overflow), 'missingLabels': 0, 'outsideLabels': 0, 'brokenReferences': 0}


def receipt(name, core, engine=None, strict=False):
    record = read(name)
    require(record['coreSHA256'] == core, name + ': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'), name + ': runtime errors/network')
    env = record.get('environment', record.get('browser'))
    if engine and isinstance(env, dict):
        validate_environment(env, engine)
    elif engine and isinstance(env, str):
        require(env == PIN[engine], name + ': browser version')
    if strict:
        require(record['strictEnvironment'], name + ': strict environment')
    return record


def validate_reference_source(row, authored, reference, label):
    require(row['sourceSHA256'] == sha256(authored.encode()).hexdigest(), label + ': authored source')
    require(row['referenceSourceSHA256'] == sha256(reference.encode()).hexdigest(), label + ': reference source hash')
    require(reference == without_orientation(authored), label + ': equivalent Mermaid body')
    expected = 'remove-new-orientation-comment' if reference != authored else 'unchanged'
    require(row['transformation'] == expected, label + ': reference transformation')


def check_reference(engine):
    baseline = read('cases/reference-' + engine)
    require(baseline['coreSHA256'] == RC13_CORE_SHA256 and baseline['version'] == '0.1.0-rc.13', 'reference: RC13 build')
    require(baseline['strictEnvironment'] and baseline['mode'] == 'proof', 'reference: environment/mode')
    validate_environment(baseline['browser'], engine)
    require(not baseline['externalRequests'] and not baseline['pageErrors'], 'reference: runtime')
    expected = {d['id']: d for d in documents() if d['path'].startswith('fixtures/paper-cases/')}
    rows = {d['id']: d for d in baseline['cases']}
    require(set(rows) == set(expected) and len(rows) == len(baseline['cases']), 'reference: exact manuscript IDs')
    for id_, spec in expected.items():
        row = rows[id_]
        require(row['path'] == spec['path'] and row['anchors'] == spec['anchors'], id_ + ': reference source contract')
        reference = ROOT / row['referenceSourcePath']
        require(reference.resolve().is_relative_to(OUT / 'cases/reference-inputs'), id_ + ': reference path')
        validate_reference_source(row, (ROOT / spec['path']).read_text(), reference.read_text(), id_)
        require(set(row['papers']) == PAPERS, id_ + ': reference papers')
        limits = []
        for paper, item in row['papers'].items():
            require(item['sourcePreserved'], id_ + ': reference original source')
            if not item['ok']:
                require({d['code'] for d in item['diagnostics']} == {'paper.overflow'}, id_ + ': reference non-paper diagnostic')
                limits.append(paper)
            else:
                require([d['code'] for d in item['diagnostics']] == spec['expectedWarnings'].get(paper, []), id_ + ': declared reference warnings')
        require(sorted(spec['allowPaperOverflow']) == sorted(limits), id_ + ': declared baseline paper limits')
    return rows


def check_catalogue(engine, core):
    report = receipt('cases/current-' + engine, core, engine, strict=True)
    require(report['version'] == '0.1.0-rc.14' and report['mode'] == 'proof', 'catalogue: release/proof mode')
    declared = {doc['id']: doc for doc in documents()}
    rows = {doc['id']: doc for doc in report['cases']}
    require(len(rows) == len(report['cases']) and set(rows) == set(declared), 'catalogue: all manuscript IDs')
    require(len({doc['type'] for doc in rows.values()}) == 20, 'catalogue: 20 diagram declarations')
    reference = check_reference(engine)
    prior_path = ROOT / ('evidence/rc13/cases/current-' + engine + '.json')
    prior = json.loads(prior_path.read_text())
    prior_receipt = json.loads((ROOT / 'evidence/rc13/verification.json').read_text())
    require(sha(prior_path) == prior_receipt['evidenceSHA256']['cases/current-' + engine + '.json'], 'catalogue: archived RC13 receipt')
    require(prior['coreSHA256'] == RC13_CORE_SHA256, 'catalogue: RC13 predecessor')
    prior_rows = {row['id']: row for row in prior['cases']}
    require(set(prior_rows) == set(rows) - set(reference) and len(prior_rows) == 103, 'catalogue: preserve all previous manuscripts')
    for id_, old in prior_rows.items():
        require(rows[id_]['sourceSHA256'] == old['sourceSHA256'], id_ + ': previous manuscript changed')
    generated, diagnosed, constrained, improved, warned = 0, [], [], [], []
    for id_, doc in rows.items():
        spec = declared[id_]
        require(doc['path'] == spec['path'] and doc['anchors'] == spec['anchors'], id_ + ': source contract')
        require(doc['type'] == spec['type'] and doc['expectedDiagnostics'] == spec['expectedDiagnostics'], id_ + ': declared diagnostics')
        require(doc['allowPaperOverflow'] == spec['allowPaperOverflow'], id_ + ': declared paper limits')
        require(doc['sourceSHA256'] == sha(ROOT / spec['path']), id_ + ': stale source')
        require(set(doc['papers']) == PAPERS, id_ + ': A4/A5')
        source = (ROOT / spec['path']).read_text()
        budget = 4 if re.search(r'%% zugumi:.*\borientation=auto\b', source) and doc['type'] in ('classDiagram', 'stateDiagram-v2', 'erDiagram') else 3
        for paper, item in doc['papers'].items():
            if spec['expectedWarnings'].get(paper):
                require(spec['expectedWarnings'][paper] == ['native-label-geometry'] and spec['type'].startswith('C4') and 'UpdateRelStyle(' in source, id_ + ': explicit author-position warning only')
                require(id_ in reference, id_ + ': authored warning needs RC13 reference')
                state = validate_author_warning(item, reference[id_]['papers'][paper], id_ + '-' + paper, paper, budget)
            else:
                state = validate_page(item, id_ + '-' + paper, paper, spec['expectedDiagnostics'].get(paper, ()), paper in spec['allowPaperOverflow'], budget)
            if state == 'printed':
                generated += 1
                if id_ in reference and not reference[id_]['papers'][paper]['ok']:
                    improved.append(id_ + '-' + paper)
                if engine == 'chromium':
                    file = OUT / 'cases/current-svg' / (id_ + '-' + paper + '.svg')
                    require(item['svgSHA256'] == sha(file), id_ + ': saved SVG')
            elif state == 'author-warning':
                generated += 1
                if engine == 'chromium':
                    file = OUT / 'cases/current-svg' / (id_ + '-' + paper + '.svg')
                    require(item['svgSHA256'] == sha(file), id_ + ': author-position saved SVG')
                warned.append({'id': id_, 'paper': paper, 'overlappingLabels': item['profile']['overlappingLabels'], 'codes': spec['expectedWarnings'][paper]})
            elif state == 'paper-limit':
                require(id_ in reference and not reference[id_]['papers'][paper]['ok'], id_ + ': new paper limit')
                constrained.append(id_ + '-' + paper)
            else:
                diagnosed.append({'id': id_, 'paper': paper, 'codes': spec['expectedDiagnostics'][paper]})
    return report, {'documents': len(rows), 'declarations': 20, 'paperProofs': len(rows) * 2,
                    'generated': generated, 'warningFree': generated - len(warned), 'expectedAuthorWarnings': warned, 'expectedSourceDiagnostics': diagnosed,
                    'knownPaperLimits': constrained, 'improvedEquivalentBodies': improved,
                    'outcomes': {'warningFree': generated - len(warned), 'authorWarnings': len(warned), 'paperLimits': len(constrained), 'inputDiagnostics': len(diagnosed)}}


def check_flow(engine, core):
    branch = read('flow/branch-shapes-' + engine)
    require(branch['bundles'] == {'rc13': RC13_CORE_SHA256, 'rc14': core}, 'branch: build hashes')
    require(branch['browser'] == PIN[engine] and not branch['externalRequests'], 'branch: offline browser')
    require(len(branch['cases']) == branch['summary']['cases'] == branch['summary']['fitsAfter'] == 112, 'branch: 112 outputs')
    require(branch['summary']['bendsAfter'] <= branch['summary']['bendsBefore'], 'branch: bend total')
    for key, pair in branch['cases'].items():
        a, b = pair['rc13'], pair['rc14']
        require(b['fits'] and not b['diagnostics'], key + ': paper')
        require(all(a[k] == b[k] for k in ('signature', 'nodes', 'edges', 'groups', 'shapes')), key + ': graph meaning')
        require(all(b[k] <= a[k] for k in ('bends', 'crossings', 'contacts')), key + ': routing regression')
        require(b['smallestTextPt'] >= a['smallestTextPt'] - 0.001, key + ': reduced font')
    for name, count in [('git-release-tags', 12), ('class-compartments', 8), ('small-native-paper', 8)]:
        report = receipt('flow/' + name + '-' + engine, core, engine)
        require(len(report['cases']) == count, name + ': case count')
        if name == 'git-release-tags':
            require(report['overlapMetric'] == 'transformed convex polygons, separating-axis test, 1px tolerance', 'Git tags: polygon overlap metric')
        for key, pair in report['cases'].items():
            a, b = pair['before'], pair['after']
            require(b['fits'] and a['text'] == b['text'], key + ': paper/text')
            if name == 'git-release-tags':
                require(not b['diagnostics'] and b['overlaps'] == 0 and a['graph'] == b['graph'], key + ': release tags')
                if key.startswith('vertical-tags-'):
                    require(a['polygons'] == b['polygons'], key + ': original rotated tags')
            elif name == 'class-compartments':
                require(b['sourcePreserved'] and not b['infringements'] and a['links'] == b['links'], key + ': class compartments')
            else:
                require(b['originalSource'] and not b['diagnostics'], key + ': source/diagnostics')
                require(a['markers'] == b['markers'] and a['connections'] == b['connections'], key + ': relationship symbols')
                require(a['relations'] == b['relations'], key + ': markers at relationship endpoints')
                require(b['native']['overlappingLabels'] == 0 and b['isolatedTaskGlyphs'] == 0, key + ': task labels')
                require(b['native']['smallestTextPt'] >= a['native']['smallestTextPt'] - 0.001, key + ': reduced font')
    return {'branchOutputs': 112, 'gitTagOutputs': 12, 'classOutputs': 8, 'compactNativeOutputs': 8,
            'bendsBefore': branch['summary']['bendsBefore'], 'bendsAfter': branch['summary']['bendsAfter']}


def check_native(engine, core):
    report = receipt('native/readability-' + engine, core, engine)
    specs = json.loads((ROOT / 'fixtures/quality-cases/manifest.json').read_text())['cases']
    selected = {doc['id']: doc for doc in specs if doc['type'] in ('sequenceDiagram', 'gantt', 'timeline')}
    require(set(report['cases']) == {id_ + '-' + paper for id_ in selected for paper in PAPERS}, 'native: source IDs')
    for key, pair in report['cases'].items():
        spec = selected[key.rsplit('-', 1)[0]]
        a, b = pair['before'], pair['after']
        require(b['fits'] and not b['diagnostics'], key + ': paper/diagnostics')
        require(b['native']['smallestTextPt'] >= 8 - 0.001, key + ': font')
        require(b['native']['overlappingLabels'] == b['native']['outsideLabels'] == b['obscuredEvents'] == 0, key + ': visible labels')
        require(all(re.sub(r'\s', '', anchor) in b['text'] for anchor in spec['anchors']), key + ': authored label')
        require(a['actorBoxes'] == b['actorBoxes'] and a['messageLines'] == b['messageLines'], key + ': sequence meaning')
        require(len(a['dates']) == len(b['dates']), key + ': task count')
        require(all(abs(old[k] - new[k]) < 0.025 for old, new in zip(a['dates'], b['dates']) for k in ('start', 'end')), key + ': task dates')
    c4 = receipt('c4/c4-paper-' + engine, core, engine)
    require(len(c4['cases']) == 10 and not c4['failures'], 'C4: 10 paper outputs')
    require(c4['beforeSHA256'] == RC13_CORE_SHA256, 'C4: RC13 reference')
    require(len(c4['sourceDiagnostics']) == 5, 'C4: duplicate-relation syntax cases')
    for row in c4['sourceDiagnostics']:
        require(not row['ok'] and row['originalSource'] and row['sourceSHA256'] == sha256(row['source'].encode()).hexdigest(), 'C4: source diagnostic source')
        require([d['code'] for d in row['diagnostics']] == ['c4-repeated-relation'], 'C4: duplicate relations never silently dropped')
    for key, pair in c4['cases'].items():
        a, b = pair['before'], pair['after']
        require(b['ok'] and b['fits'] and b['originalSource'] and not b['diagnostics'], key + ': C4 paper')
        require(all(a[k] == b[k] for k in ('text', 'markers', 'connections', 'shapes')), key + ': C4 meaning')
        require(b['outside'] == b['native']['overlappingLabels'] == b['native']['outsideLabels'] == 0, key + ': C4 label geometry')
        require(b['native']['smallestTextPt'] >= 7.5 - 0.001, key + ': C4 font')
    members = receipt('native/long-members-' + engine, core, engine)
    require(set(members['cases']) == {name + '-' + paper for name in ('er-long-comments', 'class-long-signatures', 'er-explicit-lr', 'class-explicit-rl') for paper in PAPERS}, 'members: source IDs')
    constrained = []
    for key, pair in members['cases'].items():
        a, b = pair['before'], pair['after']
        require(b['sourcePreserved'] and all(a[k] == b[k] for k in ('text', 'markers', 'edgeCount')), key + ': members and relationships')
        require(b['native']['smallestTextPt'] >= 8 - 0.001 and b['native']['overlappingLabels'] == b['native']['outsideLabels'] == 0, key + ': member labels')
        require(b['native']['considered'] <= 3, key + ': member candidate budget')
        if key.startswith('er-long-comments-'):
            require(b['fits'] and not b['diagnostics'], key + ': ER paper')
        elif not b['fits']:
            require(not a['fits'] and b['diagnostics'] and all(d['code'] == 'paper.overflow' for d in b['diagnostics']), key + ': member limit')
            constrained.append(key)
        if key.startswith('er-explicit-lr-'):
            require(b['centers']['ORDER']['x'] < b['centers']['CUSTOMER']['x'], key + ': explicit LR')
        if key.startswith('class-explicit-rl-'):
            require(b['centers']['OrderApplicationService']['x'] > b['centers']['OrderRepository']['x'], key + ': explicit RL')
    captions = receipt('c4/c4-relation-labels-' + engine, core, engine)
    require(set(captions['cases']) == {name + '-' + paper for name in ('c4-search-containers', 'c4-long-description') for paper in PAPERS}, 'C4 captions: source IDs')
    require(re.fullmatch('[0-9a-f]{64}', captions['beforeSHA256']) is not None, 'C4 captions: comparison build')
    require(captions['beforeSHA256'] == RC13_CORE_SHA256, 'C4 captions: archived comparison build')
    for key, pair in captions['cases'].items():
        a, b = pair['before'], pair['after']
        require(b['fits'] and b['source'] and not b['diagnostics'], key + ': caption paper')
        require(a['text'] == b['text'] and a['markers'] == b['markers'], key + ': caption content')
        require([c['text'] for c in a['captions']] == [c['text'] for c in b['captions']], key + ': relation-caption association')
        require(b['captions'] and all(c['contacts'] == 0 for c in b['captions']), key + ': caption touches node')
        limit = 24 if key.startswith('c4-search-containers-') else max(24, max(c['distance'] for c in a['captions']))
        require(all(c['distance'] <= limit + 0.1 for c in b['captions']), key + ': detached caption')
        require(b['native']['smallestTextPt'] >= 8 - 0.001, key + ': caption font')
    route_report = receipt('c4/c4-route-' + engine, core, engine)
    require(route_report['beforeSHA256'] == RC13_CORE_SHA256, 'C4 route: RC13 reference')
    routes = route_report['cases']
    a, b = routes['before'], routes['after']
    require(routes.get('before') is not None, 'C4 route: reference available')
    require(b['fits'] and b['native']['smallestTextPt'] >= 8 - 0.001, 'C4 route: paper/font')
    require(len(a['links']) == len(b['links']) == 2 and any(link['detour'] for link in b['links']), 'C4 route: relation count/detour')
    for old, new in zip(a['links'], b['links']):
        require(not new['hits'] and not new['labelHits'], 'C4 route: crosses node or text')
        require(new['marker'], 'C4 route: arrowhead')
        for side in ('from', 'to'):
            require(old[side]['name'] == new[side]['name'], 'C4 route: changed endpoint')
            require(all(abs(old[side][axis] - new[side][axis]) < 0.05 for axis in ('x', 'y')), 'C4 route: changed attachment')
    return {'readabilityOutputs': len(report['cases']), 'c4Outputs': len(c4['cases']), 'duplicateRelationDiagnostics': len(c4['sourceDiagnostics']),
            'longMemberOutputs': len(members['cases']), 'knownMemberPaperLimits': constrained,
            'c4CaptionOutputs': len(captions['cases']), 'c4CaptionBaselineSHA256': captions['beforeSHA256'],
            'c4RoutedRelations': len(b['links'])}


def check_orientation(engine, core):
    report = receipt('orientation/orientation-' + engine, core, engine)
    require(report['beforeSHA256'] == RC13_CORE_SHA256, 'orientation: RC13 reference')
    sources = [doc for doc in generated_cases() if doc['type'] in ('classDiagram', 'stateDiagram-v2', 'erDiagram')]
    wanted = {doc['id'] + '-' + paper for doc in sources for paper in PAPERS}
    require(set(report['cases']) == wanted and len(wanted) == 24, 'orientation: all native source/paper cases')
    improved = []
    for key, variants in report['cases'].items():
        require(set(variants) == {'before-preserve', 'after-preserve', 'after-auto'}, key + ': comparison variants')
        baseline = variants['before-preserve']
        for policy in ('preserve', 'auto'):
            row = variants['after-' + policy]
            native = row['native']
            require(row['ok'] and row['sourcePreserved'] and not row['broken'], key + ': orientation output/source/reference')
            require(row['text'] == baseline['text'] and row['edges'] == baseline['edges'], key + ': orientation graph meaning')
            require(native['considered'] <= (4 if policy == 'auto' else 3), key + ': orientation candidate budget')
            require(native['smallestTextPt'] >= 8 - 0.001, key + ': orientation font')
            require(native['orientationPolicy'] == policy and native['orientationStatus'] in ('preserved', 'compared', 'not-needed'), key + ': direction audit')
            require(native['overlappingLabels'] <= baseline['native']['overlappingLabels'] and native['outsideLabels'] == 0, key + ': orientation labels')
            if policy == 'preserve':
                require(native['selectedDirection'] == native['sourceDirection'], key + ': default preserves direction')
            if policy == 'auto' and key.rsplit('-', 1)[0].endswith('-lr'):
                require(row['fits'], key + ': opt-in horizontal diagram must fit')
            require(not baseline['fits'] or row['fits'], key + ': new orientation paper limit')
            if row['fits']:
                require(not row['diagnostics'], key + ': orientation diagnostics')
                if policy == 'auto' and not variants['after-preserve']['fits']: improved.append(key)
            else:
                require(row['diagnostics'] and all(d['code'] == 'paper.overflow' for d in row['diagnostics']), key + ': explicit orientation paper limit')
    fixed, minimum = report['fixed'], report['largerMinimum']
    require(fixed['sourcePreserved'] and fixed['native']['selectedDirection'] == 'LR' and fixed['native']['considered'] == 1 and fixed['native']['orientationStatus'] == 'fixed', 'orientation: fixed respects author')
    require(minimum['sourcePreserved'] and minimum['native']['smallestTextPt'] >= 10 - 0.001, 'orientation: author minimum text size')
    require(set(report['skipped']) == {'source-limit', 'ambiguous-source', 'label-limit', 'candidate-unavailable'}, 'orientation: bounded fallback cases')
    for status, row in report['skipped'].items():
        require(row['ok'] and row['sourcePreserved'] and row['native']['orientationStatus'] == status and row['native']['considered'] <= 4, 'orientation: safe ' + status)
        if status != 'candidate-unavailable': require(row['native'].get('selectedDirection') in (None, 'LR'), 'orientation: skipped direction remains original')
    ui = report['ui']
    require(set(ui) == {'recipeV6', 'v5PreservesDirection', 'reload', 'conditionalPaper', 'fixedRespected', 'unsupportedDiagnosed', 'engineeringControl', 'mobileWidth'} and all(ui.values()), 'orientation: editor and recipe contracts')
    return {'sourcePaperCases': len(wanted), 'renderedComparisons': len(wanted) * 3,
            'optInImprovements': improved, 'fallbackCases': sorted(report['skipped']), 'ui': ui}


@lru_cache(maxsize=1)
def native_geometry_probe_hash():
    with TemporaryDirectory(prefix='zugumi-verified-geometry-') as directory:
        target = Path(directory) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_geometry.ts'), '--target', 'browser', '--format', 'iife', '--outfile', str(target)], cwd=ROOT, check=True, capture_output=True, text=True)
        return sha(target)


def check_sequence_actor_geometry(engine, core):
    report = receipt('sequence/actor-label-geometry-' + engine, core, engine)
    require(report['probeSHA256'] == native_geometry_probe_hash(), 'sequence actor geometry: rebuilt probe source')
    require(set(report['cases']) == PAPERS, 'sequence actor geometry: both paper sizes')
    for paper, row in report['cases'].items():
        require(row['sourcePreserved'] and not row['diagnostics'], paper + ': authored actor lines retain source')
        require(row['normal']['overlappingLabels'] == row['native']['overlappingLabels'] == 0, paper + ': authored line-break false positive')
        require(row['actorCollision']['overlappingLabels'] > 0 and row['messageCollision']['overlappingLabels'] > 0, paper + ': real actor/message overlaps must be detected')
        require(row['normal']['textKey'] and row['normal']['textKey'] == row['actorCollision']['textKey'] == row['messageCollision']['textKey'], paper + ': geometry controls keep all text')
    return {'paperCases': 2, 'authoredLineBreakWarnings': 0, 'realActorCollisionsDetected': True,
            'realMessageCollisionsDetected': True, 'probeSHA256': report['probeSHA256']}


def check_sequence_columns(engine, core):
    report = receipt('sequence/sequence-columns-' + engine, core, engine)
    require(report['beforeSHA256'] == RC13_CORE_SHA256, 'sequence columns: RC13 reference')
    wanted = {name + '-' + paper for name in ('sequence-five-stage', 'sequence-eight-handoff', 'fragments', 'authored-breaks') for paper in PAPERS}
    require(set(report['cases']) == wanted, 'sequence columns: all source/paper cases')
    require(report['knownPaperLimits'] == ['sequence-eight-handoff-A5'], 'sequence columns: explicit remaining limit')
    improved = []
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        require(after['sourcePreserved'], key + ': sequence source')
        require(all(before[field] == after[field] for field in ('text', 'messages', 'actors')), key + ': chronological actor/message meaning')
        native = after['native']
        require(native['smallestTextPt'] >= 8 - 0.001 and native['considered'] <= 3, key + ': sequence font/candidate budget')
        require(all(native[field] == 0 for field in ('overlappingLabels', 'outsideLabels', 'overfullLabels')), key + ': sequence label geometry')
        if key in report['knownPaperLimits']:
            require(not after['fits'] and after['diagnostics'] and all(d['code'] == 'paper.overflow' for d in after['diagnostics']), key + ': paper limit must remain visible')
            require(not before['fits'], key + ': new sequence paper limit')
        else:
            require(after['fits'] and not after['diagnostics'], key + ': sequence paper')
            if not before['fits']: improved.append(key)
    fixed = report['fixed']
    require(fixed['sourcePreserved'] and fixed['native']['considered'] == 1, 'sequence columns: fixed layout')
    return {'outputs': len(wanted), 'improved': improved, 'knownPaperLimits': report['knownPaperLimits'],
            'participantOrderAndMessageEndpointsPreserved': True, 'fixedCandidateCount': 1}


def check_er_compact(engine, core):
    report = receipt('er/er-compact-' + engine, core, engine)
    require(report['beforeSHA256'] == RC13_CORE_SHA256, 'ER compaction: RC13 reference')
    source = (ROOT / 'fixtures/paper-cases/er-comment-direction.mmd').read_text()
    require(report['sourceSHA256'] == sha256(source.encode()).hexdigest(), 'ER compaction: authored source')
    require(report['referenceSHA256'] == sha256(without_orientation(source).encode()).hexdigest(), 'ER compaction: equivalent Mermaid reference')
    wanted = {name + '-' + paper for name in ('comment-branch', 'long-comments', 'long-comments-rl') for paper in PAPERS}
    require(set(report['cases']) == wanted, 'ER compaction: source/paper cases')
    improved = []
    for key, variants in report['cases'].items():
        require(set(variants) == {'before-preserve', 'after-preserve', 'after-auto'}, key + ': ER policy comparisons')
        baseline = variants['before-preserve']
        for policy in ('preserve', 'auto'):
            row = variants['after-' + policy]
            require(row['ok'] and row['sourcePreserved'] and not row['broken'], key + ': ER source/output/reference')
            require(row['text'] == baseline['text'] and row['edges'] == baseline['edges'], key + ': ER identifiers/comments/relationships')
            native = row['native']
            require(all(native[k] == 0 for k in ('overlappingLabels', 'outsideLabels', 'overfullLabels')), key + ': ER cell geometry')
            require(native['smallestTextPt'] >= 8 - 0.001 and native['considered'] <= (4 if policy == 'auto' else 3), key + ': ER font/candidate budget')
            require(not baseline['fits'] or row['fits'], key + ': new ER paper limit')
            if policy == 'preserve': require(native['selectedDirection'] == native['sourceDirection'], key + ': ER author direction')
            if policy == 'auto' and key.startswith('comment-branch-'): require(row['fits'], key + ': long comment branch must fit')
            if row['fits']:
                require(not row['diagnostics'], key + ': ER diagnostics')
                if policy == 'auto' and not baseline['fits']: improved.append(key)
            else:
                require(row['diagnostics'] and all(d['code'] == 'paper.overflow' for d in row['diagnostics']), key + ': explicit ER paper limit')
    return {'sourcePaperCases': len(wanted), 'renderedComparisons': 3 * len(wanted), 'improved': improved,
            'identifierCommentAndRelationshipTextPreserved': True}


def check_orientation_routes(engine, core):
    report = receipt('routes/orientation-routes-' + engine, core, engine)
    wanted = {'class-diamond', 'class-ports', 'class-fanouts', 'er-commerce', 'er-linktable',
              'state-review-lr-preserve', 'state-inventory-rl-preserve', 'state-nested-orientation'}
    require(set(report['cases']) == wanted, 'orientation routes: source cases')
    for key, pair in report['cases'].items():
        before, after = pair['preserve'], pair['auto']
        require(after['ok'] and after['sourcePreserved'] and not after['broken'], key + ': routed source/references')
        require(before['text'] == after['text'] and before['edges'] == after['edges'], key + ': routed graph meaning')
        require(before['routes']['endpoints'] == after['routes']['endpoints'], key + ': geometric endpoint owners')
        require(after['native']['considered'] <= 4 and after['native']['smallestTextPt'] >= 8 - 0.001, key + ': route budget/font')
        require(not before['fits'] or after['fits'], key + ': new routed paper limit')
        for field, delta in (('crossingPairs', 'crossingDelta'), ('nodeTraversals', 'traversalDelta')):
            measured = len(after['routes'][field]) - len(before['routes'][field])
            require(pair[delta] == measured and measured <= 0, key + ': route interference increased')
    return {'sources': len(wanted), 'renderedOutputs': 2 * len(wanted), 'newCrossings': 0, 'newNodeTraversals': 0}


def same_c4_caption_geometry(before, after):
    if len(before['groups']) != len(after['groups']): return False
    for old, new in zip(before['groups'], after['groups'], strict=True):
        if old['start'] != new['start'] or old['end'] != new['end'] or len(old['captions']) != len(new['captions']): return False
        for a, b in zip(old['captions'], new['captions'], strict=True):
            if a['text'] != b['text'] or a['lines'] != b['lines'] or len(a['geometry']) != len(b['geometry']): return False
            if any(abs(x - y) > 0.01 for x, y in zip(a['geometry'], b['geometry'], strict=True)): return False
    return True


def check_c4_budget(engine, core):
    report = receipt('c4/caption-budget-' + engine, core, engine)
    require(report['beforeSHA256'] == RC13_CORE_SHA256 and not report['failures'], 'C4 search budget: reference/failures')
    require(set(report['cases']) == {'40', '81'}, 'C4 search budget: dense and over-limit inputs')
    timings = {}
    for key, pair in report['cases'].items():
        count = int(key)
        source = 'C4Container\n' + ''.join(f'Container(n{i}, "検証サービス{i}", "TypeScript", "入力を検証して保存する")\n' for i in range(24))
        pairs = [(i, (i+offset)%24) for offset in (7,11,13,17) for i in range(24)][:count]
        source += ''.join(f'Rel(n{i}, n{j}, "作業情報を検証して次の担当へ引き渡す{index}", "HTTPS / Event API")\n' for index,(i,j) in enumerate(pairs))
        source += 'UpdateLayoutConfig($c4ShapeInRow="6", $c4BoundaryInRow="1")\n'
        require(pair['sourceSHA256'] == sha256(source.encode()).hexdigest(), key + ': C4 budget manuscript')
        before, after = pair['before'], pair['after']
        require(before['ok'] and after['ok'] and after['sourcePreserved'], key + ': C4 budget render/source')
        require(after['shapes'] == 24 and after['relations'] == count and after['text'] == before['text'], key + ': dense C4 meaning')
        require(after['leaders'] <= (12 if count == 40 else 0) and after['native']['considered'] == 1, key + ': bounded C4 search')
        require(after['elapsedMs'] < max(2500, before['elapsedMs'] * 3), key + ': C4 render time')
        timings[key] = {side: round(pair[side]['elapsedMs'], 1) for side in ('before', 'after')}
    return {'denseRelationCounts': [40, 81], 'leaderLimit': 12, 'renderTimesMs': timings}


def check_c4_groups(engine, core):
    report = receipt('c4/caption-groups-' + engine, core, engine)
    require(report['beforeSHA256'] == RC13_CORE_SHA256 and not report['failures'], 'C4 caption groups: reference/failures')
    names = ('c4-long-description', 'c4-search-containers', 'c4-zone-deployment', 'c4-authenticated-read',
             'c4-regional-backup', 'c4-author-position', 'c4-nested-boundaries', 'c4-reverse-relations',
             'c4-bidirectional-stream', 'c4-directional-monitoring')
    require(set(report['cases']) == {name + '-' + paper for name in names for paper in PAPERS}, 'C4 caption groups: all source cases')
    leaders = 0
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        require(after['ok'] and after['fits'] and after['sourcePreserved'], key + ': C4 group paper/source')
        require(all(before[field] == after[field] for field in ('text', 'markers', 'shapes')), key + ': C4 all text/markers/shapes')
        require(len(before['groups']) == len(after['groups']), key + ': C4 relation count')
        require(after['native']['smallestTextPt'] >= 8 - 0.001, key + ': C4 group font')
        authored_position = key.startswith('c4-author-position-')
        name = key.rsplit('-', 1)[0]
        source_path = ROOT / 'fixtures/quality-cases' / (name + '.mmd')
        if not source_path.exists(): source_path = ROOT / 'fixtures/paper-cases' / (name + '.mmd')
        words = []
        for line in source_path.read_text().splitlines():
            if re.match(r'\s*(?:BiRel|Rel(?:Index|_\w+)?)\(', line):
                quoted = re.findall(r'"([^"]*)"', line)
                words.append(re.findall(r'[A-Za-z0-9][A-Za-z0-9._:+-]*', quoted[-1]) if len(quoted) >= 2 else [])
        require(len(words) == len(after['groups']), key + ': C4 authored relationship count')
        for old, group, technology in zip(before['groups'], after['groups'], words, strict=True):
            require([c['text'] for c in old['captions']] == [c['text'] for c in group['captions']], key + ': C4 caption belongs to original relation')
            require(all(old[field] == group[field] for field in ('owners', 'markerStart', 'markerEnd')), key + ': C4 endpoint and arrowhead')
            require(group['relationContacts'] == 0, key + ': C4 relation crosses an intervening node')
            if authored_position:
                require(old['start'] == group['start'] and old['end'] == group['end'], key + ': author relation endpoints')
                require(all(a['lines'] == b['lines'] and all(abs(x-y) <= 0.01 for x,y in zip(a['geometry'], b['geometry'], strict=True)) for a,b in zip(old['captions'], group['captions'], strict=True)), key + ': author caption positions and wrapping')
            require(not technology or (len(group['captions']) >= 2 and all(any(word in line for line in group['captions'][1]['lines']) for word in technology)), key + ': C4 intact technology words')
            if not authored_position:
                require(all(c['contacts'] == 0 for c in group['captions']), key + ': C4 caption touches node')
                require(all(-0.1 <= gap <= 5 for gap in group['stackGaps']), key + ': C4 explanation and technology stay together')
                association = group['association']
                linked = association and association['endDistance'] <= 2 and association['startDistance'] <= 5 and association['nodeContacts'] == 0 and not association['marker']
                require(group['groupDistance'] <= 32 or linked, key + ': C4 caption associated with own relation')
                if association: leaders += 1
    require(set(report['controls']) == {'c4-long-description-fixed-A4', 'c4-long-description-fixed-A5'}, 'C4 captions: fixed control cases')
    for key, pair in report['controls'].items():
        before, after = pair['before'], pair['after']
        require(after['ok'] and after['sourcePreserved'] and after['native']['considered'] == 1, key + ': fixed C4 source/candidate count')
        require(same_c4_caption_geometry(before, after) and not any(group['association'] for group in after['groups']), key + ': fixed native coordinates')
    return {'outputs': len(report['cases']), 'fixedControls': len(report['controls']), 'relationsWithLeaders': leaders, 'authorPositionsPreserved': True,
            'relationCaptionAssociationPreserved': True, 'technologyWordsPreserved': True}


def class_style_signature(row, repair_declared=False):
    result = []
    for item in row['styles']:
        declaration = next((m for m in row['declaredModifiers']
                            if m['owner'] == item['owner'] and m['text'] == item['text']), None) if repair_declared else None
        characters = []
        for run in item['runs']:
            italic = 'italic' if declaration and declaration['italic'] and run['italic'] == 'normal' else run['italic']
            decoration = ' '.join(sorted(set(run['decoration'].split()) - {'none'} | {'underline'})) if declaration and declaration['underline'] else run['decoration']
            characters.extend([character, italic, run['weight'], decoration] for character in run['text'])
        result.append([item['owner'], item['text'], characters])
    return sorted(result)


def check_class_reflow(engine, core):
    report = receipt('native/class-reflow-' + engine, core, engine)
    require(report['previousSHA256'] == RC13_CORE_SHA256, 'class reflow: RC13 reference')
    names = ('long-tb', 'long-bt', 'long-lr', 'long-rl', 'long-signature-paragraph', 'class-3-lr', 'class-5-lr',
             'abstract-static', 'multiplicity', 'branch-preserved', 'loop-preserved', 'namespace-preserved')
    wanted = {name + '-' + paper for name in names for paper in PAPERS} | {'fixed-long-A5'}
    require(set(report['cases']) == wanted, 'class reflow: all source cases')
    improved, constrained = [], []
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        require(after['sourcePreserved'], key + ': class source')
        for field in ('rawText', 'text', 'edges', 'cardinality'):
            require(after[field] == before[field], key + ': class ' + field)
        signature = lambda row: sorted((n['name'], n['members'], n['methods']) for n in row['nodes'])
        require(signature(after) == signature(before), key + ': class compartments')
        require(after['declaredModifiers'] == before['declaredModifiers'], key + ': official author modifier declarations')
        require(class_style_signature(after) == class_style_signature(before, True), key + ': character styling matches author intent')
        require(after['nodeOverlaps'] == 0 and all(n['intrusion'] == 0 for n in after['nodes']), key + ': class geometry')
        require(all(after['native'][field] == 0 for field in ('overlappingLabels', 'outsideLabels', 'overfullLabels')), key + ': class label geometry')
        require(after['native']['smallestTextPt'] >= 7.5 - 0.001 and after['native']['considered'] <= 3, key + ': class font/candidate budget')
        name, paper = key.rsplit('-', 1)
        if name.startswith('long-') or name == 'class-3-lr' or (name == 'class-5-lr' and paper == 'A4'):
            require(after['fits'], key + ': required improvement')
        if name.endswith('-preserved') or name == 'fixed-long':
            require(all(not n['modified'] for n in after['nodes']), key + ': unchanged unsupported/fixed layout')
        if name in ('abstract-static', 'multiplicity') and paper == 'A5':
            require(all(n['modified'] for n in after['nodes']), key + ': reflow styling actually exercised')
        require(not before['fits'] or after['fits'], key + ': new class paper limit')
        if after['fits']:
            require(not after['diagnostics'], key + ': class diagnostics')
            if not before['fits']: improved.append(key)
        else:
            require(after['diagnostics'] and all(d['code'] == 'paper.overflow' for d in after['diagnostics']), key + ': explicit class paper limit')
            constrained.append(key)
    return {'outputs': len(wanted), 'improved': improved, 'knownPaperLimits': constrained,
            'sourceTextPreserved': True, 'characterStylingMatchesAuthorIntent': True, 'multiplicityEndpointsPreserved': True}


def check_reader(engine):
    record = read('cases/gallery-' + engine)
    validate_environment(record['browser'], engine)
    require(record['strictEnvironment'], 'gallery: strict environment')
    require(not record['pageErrors'] and not record['externalRequests'], 'gallery: runtime')
    count = len(json.loads((ROOT / 'fixtures/paper-cases/manifest.json').read_text())['cases'])
    require(record['cases'] == count and record['search'], 'gallery: sources/search')
    require(record['pageSHA256'] == sha(OUT / 'index.html'), 'gallery: stale page')
    require(record['fontSHA256'] == sha(ROOT / 'evidence/rc10/systems/editor-font.js'), 'gallery: stale fonts')
    require(record['measurementsSHA256'] == sha(OUT / 'cases/current-chromium.json'), 'gallery: stale measurements')
    require({(r['width'], r['fontPx'], r['paper']) for r in record['layout']} ==
            {(w, f, p) for w, f in ((1440, 16), (390, 16), (320, 32)) for p in PAPERS}, 'gallery: responsive matrix')
    require(all(r['horizontalOverflow'] <= 1 and not r['missingGlyphs'] for r in record['layout']), 'gallery: overflow/missing glyph')
    return {'manuscripts': count, 'responsiveViews': len(record['layout'])}


def check_printed(core, measured):
    printed = receipt('printed', core, 'chromium')
    require(set(printed['books']) == PAPERS, 'PDF: paper sizes')
    wanted = [doc['id'] for doc in json.loads((ROOT / 'fixtures/paper-cases/manifest.json').read_text())['cases']]
    sources = {doc['id']: doc for doc in measured['cases'] if doc['id'] in wanted}
    for paper, book in printed['books'].items():
        require(book['path'] == 'evidence/rc14/paper-' + paper + '.pdf', 'PDF: path')
        require(sha(ROOT / book['path']) == book['sha256'], 'PDF: bytes')
        require([page['id'] for page in book['pages']] == wanted, 'PDF: page source IDs')
        require([p['page'] for p in book['pages']] == list(range(1, len(wanted) + 1)), 'PDF: page order')
        for page in book['pages']:
            source = sources[page['id']]
            item = source['papers'][paper]
            require(page['sourceSHA256'] == source['sourceSHA256'], 'PDF: source hash')
            require(page['type'] == source['type'], 'PDF: diagram declaration')
            if item['ok'] and not item['diagnostics']:
                require(page['outcome'] == 'drawn' and page['anchors'] == source['anchors'], 'PDF: drawing/anchor contract')
                require(abs(page['minTextPt'] - item['minPt']) < 0.3 and page['minTextPt'] >= 7.49, 'PDF: real font')
                require(min(page['marginsMm']) > 14.7, 'PDF: margins')
                require(page['svgSHA256'] == sha(OUT / 'figures' / (page['id'] + '-' + paper + '.svg')), 'PDF: source SVG')
            else:
                require(page['outcome'] == 'diagnosed' and page['minTextPt'] >= 9.5, 'PDF: legible diagnostic')
                require(page['codes'] == [d['code'] for d in item['diagnostics']], 'PDF: diagnostic codes')
                require(page['messages'] == [d['message'] for d in item['diagnostics']], 'PDF: diagnostic messages')
    require(printed['physicalPrinterChecked'] is False, 'PDF: no claim of physical printer inspection')
    return printed


def check_runtime(core, supplied=None):
    dist = receipt('runtime', core)
    require(dist['previousArchiveSHA256'] == RC13_ZIP_SHA256, 'runtime: predecessor ZIP')
    with TemporaryDirectory() as tmp:
        built = Path(tmp) / 'runtime.zip'
        create_runtime(built, host_mermaid=ROOT / 'comparison/vendor/mermaid-12.2.0.min.js')
        require(sha(built) == dist['runtimeSHA256'], 'runtime: reproducible ZIP')
        if supplied is not None:
            require(sha(supplied) == dist['runtimeSHA256'], 'runtime: supplied ZIP')
    for engine in ENGINES:
        rec = read('runtime-' + engine)
        require(rec['engine'] == engine and rec['version'] == PIN[engine], 'runtime: browser')
        require(rec['archiveSHA256'] == dist['runtimeSHA256'] and not rec['externalRequests'], 'runtime: checked ZIP')
        require(rec['runtime']['version'] == rec['outcome']['version'] == '0.1.0-rc.14', 'runtime: version')
        require(rec['runtime']['scripts']['dist/zugumi.js'] == core, 'runtime: core')
        require(rec['outcome']['bridge'], 'runtime: Surimono bridge')
        require([r['engine'] for r in rec['outcome']['rows']] == ['print', 'mermaid', 'beautiful'], 'runtime: engines')
        require(all(r['sourcePreserved'] and r['terminalLabel'] for r in rec['outcome']['rows']), 'runtime: source and text')
        require(len(rec['cyclicProof']) == 4 and all(r['fits'] and r['edges'] == 5 for r in rec['cyclicProof']), 'runtime: cyclic proof')
        host = rec['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: host semantics')
        require(abs(host['usableMm'] - 220) < 0.025 and abs(host['drawnMm'] - 220) < 0.025, 'runtime: host height')
    return dist


def verify(previous=None, runtime=None):
    release = json.loads((ROOT / 'package.json').read_text())['version']
    require(release == '0.1.0-rc.14', 'RC14 verifier called for another release')
    if previous is not None:
        require(sha(previous) == RC13_ZIP_SHA256, 'Wrong RC13 ZIP')
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks = {'previousArchiveSHA256': RC13_ZIP_SHA256}
    measured = None
    for engine in ENGINES:
        report, catalogue = check_catalogue(engine, core)
        if engine == 'chromium':
            measured = report
        current = read('generated/current-' + engine)
        baseline = read('generated/baseline-' + engine)
        require(baseline['coreSHA256'] == RC13_CORE_SHA256, 'generated: RC13 reference')
        require(current['browser']['engine'] == engine, 'generated: browser identity')
        checks[engine] = {'catalogue': catalogue, 'generatedNative': validate_generated(current, baseline, core),
                          'flow': check_flow(engine, core), 'native': check_native(engine, core),
                          'classReflow': check_class_reflow(engine, core), 'orientation': check_orientation(engine, core),
                          'erTables': check_er_compact(engine, core), 'sequenceColumns': check_sequence_columns(engine, core), 'sequenceActorGeometry': check_sequence_actor_geometry(engine, core), 'orientationRoutes': check_orientation_routes(engine, core), 'c4CaptionGroups': check_c4_groups(engine, core), 'c4SearchBudget': check_c4_budget(engine, core), 'reader': check_reader(engine)}
    require(checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes'], 'catalogue: browser outcome counts differ')
    performance = read('native/performance-chromium')
    require(performance['bundleSHA256'] == {'before': RC13_CORE_SHA256, 'after': core}, 'performance: builds')
    validate_environment(performance['browser'], 'chromium')
    require(not performance['externalRequests'] and performance['warmups'] >= 1 and performance['samples'] >= 7, 'performance: sampling')
    require(len(performance['cases']) >= 4, 'performance: cases')
    for key, pair in performance['cases'].items():
        after = pair['after']
        require(after['fits'] and after['considered'] <= 3 and after['smallestTextPt'] >= 7.5 - 0.001, key + ': performance output')
        require(len(after['elapsedMs']) == performance['samples'] and after['medianMs'] < 1000 and after['maxMs'] < 5000, key + ': bounded rendering time')
    printed = check_printed(core, measured)
    dist = check_runtime(core, runtime)
    target = OUT / 'verification.json'
    review = ('engineering', 'fixtures/system-design', 'fixtures/development-formats', 'fixtures/architecture-levels',
              'fixtures/quality-cases', 'fixtures/paper-cases', 'fixtures/regressions', 'evidence/rc10/systems', 'distribution')
    result = {'release': release, 'unit': unit_results(), 'pythonTests': python_checks(), 'guideLinksChecked': local_links(),
              'browserChecks': checks, 'runtimeSHA256': dist['runtimeSHA256'], 'bundleSHA256': bundles,
              'comparisonSHA256': comparison_hashes(),
              'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder + '/' + name: value for folder in review for name, value in file_manifest(ROOT / folder).items()},
              'engineeringBooks': {paper: book['sha256'] for paper, book in printed['books'].items()},
              'historicalEvidence': 'RC1–RC13 records are historical. RC14 references record either identical sources or removal of the new orientation comment only; current-* and named final checks bind to the final RC14 core.',
              'physicalPrinterChecked': False}
    write_json(target, result)
    print(release, result['unit'], result['pythonTests'], result['guideLinksChecked'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--runtime', type=Path)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
