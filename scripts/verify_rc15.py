"""Reconcile RC15 source, geometry, PDF, offline runtime and reader evidence.

Historical RC14 checks remain unchanged. Their release-independent validators
are reused only where the acceptance contract did not change. The extra ER
candidate, sequence paper improvement and four new readability metrics have
explicit RC15 gates below; a successful driver summary alone is insufficient.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import verify_rc14 as prior
from browser_env import ROOT, PIN, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from check_generated_native import cases as generated_cases
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / 'evidence/rc15'
ENGINES = ('chromium', 'webkit')
PAPERS = {'A4', 'A5'}
RELEASE = '0.1.0-rc.15'
RC14_CORE_SHA256 = '11e32a51a0809135d6f271e94d2fd3658f01c7196f9d4b074ca380d6bdd0be30'
RC14_ZIP_SHA256 = '94006ce1eba9d106eb3e299ba560c82c94b85087c1dca1b8a4637624c5d21ba8'
require = prior.require
sha = prior.sha
validate_environment = prior.validate_environment
validate_visible = prior.validate_visible
validate_page = prior.validate_page


def read(name):
    return json.loads((OUT / (name + '.json')).read_text())


def receipt(name, core, engine=None, baseline=False, strict=False):
    record = read(name)
    require(record['coreSHA256'] == core, name + ': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'), name + ': runtime/network')
    if baseline:
        require(record.get('beforeSHA256', record.get('previousSHA256')) == RC14_CORE_SHA256, name + ': RC14 reference')
    env = record.get('environment', record.get('browser'))
    if engine and isinstance(env, dict):
        validate_environment(env, engine)
    elif engine:
        require(env == PIN[engine], name + ': browser version')
    if strict:
        require(record['strictEnvironment'], name + ': strict environment')
    return record


def candidate_budget(diagram_type, source):
    auto = bool(re.search(r'%% zugumi:.*\borientation=auto\b', source))
    return (4 if diagram_type == 'erDiagram' else 3) + int(auto and diagram_type in ('classDiagram', 'stateDiagram-v2', 'erDiagram'))


def validate_inventory(rows, wanted, label):
    keys = list(rows) if isinstance(rows, dict) else [row['id'] for row in rows]
    require(len(keys) == len(set(keys)) and set(keys) == set(wanted), label + ': exact case inventory')


def validate_pair(before, after, label, fields, floor=8, budget=3):
    require(after.get('ok', True) and after['sourcePreserved'], label + ': output/source')
    for field in fields:
        require(before[field] == after[field], label + ': changed ' + field)
    require(not before['fits'] or after['fits'], label + ': new paper limit')
    if after['fits']:
        require(not after['diagnostics'], label + ': unexpected diagnostics')
    else:
        require(after['diagnostics'] and {d['code'] for d in after['diagnostics']} == {'paper.overflow'}, label + ': explicit paper diagnostic')
    native = after['native']
    require(1 <= native['considered'] <= budget, label + ': candidate budget')
    require(native['smallestTextPt'] >= floor - .001, label + ': font floor')
    require(native['outsideLabels'] == native['overfullLabels'] == 0, label + ': outside/overfull labels')
    require(native['overlappingLabels'] <= before['native']['overlappingLabels'], label + ': increased label overlaps')


def validate_clearance(captions, label):
    require(bool(captions), label + ': caption inventory')
    for caption in captions:
        require(caption['frameGap'] is None or caption['frameGap'] >= 2.9, label + ': frame clearance')
        require(caption['headingGap'] is None or caption['headingGap'] >= 3.9, label + ': heading clearance')


@contextmanager
def inherited_receipts():
    """Adapt only the receipt location/reference hash, restoring legacy globals."""
    old = prior.OUT, prior.RC13_CORE_SHA256
    prior.OUT, prior.RC13_CORE_SHA256 = OUT, RC14_CORE_SHA256
    try:
        yield
    finally:
        prior.OUT, prior.RC13_CORE_SHA256 = old


def check_catalogue(engine, core):
    report = receipt('cases/current-' + engine, core, engine, strict=True)
    require(report['version'] == RELEASE and report['mode'] == 'proof', 'catalogue: release/proof mode')
    declared = {doc['id']: doc for doc in documents()}
    validate_inventory(report['cases'], declared, 'catalogue')
    rows = {doc['id']: doc for doc in report['cases']}
    archived_path = ROOT / f'evidence/rc14/cases/current-{engine}.json'
    archive = json.loads(archived_path.read_text())
    archive_receipt = json.loads((ROOT / 'evidence/rc14/verification.json').read_text())
    require(sha(archived_path) == archive_receipt['evidenceSHA256'][f'cases/current-{engine}.json'], 'catalogue: archived RC14 receipt')
    require(archive['coreSHA256'] == RC14_CORE_SHA256, 'catalogue: archived RC14 core')
    old = {row['id']: row for row in archive['cases']}
    require(set(old) <= set(rows), 'catalogue: previous manuscript removed')
    for id_, previous in old.items():
        require(rows[id_]['sourceSHA256'] == previous['sourceSHA256'], id_ + ': previous source changed')
    generated, warnings, diagnosed, constrained, improved = 0, [], [], [], []
    for id_, doc in rows.items():
        spec = declared[id_]
        for field in ('path', 'anchors', 'type', 'expectedDiagnostics', 'allowPaperOverflow', 'expectedWarnings'):
            require(doc[field] == spec[field], id_ + ': declared ' + field)
        require(doc['sourceSHA256'] == sha(ROOT / spec['path']), id_ + ': stale source')
        require(set(doc['papers']) == PAPERS, id_ + ': paper sizes')
        source = (ROOT / spec['path']).read_text()
        budget = candidate_budget(doc['type'], source)
        for paper, item in doc['papers'].items():
            label = id_ + '-' + paper
            if spec['expectedWarnings'].get(paper):
                require(spec['type'].startswith('C4') and 'UpdateRelStyle(' in source and id_ in old, label + ': author warning declaration')
                state = prior.validate_author_warning(item, old[id_]['papers'][paper], label, paper, budget)
            else:
                state = validate_page(item, label, paper, spec['expectedDiagnostics'].get(paper, ()), paper in spec['allowPaperOverflow'], budget)
            if state in ('printed', 'author-warning'):
                generated += 1
                if id_ in old and not old[id_]['papers'][paper]['ok']:
                    improved.append(label)
                if engine == 'chromium':
                    require(item['svgSHA256'] == sha(OUT / 'cases/current-svg' / f'{label}.svg'), label + ': saved SVG')
                if state == 'author-warning':
                    warnings.append({'id': id_, 'paper': paper, 'codes': spec['expectedWarnings'][paper]})
            elif state == 'paper-limit':
                if id_ in old:
                    require(not old[id_]['papers'][paper]['ok'], label + ': new paper limit')
                constrained.append(label)
            else:
                diagnosed.append({'id': id_, 'paper': paper, 'codes': spec['expectedDiagnostics'][paper]})
    return report, {'documents': len(rows), 'declarations': len({r['type'] for r in rows.values()}), 'paperProofs': len(rows) * 2,
                    'generated': generated, 'expectedAuthorWarnings': warnings, 'expectedSourceDiagnostics': diagnosed,
                    'knownPaperLimits': constrained, 'improved': improved,
                    'outcomes': {'warningFree': generated-len(warnings), 'authorWarnings': len(warnings), 'paperLimits': len(constrained), 'inputDiagnostics': len(diagnosed)}}


def validate_generated(record, baseline, core):
    require(record['coreSHA256'] == core and baseline['coreSHA256'] == RC14_CORE_SHA256, 'generated: build identities')
    for item in (record, baseline):
        require(item['strictEnvironment'] and not item['externalRequests'] and not item['pageErrors'], 'generated: strict offline environment')
        validate_environment(item['browser'], record['browser']['engine'])
    expected = {doc['id']: doc for doc in generated_cases()}
    validate_inventory(record['cases'], expected, 'generated')
    validate_inventory(baseline['cases'], expected, 'generated baseline')
    rows, old = ({doc['id']: doc for doc in item['cases']} for item in (record, baseline))
    failures, asserted = [], 0
    for id_, spec in expected.items():
        doc = rows[id_]
        require(doc['type'] == spec['type'] and doc['labels'] == spec['labels'], id_ + ': declared source')
        require(doc['sourceSHA256'] == old[id_]['sourceSHA256'] == sha256(spec['source'].encode()).hexdigest(), id_ + ': generated source hash')
        require(set(doc['papers']) == PAPERS, id_ + ': generated papers')
        for paper, item in doc['papers'].items():
            label = id_ + '-' + paper
            if item['ok']:
                validate_page(item, label, paper, candidate_budget=candidate_budget(spec['type'], spec['source']))
                require(not item['issues'], label + ': unexpected issue')
            else:
                require(item['sourcePreserved'] and not old[id_]['papers'][paper]['ok'], label + ': new generated failure')
                previous = old[id_]['papers'][paper]
                require(previous['sourcePreserved'] and {d['code'] for d in previous['diagnostics']} == {'paper.overflow'}, label + ': reference was not a paper limit')
                require({d['code'] for d in item['diagnostics']} == {'paper.overflow'} and set(item['issues']) == {'paper.overflow'}, label + ': non-paper failure')
                visible = item['overflowInspection']
                validate_visible(visible, label, candidate_budget(spec['type'], spec['source']))
                require(not visible['fits'] and {d['code'] for d in visible['diagnostics']} == {'paper.overflow'}, label + ': hidden paper limit')
                failures.append({'id': id_, 'paper': paper, 'issues': item['issues']})
            asserted += len(spec['labels'])
    require(record['labelAssertionsPlanned'] == record['labelAssertionsRun'] == asserted, 'generated: all authored labels')
    key = lambda row: (row['id'], row['paper'])
    require(sorted(record['failures'], key=key) == sorted(failures, key=key) and record['passed'] == (not failures), 'generated: failure inventory')
    return {'documents': len(rows), 'paperProofs': len(rows)*2, 'labelAssertions': asserted,
            'knownPaperOverflows': [r['id']+'-'+r['paper'] for r in failures]}


def test_driver(name):
    """Reuse manuscript inventories, never a driver's pass/fail summary."""
    path = str(ROOT / 'tests')
    if path not in sys.path:
        sys.path.insert(0, path)
    return __import__(name)


