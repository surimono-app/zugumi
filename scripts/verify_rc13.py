"""Bind RC13 acceptance evidence to its exact source, SVG, PDF and runtime bytes.

Earlier release evidence is historical. Generated stress cases that still exceed
paper size remain recorded failures; only regressions and missing content are
rejected by that stress-corpus gate. The curated catalogue has stricter gates.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from browser_env import PIN, ROOT, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from check_generated_native import cases as generated_cases
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / 'evidence/rc13'
ENGINES = ('chromium', 'webkit')
PAPERS = {'A4', 'A5'}
RC12_ZIP_SHA256 = '2cd4fc548fbf79eac45afea5a72efc9df8c0acf8a10841232a90be2b43d2e956'
RC12_CORE_SHA256 = 'f962326265d0bcafc347305124df7b6607c1956874cc28ab9ec1f22f1c12839a'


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


def validate_visible(item, label):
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
        require(all(profile[k] == 0 for k in ('overlappingLabels', 'outsideLabels', 'overfullLabels')), label + ': native geometry')
        require(1 <= profile['considered'] <= 3, label + ': candidate budget')


def validate_page(item, label, paper, expected_codes=()):
    require(item['sourcePreserved'], label + ': source changed')
    codes = [d['code'] for d in item['diagnostics']]
    if expected_codes:
        require(not item['ok'] and sorted(codes) == sorted(expected_codes), label + ': expected source diagnostic')
        return 'diagnosed'
    require(not codes, label + ': unexpected diagnostics ' + str(codes))
    validate_visible(item, label)
    require(item['fits'], label + ': not in paper')
    width, height = {'A4': (180, 267), 'A5': (118, 180)}[paper]
    require(item['widthPt'] <= width * 72 / 25.4 + 0.06, label + ': width')
    require(item['heightPt'] <= height * 72 / 25.4 + 0.06, label + ': height')
    return 'printed'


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


def check_catalogue(engine, core):
    report = receipt('cases/current-' + engine, core, engine, strict=True)
    require(report['version'] == '0.1.0-rc.13' and report['mode'] == 'proof', 'catalogue: release/proof mode')
    declared = {doc['id']: doc for doc in documents()}
    rows = {doc['id']: doc for doc in report['cases']}
    require(len(rows) == len(report['cases']) and set(rows) == set(declared), 'catalogue: all manuscript IDs')
    require(len({doc['type'] for doc in rows.values()}) == 20, 'catalogue: 20 diagram declarations')
    generated, diagnosed = 0, []
    for id_, doc in rows.items():
        spec = declared[id_]
        require(doc['path'] == spec['path'] and doc['anchors'] == spec['anchors'], id_ + ': source contract')
        require(doc['type'] == spec['type'] and doc['expectedDiagnostics'] == spec['expectedDiagnostics'], id_ + ': declared diagnostics')
        require(doc['sourceSHA256'] == sha(ROOT / spec['path']), id_ + ': stale source')
        require(set(doc['papers']) == PAPERS, id_ + ': A4/A5')
        for paper, item in doc['papers'].items():
            state = validate_page(item, id_ + '-' + paper, paper, spec['expectedDiagnostics'].get(paper, ()))
            if state == 'printed':
                generated += 1
                if engine == 'chromium':
                    file = OUT / 'cases/current-svg' / (id_ + '-' + paper + '.svg')
                    require(item['svgSHA256'] == sha(file), id_ + ': saved SVG')
            else:
                diagnosed.append({'id': id_, 'paper': paper, 'codes': spec['expectedDiagnostics'][paper]})
    return report, {'documents': len(rows), 'declarations': 20, 'paperProofs': len(rows) * 2,
                    'generated': generated, 'expectedSourceDiagnostics': diagnosed}


def check_flow(engine, core):
    branch = read('flow/branch-shapes-' + engine)
    require(branch['bundles'] == {'rc12': RC12_CORE_SHA256, 'rc13': core}, 'branch: build hashes')
    require(branch['browser'] == PIN[engine] and not branch['externalRequests'], 'branch: offline browser')
    require(len(branch['cases']) == branch['summary']['cases'] == branch['summary']['fitsAfter'] == 112, 'branch: 112 outputs')
    require(branch['summary']['bendsAfter'] <= branch['summary']['bendsBefore'], 'branch: bend total')
    for key, pair in branch['cases'].items():
        a, b = pair['rc12'], pair['rc13']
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
        require(b['native']['considered'] <= (3 if key.startswith('er-') else 2), key + ': member candidate budget')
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
    require(captions['beforeSHA256'] == sha(OUT / 'c4/before-final/zugumi.js'), 'C4 captions: archived comparison build')
    for key, pair in captions['cases'].items():
        a, b = pair['before'], pair['after']
        require(b['fits'] and b['source'] and not b['diagnostics'], key + ': caption paper')
        require(a['text'] == b['text'] and a['markers'] == b['markers'], key + ': caption content')
        require([c['text'] for c in a['captions']] == [c['text'] for c in b['captions']], key + ': relation-caption association')
        require(b['captions'] and all(c['contacts'] == 0 for c in b['captions']), key + ': caption touches node')
        limit = 24 if key.startswith('c4-search-containers-') else max(24, max(c['distance'] for c in a['captions']))
        require(all(c['distance'] <= limit + 0.1 for c in b['captions']), key + ': detached caption')
        require(b['native']['smallestTextPt'] >= 8 - 0.001, key + ': caption font')
    routes = receipt('c4/c4-route-' + engine, core, engine)['cases']
    a, b = routes['before'], routes['after']
    require(any(link['hits'] for link in a['links']), 'C4 route: baseline crosses terminal')
    require(b['fits'] and b['native']['smallestTextPt'] >= 8 - 0.001, 'C4 route: paper/font')
    require(len(a['links']) == len(b['links']) == 2 and any(link['detour'] for link in b['links']), 'C4 route: relation count/detour')
    for old, new in zip(a['links'], b['links']):
        require(not new['hits'] and not new['labelHits'], 'C4 route: crosses node or text')
        require(new['marker'], 'C4 route: arrowhead')
        for side in ('from', 'to'):
            require(old[side]['name'] == new[side]['name'], 'C4 route: changed endpoint')
            require(all(abs(old[side][axis] - new[side][axis]) < 0.05 for axis in ('x', 'y')), 'C4 route: changed attachment')
    return {'readabilityOutputs': len(report['cases']), 'c4Outputs': len(c4['cases']),
            'longMemberOutputs': len(members['cases']), 'knownMemberPaperLimits': constrained,
            'c4CaptionOutputs': len(captions['cases']), 'c4CaptionBaselineSHA256': captions['beforeSHA256'],
            'c4RoutedRelations': len(b['links'])}


def check_reader(engine):
    record = read('cases/gallery-' + engine)
    validate_environment(record['browser'], engine)
    require(record['strictEnvironment'], 'gallery: strict environment')
    require(not record['pageErrors'] and not record['externalRequests'], 'gallery: runtime')
    count = len(json.loads((ROOT / 'fixtures/quality-cases/manifest.json').read_text())['cases'])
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
    wanted = {doc['id'] for doc in json.loads((ROOT / 'fixtures/quality-cases/manifest.json').read_text())['cases']}
    sources = {doc['id']: doc for doc in measured['cases'] if doc['id'] in wanted}
    require(set(printed['omitted']) == {id_ for id_, doc in sources.items() if all(not item['ok'] for item in doc['papers'].values())}, 'PDF: omitted source diagnostics')
    for paper, book in printed['books'].items():
        require(book['path'] == 'evidence/rc13/quality-' + paper + '.pdf', 'PDF: path')
        require(sha(ROOT / book['path']) == book['sha256'], 'PDF: bytes')
        expected = {id_ for id_, doc in sources.items() if doc['papers'][paper]['ok']}
        require({page['id'] for page in book['pages']} == expected and len(book['pages']) == len(expected), 'PDF: page source IDs')
        require([p['page'] for p in book['pages']] == list(range(1, len(expected) + 1)), 'PDF: page order')
        for page in book['pages']:
            source = sources[page['id']]
            require(page['anchors'] == source['anchors'], 'PDF: anchor contract')
            require(page['type'] == source['type'], 'PDF: diagram declaration')
            require(abs(page['minTextPt'] - source['papers'][paper]['minPt']) < 0.3 and page['minTextPt'] >= 7.49, 'PDF: real font')
            require(min(page['marginsMm']) > 14.7, 'PDF: margins')
            require(page['svgSHA256'] == sha(OUT / 'figures' / (page['id'] + '-' + paper + '.svg')), 'PDF: source SVG')
    require(printed['physicalPrinterChecked'] is False, 'PDF: no claim of physical printer inspection')
    return printed


def check_runtime(core, supplied=None):
    dist = receipt('runtime', core)
    require(dist['previousArchiveSHA256'] == RC12_ZIP_SHA256, 'runtime: predecessor ZIP')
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
        require(rec['runtime']['version'] == rec['outcome']['version'] == '0.1.0-rc.13', 'runtime: version')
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
    require(release == '0.1.0-rc.13', 'RC13 verifier called for another release')
    if previous is not None:
        require(sha(previous) == RC12_ZIP_SHA256, 'Wrong RC12 ZIP')
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks = {'previousArchiveSHA256': RC12_ZIP_SHA256}
    measured = None
    for engine in ENGINES:
        report, catalogue = check_catalogue(engine, core)
        if engine == 'chromium':
            measured = report
        current = read('generated/current-' + engine)
        baseline = read('cases/generated-baseline-chromium' if engine == 'chromium' else 'generated/baseline-webkit')
        require(baseline['coreSHA256'] == RC12_CORE_SHA256, 'generated: RC12 reference')
        require(current['browser']['engine'] == engine, 'generated: browser identity')
        checks[engine] = {'catalogue': catalogue, 'generatedNative': validate_generated(current, baseline, core),
                          'flow': check_flow(engine, core), 'native': check_native(engine, core), 'reader': check_reader(engine)}
    performance = read('native/performance-chromium')
    require(performance['bundleSHA256'] == {'before': RC12_CORE_SHA256, 'after': core}, 'performance: builds')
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
              'fixtures/quality-cases', 'fixtures/regressions', 'evidence/rc10/systems', 'distribution')
    result = {'release': release, 'unit': unit_results(), 'pythonTests': python_checks(), 'guideLinksChecked': local_links(),
              'browserChecks': checks, 'runtimeSHA256': dist['runtimeSHA256'], 'bundleSHA256': bundles,
              'comparisonSHA256': comparison_hashes(),
              'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder + '/' + name: value for folder in review for name, value in file_manifest(ROOT / folder).items()},
              'engineeringBooks': {paper: book['sha256'] for paper, book in printed['books'].items()},
              'historicalEvidence': 'RC1–RC12 records and RC13 baseline/candidate snapshots are historical; current-* and the named final checks are the RC13 gates.',
              'physicalPrinterChecked': False}
    write_json(target, result)
    print(release, result['unit'], result['pythonTests'], result['guideLinksChecked'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--runtime', type=Path)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
