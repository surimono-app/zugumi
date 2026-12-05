"""Reconcile RC27 recoveries with immutable RC26 and delivered file bytes.

Historical verifiers and receipts remain unchanged. Reusable validators bind
actual SVG geometry, source text and image pixels; release-specific inventories
and diagnostic allowances are declared here.
"""
import argparse
from base64 import b64decode
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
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
from verify_candidate import unit_results
from verify_rc5 import file_manifest, python_checks
import verify_rc24 as legacy
from verify_rc24 import (
    geometry, native, typography, visibility, require, digest, read, finite,
    contained_file, validate_source_history, validate_receipt,
    validate_catalogue_svg, validate_declared_page, validate_pdf_page,
    saved_native, validate_font_history, svg_signature, svg_snapshot,
    identifier_contacts, validate_theme_svg, check_cross_browser_catalogue,
    compare_sequence_semantics, canonical_svg_signature,
    validate_sequence_ink, validate_message_ink, validate_catalogue_history,
    validate_height_plan, validate_height_observation,
    validate_layout_pixels, validate_character_mapping,
)

def digest(path):
    # Large source archives need not be held in memory to bind their bytes.
    checksum = sha256()
    with Path(path).open('rb') as source:
        while chunk := source.read(1024 * 1024):
            checksum.update(chunk)
    return checksum.hexdigest()


OUT = ROOT / 'evidence/rc27'
RELEASE = '0.1.0-rc.27'
BASE_RELEASE = '0.1.0-rc.26'
BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
BASE_ARCHIVE = '4f848aa45715b2e2adeea2b532849122b36c5f3d88af78b3315a9c058e0bc2d5'
BASE_VERIFICATION = '84a221884d40f59623d273e081d613708c9c89070f9f3061cf4a9f1b9e2aba5c'
PIXEL_REFERENCE_RELEASE = '0.1.0-rc.24'
PIXEL_REFERENCE_CORE = 'ec92918701ca731203cb5f86b5308ca46ed3442aeb4cf9055f5b01704194b782'
PIXEL_REFERENCE_OUT = ROOT / 'evidence/rc24'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
MESSAGE_CASES = ('seq-message-middle-active', 'seq-message-crossing-return', 'seq-message-tight-control')
NEW_CASES = ('seq-self-active-short', 'seq-self-active-markers', 'seq-self-tight-control')
NEW_CASE_FOLDERS = ('sequence-self-cases',)
MESSAGE_CONTROL_RELEASE = '0.1.0-rc.25'
MESSAGE_CONTROL_CORE = 'ce5cf93d57fb49aac0b29d34aff58817b01a96e30ee29af8beb5a787c22317fb'
READER_BASELINES = (
    'seq-opt-two-short',
    'seq-clearance-critical-both-six', 'seq-clearance-critical-long-six',
    'seq-clearance-authored-active-six', 'seq-identifier-nested-active',
    'seq-identifier-authored-blank', 'seq-identifier-unbroken-control',
    'seq-lane-japanese-control', 'seq-height-par-branches',
    'seq-height-authored-blank', 'seq-height-self-message',
    'seq-height-nested-activation', 'seq-height-authored-two-blanks',
    *MESSAGE_CASES, 'seq-height-self-markers', *NEW_CASES,
)
RECOVERY_POLICY = {}
MUTABLE_SOURCE_MODULES = {
    'src/index.ts', 'src/standard-diagram.ts', 'src/native-sequence-self-clearance.ts',
    'src/native-sequence-message-clearance.ts',
}


@contextmanager
def legacy_context():
    """Bind only reusable checks, restore their module even after failure.

    The verifier runs sequentially. No historical output is rewritten, no
    import alias is replaced, and pure SVG validators need no rebinding.
    """
    bindings = {name: globals()[name] for name in (
        'OUT', 'RELEASE', 'BASE_RELEASE', 'BASE_CORE', 'BASE_ARCHIVE',
        'BASE_VERIFICATION', 'RECOVERY_POLICY', 'MUTABLE_SOURCE_MODULES')}
    previous = {name: getattr(legacy, name) for name in bindings}
    try:
        for name, value in bindings.items():
            setattr(legacy, name, value)
        yield
    finally:
        for name, value in previous.items():
            setattr(legacy, name, value)


def reusable(name, *arguments):
    allowed = {'check_current_build', 'check_saved_readability', 'check_runtime',
               'check_timing',
               'check_sequence_lanes_direct', 'check_implementation_scope'}
    require(name in allowed, 'Unreviewed historical checker binding: ' + name)
    with legacy_context():
        return getattr(legacy, name)(*arguments)


def check_current_guide_links(root=ROOT):
    """Only this invocation's final output may be absent before verification."""
    root = root.resolve()
    pending = root / 'evidence/rc27/verification.json'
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


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC26 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC26 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'baseline: archive CRC')
        verification = archive.read('zugumi/evidence/rc26/verification.json')
        require(sha256(verification).hexdigest() == BASE_VERIFICATION, 'baseline: actual RC26 verification')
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
            if not match or int(match.group(1)) > 26 or name.endswith('/') or relative == shared_font:
                continue
            raw = archive.read(name)
            require((ROOT / relative).read_bytes() == raw, 'baseline: historical evidence changed: ' + relative)
            preserved[relative] = sha256(raw).hexdigest()
        current = {'evidence/' + name for name in file_manifest(ROOT / 'evidence')
                   if (match := re.match(r'rc([0-9]+)/', name)) and int(match.group(1)) <= 26
                   and 'evidence/' + name != shared_font}
        require(current == set(preserved), 'baseline: historical evidence inventory changed')
        require('scripts/verify_rc26.py' in verifiers, 'baseline: original verifier missing')
        font = validate_font_history(archive.read('zugumi/' + shared_font).decode(), (ROOT / shared_font).read_text())
        catalogues = {engine: json.loads(archive.read('zugumi/evidence/rc26/development-' + engine + '.json')) for engine in ENGINES}
        require(all(value['coreSHA256'] == BASE_CORE for value in catalogues.values()), 'baseline: catalogue core')
    return record, catalogues, {'previousArchiveSHA256': BASE_ARCHIVE, 'previousVerificationSHA256': BASE_VERIFICATION,
        'previousCoreSHA256': BASE_CORE, 'preservedEvidenceFiles': len(preserved), 'preservedVerifiersSHA256': verifiers,
        'sharedReaderFont': font}


def check_catalogue(engine, core, previous):
    path = OUT / f'development-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'catalogue ' + engine, strict=True)
    require(record['version'] == RELEASE and record['mode'] == 'proof' and record['theme'] == 'sumikei', 'catalogue: release/proof/theme')
    specs = {row['id']: row for row in documents()}
    additions = validate_source_history(record['cases'], previous['cases'], 'catalogue ' + engine)
    diagnostic_recoveries = validate_catalogue_history(record['cases'], previous['cases'], 'catalogue ' + engine, policy=RECOVERY_POLICY)
    expected_additions = {row['id'] for folder in NEW_CASE_FOLDERS
                          for row in read(ROOT / 'fixtures' / folder / 'manifest.json')['cases']}
    require(expected_additions == set(NEW_CASES)
            and len(previous['cases']) == 357 and len(specs) == 357 + len(NEW_CASES)
            and set(additions) == expected_additions,
            'catalogue: complete original 357 and exactly the declared new manuscript inventory')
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


def validate_reader_viewer(report, payload, assets, label):
    """Bind modal behavior observations to every delivered image and PDF."""
    name = 'seq-message-middle-active'
    expected_views = {(1440, 16), (390, 16), (320, 32)}
    rows = report['viewer']
    require(len(rows) == len(expected_views)
            and {(row['width'], row['fontPx']) for row in rows} == expected_views,
            label + ': enlarged viewer viewport inventory')
    variants = []
    for release, group in (('RC27', 'papers'), ('RC26', 'baselineFigures')):
        for paper in ('A5', 'A4'):
            image = payload[name][group][paper]['image']
            pdf = 'paper-' + paper + '.pdf'
            require(image in assets and pdf in assets, label + ': enlarged viewer asset missing')
            variants.append(dict(release=release, paper=paper, image=image, sha256=assets[image],
                                 pdf=pdf, pdfSHA256=assets[pdf]))
    for row in rows:
        require(row['id'] == name and row['variants'] == variants,
                label + ': enlarged viewer release, paper and actual saved asset bytes')
        require(finite(row['horizontalOverflow']) and 0 <= row['horizontalOverflow'] <= 1
                and row['missingGlyphs'] == [], label + ': enlarged viewer width and Japanese glyphs')
        require(all(row[field] is True for field in ('enlargement', 'escapeCloses', 'focusRestored',
                                                    'searchPreserved', 'paperPreserved')),
                label + ': enlarged viewer did not restore the filtered list')
    standalone = next(key for key, item in payload.items() if not item['baselineFigures'])
    diagnosed = 'seq-height-authored-branches'
    diagnostic = payload[diagnosed]['papers']['A5']
    require(diagnostic['image'] in assets and diagnostic['diagnostics'],
            label + ': actual diagnosed image and visible diagnostic inventory')
    require(report['viewerUnavailableBaseline'] == standalone,
            label + ': missing old drawing branch')
    require(report['viewerDiagnosis'] == dict(id=diagnosed, paper='A5', image=diagnostic['image'],
                imageSHA256=assets[diagnostic['image']], diagnostics=diagnostic['diagnostics'], visible=True),
            label + ': existing diagnostic must accompany its actual current image')
    require(report['viewerNoImageControl'] == dict(id=diagnosed, paper='A5', synthetic=True,
                imageHidden=True, diagnosticVisible=True, svgHidden=True, zoomDisabled=True, restored=True),
            label + ': image-less control must be explicit and restore the actual payload')
    baseline_id = 'seq-clearance-critical-long-six'
    baseline_diagnostic = payload[baseline_id]['baselineFigures']['A4']
    require(baseline_diagnostic['image'] in assets and baseline_diagnostic['diagnostics'],
            label + ': actual RC26 diagnosed image and diagnostic inventory')
    require(report['viewerBaselineDiagnosis'] == dict(id=baseline_id, paper='A4', image=baseline_diagnostic['image'],
                imageSHA256=assets[baseline_diagnostic['image']], diagnostics=baseline_diagnostic['diagnostics'], visible=True),
            label + ': actual RC26 diagnostic must accompany its baseline image')
    return dict(viewports=len(rows), comparedVariants=sum(len(row['variants']) for row in rows),
                enlargedAndRestored=True, unavailableBaseline=standalone, diagnosedManuscript=diagnosed,
                diagnosedImageRetained=True, baselineDiagnosedImageRetained=True, noImageControlRestored=True)


def check_reader(engine, core, development):
    from make_sequence_self_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    old_names = [row['id'] for row in read(ROOT / 'evidence/rc26/cases/current-chromium.json')['cases']]
    require(len(old_names) == 28 and names == old_names + list(NEW_CASES)
            and BASELINE_CASES == READER_BASELINES,
            'reader: exact original twenty-eight, declared additions and comparison sources')
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_self_reader.py'),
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
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC26 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC26 request')
    require(len(before['cases']) == len(BASELINE_CASES) and {row['id'] for row in before['cases']} == set(BASELINE_CASES), 'reader: reported RC26 source inventory')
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
    viewer_assets = {'paper-' + paper + '.pdf' for paper in PAPERS}
    viewer_assets.update(payload['seq-message-middle-active'][group][paper]['image']
                         for group in ('papers', 'baselineFigures') for paper in PAPERS)
    viewer_assets.add(payload['seq-height-authored-branches']['papers']['A5']['image'])
    viewer_assets.add(payload['seq-clearance-critical-long-six']['baselineFigures']['A4']['image'])
    viewer = validate_reader_viewer(report, payload,
        {name: digest(contained_file(OUT, name, 'reader viewer')) for name in viewer_assets}, 'reader')
    return {'manuscripts': len(specs), 'responsiveViews': len(views), 'baselineSources': len(BASELINE_CASES),
            'baselineViews': len(comparisons), 'diagnosedBaselineViews':len(diagnosed_comparisons),
            'selectedLabelMeasurements': len(views) * 2, 'viewer': viewer, 'recordSHA256': digest(path)}


def check_manuscripts():
    from make_sequence_self_reader import BASELINE_CASES, manuscripts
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
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC26': spec['id'] in BASELINE_CASES},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}


def check_printed(core, full_catalogue):
    import fitz
    from make_sequence_self_reader import manuscripts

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
    require(all(name in sources and isinstance(note, str) and bool(note.strip()) for name, note in notes.items()),
            'PDF: invalid declared limitation note')
    totals = {}
    for paper, book in report['books'].items():
        expected_path = 'evidence/rc27/paper-' + paper + '.pdf'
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
                    require(re.sub(r'\s+', '', note) in extracted,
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
            'pageErrorsCaptured': 'pageErrors' in report, 'printedLimitationNotePages': len(notes) * len(PAPERS),
            'physicalPrinterChecked': False}


def check_sequence_theme_contract(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_rc27_theme')
    path = OUT / 'sequence' / f'theme-contract-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence theme contract', strict=True, before=BASE_CORE)
    modules = ('native-theme.ts', 'standard-diagram.ts', 'native-sequence-caption-columns.ts', 'native-sequence-height.ts')
    require(record['release'] == RELEASE
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_rc27_theme.py')
            and record['moduleSHA256'] == {name:digest(ROOT/'src'/name) for name in modules}
            and record['measurementSHA256'] == sha256(inspector.RENDER.encode()).hexdigest(),
            'sequence theme: current generator/modules/measurements')
    previous = read(ROOT / 'evidence/rc26/sequence' / f'theme-contract-{engine}.json')
    require(record['sourceFile'] == previous['sourceFile'] == 'tests/fixtures/sequence-theme-activations.mmd'
            and record['sourceSHA256'] == previous['sourceSHA256'] == digest(ROOT / record['sourceFile'])
            and record['externalThemeSHA256'] == previous['externalThemeSHA256'] == digest(ROOT / 'fixtures/themes/shiokaze.json'),
            'sequence theme: unchanged actual source and external theme')
    themes = ('sumikei', 'shoseki', 'chohyo', 'aizuri', 'wakaba', 'benigara', 'senmei', 'shiokaze')
    require(inspector.THEMES == themes, 'sequence theme: explicit theme inventory changed')
    expected = {f'{theme}-{paper}-{fit}': (theme, paper, fit) for theme in themes
                for paper in PAPERS for fit in ('auto', 'fixed')}
    require(set(record['cases']) == set(expected), 'sequence theme: complete eight-theme 32 condition inventory')
    for key, (theme, paper, fit) in expected.items():
        pair = record['cases'][key]
        require(pair['theme'] == theme and pair['paper'] == paper and pair['fit'] == fit
                and set(pair) == {'theme','paper','fit','beforeStrict','afterStrict'}, key + ': exact strict theme condition')
        inspector.validate_pair(pair, key)
        require(pair['beforeStrict']['version'] == BASE_RELEASE and pair['afterStrict']['version'] == RELEASE,
                key + ': actual executed releases')
        raw = {}
        for phase in ('beforeStrict', 'afterStrict'):
            row = pair[phase]
            require(row['request'] == dict(mode='proof', allowThemeDifferences=[], paper=paper, paperFit=fit),
                    key + ': exact strict request')
            require(row['requestedTheme']['id'] == theme
                    and {'colors.ink','colors.rule'} <= set(row['requestedTheme']['requiredProperties']),
                    key + ': requested theme and required rules')
            file = contained_file(path.parent, row['svgFile'], key)
            require(digest(file) == row['svgSHA256'], key + ': actual saved strict drawing')
            raw[phase] = file.read_text()
            validate_theme_svg(raw[phase], row, key + ' ' + phase)
        require(pair['beforeStrict']['requestedTheme'] == pair['afterStrict']['requestedTheme']
                and pair['beforeStrict']['theme'] == pair['afterStrict']['theme'],
                key + ': same requested and resolved theme across versions')
        compare_sequence_semantics(raw['beforeStrict'],raw['afterStrict'],key)
    return {'themes':len(themes),'conditions':len(expected),'strictRetentions':len(expected),
            'nestedActivationsPerCondition':2,'recordSHA256':digest(path)}