def check_class_words(engine, core):
    record = receipt('class/class-words-' + engine, core, engine, baseline=True)
    sources = test_driver('inspect_class_words').sources()
    wanted = {name+'-'+paper for name in sources for paper in PAPERS} | {'fixed-accounting-A5'}
    validate_inventory(record['cases'], wanted, 'class words')
    improvements = []
    for key, pair in record['cases'].items():
        before, after = pair['before'], pair['after']
        if key == 'fixed-accounting-A5':
            require(after['sourcePreserved'] and after['text'] == before['text'] and after['edges'] == before['edges'], key + ': fixed meaning')
            require(after['native']['considered'] == 1 and not any(n['modified'] for n in after['nodes']), key + ': fixed geometry')
            continue
        name, paper = key.rsplit('-', 1)
        require(before['sourceSHA256'] == after['sourceSHA256'] == sha256(sources[name].encode()).hexdigest(), key + ': source identity')
        validate_pair(before, after, key, ('text', 'rawText', 'edges', 'cardinality'))
        signature = lambda row: sorted((n['name'], n['members'], n['methods']) for n in row['nodes'])
        require(signature(before) == signature(after), key + ': class compartments')
        require(prior.class_style_signature(after) == prior.class_style_signature(before, True), key + ': character styling')
        require(after['nodeOverlaps'] == 0 and all(n['intrusion'] == 0 for n in after['nodes']), key + ': class box geometry')
        require(after['native']['overlappingLabels'] == 0, key + ': text overlap')
        if before['fits']:
            require(after['native']['smallestTextPt'] >= before['native']['smallestTextPt']-.01, key + ': font regression')
        for item in (before, after):
            require(item['wordBreaks']['brokenWords'] == sum(r['brokenWords'] for r in item['wordBreaks']['rows']), key + ': word metric inventory')
        if after['wordBreaks']['brokenWords'] < before['wordBreaks']['brokenWords']:
            improvements.append(key)
    sample = record['cases']['class-readable-accounting-A5']['after']
    names = [row for row in sample['wordBreaks']['rows'] if row['text'] in ('AccountingEntry', 'AdjustmentRecord')]
    require(sample['fits'] and sample['native']['smallestTextPt'] >= 8.24 and len(names) == 2 and all(row['brokenWords'] == 0 for row in names), 'class accounting: readable complete names')
    require('class-readable-accounting-A5' in improvements, 'class accounting: repaired word breaks')
    return {'outputs': len(wanted), 'improvedWordBreaks': improvements, 'fixedControls': 1,
            'textCompartmentStyleAndRelationshipPreserved': True}


def check_er_readability(engine, core):
    report = receipt('er/er-readability-' + engine, core, engine, baseline=True)
    sources = test_driver('inspect_er_readability').sources()
    wanted = {name+'-'+paper+'-'+policy for name in sources for paper in PAPERS for policy in ('preserve', 'auto')}
    validate_inventory(report['cases'], wanted, 'ER readability')
    comments, fonts = [], []
    for key, pair in report['cases'].items():
        name, paper, policy = key.rsplit('-', 2)
        before, after = pair['before'], pair['after']
        require(before['sourceSHA256'] == after['sourceSHA256'] == sha256(sources[name].encode()).hexdigest(), key + ': source identity')
        validate_pair(before, after, key, ('text', 'edges'), budget=4+int(policy == 'auto'))
        require(not after['broken'] and before['routes']['endpoints'] == after['routes']['endpoints'], key + ': route references/endpoints')
        for field in ('crossingPairs', 'nodeTraversals'):
            require(len(after['routes'][field]) <= len(before['routes'][field]), key + ': increased ' + field)
        require(after['extraCommentLines'] == after['native']['extraCommentLines'] == sum(max(0, len(c['rows'])-1) for c in after['comments']), key + ': independently measured description lines')
        require([(c['entity'], c['text']) for c in before['comments']] == [(c['entity'], c['text']) for c in after['comments']], key + ': complete entity comments')
        if policy == 'preserve':
            require(after['native']['selectedDirection'] == after['native']['sourceDirection'], key + ': author direction')
        if after['fits'] and after['extraCommentLines'] < before['extraCommentLines']:
            comments.append(key)
        if after['fits'] and after['native']['smallestTextPt'] > before['native']['smallestTextPt']+.15:
            fonts.append(key)
    improved = sorted(set(comments+fonts))
    require(report['improved'] == improved and sorted(report['improvedComments']) == sorted(comments) and sorted(report['improvedTypeSize']) == sorted(fonts), 'ER: improvement inventory')
    require('comment-branch-A5-auto' in improved and any(k.startswith('tall-table-A5') for k in improved), 'ER: required description and font improvements')
    controls = report['fixedControls']
    validate_inventory(controls, {name+'-'+paper+'-fixed' for name in ('single-long','comment-branch') for paper in PAPERS}, 'ER fixed controls')
    for key, pair in controls.items():
        before, after = pair['before'], pair['after']
        require(after['sourcePreserved'] and after['native']['considered'] == 1, key + ': fixed ER source/budget')
        require(all(after[k] == before[k] for k in ('text', 'edges', 'routes', 'fits', 'dimensions')), key + ': fixed ER geometry')
    return {'outputs': len(wanted), 'improved': improved, 'fixedControls': len(controls), 'relationshipAndCompleteCommentsPreserved': True}


