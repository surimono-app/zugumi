"""Reconcile RC20 results with RC19, authored sources and the delivered bytes.

The full catalogue proves rendering, declared diagnostics and source anchors.
Dedicated state/sequence comparisons prove their complete recorded semantics
and fixed geometry. Historical checks are never counted as current execution.
"""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
from math import isfinite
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
from verify_native_empty_rows import with_legacy_empty_row_count
from verify_rc5 import file_manifest, python_checks
import verify_rc17 as geometry
import verify_rc18 as native
import verify_rc19 as typography
from verify_readability_record import validate_readability
from verify_typography_timing import check as validate_timing_receipt

OUT = ROOT / 'evidence/rc20'
RELEASE = '0.1.0-rc.20'
BASE_RELEASE = '0.1.0-rc.19'
BASE_CORE = 'a979baa2a5bd476827c3add746b0989ace288c30cf4152a6f75d33649e5eff80'
BASE_ARCHIVE = 'a6530866b1641451d19b98b9f134fc5e15ed0ab9b33bde4caa33c87661251a0f'
BASE_VERIFICATION = 'aea9ef1b39e2b407e562af3838939aacc350b3cd7e2e6c3c7efc7aad77d21617'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
require = geometry.require


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def contained_file(root, relative, label):
    require(isinstance(relative, str) and bool(relative) and not Path(relative).is_absolute(), label + ': expected relative file')
    candidate = (root / relative).resolve()
    require(candidate.is_relative_to(root.resolve()) and candidate.is_file(), label + ': missing or escaped file')
    return candidate


def validate_source_history(current, previous, label):
    def keyed(rows):
        require(isinstance(rows, list) and all(isinstance(row, dict) and isinstance(row.get('id'), str) for row in rows), label + ': malformed source inventory')
        mapped = {row['id']: row for row in rows}
        require(len(mapped) == len(rows), label + ': duplicate source ID')
        return mapped
    now, old = keyed(current), keyed(previous)
    require(set(old) <= set(now), label + ': previous manuscript removed')
    for key, row in old.items():
        require(now[key]['sourceSHA256'] == row['sourceSHA256'], key + ': previously authored source changed')
    return sorted(set(now) - set(old))


def validate_receipt(record, core, engine, label, *, strict=False, before=None):
    require(record.get('coreSHA256') == core, label + ': stale core')
    for field in ('externalRequests', 'pageErrors'):
        require(field in record and record[field] == [], label + ': missing or nonempty ' + field)
    if before is not None:
        require(record.get('beforeSHA256', record.get('previousSHA256')) == before, label + ': wrong comparison core')
    if engine is not None:
        env = record.get('environment', record.get('browser'))
        require(isinstance(env, dict), label + ': missing browser environment')
        geometry.validate_environment(env, engine)
    if strict:
        require(record.get('strictEnvironment') is True, label + ': environment was not pinned during rendering')


def validate_catalogue_svg(raw, item, anchors, label):
    """Check actual saved text, static references and physical dimensions."""
    require(sha256(raw.encode()).hexdigest() == item['svgSHA256'], label + ': saved SVG bytes differ')
    root = ET.fromstring(raw)
    tag = lambda element: element.tag.rsplit('}', 1)[-1]
    require(tag(root) == 'svg', label + ': no SVG root')
    require(not any(tag(e) in ('script', 'foreignObject', 'iframe', 'object', 'embed') for e in root.iter()), label + ': nonstatic SVG')
    identifiers = [e.get('id') for e in root.iter() if e.get('id')]
    require(len(identifiers) == len(set(identifiers)), label + ': duplicate SVG ID')
    ids = set(identifiers)
    for element in root.iter():
        for attribute, value in element.attrib.items():
            require(not attribute.lower().startswith('on'), label + ': executable SVG attribute')
            for target in re.findall(r'url\(\s*[\'"]?#([^\)\'"\s]+)[\'"]?\s*\)', value):
                require(target in ids, label + ': broken SVG local reference')
    parents = {child: parent for parent in root.iter() for child in parent}
    def visible(e):
        while e is not None:
            if tag(e) == 'defs' or e.get('display') == 'none' or e.get('visibility') in ('hidden', 'collapse') or e.get('opacity') == '0':
                return False
            e = parents.get(e)
        return True
    actual = ''.join(''.join(e.itertext()) for e in root.iter() if tag(e) == 'text' and visible(e))
    clean = lambda value: re.sub(r'\s+', '', value)
    require(all(clean(anchor) in clean(actual) for anchor in anchors), label + ': saved SVG missing authored label')
    for axis in ('Width', 'Height'):
        value = root.get(axis.lower(), '')
        require(value.endswith('pt'), label + ': SVG physical units')
        size = geometry.numeric(value, label)
        require(size > 0 and abs(size - item['reported' + axis + 'Pt']) < .001, label + ': saved SVG physical ' + axis)
    viewport = [float(value) for value in root.get('viewBox', '').split()]
    require(len(viewport) == 4 and all(finite(v) for v in viewport) and min(viewport[2:]) > 0, label + ': SVG viewport')
    require(abs(geometry.numeric(root.get('width'), label) / viewport[2] - geometry.numeric(root.get('height'), label) / viewport[3]) < .001, label + ': distorted drawing')