def check_sequence_recovery(engine, core):
    sys.path.insert(0,str(ROOT/'tests'))
    inspector=import_module('inspect_sequence_rc27_comparison')
    path=OUT/'sequence'/f'sequence-refinement-{engine}.json'
    record=read(path)
    validate_receipt(record,core,engine,'sequence layout',before=BASE_CORE)
    require(record['version']==RELEASE and record['quick'] is False and record['failures']==[],
            'sequence layout: complete current release capture')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_rc27_comparison.py')
            and record['measurementSHA256']==sha256(('\n'.join((inspector.MEASURE,inspector.EXTRA,inspector.STRUCTURE,inspector.INK))).encode()).hexdigest(),
            'sequence layout: actual producer and observations')
    dependencies=('tests/inspect_sequence_identifiers.py','tests/inspect_sequence_density.py','tests/inspect_sequence_columns.py',
        'tests/inspect_native_refinements.py','tests/inspect_sequence_fragments.py','tests/inspect_sequence_clearance.py',
        'tests/inspect_native_label_readability.py','tests/browser_native_readability.ts','scripts/browser_env.py')
    require(record['measurementModulesSHA256']=={name:digest(ROOT/name) for name in dependencies},
            'sequence layout: actual transitive measurement sources')
    modules=('native-sequence-caption-columns.ts','native-sequence-identifier.ts','native-sequence-caption.ts',
             'native-sequence-caption-lane.ts','native-sequence-caption-ink.ts','native-sequence-height.ts',
             'native-sequence-caption-messages.ts','native-sequence-reading.ts','native-sequence-message-clearance.ts',
             'native-paper.ts','standard-diagram.ts','native-sequence-self-clearance.ts')
    require(record['moduleSHA256']=={name:digest(ROOT/'src'/name) for name in modules},
            'sequence layout: actual implementation modules')
    specs={row['id']:row for row in inspector.manuscripts()}
    expected={name+'-'+paper:(spec,paper) for name,spec in specs.items() for paper in PAPERS}
    new_ids={row['id'] for folder in NEW_CASE_FOLDERS
             for row in read(ROOT/'fixtures'/folder/'manifest.json')['cases']}
    require(new_ids==set(NEW_CASES) and len(specs)==76+len(NEW_CASES) and new_ids<=set(specs) and set(record['cases'])==set(expected)
            and set(record['fixed'])==set(specs) and set(record['savedAudits'])==set(expected),
            'sequence layout: complete current sources and paper conditions, fixed and saved inventories')
    require(set(record['themes'])=={'sumikei','shoseki','chohyo','shiokaze'},'sequence layout: exact theme comparisons')
    external=read(ROOT/'fixtures/themes/shiokaze.json')
    failures=[];improvements=[];retained=[];applied=[];height_applied=[]
    for section in ('cases','fixed','themes'):
        for key,pair in record[section].items():
            require(set(pair)=={'before','after'},key+': comparison inventory')
            spec,paper=expected[key] if section=='cases' else (specs[key],'A5') if section=='fixed' else (specs['seq-clearance-critical-both-six'],'A5')
            fit='fixed' if section=='fixed' else 'auto'
            theme=(external if key=='shiokaze' else key) if section=='themes' else 'sumikei'
            drawings={};contacts={};message_contacts={}
            for phase,row in pair.items():
                label=key+' '+phase
                require(row['sourcePath']==spec['path'] and row['release']==(BASE_RELEASE if phase=='before' else RELEASE)
                        and row['request']==dict(paper=paper,paperFit=fit,nativeOrientation='preserve',theme=theme),
                        label+': source, release and request')
                saved_native(path,row,spec['source'],label)
                raw=contained_file(path.parent,row['svgFile'],label).read_text();drawings[phase]=raw
                require(row['eventGeometry']==svg_snapshot(raw),label+': actual event geometry')
                contacts[phase]=validate_sequence_ink(row,raw,label)
                message_contacts[phase]=validate_message_ink(row,raw,label)
                require(row['identifierContacts']==identifier_contacts(row,label),label+': actual identifier contacts')
                require(row['captionContacts']==identifier_contacts({**row,'identifierRows':row['captionRows']},label),
                        label+': actual whole-caption contacts')
                nodes=list(ET.fromstring(raw).iter())
                captions=[e for e in nodes if e.tag.rsplit('}',1)[-1]=='text'
                          and {'loopText','sectionTitle'}.intersection(e.get('class','').split())]
                require([r['text'] for r in row['captionRows']]==[''.join(e.itertext()) for e in captions]
                        and row['blankRows']==[e.get('class') for e in nodes if e.tag.rsplit('}',1)[-1]=='text' and ''.join(e.itertext())=='\u200b'],
                        label+': actual complete caption and authored blank inventory')
                require(row['columns']==ET.fromstring(raw).get('data-zg-sequence-columns'),label+': actual selected column transformation')
                if phase=='after':require(not row['identifierContacts'],label+': modified identifiers touch paint')
                if 'pngFile' in row:
                    require(digest(contained_file(path.parent,row['pngFile'],label))==row['pngSHA256'],label+': actual image')
                if section=='themes':
                    require(row['allowedThemeDifferences']==[],label+': unapproved theme relaxation')
                    if key=='shiokaze':
                        require(row['strictThemeResult']['ok'] is True
                                and not any(d['code'].startswith('theme-') for d in row['strictThemeResult']['diagnostics']),
                                label+': strict external theme')
            compare_sequence_semantics(drawings['before'],drawings['after'],key)
            require(contacts['after']<=contacts['before'],key+': new condition/obstacle pair contact')
            require(message_contacts['after']<=message_contacts['before'],key+': new message/participant contact')
            inspector.pair_checks(pair['before'],pair['after'],key,failures,section=='fixed')
            if section=='cases':
                after=pair['after'];audit=after['native']['readability'];old=pair['before']['native']['readability']
                require(record['savedAudits'][key]=={'svgSHA256':after['svgSHA256'],**audit},key+': saved audit differs')
                if audit['wordSplits']<old['wordSplits']:
                    improvements.append(dict(id=key,before=old['wordSplits'],after=audit['wordSplits']))
                if audit['wordSplits'] or contacts['after']:
                    retained.append(dict(id=key,wordSplits=audit['wordSplits'],conditionContacts=len(after['allCaptionContacts']),fits=after['fits']))
                if after['columns']:applied.append(key)
                if ET.fromstring(drawings['after']).get('data-zg-sequence-height'):height_applied.append(key)
            if section=='fixed':
                require(canonical_svg_signature(drawings['before'])==canonical_svg_signature(drawings['after']),
                        key+': fixed layout changed SVG content')
    require(not failures,'sequence layout: independently rechecked pair failures '+repr(failures))
    repairs=[(name,paper) for name in ('seq-lane-japanese-control','seq-height-par-branches') for paper in PAPERS]
    repairs.extend((name,'A5') for name in ('seq-height-authored-blank','seq-height-self-message'))
    for name,paper in repairs:
        key=name+'-'+paper;before,after=(record['cases'][key][phase] for phase in ('before','after'))
        require(after['fits'] and after['native']['readability']['wordSplits']==0 and not after['allCaptionContacts']
                and after['minPaintPt']>=before['minPaintPt']-.01,key+': required paper/font/ink recovery')
    require({'seq-height-authored-blank-A5','seq-height-self-message-A5'}<=set(height_applied),
            'sequence recovery: actual height recoveries must select empty-band output')
    return dict(sources=len(specs),conditions=len(expected),fixedControls=len(specs),themes=4,savedAudits=len(expected),
                independentlyComparedMeaningPairs=len(expected)+len(specs)+4,requiredRetentions=[n+'-'+p for n,p in repairs],
                columnApplications=applied,heightApplications=height_applied,improvedWordSplits=improvements,
                retainedLimitations=retained,recordSHA256=digest(path))


def read_catalogue_javascript(path):
    text=path.read_text();prefix='globalThis.ZugumiCatalog = '
    require(text.startswith(prefix) and text.endswith(';\n'),'catalogue JS: expected data envelope')
    return json.loads(text[len(prefix):-2])


def check_entry_source_counts(catalogue, printed):
    from html import unescape
    sys.path.insert(0,str(ROOT/'tests'))
    from inspect_kit_entry import validate_entry_counts
    source=ROOT/'distribution/open-kit.html';text=source.read_text();observed={}
    ids={'catalogue':'catalogue-summary','papers':'paper-summary','reader':'paper-cases','a4':'paper-a4','a5':'paper-a5'}
    for key,id_ in ids.items():
        matches=re.findall(r'<(p|a)\b[^>]*\bid="'+id_+ r'"[^>]*>(.*?)</\1>',text,re.S)
        require(len(matches)==1,'entry source: missing/duplicate current summary '+id_)
        observed[key]=unescape(re.sub(r'<[^>]+>','',matches[0][1]))
    catalog=read_catalogue_javascript(ROOT/'comparison/catalog.js')
    documents=sum(row['id'].startswith('dev-') for row in catalog['manuscripts'])
    formats=len(catalog['diagramNames']);pages=printed['books']['A4']['pages']
    require(documents==len(catalogue['cases']) and formats==len({r['type'] for r in catalogue['cases']})==26
            and pages==printed['books']['A5']['pages'],'entry source: measured catalogue/PDF counts')
    validate_entry_counts(observed,documents=documents,formats=formats,manuscripts=pages)
    for key,target in (('reader','index.html'),('a4','paper-A4.pdf'),('a5','paper-A5.pdf')):
        match=re.search(r'<a\b[^>]*\bid="'+ids[key]+r'"[^>]*\bhref="([^"]+)"',text)
        require(match is not None and match[1]=='zugumi/evidence/rc27/'+target,'entry source: current release destination')
    return dict(documents=documents,formats=formats,manuscripts=pages,pdfPagesPerPaper=pages,visibleText=observed,
                entrySHA256=digest(source),catalogueSHA256=digest(ROOT/'comparison/catalog.js'),
                currentSourceChecked=True,extractedKitBrowserQA='Separate post-package check, not counted by this source inspection.')


