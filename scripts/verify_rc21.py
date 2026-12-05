"""Reconcile RC21 execution with immutable RC20 history and delivered bytes.

The release keeps independent receipt reconciliation separate from rendering.
Pure byte/geometry/meaning checks are shared with RC20 without changing the
historical verifier. RC21 capture paths and accepted inventories live here.
"""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
from math import cos, floor, pi, sin, sqrt
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_rc5 import file_manifest, python_checks
import verify_rc17 as geometry
import verify_rc18 as native
import verify_rc19 as typography
from verify_readability_record import validate_readability
from verify_typography_timing import check as validate_timing_receipt
from verify_rc20 import (
    digest, read, finite, contained_file, validate_source_history,
    validate_receipt, validate_catalogue_svg, validate_pair_meaning,
    validate_declared_page, saved_native, state_identifier_splits,
    svg_identity, css_color, without_svg_marks, state_background_patches,
    caption_backgrounds, validate_stationary_caption_pair,
    validate_candidate_table, validate_pdf_page,
)

OUT = ROOT / 'evidence/rc21'
RELEASE = '0.1.0-rc.21'
BASE_RELEASE = '0.1.0-rc.20'
BASE_CORE = '22dd778adc489861fcd73725ce838cccb82c5696a9f0f96ee6cee304fb39c3a3'
BASE_ARCHIVE = 'ba7243bee9c677ba74cc56c7908618a099521e576e58a6c0b16be5078248ffbd'
BASE_VERIFICATION = 'e2af360b9373e806506050d82bb4bcc7c812af8fab31bb999154ade72fd1954b'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
require = geometry.require


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC20 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC20 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'RC20 archive CRC')
        verification_bytes = archive.read('zugumi/evidence/rc20/verification.json')
        require(sha256(verification_bytes).hexdigest() == BASE_VERIFICATION, 'baseline: wrong RC20 verification bytes')
        record = json.loads(verification_bytes)
        require(record['release'] == BASE_RELEASE and record['bundleSHA256']['dist/zugumi.js'] == BASE_CORE,
                'baseline: RC20 release/core')
        require(sha256(archive.read('zugumi/dist/zugumi.js')).hexdigest() == BASE_CORE, 'baseline: actual RC20 bundle')
        require((ROOT / 'evidence/rc20/verification.json').read_bytes() == verification_bytes,
                'baseline: historical RC20 verification changed')
        old_verifier = archive.read('zugumi/scripts/verify_rc20.py')
        require((ROOT / 'scripts/verify_rc20.py').read_bytes() == old_verifier,
                'baseline: historical RC20 verifier changed')
        for name, checksum in record['evidenceSHA256'].items():
            saved = contained_file(ROOT / 'evidence/rc20', name, 'historical RC20 evidence')
            require(digest(saved) == checksum
                    and sha256(archive.read('zugumi/evidence/rc20/' + name)).hexdigest() == checksum,
                    'baseline: historical RC20 evidence changed: ' + name)
        catalogues = {}
        for engine in ENGINES:
            name = 'development-' + engine + '.json'
            raw = archive.read('zugumi/evidence/rc20/' + name)
            require(sha256(raw).hexdigest() == record['evidenceSHA256'][name], 'baseline: RC20 catalogue ' + engine)
            catalogues[engine] = json.loads(raw)
            require(catalogues[engine]['coreSHA256'] == BASE_CORE, 'baseline: catalogue core ' + engine)
    return record, catalogues, {
        'previousArchiveSHA256': digest(archive_path),
        'previousVerificationSHA256': sha256(verification_bytes).hexdigest(),
        'previousCoreSHA256': BASE_CORE,
        'preservedEvidenceFiles': len(record['evidenceSHA256']),
        'preservedVerifierSHA256': sha256(old_verifier).hexdigest(),
    }


def check_catalogue(engine, core, previous):
    path = OUT / f'development-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'catalogue ' + engine, strict=True)
    require(record['version'] == RELEASE and record['mode'] == 'proof' and record['theme'] == 'sumikei', 'catalogue: release/proof/theme')
    specs = {row['id']: row for row in documents()}
    additions = validate_source_history(record['cases'], previous['cases'], 'catalogue ' + engine)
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
                    'recoveredPaperProofs': improved, 'recordSHA256': digest(path),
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


def check_typography(engine, core, kind):
    sys.path.insert(0, str(ROOT / 'tests'))
    module_name = 'inspect_state_identifier_fit' if kind == 'state' else 'inspect_sequence_clearance'
    inspector = import_module(module_name)
    specs = inspector.manuscripts(include_rc20=True) if kind == 'sequence' else inspector.manuscripts()
    path = OUT / kind / (('state-identifier-fit-' if kind == 'state' else 'sequence-clearance-') + engine + '.json')
    record = read(path)
    validate_receipt(record, core, engine, kind + ' comparisons', before=BASE_CORE)
    require(not record.get('failures'), kind + ': failed comparison')
    expected = {s['id'] + '-' + paper: (s, paper) for s in specs for paper in PAPERS}
    require(set(record['cases']) == set(expected), kind + ': exact auto comparison inventory')
    fixed_expected = {s['id'] + '-A5' if kind == 'state' else s['id']: s for s in specs}
    require(set(record['fixed']) == set(fixed_expected), kind + ': exact fixed comparison inventory')
    measured, fixed_count, unavailable = 0, 0, []
    for section in ('cases', 'fixed'):
        for key, pair in record[section].items():
            require(set(pair) == {'before', 'after'}, key + ': exact comparison phases')
            spec = expected[key][0] if section == 'cases' else fixed_expected[key]
            for phase, row in pair.items(): saved_native(path, row, spec['source'], key + '-' + phase)
            checked = validate_pair_meaning(pair['before'], pair['after'], key, fixed=section == 'fixed')
            if not checked['semanticComparisonAvailable']:
                unavailable.append({'section': section, 'key': key, 'diagnostics': checked['baselineDiagnostics']})
            else:
                measured += int(section == 'cases')
                fixed_count += int(checked['sameBrowserGeometryCompared'])
            after = pair['after']
            typography.validate_trials(after['native'], {'after': after['dimensions']}, key,
                                       1 if section == 'fixed' else 5 if kind == 'state' else 4,
                                       fixed=section == 'fixed')
    if kind == 'sequence':
        require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_clearance.py'),
                'sequence: actual comparison inspector')
        require(record['probeSHA256'] == sha256('\n'.join((inspector.MEASURE, inspector.EXTRA,
                inspector.STRUCTURE, inspector.CAPTIONS, inspector.CONTROLS)).encode()).hexdigest(),
                'sequence: actual measurement script')
        require(record['dependencySHA256'] == {name: digest(ROOT / 'tests' / name) for name in (
                'inspect_sequence_density.py', 'inspect_native_refinements.py',
                'inspect_sequence_fragments.py', 'inspect_sequence_typography.py')},
                'sequence: transitive measurement sources')
        require(record.get('fixedGeometryCompared') == fixed_count, 'sequence: actual fixed geometry comparison count')
        require(set(record['customFloor']) == {'seq-self-six', 'native-twelve-fragments'}, 'sequence: custom font floor controls')
        for key, row in record['customFloor'].items():
            spec = next(s for s in specs if s['id'] == key)
            saved_native(path, row, spec['source'], key + '-minimum10')
            require(row['sourcePreserved'] and row['minPaintPt'] >= 9.999, key + ': custom printed font floor')
        for paper in PAPERS:
            for target_name in ('seq-caption-critical-six', 'seq-caption-authored-six'):
                target = record['cases'][target_name + '-' + paper]['after']
                audit = target['native']['readability']
                require(target['fits'] and not target['diagnostics'] and audit['complete']
                        and audit['unmeasuredLabels'] == 0 and not audit['reasons'] and audit['wordSplits'] == 0,
                        target_name + ': target is not fully measured and readable')
            target = record['cases']['seq-english-six-caption-' + paper]['after']
            require(target['fits'] and not target['diagnostics'] and target['native']['readability']['complete']
                    and target['native']['readability']['wordSplits'] == 0, 'sequence: English condition remains fractured')
            for name, expected_protection in (('seq-caption-nested-six', {'[processingremains]'}),
                                              ('seq-english-six-caption', {'[pre-approved', 'recordsremain]'})):
                selected = record['cases'][name + '-' + paper]['after']
                protected = {re.sub(r'\s', '', patch['text']) for patch in selected['captionBackgrounds']}
                require(expected_protection <= protected, name + ': selected final SVG lacks condition ink protection')
    else:
        require(set(record.get('customFloor', {})) == {'state-identifier-rl', 'state-compact-identifiers'}, 'state: custom font floor controls')
        for key, row in record['customFloor'].items():
            spec = next(s for s in specs if s['id'] == key)
            saved_native(path, row, spec['source'], key + '-minimum10')
            require(row['sourcePreserved'] and row['minPaintPt'] >= 9.99, key + ': custom printed font floor')
        for key in ('state-identifier-rl-A5', 'state-compact-identifiers-A5'):
            target = record['cases'][key]['after']
            require(target['fits'] and not target['diagnostics'], key + ': original A5 limit remains')
            require(target['native']['selectedDirection'] == target['native']['sourceDirection'], key + ': direction changed to make it fit')
    return {'sources': len(specs), 'conditions': len(expected), 'semanticComparisons': measured,
            'fixedControls': len(record['fixed']), 'fixedGeometryCompared': fixed_count,
            'baselineUnavailable': unavailable, 'recordSHA256': digest(path)}


