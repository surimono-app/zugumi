"""Bind RC16 routing, physical proofs and delivery evidence to one frozen build.

RC15 native-diagram deep checks remain historical evidence. Their implementation
is checked byte-for-byte here; the complete current catalogue and a separate
native smoke set are rerendered with the RC16 public API in both browsers.
"""
import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import hypot, isfinite
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory

import verify_rc15 as prior
from browser_env import ROOT, PIN, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks

OUT = ROOT / 'evidence/rc16'
RELEASE = '0.1.0-rc.16'
RC15_CORE_SHA256 = 'e8065f7467535d5bdfe4d56e74bd7ee08552e31d0890839b0ea64d89eef94f81'
RC15_ZIP_SHA256 = 'a315d07ef3c66b16ee33cfd9a20cd6bc53d80bc81036cee5ebae69d6f6bcefae'
RC15_VERIFICATION_SHA256 = '18b027428e4aa54867597b5b974cdb304b9264dedef4948cb2c2be5a71710e19'
REJECTED_LOCAL_CORE = 'd98dceb3e7030ff7b5986c39e8ffea17f4fb46287c7118d3f5e018b77d6611a4'
REJECTED_LOCAL_RECEIPT = '32da635b00063cc8a35cb428b78d3f94e28497b1792356101a78392bfe7c9723'
ENGINES = ('chromium', 'webkit')
PAPERS = {'A4', 'A5'}
require, sha = prior.require, prior.sha
validate_environment = prior.validate_environment


def read(name):
    return json.loads((OUT / (name + '.json')).read_text())


def receipt(name, core, engine=None, baseline=False, strict=False):
    record = read(name)
    require(record['coreSHA256'] == core, name + ': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'), name + ': runtime/network')
    if baseline:
        require(record.get('beforeSHA256', record.get('previousSHA256')) == RC15_CORE_SHA256, name + ': RC15 reference')
    env = record.get('environment', record.get('browser'))
    if engine and isinstance(env, dict):
        validate_environment(env, engine)
    elif engine:
        require(env == PIN[engine], name + ': browser version')
    if strict:
        require(record['strictEnvironment'], name + ': strict environment')
    return record


def validate_inventory(observed, expected, label):
    rows = list(observed)
    require(len(rows) == len(set(rows)) and set(rows) == set(expected), label + ': exact inventory')


def validate_flow_pair(before, after, label, no_more_bends=False):
    require(after.get('ok', True) and after.get('sourcePreserved', True), label + ': flow output/source')
    require(not before['fits'] or after['fits'], label + ': new paper limit')
    require(not after['diagnostics'] if after['fits'] else {d['code'] for d in after['diagnostics']} == {'paper.overflow'}, label + ': paper diagnostic')
    for field in ('signature', 'nodes', 'edges', 'groups', 'shapes'):
        require(after[field] == before[field], label + ': flow meaning/' + field)
    for field in ('crossings', 'contacts'):
        require(after[field] <= before[field], label + ': route regression/' + field)
    if no_more_bends:
        require(after['bends'] <= before['bends'], label + ': ordinary route bends')
    normal_type = before.get('bodyPt',0)>9.01 and after.get('bodyPt',0)>=8.99 and after['smallestTextPt']>=7.499
    require(after['smallestTextPt'] >= max(7.5, before['smallestTextPt'])-.001 or normal_type, label + ': flow font')


def validate_performance_pair(before, after, label, samples):
    require(before['ok'] and before['sourcePreserved'] and after['ok'] and after['sourcePreserved'] and after['signature'] == before['signature'], label + ': performance source/meaning')
    require(before['stableSamples'] and after['stableSamples'], label + ': performance sample stability')
    for row in (before,after):
        require(row['verifiedSvgSamples'] == samples+1 and row['svgInventory'] == {key:row[key] for key in ('nodes','edges','groups')}, label+': performance SVG integrity')
        require(row['negativeControls'] == {'missingNode':True,'missingEdge':True}, label+': performance missing-SVG controls')
    require(not before['fits'] or after['fits'], label + ': performance paper regression')
    require(after['smallestTextPt'] >= 7.5-.001, label + ': performance font floor')
    require(not ({d['code'] for d in after['diagnostics']}-{'paper.overflow'}), label + ': performance diagnostic')
    for item in (before, after):
        elapsed = item['elapsedMs']
        require(len(elapsed) == samples and all(isinstance(t,(int,float)) and 0 <= t < float('inf') for t in elapsed), label + ': timing samples')
        require(abs(median(elapsed)-item['medianMs']) < .001 and abs(max(elapsed)-item['maxMs']) < .001, label + ': timing samples/summary')
    require(after['medianMs'] < max(1000, before['medianMs']*2.5) and after['maxMs'] < max(5000, before['maxMs']*2.5), label + ': rendering time bound')