def check_recovery_delivery(engine, core):
    """Recompute the image gate from actual distributed figures and PNGs."""
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_rc27_caption_delivery')
    from make_development_reader import portable
    path = OUT / 'sequence' / f'delivery-refinement-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence recovery delivery', strict=True)
    require(record['kind'] == 'final-portable-sequence-refinement'
            and record['release'] == RELEASE and record['passed'] is True
            and record['failures'] == [] and record['baselineRelease'] == PIXEL_REFERENCE_RELEASE
            and record['baselineCoreSHA256'] == PIXEL_REFERENCE_CORE,
            'sequence delivery: actual current and reference release')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_rc27_caption_delivery.py')
            and record['measurementSHA256'] == sha256((inspector.LOAD_FONTS + '\n' + inspector.MEASURE + '\n' + inspector.VARIANTS).encode()).hexdigest()
            and record['helperSHA256'] == {name: digest(ROOT / name) for name in inspector.HELPERS},
            'sequence delivery: exact producer and measurement dependencies')
    require(record['readerPath'] == 'evidence/rc27/index.html'
            and record['readerSHA256'] == digest(OUT / 'index.html')
            and record['caseReportPath'] == 'evidence/rc27/cases/current-chromium.json'
            and record['caseReportSHA256'] == digest(OUT / 'cases/current-chromium.json')
            and record['baselineReaderSHA256'] == digest(PIXEL_REFERENCE_OUT / 'index.html')
            and record['baselineCaseReportSHA256'] == digest(PIXEL_REFERENCE_OUT / 'cases/current-chromium.json'),
            'sequence delivery: exact reader and captured proof inputs')
    originals = {row['id']: row for row in read(OUT / 'cases/current-chromium.json')['cases']}
    previous = {row['id']: row for row in read(PIXEL_REFERENCE_OUT / 'cases/current-chromium.json')['cases']}
    regressions = (('seq-clearance-critical-both-six', 'A4'), ('seq-clearance-critical-both-six', 'A5'),
        ('seq-clearance-critical-long-six', 'A5'), ('seq-identifier-authored-blank', 'A4'),
        ('seq-identifier-authored-blank', 'A5'), ('seq-identifier-nested-active', 'A4'),
        ('seq-identifier-nested-active', 'A5'), ('seq-identifier-unbroken-control', 'A5'))
    recoveries = ('seq-lane-japanese-control', 'seq-height-par-branches',
                  'seq-height-authored-blank', 'seq-height-self-message',
                  'seq-height-self-markers', 'seq-height-authored-two-blanks',
                  'seq-recovery-japanese-punctuation', 'seq-recovery-japanese-mixed',
                  'seq-recovery-par-short')
    targets = regressions + tuple((name, paper) for name in recoveries for paper in PAPERS)
    control = ('seq-clearance-critical-long-six', 'A4')
    require(inspector.TARGETS == targets and inspector.BASELINE_CONTROL == control
            and list(record['cases']) == [name + '-' + paper for name, paper in targets]
            and list(record['baselineControls']) == [control[0] + '-' + control[1]],
            'sequence delivery: exact current and negative-control inventory')
    characters = validate_character_mapping(record['characterMapping'], 'delivery characters')
    glyphs = {}; controls = {}
    for clear, inventory in ((True, record['cases']), (False, record['baselineControls'])):
        for key, row in inventory.items():
            name, paper = row['id'], row['paper']
            source = (originals if clear else previous)[name]; item = source['papers'][paper]
            evidence = OUT if clear else PIXEL_REFERENCE_OUT
            original = evidence / 'cases/current-svg' / item['svgFile']
            artwork = evidence / 'figures' / (key + '.svg')
            require(key == name + '-' + paper and item['ok']
                    and row['requiresClear'] is clear
                    and row['release'] == (RELEASE if clear else PIXEL_REFERENCE_RELEASE)
                    and row['coreSHA256'] == (core if clear else PIXEL_REFERENCE_CORE)
                    and row['sourceFile'] == source['path']
                    and row['sourceSHA256'] == source['sourceSHA256'] == digest(ROOT / source['path'])
                    and row['rawSVGPath'] == original.relative_to(ROOT).as_posix()
                    and row['rawSVGSHA256'] == item['svgSHA256'] == digest(original)
                    and row['inputSVGPath'] == row['svgFile'] == artwork.relative_to(ROOT).as_posix()
                    and row['inputSVGSHA256'] == row['svgSHA256'] == digest(artwork),
                    key + ': actual current or immutable reference figure')
            require(row['request'] == dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'),
                    key + ': exact requested condition')
            raw = artwork.read_text()
            if clear:
                require(item['fits'] and not item['diagnostics'] and raw == portable(original.read_text()),
                        key + ': current recovered proof and portable bytes')
            geometry.validate_saved_drawing(original.read_text(), raw, item['svgSHA256'], row['svgSHA256'], key)
            require(row['sourceAudit'] == item['profile']['readability'], key + ': saved source audit')
            fonts = [b64decode(value, validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', raw)]
            require(fonts and row['embeddedFonts'] == [dict(bytes=len(value), sha256=sha256(value).hexdigest()) for value in fonts],
                    key + ': actual embedded font bytes')
            families = set(re.findall(r'@font-face\{font-family:"([^"]+)"', raw))
            require(row['loadedFonts'] and all(value['status'] == 'loaded' for value in row['loadedFonts'])
                    and {value['family'].strip('"\'') for value in row['loadedFonts']} == families,
                    key + ': actual loaded font families')
            inspector.check_case(row)
            (glyphs if clear else controls)[key] = validate_layout_pixels(path, row, raw, key)
    return dict(conditions=len(targets), cleanConditions=len(targets), baselineControls=len(controls),
                glyphRegions=glyphs, baselineGlyphRegions=controls, characterMapping=characters,
                pixelCentersInsideHalfOpenCharacterBox=True, visibleAntialiasFringesChecked=True,
                recordSHA256=digest(path))


def validate_ink_obstacle(original, mutated, control, label):
    """Reconstruct the one added obstacle and independently measure its overlap."""
    before, after = ET.fromstring(original), ET.fromstring(mutated)
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    original_texts = [node for node in before.iter() if tag(node) == 'text']
    index = control['captionTextIndex']
    require(type(index) is int and 0 <= index < len(original_texts), label + ': caption index')
    caption = original_texts[index]
    require(caption is next((node for node in before.iter()
                             if node.get('data-zg-sequence-caption') == 'identifier'), None),
            label + ': exact first adjusted condition')
    kind = control['kind']
    require(kind in ('text', 'note', 'hidden-note'), label + ': unknown obstacle')
    require(len(after) == len(before) + 1, label + ': extra obstacle inventory')
    obstacle = after[-1]
    after.remove(obstacle)
    require(svg_signature(before) == svg_signature(after), label + ': original SVG changed by the control')
    require(obstacle.get('data-zg-proof-obstacle') == kind
            and obstacle.attrib == control['obstacleAttributes'], label + ': actual obstacle identity/attributes')
    local = visibility._box(control['captionLocalBBox'], label + ' local caption')
    caption_box = visibility._box(control['captionBBox'], label + ' root caption')
    require(local['width'] > 0 and local['height'] > 0, label + ': invisible test caption')
    parents = {child: parent for parent in before.iter() for child in parent}
    def transform(element):
        ancestry = []
        while element is not before:
            ancestry.append(element); element = parents[element]
        matrix = [1, 0, 0, 1, 0, 0]
        for element in reversed(ancestry):
            matrix = visibility._mul(matrix, visibility._svg_transform(element.get('transform', ''), label))
        return matrix
    def frame_owner(element):
        while element is not None:
            if element.get('data-et') == 'control-structure':
                return element
            element = parents.get(element)
        return None
    frame = frame_owner(caption)
    require(frame is not None, label + ': selected condition has no frame')
    groups = []; current = []
    for element in frame.iter():
        if (tag(element) != 'text' or frame_owner(element) is not frame
                or not {'loopText', 'sectionTitle'}.intersection(element.get('class', '').split())):
            continue
        if ''.join(element.itertext()).lstrip().startswith('[') and current:
            groups.append(current); current = []
        current.append(element)
    if current:
        groups.append(current)
    matches = [group for group in groups if caption in group]
    require(len(matches) == 1, label + ': ambiguous condition group')
    group = matches[0]; expected_indices = [original_texts.index(element) for element in group]
    require(control['captionTextIndices'] == expected_indices and group[0] is caption
            and all(element.get('data-zg-sequence-caption') == 'identifier' for element in group)
            and len(control['captionGroup']) == len(group), label + ': incomplete actual condition group')
    for element, text_index, observed in zip(group, expected_indices, control['captionGroup']):
        require(observed['textIndex'] == text_index and observed['text'] == ''.join(element.itertext()),
                label + ': actual group row identity/text')
        # These controls use simple middle-anchored, horizontal condition rows.
        # Bind platform boxes to their saved anchor and alphabetic baseline:
        # moving every reported box and the note together must not move the
        # unchanged source text. Font-relative bounds also reject a fabricated
        # box enlarged merely to contain the original anchor.
        box = visibility._box(observed['localBBox'], label + ' actual caption box')
        font = element.get('font-size', '')
        require(element.get('text-anchor') == 'middle' and not list(element)
                and re.fullmatch(r'(?:\d+(?:\.\d*)?|\.\d+)px', font) is not None
                and all(element.get(name) is None for name in ('dx', 'dy', 'rotate', 'textLength', 'lengthAdjust')),
                label + ': unmeasured caption anchor or font geometry')
        x, baseline, size = float(element.get('x')), float(element.get('y')), float(font[:-2])
        require(all(finite(value) for value in (x, baseline, size)) and size > 0
                and 0 < box['width'] <= len(observed['text']) * size * 2
                and size / 2 <= box['height'] <= size * 2.5,
                label + ': caption box is incompatible with its actual font and text')
        require(abs(box['x'] + box['width'] / 2 - x) <= size / 8
                and size / 2 <= baseline - box['y'] <= size * 2
                and 0 <= box['y'] + box['height'] - baseline <= size / 2,
                label + ': caption box differs from its actual SVG anchor/baseline')
        visibility._near(transform(element), observed['matrix'], label + ': actual group row transform')
        visibility._near(visibility._mapped_box(observed['localBBox'], observed['matrix'], label),
                         observed['rootBBox'], label + ': actual group row bounds')
    first = control['captionGroup'][0]
    require(first['textIndex'] == index and first['localBBox'] == local
            and first['rootBBox'] == caption_box and first['matrix'] == control['captionMatrix'],
            label + ': obstacle anchor is not the first condition row')
    matrix = transform(caption)
    visibility._near(matrix, control['captionMatrix'], label + ' actual caption transform')
    visibility._near(visibility._mapped_box(local, matrix, label), caption_box,
                     label + ' caption local-to-root bounds')
    if kind == 'text':
        expected = deepcopy(caption)
        expected.attrib.pop('data-zg-sequence-caption', None)
        expected.set('class', 'messageText'); expected.set('data-zg-proof-obstacle', kind)
        expected[:] = []; expected.text = 'CONTROL'
        require(svg_signature(obstacle) == svg_signature(expected), label + ': added message text is not the declared clone')
    else:
        require(tag(obstacle) == 'rect' and not list(obstacle) and not obstacle.text
                and set(obstacle.attrib) == {'x', 'y', 'width', 'height', 'class', 'style', 'data-zg-proof-obstacle'}
                and obstacle.get('class') == 'note', label + ': unknown note content')
        values = {name: float(obstacle.get(name)) for name in ('x', 'y', 'width', 'height')}
        expected = dict(x=local['x'] + local['width'] / 3, y=local['y'] + local['height'] / 3,
                        width=local['width'] / 3, height=local['height'] / 3)
        visibility._near(values, expected, label + ': note is not in the intended middle third')
        style = dict(tuple(part.strip() for part in declaration.split(':', 1))
                     for declaration in obstacle.get('style').split(';') if declaration.strip())
        require(style == ({'fill': 'black', 'stroke': 'none', 'display': 'none'}
                          if kind == 'hidden-note' else {'fill': 'black', 'stroke': 'none'}),
                label + ': unexpected note paint/display')
        require(visibility._overlap(caption_box, values), label + ': inserted note does not cross the actual condition')
        visibility._near(control['obstacleBBox'], dict(x=0, y=0, width=0, height=0)
                         if kind == 'hidden-note' else values, label + ': actual note box')
    obstacle_box = visibility._box(control['obstacleBBox'], label + ' obstacle')
    visible = kind != 'hidden-note'
    require((control['obstacleDisplay'] != 'none') is visible,
            label + ': computed obstacle display differs from the control')
    require(visibility._overlap(caption_box, obstacle_box) is visible,
            label + ': visible obstacle intersection was not actually present')
    require(control['originalClear'] is True and control['legacyInkClear'] is True
            and control['allInkClear'] is (not visible) and control['unchangedAfterRemoval'] is True,
            label + ': failed known contrast or control did not restore the source')
    return dict(kind=kind, visible=visible, independentlyConfirmedOverlap=visible,
                originalRestored=True)


def check_recovery_controls(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_recovery_controls')
    path = OUT / 'sequence' / f'recovery-controls-{engine}.json'; record = read(path)
    validate_receipt(record, core, engine, 'caption extra-space controls', strict=True)
    require(record['kind'] == 'sequence-caption-all-ink-controls'
            and record['passed'] is True and record['failures'] == [],
            'caption extra-space controls: failed capture')
    modules = ('src/native-sequence-caption.ts', 'src/native-sequence-caption-ink.ts',
               'src/native-sequence-caption-lane.ts', 'src/native-sequence-caption-columns.ts',
               'tests/browser_sequence_lanes.ts', 'tests/inspect_sequence_lanes.py', 'scripts/browser_env.py')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_recovery_controls.py')
            and record['measurementSHA256'] == sha256((inspector.MEASURE + '\n' + inspector.CONTROL).encode()).hexdigest()
            and record['moduleSHA256'] == {name: digest(ROOT / name) for name in modules},
            'caption extra-space controls: actual implementation and observation sources')
    probe = contained_file(path.parent, record['probeFile'], 'caption extra-space controls probe')
    require(digest(probe) == record['probeSHA256'], 'caption extra-space controls: saved probe bytes')
    with TemporaryDirectory(prefix='zugumi-rc27-caption-ink-probe-') as tmp:
        rebuilt = Path(tmp) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_lanes.ts'), '--target', 'browser',
                        '--outfile', str(rebuilt)], check=True, capture_output=True, cwd=ROOT)
        require(digest(rebuilt) == record['probeSHA256'], 'caption extra-space controls: probe is not current source')
    targets = (('seq-lane-japanese-control', 'sequence-lane-cases'),
               ('seq-height-par-branches', 'sequence-height-cases'))
    require(set(record['cases']) == {name for name, folder in targets},
            'caption extra-space controls: complete two-source inventory')
    checked = {}
    for name, folder in targets:
        row = record['cases'][name]; source = ROOT / 'fixtures' / folder / (name + '.mmd')
        require(row['sourcePath'] == source.relative_to(ROOT).as_posix() and row['sourceSHA256'] == digest(source)
                and row['release'] == RELEASE
                and row['request'] == dict(paper='A5', paperFit='auto', nativeOrientation='preserve', theme='sumikei')
                and type(row['considered']) is int and 1 <= row['considered'] <= 4,
                name + ': actual current source, release and bounded request')
        original = contained_file(path.parent, row['originalSVGFile'], name)
        require(digest(original) == row['originalSVGSHA256'], name + ': actual original drawing')
        require([control['kind'] for control in row['controls']] == ['text', 'note', 'hidden-note'],
                name + ': exact obstacle control inventory')
        for control in row['controls']:
            label = name + '-' + control['kind']
            altered = contained_file(path.parent, control['svgFile'], label)
            require(digest(altered) == control['svgSHA256'], label + ': actual modified drawing')
            checked[label] = validate_ink_obstacle(original.read_text(), altered.read_text(), control, label)
    return dict(conditions=len(checked), visibleRefusals=4, hiddenAcceptances=2,
                independentlyReconstructedControls=checked, recordSHA256=digest(path))