def check_state_regression(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    specs = import_module('inspect_state_typography').manuscripts()
    path = OUT / 'state/typography-regression' / f'state-typography-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'prior state typography', before=BASE_CORE)
    expected = {spec['id'] + '-' + paper: spec for spec in specs for paper in PAPERS}
    fixed = {spec['id'] + '-A5': spec for spec in specs}
    require(set(record['cases']) == set(expected) and set(record['fixed']) == set(fixed), 'prior state typography: exact inventory')
    unresolved = {}
    for section, inventory in (('cases', expected), ('fixed', fixed)):
        for key, pair in record[section].items():
            spec = inventory[key]
            require(set(pair) == {'before', 'after'}, key + ': exact comparison phases')
            for phase, row in pair.items():
                saved_native(path, row, spec['source'], key + '-' + phase)
                require(row['splitIdentifiers'] == state_identifier_splits(row, [] if spec['id'].endswith('-explicit') else spec['anchors']),
                        key + ': actual identifier splits')
            before, after = pair['before'], pair['after']
            checked = validate_pair_meaning(before, after, key, fixed=section == 'fixed')
            require(checked['semanticComparisonAvailable'], key + ': existing state baseline was not measured')
            old_splits = {(row['label'], row['at']) for row in before['splitIdentifiers']}
            new_splits = {(row['label'], row['at']) for row in after['splitIdentifiers']}
            require(new_splits <= old_splits and after['minPaintPt'] >= before['minPaintPt'] - (.1 if new_splits < old_splits else .01),
                    key + ': identifier/font regression')
            if section == 'cases' and after['splitIdentifiers']:
                unresolved[key] = after['splitIdentifiers']
            typography.validate_trials(after['native'], {'after': after['dimensions']}, key, 1 if section == 'fixed' else 5, fixed=section == 'fixed')
            if spec['id'].endswith(('-bt', '-tb', '-rl', '-nested')):
                require(after['native']['selectedDirection'] == after['native']['sourceDirection'], key + ': authored direction')
            if spec['id'].endswith('-explicit'):
                labels = {row['text']: row['rows'] for row in after['labelRows']}
                for label, rows in {'AuthenticationService': ['Authentication', 'Service'], 'TokenValidator': ['Token', 'Validator'],
                                    'AuditHistoryRecorder': ['AuditHistory', 'Recorder'], 'tokenreceived': ['token', 'received'],
                                    'tokenverified': ['token', 'verified']}.items():
                    require(labels[label] == rows, key + ': authored breaks')
    require(record['unresolvedIdentifiers'] == unresolved, 'prior state typography: actual unresolved identifier inventory')
    for name in ('state-compact-identifiers-auto', 'state-identifier-auto'):
        row = record['cases'][name + '-A5']['after']
        require(row['fits'] and row['minPaintPt'] >= 8.99 and not row['splitIdentifiers'], name + ': retained A5 identifier improvement')
    return {'sources': len(specs), 'conditions': len(expected), 'fixedControls': len(fixed),
            'unresolvedIdentifiers': sorted(unresolved), 'recordSHA256': digest(path)}


def check_trials(engine, core):
    path = OUT / f'native-trials-{engine}.json'
    report = read(path)
    validate_receipt(report, core, engine, 'candidate table')
    require(report['uiSHA256'] == digest(ROOT / 'comparison/paper-diagnostics.js'), 'candidate table: actual UI bytes')
    sources = {'state-review-lr-preserve': 'paper-cases', 'native-twelve-fragments': 'native-refinement-cases',
               'er-audit-lr-preserve': 'paper-cases', 'c4-colour-with-auto-caption': 'c4-refinement-cases',
               'state-identifier-auto': 'state-typography-cases', 'seq-self-six': 'sequence-refinement-cases'}
    expected = {f'{name}-{paper}-{fit}': (name, folder, paper, fit)
                for name, folder in sources.items() for paper in PAPERS for fit in ('auto', 'fixed')}
    require(set(report['cases']) == set(expected), 'candidate table: source/paper/fit inventory')
    for key, row in report['cases'].items():
        name, folder, paper, fit = expected[key]
        bounds = tuple(value * 72 / 25.4 for value in {'A4': (180, 267), 'A5': (118, 180)}[paper])
        validate_candidate_table(row, key, digest(ROOT / 'fixtures' / folder / (name + '.mmd')),
                                 budget=3 if name.startswith('c4-') else 5 if name == 'state-identifier-auto' else 4,
                                 fixed=fit == 'fixed', paper=bounds)
    controls = report['controls']
    require(set(controls) == {'unavailableExplained', 'unmeasuredNotZero', 'scaledHeightFloor', 'optionalFailure'},
            'candidate table: exact negative controls')
    require(controls['unavailableExplained'] is True and controls['unmeasuredNotZero'] is True,
            'candidate table: unavailable and unmeasured must stay explicit')
    source_hash = digest(ROOT / 'fixtures/paper-cases/state-review-lr-preserve.mmd')
    for key in ('scaledHeightFloor', 'optionalFailure'):
        validate_candidate_table(controls[key], key, source_hash, budget=4,
                                 paper=(118 * 72 / 25.4, 120 if key == 'scaledHeightFloor' else 180 * 72 / 25.4))
    scaled = controls['scaledHeightFloor']
    require(scaled['placement']['plannedScale'] == .8 and scaled['native']['smallestTextPt'] >= 9.999,
            'candidate table: physical custom font floor')
    failed = controls['optionalFailure']
    require(sum(not trial['rendered'] for trial in failed['native']['trials']) == 1 and '描画できず' in failed['text'],
            'candidate table: unavailable candidate retained')
    return {'conditions': len(expected), 'controls': sorted(controls), 'recordSHA256': digest(path)}


def check_reader(engine, core, development):
    from make_native_clearance_reader import REPORTED, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_native_clearance_reader.py'),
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
    require(list(payload) == names and {key for key, row in payload.items() if row['baselineFigures']} == set(REPORTED),
            'reader: exact current/baseline source inventory')
    before = read(OUT / 'cases/before-chromium.json')
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC20 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC20 request')
    require(len(before['cases']) == len(REPORTED) and {row['id'] for row in before['cases']} == set(REPORTED), 'reader: reported RC20 source inventory')
    previous = {row['id']: row for row in before['cases']}
    comparisons = set()
    for spec in specs:
        name = spec['id']
        row, source = payload[name], current[name]
        require(row['type'] == spec['type'] and set(row['papers']) == set(PAPERS)
                and source['sourceSHA256'] == digest(spec['sourcePath']), name + ': reader authored source/type')
        require(set(row['baselineFigures']) == (set(PAPERS) if name in REPORTED else set()), name + ': baseline papers')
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
            if name not in REPORTED:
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
    require(len(report['baselineComparisons']) == len(comparisons)
            and {(row['id'], row['paper'], row['width']) for row in report['baselineComparisons']} == comparisons, 'reader: baseline view inventory')
    for row in report['baselineComparisons']:
        require(row['image'] == payload[row['id']]['baselineFigures'][row['paper']]['image'], 'reader: inspected baseline image')
        a, b = row['displayAreas']['current'], row['displayAreas']['before']
        require(len(a) == len(b) == 2 and all(finite(x) and finite(y) and x > 0 and y > 0 and abs(x - y) < .1 for x, y in zip(a, b)),
                'reader: same before/after display area')
    return {'manuscripts': len(specs), 'responsiveViews': len(views), 'baselineSources': len(REPORTED),
            'baselineViews': len(comparisons), 'recordSHA256': digest(path)}


def check_manuscripts():
    from make_native_clearance_reader import REPORTED, manuscripts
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
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC20': spec['id'] in REPORTED},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}


def check_readability_details(engine, core, development):
    path = OUT / f'readability-details-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'readability UI')
    require(record['uiSHA256'] == digest(ROOT / 'comparison/paper-diagnostics.js'), 'readability UI: tested source bytes')
    controls = record['controls']
    require(set(controls) == {'literal', 'partial', 'empty', 'absent', 'bounded', 'unknownReason'}, 'readability UI: exact controls')
    shown = controls['literal']['initial']
    require(shown['present'] is True and len(shown['rows']) == 3 and shown['unsafeElements'] == 0, 'readability UI: literal text safety')
    require(shown['rows'][0]['source'] == 'AuthenticationService' and '単語' in shown['rows'][0]['issue'], 'readability UI: actual problem label')
    require(any(row['source'] == '<img src="x" onerror="globalThis.failed=true">' for row in shown['rows']), 'readability UI: no markup interpretation')
    require(any(row['source'] == '上<br/><br/>下' and row['lines'] == ['上', '', '下'] for row in shown['rows']), 'readability UI: authored blank line')
    partial = controls['partial']['initial']['text']
    require('一部未計測' in partial and '2件' in partial and '問題なし' not in partial, 'readability UI: unknown is not zero')
    require('計測対象の文字がありません' in controls['empty']['initial']['text'], 'readability UI: empty scope')
    require(controls['absent']['initial']['present'] is False and '未計測' in controls['unknownReason']['initial']['text'], 'readability UI: absent/unknown audits')
    bounded = controls['bounded']
    require(len(bounded['initial']['rows']) == 20 and len(bounded['expanded']['rows']) == 25 and bounded['hadButton'] is True, 'readability UI: bounded display and expansion')
    require({row['source'] for row in bounded['expanded']['rows']} == {f'状態{i}' for i in range(25)}, 'readability UI: expansion lost or duplicated labels')
    source_paths = {'seq-english-six-caption': 'sequence-typography-cases',
                    'state-identifier-note-style': 'state-typography-cases',
                    'state-identifier-auto': 'state-typography-cases'}
    require(set(record['cases']) == set(source_paths), 'readability UI: actual source inventory')
    full = {row['id']: row for row in development['cases']}
    for name, item in record['cases'].items():
        require(item['sourcePreserved'] is True and item['sourceSHA256'] == digest(ROOT / 'fixtures' / source_paths[name] / (name + '.mmd')), name + ': UI source identity')
        audit = item['audit']
        validate_readability(audit, name + ' UI audit')
        require(audit == full[name]['papers']['A5']['profile']['readability'], name + ': UI and catalogue measured scope differ')
        require(item['shown']['present'] is True and item['shown']['unsafeElements'] == 0, name + ': UI actual display')
        expected = sorted((row['label'], row['lines']) for row in audit['details'])
        actual = sorted((row['source'], row['lines']) for row in item['shown']['rows'])
        require(actual == expected, name + ': original text or measured visible lines lost')
    return {'controls': len(controls), 'actualAudits': len(record['cases']), 'recordSHA256': digest(path)}


def check_flow(archived):
    prior = {path: value for path, value in archived['reviewFilesSHA256'].items() if path.startswith('src/layout/')}
    current = {'src/layout/' + path: value for path, value in file_manifest(ROOT / 'src/layout').items()}
    require(current == prior, 'flow layout changed: add and validate current routing comparisons before release')
    return {'unchangedFlowLayoutFiles': len(current), 'comparison': 'RC20 source bytes; no new routing execution claimed'}


def check_timing(engine):
    path = OUT / f'typography-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine,
                                     baseline_core=BASE_CORE, baseline_version=BASE_RELEASE)
    return {'cases': len(record['cases']),
            'verifiedRawSamples': sum(len(row[phase]['samples']) for row in record['cases'].values()
                                      for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False,
            'recordSHA256': digest(path)}


def check_runtime(path):
    require(path is not None and path.is_file(), 'Current runtime ZIP is required')
    with TemporaryDirectory(prefix='zugumi-rc21-runtime-') as temp:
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
    require(list(sources) == expected_ids, 'PDF: exact eight references and every new manuscript in source order')
    require(set(report['books']) == set(PAPERS), 'PDF: both paper sizes')
    totals = {}
    for paper, book in report['books'].items():
        expected_path = 'evidence/rc21/paper-' + paper + '.pdf'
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
                if page['outcome'] == 'drawn':
                    raw_path = contained_file(OUT / 'cases/current-svg', item['svgFile'], key)
                    printed_path = contained_file(OUT / 'figures', key + '.svg', key)
                    require(page['measuredSvgSHA256'] == item['svgSHA256'], key + ': PDF drawing measurement')
                    geometry.validate_saved_drawing(raw_path.read_text(), printed_path.read_text(), item['svgSHA256'], page['svgSHA256'], key)
        totals[paper] = {'pages': len(book['pages']), 'drawn': sum(page['outcome'] == 'drawn' for page in book['pages']),
                         'diagnosed': sum(page['outcome'] == 'diagnosed' for page in book['pages']), 'sha256': book['sha256']}
    require(report['physicalPrinterChecked'] is False, 'PDF: physical printer must remain unmeasured')
    return {'books': totals, 'measurementsSHA256': digest(measured_path), 'recordSHA256': digest(path),
            'pageErrorsCaptured': 'pageErrors' in report, 'physicalPrinterChecked': False}


def validate_state_stroke_receipt(ink, label, *, crossing, patches):
    require(ink['api'] == ['SVGGeometryElement.isPointInFill', 'SVGGeometryElement.isPointInStroke'],
            label + ': independent native SVG APIs')
    calibration = {'fillInside': True, 'strokeInside': True, 'fillOutside': False, 'strokeOutside': False}
    require(set(ink['calibration']) == set(calibration) and all(ink['calibration'][key] is value
            for key, value in calibration.items()), label + ': uncalibrated browser marker geometry')
    glyph, candidate, grid = ink['glyph'], ink['candidate'], ink['grid']
    for box in (glyph, candidate):
        require(set(box) == {'left', 'right', 'top', 'bottom'} and all(finite(value) for value in box.values())
                and box['left'] < box['right'] and box['top'] < box['bottom'], label + ': finite measured glyph/candidate')
    expected = {'left': glyph['left'] - .25, 'right': glyph['right'] + .25,
                'top': glyph['top'] - .2, 'bottom': glyph['bottom'] + .2}
    require(candidate == expected and grid == {'left': glyph['right'] - .2, 'right': candidate['right'],
            'top': candidate['top'], 'bottom': candidate['bottom'], 'step': .02}, label + ': exact measured candidate/sampling strip')
    samples = (floor((grid['right']-grid['left']+1e-8)/grid['step'])+1) * (floor((grid['bottom']-grid['top']+1e-8)/grid['step'])+1)
    require(type(ink['samples']) is int and ink['samples'] == samples and samples > 0
            and type(ink['fillHits']) is int and ink['fillHits'] == 0
            and type(ink['strokeHits']) is int and 0 <= ink['strokeHits'] <= samples
            and (ink['strokeHits'] > 0) is crossing, label + ': native fill/stroke observations')
    require(ink['marker'] == {'path': 'M 19,7 L9,13 L14,7 L9,1 Z', 'refX': 19, 'refY': 7,
            'markerUnits': 'userSpaceOnUse', 'strokeWidth': 1, 'linejoin': 'miter', 'miterlimit': 4, 'angle': 0},
            label + ': actual marker geometry and stroke style')
    witness = ink['witness']
    require(witness['marker'] == {'x': 8.65, 'y': 12.66} and witness['inFill'] is False and witness['inStroke'] is True,
            label + ': native stroke-only witness')
    inside = lambda point: (candidate['left'] <= point['x'] <= candidate['right']
                            and candidate['top'] <= point['y'] <= candidate['bottom'])
    require(all(finite(value) for value in witness['text'].values()) and witness['inCandidate'] is crossing
            and inside(witness['text']) is crossing, label + ': stroke witness/candidate relation')
    expected_x = glyph['right'] + (.05 if crossing else .4)
    expected_y = (glyph['top'] + glyph['bottom']) / 2 + 5.66
    require(abs(witness['text']['x'] - expected_x) < .0001 and abs(witness['text']['y'] - expected_y) < .0001,
            label + ': exact counterfactual marker offset')
    if crossing:
        first = ink['firstStroke']
        require(not patches and isinstance(first, dict) and inside(first['text']), label + ': intersecting stroke was hidden')
        require(all(finite(value) for point in (first['text'], first['marker']) for value in point.values()),
                label + ': finite first native stroke hit')
        for axis in ('x', 'y'):
            require(abs(first['text'][axis] - first['marker'][axis] - witness['text'][axis] + witness['marker'][axis]) < .0001,
                    label + ': hit coordinates use a different marker transform')
    else:
        require(ink['firstStroke'] is None and len(patches) == 1, label + ': false marker-box collision was not resolved')
        patch = patches[0]
        actual = {'left': patch['x'], 'right': patch['x'] + patch['width'], 'top': patch['y'], 'bottom': patch['y'] + patch['height']}
        require(all(abs(actual[field] - candidate[field]) < .0001 for field in candidate),
                label + ': sampled candidate differs from actual paper patch')


def check_state_background(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_state_label_background_rc21')
    path = OUT / 'state' / f'label-background-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'state background', before=BASE_CORE)
    require(record['moduleSHA256'] == digest(ROOT / 'src/native-state-label-background.ts')
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_state_label_background_rc21.py'), 'state background: tested source/inspector')
    require(record['markerModuleSHA256'] == digest(ROOT / 'src/native-marker-ink.ts'), 'state background: actual marker ink helper')
    with TemporaryDirectory(prefix='zugumi-state-background-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_state_label_background.ts'), '--target', 'browser', '--outfile', str(probe)],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        require(record['probeSHA256'] == digest(probe), 'state background: actual transitive probe')
    sources = {'three-lines': 'state-fit-edge-lr', 'single-line': 'state-fit-description-lr'}
    controls = set(inspector.CONTROLS)
    required = {'available', 'coloured-paper', 'short-paper', 'transparent-paper', 'authored-fill', 'authored-opacity',
                'authored-default-opacity', 'authored-source-style', 'other-edge', 'other-shape', 'unknown-marker',
                'missing-owner', 'duplicate-owner', 'transformed-label', 'arrowhead-under-text', 'arrow-stroke-under-text',
                'arrow-stroke-intersection', 'css-marker', 'marker-css-transform'}
    require(required <= controls and len(controls) == len(inspector.CONTROLS), 'state background: mandatory rejection controls')
    require(set(record['inputs']) == set(sources) and set(record['fixed']) == set(sources)
            and set(record['controls']) == {kind + '-' + control for kind in sources for control in controls}, 'state background: exact capture inventory')
    positive = {'available': 'rgb(255, 255, 255)', 'coloured-paper': 'rgb(237, 242, 247)', 'short-paper': 'rgb(238, 238, 255)',
                'arrow-stroke-under-text': 'rgb(255, 255, 255)'}
    for kind, name in sources.items():
        source = (ROOT / 'fixtures/state-identifier-fit-cases' / (name + '.mmd')).read_text()
        source_hash = sha256(source.encode()).hexdigest()
        row = record['inputs'][kind]
        saved_native(path, row, source, name + ' integrated')
        actual = state_background_patches(ET.fromstring(contained_file(path.parent, row['svgFile'], name).read_text()))
        require(row['sourcePreserved'] and row['fits'] and row['paperPatches'] == len(actual) and actual,
                name + ': selected SDK SVG lacks integrated text protection')
        for control in controls:
            key = kind + '-' + control
            value = record['controls'][key]
            altered_source = source + '\nclassDef custom fill:#ffeedd\nclass A custom' if control == 'authored-source-style' else source
            require(value['sourceSHA256'] == source_hash and value['controlSourceSHA256'] == sha256(altered_source.encode()).hexdigest()
                    and value['idempotent'] is True, key + ': exact source/control/idempotence')
            before, after = value['before'], value['after']
            require(before['staticInkSHA256'] == after['staticInkSHA256'] and before['geometry'] == after['geometry'], key + ': original drawing/geometry changed')
            parsed = {}
            for phase, snapshot in (('before', before), ('after', after)):
                saved = contained_file(path.parent, snapshot['svgFile'], key)
                require(digest(saved) == snapshot['svgSHA256'], key + ': saved SVG bytes')
                parsed[phase] = ET.fromstring(saved.read_text())
            require(without_svg_marks(parsed['before'], 'data-zg-state-label-background') == without_svg_marks(parsed['after'], 'data-zg-state-label-background'),
                    key + ': existing SVG elements, paint, text or coordinates changed')
            require(not state_background_patches(parsed['before']), key + ': counterfactual already patched')
            patches = state_background_patches(parsed['after'])
            require(patches == after['patches'], key + ': actual paper patch metadata')
            if control in positive:
                require((control == 'arrow-stroke-under-text' or before['geometry']['complete'] is True) and len(patches) == 1
                        and value['protectedLabels'] == len({patch['owner'] for patch in patches}), key + ': incomplete or absent protection')
                require(all(patch['fill'] == positive[control] and patch['opacity'] == '1' for patch in patches), key + ': actual opaque paper colour')
            else:
                require(value['protectedLabels'] == 0 and not patches and before['svgSHA256'] == after['svgSHA256'], key + ': unsafe or author-styled label changed')
            if control in ('arrow-stroke-under-text', 'arrow-stroke-intersection'):
                validate_state_stroke_receipt(value['browserInkAudit'], key,
                    crossing=control == 'arrow-stroke-intersection', patches=patches)
        pair = record['fixed'][kind]
        require(set(pair) == {'before', 'after'}, name + ': fixed comparison phases')
        for phase, row in pair.items():
            saved_native(path, row, source, name + '-fixed-' + phase)
            raw = contained_file(path.parent, row['svgFile'], name).read_text()
            require(not state_background_patches(ET.fromstring(raw)), name + ': fixed drawing received new paper patches')
        validate_pair_meaning(pair['before'], pair['after'], name + '-fixed', fixed=True)
        require(pair['before']['dimensions'] == pair['after']['dimensions'] and pair['before']['backgrounds'] == pair['after']['backgrounds'],
                name + ': fixed physical size or background appearance changed')
    return {'integratedCases': len(sources), 'controls': len(record['controls']), 'positive': len(sources) * len(positive),
            'safeRejections': len(sources) * (len(controls) - len(positive)), 'fixedControls': len(sources),
            'nativeStrokeBoundaryControls': len(sources) * 2,
            'strokeBoundaryScope': 'Native SVG fill/stroke APIs inspect a boundary strip and an explicit stroke witness. The mutated endpoint controls test local marker clearance; they do not claim a complete graph geometry audit.',
            'controlBaseline': 'Current rendered SVG with only this feature\'s tagged paper patches removed; fixed controls compare actual RC20 and RC21 cores.',
            'recordSHA256': digest(path)}


def check_caption_frames(engine):
    path = OUT / 'sequence' / f'caption-frames-{engine}.json'
    record = read(path)
    geometry.validate_environment(record['environment'], engine)
    require(record['externalRequests'] == [] and record.get('pageErrors') == [], 'caption frames: external requests or missing/error capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_clearance_frames.py'), 'caption frames: measured inspector bytes')
    source_path = ROOT / 'fixtures/sequence-typography-cases/seq-english-six-caption.mmd'
    require(record['sourceSHA256'] == digest(source_path), 'caption frames: source bytes')
    modules = ('native-sequence-caption.ts', 'native-sequence-caption-frame.ts', 'native-sequence-caption-lane.ts', 'native-sequence-caption-ink.ts')
    require(record['moduleSHA256'] == {name: digest(ROOT / 'src' / name) for name in modules}, 'caption frames: actual tested modules')
    baseline_hashes = {}
    archived = read(ROOT / 'evidence/rc19/verification.json')
    for paper in PAPERS:
        relative = f'cases/current-svg/seq-english-six-caption-{paper}.svg'
        expected = archived['evidenceSHA256'][relative]
        require(digest(ROOT / 'evidence/rc19' / relative) == expected, 'caption frames: archived input SVG bytes')
        baseline_hashes[paper] = expected
    require(record.get('baselineSVGSHA256') == baseline_hashes, 'caption frames: exact RC19 artwork inputs')
    with TemporaryDirectory(prefix='zugumi-rc20-probe-') as temporary:
        bundle = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_caption.ts'), '--target', 'browser', '--outfile', str(bundle)],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        require(record.get('probeSHA256') == digest(bundle), 'caption frames: tested transitive probe bytes')
    controls = ('available', 'near-lifelines', 'near-notes', 'transformed-notes', 'parent-frame',
                'transformed-frame', 'unknown-tab', 'unknown-source', 'coloured-paper', 'transparent-paper',
                'activation-under-caption', 'message-under-caption')
    positives = ('available', 'coloured-paper', 'transparent-paper')
    require(set(record['controls']) == {paper + '-' + control for paper in PAPERS for control in controls}, 'caption frames: exact obstacle controls')
    for key, row in record['controls'].items():
        before, after = row['before'], row['after']
        require(row['idempotent'] is True, key + ': repeated call changed output')
        require(before['staticInkSHA256'] == after['staticInkSHA256'], key + ': message/participant/activation ink changed')
        require(len(before['frames']) == len(after['frames']), key + ': frame count')
        for old_frame, new_frame in zip(before['frames'], after['frames']):
            if old_frame is None:
                require(new_frame is None, key + ': unsupported frame changed')
                continue
            for field in ('participants', 'y', 'style'):
                require(old_frame[field] == new_frame[field], key + ': frame ' + field + ' changed')
        for audit in (before['audit'], after['audit']): validate_readability(audit, key)
        control = key[3:]
        if control in positives or key == 'A4-activation-under-caption':
            require(row['expanded'] == 1 and before['audit']['wordSplits'] == 1 and after['audit']['wordSplits'] == 0, key + ': missing local width improvement')
            require(after['audit']['signature'] == before['audit']['signature'], key + ': caption source scope changed')
            backgrounds = after['captionBackgrounds']
            if control == 'transparent-paper':
                require(backgrounds == [], key + ': transparent paper became opaque')
            else:
                color = 'rgb(237, 242, 247)' if control == 'coloured-paper' else 'rgb(255, 255, 255)'
                require(backgrounds and all(rect['fill'] == color and all(finite(rect[field]) for field in ('x', 'y', 'width', 'height'))
                                           and rect['width'] > 0 and rect['height'] > 0 for rect in backgrounds), key + ': caption paper background')
        else:
            require(row['expanded'] == 0 and before['backgroundStrippedSVGSHA256'] == after['backgroundStrippedSVGSHA256'],
                    key + ': frame/words changed beyond a verified paper background')
        require(before['activations'] == after['activations'], key + ': original activation ink changed')
        for rect in after['captionBackgrounds']:
            for bar in after['activations']:
                radius = bar['stroke'] / 2
                require(finite(radius) and radius >= 0 and not (
                    rect['x'] < bar['x'] + bar['width'] + radius and rect['x'] + rect['width'] > bar['x'] - radius
                    and rect['y'] < bar['y'] + bar['height'] + radius and rect['y'] + rect['height'] > bar['y'] - radius),
                    key + ': caption paper hides activation stroke')
    return {'controls': len(record['controls']), 'positive': len(PAPERS) * len(positives) + 1, 'safeRejections': len(PAPERS) * (len(controls) - len(positives)) - 1,
            'recordSHA256': digest(path), 'pageErrorsCaptured': 'pageErrors' in record,
            'controlBaseline': 'Actual RC19 SVG artwork retained in the RC20 archive, tested by the current source-module probe.'}


def check_caption_ink(engine):
    path = OUT / 'sequence' / f'caption-ink-{engine}.json'
    record = read(path)
    geometry.validate_environment(record['environment'], engine)
    require(record['pageErrors'] == [] and record['externalRequests'] == [], 'caption ink: offline error-free capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_caption_ink.py'), 'caption ink: measured inspector bytes')
    modules = ('native-sequence-caption.ts', 'native-sequence-caption-frame.ts', 'native-sequence-caption-ink.ts')
    require(record['moduleSHA256'] == {name: digest(ROOT / 'src' / name) for name in modules}, 'caption ink: measured source modules')
    with TemporaryDirectory(prefix='zugumi-caption-ink-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_caption.ts'), '--target', 'browser', '--outfile', str(probe)],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        require(record['probeSHA256'] == digest(probe), 'caption ink: actual transitive probe')
    cases = {'seq-caption-nested-six': ('sequence-caption-cases', 'processing remains'),
             'seq-english-six-caption': ('sequence-typography-cases', 'pre-approved records remain')}
    controls = ('available', 'coloured-paper', 'transparent-paper', 'styled-caption', 'activation-under-caption',
                'message-under-caption', 'sibling-frame', 'own-frame-edge', 'transformed-caption', 'unknown-source', 'ambiguous-source')
    positive = {'available', 'coloured-paper', 'styled-caption'}
    expected = {name + '-' + paper: (name, folder, paper, label) for name, (folder, label) in cases.items() for paper in PAPERS}
    require(set(record['inputs']) == set(expected) and set(record['controls']) == {key + '-' + control for key in expected for control in controls},
            'caption ink: exact source and rejection control inventory')
    comparison_path = OUT / 'sequence' / f'sequence-clearance-{engine}.json'
    compared = read(comparison_path)
    validate_receipt(compared, digest(ROOT / 'dist/zugumi.js'), engine, 'caption ink integration', before=BASE_CORE)
    historical_path = ROOT / 'evidence/rc20/sequence' / f'sequence-typography-{engine}.json'
    historical = read(historical_path)
    history = read(ROOT / 'evidence/rc20/verification.json')
    require(digest(historical_path) == history['evidenceSHA256'][f'sequence/sequence-typography-{engine}.json'],
            'caption ink: archived RC19-input receipt')
    validate_receipt(historical, BASE_CORE, engine, 'caption ink historical inputs',
                     before=history['browserChecks']['previousCoreSHA256'])
    for key, (name, folder, paper, label) in expected.items():
        entry = record['inputs'][key]
        baseline_row = historical['cases'][key]['before']
        source = (ROOT / 'fixtures' / folder / (name + '.mmd')).read_text()
        actual_path = historical_path.parent / baseline_row['svgFile']
        require(entry == {'id': name, 'paper': paper, 'inputSVGPath': actual_path.relative_to(ROOT).as_posix(),
                          'inputSVGSHA256': digest(actual_path), 'sourceSHA256': sha256(source.encode()).hexdigest()}
                and entry['inputSVGSHA256'] == baseline_row['svgSHA256'], key + ': actual RC19 comparison input')
        original = ET.fromstring(actual_path.read_text())
        wrapper = next((child for child in original if child.tag.rsplit('}', 1)[-1] == 'g'
                        and re.fullmatch(r'scale\([\d.e+-]+\)', child.get('transform', ''))), None)
        scale = float(wrapper.get('transform')[6:-1]) if wrapper is not None else 1
        require(finite(scale) and scale > 0, key + ': recorded native placement scale')
        for control in controls:
            row = record['controls'][key + '-' + control]
            altered_source = source.replace(label, 'Another condition') if control == 'unknown-source' else (
                source + '\nopt ' + label.replace(' ', '<br/>', 1) + '\nend\n' if control == 'ambiguous-source' else source)
            require(row['source'] == altered_source and row['sourceSHA256'] == sha256(altered_source.encode()).hexdigest()
                    and row['inputLayoutScale'] == scale and row['idempotent'] is True, key + ': exact control source/scale/idempotence')
            before, after = row['before'], row['after']
            color = 'rgb(24, 33, 43)' if control == 'coloured-paper' else 'rgb(255, 255, 255)'
            validate_stationary_caption_pair(before, after, key + '-' + control, positive=control in positive, color=color)
            for phase, snapshot in (('before', before), ('after', after)):
                saved = contained_file(path.parent, snapshot['svgFile'], key)
                require(digest(saved) == snapshot['svgSHA256'], key + ': saved control SVG bytes')
                svg = ET.fromstring(saved.read_text())
                validate_catalogue_svg(saved.read_text(), {'svgSHA256': snapshot['svgSHA256'],
                    'reportedWidthPt': float(svg.get('width').removesuffix('pt')), 'reportedHeightPt': float(svg.get('height').removesuffix('pt'))},
                    [caption['text'] for caption in snapshot['caption']], key + '-' + phase)
                validate_readability(snapshot['audit'], key)
                for caption in snapshot['caption']:
                    identity = svg_identity(ET.fromstring(caption['svg']))
                    matches = [(owner, child) for owner in svg.iter() for child in owner if svg_identity(child) == identity]
                    require(len(matches) == 1, key + ': exact saved caption text/style')
                    owner, child = matches[0]
                    index = list(owner).index(child)
                    adjacent = list(owner)[index - 1] if index > 0 else None
                    actual_patch = adjacent if adjacent is not None and 'data-zg-sequence-caption-background' in adjacent.attrib else None
                    require((actual_patch is None) == (caption['patch'] is None), key + ': actual adjacent paper patch')
                    if actual_patch is not None:
                        require(all(abs(float(actual_patch.get(field)) - caption['patch'][field]) < .001 for field in ('x', 'y', 'width', 'height'))
                                and actual_patch.get('style') == caption['patch']['style'], key + ': saved patch geometry/paint')
    return {'inputs': len(expected), 'controls': len(record['controls']), 'protected': len(expected) * len(positive),
            'safeRejections': len(expected) * (len(controls) - len(positive)),
            'controlBaseline': 'Actual RC19 SVG inputs retained in RC20 and tested by the current source-module probe; final SDK adoption is checked in the current-core typography comparison.',
            'historicalInputCoreSHA256': historical['beforeSHA256'], 'integrationCoreSHA256': compared['coreSHA256'], 'integrationRecordSHA256': digest(comparison_path),
            'recordSHA256': digest(path)}