def validate_pair_meaning(before, after, label, *, fixed=False):
    require(after.get('ok', True) is True and after.get('sourcePreserved') is True, label + ': missing current rendering/source')
    require(before.get('sourceSHA256') == after.get('sourceSHA256') and isinstance(after.get('sourceSHA256'), str), label + ': comparison changed authored source')
    require(finite(after.get('minPaintPt')) and after['minPaintPt'] >= 7.99, label + ': actual text below native floor')
    if before.get('ok', True) is False:
        require(isinstance(before.get('diagnostics'), list) and bool(before['diagnostics']) and 'svgFile' not in before, label + ': failed baseline requires actual diagnosis and no invented drawing')
        return {'semanticComparisonAvailable': False, 'sameBrowserGeometryCompared': False,
                'baselineDiagnostics': before['diagnostics']}
    fields = ['text', 'messages', 'actors'] if 'messages' in after else ['text', 'edges']
    for key in fields:
        require(key in before and key in after and before[key] == after[key], label + ': changed or unmeasured ' + key)
    for key in ('paint', 'fragments', 'activations', 'actorNames', 'actorOrder'):
        if key in before or key in after:
            require(key in before and key in after and before[key] == after[key], label + ': changed ' + key)
    require(not before.get('fits') or after.get('fits'), label + ': new paper failure')
    require(after['minPaintPt'] >= before['minPaintPt'] - .101, label + ': text reduced by more than 0.1pt')
    if fixed:
        require('geometry' in before and 'geometry' in after and before['geometry'] == after['geometry'], label + ': fixed geometry changed or absent')
        for key in ('labelRows', 'actorRows', 'captions', 'blankRows'):
            if key in before:
                require(before[key] == after.get(key), label + ': fixed text rows changed')
    for key in ('outsideLabels', 'overfullLabels', 'overlappingLabels'):
        if key in before.get('native', {}):
            require(after['native'].get(key, float('inf')) <= before['native'][key], label + ': native ' + key + ' regression')
    old_audit, new_audit = before.get('native', {}).get('readability'), after.get('native', {}).get('readability')
    for value in (old_audit, new_audit):
        validate_readability(value, label)
    if old_audit and new_audit and old_audit['complete'] and new_audit['complete'] and old_audit['signature'] == new_audit['signature']:
        require(all(new_audit[key] <= old_audit[key] for key in ('wordSplits', 'stackedLabels')), label + ': readability regression')
    return {'semanticComparisonAvailable': True, 'sameBrowserGeometryCompared': fixed,
            'baselineDiagnostics': []}


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC19 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC19 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'RC19 archive CRC')
        verification_bytes = archive.read('zugumi/evidence/rc19/verification.json')
        require(sha256(verification_bytes).hexdigest() == BASE_VERIFICATION, 'baseline: wrong RC19 verification bytes')
        record = json.loads(verification_bytes)
        require(record['release'] == BASE_RELEASE and record['bundleSHA256']['dist/zugumi.js'] == BASE_CORE, 'baseline: RC19 version/core')
        require(sha256(archive.read('zugumi/dist/zugumi.js')).hexdigest() == BASE_CORE, 'baseline: actual RC19 bundle')
        require((ROOT / 'evidence/rc19/verification.json').read_bytes() == verification_bytes, 'baseline: retained RC19 verification changed')
        catalogues = {}
        for engine in ENGINES:
            name = f'development-{engine}.json'
            raw = archive.read('zugumi/evidence/rc19/' + name)
            require(sha256(raw).hexdigest() == record['evidenceSHA256'][name], 'baseline: archived catalogue ' + engine)
            catalogues[engine] = json.loads(raw)
            require(catalogues[engine]['coreSHA256'] == BASE_CORE, 'baseline: catalogue core ' + engine)
    return record, catalogues, {'previousArchiveSHA256': digest(archive_path),
                               'previousVerificationSHA256': sha256(verification_bytes).hexdigest(),
                               'previousCoreSHA256': BASE_CORE}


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
                    'readabilityWarnings': readability, 'expectedAuthorWarnings': warnings,
                    'paperLimitReadability': limit_readability,
                    'recoveredPaperProofs': improved, 'recordSHA256': digest(path),
                    'scope': 'All catalogue sources, anchors, physical dimensions, saved SVG references and declared diagnostics; complete graph semantics are checked by the dedicated comparisons.'}