def check_sequence_density(engine, core):
    report = receipt('sequence/sequence-density-' + engine, core, engine, baseline=True)
    sources = test_driver('inspect_sequence_density').manuscripts()
    wanted = {name+'-'+paper for name in sources for paper in PAPERS}
    validate_inventory(report['cases'], wanted, 'sequence density')
    require(report['sourceSHA256'] == {name: sha256(source.encode()).hexdigest() for name, source in sources.items()}, 'sequence density: source identity')
    require(not report['failures'], 'sequence density: driver failures')
    improved, constrained = [], []
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        validate_pair(before, after, key, ('text', 'actors', 'messages'))
        require(after['native']['overlappingLabels'] == 0, key + ': sequence text overlaps')
        if after['fits'] and not before['fits']:
            improved.append(key)
        if not after['fits']:
            constrained.append(key)
    require(report['cases']['sequence-eight-handoff-A5']['after']['fits'], 'sequence: eight participants must fit A5')
    for name, floor, budget in (('fixed', 8, 1), ('customFloor', 10, 3)):
        control = report[name]
        require(control['sourcePreserved'] and control['native']['considered'] <= budget and control['native']['smallestTextPt'] >= floor-.001, 'sequence: '+name)
        baseline = report['cases']['sequence-eight-handoff-A5']['before']
        require(all(control[field] == baseline[field] for field in ('text', 'actors', 'messages')), 'sequence: control meaning')
    return {'outputs': len(wanted), 'improved': improved, 'knownPaperLimits': constrained, 'fixedAndCustomMinimumPreserved': True}


def check_c4_clearance(engine, core):
    report = receipt('c4/caption-clearance-' + engine, core, engine, baseline=True)
    names = ('c4-authenticated-read', 'c4-regional-backup', 'c4-author-position', 'c4-nested-boundaries',
             'c4-reverse-relations', 'c4-bidirectional-stream', 'c4-directional-monitoring')
    sources = {name: (ROOT/f'fixtures/paper-cases/{name}.mmd').read_text() for name in names}
    sources.update({name: (ROOT/f'fixtures/quality-cases/{name}.mmd').read_text()
                    for name in ('c4-long-description', 'c4-search-containers', 'c4-zone-deployment')})
    sources.update({p.stem: p.read_text() for p in (ROOT/'fixtures/readability-cases').glob('c4-readable-*.mmd')})
    require(report['sourceSHA256'] == {name: sha256(source.encode()).hexdigest() for name, source in sources.items()}, 'C4 clearance: source identity')
    validate_inventory(report['cases'], {name+'-'+paper for name in sources for paper in PAPERS}, 'C4 clearance')
    require(not report['failures'], 'C4 clearance: driver failures')
    words_for = test_driver('inspect_c4_caption_groups').technology_words
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        name = key.rsplit('-', 1)[0]
        require(after['ok'] and after['sourcePreserved'] and (after['fits'] or not before['fits']), key + ': paper/source')
        require(all(before[field] == after[field] for field in ('text', 'markers', 'shapes')), key + ': text/markers/shapes')
        require(after['native']['smallestTextPt'] >= 8-.001 and after['native']['considered'] <= 3, key + ': font/budget')
        require(len(before['groups']) == len(after['groups']) == len(words_for(sources[name])), key + ': relation inventory')
        require(len(after['captionClearance']) == sum(len(g['captions']) for g in after['groups']), key + ': independently measured caption inventory')
        require([h['text'] for h in before['boundaryHeaders']] == [h['text'] for h in after['boundaryHeaders']], key + ': complete boundary heading inventory')
        for old, group, words in zip(before['groups'], after['groups'], words_for(sources[name]), strict=True):
            require([c['text'] for c in old['captions']] == [c['text'] for c in group['captions']], key + ': caption relationship association')
            require(all(old[field] == group[field] for field in ('owners', 'markerStart', 'markerEnd')), key + ': relation endpoint/marker')
            require(group['relationContacts'] == 0, key + ': relation crosses unrelated box')
            require(not words or (len(group['captions']) >= 2 and all(any(word in line for line in group['captions'][1]['lines']) for word in words)), key + ': complete technology words')
            if 'UpdateRelStyle' not in sources[name]:
                require(all(c['contacts'] == 0 for c in group['captions']), key + ': caption touches node')
                link = group['association']
                require(group['groupDistance'] <= 32 or (link and link['endDistance'] <= 2 and link['startDistance'] <= 5 and link['nodeContacts'] == 0 and not link['marker']), key + ': detached caption')
        if 'UpdateRelStyle' in sources[name]:
            require(prior.same_c4_caption_geometry(before, after), key + ': author caption changed')
        else:
            validate_clearance(after['captionClearance'], key)
            require(all(not h['contacts'] for h in after['boundaryHeaders']), key + ': boundary heading touches node')
            audit = after['native']['c4Geometry']
            require(audit['complete'] and audit['captionFrameContacts'] == audit['captionHeadingContacts'] == audit['headingNodeContacts'] == audit['relationNodeCrossings'] == 0, key + ': complete production audit')
    wanted_controls = {name+'-fixed-'+paper for name in ('c4-authenticated-read', 'c4-directional-monitoring') for paper in PAPERS}
    validate_inventory(report['controls'], wanted_controls, 'C4 fixed controls')
    for key, pair in report['controls'].items():
        after = pair['after']
        require(after['ok'] and after['sourcePreserved'] and after['markers'] == pair['before']['markers'], key + ': fixed source and arrows')
        require(prior.same_c4_caption_geometry(pair['before'], after) and after['native']['considered'] == 1, key + ': fixed geometry')
        require(pair['before']['boundaryHeaders'] == after['boundaryHeaders'], key + ': fixed boundary heading geometry')
    require(set(report['negativeControls']) == {'frame', 'heading', 'headingNode'}, 'C4: real contact controls')
    require(all(report['negativeControls'][name]['detected'] and report['negativeControls'][name]['gap'] < .1 for name in ('frame','heading')), 'C4: caption contact controls')
    require(report['negativeControls']['headingNode']['detected'] and report['negativeControls']['headingNode']['contacts'] > 0, 'C4: boundary heading/node negative control')
    return {'outputs': len(report['cases']), 'fixedControls': len(wanted_controls), 'negativeControls': 3,
            'captionFrameAndHeadingClearance': True, 'boundaryHeadingsAvoidNodes': True, 'endpointAndCaptionAssociationPreserved': True}