def check_caption_fallback(engine, core):
    path = OUT / 'sequence' / f'caption-fallback-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'caption fallback', before=BASE_CORE)
    source = (ROOT / 'fixtures/sequence-caption-cases/seq-caption-par-eight.mmd').read_text().replace(
        'AuthenticationService', 'AuthenticationAuthorizationService')
    require(record['source'] == source and record['sourceSHA256'] == sha256(source.encode()).hexdigest(),
            'caption fallback: exact crowded condition source')
    require(set(record['records']) == {'before', 'after'}, 'caption fallback: comparison phases')
    for phase, row in record['records'].items():
        saved_native(path, row, source, 'caption fallback ' + phase)
    before, after = record['records']['before'], record['records']['after']
    checked = validate_pair_meaning(before, after, 'caption fallback')
    require(checked['semanticComparisonAvailable'] and after['blankRows'] == [],
            'caption fallback: original meaning and no temporary visible rows')
    typography.validate_trials(after['native'], {'after': after['dimensions']}, 'caption fallback', 4)
    trial = next(row for row in after['native']['trials'] if row['strategy'] == 'sequence-fragments')
    require(trial['rendered'] and not trial['selected'] and 'wordSplits' not in trial,
            'caption fallback: unsafe candidate must be rejected without invented measurement')
    return {'controls': 1, 'semanticComparisonAvailable': True, 'temporaryRows': 0,
            'recordSHA256': digest(path)}