def validate_declared_page(item, spec, paper, key, budget):
    """Retain a truthful readability warning on an already overflowing view.

    The proof correctly returns only paper.overflow before native diagnostics.
    Its independently rendered view can additionally explain a word fracture.
    The legacy paper validator receives only paper diagnostics after the new
    warning has been verified against its actual, complete readability audit.
    """
    inspected = item.get('overflowInspection')
    if not item['ok'] and inspected is not None:
        typography.validate_readability_diagnostic(inspected, key + ' overflow view')
        checked = deepcopy(item)
        checked['overflowInspection']['diagnostics'] = [
            row for row in inspected['diagnostics'] if row['code'] != 'native-label-readability'
        ]
        return native.validate_declared_page(checked, spec, paper, key, budget)
    return native.validate_declared_page(item, spec, paper, key, budget)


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


def saved_native(path, row, source, key):
    require(row.get('sourceSHA256') == sha256(source.encode()).hexdigest(), key + ': comparison source bytes')
    if row.get('ok', True) is False:
        require('svgFile' not in row, key + ': failed rendering cannot have a comparison SVG')
        return
    artwork = contained_file(path.parent, row['svgFile'], key)
    raw = artwork.read_text()
    require(digest(artwork) == row['svgSHA256'], key + ': saved comparison SVG bytes')
    native.validate_saved_native_bytes(raw, with_legacy_empty_row_count(raw, row, key), key)
    typography.validate_readability_diagnostic(row, key)
    if 'captionBackgrounds' in row:
        require(row['captionBackgrounds'] == caption_backgrounds(ET.fromstring(raw)), key + ': actual saved caption backgrounds')


def check_typography(engine, core, kind):
    sys.path.insert(0, str(ROOT / 'tests'))
    module_name = 'inspect_state_identifier_fit' if kind == 'state' else 'inspect_sequence_typography'
    inspector = import_module(module_name)
    specs = inspector.manuscripts(include_rc20=True) if kind == 'sequence' else inspector.manuscripts()
    path = OUT / kind / (('state-identifier-fit-' if kind == 'state' else 'sequence-typography-') + engine + '.json')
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
        require(record.get('fixedGeometryCompared') == fixed_count, 'sequence: actual fixed geometry comparison count')
        require(set(record['customFloor']) == {'seq-self-six', 'native-twelve-fragments'}, 'sequence: custom font floor controls')
        for key, row in record['customFloor'].items():
            spec = next(s for s in specs if s['id'] == key)
            saved_native(path, row, spec['source'], key + '-minimum10')
            require(row['sourcePreserved'] and row['minPaintPt'] >= 9.999, key + ': custom printed font floor')
        for paper in PAPERS:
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