def validate_route_preferences(layout, spec, label, enforce=True):
    """Recompute visible route properties from geometry, not producer totals."""
    focused = {tuple(pair) for pair in spec['routing']['straightEdges']}
    all_returns = {(row['start'],row['end']): row['direction'] for row in spec['routing']['returnExits']}
    fallbacks = {(row['start'],row['end']):row for row in spec['routing'].get('safeFallbackEdges',[])}
    require(set(fallbacks) <= set(all_returns), label+': undeclared fallback relationship')
    wanted = {pair:direction for pair,direction in all_returns.items() if pair not in fallbacks}
    sides = {'TB':'bottom','BT':'top','LR':'right','RL':'left'}
    found, actual_returns = set(), {}
    bends = jogs = 0
    main_axis = 'y' if spec['direction'] in ('TB','BT') else 'x'
    for edge in layout['edges']:
        points = edge['points']; pair = (edge['start'],edge['end'])
        require(len(points) >= 2, label+': missing route')
        vectors = []
        for a,b in zip(points,points[1:]):
            dx,dy = b['x']-a['x'],b['y']-a['y']
            require(all(isfinite(v) for p in (a,b) for v in p.values()) and hypot(dx,dy) >= .001,
                    label+': non-finite or empty segment')
            require(abs(dx) <= .003 or abs(dy) <= .003, label+': diagonal route')
            axis = 'x' if abs(dx) > .003 else 'y'
            side = ('right' if dx > 0 else 'left') if axis == 'x' else ('bottom' if dy > 0 else 'top')
            vectors.append((axis,side,hypot(dx,dy)))
        bends += sum(a[1] != b[1] for a,b in zip(vectors,vectors[1:]))
        for left,middle,right in zip(vectors,vectors[1:],vectors[2:]):
            if left[0] == right[0] == main_axis and middle[0] != main_axis and middle[2] <= max(layout['markerSize']*3,12.01):
                jogs += 1
        if pair in focused and len({v[1] for v in vectors}) == 1:
            found.add(pair)
        if pair in wanted:
            require(pair not in actual_returns, label+': ambiguous return relationship')
            actual_returns[pair] = vectors[0][1]
        if pair in fallbacks and enforce:
            declaration = fallbacks[pair]
            node = next(n for n in layout['nodes'] if n['id'] == edge['start'])
            half = node['paint']['strokeWidth']/2
            margins = {'left':node['x']-half, 'right':layout['width']-node['x']-node['width']-half,
                       'top':node['y']-half, 'bottom':layout['height']-node['y']-node['height']-half}
            require(declaration['requireUnchanged'] and vectors[0][1] == declaration['preserveExitSide'], label+': safe fallback exit')
            require(margins[sides[all_returns[pair]]] < vectors[0][2], label+': fallback margin constraint no longer applies')
    if enforce:
        require(found == focused, label+': required straight edge has avoidable bends or is missing')
        require(actual_returns == {pair:sides[direction] for pair,direction in wanted.items()}, label+': wrong return exit')
    return {'bends':bends,'microJogs':jogs,'focusedStraightCount':len(found),'requiredStraightCount':len(focused),
            'returnExitCount':sum(actual_returns.get(pair) == sides[direction] for pair,direction in wanted.items()),
            'requiredReturnExitCount':len(wanted),'safeFallbackCount':len(fallbacks)}


def validate_type_pair(before, after, label):
    require(set(before) == set(after), label+': text role inventory')
    nominal = {'node':9, 'group':9, 'edge':7.5}
    for role,pt in after.items():
        require(isfinite(pt) and pt >= 7.49, label+': physical type floor')
        require(pt >= min(nominal.get(role,before[role]),before[role])-.01, label+': normal-size type shrank')
    smaller = min(after.values())+.01 < min(before.values())
    normal = before.get('node',0)>9.01 and after.get('node',0)>=8.99 and after.get('edge',7.5)>=7.49
    require(not smaller or normal, label+': type shrink is not a normal-size selection')
    return 'normal-size-selection' if smaller else 'unchanged-or-larger'


def archived_verification():
    path = ROOT/'evidence/rc15/verification.json'
    require(sha(path) == RC15_VERIFICATION_SHA256, 'baseline: archived RC15 verification bytes')
    record = json.loads(path.read_text())
    require(record['bundleSHA256']['dist/zugumi.js'] == RC15_CORE_SHA256, 'baseline: verified RC15 core')
    return record


def check_native_unchanged():
    previous = archived_verification()['reviewFilesSHA256']
    selected = {name:value for name,value in previous.items() if name.startswith('src/') and not name.startswith('src/layout/') and name != 'src/index.ts'}
    current = {'src/'+name:value for name,value in file_manifest(ROOT/'src').items() if not name.startswith('layout/') and name != 'index.ts'}
    require(current == selected, 'native: implementation changed outside the reviewed flow layout scope')
    index = (ROOT/'src/index.ts').read_text().replace(RELEASE, '0.1.0-rc.15')
    require(sha256(index.encode()).hexdigest() == previous['src/index.ts'], 'native: public entry changed beyond its release version')
    return {'sourceFilesByteIdentical': len(selected), 'entryVersionOnly': True,
            'historicalVerificationSHA256': RC15_VERIFICATION_SHA256,
            'scope': 'RC15 deep native checks are historical; current catalogue and native smoke are rerendered.'}


def check_catalogue(engine, core):
    report = receipt('cases/current-'+engine, core, engine, strict=True)
    require(report['version'] == RELEASE and report['mode'] == 'proof', 'catalogue: release/proof mode')
    declared = {row['id']:row for row in documents()}
    validate_inventory([row['id'] for row in report['cases']], declared, 'catalogue')
    current = {row['id']:row for row in report['cases']}
    old_path = ROOT/f'evidence/rc15/cases/current-{engine}.json'
    require(sha(old_path) == archived_verification()['evidenceSHA256'][f'cases/current-{engine}.json'], 'catalogue: RC15 receipt bytes')
    old_record = json.loads(old_path.read_text())
    require(old_record['coreSHA256'] == RC15_CORE_SHA256, 'catalogue: RC15 core')
    old = {row['id']:row for row in old_record['cases']}
    require(set(old) <= set(current), 'catalogue: existing manuscript removed')
    counts = {'warningFree':0, 'authorWarnings':0, 'paperLimits':0, 'inputDiagnostics':0}
    limits, warnings, diagnostics, improved = [], [], [], []
    for id_, row in current.items():
        spec = declared[id_]
        for key in ('path','anchors','type','expectedDiagnostics','allowPaperOverflow','expectedWarnings'):
            require(row[key] == spec[key], id_+': declared '+key)
        require(row['sourceSHA256'] == sha(ROOT/spec['path']), id_+': current source')
        if id_ in old:
            require(row['sourceSHA256'] == old[id_]['sourceSHA256'], id_+': original manuscript changed')
        require(set(row['papers']) == PAPERS, id_+': both papers')
        source = (ROOT/spec['path']).read_text()
        budget = prior.candidate_budget(row['type'], source)
        for paper, item in row['papers'].items():
            key = id_+'-'+paper
            if spec['expectedWarnings'].get(paper):
                require(id_ in old and row['type'].startswith('C4') and 'UpdateRelStyle(' in source, key+': authored warning')
                state = prior.prior.validate_author_warning(item, old[id_]['papers'][paper], key, paper, budget)
            else:
                state = prior.validate_page(item, key, paper, spec['expectedDiagnostics'].get(paper,()), paper in spec['allowPaperOverflow'], budget)
            if state in ('printed','author-warning'):
                counts['authorWarnings' if state == 'author-warning' else 'warningFree'] += 1
                if engine == 'chromium':
                    require(item['svgSHA256'] == sha(OUT/'cases/current-svg'/f'{key}.svg'), key+': saved SVG')
                if id_ in old and not old[id_]['papers'][paper]['ok']:
                    improved.append(key)
                if state == 'author-warning': warnings.append(key)
            elif state == 'paper-limit':
                if id_ in old: require(not old[id_]['papers'][paper]['ok'], key+': new paper limit')
                counts['paperLimits'] += 1; limits.append(key)
            else:
                counts['inputDiagnostics'] += 1; diagnostics.append(key)
    return report, {'documents':len(current),'declarations':len({r['type'] for r in current.values()}),
                    'paperProofs':len(current)*2,'outcomes':counts,'knownPaperLimits':limits,
                    'expectedAuthorWarnings':warnings,'expectedSourceDiagnostics':diagnostics,'improved':improved}