ER_ROLES = ('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment')


def er_cell_issues(row, label):
    require(row['coordinateSpace'] == 'svg-root' and isinstance(row['tables'], list) and row['tables'],
            label + ': measured ER coordinate space/tables')
    issues = []
    names = [table['name'] for table in row['tables']]
    require(len(set(names)) == len(names), label + ': ambiguous table identity')
    def box(value):
        require(set(value) == {'x', 'y', 'width', 'height'} and all(finite(v) for v in value.values())
                and value['width'] >= 0 and value['height'] >= 0, label + ': finite ER bounds')
        return value
    def outside(inner, outer):
        return (inner['x'] < outer['x'] - 1 or inner['y'] < outer['y'] - 1
                or inner['x'] + inner['width'] > outer['x'] + outer['width'] + 1
                or inner['y'] + inner['height'] > outer['y'] + outer['height'] + 1)
    for table in row['tables']:
        outer = box(table['box'])
        title = table['title']
        require(title['text'] == table['name'] and title['kind'] == 'name' and title['rowIndex'] == -1,
                label + ': table title role')
        require(not outside(box(title['box']), outer), label + ': title outside table')
        require(table['layout'] in ('columns', 'stacked') and isinstance(table['reflow'], bool), label + ': table layout')
        for rule in table['dividers']:
            box(rule)
        for index, record in enumerate(table['rows']):
            area = box(record['box'])
            require(type(record['index']) is int and record['index'] == index and not outside(area, outer),
                    label + ': attribute record identity/bounds')
            cells = record['cells']
            require(tuple(cell['kind'] for cell in cells) == ER_ROLES, label + ': attribute role inventory')
            for cell in cells:
                require(type(cell['rowIndex']) is int and cell['rowIndex'] == index,
                        label + ': attribute was assigned to another record')
                require('label' in cell['elementClass'].split() and cell['kind'] in cell['elementClass'].split(),
                        label + ': actual cell class/role')
                bounds = box(cell['box'])
                if not cell['text'].strip():
                    continue
                require(finite(cell['fontPt']) and cell['fontPt'] > 0, label + ': actual cell font')
                if outside(bounds, area):
                    issues.append({'table': table['name'], 'row': index, 'kind': cell['kind'], 'issue': 'wrong-row'})
                for rule in table['dividers']:
                    if rule['width'] < .2 and rule['height'] > 2 and bounds['x'] < rule['x'] - 1 and bounds['x'] + bounds['width'] > rule['x'] + 1:
                        issues.append({'table': table['name'], 'row': index, 'kind': cell['kind'], 'issue': 'crossed-column'})
            filled = [cell for cell in cells if cell['text'].strip()]
            for at, first in enumerate(filled):
                for second in filled[at + 1:]:
                    a, b = first['box'], second['box']
                    if (min(a['x'] + a['width'], b['x'] + b['width']) - max(a['x'], b['x']) > 1
                            and min(a['y'] + a['height'], b['y'] + b['height']) - max(a['y'], b['y']) > 1):
                        issues.append({'table': table['name'], 'row': index,
                                       'kind': [first['kind'], second['kind']], 'issue': 'cell-overlap'})
    return issues