def check_charts(engine, core):
    report = receipt('charts/chart-formats-' + engine, core, engine)
    declared = json.loads((ROOT/'fixtures/chart-cases/manifest.json').read_text())['cases']
    specs = {doc['id']: doc for doc in declared}
    variants = [('A4', 'auto', 1), ('A5', 'auto', 1), ('A5', 'fixed', 1), ('A5', 'auto', .8)]
    wanted = {f'{id_}-{paper}-{mode}-{scale}' for id_ in specs for paper, mode, scale in variants}
    validate_inventory(report['cases'], wanted, 'chart formats')
    require({doc['type'] for doc in declared} == {'xychart-beta', 'sankey-beta', 'packet-beta', 'kanban', 'radar-beta', 'treemap-beta'}, 'charts: six declared native data families')
    checker = test_driver('inspect_chart_formats').check_semantics
    for key, item in report['cases'].items():
        id_, paper, mode, scale = key.rsplit('-', 3)
        spec = specs[id_]
        source = ROOT/spec.get('path', f'fixtures/chart-cases/{id_}.mmd')
        require(item['sourceSHA256'] == sha(source), key + ': chart source')
        checker(item, spec['type'])
        require(item['fits'] and not item['diagnostics'] and not item['foreignObjects'], key + ': static fitting chart')
        native = item['native']
        require(native['smallestTextPt'] >= 8-.002 and native['layoutScale'] == 1, key + ': physical text without geometric reduction')
        require(native['considered'] <= (1 if mode == 'fixed' else 2), key + ': chart candidate budget')
        require(all(native[k] == 0 for k in ('overlappingLabels', 'outsideLabels', 'overfullLabels')), key + ': chart labels')
        require(all(re.sub(r'\s', '', anchor) in item['text'] for anchor in spec['anchors']), key + ': chart visible source labels')
    boundaries = report['boundaries']
    validate_inventory(boundaries, {'packet-small-field-boundary','treemap-small-area-boundary','treemap-truncated-heading-boundary'}, 'chart boundary controls')
    for name, item in boundaries.items():
        require(item['sourceSHA256'] == sha(ROOT/f'fixtures/chart-cases/{name}.mmd'), name + ': boundary source identity')
        checker(item, 'packet-beta' if name.startswith('packet') else 'treemap-beta')
        require(item['native']['overfullLabels'] > 0 and any(d['code'] == 'native-label-overflow' for d in item['diagnostics']), name + ': visible text limit')
        require(item['proof']['sourcePreserved'] and not item['proof']['ok'] and any(d['code'] == 'native-label-overflow' for d in item['proof']['diagnostics']), name + ': failed print proof')
    aliases = report['aliases']
    validate_inventory(aliases, {'xychart','sankey','packet','treemap'}, 'chart declaration aliases')
    for name, item in aliases.items():
        kind = name+'-beta'
        doc = next(doc for doc in declared if doc['type'] == kind)
        source = (ROOT/doc['path']).read_text().replace(kind, name, 1)
        require(item['canonical'] == kind and item['sourceSHA256'] == sha256(source.encode()).hexdigest(), name + ': alias source/canonical declaration')
        checker(item, kind)
        require(item['fits'] and not item['diagnostics'], name + ': alias output')
    negative = (ROOT/'fixtures/chart-cases/xy-japanese-pr-delta.mmd').read_text()
    positive = (ROOT/'fixtures/chart-cases/xy-api-latency.mmd').read_text()
    controls = {
        'xy-negative-horizontal': ('xychart-beta', negative.replace('xychart-beta','xychart-beta horizontal',1)),
        'xy-truncated-axis': ('xychart-beta', positive.replace('0 --> 100','10 --> 100')),
        'packet-intentional-empty': ('packet-beta', (ROOT/'fixtures/chart-cases/packet-intentional-empty.mmd').read_text()),
        'treemap-intentional-ellipsis': ('treemap-beta', (ROOT/'fixtures/chart-cases/treemap-intentional-ellipsis.mmd').read_text()),
        'sankey-japanese-comments': ('sankey-beta', (ROOT/'fixtures/chart-cases/sankey-japanese-comments.mmd').read_text()),
        'treemap-host-scale-1.25': ('treemap-beta', (ROOT/'fixtures/chart-cases/treemap-bundle-size.mmd').read_text()),
    }
    validate_inventory(report['controls'], controls, 'chart semantic controls')
    for name, item in report['controls'].items():
        kind, source = controls[name]
        require(item['sourceSHA256'] == sha256(source.encode()).hexdigest(), name + ': control source identity')
        checker(item, kind)
        require(item['fits'] and not item['diagnostics'], name + ': control output')
        require(item['proof']['ok'] and item['proof']['sourcePreserved'] and not item['proof']['diagnostics'], name + ': successful proof control')
        if name == 'treemap-host-scale-1.25':
            require(item['requestedScale'] == 1.25 and item['native']['profile'] == 'compact' and item['native']['considered'] == 2, name + ': host enlargement and bounded recovery')
            require(item['native']['smallestTextPt'] >= 9-.002 and item['native']['layoutScale'] == item['placement']['additionalScale'] == 1, name + ': actual physical type without shrink')
            require(len(item['painted']['leaves']) == 4 and all(leaf['labelPainted'] and leaf['valuePainted'] for leaf in item['painted']['leaves']), name + ': complete visibly painted leaves and values')
    return {'manuscripts': len(specs), 'families': sorted({d['type'] for d in declared}), 'outputs': len(wanted), 'diagnosticControls': len(boundaries),
            'declarationAliases': len(aliases), 'semanticControls': len(controls), 'candidateDataAndPaintedValuesChecked': True, 'fixedAndHostScaleChecked': True}


def check_treemap_visibility(engine, core):
    report = receipt('charts/treemap-visibility-' + engine, core, engine)
    require(report['sourceSHA256'] == sha(ROOT/'fixtures/chart-cases/treemap-bundle-size.mmd'), 'treemap visibility: source identity')
    validate_inventory(report['cases'], {'restores-four-values','drops-hidden-value'}, 'treemap visibility controls')
    for key, row in report['cases'].items():
        require(row['sourcePreserved'] and row['fits'] and row['calls'] == row['native']['considered'] == 2, key + ': source/paper/budget')
        require(sorted(row['values']) == ['30','40','50','60'] and sorted(row['labels']) == ['API','Jobs','State','UI'], key + ': retained authored values and leaf names')
        if key == 'restores-four-values':
            require(row['removed'] is None and sorted(row['visibleValues']) == ['30','40','50','60'] and not row['diagnostics'] and row['native']['overfullLabels'] == 0, key + ': all values visible')
        else:
            require(row['removed'] in row['values'] and row['native']['profile'] == 'standard', key + ': destructive candidate rejected')
            require(not row['visibleValues'] and row['native']['overfullLabels'] == 4 and any(d['code'] == 'native-label-overflow' for d in row['diagnostics']), key + ': retained original hidden values with explicit limit')
    return {'controls': 2, 'allFourValuesRestored': True, 'deletedValueCandidateRejected': True}