def check_branch_shapes(engine, core):
    record = read('flow/branch-shapes-'+engine)
    require(record['bundles'] == {'rc15':RC15_CORE_SHA256,'rc16':core}, 'branch: frozen renderers')
    validate_environment(record['environment'], engine)
    require(record['browser'] == PIN[engine] and not record['externalRequests'], 'branch: browser/network')
    from proof_branch_shapes import SHAPES, manuscript
    require(sha(ROOT/'scripts/proof_branch_shapes.py') == archived_verification()['reviewFilesSHA256']['scripts/proof_branch_shapes.py'], 'branch: unchanged inspection corpus')
    wanted = {f'{shape}-{direction}-{depth}-{paper}' for shape in SHAPES for direction in ('TB','BT','LR','RL') for depth in (0,2) for paper in PAPERS}
    validate_inventory(record['cases'], wanted, 'branch shapes')
    for key, pair in record['cases'].items():
        shape,direction,depth,_ = key.split('-')
        source_hash = sha256(manuscript(shape,direction,int(depth)).encode()).hexdigest()
        require(all(row['sourceSHA256'] == source_hash and row['ok'] and row['sourcePreserved'] for row in pair.values()), key+': exact branch manuscript')
        validate_flow_pair(pair['rc15'], pair['rc16'], key, no_more_bends=True)
        validate_ordinary_edges(pair['rc15'],pair['rc16'],key)
    return {'outputs':len(wanted),'bendsBefore':sum(p['rc15']['bends'] for p in record['cases'].values()),
            'bendsAfter':sum(p['rc16']['bends'] for p in record['cases'].values()),
            'normalTypeSelections':[key for key,pair in record['cases'].items() if pair['rc16']['smallestTextPt'] < pair['rc15']['smallestTextPt']-.001]}


def check_native_smoke(engine, core):
    results = {}
    historical = archived_verification()
    for name, count in [('git-release-tags',12),('class-compartments',8),('small-native-paper',8)]:
        inspector = 'tests/inspect_'+('git_tags' if name == 'git-release-tags' else name.replace('-','_'))+'.py'
        require(sha(ROOT/inspector) == historical['reviewFilesSHA256'][inspector], name+': unchanged inspection corpus')
        reference = 'flow/'+name+'-'+engine+'.json'
        require(sha(ROOT/'evidence/rc15'/reference) == historical['evidenceSHA256'][reference], name+': RC15 source inventory reference')
        expected = json.loads((ROOT/'evidence/rc15'/reference).read_text())['cases']
        report = receipt('flow/'+name+'-'+engine, core, engine, baseline=True)
        require(len(report['cases']) == count, name+': case count')
        validate_inventory(report['cases'],expected,name)
        for key, pair in report['cases'].items():
            before, after = pair['before'],pair['after']
            require(after['fits'] and after['text'] == before['text'], key+': text/paper')
            if name == 'git-release-tags':
                require(not after['diagnostics'] and after['overlaps'] == 0 and after['graph'] == before['graph'], key+': Git meaning')
                if key.startswith('vertical-tags-'): require(after['polygons'] == before['polygons'], key+': rotated tags')
            elif name == 'class-compartments':
                require(after['sourcePreserved'] and not after['infringements'] and after['links'] == before['links'], key+': class compartments')
            else:
                require(after['originalSource'] and not after['diagnostics'], key+': native source/diagnostics')
                require(all(after[f] == before[f] for f in ('markers','connections','relations')), key+': native symbols')
                require(after['native']['overlappingLabels'] == 0 and after['isolatedTaskGlyphs'] == 0, key+': native labels')
                require(after['native']['smallestTextPt'] >= before['native']['smallestTextPt']-.001, key+': native font')
        results[name] = count
    return results


def check_fold_mode(engine, core, typography):
    from check_folded_papers import specimens
    require(sha(ROOT/'scripts/check_folded_papers.py') == archived_verification()['reviewFilesSHA256']['scripts/check_folded_papers.py'], 'fold: unchanged semantic/SVG geometry inspector')
    source = specimens()
    stem = 'flow/folds-' + ('auto-' if typography == 'auto' else '')
    records = [receipt(stem+'before-'+engine, RC15_CORE_SHA256, engine), receipt(stem+engine, core, engine)]
    expected = {key+'-'+paper for key in source for paper in PAPERS}
    lookup = []
    settings = {'off','linear','branches','linear-elongated','branches-elongated'}
    for record in records:
        require(record['paperFit'] == typography and record['strictEnvironment'], 'fold: declared typography and strict environment')
        require(record['documents'] == len(source) and record['combinations'] == len(expected)*len(settings), 'fold: complete scope')
        validate_inventory([row['case']+'-'+row['paper'] for row in record['records']], expected, 'fold outputs')
        rows = {row['case']+'-'+row['paper']:row for row in record['records']}
        for key,row in rows.items():
            require(row['sourceSHA256'] == sha256(source[row['case']][1].encode()).hexdigest(), key+': fold source')
            require(set(row['results']) == settings, key+': fold settings')
        lookup.append(rows)
    before,after = lookup
    require(records[0]['version'] == '0.1.0-rc.15' and records[1]['version'] == RELEASE, 'fold: measured release versions')
    for key, row in after.items():
        for mode,item in row['results'].items():
            old = before[key]['results'][mode]
            for field in ('semanticSignature','nodes','edges','arrows'):
                require(item[field] == old[field], key+': fold meaning/'+field)
            require(not old['fits'] or item['fits'], key+': new folded paper limit')
            require(item['minTextPt'] >= 7.49, key+': fold font floor')
            if typography == 'fixed':
                require(item['minTextPt'] >= old['minTextPt']-.001, key+': fixed fold font')
            else:
                require(item['sourcePreserved'] and item['bodyPt'] >= min(9,old['bodyPt'])-.01, key+': auto fold source/body font')
            require(not item['diagnostics'] if item['fits'] else {d['code'] for d in item['diagnostics']} == {'paper.overflow'}, key+': fold diagnostics')
            require(item['crossings'] <= old['crossings'], key+': folded crossing regression')
    return {'sources':len(source),'paperModes':len(expected)*len(settings),'folded':records[1]['folded']}