def validate_height_geometry(row, before, after, label):
    bg,ag=row['beforeGeometry'],row['afterGeometry']
    first,before_shapes=validate_height_observation(bg,before,label+' before',numeric=row['applied'])
    second,after_shapes=validate_height_observation(ag,after,label+' after',numeric=row['applied'])
    if not row['applied']:
        require(before==after and row['plan'] is None and row['unchanged'] and row['contentRestored'] and row['viewportUnchanged'],
                label+': refusal did not restore original SVG bytes')
        return dict(applied=False)
    vb=[float(v) for v in first.get('viewBox').split()];va=[float(v) for v in second.get('viewBox').split()]
    plan=row['plan'];mapping=validate_height_plan(plan,vb,va,label)
    require(row['idempotent'] is True and row['unchanged'] is False and second.get('data-zg-sequence-height')=='empty-bands',
            label+': actual one-time compaction')
    paper=row['paper'];scale=min(paper['plannedScale'],paper['widthPt']/(vb[2]*.75))
    require(abs(plan['requestedHeight']-(paper['heightPt']/(scale*.75)-.1))<.0001,label+': requested physical height')
    require(len(before_shapes)==len(after_shapes) and bg['markers']==ag['markers'],label+': paint/arrow inventory changed')
    finite_number=lambda text:float(re.sub(r'px$','',str(text)))
    fonts=[finite_number(x['style']['fontSize'])*x['matrix']['d'] for x in bg['shapes'] if x['tag']=='text']
    require(fonts and abs(plan['minimumGap']-max(4,min(fonts)/2))<.0001,label+': gap is tied to actual smallest text')
    authored = validate_authored_caption_blocks(row['source'], before, bg, ag, label)
    bands=list(authored['bands']);rigid=0;stretch=0
    marker_by_id={m['attributes']['id']:m for m in bg['markers']}
    for index,(element,new_element,item,new) in enumerate(zip(before_shapes,after_shapes,bg['shapes'],ag['shapes'])):
        attrs=item['attributes'];tag=item['tag'];cls=attrs.get('class','');box=item['box'];m=item['matrix'];style=item['style']
        vertical=(tag=='line' and attrs.get('x1')==attrs.get('x2') and ('actor-line' in cls.split() or cls=='loopLine'))
        span=tag=='rect' and (cls.startswith('activation') or attrs.get('data-zg-role')=='paper')
        moving=vertical or span;stretch+=int(moving);rigid+=int(not moving)
        require(item['style']==new['style'] and item['text']==new['text'],label+': text or computed paint changed')
        require(max(abs(m[k]-new['matrix'][k]) for k in ('a','b','c','d','e'))<.0002,label+': font/shape scale or X changed')
        expected=dict(x=box['x'],y=mapping(box['y']),width=box['width'],
                      height=mapping(box['y']+box['height'])-mapping(box['y']) if moving else box['height'])
        if index in authored['blankOffsets'] and box['width']==0 and box['height']==0:
            expected['y']=box['y']+authored['blankOffsets'][index]
        require(max(abs(new['box'][k]-expected[k]) for k in expected)<.05,label+': shape does not follow the common Y map')
        allowed={'y1','y2'} if vertical else {'y','height'} if span else {'transform'}
        require({k:v for k,v in attrs.items() if k not in allowed}=={k:v for k,v in new['attributes'].items() if k not in allowed},
                label+': changed shape attributes beyond vertical placement')
        for key in allowed:element.attrib.pop(key,None);new_element.attrib.pop(key,None)
        stroke=0 if style['stroke']=='none' else finite_number(style['strokeWidth'])
        join=finite_number(style['strokeMiterlimit']) if style['strokeLinejoin']=='miter' else 1
        pad=max(1,stroke*max(1,join)/2)
        if not moving:
            for attr in ('marker-start','marker-mid','marker-end'):
                value=attrs.get(attr)
                if not value or value=='none':continue
                reference=re.fullmatch(r'url\(#([^\s)]+)\)',value)
                require(reference is not None and reference[1] in marker_by_id,label+': unknown marker reference')
                marker=marker_by_id[reference[1]];ma=marker['attributes'];refy=float(ma['refY'])
                require(ma.get('markerUnits','strokeWidth') in ('userSpaceOnUse','strokeWidth') and 'viewBox' not in ma,
                        label+': unmeasured marker coordinate system')
                units=1 if ma.get('markerUnits')=='userSpaceOnUse' else stroke
                for child in marker['children']:
                    cb=child['localBox'];cs=child['style'];csw=0 if cs['stroke']=='none' else finite_number(cs['strokeWidth'])
                    cm=finite_number(cs['strokeMiterlimit']) if cs['strokeLinejoin']=='miter' else 1
                    spread=csw*max(1,cm)/2
                    if tag=='path' and attrs.get('data-et')=='message':
                        refx=float(ma['refX'])
                        radius=max(((abs(x-refx)+spread)**2+(abs(y-refy)+spread)**2)**.5 for x in (cb['x'],cb['x']+cb['width']) for y in (cb['y'],cb['y']+cb['height']))
                    else:
                        radius=max(abs(cb['y']-refy),abs(cb['y']+cb['height']-refy))+spread
                    pad=max(pad,radius*units)
            if attrs.get('data-zg-sequence-blank')=='normalized':
                require(item['text']=='\u200b' and index in authored['blankOffsets'],
                        label+': unbound normalized blank row')
            else:
                bands.append((box['y']-pad*m['d'],box['y']+box['height']+pad*m['d']))
        elif attrs.get('data-zg-role')!='paper':
            for y in (box['y'],box['y']+box['height']):
                if y-pad*m['d']>=vb[1] and y+pad*m['d']<=vb[1]+vb[3]:bands.append((y-pad*m['d'],y+pad*m['d']))
    for cut in plan['cuts']:
        require(all(cut['end']<=top+.0002 or cut['start']>=bottom-.0002 for top,bottom in bands),
                label+': an allegedly empty cut intersects text, marker or semantic cap ink')
    for key in ('viewBox','data-zg-sequence-height'):first.attrib.pop(key,None);second.attrib.pop(key,None)
    require(svg_signature(first)==svg_signature(second),label+': non-geometric SVG content changed')
    compare_sequence_semantics(before,after,label)
    return dict(applied=True,rigidShapes=rigid,verticalSpans=stretch,protectedBands=len(bands),cuts=len(plan['cuts']),
                removedHeight=plan['beforeHeight']-plan['afterHeight'],limited=plan['limited'],
                authoredCaptionBlocks=authored['count'],authoredBlankRows=len(authored['blankOffsets']))


def validate_authored_caption_blocks(source, raw, before, after, label):
    """Preserve every authored line's baseline, including zero-ink blank rows.

    This observer reconstructs source-defined blocks from saved SVG text. It
    never imports the layout adapter's band construction or parser.
    """
    requested = []
    for match in re.finditer(r'^\s*(?:loop|alt|else|opt|par|and|critical|option|break)\s+([^\n]+)', source, re.M):
        if re.search(r'<br\s*/?>', match[1], re.I):
            requested.append(re.split(r'<br\s*/?>', match[1], flags=re.I))
    if not requested:
        return dict(count=0, bands=[], blankOffsets={})
    root = ET.fromstring(raw)
    parents = {child: parent for parent in root.iter() for child in parent}
    tag = lambda e: e.tag.rsplit('}', 1)[-1]
    def owned(element):
        while element is not None:
            if element.get('data-et') == 'control-structure':
                return element
            element = parents.get(element)
        return None
    def definition(element):
        while element is not None:
            if tag(element) in ('defs', 'marker'):
                return True
            element = parents.get(element)
        return False
    shapes = [e for e in root.iter() if tag(e) in ('text', 'rect', 'line', 'path', 'polygon', 'polyline', 'circle', 'ellipse', 'foreignObject') and not definition(e)]
    indices = {element: index for index, element in enumerate(shapes)}
    groups = []
    for frame in [e for e in root.iter() if e.get('data-et') == 'control-structure']:
        current = []
        for element in frame.iter():
            if tag(element) != 'text' or not {'loopText', 'sectionTitle'}.intersection(element.get('class', '').split()) or owned(element) is not frame:
                continue
            value = ''.join(element.itertext())
            if value.lstrip().startswith('[') and current:
                groups.append(current); current = []
            current.append(indices[element])
        if current:
            groups.append(current)
    normalize = lambda value: re.sub(r'\s+', '', value.replace('\u200b', ''))
    remaining = list(groups); bands = []; blanks = {}; matched = 0
    for lines in requested:
        expected = normalize(''.join(lines))
        options = []
        for group in remaining:
            values = [before['shapes'][index]['text'] for index in group]
            combined = ''.join(values)
            if combined.startswith('[') and combined.endswith(']') and normalize(combined[1:-1]) == expected:
                options.append(group)
        require(options, label + ': authored condition block missing from actual SVG')
        group = options[0]; remaining.remove(group); matched += 1
        before_rows = [before['shapes'][index] for index in group]
        after_rows = [after['shapes'][index] for index in group]
        expected_blanks = sum(not line.strip() for line in lines)
        require(sum(row['text'] == '\u200b' for row in before_rows) == expected_blanks,
                label + ': authored empty-row count changed before transformation')
        def baseline(row):
            y = float(row['attributes']['y']); matrix = row['matrix']
            require(finite(y), label + ': authored baseline is nonfinite')
            return y * matrix['d'] + matrix['f']
        delta = baseline(after_rows[0]) - baseline(before_rows[0])
        for index, old, new in zip(group, before_rows, after_rows):
            require(old['text'] == new['text']
                    and abs((baseline(new) - baseline(old)) - delta) < .0002,
                    label + ': authored line spacing or blank baseline changed')
            if old['text'] == '\u200b':
                blanks[index] = delta
        visible = [row for row in before_rows if row['box']['height'] > 0]
        require(visible, label + ': authored block has no visible rows')
        top = min(row['box']['y'] for row in visible)
        bottom = max(row['box']['y'] + row['box']['height'] for row in visible)
        bands.append((top, bottom))
    return dict(count=matched, bands=bands, blankOffsets=blanks)