def check_themes(engine, core):
    report = receipt('themes/theme-scale-' + engine, core, engine, baseline=True, strict=True)
    driver = test_driver('inspect_theme_scale')
    docs = driver.selected_documents()
    require(report['themes'] == list(driver.THEMES) and report['scales'] == [1, 1.25], 'themes: complete theme/scale matrix')
    wanted = {f'{doc["id"]}-{theme}-{scale}' for doc in docs for theme in driver.THEMES for scale in (1, 1.25)}
    validate_inventory(report['cases'], wanted, 'themes')
    require(report['sourceSHA256'] == {doc['id']: sha(ROOT/doc['path']) for doc in docs}, 'themes: source identity')
    require(not report['failures'], 'themes: driver failures')
    constrained = []
    for key, pair in report['cases'].items():
        item = pair['after']
        require(item['ok'] and item['sourcePreserved'], key + ': theme output/source')
        require(not item['missing'] and not item['outside'] and not item['broken'], key + ': visible theme labels/references')
        require(item['minPt'] >= 8-.01, key + ': actual printed font')
        require(item['fontFamilies'] and all('Noto Sans CJK JP' in name or 'Noto Serif CJK JP' in name for name in item['fontFamilies']), key + ': Japanese font face')
        for axis in ('Width', 'Height'):
            require(abs(item[axis.lower()+'Pt']-item['reported'+axis+'Pt']) < .06, key + ': measured physical '+axis)
        require(not pair.get('before', {}).get('fits') or item['fits'], key + ': theme paper regression')
        require(not ({d['code'] for d in item['diagnostics']}-{'paper.overflow'}), key + ': theme diagnostics')
        if not item['fits']:
            require(item['diagnostics'], key + ': undeclared overflow')
            constrained.append(key)
    return {'sources': len(docs), 'themes': len(driver.THEMES), 'scales': report['scales'], 'outputs': len(wanted), 'knownPaperLimits': constrained}


def check_chart_typography(engine, core):
    report = receipt('charts/typography-' + engine, core, engine)
    specs = {case['id']: case for case in test_driver('inspect_chart_typography').sources()}
    validate_inventory(report['cases'], {id_+'-'+paper for id_ in specs for paper in PAPERS}, 'chart typography')
    require(report['theme'] == 'shoseki' and report['requiredSizesPt'] == {'node':9,'group':12} and not report['failures'], 'typography: required theme properties')
    checker = test_driver('inspect_chart_formats').check_semantics
    for key, row in report['cases'].items():
        spec = specs[key.rsplit('-',1)[0]]
        require(row['sourceSHA256'] == sha256(spec['source'].encode()).hexdigest() and row['type'] == spec['type'] and row['expectedHeadings'] == spec['headings'], key + ': typography source contract')
        require(row['ok'] and row['fits'] and not row['diagnostics'] and not row['foreignObjects'], key + ': typography proof')
        checker(row, spec['type'])
        require(row['typography'] and any(t['role'] == 'node' for t in row['typography']), key + ': observed body text')
        headings = ''.join(t['text'] for t in row['typography'] if t['role'] == 'group')
        require(all(label in headings for label in spec['headings']), key + ': complete heading roles')
        for text in row['typography']:
            require(text['role'] in ('node','group'), key + ': known text role')
            font = 'Noto Sans CJK JP' if text['role'] == 'group' else 'Noto Serif CJK JP'
            size = 12 if text['role'] == 'group' else 9
            require(text['font'] == font and abs(text['sizePt']-size) < .002, key + ': actual required font and physical size')
    return {'outputs': len(report['cases']), 'theme':'shoseki', 'requiredSizesPt':report['requiredSizesPt'], 'bodyAndHeadingFontsChecked':True}


def check_flow(engine, core):
    branch = read('flow/branch-shapes-' + engine)
    require(branch['bundles'] == {'rc14': RC14_CORE_SHA256, 'rc15': core}, 'branch: frozen build identities')
    require(branch['browser'] == PIN[engine] and not branch['externalRequests'], 'branch: offline browser')
    validate_environment(branch['environment'], engine)
    require(len(branch['cases']) == branch['summary']['cases'] == branch['summary']['fitsAfter'] == 112, 'branch: all shape/paper cases')
    for key, pair in branch['cases'].items():
        before, after = pair['rc14'], pair['rc15']
        require(after['fits'] and not after['diagnostics'], key + ': flow paper')
        require(all(after[f] == before[f] for f in ('signature', 'nodes', 'edges', 'groups', 'shapes')), key + ': flow meaning')
        require(all(after[f] <= before[f] for f in ('bends', 'crossings', 'contacts')), key + ': route regression')
        require(after['smallestTextPt'] >= before['smallestTextPt']-.001, key + ': flow font')
    outputs = {}
    for name, count in [('git-release-tags', 12), ('class-compartments', 8), ('small-native-paper', 8)]:
        report = receipt('flow/'+name+'-'+engine, core, engine, baseline=True)
        require(len(report['cases']) == count, name + ': case count')
        for key, pair in report['cases'].items():
            before, after = pair['before'], pair['after']
            require(after['fits'] and after['text'] == before['text'], key + ': paper/text')
            if name == 'git-release-tags':
                require(report['overlapMetric'] == 'transformed convex polygons, separating-axis test, 1px tolerance', 'Git tags: rotation-aware metric')
                require(not after['diagnostics'] and after['overlaps'] == 0 and after['graph'] == before['graph'], key + ': Git graph/label')
                if key.startswith('vertical-tags-'):
                    require(after['polygons'] == before['polygons'], key + ': authored rotated tags')
            elif name == 'class-compartments':
                require(after['sourcePreserved'] and not after['infringements'] and after['links'] == before['links'], key + ': class compartments')
            else:
                require(after['originalSource'] and not after['diagnostics'], key + ': native source/diagnostics')
                require(all(after[f] == before[f] for f in ('markers', 'connections', 'relations')), key + ': native relationship symbols')
                require(after['native']['overlappingLabels'] == 0 and after['isolatedTaskGlyphs'] == 0, key + ': task labels')
                require(after['native']['smallestTextPt'] >= before['native']['smallestTextPt']-.001, key + ': native font')
        outputs[name] = count
    return {'branchOutputs': len(branch['cases']), **outputs, 'bendsBefore': branch['summary']['bendsBefore'], 'bendsAfter': branch['summary']['bendsAfter']}