def check_folds(engine, core):
    return {typography:check_fold_mode(engine,core,typography) for typography in ('fixed','auto')}


def gallery_manuscripts():
    from make_routing_reader import manuscripts
    return manuscripts()


def check_reader(engine):
    from make_development_reader import portable
    from make_routing_reader import REPORTED
    report = read('gallery-'+engine)
    validate_environment(report['browser'],engine)
    require(report['strictEnvironment'] and not report['pageErrors'] and not report['externalRequests'], 'reader: strict offline')
    require(report['pageSHA256'] == sha(OUT/'index.html') and report['fontSHA256'] == sha(ROOT/'evidence/rc10/systems/editor-font.js'), 'reader: current page/fonts')
    require(report['measurementsSHA256'] == sha(OUT/'cases/current-chromium.json'), 'reader: current measurements')
    require(report['cases'] == len(gallery_manuscripts()) and report['search'], 'reader: catalogue/search')
    validate_inventory([(r['width'],r['fontPx'],r['paper']) for r in report['layout']],
                       {(w,f,p) for w,f in ((1440,16),(390,16),(320,32)) for p in PAPERS}, 'reader viewport/size')
    require(all(r['horizontalOverflow'] <= 1 and not r['missingGlyphs'] for r in report['layout']), 'reader: overflow/glyphs')
    require(report['directionFilter'] == ['TB','BT','LR','RL'], 'reader: all reading directions')
    wanted = {(id_,paper,width) for id_ in REPORTED for paper in PAPERS for width in (1440,390,320)}
    validate_inventory([(r['id'],r['paper'],r['width']) for r in report['baselineComparisons']], wanted, 'reader baseline views')
    match = re.search(r'<script(?=[^>]*\bid=["\']records["\'])[^>]*>(.*?)</script>', (OUT/'index.html').read_text(), re.S)
    require(match is not None, 'reader: source payload')
    payload = json.loads(match.group(1))
    manuscripts = gallery_manuscripts()
    require(list(payload) == [r['id'] for r in manuscripts], 'reader: exact source order')
    old_path = ROOT/'evidence/rc15/cases/current-chromium.json'
    require(sha(old_path) == archived_verification()['evidenceSHA256']['cases/current-chromium.json'], 'reader: RC15 measurements')
    old = {r['id']:r for r in json.loads(old_path.read_text())['cases']}
    require({id_ for id_,row in payload.items() if row['baselineFigures']} == set(REPORTED), 'reader: baseline source inventory')
    for spec in manuscripts:
        row = payload[spec['id']]
        require(row['type'] == 'flowchart' and row['direction'] == spec['direction'] and set(row['papers']) == PAPERS, 'reader: source declaration')
        if spec['id'] not in REPORTED: continue
        require(set(row['baselineFigures']) == PAPERS, 'reader: baseline papers')
        for paper,before in row['baselineFigures'].items():
            source = old[spec['id']]; printed = source['papers'][paper]
            raw = ROOT/'evidence/rc15/cases/current-svg'/printed['svgFile']
            require(before['sourceSHA256'] == source['sourceSHA256'] == sha(spec['sourcePath']), 'reader: identical before source')
            require(before['coreSHA256'] == RC15_CORE_SHA256, 'reader: exact before renderer')
            require(before['rawSHA256'] == printed['svgSHA256'] == sha(raw), 'reader: exact before SVG')
            require(before['image'] == 'figures/before-'+printed['svgFile'], 'reader: before figure path')
            require(before['svgSHA256'] == sha(OUT/before['image']) == sha256(portable(raw.read_text()).encode()).hexdigest(), 'reader: reproducible before figure')
    for row in report['baselineComparisons']:
        require(row['image'] == payload[row['id']]['baselineFigures'][row['paper']]['image'], 'reader: tested before figure')
        current_area,before_area = row['displayAreas']['current'],row['displayAreas']['before']
        require(len(current_area) == len(before_area) == 2 and all(a>0 and b>0 and abs(a-b)<.1 for a,b in zip(current_area,before_area)), 'reader: equal before/after display areas')
    return {'manuscripts':report['cases'],'responsiveViews':len(report['layout']), 'baselineViews':len(wanted)}


