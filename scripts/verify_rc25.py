"""Reconcile RC25 recoveries with immutable RC24 and delivered file bytes.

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

OUT = ROOT / 'evidence/rc25'
RELEASE = '0.1.0-rc.25'
BASE_RELEASE = '0.1.0-rc.24'
BASE_CORE = 'ec92918701ca731203cb5f86b5308ca46ed3442aeb4cf9055f5b01704194b782'
BASE_ARCHIVE = '19ccddea9fab58ad61c50f5fda2dd21f6c2c0c58afe3b016c78f49d91d32ef2a'
BASE_VERIFICATION = '438f58eed347ce2ad444e265ca72c92bb648d7d3d845bda35c9493c700e187d8'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
NEW_CASES = (
    'seq-recovery-japanese-punctuation', 'seq-recovery-japanese-mixed',
    'seq-recovery-par-short', 'seq-height-self-markers',
    'seq-height-authored-two-blanks', 'seq-height-authored-branches',
)
READER_BASELINES = (
    'seq-clearance-critical-both-six', 'seq-clearance-critical-long-six',
    'seq-clearance-authored-active-six', 'seq-identifier-nested-active',
    'seq-identifier-authored-blank', 'seq-identifier-unbroken-control',
    'seq-lane-japanese-control', 'seq-height-par-branches',
    'seq-height-authored-blank', 'seq-height-self-message',
)
RECOVERY_POLICY = {
    ('seq-height-authored-blank', 'A5'): {'remove': {'paper.overflow'}},
    ('seq-height-self-message', 'A5'): {'remove': {'paper.overflow'}},
}
MUTABLE_SOURCE_MODULES = {
    'src/index.ts', 'src/standard-diagram.ts', 'src/native-paper.ts',
    'src/native-sequence-reading.ts',
    'src/native-sequence-caption.ts', 'src/native-sequence-caption-lane.ts',
    'src/native-sequence-caption-frame.ts', 'src/native-sequence-caption-ink.ts',
    'src/native-sequence-caption-columns.ts', 'src/native-sequence-caption-messages.ts',
    'src/native-sequence-height.ts',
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
    pending = root / 'evidence/rc25/verification.json'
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
    require(archive_path is not None and archive_path.is_file(), 'RC24 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC24 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'baseline: archive CRC')
        verification = archive.read('zugumi/evidence/rc24/verification.json')
        require(sha256(verification).hexdigest() == BASE_VERIFICATION, 'baseline: actual RC24 verification')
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
            if not match or int(match.group(1)) > 24 or name.endswith('/') or relative == shared_font:
                continue
            raw = archive.read(name)
            require((ROOT / relative).read_bytes() == raw, 'baseline: historical evidence changed: ' + relative)
            preserved[relative] = sha256(raw).hexdigest()
        current = {'evidence/' + name for name in file_manifest(ROOT / 'evidence')
                   if (match := re.match(r'rc([0-9]+)/', name)) and int(match.group(1)) <= 24
                   and 'evidence/' + name != shared_font}
        require(current == set(preserved), 'baseline: historical evidence inventory changed')
        require('scripts/verify_rc24.py' in verifiers, 'baseline: original verifier missing')
        font = validate_font_history(archive.read('zugumi/' + shared_font).decode(), (ROOT / shared_font).read_text())
        catalogues = {engine: json.loads(archive.read('zugumi/evidence/rc24/development-' + engine + '.json')) for engine in ENGINES}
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
    expected_additions = {row['id'] for folder in ('sequence-recovery-cases',)
                          for row in read(ROOT / 'fixtures' / folder / 'manifest.json')['cases']}
    require(expected_additions == set(NEW_CASES)
            and len(previous['cases']) == 348 and len(specs) == 354
            and set(additions) == expected_additions,
            'catalogue: complete original 348 and exactly the declared new manuscript inventory')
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


def check_reader(engine, core, development):
    from make_sequence_recovery_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    old_names = [row['id'] for row in read(ROOT / 'evidence/rc24/cases/current-chromium.json')['cases']]
    require(len(old_names) == 18 and names == old_names + list(NEW_CASES)
            and BASELINE_CASES == READER_BASELINES,
            'reader: exact original eighteen, new six and ten comparison sources')
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_recovery_reader.py'),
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
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC24 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC24 request')
    require(len(before['cases']) == len(BASELINE_CASES) and {row['id'] for row in before['cases']} == set(BASELINE_CASES), 'reader: reported RC24 source inventory')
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
    from make_sequence_recovery_reader import BASELINE_CASES, manuscripts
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
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC24': spec['id'] in BASELINE_CASES},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}


def check_printed(core, full_catalogue):
    import fitz
    from make_sequence_recovery_reader import manuscripts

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
    require(all(name in sources and isinstance(note, str) and bool(note) for name, note in notes.items()),
            'PDF: invalid declared limitation note')
    totals = {}
    for paper, book in report['books'].items():
        expected_path = 'evidence/rc25/paper-' + paper + '.pdf'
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
            'pageErrorsCaptured': 'pageErrors' in report, 'printedLimitationNotePages': len(notes) * len(PAPERS),
            'physicalPrinterChecked': False}


def check_sequence_theme_contract(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_recovery_theme')
    path = OUT / 'sequence' / f'theme-contract-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence theme contract', strict=True, before=BASE_CORE)
    modules = ('native-theme.ts', 'standard-diagram.ts', 'native-sequence-caption-columns.ts', 'native-sequence-height.ts')
    require(record['release'] == RELEASE
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_recovery_theme.py')
            and record['moduleSHA256'] == {name:digest(ROOT/'src'/name) for name in modules}
            and record['measurementSHA256'] == sha256(inspector.RENDER.encode()).hexdigest(),
            'sequence theme: current generator/modules/measurements')
    previous = read(ROOT / 'evidence/rc24/sequence' / f'theme-contract-{engine}.json')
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
    inspector=import_module('inspect_sequence_recovery')
    path=OUT/'sequence'/f'sequence-recovery-{engine}.json'
    record=read(path)
    validate_receipt(record,core,engine,'sequence layout',before=BASE_CORE)
    require(record['version']==RELEASE and record['quick'] is False and record['failures']==[],
            'sequence layout: complete current release capture')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_recovery.py')
            and record['measurementSHA256']==sha256(('\n'.join((inspector.MEASURE,inspector.EXTRA,inspector.STRUCTURE,inspector.INK))).encode()).hexdigest(),
            'sequence layout: actual producer and observations')
    dependencies=('tests/inspect_sequence_identifiers.py','tests/inspect_sequence_density.py','tests/inspect_sequence_columns.py',
        'tests/inspect_native_refinements.py','tests/inspect_sequence_fragments.py','tests/inspect_sequence_clearance.py',
        'tests/inspect_native_label_readability.py','tests/browser_native_readability.ts','scripts/browser_env.py')
    require(record['measurementModulesSHA256']=={name:digest(ROOT/name) for name in dependencies},
            'sequence layout: actual transitive measurement sources')
    modules=('native-sequence-caption-columns.ts','native-sequence-identifier.ts','native-sequence-caption.ts',
             'native-sequence-caption-lane.ts','native-sequence-caption-ink.ts','native-sequence-height.ts',
             'native-sequence-caption-messages.ts','native-sequence-reading.ts','native-paper.ts','standard-diagram.ts')
    require(record['moduleSHA256']=={name:digest(ROOT/'src'/name) for name in modules},
            'sequence layout: actual implementation modules')
    specs={row['id']:row for row in inspector.manuscripts()}
    expected={name+'-'+paper:(spec,paper) for name,spec in specs.items() for paper in PAPERS}
    new_ids={row['id'] for folder in ('sequence-recovery-cases',)
             for row in read(ROOT/'fixtures'/folder/'manifest.json')['cases']}
    require(new_ids==set(NEW_CASES) and len(specs)==73 and new_ids<=set(specs) and set(record['cases'])==set(expected)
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
        require(before['native']['readability']['wordSplits']>0 or before['allCaptionContacts'] or not before['fits'],
                key+': required observed RC24 defect')
    require({'seq-height-authored-blank-A5','seq-height-self-message-A5'}<=set(height_applied),
            'sequence recovery: actual height recoveries must select empty-band output')
    return dict(sources=len(specs),conditions=len(expected),fixedControls=len(specs),themes=4,savedAudits=len(expected),
                independentlyComparedMeaningPairs=len(expected)+len(specs)+4,requiredRecoveries=[n+'-'+p for n,p in repairs],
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
        require(match is not None and match[1]=='zugumi/evidence/rc25/'+target,'entry source: current release destination')
    return dict(documents=documents,formats=formats,manuscripts=pages,pdfPagesPerPaper=pages,visibleText=observed,
                entrySHA256=digest(source),catalogueSHA256=digest(ROOT/'comparison/catalog.js'),
                currentSourceChecked=True,extractedKitBrowserQA='Separate post-package check, not counted by this source inspection.')


def check_recovery_delivery(engine, core):
    """Recompute the image gate from actual distributed figures and PNGs."""
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_recovery_delivery')
    from make_development_reader import portable
    path = OUT / 'sequence' / f'delivery-recovery-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence recovery delivery', strict=True)
    require(record['kind'] == 'final-portable-sequence-recovery'
            and record['release'] == RELEASE and record['passed'] is True
            and record['failures'] == [] and record['baselineRelease'] == BASE_RELEASE
            and record['baselineCoreSHA256'] == BASE_CORE,
            'sequence delivery: actual current and reference release')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_recovery_delivery.py')
            and record['measurementSHA256'] == sha256((inspector.LOAD_FONTS + '\n' + inspector.MEASURE + '\n' + inspector.VARIANTS).encode()).hexdigest()
            and record['helperSHA256'] == {name: digest(ROOT / name) for name in inspector.HELPERS},
            'sequence delivery: exact producer and measurement dependencies')
    require(record['readerPath'] == 'evidence/rc25/index.html'
            and record['readerSHA256'] == digest(OUT / 'index.html')
            and record['caseReportPath'] == 'evidence/rc25/cases/current-chromium.json'
            and record['caseReportSHA256'] == digest(OUT / 'cases/current-chromium.json')
            and record['baselineReaderSHA256'] == digest(ROOT / 'evidence/rc24/index.html')
            and record['baselineCaseReportSHA256'] == digest(ROOT / 'evidence/rc24/cases/current-chromium.json'),
            'sequence delivery: exact reader and captured proof inputs')
    originals = {row['id']: row for row in read(OUT / 'cases/current-chromium.json')['cases']}
    previous = {row['id']: row for row in read(ROOT / 'evidence/rc24/cases/current-chromium.json')['cases']}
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
            evidence = OUT if clear else ROOT / 'evidence/rc24'
            original = evidence / 'cases/current-svg' / item['svgFile']
            artwork = evidence / 'figures' / (key + '.svg')
            require(key == name + '-' + paper and item['ok']
                    and row['requiresClear'] is clear
                    and row['release'] == (RELEASE if clear else BASE_RELEASE)
                    and row['coreSHA256'] == (core if clear else BASE_CORE)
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
    with TemporaryDirectory(prefix='zugumi-rc25-caption-ink-probe-') as tmp:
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
    from benchmark_sequence_recovery import CASES
    from verify_typography_timing import check
    expected = (
        ('sequence', 'sequence-lane-cases', 'seq-lane-japanese-control'),
        ('sequence', 'sequence-height-cases', 'seq-height-par-branches'),
        ('sequence', 'sequence-height-cases', 'seq-height-authored-blank'),
        ('sequence', 'sequence-height-cases', 'seq-height-self-message'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-authored-blank'),
    )
    require(CASES == expected, 'recovery timing: exact manuscript inventory')
    path = OUT / f'sequence-recovery-timing-{engine}.json'
    record = check(path, root=ROOT, browser=engine, baseline_core=BASE_CORE,
                   baseline_version=BASE_RELEASE, case_specs=expected,
                   producer_path='scripts/benchmark_sequence_recovery.py')
    return dict(cases=len(expected), baselineRelease=BASE_RELEASE, speedRatioIsGate=False,
                verifiedRawSamples=sum(len(row[phase]['samples']) for row in record['cases'].values()
                                       for phase in ('before', 'after')),
                recordSHA256=digest(path))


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
    inspector = import_module('inspect_sequence_height_preservation')
    old_inspector = import_module('inspect_sequence_height_controls')
    path = OUT / 'height-controls' / f'height-preservation-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'height preservation')
    require(record['schemaVersion'] == 1 and record['kind'] == 'sequence-height-preservation-controls'
            and record['baselineCoreSHA256'] == BASE_CORE and record['units'] == 'SVG root user units'
            and not record['failures'], 'height preservation: actual current contract')
    require(record['producerPath'] == 'tests/inspect_sequence_height_preservation.py'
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
    with TemporaryDirectory(prefix='zugumi-rc25-height-probe-') as tmp:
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
        require(row['sourceFile'] == name and row['sourceSHA256'] == digest(ROOT / name)
                and row['svgSHA256'] == digest(saved) and row['sdk']['sourcePreserved'] is True,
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
                recordSHA256=digest(path))


def verify(previous_archive, runtime):
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC25 verifier called for another release')
    print('RC25: immutable RC24 archive and implementation scope', flush=True)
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
    checks['currentBuild'] = reusable('check_current_build')
    full_catalogues = {}
    for engine in ENGINES:
        print('RC25: current ' + engine + ' catalogue, geometry, controls and delivery', flush=True)
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine])
        full_catalogues[engine] = full
        checks[engine] = {
            'catalogue': catalogue,
            'savedReadability': reusable('check_saved_readability', engine, core, full),
            'sequenceRecovery': check_sequence_recovery(engine, core),
            'sequenceLaneControls': reusable('check_sequence_lanes_direct', engine, core),
            'sequenceRecoveryControls': check_recovery_controls(engine, core),
            'sequenceHeightControls': check_height_preservation(engine, core),
            'sequenceThemeContract': check_sequence_theme_contract(engine, core),
            'sequenceDeliveredLayout': check_recovery_delivery(engine, core),
            'performance': reusable('check_timing', engine),
            'sequenceRecoveryPerformance': check_recovery_timing(engine),
            'reader': check_reader(engine, core, full),
        }
    checks['crossBrowserOutcomesMatch'] = checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes']
    checks['crossBrowserCatalogue'] = check_cross_browser_catalogue(full_catalogues)
    print('RC25: printed pages, manuscript archive and runtime', flush=True)
    printed = check_printed(core, full_catalogues['chromium'])
    runtime_record = reusable('check_runtime', runtime)
    checks['kitEntrySourceCounts'] = check_entry_source_counts(full_catalogues['chromium'], printed)
    print('RC25: lint, typecheck, Bun and Python tests', flush=True)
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
        historicalEvidence='RC1–RC24 evidence and historical verifiers are byte-bound to the original RC24 source archive. '
            'The shared reader font may add glyphs while preserving historical glyphs and license. '
            'Current comparisons execute actual RC24/RC25 bundles. Historical receipts are not counted as new executions.',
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