def check_native(engine, core):
    report = receipt('native/readability-' + engine, core, engine, baseline=True)
    specs = json.loads((ROOT/'fixtures/quality-cases/manifest.json').read_text())['cases']
    selected = {doc['id']: doc for doc in specs if doc['type'] in ('sequenceDiagram', 'gantt', 'timeline')}
    validate_inventory(report['cases'], {name+'-'+paper for name in selected for paper in PAPERS}, 'native readability')
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        spec = selected[key.rsplit('-', 1)[0]]
        require(after['fits'] and not after['diagnostics'] and after['native']['smallestTextPt'] >= 8-.001, key + ': native paper/font')
        require(after['native']['overlappingLabels'] == after['native']['outsideLabels'] == after['obscuredEvents'] == 0, key + ': native label geometry')
        require(all(re.sub(r'\s', '', anchor) in after['text'] for anchor in spec['anchors']), key + ': complete labels')
        require(before['actorBoxes'] == after['actorBoxes'] and before['messageLines'] == after['messageLines'], key + ': sequence meaning')
        require(len(before['dates']) == len(after['dates']) and all(abs(a[k]-b[k]) < .025 for a,b in zip(before['dates'],after['dates'],strict=True) for k in ('start','end')), key + ': task dates')
    members = receipt('native/long-members-' + engine, core, engine, baseline=True)
    names = ('er-long-comments', 'class-long-signatures', 'er-explicit-lr', 'class-explicit-rl')
    validate_inventory(members['cases'], {name+'-'+paper for name in names for paper in PAPERS}, 'long members')
    for key, pair in members['cases'].items():
        before, after = pair['before'], pair['after']
        validate_pair(before, after, key, ('text','markers','edgeCount'), budget=4 if key.startswith('er-') else 3)
        require(after['native']['overlappingLabels'] == 0, key + ': member overlap')
        if key.startswith('er-long-comments-'):
            require(after['fits'], key + ': required ER paper fit')
        if key.startswith('er-explicit-lr-'):
            require(after['centers']['ORDER']['x'] < after['centers']['CUSTOMER']['x'], key + ': author LR')
        if key.startswith('class-explicit-rl-'):
            require(after['centers']['OrderApplicationService']['x'] > after['centers']['OrderRepository']['x'], key + ': author RL')
    c4 = receipt('c4/c4-paper-' + engine, core, engine, baseline=True)
    require(len(c4['cases']) == 10 and not c4['failures'] and len(c4['sourceDiagnostics']) == 5, 'C4 paper: all normal and duplicate-relation cases')
    for item in c4['sourceDiagnostics']:
        require(not item['ok'] and item['originalSource'] and item['sourceSHA256'] == sha256(item['source'].encode()).hexdigest(), 'C4 duplicate: source identity')
        require([d['code'] for d in item['diagnostics']] == ['c4-repeated-relation'], 'C4 duplicate: specific diagnostic')
    for key, pair in c4['cases'].items():
        before, after = pair['before'], pair['after']
        require(after['ok'] and after['fits'] and after['originalSource'] and not after['diagnostics'], key + ': C4 paper/source')
        require(all(before[f] == after[f] for f in ('text', 'markers', 'connections', 'shapes')), key + ': C4 meaning')
        require(after['outside'] == after['native']['overlappingLabels'] == after['native']['outsideLabels'] == 0 and after['native']['smallestTextPt'] >= 8-.001, key + ': C4 labels/font')
    captions = receipt('c4/c4-relation-labels-' + engine, core, engine, baseline=True)
    validate_inventory(captions['cases'], {name+'-'+paper for name in ('c4-search-containers','c4-long-description') for paper in PAPERS}, 'C4 caption labels')
    for key, pair in captions['cases'].items():
        before, after = pair['before'], pair['after']
        require(after['fits'] and after['source'] and not after['diagnostics'], key + ': C4 caption output')
        require(before['text'] == after['text'] and before['markers'] == after['markers'] and [c['text'] for c in before['captions']] == [c['text'] for c in after['captions']], key + ': C4 caption association')
        limit = 24 if key.startswith('c4-search-containers-') else max(24, max(c['distance'] for c in before['captions']))
        for caption in after['captions']:
            link = caption.get('association')
            linked = link and link['endDistance'] <= 2 and link['startDistance'] <= 5 and link['nodeContacts'] == 0 and not link['marker']
            require(caption['contacts'] == 0 and (caption['distance'] <= limit+.1 or linked), key + ': C4 caption proximity/leader')
        require(after['native']['smallestTextPt'] >= 8-.001, key + ': C4 caption font')
    routes = receipt('c4/c4-route-' + engine, core, engine, baseline=True)['cases']
    before, after = routes['before'], routes['after']
    require(after['fits'] and after['native']['smallestTextPt'] >= 8-.001 and len(before['links']) == len(after['links']) == 2, 'C4 route: paper/relations')
    require(any(link['detour'] for link in after['links']), 'C4 route: observed detour')
    for a,b in zip(before['links'], after['links'], strict=True):
        require(not b['hits'] and not b['labelHits'] and b['marker'], 'C4 route: box/text avoidance and arrowhead')
        for side in ('from', 'to'):
            require(a[side]['name'] == b[side]['name'] and all(abs(a[side][k]-b[side][k]) < .05 for k in ('x','y')), 'C4 route: endpoint attachment')
    return {'readabilityOutputs': len(report['cases']), 'longMemberOutputs': len(members['cases']),
            'c4Outputs': len(c4['cases']), 'duplicateRelationDiagnostics': 5, 'c4CaptionOutputs': len(captions['cases']), 'c4RoutedRelations': 2}


def check_orientation(engine, core):
    report = receipt('orientation/orientation-' + engine, core, engine, baseline=True)
    sources = {d['id']: d for d in generated_cases() if d['type'] in ('classDiagram', 'stateDiagram-v2', 'erDiagram')}
    wanted = {name+'-'+paper for name in sources for paper in PAPERS}
    validate_inventory(report['cases'], wanted, 'orientation')
    improved = []
    for key, variants in report['cases'].items():
        require(set(variants) == {'before-preserve','after-preserve','after-auto'}, key + ': orientation variants')
        baseline = variants['before-preserve']
        spec = sources[key.rsplit('-', 1)[0]]
        for policy in ('preserve','auto'):
            row = variants['after-'+policy]
            budget = (4 if spec['type'] == 'erDiagram' else 3)+int(policy == 'auto')
            validate_pair(baseline, row, key+'-'+policy, ('text','edges'), budget=budget)
            require(not row['broken'], key + ': SVG references')
            native = row['native']
            require(native['orientationPolicy'] == policy and native['orientationStatus'] in ('preserved','compared','not-needed'), key + ': direction audit')
            if policy == 'preserve':
                require(native['selectedDirection'] == native['sourceDirection'], key + ': author direction')
            if policy == 'auto' and key.rsplit('-',1)[0].endswith('-lr'):
                require(row['fits'], key + ': opt-in horizontal source')
            if policy == 'auto' and row['fits'] and not variants['after-preserve']['fits']:
                improved.append(key)
    fixed, minimum = report['fixed'], report['largerMinimum']
    require(fixed['sourcePreserved'] and fixed['native']['selectedDirection'] == 'LR' and fixed['native']['considered'] == 1 and fixed['native']['orientationStatus'] == 'fixed', 'orientation: fixed author direction')
    require(minimum['sourcePreserved'] and minimum['native']['smallestTextPt'] >= 10-.001, 'orientation: custom minimum')
    require(set(report['skipped']) == {'source-limit','ambiguous-source','label-limit','candidate-unavailable'}, 'orientation: bounded fallback inventory')
    for status, row in report['skipped'].items():
        require(row['ok'] and row['sourcePreserved'] and row['native']['orientationStatus'] == status and row['native']['considered'] <= 4, 'orientation fallback: '+status)
        if status != 'candidate-unavailable':
            require(row['native'].get('selectedDirection') in (None,'LR'), 'orientation fallback: direction')
    require(set(report['ui']) == {'recipeV6','v5PreservesDirection','reload','conditionalPaper','fixedRespected','unsupportedDiagnosed','engineeringControl','mobileWidth'} and all(report['ui'].values()), 'orientation: editor/recipe checks')
    return {'sourcePaperCases': len(wanted), 'renderedComparisons': len(wanted)*3, 'optInImprovements': improved, 'ui': report['ui']}