def check_printed(core, measured):
    from make_development_reader import portable
    report = receipt('printed',core,'chromium')
    require(report['measurementsSHA256'] == sha(OUT/'cases/current-chromium.json'), 'PDF: exact current measurement record')
    wanted = [row['id'] for row in gallery_manuscripts()]
    sources = {row['id']:row for row in measured['cases'] if row['id'] in wanted}
    require(set(report['books']) == PAPERS, 'PDF: both sizes')
    for paper,book in report['books'].items():
        require(book['path'] == f'evidence/rc16/paper-{paper}.pdf' and sha(ROOT/book['path']) == book['sha256'], 'PDF: current file')
        require([r['id'] for r in book['pages']] == wanted and [r['page'] for r in book['pages']] == list(range(1,len(wanted)+1)), 'PDF: page inventory/order')
        for page in book['pages']:
            source = sources[page['id']]; item = source['papers'][paper]
            require(page['sourceSHA256'] == source['sourceSHA256'] and page['type'] == source['type'], 'PDF: source/declaration')
            if item['ok'] and not item['diagnostics']:
                require(page['outcome'] == 'drawn' and page['anchors'] == source['anchors'], 'PDF: drawing/anchors')
                require(abs(page['minTextPt']-item['minPt']) < .3 and page['minTextPt'] >= 7.49 and min(page['marginsMm']) > 14.7, 'PDF: actual flow font and margins')
                raw = OUT/'cases/current-svg'/f'{page["id"]}-{paper}.svg'
                require(sha(raw) == item['svgSHA256'], 'PDF: measured raw SVG')
                require(page['measuredSvgSHA256'] == item['svgSHA256'], 'PDF: exact measured drawing')
                require(page['svgSHA256'] == sha(OUT/'figures'/raw.name), 'PDF: printed SVG')
                require(page['svgSHA256'] == sha256(portable(raw.read_text()).encode()).hexdigest(), 'PDF: reproducible font embedding')
            else:
                require(page['outcome'] == 'diagnosed' and page['minTextPt'] >= 9.5, 'PDF: readable diagnosis')
                require(page['codes'] == [d['code'] for d in item['diagnostics']] and page['messages'] == [d['message'] for d in item['diagnostics']], 'PDF: exact diagnosis')
    require(report['physicalPrinterChecked'] is False, 'PDF: physical print is unmeasured')
    return report


def check_runtime(core, supplied):
    record = receipt('runtime',core)
    require(record['previousArchiveSHA256'] == RC15_ZIP_SHA256, 'runtime: RC15 reference')
    with TemporaryDirectory() as tmp:
        target = Path(tmp)/'runtime.zip'
        create_runtime(target,host_mermaid=ROOT/'comparison/vendor/mermaid-12.2.0.min.js')
        require(sha(target) == record['runtimeSHA256'], 'runtime: reproducible archive')
        if supplied is not None: require(sha(supplied) == record['runtimeSHA256'], 'runtime: supplied archive')
    for engine in ENGINES:
        row = read('runtime-'+engine)
        require(row['engine'] == engine and row['version'] == PIN[engine] and not row['externalRequests'], 'runtime: offline fixed browser')
        require(row['archiveSHA256'] == record['runtimeSHA256'], 'runtime: tested archive')
        require(row['runtime']['version'] == row['outcome']['version'] == RELEASE and row['runtime']['scripts']['dist/zugumi.js'] == core, 'runtime: core/release')
        require(row['outcome']['bridge'] and [r['engine'] for r in row['outcome']['rows']] == ['print','mermaid','beautiful'], 'runtime: host bridge/engines')
        require(all(r['sourcePreserved'] and r['terminalLabel'] for r in row['outcome']['rows']), 'runtime: source/labels')
        require(len(row['cyclicProof']) == 4 and all(r['fits'] and r['edges'] == 5 for r in row['cyclicProof']), 'runtime: cyclic meaning')
        host = row['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: physical host graph')
        require(abs(host['usableMm']-220) < .025 and abs(host['drawnMm']-220) < .025, 'runtime: physical height')
    return record


def check_performance(engine, core):
    from benchmark_routing_readability import sources
    report = receipt('flow/performance-'+engine,core,engine,baseline=True,strict=True)
    wanted = sources()
    validate_inventory(report['cases'],wanted,'performance sources')
    require(report['sourceSHA256'] == {key:sha256(value.encode()).hexdigest() for key,value in wanted.items()}, 'performance: source bytes')
    require(report['warmups'] == 1 and report['samples'] == 7 and report['paper'] == 'A5' and report['mode'] == 'view' and report['paperFit'] == 'auto' and report['marginMm'] == 15 and report['plannedScale'] == 1 and report['clock'] == 'browser performance.now()', 'performance: measurement protocol')
    for key,pair in report['cases'].items(): validate_performance_pair(pair['before'],pair['after'],key,report['samples'])
    return {'sources':len(wanted),'samplesPerSource':report['samples'],
            'medianRangeMs':[min(p['after']['medianMs'] for p in report['cases'].values()),max(p['after']['medianMs'] for p in report['cases'].values())],
            'maximumMs':max(p['after']['maxMs'] for p in report['cases'].values())}


def validate_stress_pair(before, after, count, mode, label):
    for row in (before,after):
        require(row['sourceEdges'] == count and row['mode'] == mode and row['sourcePreserved'], label+': stress source/options')
        codes = {d['code'] for d in row['diagnostics']}
        if count > 500:
            require(not row['ok'] and not row['svgPresent'] and codes == {'source-edge-limit'}, label+': unchanged source edge limit')
            require(row['layoutEdges'] == row['svgEdges'] == 0 and all('500本' in d['message'] and d['engine'] == 'print' for d in row['diagnostics']), label+': exact limit diagnosis')
        elif mode == 'proof':
            require(not row['ok'] and not row['svgPresent'] and codes == {'paper.overflow'}, label+': stress proof refuses overflow')
        else:
            require(row['ok'] and row['svgPresent'] and row['layoutEdges'] == row['svgEdges'] == count and codes == {'paper.overflow'}, label+': stress view preserves all edges')
        require(all(isinstance(row[key],(float,int)) and isfinite(row[key]) and row[key]>=0 for key in ('elapsedMs','maxTimerGapMs')), label+': stress clocks')
    for key in ('elapsedMs','maxTimerGapMs'):
        require(after[key] < max(1500,before[key]*2.5), label+': stress timing bound/'+key)