def state_identifier_splits(row, anchors):
    """Recompute visible natural-word boundaries from saved SVG label rows."""
    result = []
    for anchor in anchors:
        if not anchor.isascii() or not anchor.isalnum():
            continue
        label = next((value for value in row['labelRows'] if value['text'] == anchor), None)
        require(label is not None, 'state typography: missing visible identifier ' + anchor)
        cursor = 0
        for part in label['rows'][:-1]:
            cursor += len(''.join(part.split()))
            left, right, following = anchor[cursor - 1:cursor], anchor[cursor:cursor + 1], anchor[cursor + 1:cursor + 2]
            natural = ((left.islower() and right.isupper()) or (left.isupper() and right.isupper() and following.islower())
                       or left.isdigit() != right.isdigit())
            if not natural:
                result.append({'label': anchor, 'at': cursor, 'rows': label['rows']})
    return result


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


def check_caption_frames(engine):
    path = OUT / 'sequence' / f'caption-frames-{engine}.json'
    record = read(path)
    geometry.validate_environment(record['environment'], engine)
    require(record['externalRequests'] == [] and record.get('pageErrors') == [], 'caption frames: external requests or missing/error capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_caption_frames.py'), 'caption frames: measured inspector bytes')
    source_path = ROOT / 'fixtures/sequence-typography-cases/seq-english-six-caption.mmd'
    require(record['sourceSHA256'] == digest(source_path), 'caption frames: source bytes')
    modules = ('native-sequence-caption.ts', 'native-sequence-caption-frame.ts', 'native-sequence-caption-ink.ts')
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
        if control in positives:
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
    return {'controls': len(record['controls']), 'positive': len(PAPERS) * len(positives), 'safeRejections': len(PAPERS) * (len(controls) - len(positives)),
            'recordSHA256': digest(path), 'pageErrorsCaptured': 'pageErrors' in record}


def svg_identity(element):
    return (element.tag.rsplit('}', 1)[-1], tuple(sorted(element.attrib.items())), element.text or '',
            tuple(svg_identity(child) for child in element))


def css_color(value):
    value = re.sub(r'\s*!important\s*$', '', value.strip())
    if re.fullmatch(r'#[0-9a-fA-F]{3}', value):
        value = '#' + ''.join(char * 2 for char in value[1:])
    if re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        return 'rgb(' + ', '.join(str(int(value[index:index + 2], 16)) for index in (1, 3, 5)) + ')'
    return value


def without_svg_marks(svg, attribute):
    result = deepcopy(svg)
    for owner in result.iter():
        for child in list(owner):
            if attribute in child.attrib:
                owner.remove(child)
    return svg_identity(result)


def state_background_patches(svg):
    result = []
    parents = {child: owner for owner in svg.iter() for child in owner}
    for element in svg.iter():
        if 'data-zg-state-label-background' not in element.attrib:
            continue
        owner = parents[element]
        backgrounds = [child for child in owner if child.tag.rsplit('}', 1)[-1] == 'rect' and child.get('class') == 'background']
        require(len(backgrounds) == 1, 'state background: exact existing label background')
        background = backgrounds[0]
        style = dict(field.strip().split(':', 1) for field in element.get('style', '').split(';') if ':' in field)
        entry = {'fill': css_color(style.get('fill', element.get('fill', ''))),
                 'opacity': re.sub(r'\s*!important\s*$', '', style.get('opacity', element.get('opacity', '1')).strip()),
                 **{field: float(element.get(field)) for field in ('x', 'y', 'width', 'height')}}
        require(all(finite(entry[field]) for field in ('x', 'y', 'width', 'height')) and entry['width'] > 0 and entry['height'] > 0,
                'state background: finite paper patch bounds')
        require(float(background.get('x')) - .001 <= entry['x'] and float(background.get('y')) - .001 <= entry['y']
                and entry['x'] + entry['width'] <= float(background.get('x')) + float(background.get('width')) + .001
                and entry['y'] + entry['height'] <= float(background.get('y')) + float(background.get('height')) + .001,
                'state background: patch escaped its existing label area')
        while owner is not None and owner.get('data-id') is None:
            owner = parents.get(owner)
        entry['owner'] = owner.get('data-id') if owner is not None else None
        require(entry['owner'] is not None, 'state background: missing transition owner')
        result.append(entry)
    return result