def er_semantic_tables(row, label):
    def meaning(cell):
        painted = []
        for run in cell['paint']:
            require(len(run) == 6 and all(isinstance(value, str) for value in run), label + ': recorded text paint')
            painted.extend((char, tuple(run[1:])) for char in run[0] if not char.isspace())
        require(''.join(char for char, _ in painted) == ''.join(cell['text'].split()), label + ': incomplete painted cell text')
        return cell['rowIndex'], cell['kind'], cell['text'], tuple(painted)
    return sorted((table['name'], meaning(table['title']),
                   tuple(tuple(meaning(cell) for cell in record['cells']) for record in table['rows']),
                   tuple(table['colors'])) for table in row['tables'])


def er_plain_record(row):
    result = deepcopy(row)
    result.pop('tables', None)
    return result


def validate_er_record_pair(before, after, label, *, fixed=False):
    require(before['sourceSHA256'] == after['sourceSHA256'], label + ': ER original source changed')
    native.validate_er_pair(er_plain_record(before), er_plain_record(after), label, fixed=fixed)
    er_cell_issues(before, label + ' before')
    require(not er_cell_issues(after, label + ' after'), label + ': ER cell is outside its record, column or overlaps another cell')
    require(er_semantic_tables(before, label) == er_semantic_tables(after, label),
            label + ': type, key, name, comment, record association or paint changed')
    def header_counts(row):
        return {table['name']: sum(rule['width'] > 2 and rule['height'] < .2 for rule in table['dividers'])
                for table in row['tables']}
    require(header_counts(before) == header_counts(after), label + ': duplicated table header ink changed')
    for table in after['tables']:
        for cell in [table['title'], *(cell for record in table['rows'] for cell in record['cells'])]:
            if cell['text'].strip():
                require(finite(cell['fontPt']) and cell['fontPt'] >= 7.99, label + ': actual saved cell font below 8pt')
    if fixed:
        sys.path.insert(0, str(ROOT / 'tests'))
        compare = import_module('inspect_saved_er_paper_fit').compare_measurements
        old, new = deepcopy(before['tables']), deepcopy(after['tables'])
        for table in old + new:
            table.pop('nodeId', None)
        compare(old, new, label + ': fixed table geometry')
        compare(before['captions'], after['captions'], label + ': fixed relation caption geometry')