def check_stress(engine, core):
    from benchmark_routing_readability import stress_sources
    report = receipt('flow/stress-'+engine,core,engine,baseline=True,strict=True)
    require(report['versions'] == {'before':'0.1.0-rc.15','after':RELEASE}, 'stress: measured runtime versions')
    require(report['paper'] == 'A5' and report['samples'] == 1 and report['timerIntervalMs'] == 16 and report['edgeLimit'] == 500 and report['fallbacks'] == ['mermaid'] and report['clock'] == 'browser performance.now()', 'stress: unchanged protocol/edge limit')
    corpus = stress_sources()
    validate_inventory(report['cases'],corpus,'stress conditions')
    require(report['sourceSHA256'] == {key:sha256(row['source'].encode()).hexdigest() for key,row in corpus.items()}, 'stress: authored source bytes')
    for key,pair in report['cases'].items():
        spec = corpus[key]
        validate_stress_pair(pair['before'],pair['after'],spec['sourceEdges'],spec['mode'],key)
    return {'conditions':len(corpus), 'samplesPerCondition':1, 'sourceEdgeLimit':500,
            'maximumElapsedMs':max(pair['after']['elapsedMs'] for pair in report['cases'].values()),
            'maximumTimerGapMs':max(pair['after']['maxTimerGapMs'] for pair in report['cases'].values()),
            'atLimit':report['cases']['500-view']}


def audit_receipt_cores(core):
    old = {f'flow/folds-{kind}before-{engine}.json' for engine in ENGINES for kind in ('','auto-')}
    for file in OUT.rglob('*.json'):
        if file.name == 'verification.json': continue
        row = json.loads(file.read_text())
        if not isinstance(row,dict) or 'coreSHA256' not in row: continue
        if file.relative_to(OUT).as_posix() == 'local-directions/rejected-d98/local-directions.json':
            require(sha(file) == REJECTED_LOCAL_RECEIPT and row['coreSHA256'] == REJECTED_LOCAL_CORE and row['beforeSHA256'] == RC15_CORE_SHA256, 'rejected local directions: frozen historical bytes')
            require({r['id'] for r in row['failures']} == {'nested-tb-bt','nested-bt-tb'}, 'rejected local directions: historical failures must remain explicit')
            continue
        expected = RC15_CORE_SHA256 if file.relative_to(OUT).as_posix() in old else core
        require(row['coreSHA256'] == expected, str(file.relative_to(OUT))+': stale evidence core')