def check_state_background(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_state_label_background')
    path = OUT / 'state' / f'label-background-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'state background', before=BASE_CORE)
    require(record['moduleSHA256'] == digest(ROOT / 'src/native-state-label-background.ts')
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_state_label_background.py'), 'state background: tested source/inspector')
    with TemporaryDirectory(prefix='zugumi-state-background-probe-') as temporary:
        probe = Path(temporary) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_state_label_background.ts'), '--target', 'browser', '--outfile', str(probe)],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        require(record['probeSHA256'] == digest(probe), 'state background: actual transitive probe')
    sources = {'three-lines': 'state-fit-edge-lr', 'single-line': 'state-fit-description-lr'}
    controls = set(inspector.CONTROLS)
    required = {'available', 'coloured-paper', 'short-paper', 'transparent-paper', 'authored-fill', 'authored-opacity',
                'authored-default-opacity', 'authored-source-style', 'other-edge', 'other-shape', 'unknown-marker',
                'missing-owner', 'duplicate-owner', 'transformed-label', 'arrowhead-under-text', 'arrow-stroke-under-text', 'css-marker', 'marker-css-transform'}
    require(required <= controls and len(controls) == len(inspector.CONTROLS), 'state background: mandatory rejection controls')
    require(set(record['inputs']) == set(sources) and set(record['fixed']) == set(sources)
            and set(record['controls']) == {kind + '-' + control for kind in sources for control in controls}, 'state background: exact capture inventory')
    positive = {'available': 'rgb(255, 255, 255)', 'coloured-paper': 'rgb(237, 242, 247)', 'short-paper': 'rgb(238, 238, 255)'}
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
                require(before['geometry']['complete'] is True and len(patches) == 1
                        and value['protectedLabels'] == len({patch['owner'] for patch in patches}), key + ': incomplete or absent protection')
                require(all(patch['fill'] == positive[control] and patch['opacity'] == '1' for patch in patches), key + ': actual opaque paper colour')
            else:
                require(value['protectedLabels'] == 0 and not patches and before['svgSHA256'] == after['svgSHA256'], key + ': unsafe or author-styled label changed')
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
            'controlBaseline': 'Current rendered SVG with only this feature\'s tagged paper patches removed; fixed controls compare actual RC19 and RC20 cores.',
            'recordSHA256': digest(path)}


def caption_backgrounds(svg):
    result = []
    for owner in svg.iter():
        children = list(owner)
        for index, element in enumerate(children):
            if 'data-zg-sequence-caption-background' not in element.attrib:
                continue
            require(index + 1 < len(children) and children[index + 1].tag.rsplit('}', 1)[-1] == 'text', 'caption background: adjacent text')
            style = dict(field.strip().split(':', 1) for field in element.get('style', '').split(';') if ':' in field)
            result.append({'text': ''.join(children[index + 1].itertext()), 'fill': css_color(style.get('fill', element.get('fill', ''))),
                           **{field: float(element.get(field)) for field in ('x', 'y', 'width', 'height')}})
    return result


def validate_stationary_caption_pair(before, after, label, *, positive, color):
    for field in ('staticInkSHA256', 'frameInkSHA256', 'lifelines'):
        require(before[field] == after[field], label + ': existing ink or lifelines changed')
    require(len(before['caption']) == len(after['caption']) and before['caption'], label + ': exact existing caption rows')
    patches = 0
    for old, new in zip(before['caption'], after['caption']):
        require(all(old[field] == new[field] for field in ('text', 'svg', 'box', 'fill', 'opacity')), label + ': caption text/geometry/style changed')
        require(old['patch'] is None, label + ': historical caption unexpectedly patched')
        patch = new['patch']
        if patch is None:
            continue
        patches += 1
        require(positive, label + ': unsafe or unmatched caption was covered')
        box = new['box']
        require(all(finite(box[field]) and finite(patch[field]) for field in ('x', 'y', 'width', 'height'))
                and box['width'] > 0 and box['height'] > 0 and patch['width'] > 0 and patch['height'] > 0, label + ': finite caption/patch bounds')
        require(patch['fill'] == color and patch['opacity'] == '1', label + ': opaque patch uses actual paper colour')
        require(box['x'] - 1.01 <= patch['x'] <= box['x']
                and box['x'] + box['width'] <= patch['x'] + patch['width'] <= box['x'] + box['width'] + 1.01,
                label + ': patch must protect only its caption width')
        require(box['y'] <= patch['y'] <= box['y'] + box['height'] * .25 + .01
                and abs(patch['y'] + patch['height'] - box['y'] - box['height']) <= .01,
                label + ': bounded top clearance and complete caption bottom')
        require(any(line['x'] + line['width'] >= box['x'] - 1 and line['x'] <= box['x'] + box['width'] + 1
                    and line['y'] + line['height'] > box['y'] and line['y'] < box['y'] + box['height'] for line in before['lifelines']),
                label + ': paper patch without a crossing lifeline')
    require(bool(patches) == positive, label + ': expected measured protection/rejection')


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
    comparison_path = OUT / 'sequence' / f'sequence-typography-{engine}.json'
    compared = read(comparison_path)
    validate_receipt(compared, digest(ROOT / 'dist/zugumi.js'), engine, 'caption ink integration', before=BASE_CORE)
    for key, (name, folder, paper, label) in expected.items():
        entry = record['inputs'][key]
        baseline_row = compared['cases'][key]['before']
        source = (ROOT / 'fixtures' / folder / (name + '.mmd')).read_text()
        actual_path = OUT / 'sequence' / baseline_row['svgFile']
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
            'controlBaseline': 'Actual RC19 SVG inputs tested by the recorded source-module probe; final SDK adoption is checked in the current-core typography comparison.',
            'integrationCoreSHA256': compared['coreSHA256'], 'integrationRecordSHA256': digest(comparison_path),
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


def validate_candidate_table(row, key, source_hash, *, budget, fixed=False, paper):
    require(row['sourcePreserved'] and row['sourceSHA256'] == source_hash, key + ': candidate authored source')
    layout = row['native']
    typography.validate_trials(layout, row['placement'], key, budget, fixed=fixed, paper=paper)
    require(row['columns'] == 11 and row['rowCount'] == layout['considered'] and row['selectedRows'] == 1,
            key + ': complete candidate table')
    require(len(row['tableRows']) == len(layout['trials']), key + ': displayed candidate inventory')
    for shown, trial in zip(row['tableRows'], layout['trials']):
        require(len(shown) == 11 and shown[0].startswith('採用') == trial['selected'], key + ': displayed candidate choice')
        for index, field in ((9, 'wordSplits'), (10, 'stackedLabels')):
            require(shown[index] == (str(trial[field]) if field in trial else '未計測'), key + ': displayed ' + field)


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
    from make_local_fit_reader import REPORTED, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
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
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC19 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC19 request')
    require(len(before['cases']) == len(REPORTED) and {row['id'] for row in before['cases']} == set(REPORTED), 'reader: reported RC19 source inventory')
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
    from make_local_fit_reader import REPORTED, manuscripts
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
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC19': spec['id'] in REPORTED},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}


def validate_er_width_budget(row, assumptions, label):
    """Reconcile the estimate's arithmetic, without claiming an optimal layout."""
    scale = row['layoutScale']
    require(finite(scale) and scale > 0, label + ': finite measured scale')
    tables = []
    for node in row['nodes']:
        columns = node['columns']
        require([column['kind'] for column in columns] == ['attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'],
                label + ': ER column inventory')
        for column in columns:
            require(finite(column['actual']) and column['actual'] >= 0 and finite(column['minimum']) and column['minimum'] >= 0,
                    label + ': finite column widths')
            require(all(isinstance(word['word'], str) and finite(word['width']) and word['width'] >= 0 for word in column['words']),
                    label + ': finite natural word widths')
            minimum = max([0] + [word['width'] for word in column['words']])
            require(abs(column['minimum'] - minimum) < 1e-8, label + ': widest natural word')
        table = sum(column['minimum'] for column in columns) + sum(column['actual'] > 0 for column in columns) * assumptions['columnPaddingPx']
        require(finite(node['minTableWidth']) and abs(node['minTableWidth'] - table) < 1e-8
                and finite(node['minTitleWord']) and node['minTitleWord'] >= 0, label + ': table/title budget')
        tables.append(max(table, node['minTitleWord'] + 2 * assumptions['titleSidePaddingPx']))
    require(len(row['captions']) == len(tables) - 1, label + ': horizontal ER relation count')
    require(all(finite(caption['box']['width']) and caption['box']['width'] >= 0 for caption in row['captions']), label + ': finite relation widths')
    gaps = [max(assumptions['minimumEdgeGapPx'], caption['box']['width'] / scale + 2 * assumptions['captionSidePaddingPx'])
            for caption in row['captions']]
    require(finite(row['hypotheticalTableSumPx']) and abs(row['hypotheticalTableSumPx'] - sum(tables)) < 1e-8,
            label + ': hypothetical table sum')
    require(len(row['hypotheticalGapWidthsPx']) == len(gaps)
            and all(finite(actual) and abs(actual - expected) < 1e-8 for actual, expected in zip(row['hypotheticalGapWidthsPx'], gaps)),
            label + ': hypothetical relation gaps')
    width = (sum(tables) + sum(gaps) + assumptions['exteriorPx']) * .75 * assumptions['targetTextPt'] / assumptions['baseTextPt'] * 25.4 / 72
    require(finite(row['hypotheticalWidthAt8ptMm']) and abs(row['hypotheticalWidthAt8ptMm'] - width) < 1e-8,
            label + ': hypothetical width arithmetic')
    return width


def check_er_budget():
    path = OUT / 'er-width-budget.json'
    record = read(path)
    validate_receipt(record, BASE_CORE, 'chromium', 'ER historical width budget')
    require(record['release'] == BASE_RELEASE and record['generator'] == 'tests/inspect_er_width_budget.py'
            and record['generatorSHA256'] == digest(ROOT / record['generator']), 'ER budget: actual baseline and measurement script')
    require(record['assumptions'] == {'columnPaddingPx': 6, 'titleSidePaddingPx': 6, 'captionSidePaddingPx': 4,
            'minimumEdgeGapPx': 36, 'exteriorPx': 16, 'baseTextPt': 9, 'targetTextPt': 8,
            'formula': '(hypotheticalTableSumPx + sum(hypotheticalGapWidthsPx) + exteriorPx) * 0.75 * targetTextPt / baseTextPt * 25.4 / 72'},
            'ER budget: explicit fixed assumptions')
    expected = {'er-audit-lr-preserve': 3, 'er-fulfillment-lr-preserve': 4}
    require(set(record['cases']) == set(expected), 'ER budget: reported source inventory')
    widths = {}
    for name, row in record['cases'].items():
        source = f'fixtures/paper-cases/{name}.mmd'
        require(row['sourceFile'] == source and row['sourceSHA256'] == digest(ROOT / source), name + ': measured ER source bytes')
        require(len(row['nodes']) == expected[name], name + ': ER node inventory')
        artwork = contained_file(OUT, row['svgFile'], name)
        raw = artwork.read_text()
        validate_catalogue_svg(raw, {'svgSHA256': row['svgSHA256'], 'reportedWidthPt': row['dimensions']['widthPt'],
                                    'reportedHeightPt': row['dimensions']['heightPt']},
                               [node['id'] for node in row['nodes']] + [caption['text'] for caption in row['captions']], name)
        require(ET.fromstring(raw).get('viewBox') == row['viewBox'], name + ': actual saved ER viewport')
        widths[name] = validate_er_width_budget(row, record['assumptions'], name)
    return {'baselineRelease': BASE_RELEASE, 'cases': len(expected), 'hypotheticalWidthMm': widths,
            'interpretation': 'An estimate under the recorded spacing and font assumptions; not a rendered alternative or proof about every possible layout.',
            'recordSHA256': digest(path)}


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
    return {'unchangedFlowLayoutFiles': len(current), 'comparison': 'RC19 source bytes; no new routing execution claimed'}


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
    with TemporaryDirectory(prefix='zugumi-rc20-runtime-') as temp:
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


def validate_pdf_page(sheet, page, source, item, paper, label):
    """Inspect the actual PDF text, size and clipped visible ink independently."""
    import fitz
    from PIL import Image

    mm_width, mm_height = {'A4': (210, 297), 'A5': (148, 210)}[paper]
    require(abs(sheet.rect.width - mm_width * 72 / 25.4) < .05 and abs(sheet.rect.height - mm_height * 72 / 25.4) < .05, label + ': actual PDF page dimensions')
    region = sheet.rect + (0, 14.5 * 72 / 25.4, 0, -13 * 72 / 25.4)
    actual = ''.join(sheet.get_text(clip=region).split())
    spans = [span for block in sheet.get_text('dict', clip=region)['blocks'] if 'lines' in block
             for line in block['lines'] for span in line['spans'] if span['text'].strip()]
    require(spans and finite(page['minTextPt']) and abs(min(span['size'] for span in spans) - page['minTextPt']) < .001, label + ': actual PDF text size')
    if item['ok'] and not item['diagnostics']:
        require(page['outcome'] == 'drawn' and page['anchors'] == source['anchors'], label + ': drawn page source anchors')
        require(page['minTextPt'] >= 7.49 and abs(page['minTextPt'] - item['minPt']) < .3, label + ': printed font differs from measured SVG')
        require(len(sheet.get_drawings()) >= 2 and min(page['marginsMm']) > 14.7, label + ': printed drawing/margins')
        pixmap = sheet.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, clip=region, alpha=False)
        pixels = Image.frombytes('L', (pixmap.width, pixmap.height), pixmap.samples)
        bounds = pixels.point([255 if value < 240 else 0 for value in range(256)]).getbbox()
        require(bounds is not None, label + ': missing visible diagram ink')
        x0, y0, x1, y1 = ((bounds[0] + pixmap.x) / 2, (bounds[1] + pixmap.y) / 2,
                         (bounds[2] + pixmap.x) / 2, (bounds[3] + pixmap.y) / 2)
        margins = (x0, y0, sheet.rect.width - x1, sheet.rect.height - y1)
        require(min(margins) * 25.4 / 72 > 14.6, label + ': actual visible PDF ink enters page margin')
        anchors = page['anchors']
    else:
        require(page['outcome'] == 'diagnosed' and page['minTextPt'] >= 9.5, label + ': readable diagnostic page')
        require(page['codes'] == [d['code'] for d in item['diagnostics']] and page['messages'] == [d['message'] for d in item['diagnostics']], label + ': exact diagnostic text')
        anchors = page['messages']
    require(all(''.join(anchor.split()) in actual for anchor in anchors), label + ': PDF lost authored text or diagnostic')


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
        expected_path = 'evidence/rc20/paper-' + paper + '.pdf'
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


