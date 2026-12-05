"""Verify current RC23 evidence, preserved RC22 history and delivered artifacts.

Every current claim is bound to actual rendered SVGs, producer bytes and the
executed release. Historical guard results are preserved without being counted
as current executions. The comparison archive is mandatory.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
from math import ceil, floor
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import unit_results
from verify_rc5 import file_manifest, python_checks
import verify_rc17 as geometry
import verify_rc18 as native
import verify_rc19 as typography
import verify_rc22 as visibility
from verify_rc20 import (digest, read, finite, contained_file, validate_source_history,
                        validate_receipt, validate_catalogue_svg, validate_declared_page,
                        validate_pdf_page, saved_native)
from verify_rc21 import er_cell_issues, saved_er, validate_er_record_pair
from verify_typography_timing import check as validate_timing_receipt
from verify_er_spacing import check as validate_er_spacing

OUT = ROOT / 'evidence/rc23'
RELEASE = '0.1.0-rc.23'
BASE_RELEASE = '0.1.0-rc.22'
BASE_CORE = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
BASE_ARCHIVE = '5182d79726651caa9008527b2f092ac58b91b7babeeda187da614448a42c687d'
BASE_VERIFICATION = '1d727c0c352199b21b4072b2795b1251bc4866f7ad8d77d878824cd59f225ec7'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
require = geometry.require


def check_current_guide_links(root=ROOT):
    """Check every guide link before writing this verifier's single output.

    The current verification is intentionally absent on a first run. Only that
    exact file may be pending; historical evidence and every other link must
    already exist. No placeholder or incomplete success record is written.
    """
    root = root.resolve()
    pending = root / 'evidence/rc23/verification.json'
    checked = 0
    for doc in [root / 'README.md', root / 'THIRD-PARTY-NOTICES.md', root / 'AGENTS.md',
                *(root / '.docs').glob('*.md'), *(root / 'integration').rglob('README.md')]:
        for uri in re.findall(r'!?\[[^\]]*\]\(([^()\s]*)\)', doc.read_text()):
            if uri.startswith(('http:', 'https:', '#', 'mailto:')):
                continue
            target = (doc.parent / unquote(urlsplit(uri).path)).resolve()
            require(target.is_relative_to(root)
                    and (target.exists() or (target == pending and pending.parent.is_dir())),
                    f'Missing local link {doc.name}: {uri}')
            checked += 1
    return checked


def svg_signature(node):
    return (node.tag, tuple(sorted(node.attrib.items())), node.text or '',
            tuple((svg_signature(child), child.tail or '') for child in node))


def validate_catalogue_history(current, previous, label):
    """Bind diagnostic declarations to immutable sources and actual recovery."""
    validate_source_history(current, previous, label)
    now = {row['id']: row for row in current}
    recovered = []
    for old in previous:
        name = old['id']; row = now[name]
        for field in ('path', 'type', 'anchors', 'expectedDiagnostics', 'allowPaperOverflow'):
            require(row[field] == old[field], name + ': historical metadata changed: ' + field)
        if row['expectedWarnings'] == old['expectedWarnings']:
            continue
        expected_old = {paper: ['native-label-readability'] for paper in PAPERS}
        require(name == 'seq-clearance-critical-both-six'
                and old['expectedWarnings'] == expected_old and row['expectedWarnings'] == {},
                name + ': undeclared diagnostic allowance change')
        for paper in PAPERS:
            before, after = old['papers'][paper], row['papers'][paper]
            require({d['code'] for d in before['diagnostics']} == {'native-label-readability'},
                    name + ': baseline warning not measured')
            audit = after.get('profile', {}).get('readability', {})
            require(after['ok'] is True and after['fits'] is True and after['diagnostics'] == []
                    and audit.get('complete') is True and audit.get('wordSplits') == 0
                    and audit.get('stackedLabels') == 0,
                    name + ': removed warning lacks clean measured recovery on ' + paper)
        recovered.append(name)
    return recovered


def identifier_contacts(row, label):
    """Recompute contact from independently recorded painted boxes."""
    def box(value):
        require(isinstance(value, dict) and all(finite(value.get(axis)) for axis in ('x', 'y', 'width', 'height'))
                and value['width'] >= 0 and value['height'] >= 0, label + ': invalid painted box')
        return value
    require(all(isinstance(row.get(key), list) for key in ('identifierRows', 'activationBoxes', 'messageBoxes')),
            label + ': missing identifier/activation/message observations')
    obstacles = [(kind, index, box(value)) for kind, key in (('activation', 'activationBoxes'), ('message', 'messageBoxes'))
                 for index, value in enumerate(row[key])]
    overlaps = lambda a, b: (a['x'] < b['x'] + b['width'] - .01 and a['x'] + a['width'] > b['x'] + .01
                             and a['y'] < b['y'] + b['height'] - .01 and a['y'] + a['height'] > b['y'] + .01)
    contacts = []
    for index, caption in enumerate(row['identifierRows']):
        ink = [box(caption['box'])]
        if caption.get('background') is not None:
            ink.append(box(caption['background']))
        for kind, number, obstacle in obstacles:
            if any(overlaps(value, obstacle) for value in ink):
                contacts.append(dict(caption=index, kind=kind, index=number))
    return contacts


def validate_font_history(previous, current):
    """The shared reader font may grow, but every prior glyph must remain."""
    import base64
    from io import BytesIO
    from fontTools.ttLib import TTFont
    prefix = 'globalThis.ZugumiEngineeringFont='
    def payload(raw):
        require(raw.startswith(prefix) and raw.rstrip().endswith(';'), 'reader font: payload format')
        data = json.loads(raw.removeprefix(prefix).strip().removesuffix(';'))
        with TTFont(BytesIO(base64.b64decode(data['data'], validate=True))) as font:
            cmap = font.getBestCmap()
            names = {row.toUnicode() for row in font['name'].names if row.nameID in (1, 2)}
        require(any('Noto Sans' in name for name in names), 'reader font: unexpected family')
        return data, set(cmap)
    before, old_glyphs = payload(previous)
    after, glyphs = payload(current)
    require(old_glyphs <= glyphs and set(before['codepoints']) <= set(after['codepoints']),
            'reader font: historical glyph removed')
    require(before['license'] == after['license'], 'reader font: licensing changed')
    return {'previousGlyphs': len(old_glyphs), 'currentGlyphs': len(glyphs),
            'addedGlyphs': len(glyphs - old_glyphs), 'allHistoricalGlyphsRetained': True,
            'currentSHA256': sha256(current.encode()).hexdigest()}


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC22 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC22 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'baseline: archive CRC')
        verification = archive.read('zugumi/evidence/rc22/verification.json')
        require(sha256(verification).hexdigest() == BASE_VERIFICATION, 'baseline: actual RC22 verification')
        record = json.loads(verification)
        require(record['release'] == BASE_RELEASE and record['bundleSHA256']['dist/zugumi.js'] == BASE_CORE,
                'baseline: actual release/core')
        require(sha256(archive.read('zugumi/dist/zugumi.js')).hexdigest() == BASE_CORE, 'baseline: actual renderer bytes')
        preserved = {}; verifiers = {}
        shared_font = 'evidence/rc10/systems/editor-font.js'
        for name in archive.namelist():
            relative = name.removeprefix('zugumi/')
            if re.fullmatch(r'scripts/verify_rc[0-9]+\.py', relative):
                raw = archive.read(name)
                require((ROOT / relative).read_bytes() == raw, 'baseline: historical verifier changed: ' + relative)
                verifiers[relative] = sha256(raw).hexdigest()
            match = re.match(r'evidence/rc([0-9]+)/', relative)
            if not match or int(match.group(1)) > 22 or name.endswith('/') or relative == shared_font:
                continue
            raw = archive.read(name)
            require((ROOT / relative).read_bytes() == raw, 'baseline: historical evidence changed: ' + relative)
            preserved[relative] = sha256(raw).hexdigest()
        current = {'evidence/' + name for name in file_manifest(ROOT / 'evidence')
                   if (match := re.match(r'rc([0-9]+)/', name)) and int(match.group(1)) <= 22
                   and 'evidence/' + name != shared_font}
        require(current == set(preserved), 'baseline: historical evidence inventory changed')
        require('scripts/verify_rc22.py' in verifiers, 'baseline: original verifier missing')
        font = validate_font_history(archive.read('zugumi/' + shared_font).decode(), (ROOT / shared_font).read_text())
        catalogues = {engine: json.loads(archive.read('zugumi/evidence/rc22/development-' + engine + '.json')) for engine in ENGINES}
        require(all(value['coreSHA256'] == BASE_CORE for value in catalogues.values()), 'baseline: catalogue core')
    return record, catalogues, {'previousArchiveSHA256': BASE_ARCHIVE, 'previousVerificationSHA256': BASE_VERIFICATION,
        'previousCoreSHA256': BASE_CORE, 'preservedEvidenceFiles': len(preserved), 'preservedVerifiersSHA256': verifiers,
        'sharedReaderFont': font}


def check_implementation_scope(previous_archive, previous):
    mutable = {'src/index.ts', 'src/standard-diagram.ts', 'src/engines/er-reflow.ts',
        'src/native-er-clearance.ts', 'src/native-er-visibility.ts', 'src/native-er-comments.ts',
        'src/native-sequence-caption.ts', 'src/native-sequence-caption-lane.ts', 'src/native-sequence-caption-ink.ts',
        'src/native-sequence-identifier.ts', 'src/native-theme.ts'}
    old = {name: value for name, value in previous['reviewFilesSHA256'].items() if name.startswith('src/')}
    current = {'src/' + name: value for name, value in file_manifest(ROOT / 'src').items()}
    require({name: value for name, value in old.items() if name not in mutable}
            == {name: value for name, value in current.items() if name not in mutable},
            'implementation: unrelated source changed; extend explicit current coverage')
    require(set(old) <= set(current) and mutable <= set(current), 'implementation: missing reviewed module')
    with ZipFile(previous_archive) as archive:
        before_index = archive.read('zugumi/src/index.ts').decode()
        text = (ROOT / 'src/index.ts').read_text()
        declaration = 'export const version = "' + RELEASE + '";'
        require(text.count(declaration) == 1 and text.replace(declaration,
                'export const version = "' + BASE_RELEASE + '";', 1) == before_index,
                'implementation: public entry changed beyond release declaration')
    changed = {name: checksum for name, checksum in current.items() if old.get(name) != checksum}
    return {'changedSourceSHA256': changed, 'unchangedSourceFiles': len(current) - len(changed),
            'historicalGuardExecutionsRepeated': False,
            'scope': 'Current ER spacing/reflow controls, sequence identifiers and strict theme comparisons, complete catalogue and saved readability; preserved historical guards are not counted as current execution.'}


def check_current_build():
    """Rebuild all shipping bytes away from dist; stale bundles cannot pass."""
    with TemporaryDirectory(prefix='zugumi-rc23-current-build-') as temporary:
        output = Path(temporary)
        subprocess.run(['bun', 'run', 'scripts/build.ts', '--output', str(output)],
                       cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['bun', 'run', 'tsc', '-p', 'tsconfig.dist.json', '--outDir', str(output / 'types')],
                       cwd=ROOT, check=True, capture_output=True)
        actual, expected = file_manifest(ROOT / 'dist'), file_manifest(output)
        require(actual == expected, 'build: shipped JS/declaration inventory or bytes differ from current source')
    return {'reproducedFiles': len(actual), 'distributionSHA256': {'dist/' + name: value for name, value in actual.items()},
            'buildScriptSHA256': digest(ROOT / 'scripts/build.ts'), 'packageSHA256': digest(ROOT / 'package.json'),
            'lockfileSHA256': digest(ROOT / 'bun.lock'), 'tsconfigSHA256': digest(ROOT / 'tsconfig.dist.json'),
            'buildModifiedShippingDirectory': False}


def check_catalogue(engine, core, previous):
    path = OUT / f'development-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'catalogue ' + engine, strict=True)
    require(record['version'] == RELEASE and record['mode'] == 'proof' and record['theme'] == 'sumikei', 'catalogue: release/proof/theme')
    specs = {row['id']: row for row in documents()}
    additions = validate_source_history(record['cases'], previous['cases'], 'catalogue ' + engine)
    diagnostic_recoveries = validate_catalogue_history(record['cases'], previous['cases'], 'catalogue ' + engine)
    expected_additions = {row['id'] for folder in ('er-spacing-cases', 'sequence-identifier-cases')
                          for row in read(ROOT / 'fixtures' / folder / 'manifest.json')['cases']}
    require(len(specs) == 336 and len(previous['cases']) == 322 and len(expected_additions) == 14
            and set(additions) == expected_additions, 'catalogue: complete original 322 and current 14 manuscript inventory')
    rows = {row['id']: row for row in record['cases']}
    require(set(rows) == set(specs), 'catalogue: exact current manuscript inventory')
    old = {row['id']: row for row in previous['cases']}
    outcomes, limits, warnings, readability, limit_readability = Counter(), [], [], [], []
    retained_outcomes, new_outcomes = Counter(), Counter()
    improved = []
    for name, row in rows.items():
        spec = specs[name]
        for field in ('path', 'type', 'anchors', 'expectedDiagnostics', 'allowPaperOverflow', 'expectedWarnings'):
            require(row[field] == spec[field], name + ': source metadata ' + field)
        source_path = contained_file(ROOT, spec['path'], name)
        source = source_path.read_text()
        require(row['sourceSHA256'] == sha256(source.encode()).hexdigest(), name + ': actual source bytes')
        require(set(row['papers']) == set(PAPERS), name + ': exact A4/A5 conditions')
        budget = native.candidate_budget(row['type'], source)
        for paper, item in row['papers'].items():
            key = name + '-' + paper
            typography.validate_readability_diagnostic(item, key)
            codes = {d['code'] for d in item['diagnostics']}
            if codes == {'native-label-readability'}:
                checked = {**item, 'diagnostics': []}
                native.validate_declared_page(checked, {**spec, 'expectedWarnings': {}}, paper, key, budget)
                state = 'readability-warning'
                readability.append(key)
            else:
                state = validate_declared_page(item, spec, paper, key, budget)
            outcomes[state] += 1
            (retained_outcomes if name in old else new_outcomes)[state] += 1
            if state == 'paper-limit':
                limits.append(key)
                if any(d['code'] == 'native-label-readability' for d in item['overflowInspection']['diagnostics']):
                    limit_readability.append(key)
            if state == 'author-warning': warnings.append(key)
            previous_item = old.get(name, {}).get('papers', {}).get(paper)
            if previous_item and previous_item['ok']:
                require(item['ok'], key + ': new rendering failure')
                require(not previous_item['fits'] or item['fits'], key + ': new paper limit')
            if previous_item and not previous_item['ok'] and item['ok']:
                improved.append(key)
            if item['ok']:
                artwork = contained_file(OUT / f'development-svg-{engine}', item['svgFile'], key)
                require(item['svgFile'] == key + '.svg', key + ': SVG identity')
                validate_catalogue_svg(artwork.read_text(), item, row['anchors'], key)
                profile = item.get('profile')
                if profile:
                    require(finite(profile['smallestTextPt']) and profile['smallestTextPt'] >= 7.999, key + ': native font floor')
                    typography.validate_trials(profile, {'after': {'widthPt': item['reportedWidthPt'], 'heightPt': item['reportedHeightPt']}}, key, budget)
                    if profile.get('orientationPolicy') == 'preserve':
                        require(profile['selectedDirection'] == profile['sourceDirection'], key + ': authored direction changed')
    return record, {'documents': len(rows), 'newDocuments': len(additions), 'newIds': additions,
                    'declarations': len({row['type'] for row in rows.values()}), 'paperProofs': len(rows) * 2,
                    'outcomes': dict(outcomes), 'knownPaperLimits': limits,
                    'retainedDocuments': len(old), 'retainedPaperProofs': len(old) * len(PAPERS),
                    'retainedOutcomes': dict(retained_outcomes),
                    'newPaperProofs': len(additions) * len(PAPERS), 'newOutcomes': dict(new_outcomes),
                    'readabilityWarnings': readability, 'expectedAuthorWarnings': warnings,
                    'paperLimitReadability': limit_readability,
                    'recoveredPaperProofs': improved, 'diagnosticDeclarationRecoveries': diagnostic_recoveries,
                    'recordSHA256': digest(path),
                    'scope': 'All catalogue sources, anchors, physical dimensions, saved SVG references and declared diagnostics; complete graph semantics are checked by the dedicated comparisons.'}

def check_saved_readability(engine, core, development):
    path = OUT / f'saved-label-readability-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'saved readability ' + engine)
    require(record['recordSHA256'] == digest(OUT / f'development-{engine}.json'), 'saved readability: catalogue bytes')
    require(record['moduleSHA256'] == digest(ROOT / 'src/native-label-readability.ts'), 'saved readability: inspected module bytes')
    expected = {row['id'] + '-' + paper: (row, item)
                for row in development['cases'] if row['type'] in ('stateDiagram-v2', 'sequenceDiagram')
                for paper, item in row['papers'].items() if item['ok']}
    require(set(record['cases']) == set(expected) and record['checkedCases'] == len(expected), 'saved readability: exact successful inventory')
    for key, (source, item) in expected.items():
        result, audit = record['cases'][key], item['profile']['readability']
        checksum = sha256(json.dumps(audit, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        require(result['sourceSHA256'] == source['sourceSHA256'] and result['svgSHA256'] == item['svgSHA256'], key + ': saved readability inputs')
        require(result['recordedAuditSHA256'] == result['measuredAuditSHA256'] == checksum, key + ': saved SVG/audit mismatch')
        for field in ('complete', 'measuredLabels', 'unmeasuredLabels', 'wordSplits', 'stackedLabels'):
            require(type(result[field]) is type(audit[field]) and result[field] == audit[field], key + ': saved readability ' + field)
    require(len(record['controls']) >= 7 and all(value is True for value in record['controls'].values()), 'saved readability: rejection controls')
    return {'conditions': len(expected), 'complete': sum(item['profile']['readability']['complete'] for _, item in expected.values()),
            'rejectionControls': len(record['controls']), 'recordSHA256': digest(path)}

def check_cross_browser_catalogue(catalogues):
    """Permit only the declared, measured RC22 branch-width boundary case."""
    rows={engine:{row['id']:row for row in catalogues[engine]['cases']} for engine in ENGINES}
    require(set(rows['chromium'])==set(rows['webkit']),'cross-browser: source inventory differs')
    expected=('er-visible-foreign-branch-lr','A4'); differences=[];matched=0
    signature=lambda item:(item['ok'],tuple(sorted(d['code'] for d in item['diagnostics'])))
    for name,left in rows['chromium'].items():
        right=rows['webkit'][name]
        require(left['sourceSHA256']==right['sourceSHA256'],'cross-browser: different authored source')
        for paper in PAPERS:
            a,b=left['papers'][paper],right['papers'][paper]
            if signature(a)==signature(b):
                matched+=1;continue
            require((name,paper)==expected,'cross-browser: undeclared outcome difference '+name+'-'+paper)
            require(paper in left['allowPaperOverflow'] and paper in right['allowPaperOverflow']
                    and signature(a)==(False,('paper.overflow',)) and signature(b)==(True,()),
                    'cross-browser: unexpected result for the declared branch-width case')
            measured=a['overflowInspection'];body_pt=180*72/25.4
            require(measured['ok'] is True and measured['sourcePreserved'] is True
                    and measured['fits'] is False and measured['minPt']>=8
                    and finite(measured['reportedWidthPt']) and measured['reportedWidthPt']>body_pt
                    and b['sourcePreserved'] is True and b['fits'] is True and b['minPt']>=8
                    and finite(b['reportedWidthPt']) and b['reportedWidthPt']<=body_pt+.01,
                    'cross-browser: branch difference lacks the actual font-floor/width measurements')
            require(tuple(sorted(d['code'] for d in measured['diagnostics']))==('paper.overflow',),
                    'cross-browser: unexpected overflow inspection diagnostic')
            def physical(item,outcome):
                return {'outcome':outcome,'widthPt':item['reportedWidthPt'],'widthMm':item['reportedWidthPt']*25.4/72,
                        'bodyWidthPt':body_pt,'bodyWidthMm':180,'minPt':item['minPt']}
            before=physical(measured,'paper-limit');before['overByMm']=(measured['reportedWidthPt']-body_pt)*25.4/72
            differences.append({'id':name,'paper':paper,'sourceSHA256':left['sourceSHA256'],
                                'chromium':before,'webkit':physical(b,'clean'),
                                'declaredPaperOverflow':True,
                                'reason':'The out-of-scope branch retains its layout. At the authored font floor, Chromium exceeds the 180 mm body width while WebKit fits.'})
    require(len(differences)==1,'cross-browser: the known measured branch-width difference was omitted')
    return {'matchingConditions':matched,'expectedDifferences':differences,'unexpectedDifferences':0,
            'scope':'Exact per-source/per-paper results; only er-visible-foreign-branch-lr A4 may differ, as already declared in its unchanged manifest.'}

def check_reader(engine, core, development):
    from make_compact_labels_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_compact_labels_reader.py'),
            'reader: actual inspector bytes')
    require(report['strictEnvironment'] and report['pageErrors'] == [] and report['externalRequests'] == [],
            'reader: pinned offline browser')
    require(report['pageSHA256'] == digest(OUT / 'index.html')
            and report['fontSHA256'] == digest(ROOT / 'evidence/rc10/systems/editor-font.js'), 'reader: actual page/font bytes')
    require(report['measurementsSHA256'] == digest(OUT / 'cases/current-chromium.json'), 'reader: measurement bytes')
    require(report['cases'] == len(specs) and report['search'] is True, 'reader: catalogue/search')
    require(set(report['typeFilter']) == {spec['type'] for spec in specs}, 'reader: complete diagram types')
    views = {(width, font, paper) for width, font in ((1440, 16), (390, 16), (320, 32)) for paper in PAPERS}
    require(len(report['layout']) == len(views) and {(row['width'], row['fontPx'], row['paper']) for row in report['layout']} == views,
            'reader: responsive view inventory')
    require(all(row['horizontalOverflow'] <= 1 and row['missingGlyphs'] == [] for row in report['layout']), 'reader: width and Japanese glyphs')
    for row in report['layout']:
        labels = row['selectionLabels']
        require(len(labels) == 2 and {value['id'] for value in labels} == {'paper', 'type'},
                'reader: complete paper/type selection observations')
        for item in labels:
            require(item['text'] == (row['paper'] if item['id'] == 'paper' else 'すべて')
                    and finite(item['available']) and item['available'] > 0
                    and finite(item['measured']) and item['measured'] > 0
                    and item['fits'] is True and item['measured'] <= item['available'] + 1,
                    'reader: selected option text clipped or not measured')
    measured = read(OUT / f'cases/current-{engine}.json')
    validate_receipt(measured, core, engine, 'reader current measurement', strict=True)
    require(measured['version'] == RELEASE and measured['mode'] == 'proof' and measured['theme'] == 'sumikei', 'reader: current request')
    require([row['id'] for row in measured['cases']] == names, 'reader: current source order')
    full = {row['id']: row for row in development['cases']}
    require(all(row == full[row['id']] for row in measured['cases']), 'reader: actual full-catalogue subset')
    chromium = read(OUT / 'cases/current-chromium.json')
    validate_receipt(chromium, core, 'chromium', 'reader page measurement', strict=True)
    current = {row['id']: row for row in chromium['cases']}
    match = re.search(r'<script(?=[^>]*\bid=["\']records["\'])[^>]*>(.*?)</script>', (OUT / 'index.html').read_text(), re.S)
    require(match is not None, 'reader: source payload')
    payload = json.loads(match.group(1))
    require(list(payload) == names and {key for key, row in payload.items() if row['baselineFigures']} == set(BASELINE_CASES),
            'reader: exact current/baseline source inventory')
    before = read(OUT / 'cases/before-chromium.json')
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC22 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC22 request')
    require(len(before['cases']) == len(BASELINE_CASES) and {row['id'] for row in before['cases']} == set(BASELINE_CASES), 'reader: reported RC22 source inventory')
    previous = {row['id']: row for row in before['cases']}
    comparisons = set(); diagnosed_comparisons = set()
    for spec in specs:
        name = spec['id']
        row, source = payload[name], current[name]
        require(row['type'] == spec['type'] and set(row['papers']) == set(PAPERS)
                and source['sourceSHA256'] == digest(spec['sourcePath']), name + ': reader authored source/type')
        require(set(row['baselineFigures']) == (set(PAPERS) if name in BASELINE_CASES else set()), name + ': baseline papers')
        for paper, result in row['papers'].items():
            item = source['papers'][paper]
            require(result['ok'] == item['ok'] and result['printable'] == (item['ok'] and not item['diagnostics']), name + ': reader outcome')
            require(result['diagnostics'] == [entry['message'] for entry in item['diagnostics']], name + ': visible diagnostics')
            if item['ok']:
                require(result['image'] == f'figures/{name}-{paper}.svg', name + ': current drawing path')
                raw = contained_file(OUT / 'cases/current-svg', item['svgFile'], name).read_text()
                printed = contained_file(OUT, result['image'], name)
                geometry.validate_saved_drawing(raw, printed.read_text(), item['svgSHA256'], digest(printed), name)
            else:
                require(result['image'] is None and not result['printable'], name + ': failed proof must retain its diagnostic')
            if name not in BASELINE_CASES:
                continue
            old = previous[name]
            old_item, figure = old['papers'][paper], row['baselineFigures'][paper]
            require(old_item['ok'] and old_item['sourcePreserved'] and old_item['minPt'] >= 7.49
                    and not old_item['missing'] and not old_item['outside'] and not old_item['broken'], name + ': measured baseline drawing')
            require({entry['code'] for entry in old_item['diagnostics']} <= {'paper.overflow', 'native-label-readability', 'native-label-geometry'},
                    name + ': unexpected baseline diagnostic')
            typography.validate_readability_diagnostic(old_item, name + ' baseline')
            require(figure['sourceSHA256'] == old['sourceSHA256'] == source['sourceSHA256'], name + ': unchanged baseline source')
            require(figure['coreSHA256'] == BASE_CORE and figure['diagnostics'] == [entry['message'] for entry in old_item['diagnostics']],
                    name + ': baseline core/diagnostics')
            require(figure['image'] == 'figures/before-' + old_item['svgFile'] and figure['rawSHA256'] == old_item['svgSHA256'],
                    name + ': baseline image identity')
            raw = contained_file(OUT / 'cases/before-svg', old_item['svgFile'], name).read_text()
            validate_catalogue_svg(raw, old_item, old['anchors'], name + ' baseline')
            portable = contained_file(OUT, figure['image'], name)
            geometry.validate_saved_drawing(raw, portable.read_text(), figure['rawSHA256'], figure['svgSHA256'], name + ' baseline')
            if result['image']:
                comparisons.update((name, paper, width) for width in (1440, 390, 320))
            else:
                diagnosed_comparisons.update((name, paper, width) for width in (1440, 390, 320))
    require(len(report['baselineComparisons']) == len(comparisons)
            and {(row['id'], row['paper'], row['width']) for row in report['baselineComparisons']} == comparisons, 'reader: baseline view inventory')
    for row in report['baselineComparisons']:
        require(row['image'] == payload[row['id']]['baselineFigures'][row['paper']]['image'], 'reader: inspected baseline image')
        a, b = row['displayAreas']['current'], row['displayAreas']['before']
        require(len(a) == len(b) == 2 and all(finite(x) and finite(y) and x > 0 and y > 0 and abs(x - y) < .1 for x, y in zip(a, b)),
                'reader: same before/after display area')
    require(len(report['diagnosedBaselineComparisons'])==len(diagnosed_comparisons)
            and {(row['id'],row['paper'],row['width']) for row in report['diagnosedBaselineComparisons']}==diagnosed_comparisons,
            'reader: diagnostic-page baseline view inventory')
    for row in report['diagnosedBaselineComparisons']:
        require(row['image']==payload[row['id']]['baselineFigures'][row['paper']]['image']
                and payload[row['id']]['papers'][row['paper']]['image'] is None
                and row['diagnosticVisible'] is True and len(row['baselineSize'])==2
                and all(finite(value) and value>0 for value in row['baselineSize']),
                'reader: diagnosed current page and actual loaded baseline drawing')
    require(len(comparisons|diagnosed_comparisons)==len(BASELINE_CASES)*len(PAPERS)*3,
            'reader: complete baseline inventory including diagnosed current drawings')
    return {'manuscripts': len(specs), 'responsiveViews': len(views), 'baselineSources': len(BASELINE_CASES),
            'baselineViews': len(comparisons), 'diagnosedBaselineViews':len(diagnosed_comparisons),
            'selectedLabelMeasurements': len(views) * 2, 'recordSHA256': digest(path)}

def check_manuscripts():
    from make_compact_labels_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    path = OUT / 'manuscripts.zip'
    with ZipFile(path) as archive:
        names = archive.namelist()
        expected = {'README.md', 'manifest.json'} | {'manuscripts/' + spec['id'] + '.mmd' for spec in specs}
        require(archive.testzip() is None and len(names) == len(set(names)) and set(names) == expected, 'manuscripts: complete ZIP files/CRC')
        manifest = json.loads(archive.read('manifest.json'))
        require(manifest['release'] == RELEASE and [row['id'] for row in manifest['cases']] == [spec['id'] for spec in specs], 'manuscripts: release/source order')
        for row, spec in zip(manifest['cases'], specs):
            relative = 'manuscripts/' + spec['id'] + '.mmd'
            require(row == {**{key: spec[key] for key in ('id', 'title', 'type', 'purpose', 'check')},
                            'file': relative, 'sourcePath': spec['sourcePath'].relative_to(ROOT).as_posix(),
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC22': spec['id'] in BASELINE_CASES},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}

def check_runtime(path):
    require(path is not None and path.is_file(), 'Current runtime ZIP is required')
    with TemporaryDirectory(prefix='zugumi-rc23-runtime-') as temp:
        generated = Path(temp) / path.name
        with ZipFile(path) as archive:
            manifest = json.loads(archive.read('runtime.json'))
            delivery = manifest['mermaid']['delivery']
            require(delivery in ('provided-by-host', 'bundled'), 'runtime: unknown Mermaid delivery')
        create_runtime(generated, host_mermaid=ROOT / 'comparison/vendor/mermaid-12.2.0.min.js' if delivery == 'provided-by-host' else None)
        with ZipFile(path) as delivered, ZipFile(generated) as expected:
            require(delivered.testzip() is None, 'runtime: ZIP CRC')
            require(delivered.namelist() == expected.namelist(), 'runtime: exact file inventory')
            for name in expected.namelist():
                require(delivered.read(name) == expected.read(name), 'runtime: current file differs ' + name)
            summary = {'runtimeSHA256': digest(path), 'files': len(expected.namelist()), 'generatedFromCurrentSource': True}
    reports = {}
    core = digest(ROOT / 'dist/zugumi.js')
    for engine in ENGINES:
        receipt_path = OUT / f'runtime-{engine}.json'
        row = read(receipt_path)
        geometry.validate_environment(row['environment'], engine)
        require(row['strictEnvironment'] is True and row['externalRequests'] == [] and row['pageErrors'] == [], 'runtime: pinned offline browser')
        require(row['engine'] == engine and row['version'] == row['environment'][engine], 'runtime: actual browser identity')
        require(row['archiveSHA256'] == summary['runtimeSHA256'] and row['runtime'] == manifest, 'runtime: tested archive/manifest')
        require(row['scriptSHA256'] == digest(ROOT / 'tests/inspect_runtime_delivery.py'), 'runtime: measured inspector bytes')
        require(row['sourceSHA256'] == {name: digest(ROOT / name) for name in (
            'fixtures/field-notes.mmd', 'fixtures/themes/shiokaze.json', 'fixtures/corpus/proof-loop.mmd')}, 'runtime: host fixture bytes')
        require(row['runtime']['version'] == row['outcome']['version'] == RELEASE and row['runtime']['scripts']['dist/zugumi.js'] == core,
                'runtime: executed release/core')
        require(row['hostMermaidSHA256'] == digest(ROOT / 'comparison/vendor/mermaid-12.2.0.min.js'), 'runtime: host renderer bytes')
        require(row['outcome']['bridge'] is True and [item['engine'] for item in row['outcome']['rows']] == ['print', 'mermaid', 'beautiful'],
                'runtime: bridge and three engines')
        require(all(item['sourcePreserved'] and item['terminalLabel'] for item in row['outcome']['rows']), 'runtime: source and Japanese labels')
        require([item['theme'] for item in row['cyclicProof']] == ['aizuri', 'wakaba', 'benigara', 'senmei']
                and all(item['fits'] and item['edges'] == 5 for item in row['cyclicProof']), 'runtime: cyclic graph/themes')
        host = row['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: physical host graph')
        require(abs(host['usableMm'] - 220) < .025 and abs(host['drawnMm'] - 220) < .025, 'runtime: physical host height')
        require(isinstance(row['localNoticeLinks'], int) and row['localNoticeLinks'] > 0, 'runtime: local notice links')
        reports[engine] = {'engines': 3, 'cyclicProofs': 4, 'hostHeightMm': 220, 'recordSHA256': digest(receipt_path)}
    return {**summary, 'offlineBrowsers': reports, 'macOSWKWebViewChecked': False}

def check_printed(core, full_catalogue):
    import fitz
    from make_compact_labels_reader import manuscripts

    path = OUT / 'printed.json'
    report = read(path)
    require(report['coreSHA256'] == core and report['externalRequests'] == [], 'PDF: current bundle/offline print')
    geometry.validate_environment(report['environment'], 'chromium')
    if 'pageErrors' in report:
        require(report['pageErrors'] == [], 'PDF: browser errors')
    measured_path = OUT / 'cases/current-chromium.json'
    require(report['measurementsSHA256'] == digest(measured_path), 'PDF: measured subset bytes')
    measured = read(measured_path)
    require(measured['coreSHA256'] == core and measured['version'] == RELEASE, 'PDF: current subset release/core')
    full = {row['id']: row for row in full_catalogue['cases']}
    sources = {row['id']: row for row in measured['cases']}
    require(sources and len(sources) == len(measured['cases']) and set(sources) <= set(full), 'PDF: actual unique manuscript subset')
    for name, row in sources.items():
        require(row == full[name], name + ': PDF subset differs from the full measured catalogue')
    sys.path.insert(0, str(ROOT / 'tests'))
    from inspect_kit_entry import paper_catalogue
    expected_ids = [row['id'] for row in paper_catalogue(ROOT, OUT / 'index.html')]
    require(list(sources) == expected_ids, 'PDF: exact reader source inventory and order')
    require(set(report['books']) == set(PAPERS), 'PDF: both paper sizes')
    notes = {row['id']: row['printNote'] for row in manuscripts() if row.get('printNote')}
    require(notes == {'seq-identifier-authored-blank': '作者改行を保持・接触あり'},
            'PDF: exact disclosed authored-line contact control')
    totals = {}
    for paper, book in report['books'].items():
        expected_path = 'evidence/rc23/paper-' + paper + '.pdf'
        require(book['path'] == expected_path, 'PDF: release/paper identity')
        pdf_path = contained_file(ROOT, book['path'], paper + ' PDF')
        require(digest(pdf_path) == book['sha256'], paper + ': actual PDF bytes')
        require([page['id'] for page in book['pages']] == list(sources), paper + ': page/source order')
        require([page['page'] for page in book['pages']] == list(range(1, len(sources) + 1)), paper + ': complete page sequence')
        with fitz.open(pdf_path) as pdf:
            require(len(pdf) == len(sources), paper + ': actual page count')
            for page in book['pages']:
                source = sources[page['id']]
                item = source['papers'][paper]
                key = page['id'] + '-' + paper
                require(page['sourceSHA256'] == source['sourceSHA256'] and page['type'] == source['type'], key + ': PDF authored source/type')
                validate_pdf_page(pdf[page['page'] - 1], page, source, item, paper, key)
                note = notes.get(page['id'])
                require(page.get('printNote') == note, key + ': actual limitation note metadata')
                if note:
                    extracted = re.sub(r'\s+', '', pdf[page['page'] - 1].get_text())
                    require(note in extracted,
                            key + ': printed limitation note missing from actual PDF text')
                if page['outcome'] == 'drawn':
                    raw_path = contained_file(OUT / 'cases/current-svg', item['svgFile'], key)
                    printed_path = contained_file(OUT / 'figures', key + '.svg', key)
                    require(page['measuredSvgSHA256'] == item['svgSHA256'], key + ': PDF drawing measurement')
                    geometry.validate_saved_drawing(raw_path.read_text(), printed_path.read_text(), item['svgSHA256'], page['svgSHA256'], key)
        totals[paper] = {'pages': len(book['pages']), 'drawn': sum(page['outcome'] == 'drawn' for page in book['pages']),
                         'diagnosed': sum(page['outcome'] == 'diagnosed' for page in book['pages']), 'sha256': book['sha256']}
    require(report['physicalPrinterChecked'] is False, 'PDF: physical printer must remain unmeasured')
    return {'books': totals, 'measurementsSHA256': digest(measured_path), 'recordSHA256': digest(path),
            'pageErrorsCaptured': 'pageErrors' in report, 'disclosedContactControlPages': len(notes) * len(PAPERS),
            'physicalPrinterChecked': False}

def check_er(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_er_paper_fit')
    path = OUT / 'er' / f'er-paper-fit-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'ER paper fit', before=BASE_CORE)
    require(record['beforeRelease'] == BASE_RELEASE and record['release'] == RELEASE, 'ER: executed baseline/current release')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_er_paper_fit.py')
            and record['moduleSHA256'] == digest(ROOT / 'src/engines/er-reflow.ts')
            and record['measurementSHA256'] == sha256((inspector.MEASURE + '\n' + inspector.TABLES).encode()).hexdigest(),
            'ER: actual renderer/measurement code')
    require(record['measurementModulesSHA256'] == {name: digest(ROOT / name) for name in (
        'tests/inspect_orientation_routes.py', 'tests/inspect_native_orientation.py')}, 'ER: transitive measurement sources')
    require(digest(contained_file(path.parent, record['probeFile'], 'ER probe')) == record['probeSHA256'], 'ER: recorded probe bytes')
    with TemporaryDirectory(prefix='zugumi-er-record-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_paper_fit.ts'), '--target=browser',
                        '--format=iife', '--outfile=' + str(probe)], cwd=ROOT, check=True, capture_output=True)
        require(digest(probe) == record['probeSHA256'], 'ER: current transitive adapter probe')
    specs = inspector.manuscripts()
    expected = {case['id'] + '-' + paper: (case, paper) for case in specs for paper in PAPERS}
    fixed_expected = {case['id'] + '-A5': case for case in specs}
    require(set(record['cases']) == set(expected) and set(record['fixed']) == set(fixed_expected), 'ER: exact comparison inventory')
    fitted = []
    for section in ('cases', 'fixed'):
        for key, pair in record[section].items():
            require(set(pair) == {'before', 'after'}, key + ': ER comparison phases')
            case, paper = expected[key] if section == 'cases' else (fixed_expected[key], 'A5')
            for phase, row in pair.items():
                require(row['sourceFile'] == case['sourceFile'] and row['request'] == {
                    'paper': paper, 'paperFit': 'auto' if section == 'cases' else 'fixed', 'nativeOrientation': 'preserve'}, key + ': exact ER request/source')
                saved_er(path, row, case['source'], key + ' ' + phase)
                require(row['cellIssues'] == er_cell_issues(row, key), key + ': independently recomputed cell/record issues')
            validate_er_record_pair(pair['before'], pair['after'], key, fixed=section == 'fixed')
            if section == 'cases' and paper == 'A5' and case['expectA5Fit']:
                require(pair['after']['fits'] and not pair['after']['diagnostics'], key + ': required A5 recovery')
                fitted.append(key)
    for name in ('er-fit-authored-break-lr', 'er-fit-branch-lr', 'er-fit-cycle-lr'):
        for paper in PAPERS:
            require(all(table['layout'] != 'stacked' for table in record['cases'][name + '-' + paper]['after']['tables']),
                    name + ': unsupported or author-defined table structure changed')
    limited = record['cases']['er-fit-unbroken-lr-A5']['after']
    require(not limited['fits'] and any(item['code'] == 'paper.overflow' for item in limited['diagnostics']),
            'ER: indivisible source must retain its physical limit')
    controls = record['controls']
    require(set(controls) == {'explicit-padding', 'required-padding', 'custom-floor', 'planned-scale-floor',
                              'key-row-negative', 'late-measurement-fallback'}, 'ER: complete guard controls')
    control_spec = next(case for case in specs if case['id'] == 'er-audit-lr-preserve')
    source = control_spec['source']
    requests = {
        'explicit-padding': {'appearance': {'paddingPt': 12}},
        'required-padding': {'theme': {'schemaVersion': 1, 'id': 'er-pad', 'version': '1',
                                      'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}},
        'custom-floor': {'minFontSizePt': 10},
        'planned-scale-floor': {'minFontSizePt': 10, 'plannedScale': .8},
        'key-row-negative': {},
        'late-measurement-fallback': {'paperFit': 'fixed', 'adapterPaper': 'A5'},
    }
    for name, row in controls.items():
        require(row['sourceFile'] == control_spec['sourceFile'] and row['request'] == {
            'paper': 'A5', 'nativeOrientation': 'preserve', **requests[name]}, name + ': exact guard input')
        saved_er(path, row, source, name)
        issues = er_cell_issues(row, name)
        if name == 'key-row-negative':
            require(issues == row['cellIssues'] and any(item['issue'] == 'wrong-row' and item['kind'] == 'attribute-keys' for item in issues),
                    name + ': moving a PK to another record was not detected')
            require(row['mutation'] == {'kind': 'translate-key-to-next-record', 'tableIndex': 0, 'fromRow': 0,
                                       'toRow': 1, 'cellRole': 'attribute-keys'}, name + ': exact negative mutation')
        else:
            require(not issues, name + ': unsafe table geometry')
        if name.endswith('padding'):
            require(all(not table['reflow'] for table in row['tables']), name + ': explicit padding overridden')
        if name in ('custom-floor', 'planned-scale-floor'):
            require(all(cell['fontPt'] >= 9.99 for table in row['tables'] for attribute in table['rows']
                        for cell in attribute['cells'] if cell['text'].strip()), name + ': user font floor')
        if name == 'late-measurement-fallback':
            require(row['mutation'] == {'kind': 'throw-from-final-root-getBBox'}, name + ': exact late failure')
            require(row['rollback']['trips'] > 0 and row['rollback']['accepted'] is False and row['rollback']['restored'] is True,
                    name + ': late mutation was not rolled back')
            original = row['input']
            require(original['coreSHA256'] == BASE_CORE and original['sourceSHA256'] == row['sourceSHA256'], name + ': actual baseline input')
            input_svg = contained_file(path.parent, original['svgFile'], name)
            output_svg = contained_file(path.parent, row['svgFile'], name)
            require(digest(input_svg) == original['svgSHA256'] and input_svg.read_bytes() == output_svg.read_bytes(),
                    name + ': rollback changed XML or viewBox')
    return {'sources': len(specs), 'conditions': len(expected), 'fixedControls': len(fixed_expected),
            'guardControls': len(controls), 'requiredA5Fits': fitted, 'recordSHA256': digest(path)}

def check_saved_er(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_saved_er_paper_fit')
    path = OUT / 'er' / f'saved-paper-fit-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'saved ER tables', strict=True, before=BASE_CORE)
    original_path = OUT / 'er' / f'er-paper-fit-{engine}.json'
    require(record['recordSHA256'] == digest(original_path)
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_saved_er_paper_fit.py')
            and record['measurementScriptSHA256'] == digest(ROOT / 'tests/inspect_er_paper_fit.py')
            and record['numericTolerance'] == .0001, 'saved ER: actual source/capture/rounding contract')
    expected = inspector.table_rows(read(original_path))
    require(set(record['cases']) == set(expected), 'saved ER: exact reinspection inventory')
    for key, row in expected.items():
        found = record['cases'][key]
        snapshot = {field: row[field] for field in inspector.FIELDS}
        require(found['sourceSHA256'] == row['sourceSHA256'] and found['svgSHA256'] == row['svgSHA256'], key + ': saved ER input bytes')
        require(found['recordedSHA256'] == sha256(inspector.canonical_json(snapshot)).hexdigest()
                and found['measuredSHA256'] == sha256(inspector.canonical_json(found['measured'])).hexdigest(), key + ': actual observation digest')
        difference = inspector.compare_measurements(snapshot, found['measured'], key)
        require(found['maximumNumericDelta'] == difference, key + ': actual numeric discrepancy')
    return {'snapshots': len(expected), 'numericTolerance': .0001, 'recordSHA256': digest(path)}

def check_timing(engine):
    path = OUT / f'typography-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine,
                                     baseline_core=BASE_CORE, baseline_version=BASE_RELEASE)
    return {'cases': len(record['cases']),
            'verifiedRawSamples': sum(len(row[phase]['samples']) for row in record['cases'].values()
                                      for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False,
            'recordSHA256': digest(path)}


def check_compact_labels_timing(engine):
    from benchmark_compact_labels import CASES
    expected = (
        ('er', 'er-visibility-cases', 'er-visible-parallel-lr'),
        ('er', 'er-spacing-cases', 'er-spacing-comments-lr'),
        ('er', 'er-spacing-cases', 'er-spacing-styled-lr'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-acronym-both'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-par-active'),
    )
    require(CASES == expected, 'compact label timing: fixed current improvement inventory')
    path = OUT / f'compact-labels-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine, baseline_core=BASE_CORE,
        baseline_version=BASE_RELEASE, case_specs=expected, producer_path='scripts/benchmark_compact_labels.py')
    return {'cases': len(record['cases']), 'verifiedRawSamples': sum(len(row[phase]['samples'])
                for row in record['cases'].values() for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False, 'recordSHA256': digest(path)}


def svg_snapshot(raw):
    """Read sequence event/participant observations directly from saved XML."""
    root = ET.fromstring(raw)
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    classes = lambda node: node.get('class', '').split()
    attributes = ('d', 'points', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'width', 'height',
                  'transform', 'stroke-width', 'stroke-dasharray', 'fill')
    events = [node for node in root.iter() if
              (tag(node) == 'line' and 'actor-line' in classes(node))
              or (tag(node) == 'rect' and node.get('class', '').startswith('activation'))
              or (tag(node) in ('line', 'path') and {'messageLine0', 'messageLine1'}.intersection(classes(node)))]
    return [[tag(node), *[node.get(name) for name in attributes]] for node in events]


def check_sequence_identifiers(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_identifiers')
    path = OUT / 'sequence' / f'sequence-identifiers-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence identifiers', before=BASE_CORE)
    require(record['version'] == RELEASE and record['quick'] is False and record['failures'] == [],
            'sequence: current complete capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_identifiers.py'),
            'sequence: actual inspector')
    require(record['measurementSHA256'] == sha256(('\n'.join((inspector.MEASURE, inspector.EXTRA,
            inspector.STRUCTURE, inspector.INK))).encode()).hexdigest(), 'sequence: actual measurement expressions')
    dependencies = ('tests/inspect_sequence_density.py', 'tests/inspect_sequence_columns.py',
        'tests/inspect_native_refinements.py', 'tests/inspect_sequence_fragments.py',
        'tests/inspect_sequence_clearance.py', 'tests/inspect_native_label_readability.py',
        'tests/browser_native_readability.ts', 'scripts/browser_env.py')
    require(record['measurementModulesSHA256'] == {name: digest(ROOT / name) for name in dependencies},
            'sequence: actual transitive measurement sources')
    modules = ('native-sequence-identifier.ts', 'native-sequence-caption.ts', 'native-sequence-caption-lane.ts',
               'native-sequence-caption-ink.ts')
    require(record['moduleSHA256'] == {name: digest(ROOT / 'src' / name) for name in modules},
            'sequence: actual implementation modules')
    specs = {row['id']: row for row in inspector.manuscripts()}
    expected = {name + '-' + paper: (spec, paper) for name, spec in specs.items() for paper in PAPERS}
    require(len(specs) == 55 and set(record['cases']) == set(expected)
            and set(record['fixed']) == set(specs) and set(record['savedAudits']) == set(expected),
            'sequence: complete 55 source, 110 condition and fixed/save inventories')
    require(set(record['themes']) == {'sumikei', 'shoseki', 'chohyo', 'shiokaze'}, 'sequence: exact theme comparisons')
    theme_target = specs['seq-clearance-critical-both-six']
    themes = {'shiokaze': read(ROOT / 'fixtures/themes/shiokaze.json')}
    failures = []; improvements = []; retained = []
    for section in ('cases', 'fixed', 'themes'):
        for key, pair in record[section].items():
            require(set(pair) == {'before', 'after'}, key + ': before/after comparison inventory')
            spec, paper = expected[key] if section == 'cases' else (specs[key], 'A5') if section == 'fixed' else (theme_target, 'A5')
            fit = 'fixed' if section == 'fixed' else 'auto'
            theme = themes.get(key, key) if section == 'themes' else 'sumikei'
            for phase, row in pair.items():
                label = key + ' ' + phase
                require(row['sourcePath'] == spec['path'] and row['release'] == (BASE_RELEASE if phase == 'before' else RELEASE)
                        and row['request'] == dict(paper=paper, paperFit=fit, nativeOrientation='preserve', theme=theme),
                        label + ': actual source/release/request')
                saved_native(path, row, spec['source'], label)
                raw = contained_file(path.parent, row['svgFile'], label).read_text()
                require(row['eventGeometry'] == svg_snapshot(raw), label + ': saved event geometry')
                contacts = identifier_contacts(row, label)
                require(row['identifierContacts'] == contacts, label + ': independently recomputed identifier contacts')
                captions = [node for node in ET.fromstring(raw).iter() if node.tag.rsplit('}', 1)[-1] == 'text'
                            and {'loopText', 'sectionTitle'}.intersection(node.get('class', '').split())]
                require([item['text'] for item in row['captionRows']] == [''.join(node.itertext()) for node in captions],
                        label + ': complete actual condition captions')
                all_contacts = identifier_contacts({**row, 'identifierRows': row['captionRows']}, label)
                require(row['captionContacts'] == all_contacts, label + ': independently recomputed complete caption contacts')
                if phase == 'after':
                    require(not contacts, label + ': identifier overlaps message/activation paint')
                if 'pngFile' in row:
                    require(digest(contained_file(path.parent, row['pngFile'], label)) == row['pngSHA256'], label + ': actual PNG')
                if section == 'themes':
                    require(row['allowedThemeDifferences'] == (['colors.rule'] if key == 'shiokaze' and phase == 'before' else []),
                            label + ': undeclared theme relaxation')
            inspector.pair_checks(pair['before'], pair['after'], key, failures, section == 'fixed')
            if section == 'cases':
                after = pair['after']; audit = after['native']['readability']
                require(record['savedAudits'][key] == {'svgSHA256': after['svgSHA256'], **audit},
                        key + ': reloaded SVG audit differs')
                before_audit = pair['before']['native']['readability']
                if before_audit['wordSplits'] > audit['wordSplits']:
                    improvements.append({'id': key, 'before': before_audit['wordSplits'], 'after': audit['wordSplits']})
                if audit['wordSplits']:
                    retained.append({'id': key, 'wordSplits': audit['wordSplits'], 'fits': after['fits']})
    require(not failures, 'sequence: independent comparison failures: ' + repr(failures))
    for paper in PAPERS:
        key = 'seq-identifier-acronym-both-' + paper
        pair = record['cases'][key]
        require(pair['before']['native']['readability']['wordSplits'] > 0
                and pair['after']['native']['readability']['wordSplits'] == 0 and pair['after']['fits']
                and not pair['after']['captionContacts'], key + ': required identifier recovery')
        held = record['cases']['seq-clearance-critical-both-six-' + paper]
        require(held['before']['native']['readability'] == held['after']['native']['readability']
                and not held['after']['identifierRows'], key + ': unsafe lane must retain diagnosis')
    strict = record['themes']['shiokaze']
    require(strict['before']['strictThemeResult']['ok'] is False
            and {item['code'] for item in strict['before']['strictThemeResult']['diagnostics']} == {'theme-unapplied'},
            'sequence: actual external-theme baseline refusal')
    require(strict['after']['strictThemeResult']['ok'] is True
            and {item['code'] for item in strict['after']['strictThemeResult']['diagnostics']} <= {'native-label-readability'},
            'sequence: current strict external theme must work without a theme allowance')
    return {'sources': len(specs), 'conditions': len(expected), 'fixedControls': len(specs), 'themes': 4,
            'savedAudits': len(expected), 'improvedWordSplits': improvements, 'retainedWordSplits': retained,
            'recordSHA256': digest(path)}


def validate_parallel_control_input(original, before, row, control):
    """Recreate only each declared guard mutation; reject unrelated changes."""
    expected, actual = ET.fromstring(original), ET.fromstring(before)
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    has = lambda node, kind: kind in node.get('class', '').split()
    edge = lambda root: [node for node in root.iter() if tag(node) == 'path' and has(node, 'relationshipLine')]
    labels = lambda root: [node for node in root.iter() if tag(node) == 'g' and has(node, 'edgeLabel')]
    nodes = lambda root: [node for node in root.iter() if tag(node) == 'g' and has(node, 'node')]
    normalization = row['normalization']
    if normalization:
        require(len(normalization) == 1 and row['inputName'] == 'automatic-comments', control + ': unapproved input normalization')
        wrapper = next((node for node in expected if tag(node) == 'g' and node.get('transform')), None)
        require(wrapper is not None and re.fullmatch(r'scale\(0\.\d+\)', wrapper.get('transform'))
                and normalization == [{'kind': 'remove-final-uniform-paper-scale', 'previous': wrapper.get('transform')}],
                control + ': exact final uniform scale normalization')
        del wrapper.attrib['transform']
    else:
        require(row['inputName'] != 'automatic-comments', control + ': normalized adapter input absent')
    if not row['mutated']:
        require(svg_signature(expected) == svg_signature(actual),
                control + ': unchanged source SVG input')
        return
    edges = edge(expected); groups = nodes(expected)
    first = edges[0]
    label = next(node for node in labels(expected)[0].iter() if has(node, 'label') and node.get('data-id'))
    marker_id = re.search(r'#([^\)\'\"]+)', first.get('marker-start')).group(1)
    marker = next(node for node in expected.iter() if tag(node) == 'marker' and node.get('id') == marker_id)
    parents = {child: parent for parent in expected.iter() for child in parent}
    set_attribute = {
        'missing-edge-id': (first, 'data-id', None), 'duplicate-edge-id': (edges[1], 'data-id', first.get('data-id')),
        'missing-label-id': (label, 'data-id', None), 'unknown-label-id': (label, 'data-id', 'unowned-control'),
        'missing-node-id': (groups[0], 'id', None), 'duplicate-node-id': (groups[1], 'id', groups[0].get('id')),
        'marker-viewbox': (marker, 'viewBox', '0 0 18 18'), 'marker-transform': (marker, 'transform', 'translate(1,0)'),
        'marker-unknown-units': (marker, 'markerUnits', 'unknown'), 'marker-ref': (marker, 'refX', '999'),
        'middle-marker': (first, 'marker-mid', first.get('marker-start')), 'path-scale': (first, 'transform', 'scale(1.1)'),
        'unaligned-tables': (groups[0], 'transform', 'translate(0,10) ' + groups[0].get('transform')),
        'overlapping-routes': (edges[1], 'd', first.get('d')),
    }
    if control in set_attribute:
        node, name, value = set_attribute[control]
        if value is None: node.attrib.pop(name)
        else: node.set(name, value)
    elif control == 'third-relationship':
        extra = deepcopy(first); extra.set('data-id', 'extra-control-relation'); parents[first].append(extra)
    elif control == 'duplicate-label-id':
        node = next(node for node in labels(expected)[1].iter() if node.get('data-id'))
        node.set('data-id', label.get('data-id'))
    elif control == 'unknown-marker-path':
        next(node for node in marker.iter() if tag(node) == 'path').set('d', 'M0,0 L100,100')
    elif control in ('relative-route', 'backtracking-route', 'vertical-tangent'):
        numbers = lambda value: [float(number) for number in re.findall(r'[-+]?(?:\d*\.\d+|\d+)(?:e[-+]?\d+)?', value, re.I)]
        values = numbers(first.get('d')); a, b = values[:2], values[-2:]
        current = edge(actual)[0].get('d'); observed = numbers(current)
        if control == 'relative-route':
            wanted = a + [b[0] - a[0], b[1] - a[1]]; commands = ['M', 'l']
        elif control == 'backtracking-route':
            wanted = a + [b[0] + 20, a[1]] + b; commands = ['M', 'L', 'L']
        else:
            wanted = a + [a[0], a[1] + 3, b[0], a[1] + 3]; commands = ['M', 'L', 'L']
        require(re.findall(r'[MLCQmlcq]', current) == commands and len(observed) == len(wanted)
                and all(abs(x - y) <= .001 for x, y in zip(observed, wanted)), control + ': exact path mutation')
        first.set('d', current)
    elif control == 'path-filter':
        style = lambda value: dict(part.strip().split(':', 1) for part in value.split(';') if part.strip())
        actual_style = edge(actual)[0].get('style', '')
        require({key.strip(): value.strip() for key, value in style(actual_style).items()}
                == {**{key.strip(): value.strip() for key, value in style(first.get('style', '')).items()}, 'filter': 'blur(1px)'},
                control + ': exact blur mutation')
        first.set('style', actual_style)
    elif control in ('foreign-object', 'unknown-node-child'):
        destination = expected if control == 'foreign-object' else groups[0]
        local = 'foreignObject' if control == 'foreign-object' else 'ellipse'
        destination.append(ET.Element(expected.tag.removesuffix('svg') + local))
    elif control == 'duplicate-display-title':
        titles = [next(node for group in table.iter() if has(group, 'name')
                       for node in group.iter() if tag(node) == 'text') for table in groups]
        text = ''.join(titles[0].itertext()); titles[1].clear(); titles[1].text = text
        # textContent removes children but preserves the original text attributes.
        original_title = next(node for group in nodes(ET.fromstring(original))[1].iter() if has(group, 'name')
                              for node in group.iter() if tag(node) == 'text')
        titles[1].attrib.update(original_title.attrib)
    require(svg_signature(expected) == svg_signature(actual),
            control + ': unrelated SVG input mutation')


def er_semantics(raw):
    root = ET.fromstring(raw)
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    has = lambda node, value: value in node.get('class', '').split()
    clean = lambda node: re.sub(r'\s+', '', ''.join(node.itertext()))
    tables = []
    for node in root.iter():
        if tag(node) != 'g' or not has(node, 'node'): continue
        titles = [clean(item) for item in node.iter() if tag(item) == 'g' and has(item, 'name')]
        cells = [(item.get('class'), clean(item)) for item in node.iter() if tag(item) == 'g'
                 and any(has(item, value) for value in ('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'))]
        tables.append((node.get('id'), titles, cells))
    relations = [(node.get('data-id'), node.get('marker-start'), node.get('marker-end'),
                  node.get('stroke-dasharray'), node.get('style'))
                 for node in root.iter() if tag(node) == 'path' and has(node, 'relationshipLine')]
    labels = [(node.get('data-id'), clean(node)) for group in root.iter() if has(group, 'edgeLabel')
              for node in group.iter() if has(node, 'label') and node.get('data-id')]
    markers = [svg_signature(node) for node in root.iter() if tag(node) == 'marker']
    return tables, relations, labels, markers


def check_er_parallel_controls(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_er_parallel_controls')
    path = OUT / 'er-controls' / f'parallel-controls-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'parallel ER controls', before=BASE_CORE)
    require(record['kind'] == 'parallel-er-reflow-controls'
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_er_parallel_controls.py')
            and record['measurementSHA256'] == sha256(inspector.PROBE.encode()).hexdigest(),
            'parallel ER controls: actual producer')
    modules = ('src/engines/er-reflow.ts', 'src/native-er-clearance.ts', 'src/native-er-visibility.ts',
               'src/native-er-comments.ts', 'tests/browser_er_paper_fit.ts')
    require(record['modulesSHA256'] == {name: digest(ROOT / name) for name in modules}, 'parallel ER controls: modules')
    probe = contained_file(path.parent, record['probeFile'], 'parallel ER controls probe')
    require(digest(probe) == record['probeSHA256'], 'parallel ER controls: captured probe')
    with TemporaryDirectory(prefix='zugumi-parallel-probe-') as temporary:
        target = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_paper_fit.ts'), '--target=browser', '--format=iife',
                        '--outfile=' + str(target)], cwd=ROOT, check=True, capture_output=True)
        require(digest(target) == record['probeSHA256'], 'parallel ER controls: probe rebuilt from current modules')
    requests = {name: (name, name in inspector.ACCEPT) for name in inspector.SOURCES}
    requests.update({name: ('parallel-lr', False) for name in inspector.MUTATIONS})
    requests['automatic-comments'] = ('automatic-comments', True)
    requests.update({name: ('automatic-comments', False) for name in inspector.SOURCE_CONTROLS})
    inputs = {**inspector.SOURCES, 'automatic-comments': inspector.SOURCES['rounded-comments']}
    require(set(record['cases']) == set(requests) and set(record['inputs']) == set(inputs), 'parallel ER controls: full inventory')
    originals = {}
    for name, source_file in inputs.items():
        row = record['inputs'][name]
        require(row['sourceFile'] == source_file and row['sourceSHA256'] == digest(ROOT / source_file), name + ': source bytes')
        file = contained_file(path.parent, row['svgFile'], name)
        require(digest(file) == row['svgSHA256'], name + ': original SDK SVG bytes')
        originals[name] = file.read_text()
    source_changes = {'authored-comment-break': ('口座の識別番号', '口座の<br/>識別番号'),
        'wrong-source-comment': ('口座の識別番号', '違う口座識別番号'),
        'wrong-source-type': ('string accountIdentifier', 'int accountIdentifier'),
        'wrong-source-name': ('accountIdentifier', 'otherIdentifier'),
        'wrong-source-key': ('accountIdentifier PK', 'accountIdentifier UK'),
        'duplicate-source-table': ('LEDGER {', 'ACCOUNT {')}
    for name, (input_name, accepted) in requests.items():
        row = record['cases'][name]; source_file = inputs[input_name]
        require(row['inputName'] == input_name and row['sourceFile'] == source_file
                and row['sourceSHA256'] == digest(ROOT / source_file)
                and row['inputSVGSHA256'] == record['inputs'][input_name]['svgSHA256'], name + ': actual input')
        source = (ROOT / source_file).read_text()
        if name == 'missing-original-source': source = None
        elif name == 'missing-source-row': source = re.sub(r'^.*organizationIdentifier.*\n', '', source, flags=re.M, count=1)
        elif name in source_changes: source = source.replace(*source_changes[name], 1)
        require(row['originalSource'] == source, name + ': exact source comparison input')
        texts = {}
        for phase in ('before', 'after'):
            file = contained_file(path.parent, row[phase]['svgFile'], name)
            require(digest(file) == row[phase]['svgSHA256'], name + ': actual ' + phase + ' SVG')
            texts[phase] = file.read_text()
        validate_parallel_control_input(originals[input_name], texts['before'], row, name)
        require(row['accepted'] is accepted and row['expectedAccepted'] is accepted, name + ': expected admission/refusal')
        require(row['mutated'] is (name in inspector.MUTATIONS or name in inspector.SOURCE_CONTROLS), name + ': mutation exercised')
        if accepted:
            require(texts['before'] != texts['after'] and not row['unchanged'], name + ': positive layout unchanged')
            require(er_semantics(texts['before']) == er_semantics(texts['after']), name + ': text/relation/marker meaning changed')
        else:
            require(texts['before'] == texts['after'] and row['unchanged'] and row['contentRestored'] and row['viewportUnchanged'],
                    name + ': refused mutation not byte-for-byte restored')
        require(row['trips'] == (1 if name == 'late-measurement-rollback' else 0), name + ': rollback control was not exercised')
    accepted = sum(value[1] for value in requests.values())
    require(record['accepted'] == accepted and record['refused'] == len(requests) - accepted, 'parallel ER controls: actual totals')
    return {'conditions': len(requests), 'accepted': accepted, 'refused': len(requests) - accepted,
            'recordSHA256': digest(path)}


def validate_theme_svg(raw, row, label):
    """Reconcile actual saved rule paint, shape coordinates and complete text."""
    root = ET.fromstring(raw)
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    parents = {child: parent for parent in root.iter() for child in parent}
    def ancestors(node):
        while node is not None:
            yield node
            node = parents.get(node)
    outside_defs = lambda node: not any(tag(value) == 'defs' for value in ancestors(node))
    def computed(node, name, default=None):
        for value in ancestors(node):
            declarations = {key.strip(): val.strip() for key, val in
                (part.split(':', 1) for part in value.get('style', '').split(';') if ':' in part)}
            if name in declarations: return declarations[name]
            if name in value.attrib: return value.get(name)
        return default
    shapes = [node for node in root.iter() if tag(node) in ('rect', 'path', 'line', 'polyline', 'polygon', 'circle', 'ellipse') and outside_defs(node)]
    attributes = ('x', 'y', 'x1', 'x2', 'y1', 'y2', 'cx', 'cy', 'r', 'rx', 'ry', 'width', 'height',
                  'd', 'points', 'transform', 'stroke-dasharray', 'marker-start', 'marker-end')
    actual = [dict(tag=tag(node), role=node.get('class'), values={name: re.sub(r'url\(#[^)]+\)', 'url(#marker)', node.get(name))
            for name in attributes if name in node.attrib}) for node in shapes]
    require(actual == row['geometry'], label + ': actual shape geometry/marker references')
    texts = [''.join(node.itertext()) for node in root.iter() if tag(node) == 'text' and outside_defs(node)]
    require(texts == row['text'], label + ': actual saved text')
    for axis in ('width', 'height'):
        require(root.get(axis, '').endswith('pt')
                and abs(float(root.get(axis)[:-2]) - row['placement'][axis + 'Pt']) < .001,
                label + ': physical SVG size')
    activations = [node for node in shapes if tag(node) == 'rect' and node.get('class', '').startswith('activation')]
    actual_activations = [dict(**{'class': node.get('class')}, stroke=computed(node, 'stroke'), fill=computed(node, 'fill'),
        width=computed(node, 'stroke-width'), x=node.get('x'), y=node.get('y'), height=node.get('height')) for node in activations]
    require(actual_activations == row['activations'], label + ': actual activation paint/geometry')
    require([computed(node, 'fill') for node in shapes if tag(node) == 'rect' and 'rect' in node.get('class', '').split()]
            == row['semanticFills'], label + ': actual authored highlight paint')
    rules = {computed(node, 'stroke', 'none') for node in shapes if node.get('data-zg-rule')}
    require(sorted(rules) == sorted(row['ruleColors']), label + ': actual painted rule colours')


def check_sequence_theme_contract(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_theme_contract')
    path = OUT / 'sequence' / f'theme-contract-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence theme contract', strict=True, before=BASE_CORE)
    require(record['release'] == RELEASE
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_theme_contract.py')
            and record['moduleSHA256'] == digest(ROOT / 'src/native-theme.ts')
            and record['measurementSHA256'] == sha256(inspector.RENDER.encode()).hexdigest(),
            'sequence theme: current generator/module/measurements')
    require(record['sourceFile'] == 'tests/fixtures/sequence-theme-activations.mmd'
            and record['sourceSHA256'] == digest(ROOT / record['sourceFile'])
            and record['externalThemeSHA256'] == digest(ROOT / 'fixtures/themes/shiokaze.json'),
            'sequence theme: actual source and external theme')
    expected = {f'{theme}-{paper}-{fit}': (theme, paper, fit) for theme in inspector.THEMES
                for paper in PAPERS for fit in ('auto', 'fixed')}
    require(len(expected) == 32 and set(record['cases']) == set(expected), 'sequence theme: complete eight-theme 32 condition inventory')
    for key, (theme, paper, fit) in expected.items():
        pair = record['cases'][key]
        require(pair['theme'] == theme and pair['paper'] == paper and pair['fit'] == fit and 'failure' not in pair,
                key + ': exact strict theme condition')
        inspector.validate_pair(pair, key)
        require(pair['beforeStrict']['version'] == BASE_RELEASE and pair['beforeRendered']['version'] == BASE_RELEASE
                and pair['afterStrict']['version'] == RELEASE, key + ': actual executed release')
        for phase in ('beforeStrict', 'beforeRendered', 'afterStrict'):
            row = pair[phase]
            require(row['request'] == dict(mode='view' if phase == 'beforeRendered' else 'proof',
                    allowThemeDifferences=['colors.rule'] if phase == 'beforeRendered' else [],
                    paper=paper, paperFit=fit), key + ': exact strict/diagnostic request')
            require(row['requestedTheme']['id'] == theme
                    and {'colors.ink', 'colors.rule'} <= set(row['requestedTheme']['requiredProperties']),
                    key + ': requested theme and required rules')
        require(pair['beforeStrict']['requestedTheme'] == pair['beforeRendered']['requestedTheme']
                == pair['afterStrict']['requestedTheme'] and pair['beforeRendered']['theme'] == pair['afterStrict']['theme'],
                key + ': same requested and resolved theme across versions')
        require('svgFile' not in pair['beforeStrict'], key + ': refused original must have no invented SVG')
        for phase in ('beforeRendered', 'afterStrict'):
            row = pair[phase]
            file = contained_file(path.parent, row['svgFile'], key)
            require(digest(file) == row['svgSHA256'], key + ': actual saved strict theme drawing')
            validate_theme_svg(file.read_text(), row, key + ' ' + phase)
    return {'themes': len(inspector.THEMES), 'conditions': len(expected), 'strictRecoveries': len(expected),
            'nestedActivationsPerCondition': 2, 'recordSHA256': digest(path)}


def check_er_spacing_delivery(engine, core):
    from base64 import b64decode
    from make_development_reader import portable
    from verify_er_spacing import spacing_metrics, spacing_failures, relation_bindings
    sys.path.insert(0, str(ROOT / 'tests'))
    from inspect_saved_er_paper_fit import compare_measurements
    inspector = import_module('inspect_er_spacing_delivery')
    path = OUT / 'er' / f'delivery-spacing-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'ER spacing delivery', strict=True)
    require(record['release'] == RELEASE and record['kind'] == 'final-portable-er-spacing-repaint'
            and record['passed'] is True and record['failures'] == [], 'ER spacing delivery: current outcome')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_er_spacing_delivery.py')
            and record['probeFile'] == 'tests/browser_er_visibility.js'
            and record['probeSHA256'] == digest(ROOT / record['probeFile'])
            and record['helperSHA256'] == {name: digest(ROOT / name) for name in inspector.HELPERS}
            and record['spacingMeasurementSHA256'] == sha256(inspector.SPACING.encode()).hexdigest()
            and record['tableMeasurementSHA256'] == sha256(inspector.TABLES.encode()).hexdigest()
            and record['minimumHorizontalClearancePt'] == 1.2, 'ER spacing delivery: actual observers and clearance contract')
    require(record['readerPath'] == 'evidence/rc23/index.html' and record['readerSHA256'] == digest(OUT / 'index.html')
            and record['caseReportPath'] == 'evidence/rc23/cases/current-chromium.json'
            and record['caseReportSHA256'] == digest(OUT / 'cases/current-chromium.json'),
            'ER spacing delivery: current reader/proof bytes')
    originals = {row['id']: row for row in read(OUT / 'cases/current-chromium.json')['cases']}
    targets = tuple((name, paper) for name in ('er-visible-parallel-lr', 'er-spacing-attributes-rl', 'er-spacing-comments-lr') for paper in PAPERS)
    require(inspector.TARGETS == targets and list(record['cases']) == [name + '-' + paper for name, paper in targets],
            'ER spacing delivery: exact final image conditions')
    minima = {}; repaint = {}; fonts_checked = 0
    for name, paper in targets:
        key = name + '-' + paper; row = record['cases'][key]
        source = originals[name]; item = source['papers'][paper]
        original = OUT / 'cases/current-svg' / item['svgFile']
        artwork = OUT / 'figures' / (key + '.svg')
        source_file = 'fixtures/' + ('er-visibility-cases' if name == 'er-visible-parallel-lr' else 'er-spacing-cases') + '/' + name + '.mmd'
        require(item['ok'] and row['id'] == name and row['paper'] == paper and row['sourceFile'] == source_file
                and row['sourceSHA256'] == source['sourceSHA256'] == digest(ROOT / source_file)
                and row['rawSVGPath'] == original.relative_to(ROOT).as_posix()
                and row['rawSVGSHA256'] == item['svgSHA256'] == digest(original)
                and row['inputSVGPath'] == artwork.relative_to(ROOT).as_posix()
                and row['svgFile'] == '../figures/' + artwork.name
                and row['inputSVGSHA256'] == row['svgSHA256'] == digest(artwork), key + ': delivered figure identity')
        require(row['request'] == dict(paper=paper, paperFit='auto', nativeOrientation='preserve')
                and row['ownRouteMustClear'] is False, key + ': actual final paper/fit request')
        text = artwork.read_text()
        require(text == portable(original.read_text()), key + ': exact portable output from current proof')
        geometry.validate_saved_drawing(original.read_text(), text, item['svgSHA256'], row['svgSHA256'], key)
        fonts = [b64decode(value, validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', text)]
        require(fonts and row['embeddedFonts'] == [dict(bytes=len(font), sha256=sha256(font).hexdigest()) for font in fonts],
                key + ': actual embedded font bytes')
        families = re.findall(r'@font-face\{font-family:"([^"]+)"', text)
        require(len(families) == len(fonts) and row['loadedFonts']
                and all(value['status'] == 'loaded' for value in row['loadedFonts'])
                and {value['family'].strip('"\'') for value in row['loadedFonts']} == set(families), key + ': actual loaded embedded fonts')
        fonts_checked += len(fonts)
        observed = {**row, 'edges': [dict(id=route['edgeId']) for route in row['visibility']['routes']]}
        visibility.validate_visibility_observation(observed, key, clear=True)
        visibility.validate_visibility_svg(text, observed, key)
        visibility.validate_pixel_proof(path, observed, key, clear=True)
        visibility.validate_parallel_association(observed, key, clear=True)
        repaint[key] = visibility.validate_image_repaint(path, observed, key, text)
        require(not er_cell_issues(row, key) and not er_cell_issues(row['reopened'], key), key + ': final row association')
        for field in ('tables', 'captions'):
            compare_measurements(row[field], row['reopened'][field], key + ' reopened ' + field)
        before, after = spacing_metrics(row['spacing'], key), spacing_metrics(row['reopened']['spacing'], key)
        require(not spacing_failures(row['spacing']) and not spacing_failures(row['reopened']['spacing']), key + ': delivered physical clearance')
        require(len(before) == len(after) and all(all(a[k] == b[k] for k in ('table', 'row', 'kind', 'text'))
                and max(abs(a[k] - b[k]) for k in ('leftPt', 'rightPt')) < .05 for a, b in zip(before, after)),
                key + ': delivered reload spacing/ownership')
        require(relation_bindings(row['spacing']) == relation_bindings(row['reopened']['spacing']), key + ': delivered relation endpoints')
        minima[key] = min(min(value['leftPt'], value['rightPt']) for value in after)
    return {'conditions': len(targets), 'embeddedFontsChecked': fonts_checked, 'imageRepaints': len(targets),
            'identityImagePairs': len(targets), 'markerImagePairs': len(targets), 'minimumClearancePt': minima,
            'inlineImageDifferentPixels': repaint, 'recordSHA256': digest(path)}


def validate_sequence_control_svg(original, control, mode, label):
    require(mode in ('identity', 'ink', 'caption'), label + ': unknown repaint control')
    first, second = ET.fromstring(original), ET.fromstring(control)
    actual_nodes = list(second.iter()); expected_nodes = list(first.iter())
    require(len(actual_nodes) == len(expected_nodes), label + ': control changed SVG inventory')
    for expected, actual in zip(expected_nodes, actual_nodes):
        tag = expected.tag.rsplit('}', 1)[-1]; classes = expected.get('class', '').split()
        ink = ((tag == 'line' and 'actor-line' in classes)
               or (tag == 'rect' and expected.get('class', '').startswith('activation'))
               or (tag in ('line', 'path') and {'messageLine0', 'messageLine1'}.intersection(classes)))
        caption = tag == 'text' and bool({'loopText', 'sectionTitle'}.intersection(classes))
        if (mode == 'ink' and ink) or (mode == 'caption' and caption):
            style = lambda text: {key.strip(): value.strip() for key, value in
                (part.split(':', 1) for part in text.split(';') if ':' in part)}
            require(style(actual.get('style', '')) == {**style(expected.get('style', '')), 'visibility': 'hidden !important'},
                    label + ': control changed paint beyond visibility')
            expected.set('style', actual.get('style'))
    require(svg_signature(first) == svg_signature(second),
            label + ': image control changed unrelated geometry, text or paint')


def validate_sequence_pixels(path, row, raw, label):
    from PIL import Image, ImageChops
    scene = row['visibility']; proof = row['imagePixelProof']
    root = ET.fromstring(raw)
    vb = [float(value) for value in root.get('viewBox').split()]
    visibility._near(scene['viewBox'], dict(zip(('x', 'y', 'width', 'height'), vb)), label + ': actual SVG viewport')
    captions = [node for node in root.iter() if node.tag.rsplit('}', 1)[-1] == 'text'
                and {'loopText', 'sectionTitle'}.intersection(node.get('class', '').split())]
    require(len(captions) == len(scene['captions']) and scene['svgUnchanged'] is True, label + ': complete readonly caption observation')
    for index, (node, observed) in enumerate(zip(captions, scene['captions'])):
        text = ''.join(node.itertext())
        require(observed['index'] == index and observed['text'] == text, label + ': actual caption text/index')
        require([(item['index'], item['char']) for item in observed['chars']]
                == [(i, char) for i, char in enumerate(text) if not char.isspace() and char != '\u200b'],
                label + ': complete painted character inventory')
    probe = dict(identifierRows=[dict(box=value['box']) for value in scene['captions']],
                 activationBoxes=scene['activationBoxes'], messageBoxes=scene['messageBoxes'])
    require(identifier_contacts(probe, label) == scene['captionContacts'], label + ': recomputed final caption contacts')
    require(proof['threshold'] == 8 and set(proof['controls']) == {'identity', 'ink', 'caption'}, label + ': exact image control contract')
    def picture(relative, checksum):
        file = contained_file(path.parent, relative, label)
        require(digest(file) == checksum, label + ': actual PNG bytes')
        return Image.open(file).convert('RGB')
    normal = picture(proof['normal'], proof['normalSHA256'])
    require(list(normal.size) == proof['size'] and normal.width == 1200, label + ': actual image dimensions')
    paintings = {}
    for mode, item in proof['controls'].items():
        file = contained_file(path.parent, item['path'], label)
        require(digest(file) == item['sha256'], label + ': actual control SVG bytes')
        validate_sequence_control_svg(raw, file.read_text(), mode, label + ' ' + mode)
        paintings[mode] = picture(item['png'], item['pngSHA256'])
        require(paintings[mode].size == normal.size, label + ': consistent image viewport')
    difference = lambda a, b: sum(max(pixel) >= 8 for pixel in ImageChops.difference(a, b).get_flattened_data())
    identity = proof['identity']; identity_control = proof['controls']['identity']
    require(identity == dict(path=identity_control['png'], sha256=identity_control['pngSHA256'],
                differentPixels=difference(normal, paintings['identity'])) and identity['differentPixels'] == 0,
            label + ': actual identity repaint pixels')
    projection = proof['projection']
    require(projection['width'] == 1200 and finite(projection['height']) and projection['height'] > 0
            and abs(normal.height - projection['height']) <= 1, label + ': image projection dimensions')
    scale = min(projection['width'] / vb[2], projection['height'] / vb[3])
    matrix = [scale, 0, 0, scale, (projection['width'] - scale * vb[2]) / 2 - scale * vb[0],
              (projection['height'] - scale * vb[3]) / 2 - scale * vb[1]]
    visibility._near(projection['matrix'], matrix, label + ': independently computed image projection')
    expected = []
    for caption in scene['captions']:
        for glyph in caption['chars']:
            box = glyph['box']; visibility._box(box, label)
            x = scale * box['x'] + matrix[4]; y = scale * box['y'] + matrix[5]
            region = [max(0, floor(x)), max(0, floor(y)), min(normal.width, ceil(x + scale * box['width'])),
                      min(normal.height, ceil(y + scale * box['height']))]
            require(region[2] > region[0] and region[3] > region[1], label + ': glyph outside delivered image')
            expected.append(dict(captionIndex=caption['index'], charIndex=glyph['index'], char=glyph['char'], roi=region,
                inkHiddenPixels=difference(normal.crop(region), paintings['ink'].crop(region)),
                captionHiddenPixels=difference(normal.crop(region), paintings['caption'].crop(region))))
    require(proof['glyphs'] == expected and expected and all(item['captionHiddenPixels'] > 0 for item in expected),
            label + ': actual glyph removal positive controls')
    if row['requiresClear']:
        require(not scene['captionContacts'] and all(item['inkHiddenPixels'] == 0 for item in expected),
                label + ': delivered condition touches lifeline, activation or message ink')
    else:
        require(any(item['inkHiddenPixels'] > 0 for item in expected), label + ': unchanged limitation is not observable')
    return len(expected)


def check_sequence_identifiers_delivery(engine, core):
    from base64 import b64decode
    from make_development_reader import portable
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_identifiers_delivery')
    path = OUT / 'sequence' / f'delivery-identifiers-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence delivery', strict=True)
    require(record['release'] == RELEASE and record['kind'] == 'final-portable-sequence-repaint'
            and record['passed'] is True and record['failures'] == [], 'sequence delivery: complete current capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_identifiers_delivery.py')
            and record['measurementSHA256'] == sha256(('\n'.join((inspector.LOAD_FONTS, inspector.MEASURE, inspector.VARIANTS))).encode()).hexdigest(),
            'sequence delivery: actual measurement sources')
    helpers = ('scripts/browser_env.py', 'scripts/make_development_reader.py', 'scripts/make_compact_labels_reader.py',
               'tests/inspect_native_label_readability.py', 'tests/browser_native_readability.ts')
    require(record['helperSHA256'] == {name: digest(ROOT / name) for name in helpers}, 'sequence delivery: actual transitive helpers')
    require(record['readerPath'] == 'evidence/rc23/index.html' and record['readerSHA256'] == digest(OUT / 'index.html')
            and record['caseReportPath'] == 'evidence/rc23/cases/current-chromium.json'
            and record['caseReportSHA256'] == digest(OUT / 'cases/current-chromium.json'), 'sequence delivery: actual reader/proof')
    originals = {row['id']: row for row in read(OUT / 'cases/current-chromium.json')['cases']}
    targets = tuple((name, paper) for name in ('seq-clearance-critical-both-six', 'seq-identifier-acronym-both') for paper in PAPERS)
    require(inspector.TARGETS == targets and list(record['cases']) == [name + '-' + paper for name, paper in targets],
            'sequence delivery: exact final image conditions')
    glyphs = {}; known = []
    for name, paper in targets:
        key = name + '-' + paper; row = record['cases'][key]; source = originals[name]; item = source['papers'][paper]
        original = OUT / 'cases/current-svg' / item['svgFile']; artwork = OUT / 'figures' / (key + '.svg')
        source_file = 'fixtures/' + ('sequence-clearance-cases' if name == 'seq-clearance-critical-both-six' else 'sequence-identifier-cases') + '/' + name + '.mmd'
        require(item['ok'] and row['id'] == name and row['paper'] == paper and row['sourceFile'] == source_file
                and row['sourceSHA256'] == source['sourceSHA256'] == digest(ROOT / source_file)
                and row['rawSVGPath'] == original.relative_to(ROOT).as_posix()
                and row['rawSVGSHA256'] == item['svgSHA256'] == digest(original)
                and row['inputSVGPath'] == artwork.relative_to(ROOT).as_posix()
                and row['svgFile'] == '../figures/' + artwork.name
                and row['inputSVGSHA256'] == row['svgSHA256'] == digest(artwork), key + ': actual final source/figure')
        require(row['requiresClear'] is (name == 'seq-identifier-acronym-both')
                and row['request'] == dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'), key + ': condition contract')
        raw = artwork.read_text()
        require(raw == portable(original.read_text()), key + ': portable conversion of current saved proof')
        geometry.validate_saved_drawing(original.read_text(), raw, item['svgSHA256'], row['svgSHA256'], key)
        require(row['sourceAudit'] == item['profile']['readability'], key + ': final SVG independently recomputed readability')
        fonts = [b64decode(value, validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', raw)]
        require(fonts and row['embeddedFonts'] == [dict(bytes=len(value), sha256=sha256(value).hexdigest()) for value in fonts], key + ': embedded font bytes')
        families = set(re.findall(r'@font-face\{font-family:"([^"]+)"', raw))
        require(row['loadedFonts'] and all(value['status'] == 'loaded' for value in row['loadedFonts'])
                and {value['family'].strip('"\'') for value in row['loadedFonts']} == families, key + ': loaded embedded font families')
        inspector.check_case(row)
        glyphs[key] = validate_sequence_pixels(path, row, raw, key)
        if not row['requiresClear']: known.append(key)
    return {'conditions': len(targets), 'imageRepaints': len(targets), 'identityImagePairs': len(targets),
            'glyphRegions': glyphs, 'knownNarrowLaneControls': known, 'recordSHA256': digest(path)}


def verify(previous_archive, runtime):
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC23 verifier called for another release')
    archived, old_catalogues, checks = baseline(previous_archive)
    bundles = bundle_hashes(); core = bundles['dist/zugumi.js']
    checks['implementationScope'] = check_implementation_scope(previous_archive, archived)
    checks['currentBuild'] = check_current_build()
    full_catalogues = {}
    for engine in ENGINES:
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine]); full_catalogues[engine] = full
        checks[engine] = {'catalogue': catalogue, 'savedReadability': check_saved_readability(engine, core, full),
            'erPaperFit': check_er(engine, core), 'savedErPaperFit': check_saved_er(engine, core),
            'erSpacing': validate_er_spacing(OUT / 'er' / f'er-spacing-{engine}.json', core, engine),
            'erParallelControls': check_er_parallel_controls(engine, core),
            'erDeliveredSpacing': check_er_spacing_delivery(engine, core),
            'sequenceIdentifiers': check_sequence_identifiers(engine, core),
            'sequenceThemeContract': check_sequence_theme_contract(engine, core),
            'sequenceDeliveredIdentifiers': check_sequence_identifiers_delivery(engine, core),
            'performance': check_timing(engine), 'compactLabelsPerformance': check_compact_labels_timing(engine),
            'reader': check_reader(engine, core, full)}
    checks['crossBrowserOutcomesMatch'] = checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes']
    checks['crossBrowserCatalogue'] = check_cross_browser_catalogue(full_catalogues)
    printed = check_printed(core, full_catalogues['chromium']); runtime_record = check_runtime(runtime)
    unit = unit_results(); python_count = python_checks()
    target = OUT / 'verification.json'
    folders = ('src', 'scripts', 'tests', 'engineering', 'fixtures', 'evidence/rc10/systems', 'distribution')
    result = {'release': RELEASE, 'unit': unit, 'pythonTests': python_count, 'guideLinksChecked': check_current_guide_links(),
        'browserChecks': checks, 'runtimeSHA256': runtime_record['runtimeSHA256'], 'runtime': runtime_record,
        'engineeringBooks': {paper: book['sha256'] for paper, book in printed['books'].items()}, 'printed': printed,
        'manuscripts': check_manuscripts(), 'bundleSHA256': bundles, 'comparisonSHA256': comparison_hashes(),
        'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
        'evidenceSHA256': file_manifest(OUT, target),
        'reviewFilesSHA256': {folder + '/' + name: value for folder in folders for name, value in file_manifest(ROOT / folder).items()},
        'historicalEvidence': 'RC1–RC22 evidence and historical verifiers are byte-bound to the original RC22 source archive. The shared current reader font may add glyphs while preserving every historical glyph and license. RC23 comparisons execute actual RC22/current bundles; historical guard receipts are not reported as current execution.',
        'physicalPrinterChecked': False, 'macOSWKWebViewChecked': False}
    write_json(target, result)
    print(RELEASE, unit, 'Python tests', python_count)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    arguments = parser.parse_args()
    verify(arguments.previous, arguments.runtime)