def verify(previous=None, runtime=None):
    require(json.loads((ROOT/'package.json').read_text())['version'] == RELEASE, 'RC16 verifier called for another release')
    if previous is not None: require(sha(previous) == RC15_ZIP_SHA256, 'Wrong RC15 source archive')
    bundles = bundle_hashes(); core = bundles['dist/zugumi.js']
    checks = {'previousArchiveSHA256':RC15_ZIP_SHA256,'nativeImplementation':check_native_unchanged()}
    measured = None
    for engine in ENGINES:
        current,catalogue = check_catalogue(engine,core)
        if engine == 'chromium': measured = current
        checks[engine] = {'catalogue':catalogue,'branchShapes':check_branch_shapes(engine,core),
                          'nativeSmoke':check_native_smoke(engine,core),'folds':check_folds(engine,core),
                          'routing':check_routing(engine,core),'localDirections':check_local_directions(engine,core),'reader':check_reader(engine),
                          'performance':check_performance(engine,core),'stress':check_stress(engine,core)}
    require(checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes'], 'catalogue: browser outcomes differ')
    printed = check_printed(core,measured); runtime_record = check_runtime(core,runtime)
    audit_receipt_cores(core)
    target = OUT/'verification.json'
    review = ('src','scripts','tests','engineering','fixtures','evidence/rc10/systems','distribution')
    result = {'release':RELEASE,'unit':unit_results(),'pythonTests':python_checks(),'guideLinksChecked':local_links(),
              'browserChecks':checks,'runtimeSHA256':runtime_record['runtimeSHA256'],'bundleSHA256':bundles,
              'comparisonSHA256':comparison_hashes(),'distributionSHA256':{'dist/'+k:v for k,v in file_manifest(ROOT/'dist').items()},
              'evidenceSHA256':file_manifest(OUT,target),'reviewFilesSHA256':{folder+'/'+k:v for folder in review for k,v in file_manifest(ROOT/folder).items()},
              'engineeringBooks':{paper:book['sha256'] for paper,book in printed['books'].items()},
              'historicalEvidence':'RC1–RC15 checks remain historical. All RC16 current rendering records bind to this exact core. Reference measurements use verified RC15 bytes and identical authored sources. The hash-pinned rejected-d98 record retains two failed cases and is not successful RC16 evidence.',
              'physicalPrinterChecked':False}
    write_json(target,result)
    print(RELEASE,result['unit'],result['pythonTests'],result['guideLinksChecked'])


def validate_routing_row(row, spec, label, current):
    require(row['ok'] and row['sourcePreserved'], label+': routing output/source')
    layout,svg = row['layout'],row['svgAudit']
    require(layout['direction'] == spec['direction'], label+': graph direction')
    nodes = {node['id']:node for node in layout['nodes']}
    validate_inventory([node['id'] for node in layout['nodes']], spec['nodeLabels'], label+' nodes')
    for id_,node in nodes.items():
        require(''.join(node['label']['lines']) == spec['nodeLabels'][id_], label+': node text')
        require(node['shape'] == spec['nodeShapes'][id_] and node.get('parent') == spec['parents'].get(id_), label+': node shape/parent')
    declared_edges = [[edge['start'],edge['end'],edge['arrowStart'],edge['arrowEnd'],''.join(edge.get('label',{}).get('lines',[]))] for edge in layout['edges']]
    require(declared_edges == spec['edges'] and [e['stroke'] for e in layout['edges']] == spec['edgeStrokes'], label+': authored relationships')
    validate_inventory([edge['id'] for edge in layout['edges']], [edge['id'] for edge in svg['edges']], label+' rendered edges')
    validate_inventory([node['id'] for node in svg['nodePaint']], nodes, label+' rendered nodes')
    require(svg['shapeCount'] == len(nodes) and not svg['broken'] and not svg['outside'], label+': complete visible SVG')
    require(svg['minTextPt'] >= 7.49 and abs(min(svg['typeByRole'].values())-svg['minTextPt']) < .01, label+': physical type')
    require(all(re.sub(r'\s+','',anchor) in ''.join(svg['text']) for anchor in spec['anchors']), label+': visible manuscript text')
    paint = {node['id']:node for node in svg['nodePaint']}
    for id_,width in spec['heavy'].items():
        require(abs(nodes[id_]['paint']['strokeWidth']-width)<.001 and abs(paint[id_]['strokeWidth']-width)<.001, label+': authored local outline')
    rendered = {edge['id']:edge for edge in svg['edges']}
    for edge in layout['edges']:
        path = rendered[edge['id']]
        require(path['startMarkerType'] == edge['arrowStart'] and path['endMarkerType'] == edge['arrowEnd'], label+': rendered arrow type')
        require((path['dash'] not in (None,'','none')) == (edge['stroke']=='dotted'), label+': rendered dash')
        numbers = re.findall(r'-?(?:\d*\.\d+|\d+)(?:e[-+]?\d+)?', path['path'], re.I)
        coordinates = [v for point in edge['points'] for v in (point['x'],point['y'])]
        require(len(numbers) == len(coordinates) and all(abs(float(a)-b)<=.0011 for a,b in zip(numbers,coordinates)), label+': rendered route differs from inspected geometry')
    summary = validate_route_preferences(layout,spec,label,enforce=current)
    require(all(row['metrics'][field] == value for field,value in summary.items()), label+': recomputed route metrics')
    if current:
        require(not row['issues'] and not row['findings'], label+': route/paint findings')
        require(not svg['outsideEdges'], label+': route stroke outside SVG bounds')
        require(row['fits'] or row['paper'] in spec.get('allowPaperOverflow',[]), label+': undeclared paper limit')
        require(not spec['routing'].get('requireFold') or layout.get('fold'), label+': authored fold')
        require(abs(row['placement']['additionalScale']-1)<.001, label+': hidden diagram shrink')
    return summary


def check_routing(engine, core):
    from record_fit_examples import signature
    sys.path.insert(0,str(ROOT/'tests'))
    from inspect_routing_readability import conditions, documents as routing_documents

    report = receipt('routing/routing-readability-'+engine,core,engine,baseline=True,strict=True)
    require(not report['baselineOnly'] and not report['failures'], 'routing: complete current comparison')
    declarations = routing_documents()
    expected = {row['key']:row for row in conditions(declarations)}
    validate_inventory(report['cases'],expected,'routing conditions')
    source_hashes = {spec['id']:sha(ROOT/spec['path']) for spec in declarations}
    require(report['sourceSHA256'] == source_hashes, 'routing: exact authored source bytes')
    fallbacks = [spec['id'] for spec in declarations if spec['routing'].get('safeFallbackEdges')]
    require(fallbacks == ['route-heavy-rl'], 'routing: reviewed safety fallback scope')
    sums = {phase:{'bends':0,'microJogs':0,'focusedStraightCount':0,'returnExitCount':0,'safeFallbackCount':0} for phase in ('before','after')}
    normal_types, retained = [], []
    for key,pair in report['cases'].items():
        condition = expected[key]; spec = condition['spec']
        require(all(pair[field] == value for field,value in condition.items()), key+': exact source/options declaration')
        require(pair['sourceSHA256'] == source_hashes[spec['id']], key+': source SHA')
        before,after = pair['before'],pair['after']
        for phase,row in [('before',before),('after',after)]:
            require(row['paper'] == condition['paper'], key+': physical paper')
            metrics = validate_routing_row(row,spec,key+'-'+phase,current=phase=='after')
            for field in sums[phase]: sums[phase][field] += metrics[field]
            if engine == 'chromium' or 'svgFile' in row:
                require(row['svgFile'] == f'{key}-{phase}-{engine}.svg', key+': captured SVG path')
                require(row['svgSHA256'] == sha(OUT/'routing'/row['svgFile']), key+': captured SVG bytes')
        require(signature(before['layout']) == signature(after['layout']), key+': complete meaning before/after')
        require(before['svgAudit']['text'] == after['svgAudit']['text'], key+': displayed text before/after')
        require(sorted(before['svgAudit']['nodePaint'],key=lambda n:n['id']) == sorted(after['svgAudit']['nodePaint'],key=lambda n:n['id']), key+': drawn node shape/paint changed')
        require(before['diagnostics'] == after['diagnostics'], key+': diagnostic regression')
        require(set(after['diagnostics']) == set(condition['requiredDiagnostics']), key+': exact expected diagnostic')
        require(not condition['forbidFold'] or not after['layout'].get('fold'), key+': unavailable manual fold must be explicit')
        require(not before['fits'] or after['fits'], key+': new routing paper limit')
        require(after['crossings'] <= before['crossings'], key+': crossing regression')
        before_edges = {e['id']:e for e in before['svgAudit']['edges']}
        for edge in after['svgAudit']['edges']:
            require(abs(edge['strokeWidth']-before_edges[edge['id']]['strokeWidth'])<.001, key+': edge weight changed')
        old_type,new_type = before['svgAudit']['typeByRole'],after['svgAudit']['typeByRole']
        classification = validate_type_pair(old_type,new_type,key)
        require(pair['typeComparison'] == {'beforePt':old_type,'afterPt':new_type,'classification':classification}, key+': physical type classification')
        if classification == 'normal-size-selection': normal_types.append(key)
        comparisons = []
        for fallback in spec['routing'].get('safeFallbackEdges',[]):
            select = lambda row:next(e for e in row['layout']['edges'] if e['start']==fallback['start'] and e['end']==fallback['end'])
            old,new = select(before),select(after)
            require(old['points'] == new['points'], key+': safe fallback route changed')
            comparisons.append({'start':fallback['start'],'end':fallback['end'],'pointsUnchanged':True,'beforePoints':old['points'],'afterPoints':new['points']})
            retained.append(key)
        require(pair['safeFallbackComparison'] == comparisons, key+': exact fallback comparison')
    controls = report['negativeControls']
    validate_inventory(controls, ('insertedJog','wrongReturnExit','wrongDrawnMarker'), 'routing negative controls')
    require(all(row['detected'] and row['failures'] for row in controls.values()), 'routing: negative controls must fail')
    for paper in PAPERS:
        require(report['cases']['request-path-'+paper]['before']['metrics']['focusedStraightCount'] < 3, 'routing: reported small bends reproduced')
        require(report['cases']['japanese-review-labels-'+paper]['before']['metrics']['returnExitCount'] == 0, 'routing: reported return exit reproduced')
    return {'sources':len(declarations),'conditions':len(expected),'before':sums['before'],'after':sums['after'],
            'normalTypeSelections':normal_types,'retainedSafeRoutes':retained,'negativeControls':list(controls)}


def edge_bends(edge):
    directions = []
    for a,b in zip(edge['points'],edge['points'][1:]):
        dx,dy = b['x']-a['x'],b['y']-a['y']
        if hypot(dx,dy)<.003: continue
        directions.append(('x',dx>0) if abs(dx)>.003 else ('y',dy>0))
    return sum(a != b for a,b in zip(directions,directions[1:]))


def validate_ordinary_edges(before, after, label):
    inventories = []
    for row in (before,after):
        edges = row['edgesGeometry']
        require(len(edges) == row['edges'], label+': ordinary geometry count differs from the rendered graph')
        validate_inventory([e['id'] for e in edges], [e['id'] for e in before['edgesGeometry']], label+' ordinary edge inventory')
        for edge in edges:
            require(len(edge['points'])>=2, label+': empty ordinary edge')
            for a,b in zip(edge['points'],edge['points'][1:]):
                require(all(isfinite(v) for p in (a,b) for v in p.values()) and hypot(b['x']-a['x'],b['y']-a['y'])>=.001, label+': invalid ordinary edge')
                require(abs(b['x']-a['x'])<=.003 or abs(b['y']-a['y'])<=.003, label+': non-orthogonal ordinary edge')
        inventory = {e['id']:(e['start'],e['end'],edge_bends(e)) for e in edges}
        require(sum(e[2] for e in inventory.values()) == row['bends'], label+': recomputed ordinary bend total')
        inventories.append(inventory)
    for id_,(start,end,bends) in inventories[1].items():
        old = inventories[0][id_]
        require((start,end) == old[:2] and bends <= old[2], label+': individual ordinary edge gained bends or changed endpoints')


def check_local_directions(engine, core):
    from record_fit_examples import signature
    path = OUT/'local-directions/run.py'
    module_spec = spec_from_file_location('rc16_local_directions',path)
    producer = module_from_spec(module_spec)
    module_spec.loader.exec_module(producer)
    declarations = {spec['id']:spec for spec in producer.declarations()}
    report = receipt('local-directions/local-directions-'+engine,core,engine,baseline=True,strict=True)
    require(report['options'] == {'paper':'A5','paperFit':'auto','mode':'view'} and not report['failures'], 'local directions: successful automatic-type conditions')
    validate_inventory(report['cases'],declarations,'local direction corpus')
    require(len(declarations) == 16 and report['sourceSHA256'] == {id_:sha(ROOT/spec['path']) for id_,spec in declarations.items()}, 'local directions: complete source bytes')
    totals = {'before':0,'after':0}
    normal_types = []
    for id_,pair in report['cases'].items():
        spec = declarations[id_]
        require(pair['spec'] == spec and not pair['regressions'], id_+': authored local-direction declaration')
        require((ROOT/spec['path']).read_text() == spec['source'] and sha(ROOT/spec['path']) == spec['sourceSHA256'], id_+': generated and saved source')
        before,after = pair['before'],pair['after']
        ordinary = {}
        for phase,row in [('before',before),('after',after)]:
            require(row['paper'] == 'A5', id_+': local paper')
            validate_routing_row(row,spec,id_+'-'+phase,current=phase=='after')
            require(row['groupDirections'] == spec['authoredGroupDirections'] == {g['id']:g['direction'] for g in row['layout']['groups']}, id_+': authored group direction')
            require(all(g.get('parent') == spec['parents'].get(g['id']) for g in row['layout']['groups']), id_+': group hierarchy')
            require(row['independentContacts'] == producer.contacts(row['layout']), id_+': measured route contacts')
            require(row['svgFile'] == f'{id_}-{phase}-{engine}.svg' and sha(OUT/'local-directions'/row['svgFile']) == row['svgSHA256'], id_+': local SVG bytes')
            edges = [e for e in row['layout']['edges'] if [e['start'],e['end']] in spec['ordinaryPairs']]
            validate_inventory([(e['start'],e['end']) for e in edges], [tuple(p) for p in spec['ordinaryPairs']], id_+' ordinary relationships')
            ordinary[phase] = {e['id']:edge_bends(e) for e in edges}
            require({e['id']:e['bends'] for e in row['ordinaryEdges']} == ordinary[phase], id_+': recomputed ordinary bends')
            totals[phase] += sum(ordinary[phase].values())
        require(set(ordinary['before']) == set(ordinary['after']) and all(bends <= ordinary['before'][edge] for edge,bends in ordinary['after'].items()), id_+': ordinary bends increased')
        require(signature(before['layout']) == signature(after['layout']) and before['svgAudit']['text'] == after['svgAudit']['text'], id_+': local graph meaning')
        require(before['svgAudit']['nodePaint'] == after['svgAudit']['nodePaint'], id_+': local drawn shape/paint')
        require(not before['fits'] or after['fits'], id_+': local paper regression')
        require(not after['diagnostics'] and after['crossings'] <= before['crossings'] and len(after['independentContacts']) <= len(before['independentContacts']), id_+': local diagnostic/crossing/contact regression')
        require(after['layout']['printFit']['contacts'] <= before['layout']['printFit']['contacts'], id_+': reported local contacts')
        if validate_type_pair(before['svgAudit']['typeByRole'],after['svgAudit']['typeByRole'],id_) == 'normal-size-selection': normal_types.append(id_)
    return {'sources':len(declarations),'paper':'A5','ordinaryBends':totals,'normalTypeSelections':normal_types,
            'producerSHA256':sha(path),'rejectedHistoricalReceiptSHA256':REJECTED_LOCAL_RECEIPT}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous',type=Path)
    parser.add_argument('--runtime',type=Path)
    args = parser.parse_args()
    verify(args.previous,args.runtime)