def check_recovery_timing(engine):
    from benchmark_sequence_refinement import CASES
    from verify_typography_timing import check
    expected = (
        ('sequence', 'sequence-message-cases', 'seq-message-middle-active'),
        ('sequence', 'sequence-message-cases', 'seq-message-crossing-return'),
        ('sequence', 'sequence-message-cases', 'seq-message-tight-control'),
        ('sequence', 'sequence-lane-cases', 'seq-lane-japanese-control'),
        ('sequence', 'sequence-height-cases', 'seq-height-par-branches'),
        ('sequence', 'sequence-height-cases', 'seq-height-authored-blank'),
        ('sequence', 'sequence-height-cases', 'seq-height-self-message'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-authored-blank'),
    )
    require(CASES == expected, 'recovery timing: exact manuscript inventory')
    path = OUT / f'sequence-refinement-timing-{engine}.json'
    record = check(path, root=ROOT, browser=engine, baseline_core=BASE_CORE,
                   baseline_version=BASE_RELEASE, case_specs=expected,
                   producer_path='scripts/benchmark_sequence_refinement.py')
    return dict(cases=len(expected), baselineRelease=BASE_RELEASE, speedRatioIsGate=False,
                verifiedRawSamples=sum(len(row[phase]['samples']) for row in record['cases'].values()
                                       for phase in ('before', 'after')),
                recordSHA256=digest(path))


def validate_candidate_reduction(pair, label, *, before_calls, after_calls):
    """Bind an optimization claim to every raw cold and warm observation.

    Timing ratios alone are deliberately not a gate. Fewer renderer calls must
    retain the selected layout, physical size, font, text and diagnostics. The
    caller additionally compares the independently saved SVG and source.
    """
    before, after = pair['before']['samples'], pair['after']['samples']
    require(len(before) == len(after) == 4, label + ': exact cold and three warm samples')
    require(type(before_calls) is int and type(after_calls) is int
            and 1 <= after_calls <= before_calls <= 4, label + ': bounded candidate reduction')
    stable = ('fits', 'diagnostics', 'dimensions', 'smallestTextPt', 'layoutScale',
              'profile', 'textInventorySHA256')
    for old, new in zip(before, after):
        for row, expected in ((old, before_calls), (new, after_calls)):
            require(row['ok'] is True and row['sourcePreserved'] is True
                    and row['renderCalls'] == row['considered'] == expected,
                    label + ': actual successful source-preserving render counters')
            require(len(row['trials']) == expected
                    and sum(trial.get('selected') is True for trial in row['trials']) == 1,
                    label + ': complete candidate trials and one selected layout')
        require(all(old[field] == new[field] for field in stable),
                label + ': faster search changed the final visible contract')
        selected_old = next(trial for trial in old['trials'] if trial.get('selected') is True)
        selected_new = next(trial for trial in new['trials'] if trial.get('selected') is True)
        require(selected_old == selected_new, label + ': selected candidate differs')
    return dict(beforeRenderCalls=before_calls, afterRenderCalls=after_calls,
                comparedSamples=4, finalOutputContractRetained=True)


def check_candidate_search(engine):
    """Compare timing receipts with separately captured, immutable SVG files."""
    from verify_typography_timing import check
    timing_path = OUT / f'typography-timing-{engine}.json'
    timing = check(timing_path, root=ROOT, browser=engine,
                   baseline_core=BASE_CORE, baseline_version=BASE_RELEASE)
    sequence_path = OUT / 'sequence' / f'sequence-refinement-{engine}.json'
    sequence = read(sequence_path)
    checks = {}
    for name, before_calls, after_calls in (('seq-opt-two-short',1,1),('seq-notes-ten',3,3)):
        checked = validate_candidate_reduction(timing['cases'][name], name,
                                               before_calls=before_calls, after_calls=after_calls)
        pair = sequence['cases'][name + '-A5']
        raw = {}
        for phase, expected_calls in (('before', before_calls), ('after', after_calls)):
            row = pair[phase]
            saved = contained_file(sequence_path.parent, row['svgFile'], name)
            require(digest(saved) == row['svgSHA256'], name + ': actual independent drawing bytes')
            raw[phase] = saved.read_text()
            require(row['release'] == (BASE_RELEASE if phase == 'before' else RELEASE)
                    and row['native']['considered'] == expected_calls,
                    name + ': separately observed release and candidate count')
            for sample in timing['cases'][name][phase]['samples']:
                require(sample['dimensions'] == row['dimensions']
                        and sample['smallestTextPt'] == row['native']['smallestTextPt']
                        and sample['profile'] == row['native']['profile']
                        and sample['trials'] == row['native']['trials']
                        and sample['fits'] == row['fits'],
                        name + ': timing result differs from the independent SVG capture')
        require(canonical_svg_signature(raw['before']) == canonical_svg_signature(raw['after']),
                name + ': candidate pruning changed final SVG content or geometry')
        checks[name] = {**checked, 'paper':'A5', 'actualSvgContentAndGeometryRetained':True}
    return dict(conditions=len(checks), cases=checks,
                normalization='Generated SVG ID spelling only; paint, text, geometry and references remain bound.',
                timingRecordSHA256=digest(timing_path), sequenceRecordSHA256=digest(sequence_path))


def check_search_controls(engine, core):
    sys.path.insert(0,str(ROOT/'tests'));inspector=import_module('inspect_sequence_rc27_search_controls')
    path=OUT/f'sequence-search-controls-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'sequence search controls',before=BASE_CORE)
    require(record['version']==RELEASE and record['failures']==[], 'sequence search: current release and complete successful capture')
    source_path='fixtures/sequence-typography-cases/seq-opt-two-short.mmd'
    require(record['producerSHA256']==digest(ROOT/'tests/inspect_sequence_rc27_search_controls.py')
            and record['measurementSHA256']==sha256(inspector.MEASURE.encode()).hexdigest()
            and record['modulesSHA256']=={name:digest(ROOT/name) for name in
                ('scripts/benchmark_typography.py','scripts/browser_env.py','scripts/verify_rc24.py')}
            and record['sourcePath']==source_path and record['sourceSHA256']==digest(ROOT/source_path),
            'sequence search: actual producer, fixed source and measurement dependencies')
    source=(ROOT/source_path).read_text()
    small='%%{init: {"fontSize":16}}%%'
    large='%%{init: {"fontSize":32,"sequence":{"actorFontSize":32,"messageFontSize":32,"noteFontSize":32},"themeVariables":{"fontSize":"32px"}}}%%'
    expected=[dict(id='ordinary',source=source,plannedScale=1,kind='ordinary')]
    for size,directive in (('default',small),('large',large)):
        for position,changed in (('header',source.replace('sequenceDiagram','sequenceDiagram '+directive,1)),
                                 ('comment','%% author note '+directive+'\n'+source),
                                 ('end',source.rstrip()+' '+directive+'\n')):
            expected.append(dict(id='inline-'+size+'-'+position,source=changed,plannedScale=1,kind='inline'))
    expected.extend((dict(id='directive-prefix-refused',source=large+'\n'+source,plannedScale=1,kind='refused'),
                     dict(id='frontmatter-refused',source='---\nconfig:\n  fontSize: 32\n---\n'+source,plannedScale=1,kind='refused')))
    for scale in (0.5,1.25,2): expected.append(dict(id='planned-scale-'+str(scale),source=source,plannedScale=scale,kind='scale'))
    for scale in (0.5,1,2): expected.append(dict(id='large-theme-scale-'+str(scale),source=source,plannedScale=scale,
        kind='diagnosed' if scale==0.5 else 'theme',sizes=dict(nodePt=18,edgePt=16,groupPt=22)))
    seed=dict(fontSize=48,sequence=dict(actorFontSize=48,messageFontSize=48),themeCSS='text{font-size:48px!important}')
    expected.extend((dict(id='host-config-restored',source=source,plannedScale=1,kind='host',seed=seed),
                     dict(id='host-config-large-theme',source=source,plannedScale=1.25,kind='host',seed=seed,sizes=dict(nodePt=18,edgePt=16,groupPt=22))))
    require(inspector.cases()==expected and list(record['cases'])==[row['id'] for row in expected] and len(expected)==17,
            'sequence search: exact normal, override, scale, theme and restored-host control inventory')
    comparisons={};refusals=[];diagnosed=[]
    for spec in expected:
        name=spec['id'];pair=record['cases'][name]
        require(pair['kind']==spec['kind'] and pair['request']=={key:spec.get(key) for key in ('source','sizes','plannedScale','seed')}
                and pair['sourceSHA256']==sha256(spec['source'].encode()).hexdigest(),name+': actual declared source and options')
        old,new=pair['before'],pair['after']
        require(old['version']==BASE_RELEASE and new['version']==RELEASE
                and old['sourcePreserved'] is True and new['sourcePreserved'] is True
                and old['ok']==new['ok'] and old['diagnostics']==new['diagnostics'],name+': actual source/release/result retention')
        if spec['kind'] in ('refused','diagnosed'):
            require(old['ok'] is False and new['ok'] is False and all('svgFile' not in row for row in (old,new)),
                    name+': diagnostic output fabricated a successful drawing')
            calls=0 if spec['kind']=='refused' else 4
            require(old['renderCalls']==new['renderCalls']==calls,name+': changed existing refusal/search behavior')
            if spec['kind']=='diagnosed': require(any(d['code']=='paper.below-minimum' for d in new['diagnostics']),name+': missing paper diagnosis')
            (refusals if spec['kind']=='refused' else diagnosed).append(name);continue
        require(old['ok'] is True and new['ok'] is True,name+': missing successful output')
        raw={}
        for phase,row in (('before',old),('after',new)):
            saved=contained_file(path.parent,row['svgFile'],name)
            require(digest(saved)==row['svgSHA256'],name+': actual saved drawing')
            raw[phase]=saved.read_text()
            canonical=sha256(json.dumps(canonical_svg_signature(raw[phase]),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            require(row['canonicalSHA256']==canonical,name+': actual normalized SVG signature')
            require(type(row['renderCalls']) is int and row['renderCalls']==row['considered'] and 1<=row['renderCalls']<=4
                    and len(row['trials'])==row['considered'],name+': bounded actual candidate count')
            if spec['kind']=='host':
                restored=row['hostConfig']
                require(restored.get('fontSize')==seed['fontSize'] and restored.get('themeCSS')==seed['themeCSS']
                        and all(restored.get('sequence',{}).get(k)==v for k,v in seed['sequence'].items()),name+': host options not restored')
        require(canonical_svg_signature(raw['before'])==canonical_svg_signature(raw['after'])
                and all(old[field]==new[field] for field in ('dimensions','smallestTextPt','profile','textInventory','fits')),
                name+': pruned search changed final geometry, type size or text')
        if spec['kind']=='inline': require(old['trials']==new['trials'] and old['renderCalls']==new['renderCalls'],name+': inline override search pruned')
        else: require(new['renderCalls']<=old['renderCalls'],name+': search increased')
        if spec['kind']=='ordinary':require(old['renderCalls']==new['renderCalls']==1,name+': ordinary search did not reduce')
        comparisons[name]=dict(before=old['renderCalls'],after=new['renderCalls'],svgRetained=True)
    for phase in ('before','after'):
        require(record['cases']['host-config-restored'][phase]['canonicalSHA256']==record['cases']['ordinary'][phase]['canonicalSHA256'],
                'sequence search: seeded host font leaked into normal output')
    return dict(conditions=len(expected),successfulSvgComparisons=len(comparisons),preservedInlineSearches=6,
                existingRefusals=refusals,existingPaperDiagnoses=diagnosed,comparisons=comparisons,recordSHA256=digest(path))


def validate_message_dom_shift(before, after, label, *, normalize_ids=False):
    """Allow only finite X translations of actual, unchanged message text."""
    old_root, new_root = ET.fromstring(before), ET.fromstring(after)
    old_nodes, new_nodes = list(old_root.iter()), list(new_root.iter())
    require(len(old_nodes) == len(new_nodes), label + ': message transform changed DOM inventory')
    shifts = {}
    for index, (old, new) in enumerate(zip(old_nodes, new_nodes)):
        is_message = old.tag.rsplit('}', 1)[-1] == 'text' and 'messageText' in old.get('class', '').split()
        if not is_message or old.get('x') == new.get('x'):
            continue
        try:
            x, next_x = float(old.get('x')), float(new.get('x'))
        except (TypeError, ValueError) as error:
            raise ValueError(label + ': nonnumeric message X position') from error
        require(finite(x) and finite(next_x), label + ': nonfinite message X position')
        require(not list(old) and not list(new), label + ': unknown nested message rows')
        shifts[index] = next_x - x
        old.attrib.pop('x'); new.attrib.pop('x')
    signature = (lambda root: canonical_svg_signature(ET.tostring(root,encoding='unicode'))) if normalize_ids else svg_signature
    require(signature(old_root) == signature(new_root),
            label + ': changed text, font, arrow, Y position, frame or non-message content')
    return shifts


def validate_message_text_anchor(element, item, label):
    attrs, box = element.attrib, item['localBox']
    size = float(item['style']['fontSize'].removesuffix('px'))
    dy = attrs.get('dy', '0')
    require(re.fullmatch(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:em|px)?', dy) is not None,
            label + ': unsupported message baseline offset')
    offset = float(dy[:-2]) * (size if dy.endswith('em') else 1) if dy.endswith(('em','px')) else float(dy)
    vertical = float(attrs['y']) + offset
    require(attrs.get('text-anchor') == 'middle' and not list(element)
            and 0 < box['width'] <= len(item['text']) * size * 2
            and size / 2 <= box['height'] <= size * 2.5
            and abs(box['x'] + box['width'] / 2 - float(attrs['x'])) <= size / 8,
            label + ': moved text observation is not bound to its SVG anchor/font')
    if attrs.get('dominant-baseline') == 'middle':
        require(abs(box['y'] + box['height'] / 2 - vertical) <= size / 2,
                label + ': observed message middle baseline differs from its SVG')
    else:
        require(attrs.get('dominant-baseline', 'auto') in ('auto', 'alphabetic')
                and size / 2 <= vertical - box['y'] <= size * 2
                and 0 <= box['y'] + box['height'] - vertical <= size / 2,
                label + ': observed message alphabetic baseline differs from its SVG')


def validate_message_shift_geometry(row, before, after, label, *, normalize_ids=False, require_transaction=True):
    shifts = validate_message_dom_shift(before, after, label, normalize_ids=normalize_ids)
    require(bool(shifts) is row['applied'], label + ': claimed admission differs from actual changed attributes')
    if not row['applied']:
        require(before == after and row['unchanged'] is True and row['idempotent'] is None,
                label + ': refusal did not preserve exact input bytes')
        return dict(applied=False, changedRows=0)
    if require_transaction:
        require(row['unchanged'] is False and row['idempotent'] is True,
                label + ': actual one-time, nonempty message transform')
    old_root, old_shapes = validate_height_observation(row['beforeGeometry'], before, label + ' before')
    new_root, new_shapes = validate_height_observation(row['afterGeometry'], after, label + ' after')
    # Separate renderer invocations use different generated ID spellings. The
    # complete normalized DOM comparison above still binds marker shapes and
    # every reference; direct-adapter controls require byte-identical IDs too.
    if not normalize_ids:
        require(row['beforeGeometry']['markers'] == row['afterGeometry']['markers'], label + ': arrow marker paint changed')
    old_node_index = {element:index for index,element in enumerate(old_root.iter())}
    changed_shapes = {}
    shapes_before, shapes_after = row['beforeGeometry']['shapes'], row['afterGeometry']['shapes']
    for index, (element, previous, current) in enumerate(zip(old_shapes, shapes_before, shapes_after)):
        node_index = old_node_index[element]
        dx = shifts.get(node_index, 0) * previous['matrix']['a']
        require(previous['matrix'] == current['matrix'] and previous['style'] == current['style']
                and previous['text'] == current['text'], label + ': message changed matrix, type style or content')
        for key in ('x', 'y', 'width', 'height'):
            expected = previous['box'][key] + (dx if key == 'x' else 0)
            require(abs(current['box'][key] - expected) < .04,
                    label + ': observed geometry differs from saved X-only movement')
        if node_index in shifts:
            changed_shapes[index] = dx
            validate_message_text_anchor(element, previous, label)
    # The change must not move just one row of a multiline message.
    shape_index = {element:index for index,element in enumerate(old_shapes)}
    for parent in old_root.iter():
        children = list(parent)
        for index, event in enumerate(children):
            if event.get('data-et') != 'message':
                continue
            rows = []; position = index - 1
            while position >= 0 and 'messageText' in children[position].get('class', '').split():
                rows.insert(0, children[position]); position -= 1
            deltas = [changed_shapes.get(shape_index[element], 0) for element in rows]
            require(not deltas or max(deltas) - min(deltas) < .0002,
                    label + ': message rows moved by different distances')
            if any(deltas):
                edge = shapes_after[shape_index[event]]['box']
                require(event.tag.rsplit('}', 1)[-1] == 'line' and edge['height'] == 0,
                        label + ': changed label is not attached to a horizontal message')
                for element in rows:
                    bounds = shapes_after[shape_index[element]]['box']
                    require(bounds['x'] >= edge['x']-.01
                            and bounds['x']+bounds['width'] <= edge['x']+edge['width']+.01,
                            label + ': moved label extends beyond its unchanged arrow endpoints')
    parent_by_node = {child:parent for parent in old_root.iter() for child in parent}
    def own_frame(element):
        while element is not None:
            if element.get('data-et') == 'control-structure': return element
            element = parent_by_node.get(element)
        return None
    for frame in (element for element in old_root.iter() if element.get('data-et') == 'control-structure'):
        lines = [element for element in frame.iter()
                 if 'loopLine' in element.get('class','').split() and own_frame(element) is frame]
        boxes = [shapes_before[shape_index[element]]['box'] for element in lines]
        require(len(boxes) >= 4, label + ': changed drawing has an unmeasured condition frame')
        left = min(box['x'] for box in boxes); right = max(box['x']+box['width'] for box in boxes)
        top = min(box['y'] for box in boxes); bottom = max(box['y']+box['height'] for box in boxes)
        def horizontal_membership(box):
            if box['x'] >= left-.01 and box['x']+box['width'] <= right+.01: return 'inside'
            if box['x']+box['width'] <= left+.01: return 'left'
            if box['x'] >= right-.01: return 'right'
            return 'crossing'
        for index in changed_shapes:
            before_box, after_box = shapes_before[index]['box'], shapes_after[index]['box']
            if before_box['y']+before_box['height'] <= top or before_box['y'] >= bottom: continue
            require(horizontal_membership(before_box) == horizontal_membership(after_box),
                    label + ': moved message crossed its original condition-frame boundary')
    compare_sequence_semantics(before, after, label)
    # Independently check real painted primitive and text bounds. Stroke pads
    # are recomputed from the saved observer values; no producer summary of
    # contacts or moved indices is accepted.
    def ink(item):
        style, box, m = item['style'], item['box'], item['matrix']
        if style['display'] == 'none' or style['visibility'] == 'hidden' or float(style['opacity']) == 0:
            return None
        if style['fill'] == 'none' and style['stroke'] == 'none':
            return None
        stroke = 0 if style['stroke'] == 'none' else float(style['strokeWidth'].removesuffix('px'))
        orthogonal = item['tag'] == 'rect' or (item['tag'] == 'line' and (item['localBox']['width'] == 0 or item['localBox']['height'] == 0))
        join = float(style['strokeMiterlimit']) if style['strokeLinejoin'] == 'miter' and not orthogonal else 1
        pad = stroke * max(1, join) * m['a'] / 2
        return dict(left=box['x']-pad, right=box['x']+box['width']+pad,
                    top=box['y']-pad, bottom=box['y']+box['height']+pad)
    boxes = [ink(item) for item in shapes_after]
    marker_boxes = []
    markers = {item['attributes']['id']:item for item in row['afterGeometry']['markers']}
    for item in shapes_after:
        attrs, transform = item['attributes'], item['matrix']
        for key in ('marker-start','marker-end'):
            reference = attrs.get(key)
            if not reference or reference == 'none': continue
            match = re.fullmatch(r'url\(#([^\s)]+)\)', reference)
            require(match and match[1] in markers and item['tag'] == 'line',
                    label + ': unmeasured marker attached to a changed drawing')
            marker = markers[match[1]]; ma = marker['attributes']
            require(float(attrs['y1']) == float(attrs['y2']) and 'viewBox' not in ma,
                    label + ': marker coordinate system is not the measured horizontal line')
            direction = 1 if float(attrs['x2']) > float(attrs['x1']) else -1
            if key == 'marker-start' and ma.get('orient') == 'auto-start-reverse': direction *= -1
            endpoint_x = float(attrs['x1' if key == 'marker-start' else 'x2'])
            endpoint_y = float(attrs['y1'])
            units = ma.get('markerUnits','strokeWidth')
            require(units in ('userSpaceOnUse','strokeWidth'), label + ': unmeasured marker units')
            multiplier = 1 if units == 'userSpaceOnUse' else float(item['style']['strokeWidth'].removesuffix('px'))
            for child in marker['children']:
                local, style = child['localBox'], child['style']
                stroke = 0 if style['stroke'] == 'none' else float(style['strokeWidth'].removesuffix('px'))
                join = float(style['strokeMiterlimit']) if style['strokeLinejoin'] == 'miter' else 1
                pad = stroke * max(1,join) / 2
                points = [(endpoint_x + direction * (x-float(ma['refX'])) * multiplier,
                           endpoint_y + direction * (y-float(ma['refY'])) * multiplier)
                          for x in (local['x']-pad,local['x']+local['width']+pad)
                          for y in (local['y']-pad,local['y']+local['height']+pad)]
                xs = [x*transform['a']+transform['e'] for x,_ in points]
                ys = [y*transform['d']+transform['f'] for _,y in points]
                marker_boxes.append(dict(left=min(xs),right=max(xs),top=min(ys),bottom=max(ys)))
    checked = 0
    for index in changed_shapes:
        box = boxes[index]
        require(box is not None, label + ': changed message text is invisible')
        for other, obstacle in enumerate(boxes):
            if other == index or obstacle is None or old_shapes[other].get('data-zg-role') == 'paper':
                continue
            overlap = (box['left'] < obstacle['right']-.01 and box['right'] > obstacle['left']+.01
                       and box['top'] < obstacle['bottom']-.01 and box['bottom'] > obstacle['top']+.01)
            require(not overlap, label + ': moved message overlaps independently observed paint')
            checked += 1
        for obstacle in marker_boxes:
            overlap = (box['left'] < obstacle['right']-.01 and box['right'] > obstacle['left']+.01
                       and box['top'] < obstacle['bottom']-.01 and box['bottom'] > obstacle['top']+.01)
            require(not overlap, label + ': moved message overlaps an arrowhead')
            checked += 1
    return dict(applied=True, changedRows=len(changed_shapes), independentPaintPairs=checked,
                sourceAndSvgMeaningRetained=True, onlyMessageXChanged=True)


def validate_message_control_input(original, original_source, before, row, label):
    root = ET.fromstring(original); nodes = list(root.iter())
    has = lambda element, cls: cls in element.get('class', '').split()
    messages = [element for element in nodes if element.get('data-et') == 'message']
    first = next(element for element in nodes if has(element, 'messageText'))
    message = messages[0]
    reference = re.fullmatch(r'url\(#([^\s)]+)\)', message.get('marker-end'))
    marker = next(element for element in nodes if element.get('id') == reference[1])
    source, kind = original_source, row['alteration']
    if kind == 'source-body': source = source.replace(': inspect', ': altered', 1)
    elif kind == 'source-endpoint': source = source.replace('P1->>P3: inspect', 'P1->>P2: inspect', 1)
    elif kind == 'source-order':
        lines = source.split('\n'); a = lines.index('P1->>P3: inspect'); b = lines.index('P3-->>P1: inspected')
        lines[a], lines[b] = lines[b], lines[a]; source = '\n'.join(lines)
    elif kind == 'duplicate-message-id': messages[1].set('data-id', message.get('data-id'))
    elif kind == 'unknown-marker': message.set('marker-end', 'url(#unresolved-proof-marker)')
    elif kind == 'marker-viewbox': marker.set('viewBox', '0 0 12 12')
    elif kind == 'marker-transform': marker[0].set('transform', 'rotate(1)')
    elif kind == 'foreign-object': root.append(ET.Element('{http://www.w3.org/2000/svg}foreignObject', {'width':'20','height':'20'}))
    elif kind == 'rotate-label': first.set('transform', 'rotate(1)')
    elif kind == 'nonuniform-label': first.set('transform', 'scale(1,0.9)')
    elif kind == 'nonfinite-coordinate': first.set('x', 'NaN')
    require(row['source'] == source and row['originalSource'] == original_source
            and svg_signature(root) == svg_signature(ET.fromstring(before)),
            label + ': actual input does not match the declared controlled mutation')


def check_message_controls(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_message_controls')
    path = OUT / 'message-controls' / f'message-controls-{engine}.json'; record = read(path)
    validate_receipt(record, core, engine, 'message direct controls', strict=True, before=MESSAGE_CONTROL_CORE)
    require(record['kind'] == 'sequence-message-direct-controls' and record['release'] == RELEASE
            and record['baselineRelease'] == MESSAGE_CONTROL_RELEASE and record['passed'] is True and record['failures'] == [],
            'message controls: actual current adapter and RC26 source drawings')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_message_controls.py')
            and record['helperSHA256'] == {name:digest(ROOT / name) for name in inspector.HELPERS}
            and record['measurementSHA256'] == sha256((inspector.MEASURE+'\n'+inspector.PROBE).encode()).hexdigest(),
            'message controls: current producer, adapter and independent observer')
    probe = contained_file(path.parent, record['probeFile'], 'message controls probe')
    require(digest(probe) == record['probeSHA256'], 'message controls: saved probe bytes')
    with TemporaryDirectory(prefix='zugumi-rc27-message-probe-') as tmp:
        rebuilt = Path(tmp) / 'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_sequence_message_clearance.ts'),
                        '--target=browser','--format=iife','--outfile='+str(rebuilt)],
                       cwd=ROOT, check=True, capture_output=True)
        require(rebuilt.read_bytes() == probe.read_bytes(), 'message controls: probe cannot be reproduced from the current adapter')
    sources = {
        'middle-active':'fixtures/sequence-message-cases/seq-message-middle-active.mmd',
        'crossing-return':'fixtures/sequence-message-cases/seq-message-crossing-return.mmd',
        'tight-control':'fixtures/sequence-message-cases/seq-message-tight-control.mmd',
        'nested-activation':'fixtures/sequence-height-cases/seq-height-nested-activation.mmd',
        'authored-blank':'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
        'parallel':'fixtures/sequence-height-cases/seq-height-par-branches.mmd',
    }
    accepts = {'middle-active','crossing-return','nested-activation','authored-blank','parallel'}
    refuses = ('source-body','source-endpoint','source-order','duplicate-message-id',
        'unknown-marker','marker-viewbox','marker-transform','foreign-object','rotate-label',
        'nonuniform-label','nonfinite-coordinate','measurement-failure','matrix-failure',
        'late-measurement-rollback','late-write-rollback')
    faults = ('measurement-failure','matrix-failure','late-measurement-rollback','late-write-rollback')
    require(inspector.SOURCES == sources and inspector.ACCEPT == accepts and inspector.REFUSALS == refuses
            and inspector.FAULTS == faults and set(record['input']) == set(sources),
            'message controls: exact sources and independent refusal/fault inventory')
    expected = {name:(name,name in accepts) for name in sources}
    expected.update({name:('middle-active',False) for name in refuses})
    require(set(record['cases']) == set(expected), 'message controls: complete direct control inventory')
    originals = {}
    for name, relative in sources.items():
        item = record['input'][name]; source = (ROOT / relative).read_text()
        svg = contained_file(path.parent, item['svgFile'], name)
        require(item['sourceFile'] == relative and item['sourceSHA256'] == digest(ROOT / relative)
                and item['svgSHA256'] == digest(svg) and item['sdk']['sourcePreserved'] is True,
                name + ': actual RC25 overlapping input source and drawing')
        originals[name] = (source, svg.read_text())
    checked = {}
    for name, (source_id, accepted) in expected.items():
        row = record['cases'][name]
        require(row['inputSource'] == source_id and row['alteration'] == name and row['applied'] is accepted
                and row['mutated'] is (name in refuses) and row['trips'] == (1 if name in faults else 0),
                name + ': actual transformation, refusal and injected exception')
        drawings = {}
        for phase in ('before','after'):
            svg = contained_file(path.parent, row[phase]['svgFile'], name)
            require(digest(svg) == row[phase]['svgSHA256'], name + ': actual '+phase+' SVG')
            drawings[phase] = svg.read_text()
        source, original = originals[source_id]
        validate_message_control_input(original, source, drawings['before'], row, name)
        checked[name] = validate_message_shift_geometry(row, drawings['before'], drawings['after'], name)
    require(record['accepted'] == len(accepts) == 5 and record['refused'] == len(expected)-len(accepts) == 16,
            'message controls: actual acceptance/refusal totals')
    return dict(conditions=len(expected), applied=5, refused=16, injectedFailures=len(faults),
                independentGeometry=checked, recordSHA256=digest(path))