def saved_er(path, row, source, label):
    legacy = deepcopy(row)
    legacy['tables'] = [{**table, 'cells': [{**cell, 'kind': cell['elementClass']}
                        for cell in [table['title'], *(cell for record in table['rows'] for cell in record['cells'])]]}
                       for table in row['tables']]
    saved_native(path, legacy, source, label)
    svg = ET.fromstring(contained_file(path.parent, row['svgFile'], label).read_text())
    actual = [node for node in svg.iter() if node.tag.rsplit('}', 1)[-1] == 'g' and 'node' in node.get('class', '').split()]
    require(len(actual) == len(row['tables']), label + ': actual table count')
    for node, table in zip(actual, row['tables']):
        require(node.get('id') == table['nodeId'] and node.get('data-zg-er-row-layout', 'columns') == table['layout'],
                label + ': saved table identity/layout')


def check_er(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_er_paper_fit')
    path = OUT / 'er' / f'er-paper-fit-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'ER paper fit', before=BASE_CORE)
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


def svg_snapshot(path, row, label):
    file = contained_file(path.parent, row['svgFile'], label)
    require(digest(file) == row['svgSHA256'], label + ': saved snapshot bytes')
    svg = ET.fromstring(file.read_text())
    tag = lambda element: element.tag.rsplit('}', 1)[-1]
    require(tag(svg) == 'svg' and not any(tag(element) in ('script', 'foreignObject', 'iframe', 'object')
            for element in svg.iter()), label + ': static SVG snapshot')
    require(not any(attribute.lower().startswith('on') for element in svg.iter()
                    for attribute in element.attrib), label + ': executable SVG snapshot')
    return svg


def strip_patches(svg, attribute):
    copy = deepcopy(svg)
    for parent in copy.iter():
        for child in list(parent):
            if attribute in child.attrib:
                parent.remove(child)
    return copy


def state_label_patch_counts(svg):
    result = []
    for group in svg.iter():
        if group.tag.rsplit('}', 1)[-1] != 'g' or 'edgeLabel' not in group.get('class', '').split():
            continue
        text = next((node for node in group.iter() if node.tag.rsplit('}', 1)[-1] == 'text'), None)
        if text is None or not ''.join(text.itertext()).strip():
            continue
        result.append({'text': ''.join(text.itertext()),
                       'patches': sum('data-zg-state-label-background' in node.attrib for node in group.iter())})
    return result


def saved_state_marker(path, row, source, label, *, fixed=False):
    require(row['sourceSHA256'] == sha256(source.encode()).hexdigest(), label + ': actual marker source')
    svg = svg_snapshot(path, row, label)
    # The marker producer explicitly records existing geometry without its
    # tagged paper rectangles. Compare that same artwork after removing only
    # those rectangles; text, markers, paths and styles stay byte-derived.
    existing = strip_patches(svg, 'data-zg-state-label-background')
    native.validate_saved_native_bytes(ET.tostring(existing, encoding='unicode'), row, label)
    typography.validate_readability_diagnostic(row, label)
    text_nodes = [element for element in svg.iter() if element.tag.rsplit('}', 1)[-1] in ('text', 'tspan')]
    require(len(row['textGeometry']) == len(text_nodes), label + ': actual text geometry inventory')
    for node, measured in zip(text_nodes, row['textGeometry']):
        require(measured['text'] == ''.join(node.itertext()) and measured['attributes'] == [node.get(field)
                for field in ('x', 'y', 'dx', 'dy', 'text-anchor', 'transform', 'font-size')],
                label + ': saved text coordinates/style')
        require(len(measured['matrix']) == 6 and all(finite(value) for value in measured['matrix']),
                label + ': finite measured text transform')
    patches = state_background_patches(svg)
    require(all(patch['fill'] == 'rgb(255, 255, 255)' and patch['opacity'] == '1' for patch in patches),
            label + ': actual opaque paper colour')
    if fixed:
        require(not patches, label + ': fixed drawing gained paper patches')
    else:
        require(row['labelPatches'] == state_label_patch_counts(svg), label + ': actual label patch counts')
    return svg


def validate_state_marker_pair(before, after, label, *, fixed=False):
    validate_pair_meaning(before, after, label, fixed=fixed)
    for field in ('geometry', 'text', 'edges', 'dimensions', 'textGeometry'):
        require(before[field] == after[field], label + ': existing ' + field + ' changed')
    require(after['minPaintPt'] >= before['minPaintPt'] - .01, label + ': marker protection changed text size')


def validate_native_stroke_agreement(rows, label):
    expected = {(width, join, limit) for width in (0, 1, 4, 8) for join in ('miter', 'bevel') for limit in (1, 4)}
    actual = [(row['strokeWidth'], row['join'], row['miterLimit']) for row in rows]
    require(len(actual) == len(expected) and set(actual) == expected, label + ': native stroke variant inventory')
    for row in rows:
        require(type(row['strokeWidth']) is int and type(row['miterLimit']) is int
                and type(row['tested']) is int and row['tested'] == 7777 and type(row['painted']) is int
                and 0 < row['painted'] <= row['tested'] and type(row['missed']) is int and row['missed'] == 0,
                label + ': native SVG ink was missed or sampling grid changed')


def validate_marker_control_input(original, measured, control, label):
    """The counterfactual must be the recorded baseline plus one exact mutation."""
    original = strip_patches(original, 'data-zg-state-label-background')
    measured = strip_patches(measured, 'data-zg-state-label-background')
    modifications = {'bevel': ('stroke-linejoin', 'bevel'), 'thick-stroke': ('stroke-width', '8px'),
                     'round-join': ('stroke-linejoin', 'round'), 'non-scaling-stroke': ('vector-effect', 'non-scaling-stroke'),
                     'unbounded-miter': ('stroke-miterlimit', '99')}
    def styles(node):
        return dict(entry.strip().split(':', 1) for entry in node.get('style', '').split(';') if ':' in entry)
    def tips(svg):
        return [node for marker in svg.iter() if marker.tag.rsplit('}', 1)[-1] == 'marker'
                for node in marker.iter() if node.tag.rsplit('}', 1)[-1] == 'path']
    before_tips, current_tips = tips(original), tips(measured)
    require(before_tips and len(before_tips) == len(current_tips), label + ': actual marker inventory')
    if control in modifications:
        property_, wanted = modifications[control]
        for before, current in zip(before_tips, current_tips):
            old_style, current_style = styles(before), styles(current)
            require(current_style.get(property_, '').strip() == wanted, label + ': marker mutation was not applied')
            if property_ in old_style: current_style[property_] = old_style[property_]
            else: current_style.pop(property_, None)
            if current_style: current.set('style', ';'.join(key + ':' + value for key, value in current_style.items()))
            else: current.attrib.pop('style', None)
    if control == 'curved-tail':
        before = next(node for node in original.iter() if node.get('data-edge') == 'true')
        current = next(node for node in measured.iter() if node.get('data-edge') == 'true')
        require(current.get('d') == 'M0,0 C10,1 20,2 30,4', label + ': unknown curved tail was not tested')
        current.set('d', before.get('d'))
    for svg in (original, measured):
        for node in svg.iter():
            if 'style' in node.attrib:
                normalized = styles(node)
                if normalized: node.set('style', ';'.join(key + ':' + value.strip() for key, value in sorted(normalized.items())))
                else: node.attrib.pop('style')
    require(svg_identity(original) == svg_identity(measured), label + ': counterfactual differs from the actual RC20 input')


def check_state_marker(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_state_marker_clearance')
    path = OUT / 'state' / f'marker-clearance-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'state marker clearance', before=BASE_CORE)
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_state_marker_clearance.py'),
            'state marker: actual comparison inspector')
    require(record['moduleSHA256'] == {name: digest(ROOT / name) for name in (
        'src/native-marker-ink.ts', 'src/native-state-label-background.ts')}, 'state marker: actual paint implementation')
    require(record['measurementModulesSHA256'] == {name: digest(ROOT / name) for name in (
        'tests/inspect_native_orientation.py', 'tests/inspect_state_refinements.py', 'tests/inspect_native_refinements.py')},
        'state marker: transitive measurement sources')
    with TemporaryDirectory(prefix='zugumi-marker-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_state_marker_clearance.ts'), '--target', 'browser',
                        '--outfile', str(probe)], cwd=ROOT, check=True, capture_output=True)
        require(digest(probe) == record['probeSHA256'], 'state marker: actual transitive probe')
    sources = {source.stem: source.read_text() for source in inspector.manuscripts()}
    require(set(record['cases']) == set(sources) and set(record['fixed']) == set(sources),
            'state marker: exact current/baseline manuscript inventory')
    for name, source in sources.items():
        require(set(record['cases'][name]) == set(PAPERS), name + ': both physical papers')
        for paper in PAPERS:
            pair = record['cases'][name][paper]
            require(set(pair) == {'before', 'after'}, name + ': exact auto phases')
            actual_text = {}
            for phase, row in pair.items():
                svg = saved_state_marker(path, row, source, name + paper + phase)
                actual_text[phase] = [svg_identity(node) for node in svg.iter() if node.tag.rsplit('}', 1)[-1] == 'text']
            require(actual_text['before'] == actual_text['after'], name + paper + ': actual text elements or paint changed')
            validate_state_marker_pair(pair['before'], pair['after'], name + paper)
        pair = record['fixed'][name]
        require(set(pair) == {'before', 'after'}, name + ': exact fixed phases')
        actual_text = {}
        for phase, row in pair.items():
            svg = saved_state_marker(path, row, source, name + '-fixed-' + phase, fixed=True)
            actual_text[phase] = [svg_identity(node) for node in svg.iter() if node.tag.rsplit('}', 1)[-1] == 'text']
        require(actual_text['before'] == actual_text['after'], name + ': fixed text elements or paint changed')
        validate_state_marker_pair(pair['before'], pair['after'], name + '-fixed', fixed=True)
    target = record['cases']['state-compact-identifiers']['A5']
    count = lambda row: next(value['patches'] for value in row['labelPatches'] if re.sub(r'\s', '', value['text']) == 'tokenreceived')
    require(count(target['before']) == 0 and count(target['after']) == 1,
            'state marker: actual RC20 uncovered token received was not protected')
    controls = ('available', 'bevel', 'thick-stroke', 'round-join', 'non-scaling-stroke', 'unbounded-miter', 'curved-tail')
    require(tuple(inspector.CONTROLS) == controls and set(record['markerControls']) == set(controls),
            'state marker: exact positive/unsafe geometry inventory')
    source_hash = sha256(sources['state-compact-identifiers'].encode()).hexdigest()
    baseline_svg = svg_snapshot(path, target['before'], 'state marker baseline')
    for control, row in record['markerControls'].items():
        require(row['sourceSHA256'] == source_hash and row['inputSVGSHA256'] == target['before']['svgSHA256']
                and row['staticInkUnchanged'] is True and row['idempotent'] is True,
                control + ': actual RC20 source/input and idempotence')
        before, after = (svg_snapshot(path, row[phase], control + phase) for phase in ('before', 'after'))
        validate_marker_control_input(baseline_svg, before, control, control)
        require(not state_background_patches(before) and without_svg_marks(before, 'data-zg-state-label-background') ==
                without_svg_marks(after, 'data-zg-state-label-background'), control + ': protection changed existing ink')
        target_group = next(group for group in after.iter() if group.tag.rsplit('}', 1)[-1] == 'g'
                            and 'edgeLabel' in group.get('class', '').split()
                            and any(node.tag.rsplit('}', 1)[-1] == 'text' and re.sub(r'\s', '', ''.join(node.itertext())) ==
                                    'tokenreceived' for node in group.iter()))
        patches = [{field: float(node.get(field)) for field in ('x', 'y', 'width', 'height')}
                   for node in target_group.iter() if 'data-zg-state-label-background' in node.attrib]
        require(row['targetPatches'] == patches and len(patches) == int(control in ('available', 'bevel')),
                control + ': actual target protection does not match the safe control')
        all_patches = state_background_patches(after)
        require(row['protectedLabels'] == len({patch['owner'] for patch in all_patches}), control + ': protected label count')
    validate_native_stroke_agreement(record['nativeStrokeAgreement'], 'state marker')
    return {'sources': len(sources), 'conditions': len(sources) * 2, 'fixedControls': len(sources),
            'markerControls': len(controls), 'nativeStrokeVariants': len(record['nativeStrokeAgreement']),
            'nativeStrokePoints': sum(row['tested'] for row in record['nativeStrokeAgreement']),
            'missedNativeInkPoints': 0, 'samplingScope': 'Sixteen supported polygon stroke styles on a half-unit SVG grid; this is a finite cross-check, not a proof for every SVG marker.',
            'recordSHA256': digest(path)}