def check_er_compact(engine, core):
    report = receipt('er/er-compact-' + engine, core, engine, baseline=True)
    source = (ROOT/'fixtures/paper-cases/er-comment-direction.mmd').read_text()
    require(report['sourceSHA256'] == sha256(source.encode()).hexdigest() and report['referenceSHA256'] == sha256(prior.without_orientation(source).encode()).hexdigest(), 'ER compact: source/reference identity')
    wanted = {name+'-'+paper for name in ('comment-branch','long-comments','long-comments-rl') for paper in PAPERS}
    validate_inventory(report['cases'], wanted, 'ER compact')
    improved = []
    for key, variants in report['cases'].items():
        require(set(variants) == {'before-preserve','after-preserve','after-auto'}, key + ': ER policy variants')
        baseline = variants['before-preserve']
        for policy in ('preserve','auto'):
            row = variants['after-'+policy]
            validate_pair(baseline, row, key+'-'+policy, ('text','edges'), budget=4+int(policy == 'auto'))
            require(not row['broken'] and row['native']['overlappingLabels'] == 0, key + ': ER geometry/reference')
            if policy == 'preserve':
                require(row['native']['selectedDirection'] == row['native']['sourceDirection'], key + ': ER author direction')
            if policy == 'auto' and key.startswith('comment-branch-'):
                require(row['fits'], key + ': long comment branch fits')
            if row['fits'] and not baseline['fits']:
                improved.append(key+'-'+policy)
    return {'sourcePaperCases': len(wanted), 'renderedComparisons': len(wanted)*3, 'improved': improved}


def check_sequence_columns(engine, core):
    report = receipt('sequence/sequence-columns-' + engine, core, engine, baseline=True)
    wanted = {name+'-'+paper for name in ('sequence-five-stage','sequence-eight-handoff','fragments','authored-breaks') for paper in PAPERS}
    validate_inventory(report['cases'], wanted, 'sequence columns')
    require(not report['knownPaperLimits'], 'sequence columns: eight-actor A5 limit must be resolved')
    improved = []
    for key, pair in report['cases'].items():
        before, after = pair['before'], pair['after']
        validate_pair(before, after, key, ('text','actors','messages'))
        require(after['fits'] and after['native']['overlappingLabels'] == 0, key + ': sequence paper/labels')
        if not before['fits']:
            improved.append(key)
    require(report['fixed']['sourcePreserved'] and report['fixed']['native']['considered'] == 1, 'sequence columns: fixed control')
    return {'outputs': len(wanted), 'improved': improved, 'knownPaperLimits': []}


def check_orientation_routes(engine, core):
    report = receipt('routes/orientation-routes-' + engine, core, engine)
    sources = test_driver('inspect_orientation_routes').sources()
    validate_inventory(report['cases'], sources, 'orientation routes')
    for key, pair in report['cases'].items():
        before, after = pair['preserve'], pair['auto']
        validate_pair(before, after, key, ('text','edges'), budget=5 if key.startswith('er-') else 4)
        require(not after['broken'] and before['routes']['endpoints'] == after['routes']['endpoints'], key + ': route owners/references')
        for field, delta in (('crossingPairs','crossingDelta'),('nodeTraversals','traversalDelta')):
            observed = len(after['routes'][field])-len(before['routes'][field])
            require(pair[delta] == observed and observed <= 0, key + ': route interference')
    return {'sources': len(sources), 'renderedOutputs': len(sources)*2, 'newCrossings': 0, 'newNodeTraversals': 0}


def check_reader(engine):
    record = read('cases/gallery-' + engine)
    validate_environment(record['browser'], engine)
    require(record['strictEnvironment'] and not record['pageErrors'] and not record['externalRequests'], 'reader: strict offline environment')
    from make_readability_reader import manuscripts
    count = len(manuscripts())
    require(record['cases'] == count and record['search'], 'reader: complete manuscripts and search')
    require(record['pageSHA256'] == sha(OUT/'index.html') and record['fontSHA256'] == sha(ROOT/'evidence/rc10/systems/editor-font.js'), 'reader: current page and font bytes')
    require(record['measurementsSHA256'] == sha(OUT/'cases/current-chromium.json'), 'reader: current measurements')
    require({(r['width'],r['fontPx'],r['paper']) for r in record['layout']} == {(w,f,p) for w,f in ((1440,16),(390,16),(320,32)) for p in PAPERS}, 'reader: responsive matrix')
    require(all(r['horizontalOverflow'] <= 1 and not r['missingGlyphs'] for r in record['layout']), 'reader: overflow/missing glyphs')
    return {'manuscripts': count, 'responsiveViews': len(record['layout'])}


def check_printed(core, measured):
    record = receipt('printed', core, 'chromium')
    from make_readability_reader import manuscripts
    from make_development_reader import portable
    wanted = [doc['id'] for doc in manuscripts()]
    sources = {doc['id']: doc for doc in measured['cases'] if doc['id'] in wanted}
    require(set(record['books']) == PAPERS, 'PDF: both paper sizes')
    for paper, book in record['books'].items():
        require(book['path'] == f'evidence/rc15/paper-{paper}.pdf' and sha(ROOT/book['path']) == book['sha256'], 'PDF: current path and bytes')
        require([page['id'] for page in book['pages']] == wanted and [page['page'] for page in book['pages']] == list(range(1,len(wanted)+1)), 'PDF: manuscript and page order')
        for page in book['pages']:
            source = sources[page['id']]
            item = source['papers'][paper]
            require(page['sourceSHA256'] == source['sourceSHA256'] and page['type'] == source['type'], 'PDF: source and declaration')
            if item['ok'] and not item['diagnostics']:
                require(page['outcome'] == 'drawn' and page['anchors'] == source['anchors'], 'PDF: drawing/anchor inventory')
                require(abs(page['minTextPt']-item['minPt']) < .3 and page['minTextPt'] >= 7.99 and min(page['marginsMm']) > 14.7, 'PDF: actual 8 pt minimum and paper margins')
                raw = OUT/'cases/current-svg'/f'{page["id"]}-{paper}.svg'
                require(sha(raw) == item['svgSHA256'], 'PDF: original measured SVG')
                require(page['svgSHA256'] == sha(OUT/'figures'/raw.name), 'PDF: printed SVG bytes')
                require(page['svgSHA256'] == sha256(portable(raw.read_text()).encode()).hexdigest(), 'PDF: exact measured SVG with reproducible embedded fonts')
            else:
                require(page['outcome'] == 'diagnosed' and page['minTextPt'] >= 9.5, 'PDF: readable diagnostic')
                require(page['codes'] == [d['code'] for d in item['diagnostics']] and page['messages'] == [d['message'] for d in item['diagnostics']], 'PDF: complete diagnostic')
    require(record['physicalPrinterChecked'] is False, 'PDF: no physical printer claim')
    return record