def verify(previous_archive, runtime):
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC20 verifier called for another release')
    archived, old_catalogues, checks = baseline(previous_archive)
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks['flowImplementation'] = check_flow(archived)
    checks['erWidthBudget'] = check_er_budget()
    full_catalogues = {}
    for engine in ENGINES:
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine])
        full_catalogues[engine] = full
        checks[engine] = {'catalogue': catalogue,
                          'savedReadability': check_saved_readability(engine, core, full),
                          'state': check_typography(engine, core, 'state'),
                          'stateRegression': check_state_regression(engine, core),
                          'stateBackground': check_state_background(engine, core),
                          'sequence': check_typography(engine, core, 'sequence'),
                          'captionFrames': check_caption_frames(engine),
                          'captionInk': check_caption_ink(engine),
                          'captionFallback': check_caption_fallback(engine, core),
                          'nativeTrials': check_trials(engine, core),
                          'readabilityDetails': check_readability_details(engine, core, full),
                          'performance': check_timing(engine),
                          'reader': check_reader(engine, core, full)}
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
              'manuscripts': check_manuscripts(),
              'bundleSHA256': bundles, 'comparisonSHA256': comparison_hashes(),
              'distributionSHA256': {'dist/' + name: value for name, value in file_manifest(ROOT / 'dist').items()},
              'evidenceSHA256': file_manifest(OUT, target),
              'reviewFilesSHA256': {folder + '/' + name: value for folder in folders for name, value in file_manifest(ROOT / folder).items()},
              'historicalEvidence': 'RC1–RC19 records are historical. RC20 comparison baselines come from the actual RC19 bundle. Full-catalogue anchors and the dedicated complete semantic comparisons are reported separately.',
              'physicalPrinterChecked': False, 'macOSWKWebViewChecked': False}
    write_json(target, result)
    print(RELEASE, unit, 'Python tests', python_count)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    args = parser.parse_args()
    verify(args.previous, args.runtime)