def validate_message_repaint_control(original, control, mode, label):
    require(mode in ('identity','ink','message'), label + ': unknown message repaint control')
    first, second = ET.fromstring(original), ET.fromstring(control)
    old_nodes, new_nodes = list(first.iter()), list(second.iter())
    require(len(old_nodes) == len(new_nodes), label + ': image control changed DOM inventory')
    graphic = {'text','rect','line','path','polygon','polyline','circle','ellipse','foreignObject','use','image'}
    style = lambda value:{key.strip():content.strip() for key,content in
                          (part.split(':',1) for part in value.split(';') if ':' in part)}
    for old, new in zip(old_nodes,new_nodes):
        tag = old.tag.rsplit('}',1)[-1]
        message = tag == 'text' and 'messageText' in old.get('class','').split()
        hide = (mode == 'ink' and tag in graphic and not message and old.get('data-zg-role') != 'paper') or (mode == 'message' and message)
        if hide:
            require(style(new.get('style','')) == {**style(old.get('style','')),'visibility':'hidden !important'},
                    label + ': image control changed more than visibility')
            old.set('style',new.get('style'))
    require(svg_signature(first) == svg_signature(second), label + ': image control changed geometry, text or unrelated paint')


def validate_message_delivery_pixels(path, row, raw, label):
    from math import ceil, floor
    from PIL import Image, ImageChops
    root = ET.fromstring(raw); nodes = list(root.iter())
    parents = {child:parent for parent in nodes for child in parent}
    messages = [node for node in nodes if node.tag.rsplit('}',1)[-1] == 'text' and 'messageText' in node.get('class','').split()]
    identities = {}
    for parent in nodes:
        children = list(parent)
        for index,event in enumerate(children):
            if event.get('data-et') != 'message': continue
            previous=index-1; owned=[]
            while previous>=0 and 'messageText' in children[previous].get('class','').split():
                owned.insert(0,children[previous]);previous-=1
            for number,text in enumerate(owned):
                key=messages.index(text)
                require(key not in identities, label + ': duplicated message owner')
                identities[key]=dict(index=key,row=number,id=event.get('data-id'),from_=event.get('data-from'),to=event.get('data-to'),text=''.join(text.itertext()))
                identities[key]['from']=identities[key].pop('from_')
    expected_identities = [identities[index] for index in range(len(messages))]
    require(row['messageIdentities'] == expected_identities, label + ': actual source-bound message ownership')
    scene,proof = row['visibility'],row['imagePixelProof']
    vb=[float(value) for value in root.get('viewBox').split()]
    visibility._near(scene['viewBox'],dict(zip(('x','y','width','height'),vb)),label+': actual image viewport')
    require(len(scene['captions']) == len(messages) and scene['svgUnchanged'] is True,
            label + ': complete readonly message observation')
    for index,(element,observed) in enumerate(zip(messages,scene['captions'])):
        require(observed['index'] == index and observed['text'] == ''.join(element.itertext()),
                label + ': actual message index and text')
        rendered = legacy.layout_rendered_text(element,observed,label,parents=parents)
        require([(glyph['index'],glyph['char']) for glyph in observed['chars']]
                == [(i,char) for i,char in enumerate(rendered) if not char.isspace() and char!='\u200b'],
                label + ': complete rendered message character inventory')
    require(proof['threshold'] == 8 and set(proof['controls']) == {'identity','ink','message'},
            label + ': unchanged pixel threshold and exact control inventory')
    def picture(relative,checksum):
        target=contained_file(path.parent,relative,label)
        require(digest(target)==checksum,label+': actual image bytes')
        return Image.open(target).convert('RGB')
    normal=picture(proof['normal'],proof['normalSHA256'])
    require(normal.width==1200 and list(normal.size)==proof['size'],label+': actual message image dimensions')
    paintings={}
    for mode,item in proof['controls'].items():
        control=contained_file(path.parent,item['path'],label)
        require(digest(control)==item['sha256'],label+': actual control SVG bytes')
        validate_message_repaint_control(raw,control.read_text(),mode,label)
        paintings[mode]=picture(item['png'],item['pngSHA256'])
        require(paintings[mode].size==normal.size,label+': consistent control viewport')
    difference=lambda a,b:sum(max(pixel)>=8 for pixel in ImageChops.difference(a,b).get_flattened_data())
    identity_control=proof['controls']['identity']
    require(proof['identity']==dict(path=identity_control['png'],sha256=identity_control['pngSHA256'],
                differentPixels=difference(normal,paintings['identity'])) and proof['identity']['differentPixels']==0,
            label+': XML-only repaint changed actual pixels')
    projection=proof['projection']
    require(projection['width']==1200 and finite(projection['height']) and projection['height']>0
            and abs(normal.height-projection['height'])<=1,label+': actual image projection')
    scale=min(projection['width']/vb[2],projection['height']/vb[3])
    matrix=[scale,0,0,scale,(projection['width']-scale*vb[2])/2-scale*vb[0],
            (projection['height']-scale*vb[3])/2-scale*vb[1]]
    visibility._near(matrix,projection['matrix'],label+': independently computed projection')
    expected=[]; retained=set(row['expectedContactTexts'])
    for message in scene['captions']:
        identity=identities[message['index']]
        for glyph in message['chars']:
            box=glyph['box'];visibility._box(box,label)
            x=scale*box['x']+matrix[4];y=scale*box['y']+matrix[5]
            region=legacy.layout_pixel_region(x,y,scale*box['width'],scale*box['height'],normal.size)
            require(region[2]>region[0] and region[3]>region[1],label+': message character outside image')
            if message['text'] not in retained:
                outer=[max(0,floor(x)),max(0,floor(y)),min(normal.width,ceil(x+scale*box['width'])),min(normal.height,ceil(y+scale*box['height']))]
                require(legacy.layout_fringe_overlap(normal,paintings['ink'],paintings['message'],region,outer)==0,
                        label+': new ink contact on antialiased message fringe')
            expected.append(dict(messageIndex=message['index'],messageID=identity['id'],row=identity['row'],text=message['text'],
                charIndex=glyph['index'],char=glyph['char'],roi=region,
                inkHiddenPixels=difference(normal.crop(region),paintings['ink'].crop(region)),
                messageHiddenPixels=difference(normal.crop(region),paintings['message'].crop(region))))
    require(proof['glyphs']==expected and expected and all(item['messageHiddenPixels']>0 for item in expected),
            label+': actual complete message glyph removal controls')
    detected={item['text'] for item in expected if item['inkHiddenPixels']>0}
    require(detected==retained,label+': actual contact pixels differ from the declared retained messages')
    return dict(glyphRegions=len(expected),contactMessageTexts=sorted(detected),antialiasFringesChecked=True)