def check_runtime(core, supplied=None):
    record = receipt('runtime', core)
    require(record['previousArchiveSHA256'] == RC14_ZIP_SHA256, 'runtime: archived predecessor')
    with TemporaryDirectory() as tmp:
        built = Path(tmp)/'runtime.zip'
        create_runtime(built, host_mermaid=ROOT/'comparison/vendor/mermaid-12.2.0.min.js')
        require(sha(built) == record['runtimeSHA256'], 'runtime: reproducible ZIP')
        if supplied is not None:
            require(sha(supplied) == record['runtimeSHA256'], 'runtime: supplied archive')
    for engine in ENGINES:
        rec = read('runtime-'+engine)
        require(rec['engine'] == engine and rec['version'] == PIN[engine], 'runtime: browser identity')
        require(rec['archiveSHA256'] == record['runtimeSHA256'] and not rec['externalRequests'], 'runtime: offline checked ZIP')
        require(rec['runtime']['version'] == rec['outcome']['version'] == RELEASE and rec['runtime']['scripts']['dist/zugumi.js'] == core, 'runtime: core/version')
        require(rec['outcome']['bridge'] and [r['engine'] for r in rec['outcome']['rows']] == ['print','mermaid','beautiful'], 'runtime: host bridge/engines')
        require(all(r['sourcePreserved'] and r['terminalLabel'] for r in rec['outcome']['rows']), 'runtime: source/terminal text')
        require(len(rec['cyclicProof']) == 4 and all(r['fits'] and r['edges'] == 5 for r in rec['cyclicProof']), 'runtime: cyclic relations')
        host = rec['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: host graph meaning')
        require(abs(host['usableMm']-220) < .025 and abs(host['drawnMm']-220) < .025, 'runtime: host physical height')
    return record


def audit_receipt_cores(core):
    """Reject accidentally copied experimental receipts in the final tree."""
    historical = {}
    references = {f'generated/baseline-{engine}.json' for engine in ENGINES}
    for path in sorted(OUT.rglob('*.json')):
        if path.name == 'verification.json':
            continue
        record = json.loads(path.read_text())
        if not isinstance(record, dict) or 'coreSHA256' not in record:
            continue
        name = path.relative_to(OUT).as_posix()
        observed = record['coreSHA256']
        if name in references:
            require(observed == RC14_CORE_SHA256, name + ': archived reference core')
        elif name == 'charts/typography-before.json':
            require(re.fullmatch('[0-9a-f]{64}', observed) and observed != core and record['failures'], name + ': explicit failed typography reference')
            historical[name] = {'sha256': sha(path), 'coreSHA256': observed, 'scope': 'pre-fix typography failure; excluded from current acceptance'}
        else:
            require(observed == core, name + ': stale final evidence core')
    return historical


def verify(previous=None, runtime=None):
    release = json.loads((ROOT/'package.json').read_text())['version']
    require(release == RELEASE, 'RC15 verifier called for another release')
    if previous is not None:
        require(sha(previous) == RC14_ZIP_SHA256, 'Wrong RC14 source archive')
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks = {'previousArchiveSHA256': RC14_ZIP_SHA256}
    measured = None
    for engine in ENGINES:
        report, catalogue = check_catalogue(engine, core)
        if engine == 'chromium':
            measured = report
        with inherited_receipts():
            unchanged = {
                'classReflow': prior.check_class_reflow(engine, core),
                'sequenceActorGeometry': prior.check_sequence_actor_geometry(engine, core),
                'c4CaptionGroups': prior.check_c4_groups(engine, core),
                'c4SearchBudget': prior.check_c4_budget(engine, core),
            }
        checks[engine] = {
            'catalogue': catalogue,
            'generatedNative': validate_generated(read('generated/current-'+engine), read('generated/baseline-'+engine), core),
            'flow': check_flow(engine, core), 'native': check_native(engine, core),
            'orientation': check_orientation(engine, core), 'erTables': check_er_compact(engine, core),
            'sequenceColumns': check_sequence_columns(engine, core), 'orientationRoutes': check_orientation_routes(engine, core),
            'classWords': check_class_words(engine, core), 'erReadability': check_er_readability(engine, core),
            'sequenceDensity': check_sequence_density(engine, core), 'c4Clearance': check_c4_clearance(engine, core),
            'chartFormats': check_charts(engine, core), 'chartTypography': check_chart_typography(engine, core), 'treemapVisibility': check_treemap_visibility(engine, core), 'themeScale': check_themes(engine, core),
            'reader': check_reader(engine), **unchanged,
        }
    require(checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes'], 'catalogue: cross-browser outcome inventory')
    performance = read('native/performance-chromium')
    require(performance['bundleSHA256'] == {'before': RC14_CORE_SHA256, 'after': core}, 'performance: measured builds')
    validate_environment(performance['browser'], 'chromium')
    from benchmark_native_readability import CASE_IDS
    validate_inventory(performance['cases'], CASE_IDS, 'performance sources')
    performance_specs = {doc['id']: doc for doc in documents() if doc['id'] in CASE_IDS}
    require(performance['sourceSHA256'] == {name:sha(ROOT/performance_specs[name]['path']) for name in CASE_IDS}, 'performance: measured source identities')
    require(not performance['externalRequests'] and performance['warmups'] >= 1 and performance['samples'] >= 7, 'performance: offline sampling')
    for key, pair in performance['cases'].items():
        item = pair['after']
        spec = performance_specs[key]
        budget = candidate_budget(spec['type'], (ROOT/spec['path']).read_text())
        require(item['fits'] and item['considered'] <= budget and item['smallestTextPt'] >= 7.5-.001, key + ': performance output')
        require(len(item['elapsedMs']) == performance['samples'] and item['medianMs'] < 1000 and item['maxMs'] < 5000, key + ': rendering time bound')
    printed = check_printed(core, measured)
    dist = check_runtime(core, runtime)
    historical = audit_receipt_cores(core)
    target = OUT/'verification.json'
    review = ('src','scripts','tests','engineering','fixtures/system-design','fixtures/development-formats',
              'fixtures/architecture-levels','fixtures/quality-cases','fixtures/paper-cases','fixtures/readability-cases',
              'fixtures/chart-cases','fixtures/regressions','evidence/rc10/systems','distribution')
    result = {'release': release, 'unit': unit_results(), 'pythonTests': python_checks(), 'guideLinksChecked': local_links(),
              'browserChecks': checks, 'runtimeSHA256': dist['runtimeSHA256'], 'bundleSHA256': bundles,
              'comparisonSHA256': comparison_hashes(), 'distributionSHA256': {'dist/'+name:value for name,value in file_manifest(ROOT/'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder+'/'+name:value for folder in review for name,value in file_manifest(ROOT/folder).items()},
              'engineeringBooks': {paper: book['sha256'] for paper,book in printed['books'].items()},
              'historicalEvidenceFiles': historical,
              'historicalEvidence': 'RC1–RC14 records are historical. RC15 current records bind to this exact core; previous comparisons use the verified RC14 core and identical authored source bytes. The explicitly listed typography-before failure is a pre-fix reference, not final acceptance.',
              'physicalPrinterChecked': False}
    write_json(target, result)
    print(release, result['unit'], result['pythonTests'], result['guideLinksChecked'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--runtime', type=Path)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