def validate_sequence_clearance_pair(before, after, label, *, kind, control):
    for field in ('staticInkSHA256', 'activations', 'text'):
        require(before[field] == after[field], label + ': activation, message or participant ink changed')
    require(len(before['frames']) == len(after['frames']), label + ': frame inventory changed')
    for old, new in zip(before['frames'], after['frames']):
        if old is None:
            require(new is None, label + ': incomplete frame changed')
            continue
        require(new is not None and all(old[field] == new[field] for field in ('participants', 'y', 'style')),
                label + ': participants, event time or line style changed')
        require(all(finite(row[field]) for row in (old, new) for field in ('left', 'right'))
                and new['left'] <= old['left'] and new['right'] >= old['right'], label + ': frame lost its original extent')
    validate_readability(before['audit'], label + ' before')
    validate_readability(after['audit'], label + ' after')
    positive = control in ('available', 'right-activation', 'scaled-activation', 'coloured-paper', 'transparent-paper')
    if kind == 'activation':
        if positive:
            require(before['audit']['wordSplits'] == 1 and after['audit']['complete']
                    and after['audit']['wordSplits'] == 0, label + ': condition did not recover')
            if control == 'transparent-paper':
                require(not after['backgrounds'], label + ': transparent paper became opaque')
            else:
                color = 'rgb(24, 33, 43)' if control == 'coloured-paper' else 'rgb(255, 255, 255)'
                require(after['backgrounds'] and all(rect['fill'] == color for rect in after['backgrounds']),
                        label + ': actual paper colour')
        else:
            require(before['backgroundStrippedSVGSHA256'] == after['backgroundStrippedSVGSHA256'],
                    label + ': unsafe caption movement')
        for rect in after['backgrounds']:
            require(all(finite(rect[field]) for field in ('x', 'y', 'width', 'height'))
                    and rect['width'] > 0 and rect['height'] > 0, label + ': finite caption protection')
            for bar in after['activations']:
                area, padding = bar['box'], bar['stroke'] / 2
                require(finite(padding) and padding >= 0 and all(finite(value) for value in area.values()),
                        label + ': measured activation stroke')
                require(not (rect['x'] < area['x'] + area['width'] + padding and rect['x'] + rect['width'] > area['x'] - padding
                             and rect['y'] < area['y'] + area['height'] + padding and rect['y'] + rect['height'] > area['y'] - padding),
                        label + ': paper obscures an activation including its stroke')
    elif control == 'valid':
        require(after['audit']['complete'] and after['audit']['measuredLabels'] == 1
                and after['audit']['details'][0]['lines'] == ['Authentication', '', 'Service is ready'],
                label + ': authored blank boundary/multiplicity changed')
    else:
        require(not after['audit']['complete'] and after['audit']['reasons'],
                label + ': unverifiable blank treated as a measured zero')


def validate_sequence_snapshot(svg, row, label):
    """Reconcile actual rect paint, transformed bounds and frame membership."""
    tag = lambda node: node.tag.rsplit('}', 1)[-1]
    parents = {child: owner for owner in svg.iter() for child in owner}
    def multiply(a, b):
        return (a[0]*b[0]+a[2]*b[1], a[1]*b[0]+a[3]*b[1], a[0]*b[2]+a[2]*b[3],
                a[1]*b[2]+a[3]*b[3], a[0]*b[4]+a[2]*b[5]+a[4], a[1]*b[4]+a[3]*b[5]+a[5])
    def matrix(node):
        if node is svg: return (1, 0, 0, 1, 0, 0)
        value = node.get('transform', '')
        operations = re.findall(r'([A-Za-z]+)\(([^)]*)\)', value)
        require(not re.sub(r'[A-Za-z]+\([^)]*\)', '', value).strip(), label + ': unknown rectangle transform')
        current = (1, 0, 0, 1, 0, 0)
        for operation, arguments in operations:
            values = [float(value) for value in re.split(r'[\s,]+', arguments.strip()) if value]
            require(all(finite(value) for value in values), label + ': finite rectangle transform')
            if operation == 'matrix' and len(values) == 6: transform = tuple(values)
            elif operation == 'translate' and len(values) in (1, 2): transform = (1, 0, 0, 1, values[0], values[1] if len(values) == 2 else 0)
            elif operation == 'scale' and len(values) in (1, 2): transform = (values[0], 0, 0, values[-1], 0, 0)
            elif operation == 'rotate' and len(values) in (1, 3):
                angle = values[0] * pi / 180
                transform = (cos(angle), sin(angle), -sin(angle), cos(angle), 0, 0)
                if len(values) == 3:
                    transform = multiply(multiply((1, 0, 0, 1, values[1], values[2]), transform), (1, 0, 0, 1, -values[1], -values[2]))
            else: raise ValueError(label + ': unsupported rectangle transform')
            current = multiply(current, transform)
        return multiply(matrix(parents[node]), current)
    def rect_box(node):
        require(tag(node) == 'rect', label + ': paper or activation is not a rectangle')
        x, y, width, height = [float(node.get(field, '0')) for field in ('x', 'y', 'width', 'height')]
        a, b, c, d, e, f = matrix(node)
        points = [(a*px+c*py+e, b*px+d*py+f) for px, py in ((x,y),(x+width,y),(x,y+height),(x+width,y+height))]
        left, top = min(p[0] for p in points), min(p[1] for p in points)
        return {'x': left, 'y': top, 'width': max(p[0] for p in points)-left, 'height': max(p[1] for p in points)-top}
    def same_box(actual, measured):
        require(all(finite(measured[field]) and abs(actual[field]-measured[field]) < .001 for field in actual),
                label + ': actual rectangle coordinates differ from observation')
    def style(node, key):
        while node is not None:
            fields = dict(entry.strip().split(':', 1) for entry in node.get('style', '').split(';') if ':' in entry)
            if key in fields or node.get(key) is not None:
                return re.sub(r'\s*!important\s*$', '', fields.get(key, node.get(key))).strip()
            node = parents.get(node)
        return None
    bars = [node for node in svg.iter() if tag(node) == 'rect' and node.get('class', '').startswith('activation')]
    require(len(bars) == len(row['activations']), label + ': actual activation inventory')
    for node, observed in zip(bars, row['activations']):
        require(svg_identity(node) == svg_identity(ET.fromstring(observed['svg'])), label + ': activation SVG/paint changed')
        same_box(rect_box(node), observed['box'])
        a, b, c, d, _, _ = matrix(node)
        total, determinant = a*a+b*b+c*c+d*d, a*d-b*c
        scale = sqrt((total+sqrt(max(0, total*total-4*determinant*determinant)))/2)
        stroke = geometry.numeric(style(node, 'stroke-width') or '1', label) * scale
        require(finite(observed['stroke']) and abs(stroke-observed['stroke']) < .001, label + ': transformed activation stroke differs')
    patches = [node for node in svg.iter() if 'data-zg-sequence-caption-background' in node.attrib]
    require(len(patches) == len(row['backgrounds']), label + ': actual paper patch inventory')
    for node, observed in zip(patches, row['backgrounds']):
        same_box(rect_box(node), observed)
        require(css_color(style(node, 'fill')) == observed['fill'] and style(node, 'opacity') in (None, '1')
                and style(node, 'fill-opacity') in (None, '1'), label + ': actual opaque paper paint')
    frames = []
    for group in svg.iter():
        if group.get('data-et') != 'control-structure': continue
        def owner(node):
            while node is not None and node.get('data-et') != 'control-structure': node = parents.get(node)
            return node
        lines = [node for node in group.iter() if tag(node) == 'line' and 'loopLine' in node.get('class', '').split()
                 and owner(node) is group]
        if len(lines) < 4:
            frames.append(None)
            continue
        left, right = float(lines[0].get('x1')), float(lines[0].get('x2'))
        frames.append({'left': left, 'right': right, 'y': [[node.get('y1'), node.get('y2')] for node in lines],
                       'participants': sorted(node.get('name') for node in svg.iter() if tag(node) == 'line'
                           and 'actor-line' in node.get('class', '').split() and left <= float(node.get('x1')) <= right),
                       'style': [[node.get(field) for field in ('stroke', 'stroke-width', 'stroke-dasharray')] for node in lines]})
    require(row['frames'] == frames, label + ': actual frame extent/participant/line inventory')
    require(row['text'] == re.sub(r'[\s\u200b]', '', ''.join(svg.itertext())), label + ': actual visible text inventory')