def check_message_delivery(engine, core):
    sys.path.insert(0,str(ROOT/'tests')); inspector=import_module('inspect_sequence_rc27_message_delivery')
    from make_development_reader import portable
    path=OUT/'sequence'/f'message-delivery-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'message delivery',strict=True)
    require(record['kind']=='final-portable-sequence-messages' and record['release']==RELEASE
            and record['baselineRelease']==BASE_RELEASE and record['baselineCoreSHA256']==BASE_CORE
            and record['passed'] is True and record['failures']==[], 'message delivery: complete actual release pair')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_rc27_message_delivery.py')
            and record['helperSHA256']=={name:digest(ROOT/name) for name in inspector.HELPERS}
            and record['measurementSHA256']==sha256(('\n'.join((inspector.LOAD_FONTS,inspector.MEASURE,inspector.MESSAGE_IDENTITIES,inspector.VARIANTS))).encode()).hexdigest(),
            'message delivery: current producer and fixed independent image controls')
    require(record['readerPath']=='evidence/rc27/index.html' and record['readerSHA256']==digest(OUT/'index.html'),
            'message delivery: actual distributed reader')
    reports={}
    for phase,folder in (('before','before'),('after','current')):
        report_path=OUT/'cases'/f'{folder}-chromium.json'
        require(record['reportPaths'][phase]==report_path.relative_to(ROOT).as_posix()
                and record['reportSHA256'][phase]==digest(report_path),'message delivery: actual input measurements')
        reports[phase]={item['id']:item for item in read(report_path)['cases']}
    targets=('seq-message-middle-active','seq-message-crossing-return','seq-height-nested-activation',
             'seq-height-authored-two-blanks','seq-height-par-branches','seq-message-tight-control',
             'seq-height-self-message','seq-height-self-markers','seq-self-active-short',
             'seq-self-active-markers','seq-self-tight-control')
    contacts={
        'seq-message-tight-control':('InventoryTransactionReady','InventoryTransactionResult'),
        'seq-height-self-message':('inspect','inspected'),
        'seq-height-self-markers':('inspect','inspected'),
        'seq-self-active-short':('inspect','inspected'),
        'seq-self-active-markers':('cancel','canceled','retry','retried'),
        'seq-self-tight-control':('InventoryTransactionReady','InventoryTransactionResult'),
    }
    require(inspector.TARGETS==targets and inspector.BASE_CONTACTS==contacts,
            'message delivery: explicit recovered and retained message inventory')
    keys=[name+'-'+paper for name in targets for paper in PAPERS]
    require(list(record['cases'])==keys and list(record['baselineControls'])==keys,
            'message delivery: complete current twenty-two and actual RC26 twenty-two controls')
    mapping=validate_character_mapping(record['characterMapping'],'message delivery characters')
    checked={};detected_totals={}
    for phase,inventory in (('before',record['baselineControls']),('after',record['cases'])):
        observations={}
        for key,row in inventory.items():
            name,paper=row['id'],row['paper'];source=reports[phase][name];item=source['papers'][paper]
            original=OUT/'cases'/('before-svg' if phase=='before' else 'current-svg')/item['svgFile']
            artwork=OUT/'figures'/((('before-' if phase=='before' else '')+key)+'.svg')
            if name=='seq-height-par-branches' and paper=='A5':
                expected=sorted(('inspected','persisted','authorize','authorized') if phase=='before' else
                                ('inspected','authorize','authorized'))
            elif name in ('seq-height-self-message','seq-height-self-markers') and paper=='A5' and phase=='before':
                expected=['inspect','inspected','persisted']
            elif name in ('seq-height-self-message','seq-height-self-markers','seq-self-active-short') and paper=='A5' and phase=='after':
                expected=['inspected']
            else:
                expected=sorted(contacts.get(name,()) if phase=='before' or name in ('seq-message-tight-control','seq-self-tight-control') else ())
            require(key==name+'-'+paper and row['phase']==phase and row['expectedContactTexts']==expected
                    and row['release']==(BASE_RELEASE if phase=='before' else RELEASE)
                    and row['coreSHA256']==(BASE_CORE if phase=='before' else core)
                    and row['request']==dict(paper=paper,paperFit='auto',nativeOrientation='preserve',theme='sumikei')
                    and row['sourceFile']==source['path'] and row['sourceSHA256']==source['sourceSHA256']==digest(ROOT/source['path'])
                    and row['rawSVGPath']==original.relative_to(ROOT).as_posix() and row['rawSVGSHA256']==item['svgSHA256']==digest(original)
                    and row['svgFile']==artwork.relative_to(ROOT).as_posix() and row['svgSHA256']==digest(artwork),
                    key+': exact source, request, expected limitation and delivered figure bytes')
            raw=artwork.read_text()
            require(raw==portable(original.read_text()) and row['sourceAudit']==item['profile']['readability'],
                    key+': actual portable source and saved readability')
            geometry.validate_saved_drawing(original.read_text(),raw,item['svgSHA256'],row['svgSHA256'],key)
            fonts=[b64decode(value,validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)',raw)]
            families=set(re.findall(r'@font-face\{font-family:"([^"]+)"',raw))
            require(fonts and row['embeddedFonts']==[dict(bytes=len(value),sha256=sha256(value).hexdigest()) for value in fonts]
                    and row['loadedFonts'] and all(value['status']=='loaded' for value in row['loadedFonts'])
                    and {value['family'].strip('\"\'') for value in row['loadedFonts']}==families,
                    key+': exact embedded and actually loaded fonts')
            observations[key]=validate_message_delivery_pixels(path,row,raw,key+' '+phase)
        checked[phase]=observations
        detected_totals[phase]=sum(len(value['contactMessageTexts']) for value in observations.values())
    return dict(conditions=len(keys),baselineControls=len(keys),cleanCurrentConditions=sum(not value['contactMessageTexts'] for value in checked['after'].values()),retainedCurrentConditions=sum(bool(value['contactMessageTexts']) for value in checked['after'].values()),
                contactMessageRows=detected_totals,independentlyRecomputedPixels=checked,characterMapping=mapping,
                recordSHA256=digest(path))


def validate_message_theme_binding(row, reference, label):
    require(row['requestedTheme'] == reference['requestedTheme'] and row['theme'] == reference['theme'],
            label + ': requested and resolved theme differ from the preserved RC26 contract')


def validate_svg_text_fill(element, observed_fill, expected, label):
    """Check the actual text-bearing leaves, including explicit tspan paint.

    Mermaid's actor text container carries the actor-box white fill. Its
    child tspan explicitly paints the glyphs with the requested ink color.
    The container's computed color does not describe that child's paint.
    """
    def walk(node, fill):
        if (node.text or '').strip():
            require(fill == expected, label + ': actual text leaf has different paint')
        for child in node:
            require(child.tag.rsplit('}', 1)[-1] == 'tspan', label + ': unsupported painted text child')
            declarations = {key.strip(): value.strip() for key, value in
                            (part.split(':', 1) for part in child.get('style', '').split(';') if ':' in part)}
            child_fill = declarations.get('fill', child.get('fill', fill))
            if child_fill == 'inherit':
                child_fill = fill
            walk(child, child_fill)
            if (child.tail or '').strip():
                require(fill == expected, label + ': visible text tail has different paint')
    walk(element, observed_fill)


def check_message_themes(engine, core):
    sys.path.insert(0,str(ROOT/'tests'));inspector=import_module('inspect_sequence_message_themes')
    path=OUT/f'message-themes-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'message theme contract',strict=True,before=MESSAGE_CONTROL_CORE)
    source_path='fixtures/sequence-message-cases/seq-message-middle-active.mmd'
    external_path='fixtures/themes/shiokaze.json'
    helpers=('scripts/browser_env.py','scripts/verify_rc24.py','tests/inspect_sequence_height_controls.py',
             'src/native-theme.ts','src/native-sequence-message-clearance.ts','src/native-sequence-height.ts','src/standard-diagram.ts')
    require(record['kind']=='sequence-message-theme-contract' and record['release']==RELEASE
            and record['passed'] is True and record['failures']==[]
            and record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_message_themes.py')
            and record['measurementSHA256']==sha256(inspector.RENDER.encode()).hexdigest()
            and inspector.HELPERS==helpers and record['helperSHA256']=={name:digest(ROOT/name) for name in helpers}
            and record['sourceFile']==source_path and record['sourceSHA256']==digest(ROOT/source_path)
            and record['externalThemeFile']==external_path and record['externalThemeSHA256']==digest(ROOT/external_path),
            'message themes: actual current strict producer, adapter, source and external theme')
    themes=('sumikei','shoseki','chohyo','aizuri','wakaba','benigara','senmei','shiokaze')
    expected=[dict(id=f'{theme}-{paper}-{fit}-'+('default-padding' if padding is None else 'padding-8'),
                   theme=theme,paper=paper,fit=fit,paddingPt=padding)
              for theme in themes for paper in PAPERS for fit in ('auto','fixed') for padding in (None,8)]
    require(inspector.THEMES==themes and inspector.requests()==expected
            and list(record['cases'])==[spec['id'] for spec in expected] and len(expected)==64,
            'message themes: complete eight-theme, two-paper, fit and explicit-padding inventory')
    reference_path=ROOT/'evidence/rc25/sequence'/f'theme-contract-{engine}.json'
    reference=read(reference_path)
    require(reference['coreSHA256']==MESSAGE_CONTROL_CORE and reference['release']==MESSAGE_CONTROL_RELEASE,
            'message themes: preserved RC25 theme reference')
    def rgb(value):
        hexadecimal=value.lstrip('#')
        if len(hexadecimal)==3:hexadecimal=''.join(char*2 for char in hexadecimal)
        require(re.fullmatch('[0-9a-fA-F]{6}',hexadecimal) is not None,'message themes: unsupported declared color')
        return 'rgb('+', '.join(str(int(hexadecimal[index:index+2],16)) for index in (0,2,4))+')'
    checked={};cleared=[];preserved=[]
    for spec in expected:
        key=spec['id'];pair=record['cases'][key]
        require(pair['specification']==spec and 'failure' not in pair,key+': actual requested theme condition')
        raw={};contact_pairs={}
        for phase in ('before','after'):
            row=pair[phase]
            validate_message_theme_binding(row,reference['cases'][f"{spec['theme']}-{spec['paper']}-{spec['fit']}"]['afterStrict'],key+' '+phase)
            request=dict(engine='print',mode='proof',allowOverflow=False,allowFontFallback=False,allowThemeDifferences=[],
                         paper=spec['paper'],paperFit=spec['fit'],nativeOrientation='preserve',
                         appearance=None if spec['paddingPt'] is None else dict(paddingPt=8))
            require(row['version']==(MESSAGE_CONTROL_RELEASE if phase=='before' else RELEASE) and row['request']==request
                    and row['ok'] is True and row['sourcePreserved'] is True and row['fits'] is True and row['diagnostics']==[]
                    and row['requestedTheme']['id']==spec['theme']
                    and {'colors.ink','colors.rule'}<=set(row['requestedTheme']['requiredProperties']),
                    key+' '+phase+': strict public request, actual source/release and fit')
            saved=contained_file(path.parent,row['svgFile'],key)
            require(digest(saved)==row['svgSHA256'],key+': actual saved themed SVG')
            raw[phase]=saved.read_text()
            validate_catalogue_svg(raw[phase],dict(svgSHA256=row['svgSHA256'],reportedWidthPt=row['placement']['widthPt'],
                                                  reportedHeightPt=row['placement']['heightPt']),[],key+' '+phase)
            root,actual_shapes=validate_height_observation(row['geometryObservation'],raw[phase],key+' '+phase)
            observed=row['geometryObservation']['shapes']
            indices={element:index for index,element in enumerate(actual_shapes)}
            messages=[];events=[]
            for parent in root.iter():
                children=list(parent)
                for index,event in enumerate(children):
                    if event.get('data-et')!='message':continue
                    events.append(dict(id=event.get('data-id'),from_=event.get('data-from'),to=event.get('data-to'),tag=event.tag.rsplit('}',1)[-1],class_=event.get('class')))
                    events[-1]['from']=events[-1].pop('from_');events[-1]['class']=events[-1].pop('class_')
                    owned=[];previous=index-1
                    while previous>=0 and 'messageText' in children[previous].get('class','').split():
                        owned.insert(0,children[previous]);previous-=1
                    for number,text in enumerate(owned):
                        position=indices[text];shape=observed[position]
                        messages.append(dict(id=event.get('data-id'),from_=event.get('data-from'),to=event.get('data-to'),row=number,
                            elementIndex=position,text=''.join(text.itertext()),x=text.get('x'),
                            **{field:shape[field] for field in ('localBox','box','matrix','style')}))
                        messages[-1]['from']=messages[-1].pop('from_')
                        validate_message_text_anchor(text,shape,key+' '+phase)
            require(row['messageRows']==messages and row['events']==events and len(events)==len(messages)==4
                    and row['frames']==[] and sum('actor-line' in element.get('class','').split() for element in actual_shapes)==3,
                    key+': actual three participants, four source-bound messages and no fabricated frames')
            require({item['color'] for item in row['appearance']['text']}=={rgb(row['theme']['colors']['ink'])}
                    and {item['color'] for item in row['appearance']['rules']}=={rgb(row['theme']['colors']['rule'])},
                    key+': requested text/rule colors were not met')
            for element,item in zip(actual_shapes,observed):
                if item['tag']=='text':validate_svg_text_fill(element,item['style']['fill'],rgb(row['theme']['colors']['ink']),key)
                if element.get('data-zg-rule'):require(item['style']['stroke']==rgb(row['theme']['colors']['rule']),key+': painted rule color differs')
            pairs=set()
            for message in messages:
                box=message['box']
                for item in observed:
                    if item['index']==message['elementIndex'] or item['attributes'].get('data-zg-role')=='paper':continue
                    style,b=item['style'],item['box']
                    if style['display']=='none' or style['visibility']=='hidden' or float(style['opacity'])==0 or (style['fill']=='none' and style['stroke']=='none'):continue
                    pad=0 if style['stroke']=='none' else float(style['strokeWidth'].removesuffix('px'))*max(abs(item['matrix']['a']),abs(item['matrix']['d']))/2
                    if (box['x']<b['x']+b['width']+pad-.01 and box['x']+box['width']>b['x']-pad+.01
                            and box['y']<b['y']+b['height']+pad-.01 and box['y']+box['height']>b['y']-pad+.01):
                        pairs.add((message['id'],message['row'],item['index']))
            require(row['contacts']==[list(value) for value in sorted(pairs)],key+': independently recomputed message contacts')
            contact_pairs[phase]=pairs
        before,after=pair['before'],pair['after']
        require(before['requestedTheme']==after['requestedTheme'] and before['theme']==after['theme']
                and all(before[field]==after[field] for field in ('fonts','appearance','placement','viewBox','events','frames'))
                and contact_pairs['after']<=contact_pairs['before'],key+': theme, type, geometry or contact regression')
        shifts=validate_message_dom_shift(raw['before'],raw['after'],key,normalize_ids=True)
        protected=spec['fit']=='fixed' or spec['paddingPt'] is not None
        if protected:
            require(not shifts and canonical_svg_signature(raw['before'])==canonical_svg_signature(raw['after']),key+': fixed/explicit-padding drawing changed')
            outcome='preserved';preserved.append(key);geometry_check=dict(svgRetained=True)
        else:
            require(len(shifts)==4 and not contact_pairs['after'],key+': actual message clearance not observed')
            geometry_check=validate_message_shift_geometry(dict(applied=True,beforeGeometry=before['geometryObservation'],afterGeometry=after['geometryObservation']),
                raw['before'],raw['after'],key,normalize_ids=True,require_transaction=False)
            outcome='cleared';cleared.append(key)
        moves=[dict(id=old['id'],row=old['row'],text=old['text'],elementIndex=old['elementIndex'],beforeX=float(old['x']),afterX=float(new['x']))
               for old,new in zip(before['messageRows'],after['messageRows']) if old['x']!=new['x']]
        require(pair['validation']==dict(outcome=outcome,moves=moves,beforeContacts=len(contact_pairs['before']),afterContacts=len(contact_pairs['after']),
                    geometryAndPaintPreserved=True,onlyMessageXChanged=not protected),key+': claimed theme contract differs from actual SVG')
        checked[key]=dict(outcome=outcome,changedRows=len(moves),geometry=geometry_check)
    require(record['cleared']==len(cleared)==16 and record['preserved']==len(preserved)==48,
            'message themes: complete automatic application and protected-mode totals')
    return dict(themes=8,conditions=64,automaticClearance=16,fixedOrExplicitPaddingRetentions=48,
                independentSvgChecks=checked,themeReferenceRecordSHA256=digest(reference_path),recordSHA256=digest(path))


def validate_preservation_input(original, original_source, before, row, label):
    """Reconstruct each additional authored-row or self-path mutation."""
    from inspect_sequence_height_controls import NEGATIVE, POSITIVE
    kind = row['alteration']
    if kind in NEGATIVE + POSITIVE:
        legacy.validate_height_control_input(original, original_source, before, row, label)
        return
    root, actual = ET.fromstring(original), ET.fromstring(before)
    nodes = list(root.iter()); actual_nodes = list(actual.iter())
    parents = {child: parent for parent in nodes for child in parent}
    tag = lambda e: e.tag.rsplit('}', 1)[-1]
    has = lambda e, name: name in e.get('class', '').split()
    self_paths = [e for e in nodes if tag(e) == 'path' and (has(e, 'messageLine0') or has(e, 'messageLine1'))]
    self_path = self_paths[0] if self_paths else None
    self_marker = None
    if self_path is not None:
        reference = re.fullmatch(r'url\(#([^\s)]+)\)', self_path.get('marker-end', ''))
        require(reference is not None, label + ': self marker reference missing')
        self_marker = next(e for e in nodes if e.get('id') == reference[1])
    captions = [e for e in nodes if tag(e) == 'text' and has(e, 'loopText')]
    source = original_source
    if kind == 'condition-row-count':
        source = source.replace('OrderService<br/><br/>is active', 'OrderService<br/>is active', 1)
    elif kind == 'condition-source-order':
        source = source.replace('OrderService', 'TEMPCondition', 1).replace('HTTPRequestReady', 'OrderService', 1).replace('TEMPCondition', 'HTTPRequestReady', 1)
    elif kind == 'condition-row-text':
        next(e for e in captions if 'OrderService' in ''.join(e.itertext())).text = '[ChangedService'
    elif kind == 'condition-blank-drop':
        blank = next(e for e in nodes if e.get('data-zg-sequence-blank') == 'normalized')
        parents[blank].remove(blank)
    elif kind == 'condition-unknown-break':
        source = source.replace('<br/>', '<br data-row="1"/>', 1)
    elif kind == 'self-extra-path':
        self_path.set('d', self_path.get('d') + ' L 160,260')
    elif kind == 'self-relative-path':
        self_path.set('d', self_path.get('d').replace(' C ', ' c ', 1))
    elif kind == 'self-wrong-endpoint':
        self_path.set('data-to', 'P2')
    elif kind == 'self-marker-reference':
        self_marker.set('refX', 'NaN')
    elif kind == 'self-marker-viewbox':
        self_marker.set('viewBox', '0 0 12 12')
    elif kind == 'self-marker-radius':
        observed = actual_nodes[nodes.index(self_marker)].get('refX')
        require(observed is not None and finite(float(observed))
                and abs(float(observed) - (float(self_marker.get('refX')) - 16)) < .00001,
                label + ': actual marker reference displacement')
        self_marker.set('refX', observed)
    elif kind == 'authored-common-transform':
        for element in captions:
            value = ''.join(element.itertext())
            if 'OrderService' in value or value == '\u200b' or value == 'is active]':
                element.set('transform', 'translate(0,0.2)')
    else:
        require(kind in ('authored-blank', 'self-message', 'authored-two-blanks', 'self-markers',
                         'authored-branches', 'touching-authored-condition',
                         'self-curve-measurement-failure', 'self-curve-late-write-rollback'),
                label + ': undeclared new height control')
    require(row['originalSource'] == original_source and row['source'] == source,
            label + ': actual authored source mutation')
    require(svg_signature(root) == svg_signature(actual), label + ': undeclared SVG mutation')
    paper = dict(widthPt=334.48818897637796, heightPt=340 if kind == 'touching-authored-condition' else 510.23622047244095, plannedScale=1)
    require(row['paper'] == paper, label + ': exact requested paper')


def check_height_preservation(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_refinement_height')
    old_inspector = import_module('inspect_sequence_height_controls')
    path = OUT / 'height-controls' / f'height-preservation-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'height preservation')
    require(record['schemaVersion'] == 1 and record['kind'] == 'sequence-height-preservation-controls'
            and record['baselineCoreSHA256'] == PIXEL_REFERENCE_CORE and record['units'] == 'SVG root user units'
            and not record['failures'], 'height preservation: actual current contract')
    reference_path = ROOT / 'evidence/rc25/height-controls' / f'height-preservation-{engine}.json'
    expected_reference = {'chromium':'5dcb01b26d3afff514ddf997017c0e6300158d121d75e3d0729cec4dfdfb2494',
                          'webkit':'d70098a99f15436108d0694b39e1104c6d86c691637e21134577478cbb3ce478'}
    require(record['inputReferenceRelease'] == PIXEL_REFERENCE_RELEASE
            and record['inputReferenceCoreSHA256'] == PIXEL_REFERENCE_CORE
            and record['inputReferenceRecordPath'] == reference_path.relative_to(ROOT).as_posix()
            and record['inputReferenceRecordSHA256'] == digest(reference_path) == expected_reference[engine]
            and record['inputReferenceMode'] == 'preserved-sdk-input' and record['legacySDKRenders'] == 0,
            'height preservation: unchanged pre-compaction inputs are references, not new SDK renders')
    reference = read(reference_path)
    require(record['producerPath'] == 'tests/inspect_sequence_refinement_height.py'
            and record['producerSHA256'] == digest(ROOT / record['producerPath'])
            and record['baseProducerSHA256'] == digest(ROOT / 'tests/inspect_sequence_height_controls.py')
            and record['measurementSHA256'] == sha256(inspector.PROBE.encode()).hexdigest(),
            'height preservation: exact producer and observation expressions')
    modules = ('tests/browser_sequence_height.ts', 'src/native-sequence-height.ts',
               'src/native-sequence-caption-ink.ts', 'src/native-marker-ink.ts')
    require(record['modulesSHA256'] == {name: digest(ROOT / name) for name in modules},
            'height preservation: actual probe and adapter dependencies')
    probe = contained_file(path.parent, record['probePath'], 'height preservation probe')
    require(digest(probe) == record['probeSHA256'], 'height preservation: saved executable probe')
    with TemporaryDirectory(prefix='zugumi-rc27-height-probe-') as tmp:
        rebuilt = Path(tmp) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_height.ts'), '--target=browser',
                        '--format=iife', '--outfile=' + str(rebuilt)], check=True, capture_output=True, cwd=ROOT)
        require(digest(rebuilt) == record['probeSHA256'], 'height preservation: executable is from current source')
    sources = {
        'authored-blank': 'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
        'self-message': 'fixtures/sequence-height-cases/seq-height-self-message.mmd',
        'authored-two-blanks': 'fixtures/sequence-recovery-cases/seq-height-authored-two-blanks.mmd',
        'self-markers': 'fixtures/sequence-recovery-cases/seq-height-self-markers.mmd',
        'authored-branches': 'fixtures/sequence-recovery-cases/seq-height-authored-branches.mmd',
    }
    accepted_sources = {'authored-blank', 'self-message', 'authored-two-blanks', 'self-markers'}
    authored_negative = ('condition-row-count', 'condition-source-order', 'condition-row-text', 'condition-blank-drop', 'condition-unknown-break')
    self_negative = ('self-extra-path', 'self-relative-path', 'self-wrong-endpoint', 'self-marker-reference',
                     'self-marker-viewbox', 'self-curve-measurement-failure', 'self-curve-late-write-rollback')
    faults = ('measurement-failure', 'late-measurement-rollback', 'late-write-rollback', 'late-mark-rollback',
              'self-curve-measurement-failure', 'self-curve-late-write-rollback')
    expected = ([(name, name, name in accepted_sources) for name in sources]
        + [(name, 'authored-blank', False) for name in old_inspector.NEGATIVE + authored_negative]
        + [(name, 'authored-blank', True) for name in old_inspector.POSITIVE + ('authored-common-transform',)]
        + [(name, 'self-message', False) for name in self_negative]
        + [('self-marker-radius', 'self-message', True), ('touching-authored-condition', 'authored-branches', False)])
    require(inspector.SOURCES == sources and inspector.ACCEPT == accepted_sources
            and inspector.AUTHORED_NEGATIVE == authored_negative and inspector.SELF_NEGATIVE == self_negative
            and inspector.AUTHORED_POSITIVE == ('authored-common-transform',)
            and inspector.SELF_POSITIVE == ('self-marker-radius',) and inspector.FAULTS == faults
            and inspector.requests() == expected and len(expected) == 55,
            'height preservation: fixed source and fault inventory')
    require(set(record['inputs']) == set(sources) and list(record['cases']) == [item[0] for item in expected],
            'height preservation: complete observed inventory')
    originals = {}
    for key, name in sources.items():
        row = record['inputs'][key]; saved = contained_file(path.parent, row['svgFile'], key)
        old = reference['inputs'][key]
        old_saved = contained_file(reference_path.parent, old['svgFile'], key)
        require(row['sourceFile'] == name and row['sourceSHA256'] == digest(ROOT / name)
                and row['svgSHA256'] == digest(saved) == digest(old_saved)
                and {k:v for k,v in row.items() if k != 'svgFile'} == {k:v for k,v in old.items() if k != 'svgFile'}
                and row['sdk']['sourcePreserved'] is True,
                key + ': actual reference manuscript and saved SVG')
        validate_catalogue_svg(saved.read_text(), dict(svgSHA256=row['svgSHA256'],
            reportedWidthPt=row['sdk']['dimensions']['widthPt'], reportedHeightPt=row['sdk']['dimensions']['heightPt']), [], key)
        originals[key] = ((ROOT / name).read_text(), saved.read_text())
    checked = {}; applied = []; refused = []; partial = []
    for key, source_id, expected_applied in expected:
        row = record['cases'][key]
        require(row['sourceId'] == source_id and row['alteration'] == key
                and row['expectedApplied'] is expected_applied and row['applied'] is expected_applied
                and row['inputSVGSHA256'] == record['inputs'][source_id]['svgSHA256']
                and row['mutated'] is (key not in sources) and row['trips'] == (1 if key in faults else 0),
                key + ': executed mutation, admission and fault count')
        drawings = {}
        for phase in ('before', 'after'):
            saved = contained_file(path.parent, row[phase]['svgFile'], key)
            require(digest(saved) == row[phase]['svgSHA256'], key + ': actual ' + phase + ' SVG')
            drawings[phase] = saved.read_text()
        source, original = originals[source_id]
        validate_preservation_input(original, source, drawings['before'], row, key)
        checked[key] = validate_height_geometry(row, drawings['before'], drawings['after'], key)
        (applied if expected_applied else refused).append(key)
        if expected_applied and row['plan']['limited']:
            partial.append(key)
    require(record['accepted'] == len(applied) == 10 and record['refused'] == len(refused) == 45
            and partial == ['limited-space'], 'height preservation: exact application and refusal totals')
    return dict(conditions=len(checked), applied=len(applied), refused=len(refused), inputSources=len(sources),
                injectedFailures=len(faults), partialApplications=partial, independentGeometry=checked,
                referenceInputRelease=record['inputReferenceRelease'],
                referenceInputCoreSHA256=record['inputReferenceCoreSHA256'],
                referenceInputRecordSHA256=record['inputReferenceRecordSHA256'],
                legacySDKRenders=0, currentAdapterInvocations=len(checked),
                recordSHA256=digest(path))