def check_sequence_clearance(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_clearance_controls')
    path = OUT / 'sequence' / f'clearance-controls-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence clearance controls', before=BASE_CORE)
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_clearance_controls.py'),
            'sequence clearance: actual control inspector')
    modules = ('native-sequence-caption.ts', 'native-sequence-caption-frame.ts', 'native-sequence-caption-lane.ts',
               'native-sequence-caption-ink.ts', 'native-sequence-blank-lines.ts', 'native-sequence-readability.ts', 'native-label-readability.ts')
    require(record['moduleSHA256'] == {name: digest(ROOT / 'src' / name) for name in modules},
            'sequence clearance: actual measured source modules')
    with TemporaryDirectory(prefix='zugumi-clearance-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_caption.ts'), '--target', 'browser',
                        '--outfile', str(probe)], cwd=ROOT, check=True, capture_output=True)
        require(digest(probe) == record['probeSHA256'], 'sequence clearance: current transitive probe')
    kinds = {'activation': ('seq-caption-critical-six', inspector.ACTIVATION_CONTROLS),
             'blank': ('seq-caption-authored-six', inspector.BLANK_CONTROLS)}
    expected = {kind + '-' + paper + '-' + control for kind, (_, controls) in kinds.items()
                for paper in PAPERS for control in controls}
    require(set(record['inputs']) == {kind + '-' + paper for kind in kinds for paper in PAPERS}
            and set(record['controls']) == expected and len(expected) == 50, 'sequence clearance: exact control inventory')
    historical = read(ROOT / 'evidence/rc20/sequence' / f'sequence-typography-{engine}.json')
    current = read(OUT / 'sequence' / f'sequence-clearance-{engine}.json')
    validate_receipt(current, core, engine, 'sequence clearance integrated inputs', before=BASE_CORE)
    require(historical['coreSHA256'] == BASE_CORE, 'sequence clearance: actual baseline core')
    for kind, (name, controls) in kinds.items():
        source = (ROOT / 'fixtures/sequence-caption-cases' / (name + '.mmd')).read_text()
        for paper in PAPERS:
            key = kind + '-' + paper
            entry = record['inputs'][key]
            original_row = (historical if kind == 'activation' else current)['cases'][name + '-' + paper]['after']
            directory = ROOT / 'evidence/rc20/sequence' if kind == 'activation' else OUT / 'sequence'
            original_file = contained_file(directory, original_row['svgFile'], key)
            require(entry == {'id': name, 'paper': paper, 'inputSVGPath': original_file.relative_to(ROOT).as_posix(),
                    'inputSVGSHA256': digest(original_file), 'sourceSHA256': sha256(source.encode()).hexdigest()}
                    and entry['inputSVGSHA256'] == original_row['svgSHA256'], key + ': actual SDK input bytes')
            original = ET.fromstring(original_file.read_text())
            wrapper = next((child for child in original if child.tag.rsplit('}', 1)[-1] == 'g'
                            and re.fullmatch(r'scale\([\d.e+-]+\)', child.get('transform', ''))), None)
            scale = float(wrapper.get('transform')[6:-1]) if wrapper is not None else 1
            for control in controls:
                row = record['controls'][key + '-' + control]
                altered = source
                if control == 'source-no-blank': altered = source.replace('<br/><br/>', '<br/>', 1)
                if control == 'author-zero-width': altered = source.replace('<br/><br/>', '<br/>\u200b<br/>', 1)
                if control == 'whitespace-source': altered = source.replace('Authentication<br/><br/>Service is ready', '   ', 1)
                if control == 'unsupported-source': altered = source.replace('Authentication', '<b>Authentication</b>', 1)
                if control == 'ambiguous-source': altered = source + '\nopt Authentication<br/><br/><br/>Service is ready\nend\n'
                require(row['kind'] == kind and row['control'] == control and row['source'] == altered
                        and row['sourceSHA256'] == sha256(altered.encode()).hexdigest() and row['inputLayoutScale'] == scale
                        and row['idempotent'] is True, key + control + ': exact source mutation/scale/idempotence')
                before, after = row['before'], row['after']
                validate_sequence_clearance_pair(before, after, key + control, kind=kind, control=control)
                parsed = {phase: svg_snapshot(path, row[phase], key + control + phase) for phase in ('before', 'after')}
                def static_ink(svg):
                    parents = {child: owner for owner in svg.iter() for child in owner}
                    def in_frame(node):
                        while node is not None:
                            if node.get('data-et') == 'control-structure': return True
                            node = parents.get(node)
                        return False
                    return [svg_identity(node) for node in svg.iter() if node.tag.rsplit('}', 1)[-1] in
                            ('text', 'line', 'path', 'rect', 'polygon', 'circle', 'ellipse') and not in_frame(node)]
                require(static_ink(parsed['before']) == static_ink(parsed['after']), key + control + ': actual non-frame artwork changed')
                if kind == 'blank':
                    require(before['svgSHA256'] == after['svgSHA256'], key + control + ': audit mutated the drawing')
                elif control not in ('available', 'right-activation', 'scaled-activation', 'coloured-paper', 'transparent-paper'):
                    require(without_svg_marks(parsed['before'], 'data-zg-sequence-caption-background') ==
                            without_svg_marks(parsed['after'], 'data-zg-sequence-caption-background'), key + control + ': unsafe actual frame movement')
                for phase, svg in parsed.items():
                    validate_sequence_snapshot(svg, row[phase], key + control + phase)
                    actual_bars = [svg_identity(node) for node in svg.iter() if node.tag.rsplit('}', 1)[-1] == 'rect'
                                   and node.get('class', '').startswith('activation')]
                    require(actual_bars == [svg_identity(ET.fromstring(bar['svg'])) for bar in row[phase]['activations']],
                            key + control + ': actual activation geometry/paint')
                    patches = [node for node in svg.iter() if 'data-zg-sequence-caption-background' in node.attrib]
                    require(len(patches) == len(row[phase]['backgrounds']), key + control + ': actual paper patch inventory')
    return {'inputs': 4, 'controls': len(expected), 'activationControls': len(inspector.ACTIVATION_CONTROLS) * 2,
            'blankControls': len(inspector.BLANK_CONTROLS) * 2, 'sourceBoundGeneratedBlanks': True,
            'activationInputCoreSHA256': BASE_CORE, 'blankInputCoreSHA256': core, 'recordSHA256': digest(path)}


def verify(previous_archive, runtime):
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC21 verifier called for another release')
    archived, old_catalogues, checks = baseline(previous_archive)
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks['flowImplementation'] = check_flow(archived)
    full_catalogues = {}
    for engine in ENGINES:
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine])
        full_catalogues[engine] = full
        checks[engine] = {'catalogue': catalogue,
                         'savedReadability': check_saved_readability(engine, core, full),
                         'state': check_typography(engine, core, 'state'),
                         'stateRegression': check_state_regression(engine, core),
                         'stateBackground': check_state_background(engine, core),
                         'stateMarkerClearance': check_state_marker(engine, core),
                         'erPaperFit': check_er(engine, core), 'savedErPaperFit': check_saved_er(engine, core),
                         'sequence': check_typography(engine, core, 'sequence'),
                         'sequenceClearance': check_sequence_clearance(engine, core),
                         'captionFrames': check_caption_frames(engine), 'captionInk': check_caption_ink(engine),
                         'captionFallback': check_caption_fallback(engine, core),
                         'nativeTrials': check_trials(engine, core),
                         'readabilityDetails': check_readability_details(engine, core, full),
                         'performance': check_timing(engine), 'reader': check_reader(engine, core, full)}
    checks['crossBrowserOutcomesMatch'] = checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes']
    printed = check_printed(core, full_catalogues['chromium'])
    runtime_record = check_runtime(runtime)
    unit = unit_results()
    python_count = python_checks()
    target = OUT / 'verification.json'
    folders = ('src', 'scripts', 'tests', 'engineering', 'fixtures', 'evidence/rc10/systems', 'distribution')
    result = {'release': RELEASE, 'unit': unit, 'pythonTests': python_count, 'guideLinksChecked': local_links(),
              'browserChecks': checks, 'runtimeSHA256': runtime_record['runtimeSHA256'], 'runtime': runtime_record,
              'engineeringBooks': {paper: book['sha256'] for paper, book in printed['books'].items()}, 'printed': printed,
              'manuscripts': check_manuscripts(), 'bundleSHA256': bundles, 'comparisonSHA256': comparison_hashes(),
              'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder + '/' + name: value for folder in folders for name, value in file_manifest(ROOT / folder).items()},
              'historicalEvidence': 'RC1–RC20 records are immutable history. RC21 product comparisons use the actual RC20 bundle. Legacy caption guard probes explicitly retain RC19 SVG inputs; they are separate from current SDK adoption. Full-catalogue anchors, complete semantic comparisons, saved ER remeasurement and finite marker hit tests have distinct scopes.',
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