def verify(previous_archive, runtime):
    sys.path.insert(0,str(ROOT/'tests'))
    from verify_sequence_self import validate_self_controls, validate_self_themes
    from sequence_marker_observation import validate_marker_control_receipt
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC27 verifier called for another release')
    print('RC27: immutable RC26 archive and implementation scope', flush=True)
    archived, old_catalogues, checks = baseline(previous_archive)
    bundles = bundle_hashes(); core = bundles['dist/zugumi.js']
    folders = ('src', 'scripts', 'tests', 'engineering', 'fixtures',
               'evidence/rc10/systems', 'distribution', '.docs')
    top_files = ('README.md', 'AGENTS.md', 'THIRD-PARTY-NOTICES.md',
                 'package.json', 'bun.lock', 'tsconfig.json', 'tsconfig.dist.json')
    def source_manifest():
        return {**{folder + '/' + name: value for folder in folders
                   for name, value in file_manifest(ROOT / folder).items()},
                **{name: digest(ROOT / name) for name in top_files}}
    before_files = source_manifest()
    checks['implementationScope'] = reusable('check_implementation_scope', previous_archive, archived)
    checks['implementationScope']['scope'] = (
        'RC27 changes only the release declaration, self-message X clearance and bounded arrowhead measurement. '
        'All other production modules, including candidate pruning, existing caption and height transforms, remain byte-identical to RC26. '
        'Historical guard receipts are preserved and are not counted as current executions.')
    checks['currentBuild'] = reusable('check_current_build')
    full_catalogues = {}
    for engine in ENGINES:
        print('RC27: current ' + engine + ' catalogue, geometry, controls and delivery', flush=True)
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine])
        full_catalogues[engine] = full
        checks[engine] = {
            'catalogue': catalogue,
            'savedReadability': reusable('check_saved_readability', engine, core, full),
            'sequenceRecovery': check_sequence_recovery(engine, core),
            'sequenceLaneControls': reusable('check_sequence_lanes_direct', engine, core),
            'sequenceRecoveryControls': check_recovery_controls(engine, core),
            'sequenceHeightControls': check_height_preservation(engine, core),
            'messageClearanceControls': check_message_controls(engine, core),
            'selfMessageControls': validate_self_controls(OUT/'self-controls'/f'self-controls-{engine}.json', core),
            'selfMessageThemes': validate_self_themes(OUT/f'self-themes-{engine}.json', core),
            'messageMarkerControls': validate_marker_control_receipt(ROOT, OUT/'marker-controls', engine),
            'messageThemeContract': check_message_themes(engine, core),
            'sequenceThemeContract': check_sequence_theme_contract(engine, core),
            'sequenceDeliveredLayout': check_recovery_delivery(engine, core),
            'messageDeliveredLayout': check_message_delivery(engine, core),
            'performance': reusable('check_timing', engine),
            'sequenceRecoveryPerformance': check_recovery_timing(engine),
            'candidateSearchReduction': check_candidate_search(engine),
            'candidateSearchControls': check_search_controls(engine, core),
            'reader': check_reader(engine, core, full),
        }
    checks['crossBrowserOutcomesMatch'] = checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes']
    checks['crossBrowserCatalogue'] = check_cross_browser_catalogue(full_catalogues)
    print('RC27: printed pages, manuscript archive and runtime', flush=True)
    printed = check_printed(core, full_catalogues['chromium'])
    runtime_record = reusable('check_runtime', runtime)
    checks['kitEntrySourceCounts'] = check_entry_source_counts(full_catalogues['chromium'], printed)
    print('RC27: lint, typecheck, Bun and Python tests', flush=True)
    unit = unit_results(); python_count = python_checks()
    target = OUT / 'verification.json'
    require(source_manifest() == before_files and bundle_hashes() == bundles,
            'verification inputs changed during the independent run')
    result = dict(release=RELEASE, unit=unit, pythonTests=python_count,
        guideLinksChecked=check_current_guide_links(), browserChecks=checks,
        runtimeSHA256=runtime_record['runtimeSHA256'], runtime=runtime_record,
        engineeringBooks={paper: book['sha256'] for paper, book in printed['books'].items()},
        printed=printed, manuscripts=check_manuscripts(), bundleSHA256=bundles,
        comparisonSHA256=comparison_hashes(),
        distributionSHA256={'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
        evidenceSHA256=file_manifest(OUT, target), reviewFilesSHA256=before_files,
        historicalEvidence='RC1–RC26 evidence and historical verifiers are byte-bound to the original RC26 source archive. '
            'The shared reader font may add glyphs while preserving historical glyphs and license. '
            'Current comparisons execute actual RC26/RC27 bundles. Historical receipts are not counted as new executions.',
        physicalPrinterChecked=False, macOSWKWebViewChecked=False)
    temporary = OUT / 'verification-pending.tmp'
    try:
        write_json(temporary, result)
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    print(RELEASE, unit, 'Python tests', python_count, 'evidence files', len(result['evidenceSHA256']), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    arguments = parser.parse_args()
    verify(arguments.previous, arguments.runtime)
