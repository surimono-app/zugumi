"""Reconcile RC22 ER visibility and delivery against immutable RC21 history.

Historical state/sequence guard receipts remain historical. This release reruns
all catalogue proofs, saved state/sequence readability, ER table and visibility
comparisons, delivery and printed-reader checks. Unchanged non-ER sources are
bound to the actual RC21 source archive rather than called newly executed tests.
"""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
from math import ceil, cos, floor, pi, sin, tan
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
from verify_rc20 import (
    digest, read, finite, contained_file, validate_source_history,
    validate_receipt, validate_catalogue_svg, validate_declared_page,
    validate_pdf_page,
)
from verify_rc21 import er_cell_issues, saved_er, validate_er_record_pair
from verify_typography_timing import check as validate_timing_receipt

OUT = ROOT / 'evidence/rc22'
RELEASE = '0.1.0-rc.22'
BASE_RELEASE = '0.1.0-rc.21'
BASE_CORE = 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'
BASE_ARCHIVE = '6dadb31b8e7fdd243c0530c11dd3cbb295bb32203bd7b348d7130abe4f876e6a'
BASE_VERIFICATION = '638e1633690004b5ac78a081cbf68bae1d2213408f4efd60a6db609fe0e420f0'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
require = geometry.require

STANDARD_IMPORT = 'import { protectErRelationshipLabels } from "./native-er-visibility";\n'
STANDARD_HOOK = ('                  if (type === "erDiagram" && paper && fit !== "fixed")\n'
                 '                    protectErRelationshipLabels(svg, paper);\n')
ER_SOURCES = {'src/engines/er-reflow.ts', 'src/native-er-clearance.ts', 'src/native-er-visibility.ts'}


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC21 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC21 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'RC21 archive CRC')
        verification_bytes = archive.read('zugumi/evidence/rc21/verification.json')
        require(sha256(verification_bytes).hexdigest() == BASE_VERIFICATION, 'baseline: wrong RC21 verification bytes')
        record = json.loads(verification_bytes)
        require(record['release'] == BASE_RELEASE and record['bundleSHA256']['dist/zugumi.js'] == BASE_CORE,
                'baseline: RC21 release/core')
        require(sha256(archive.read('zugumi/dist/zugumi.js')).hexdigest() == BASE_CORE, 'baseline: actual RC21 bundle')
        historical = ROOT / 'evidence/rc21'
        require((historical / 'verification.json').read_bytes() == verification_bytes,
                'baseline: historical RC21 verification changed')
        current_manifest = file_manifest(historical, historical / 'verification.json')
        require(set(current_manifest) == set(record['evidenceSHA256']),
                'baseline: historical RC21 evidence inventory changed')
        for name, checksum in record['evidenceSHA256'].items():
            saved = contained_file(historical, name, 'historical RC21 evidence')
            require(digest(saved) == checksum
                    and sha256(archive.read('zugumi/evidence/rc21/' + name)).hexdigest() == checksum,
                    'baseline: historical RC21 evidence changed: ' + name)
        preserved_verifiers = {}
        for name in archive.namelist():
            if not re.fullmatch(r'zugumi/scripts/verify_rc[0-9]+\.py', name):
                continue
            relative = name.removeprefix('zugumi/')
            previous = archive.read(name)
            require((ROOT / relative).read_bytes() == previous, 'baseline: historical verifier changed: ' + relative)
            preserved_verifiers[relative] = sha256(previous).hexdigest()
        require('scripts/verify_rc21.py' in preserved_verifiers, 'baseline: missing RC21 verifier')
        catalogues = {}
        for engine in ENGINES:
            name = 'development-' + engine + '.json'
            raw = archive.read('zugumi/evidence/rc21/' + name)
            require(sha256(raw).hexdigest() == record['evidenceSHA256'][name], 'baseline: RC21 catalogue ' + engine)
            catalogues[engine] = json.loads(raw)
            require(catalogues[engine]['coreSHA256'] == BASE_CORE, 'baseline: catalogue core ' + engine)
    return record, catalogues, {
        'previousArchiveSHA256': digest(archive_path),
        'previousVerificationSHA256': sha256(verification_bytes).hexdigest(),
        'previousCoreSHA256': BASE_CORE,
        'preservedEvidenceFiles': len(record['evidenceSHA256']),
        'preservedVerifierSHA256': preserved_verifiers['scripts/verify_rc21.py'],
        'preservedVerifiersSHA256': preserved_verifiers,
    }


def validate_standard_hook(current, previous):
    require(current.count(STANDARD_IMPORT) == current.count(STANDARD_HOOK) == 1,
            'adapter: expected ER-only auto-layout hook')
    reduced = current.replace(STANDARD_IMPORT, '', 1).replace(STANDARD_HOOK, '', 1)
    require(reduced == previous, 'adapter: unrelated standard-renderer behavior changed')


def check_unchanged_implementation(archive_path, previous):
    mutable = ER_SOURCES | {'src/index.ts', 'src/standard-diagram.ts'}
    old = {name: value for name, value in previous['reviewFilesSHA256'].items()
           if name.startswith('src/') and name not in mutable}
    current = {'src/' + name: value for name, value in file_manifest(ROOT / 'src').items()
               if 'src/' + name not in mutable}
    require(old == current, 'non-ER source changed: extend the current validation scope before release')
    require(all((ROOT / name).is_file() for name in ER_SOURCES), 'missing current ER implementation')
    with ZipFile(archive_path) as archive:
        before_index = archive.read('zugumi/src/index.ts').decode()
        current_index = (ROOT / 'src/index.ts').read_text()
        declaration = 'export const version = "' + RELEASE + '";'
        require(current_index.count(declaration) == 1, 'public entry: current release declaration')
        require(current_index.replace(declaration, 'export const version = "' + BASE_RELEASE + '";', 1) == before_index,
                'public entry: changes beyond release declaration')
        validate_standard_hook((ROOT / 'src/standard-diagram.ts').read_text(),
                               archive.read('zugumi/src/standard-diagram.ts').decode())
    return {'unchangedSourceFiles': len(current),
            'currentErSourceSHA256': {name: digest(ROOT / name) for name in sorted(ER_SOURCES)},
            'standardAdapterChange': 'ER-only, paper-aware, non-fixed hook; all other bytes equal RC21',
            'historicalGuardExecutionsRepeated': False,
            'scope': 'Non-ER source byte equality plus current full catalogue and saved readability; historical dedicated guard suites are not reported as rerun.'}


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
    from make_er_visibility_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_er_visibility_reader.py'),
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
    require(list(payload) == names and {key for key, row in payload.items() if row['baselineFigures']} == set(BASELINE_CASES),
            'reader: exact current/baseline source inventory')
    before = read(OUT / 'cases/before-chromium.json')
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC21 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC21 request')
    require(len(before['cases']) == len(BASELINE_CASES) and {row['id'] for row in before['cases']} == set(BASELINE_CASES), 'reader: reported RC21 source inventory')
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
            'baselineViews': len(comparisons), 'diagnosedBaselineViews':len(diagnosed_comparisons),'recordSHA256': digest(path)}


def check_manuscripts():
    from make_er_visibility_reader import BASELINE_CASES, manuscripts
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
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC21': spec['id'] in BASELINE_CASES},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}


def check_runtime(path):
    require(path is not None and path.is_file(), 'Current runtime ZIP is required')
    with TemporaryDirectory(prefix='zugumi-rc22-runtime-') as temp:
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
        expected_path = 'evidence/rc22/paper-' + paper + '.pdf'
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

PIXEL_MUTATION = ('Only existing g.edgeLabel rect.background visibility is hidden in the second image; '
                  'both images display the original SVG at 1200 CSS px; saved SVG unchanged.')
OWN_ROUTE_PIXEL_MUTATION = ('Restore every original caption-background style, then hide only the owning relationship path '
                            '(and its attached markers). Compare actual pixels within measured character regions; saved SVG unchanged.')


def _near(first, second, label, tolerance=.0002):
    if finite(first) and finite(second):
        require(abs(first - second) <= tolerance, label + ': measured geometry differs')
    elif isinstance(first, dict) and isinstance(second, dict):
        require(first.keys() == second.keys(), label + ': geometry fields differ')
        for key in first: _near(first[key], second[key], label + '/' + key, tolerance)
    elif isinstance(first, (tuple, list)) and isinstance(second, (tuple, list)):
        require(len(first) == len(second), label + ': geometry length differs')
        for a, b in zip(first, second): _near(a, b, label, tolerance)
    else:
        require(type(first) is type(second) and first == second, label + ': geometry differs')


def _box(value, label):
    require(isinstance(value, dict) and set(value) == {'x', 'y', 'width', 'height'}
            and all(finite(v) for v in value.values()) and value['width'] >= 0 and value['height'] >= 0,
            label + ': invalid bounds')
    return value


def _matrix(value, label):
    require(isinstance(value, (list, tuple)) and len(value) == 6 and all(finite(v) for v in value),
            label + ': invalid matrix')
    require(abs(value[0] * value[3] - value[1] * value[2]) > 1e-12, label + ': singular matrix')
    return value


def _mapped_box(value, matrix, label, pad=0):
    _box(value, label); _matrix(matrix, label)
    a, b, c, d, e, f = matrix
    points = [(a*x+c*y+e, b*x+d*y+f)
              for x in (value['x']-pad, value['x']+value['width']+pad)
              for y in (value['y']-pad, value['y']+value['height']+pad)]
    left, top = min(x for x, _ in points), min(y for _, y in points)
    return {'x':left, 'y':top, 'width':max(x for x, _ in points)-left,
            'height':max(y for _, y in points)-top}


def _overlap(first, second):
    return (min(first['x']+first['width'], second['x']+second['width']) - max(first['x'], second['x']) > .001
            and min(first['y']+first['height'], second['y']+second['height']) - max(first['y'], second['y']) > .001)


def _opaque(paint):
    fill = paint['fill']
    if fill in ('none', 'transparent'): return False
    alpha = float(fill.rsplit(',', 1)[-1].rstrip(')')) if fill.startswith('rgba(') else 1
    return paint['opacity'] * paint['fillOpacity'] * alpha >= .999


def _paint(paint, label):
    require(isinstance(paint['fill'], str) and isinstance(paint['stroke'], str), label + ': missing paint')
    require(all(finite(paint[key]) for key in ('strokeWidth','fillOpacity','strokeOpacity','opacity','miterlimit')),
            label + ': nonfinite paint')
    require(paint['strokeWidth'] >= 0 and paint['miterlimit'] >= 1
            and all(0 <= paint[key] <= 1 for key in ('fillOpacity','strokeOpacity','opacity')),
            label + ': invalid paint extent or opacity')


def retained_own_route(conflict, current, previous):
    if not previous or conflict.get('kind') != 'route' or conflict.get('label') != conflict.get('other'):
        return False
    owner = conflict['label']
    caption = next((item for item in current['labels'] if item['edgeId'] == owner), None)
    old_caption = next((item for item in previous['labels'] if item['edgeId'] == owner), None)
    route = next((item for item in current['routes'] if item['edgeId'] == owner), None)
    old_route = next((item for item in previous['routes'] if item['edgeId'] == owner), None)
    if not caption or not old_caption or not route or not old_route or caption['clearance']:
        return False
    try:
        _near(caption, old_caption, 'retained own-route caption', .0001)
        _near(route, old_route, 'retained own-route path', .0001)
    except ValueError:
        return False
    return True


def validate_visibility_observation(row, label, *, clear, previous=None):
    scene = row['visibility']
    require(scene['coordinateSpace'] == 'svg-root' and scene['sampleStep'] == .5
            and scene['svgUnchanged'] is True and scene['idsUnique'] is True and scene['labelsMapped'] is True
            and scene['unknown'] == [], label + ': incomplete independent SVG observation')
    _box(scene['viewBox'], label)
    edge_ids = [edge['id'] for edge in row['edges']]
    require(edge_ids and len(set(edge_ids)) == len(edge_ids), label + ': ambiguous edge IDs')
    routes = scene['routes']
    require(len(routes) == len(edge_ids) and {route['edgeId'] for route in routes} == set(edge_ids), label + ': route inventory')
    for route in routes: _matrix(route['matrix'], label); _paint(route['paint'], label)
    labels = scene['labels']; label_ids = [item['edgeId'] for item in labels]
    require(len(set(label_ids)) == len(labels) and set(label_ids) <= set(edge_ids), label + ': caption ownership')
    require([item['index'] for item in labels] == list(range(len(labels))), label + ': caption order')
    backgrounds = []
    for item in labels:
        require(isinstance(item['text'], str) and item['text'] and isinstance(item['rows'], list), label + ': caption text')
        require(item['fonts'] and all(finite(pt) and pt >= 7.99 for pt in item['fonts']), label + ': caption font floor')
        boxes = [_box(value, label) for value in item['chars']]
        for bg in item['backgrounds']:
            require(bg['edgeId'] == item['edgeId'], label + ': background ownership')
            _paint(bg['paint'], label)
            _near(bg['box'], _mapped_box(bg['localBox'], bg['matrix'], label), label + ' background transform')
            order = bg['paintedAfterEdges']
            require(len(order) == len(edge_ids) and {value['edgeId'] for value in order} == set(edge_ids)
                    and all(type(value['after']) is bool for value in order), label + ': background paint order')
            backgrounds.append(bg); boxes.append(bg['box'])
        require(boxes, label + ': unmeasured caption')
        left, top = min(b['x'] for b in boxes), min(b['y'] for b in boxes)
        _near(item['box'], {'x':left,'y':top,'width':max(b['x']+b['width'] for b in boxes)-left,
                           'height':max(b['y']+b['height'] for b in boxes)-top}, label + ' caption bounds')
    markers = scene['markers']
    require(len(markers) == 2*len(edge_ids) and {(m['edgeId'],m['side']) for m in markers}
            == {(edge,side) for edge in edge_ids for side in ('start','end')}, label + ': required marker inventory')
    contacts, occluded, text_contacts = [], 0, 0
    for mi, marker in enumerate(markers):
        require(type(marker['edgeIndex']) is int and 0 <= marker['edgeIndex'] < len(routes)
                and routes[marker['edgeIndex']]['edgeId'] == marker['edgeId'], label + ': marker edge ownership')
        require(marker['units'] in ('strokeWidth','userSpaceOnUse') and all(finite(marker[key]) for key in ('refX','refY','angle')),
                label + ': marker coordinate system')
        matrix = _matrix(marker['matrix'], label)
        route = routes[marker['edgeIndex']]; em = route['matrix']
        unit = route['paint']['strokeWidth'] if marker['units'] == 'strokeWidth' else 1
        theta = marker['angle']*pi/180; c, s = cos(theta), sin(theta)
        a, b, c1, d = unit*(em[0]*c+em[2]*s), unit*(em[1]*c+em[3]*s), unit*(-em[0]*s+em[2]*c), unit*(-em[1]*s+em[3]*c)
        endpoint = marker['endpoint']
        require(set(endpoint) == {'x','y'} and all(finite(v) for v in endpoint.values()), label + ': marker endpoint')
        expected_matrix = [a,b,c1,d,endpoint['x']-a*marker['refX']-c1*marker['refY'],
                           endpoint['y']-b*marker['refX']-d*marker['refY']]
        _near(matrix, expected_matrix, label + ' marker transform')
        parts = marker['parts']
        require(parts and [part['index'] for part in parts] == list(range(len(parts))), label + ': marker part inventory')
        for pi_, part in enumerate(parts):
            _paint(part['paint'], label)
            paint = part['paint']
            join = max(1,paint['miterlimit']) if part['kind'] != 'circle' and paint['linejoin']=='miter' else 1
            pad = paint['strokeWidth']/2*join if paint['stroke'] not in ('none','transparent') and paint['strokeOpacity']*paint['opacity'] > 0 else 0
            _near(part['box'], _mapped_box(part['localBox'], matrix, label, pad), label + ' marker part bounds')
            counts = [part[name] for name in ('inkSamples','fillSamples','strokeSamples')]
            require(all(type(n) is int and n >= 0 for n in counts) and counts[0] > 0 and counts[2] > 0
                    and max(counts[1:]) <= counts[0] <= sum(counts[1:]), label + ': missing or invented marker ink samples')
            for name in ('occlusions','strokeOcclusions','textContacts'):
                values = part[name]
                require(set(values) <= set(label_ids) and all(type(n) is int and 0 < n <= counts[0] for n in values.values()),
                        label + ': ink sample ownership/counts')
            require(all(n <= part['occlusions'].get(owner,0) and n <= part['strokeSamples']
                        for owner,n in part['strokeOcclusions'].items()), label + ': stroke/total occlusion differs')
            occluded += sum(part['occlusions'].values()); text_contacts += sum(part['textContacts'].values())
            for bg in backgrounds:
                later = next(value['after'] for value in bg['paintedAfterEdges'] if value['edgeId']==marker['edgeId'])
                if _opaque(bg['paint']) and later and _overlap(part['box'],bg['box']):
                    contacts.append({'markerIndex':mi,'partIndex':pi_,'label':bg['edgeId']})
    require(scene['opaqueBackgroundBoxContacts'] == contacts, label + ': recomputed marker/background intersections differ')
    require(type(scene['opaqueOccludedInkSamples']) is int and scene['opaqueOccludedInkSamples'] == occluded
            and type(scene['markerInkTextContacts']) is int and scene['markerInkTextContacts'] == text_contacts,
            label + ': marker sample totals differ')
    retained = [conflict for conflict in scene['captionConflicts']
                if retained_own_route(conflict, scene, previous['visibility'] if previous else None)]
    require(scene.get('retainedOwnRouteConflicts', []) == retained, label + ': retained own-route scope differs')
    if clear:
        require(not contacts and occluded == text_contacts == 0
                and all(conflict in retained for conflict in scene['captionConflicts']),
                label + ': required marker or caption paint is not clear')
        for index,item in enumerate(labels):
            require(not any(_overlap(item['box'],other['box']) for other in labels[index+1:]), label + ': captions overlap')
            require(not any(_overlap(item['box'],node['box']) for node in scene['nodes']), label + ': caption overlaps a table')


def _xml_signature(node):
    # A descendant's tail is text inside this element. The selected root's
    # tail is outside its outerHTML and is deliberately excluded.
    return (node.tag.rsplit('}',1)[-1], tuple(sorted(node.attrib.items())), node.text or '',
            tuple((_xml_signature(child),child.tail or '') for child in node))


def _mul(a, b):
    return [a[0]*b[0]+a[2]*b[1], a[1]*b[0]+a[3]*b[1], a[0]*b[2]+a[2]*b[3],
            a[1]*b[2]+a[3]*b[3], a[0]*b[4]+a[2]*b[5]+a[4], a[1]*b[4]+a[3]*b[5]+a[5]]


def _svg_transform(value, label):
    result = [1,0,0,1,0,0]
    pattern = r'([A-Za-z]+)\s*\(([^()]*)\)'
    require(not re.sub(pattern,'',value).strip(' ,\t\n'), label + ': unsupported SVG transform')
    for kind, payload in re.findall(pattern,value):
        values = [float(number) for number in re.split(r'[\s,]+',payload.strip()) if number]
        require(all(finite(v) for v in values), label + ': invalid SVG transform')
        if kind == 'matrix' and len(values)==6: current = values
        elif kind == 'translate' and 1<=len(values)<=2: current=[1,0,0,1,values[0],values[1] if len(values)==2 else 0]
        elif kind == 'scale' and 1<=len(values)<=2: current=[values[0],0,0,values[-1],0,0]
        elif kind == 'rotate' and len(values) in (1,3):
            angle=values[0]*pi/180; current=[cos(angle),sin(angle),-sin(angle),cos(angle),0,0]
            if len(values)==3: current=_mul(_mul([1,0,0,1,values[1],values[2]],current),[1,0,0,1,-values[1],-values[2]])
        elif kind in ('skewX','skewY') and len(values)==1:
            current=[1,tan(values[0]*pi/180) if kind=='skewY' else 0,tan(values[0]*pi/180) if kind=='skewX' else 0,1,0,0]
        else: raise ValueError(label + ': unsupported SVG transform')
        result=_mul(result,current)
    return result


def validate_visibility_svg(raw, row, label):
    svg=ET.fromstring(raw); scene=row['visibility']
    parents={child:node for node in svg.iter() for child in node}; ordered=list(svg.iter()); order={node:i for i,node in enumerate(ordered)}
    tag=lambda node:node.tag.rsplit('}',1)[-1]
    classes=lambda node:set(node.get('class','').split())
    def matrix(node):
        ancestors=[]
        while node is not svg:
            ancestors.append(node); node=parents[node]
        result=[1,0,0,1,0,0]
        for node in reversed(ancestors): result=_mul(result,_svg_transform(node.get('transform',''),label))
        return result
    bounds=[float(value) for value in re.split(r'[\s,]+',svg.get('viewBox','').strip())]
    require(len(bounds)==4,label+': saved viewBox')
    _near(dict(zip(('x','y','width','height'),bounds)),scene['viewBox'],label+' saved viewport')
    routes=[node for node in ordered if tag(node)=='path' and 'relationshipLine' in classes(node)]
    require(len(routes)==len(scene['routes']),label+': saved route count')
    for node, observed in zip(routes,scene['routes']):
        require(node.get('data-id')==observed['edgeId'] and node.get('d')==observed['d'],label+': saved route identity/path')
        _near(matrix(node),observed['matrix'],label+' saved route matrix')
    actual_nodes=[node for node in ordered if tag(node)=='g' and 'node' in classes(node)]
    require(len(actual_nodes)==len(scene['nodes']),label+': saved table-node inventory')
    for node,observed in zip(actual_nodes,scene['nodes']):
        require(node.get('id')==observed.get('nodeId',observed.get('id'))
                and ''.join(node.itertext())==observed['text'],label+': saved table-node identity/text')
    for marker in scene['markers']:
        edge=routes[marker['edgeIndex']]
        match=re.search(r'#([^\s\)\"\']+)',edge.get('marker-'+marker['side'],''))
        candidates=[node for node in ordered if tag(node)=='marker' and match and node.get('id')==match[1]]
        require(len(candidates)==1,label+': saved marker reference')
        actual=candidates[0]
        require(actual.get('class')==marker['markerClass'] and actual.get('markerUnits','strokeWidth')==marker['units']
                and actual.get('orient')=='auto',label+': saved marker identity/units')
        _near([float(actual.get('refX','0')),float(actual.get('refY','0'))],[marker['refX'],marker['refY']],label+' saved marker reference point')
        expected=ET.fromstring('<svg>'+marker['definition']+'</svg>')
        require(tuple(_xml_signature(child) for child in actual)==tuple(_xml_signature(child) for child in expected),label+': saved marker definition')
        require(len(actual)==len(marker['parts']),label+': saved marker part count')
        for child,part in zip(actual,marker['parts']):
            require(tag(child)==part['kind'] and child.attrib==part['attributes'],label+': saved marker part attributes')
            if tag(child)=='circle':
                cx,cy,r=(float(child.get(key,'0')) for key in ('cx','cy','r'))
                _near(part['localBox'],dict(x=cx-r,y=cy-r,width=2*r,height=2*r),label+' circle geometry')
    labels=[node for node in ordered if tag(node)=='g' and 'label' in classes(node) and node.get('data-id')
            and any('edgeLabel' in classes(ancestor) for ancestor in _ancestors(node,parents))]
    require(len(labels)==len(scene['labels']),label+': saved caption count')
    for node,observed in zip(labels,scene['labels']):
        require(node.get('data-id')==observed['edgeId'] and ''.join(node.itertext())==observed['text'],label+': saved caption source/ownership')
        wrapper=next(ancestor for ancestor in _ancestors(node,parents) if 'edgeLabel' in classes(ancestor))
        require(wrapper.get('transform')==observed['transform'] and wrapper.get('data-zg-er-label-clearance')==observed['clearance'],
                label+': saved caption movement')
        # A row can contain nested styled spans; textContent includes all of them.
        rows=[''.join(child.itertext()) for child in node.iter() if tag(child)=='tspan' and 'row' in classes(child)]
        require(rows==observed['rows'],label+': saved authored row boundaries')
        if 'textSVG' in observed:
            actual_text=[_xml_signature(child) for child in node.iter() if tag(child)=='text']
            require(actual_text==[_xml_signature(ET.fromstring(raw)) for raw in observed['textSVG']],
                    label+': saved caption XML or style changed')
        backgrounds=[child for child in node.iter() if tag(child)=='rect' and 'background' in classes(child)]
        require(len(backgrounds)==len(observed['backgrounds']),label+': saved background inventory')
        for child,bg in zip(backgrounds,observed['backgrounds']):
            _near({key:float(child.get(key,'0')) for key in ('x','y','width','height')},bg['localBox'],label+' saved background geometry')
            _near(matrix(child),bg['matrix'],label+' saved background transform')
            require(bg['paintedAfterEdges']==[{'edgeId':edge.get('data-id'),'after':order[child]>order[edge]} for edge in routes],
                    label+': saved background paint order')


def _ancestors(node, parents):
    while node in parents:
        node=parents[node]
        yield node


def validate_pixel_proof(path, row, label, *, clear, expected_mutation=PIXEL_MUTATION):
    from PIL import Image, ImageChops
    proof=row['pixelProof']; scene=row['visibility']
    require(proof['threshold']==8 and proof['mutation']==expected_mutation,label+': pixel counterfactual contract')
    first=contained_file(path.parent,proof['normal'],label); second=contained_file(path.parent,proof['backgroundHidden'],label)
    require(digest(first)==proof['normalSHA256'] and digest(second)==proof['backgroundHiddenSHA256'],label+': pixel image bytes')
    with Image.open(first) as one,Image.open(second) as two:
        normal,hidden=one.convert('RGB'),two.convert('RGB')
    require(list(normal.size)==list(hidden.size)==proof['size'],label+': pixel image dimensions')
    projection=proof['projection']; m=_matrix(projection['matrix'],label); viewport=scene['viewBox']
    require(abs(projection['width']-1200)<.01 and normal.width==1200 and abs(normal.height-projection['height'])<1.1,
            label+': observed 1200px image projection')
    # SVG's default xMidYMid meet can center a few hundredths of a pixel after
    # the browser quantizes CSS height. Bind both scale and that centering.
    scale=min(projection['width']/viewport['width'],projection['height']/viewport['height'])
    left=(projection['width']-viewport['width']*scale)/2-viewport['x']*scale
    top=(projection['height']-viewport['height']*scale)/2-viewport['y']*scale
    _near(m,[scale,0,0,scale,left,top],label+' pixel projection',.002)
    expected=[(mi,pi_,part) for mi,marker in enumerate(scene['markers']) for pi_,part in enumerate(marker['parts'])]
    require(len(proof['parts'])==len(expected),label+': pixel marker inventory')
    total=0
    for measured,(mi,pi_,part) in zip(proof['parts'],expected):
        require((measured['markerIndex'],measured['partIndex'],measured['kind'])==(mi,pi_,part['kind']),label+': pixel part ownership')
        box=_mapped_box(part['box'],m,label)
        roi=[max(0,floor(box['x'])),max(0,floor(box['y'])),min(normal.width,ceil(box['x']+box['width'])),min(normal.height,ceil(box['y']+box['height']))]
        require(roi[2]>roi[0] and roi[3]>roi[1] and measured['roi']==roi,label+': recomputed pixel ROI')
        difference=ImageChops.difference(normal.crop(tuple(roi)),hidden.crop(tuple(roi)))
        count=sum(max(pixel)>=8 for pixel in difference.get_flattened_data())
        require(type(measured['differentPixels']) is int and measured['differentPixels']==count,label+': actual pixel difference')
        if clear: require(count==0,label+': visible marker changed when the background was removed')
        total+=count
    return {'markerParts':len(expected),'differentPixels':total}


def validate_own_route_pixel_proof(path, row, label, *, clear, expected_mutation=OWN_ROUTE_PIXEL_MUTATION):
    """Recount the targeted text/own-route counterfactual independently of markers."""
    from PIL import Image, ImageChops
    proof=row['ownRoutePixelProof']; marker_proof=row['pixelProof']; scene=row['visibility']
    require(proof['mutation']==expected_mutation and proof['backgroundAttributesRestored'] is True
            and proof['threshold']==8,label+': own-route pixel mutation contract')
    for field in ('normal','normalSHA256','size','projection','threshold'):
        require(proof[field]==marker_proof[field],label+': own-route proof uses another normal image or projection')
    ids=[caption['edgeId'] for caption in scene['labels']]
    require(len(ids)==1 and proof['edgesHidden']==ids
            and [caption['edgeId'] for caption in proof['labels']]==ids,
            label+': own-route pixel ownership or target inventory')
    first=contained_file(path.parent,proof['normal'],label)
    second=contained_file(path.parent,proof['ownRouteHidden'],label)
    require(first!=second and digest(first)==proof['normalSHA256']
            and digest(second)==proof['ownRouteHiddenSHA256'],label+': own-route actual image bytes')
    with Image.open(first) as one,Image.open(second) as two:
        normal,hidden=one.convert('RGB'),two.convert('RGB')
    require(list(normal.size)==list(hidden.size)==proof['size'],label+': own-route image dimensions')
    m=_matrix(proof['projection']['matrix'],label)
    total=0
    for measured,caption in zip(proof['labels'],scene['labels']):
        chars=[_box(char,label) for char in caption['chars']]
        require(chars,label+': empty own-route character measurement')
        x,y=min(char['x'] for char in chars),min(char['y'] for char in chars)
        box={'x':x,'y':y,'width':max(char['x']+char['width'] for char in chars)-x,
             'height':max(char['y']+char['height'] for char in chars)-y}
        _near(measured['box'],box,label+' own-route character bounds')
        projected=_mapped_box(box,m,label)
        roi=[max(0,floor(projected['x'])),max(0,floor(projected['y'])),
             min(normal.width,ceil(projected['x']+projected['width'])),min(normal.height,ceil(projected['y']+projected['height']))]
        require(roi[2]>roi[0] and roi[3]>roi[1] and measured['roi']==roi,label+': own-route actual character ROI')
        difference=ImageChops.difference(normal.crop(tuple(roi)),hidden.crop(tuple(roi)))
        count=sum(max(pixel)>=8 for pixel in difference.get_flattened_data())
        require(type(measured['differentPixels']) is int and measured['differentPixels']==count,
                label+': own-route actual pixel difference')
        if clear: require(count==0,label+': visible route remains inside the caption character region')
        total+=count
    if clear:
        require(scene['retainedOwnRouteConflicts']==[] and scene['captionConflicts']==[],
                label+': corrected own-route overlap cannot use the unchanged-output exception')
    return {'captions':len(ids),'differentPixels':total}


def normalized_caption_xml(values):
    def scale(match):
        value = float(match[1])
        require(finite(value) and value > 0, 'caption: invalid scale annotation')
        return 'data-zg-native-scale="' + format(value, '.12g') + '"'
    return [re.sub(r'data-zg-native-scale="([^\"]+)"', scale, value) for value in values]


def marker_structure(scene):
    fields = ('edgeId','edgeIndex','side','markerClass','definition','units','refX','refY','angle','matrix','endpoint')
    parts = ('index','kind','attributes','paint','localBox','box')
    return [{**{name:marker[name] for name in fields},
             'parts':[{name:part[name] for name in parts} for part in marker['parts']]}
            for marker in scene['markers']]


def stable_nodes(nodes):
    # Mermaid generates a fresh DOM ID per render. Each phase binds this ID
    # to its own saved SVG above; only cross-render equality omits that token.
    return [{key:value for key,value in node.items() if key!='nodeId'} for node in nodes]


def validate_parallel_association(row, label, *, clear):
    """Reconstruct the two route heights from saved path data, not marker claims.

    Unmoved captions may retain their original placement around their own line.
    A moved upper caption must remain above its line and the lower one below;
    both captions must remain nearer their own route and occupy separate bands.
    """
    scene=row['visibility']; routes=scene['routes']; captions=scene['labels']
    require(len(routes)==len(captions)==2,label+': expected exactly two parallel relations')
    number=r'[+\-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+\-]?\d+)?'
    token=re.compile(r'[A-Za-z]|'+number)
    centers={}
    for route in routes:
        path=route['d']; values=token.findall(path)
        require(not token.sub('',path).replace(',','').strip() and len(values)>=6 and len(values)%3==0,
                label+': unknown parallel route syntax')
        matrix=route['matrix']; _matrix(matrix,label+' parallel route')
        points=[]
        for at in range(0,len(values),3):
            require(values[at]==('M' if at==0 else 'L'),label+': parallel route must use absolute line segments')
            x,y=float(values[at+1]),float(values[at+2])
            require(finite(x) and finite(y),label+': non-finite parallel route')
            points.append((matrix[0]*x+matrix[2]*y+matrix[4],matrix[1]*x+matrix[3]*y+matrix[5]))
        require(max(point[1] for point in points)-min(point[1] for point in points)<.0001
                and abs(points[-1][0]-points[0][0])>.0001,label+': parallel route is not horizontal')
        require(route['edgeId'] not in centers,label+': duplicate parallel relation ID')
        centers[route['edgeId']]=(points[0][1]+points[-1][1])/2
    require(set(centers)=={caption['edgeId'] for caption in captions}
            and abs(max(centers.values())-min(centers.values()))>.0001,
            label+': ambiguous parallel caption ownership')
    observations=[]
    for caption in captions:
        box=caption['box']; _box(box,label+' parallel caption')
        owner=centers[caption['edgeId']]
        other=next(y for edge,y in centers.items() if edge!=caption['edgeId'])
        center=box['y']+box['height']/2
        side='above' if owner<other else 'below'
        observations.append({'edgeId':caption['edgeId'],'ownerY':owner,'otherY':other,'captionCenterY':center,
            'expectedSide':side,'actualSide':caption['clearance'],
            'nearestOwn':abs(center-owner)<abs(center-other),
            'outerSide':box['y']+box['height']<owner if side=='above' else box['y']>owner})
    ordered=sorted(captions,key=lambda caption:centers[caption['edgeId']])
    gap=ordered[1]['box']['y']-ordered[0]['box']['y']-ordered[0]['box']['height']
    expected={'captions':observations,'verticalGap':gap}
    _near(scene['parallelAssociation'],expected,label+' parallel association',.0001)
    if clear:
        require(all(item['nearestOwn'] for item in observations),label+': parallel caption is nearer the other route')
        require(all(item['actualSide'] is None or
                    (item['actualSide']==item['expectedSide'] and item['outerSide']) for item in observations),
                label+': moved parallel caption lost upper/lower ownership')
        require(gap>0,label+': parallel captions share a vertical band')
    return expected


def check_er_visibility(engine, core):
    sys.path.insert(0,str(ROOT/'tests'))
    inspector=import_module('inspect_er_visibility')
    path=OUT/'er'/f'visibility-{engine}.json'; record=read(path)
    validate_receipt(record,core,engine,'ER visibility',strict=True,before=BASE_CORE)
    require(record['release']==RELEASE and record['beforeRelease']==BASE_RELEASE,'visibility: actual SDK release pair')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_er_visibility.py')
            and record['probeFile']=='tests/browser_er_visibility.js'
            and record['probeSHA256']==digest(ROOT/record['probeFile']),'visibility: actual independent observer')
    require(record['measurementSHA256']==sha256((inspector.MEASURE+'\n'+inspector.TABLES).encode()).hexdigest()
            and record['measurementModulesSHA256']=={name:digest(ROOT/name) for name in (
                'tests/inspect_orientation_routes.py','tests/inspect_native_orientation.py','tests/inspect_er_paper_fit.py')},
            'visibility: transitive table/semantic observer bytes')
    require(record['moduleSHA256']=={name:digest(ROOT/name) for name in sorted(ER_SOURCES|{'src/standard-diagram.ts'})},
            'visibility: current ER implementation bytes')
    require(record['passed'] is True and record['failures']==[],'visibility: recorded failures')
    specs=inspector.manuscripts(); expected={case['id']+'-'+paper:(case,paper) for case in specs for paper in PAPERS}
    fixed={case['id']+'-A5':case for case in specs}
    orientation={case['id']+'-A5':case for case in specs
                 if case['id'] in {'er-audit-lr-preserve','er-visible-zero-or-more-rl'}}
    direction=inspector.direction_manuscript()
    derived_file=ROOT/'fixtures/er-visibility-cases/er-visible-parallel-lr.mmd'
    require(direction['sourceFile']=='tests/fixtures/er-visibility-parallel-rl.mmd'
            and direction['derivedFrom']==derived_file.relative_to(ROOT).as_posix()
            and derived_file.read_text().count(' direction LR\n')==1
            and direction['source']==derived_file.read_text().replace(' direction LR\n',' direction RL\n',1),
            'visibility: reverse-direction source changed beyond its direction')
    directions={direction['id']+'-'+paper:(direction,paper) for paper in PAPERS}
    direction_fixed={direction['id']+'-A5':direction}
    require(len({case['id'] for case in specs})==len(specs) and set(record['cases'])==set(expected)
            and set(record['fixed'])==set(fixed) and set(record['orientationControls'])==set(orientation)
            and len(orientation)==2 and set(record['directionControls'])==set(directions)
            and set(record['directionFixed'])==set(direction_fixed),'visibility: exact manuscript/condition inventory')
    coverage=sorted({(marker['markerClass'].split()[1],marker['side'])
                     for pair in record['cases'].values() for marker in pair['after']['visibility']['markers']})
    require(record['markerCoverage']==[list(value) for value in coverage]
            and set(coverage)=={(kind,side) for kind in ('onlyOne','zeroOrOne','oneOrMore','zeroOrMore') for side in ('start','end')},
            'visibility: all cardinality kinds and both endpoints')
    known={name+'-'+paper for name in ('er-audit-lr-preserve','er-fit-audit-rl') for paper in PAPERS}
    require(len(record['knownBaselineFailures'])==len(known) and set(record['knownBaselineFailures'])==known,
            'visibility: actual RC21 failure controls')
    pixel_pairs=0; own_route_pairs=0; cleared=[]; parallel_checks=[]
    for section in ('cases','fixed','orientationControls','directionControls','directionFixed'):
        for key,pair in record[section].items():
            if section in ('cases','directionControls'): case,paper=(expected if section=='cases' else directions)[key]
            else: case,paper={'fixed':fixed,'orientationControls':orientation,'directionFixed':direction_fixed}[section][key],'A5'
            is_fixed=section in ('fixed','directionFixed')
            require(set(pair)=={'before','after'},key+': exact visibility phases')
            for phase,row in pair.items():
                require(row['sourceFile']==case['sourceFile'] and row['sourceSHA256']==sha256(case['source'].encode()).hexdigest()
                        and row['visibilityExpectation']==case['visibilityExpectation']
                        and row['ownRouteMustClear'] is (case['id']=='er-visible-long-label-lr' and not is_fixed)
                        and row['request']=={'paper':paper,'paperFit':'fixed' if is_fixed else 'auto',
                                            'nativeOrientation':'auto' if section=='orientationControls' else 'preserve'},
                        key+': actual visibility source/request')
                if section.startswith('direction'):
                    require(row['sourceDerivation']=={'sourceFile':derived_file.relative_to(ROOT).as_posix(),
                            'sourceSHA256':digest(derived_file),'replaceFrom':' direction LR\n','replaceTo':' direction RL\n','count':1},
                            key+': reverse-direction source derivation')
                saved_er(path,row,case['source'],key+' '+phase)
                clear=not is_fixed and phase=='after' and case['visibilityExpectation']=='clear'
                require(all('paints' in item and 'textSVG' in item for item in row['visibility']['labels']),
                        key+': caption paint and original XML were not recorded')
                validate_visibility_observation(row,key+' '+phase,clear=clear,previous=pair['before'] if phase=='after' else None)
                raw=contained_file(path.parent,row['svgFile'],key).read_text()
                validate_visibility_svg(raw,row,key+' '+phase)
                if case['id'] in ('er-visible-parallel-lr','er-visibility-parallel-rl'):
                    validate_parallel_association(row,key+' '+phase,clear=clear)
                    if clear: parallel_checks.append(key)
                if not is_fixed and (paper=='A5' or case['id'] in (
                        'er-visible-parallel-lr','er-visibility-parallel-rl','er-visible-long-label-lr')):
                    validate_pixel_proof(path,row,key+' '+phase,clear=clear); pixel_pairs+=1
                if row['ownRouteMustClear']:
                    visible_route=validate_own_route_pixel_proof(path,row,key+' '+phase,clear=clear)
                    own_route_pairs+=1
                    if engine=='webkit' and paper=='A4' and phase=='before':
                        require(visible_route['differentPixels']>0,key+': actual RC21 own-route failure was not reproduced')
                if clear: cleared.append(section+'/'+key)
            before,after=pair['before'],pair['after']
            validate_er_record_pair(before,after,key,fixed=is_fixed)
            def caption_semantics(row):
                return [(item['edgeId'],item['text'],item['rows'],item['paints'],normalized_caption_xml(item['textSVG']))
                        for item in row['visibility']['labels']]
            require(caption_semantics(before)==caption_semantics(after),key+': caption text, author rows, paint or ownership changed')
            def marker_identity(row):
                return [(m['edgeId'],m['side'],m['definition'],m['units'],m['refX'],m['refY']) for m in row['visibility']['markers']]
            require(marker_identity(before)==marker_identity(after),key+': marker definition or relation association changed')
            _near(marker_structure(before['visibility']),marker_structure(after['visibility']),key+' marker geometry and paint',.0001)
            for field in ('nodes','routes'):
                a,b=before['visibility'][field],after['visibility'][field]
                if field=='nodes': a,b=stable_nodes(a),stable_nodes(b)
                _near(a,b,key+' unchanged '+field,.0001)
            for field in ('x','width'):
                _near(before['visibility']['viewBox'][field],after['visibility']['viewBox'][field],key+' horizontal viewport',.0001)
            if is_fixed:
                for field in ('labels','markers','nodes','routes','viewBox'):
                    a,b=before['visibility'][field],after['visibility'][field]
                    if field=='nodes': a,b=stable_nodes(a),stable_nodes(b)
                    _near(a,b,key+' fixed '+field,.0001)
            elif case['visibilityExpectation']=='preserve':
                require(after['visibility']['opaqueOccludedInkSamples']<=before['visibility']['opaqueOccludedInkSamples'],
                        key+': unsupported source gained hidden marker ink')
            if section=='cases' and key in known:
                circles=[part for marker in before['visibility']['markers'] for part in marker['parts'] if part['kind']=='circle']
                require(any(sum(part['strokeOcclusions'].values())>0 for part in circles),key+': RC21 missing-circle failure not reproduced')
                if paper=='A5': require(any(part['kind']=='circle' and part['differentPixels']>0 for part in before['pixelProof']['parts']),
                                        key+': baseline circle pixel failure not reproduced')
    return {'sources':len(specs),'conditions':len(expected),'fixedControls':len(fixed),'orientationControls':len(orientation),
            'directionControls':len(directions),'directionFixed':len(direction_fixed),'markerCoverage':record['markerCoverage'],'clearedConditions':cleared,
            'parallelAssociationConditions':parallel_checks,
            'pixelImagePairs':pixel_pairs,'ownRouteImagePairs':own_route_pairs,
            'baselineCircleFailures':len(known),'recordSHA256':digest(path),
            'scope':'Actual saved SVG identity, marker/background transforms and ownership, finite native paint samples and independently recounted PNG differences; arbitrary SVG paint is outside this bounded scope.'}


ER_GUARD_EXPECTED = {
    'clearance-above':2,'colored-background':2,'author-text-color':2,'clearance-below':2,'one-caption-blocked':1,
    'both-directions-blocked':0,'missing-edge-id':0,'duplicate-edge-id':0,'missing-label-id':0,'duplicate-label-id':0,
    'unknown-label-id':0,'missing-node-id':0,'duplicate-node-id':0,'unknown-marker-path':0,'marker-viewbox':0,
    'marker-transform':0,'marker-css-transform':0,'marker-unknown-units':0,'marker-ref':0,'relative-route':0,
    'curved-route':0,'middle-marker':0,'label-css-transform':0,'ancestor-filter':0,'foreign-object':0,
    'nested-svg':0,'fractional-scale':0,'fractional-skew':0,'missing-viewbox':0,'late-measurement-rollback':0,
    'unknown-foreign-marker':0,'bounded-height-growth':2,'height-budget-blocked':0,'height-growth-rollback':0,
}


def validate_er_guard_output(before_raw, after_raw, row, control, request, label, *, expected):
    require(type(row['count']) is int and row['count']==expected and type(row['second']) is int and row['second']==0
            and row['stable'] is True,label+': guard adoption/idempotence')
    before,after=ET.fromstring(before_raw),ET.fromstring(after_raw)
    old,new=list(before.iter()),list(after.iter())
    require(len(old)==len(new),label+': guard added or removed SVG elements')
    unchanged=before_raw==after_raw
    require(row['unchanged'] is unchanged and row['viewportUnchanged'] is (before.get('viewBox')==after.get('viewBox')),
            label+': actual refusal/viewport bytes disagree')
    inner_equal=tuple(_xml_signature(node) for node in before)==tuple(_xml_signature(node) for node in after)
    require(row['contentRestored'] is inner_equal,label+': actual content restoration differs')
    late=control in ('late-measurement-rollback','height-growth-rollback')
    require(type(row['trips']) is int and row['trips']==(2 if late else 0),label+': exception injection did not execute twice')
    if expected==0:
        require(unchanged and row['moved']==[],label+': rejected or failed mutation did not restore original XML')
        return
    moved=[]
    for first,second in zip(old,new):
        require(first.tag==second.tag and first.text==second.text and first.tail==second.tail,
                label+': guard changed text or element structure')
        left,right=dict(first.attrib),dict(second.attrib)
        if first is before and control=='bounded-height-growth':
            a=[float(n) for n in re.split(r'[\s,]+',left.pop('viewBox'))]
            b=[float(n) for n in re.split(r'[\s,]+',right.pop('viewBox'))]
            require(len(a)==len(b)==4 and all(finite(n) for n in a+b) and a[0]==b[0] and a[2]==b[2]
                    and b[1]<=a[1] and b[1]+b[3]>=a[1]+a[3] and b[3]>=a[3],label+': guard changed horizontal viewport or cropped old content')
            require(request and finite(request['heightPt']) and finite(request['plannedScale']) and request['plannedScale']>0
                    and b[3]*.75*request['plannedScale']<=request['heightPt']+1e-6,label+': guard exceeded the physical height budget')
        if left!=right:
            require(first.tag.rsplit('}',1)[-1]=='g' and 'edgeLabel' in first.get('class','').split(),
                    label+': guard changed non-caption ink')
            transform=right.pop('transform',None); direction=right.pop('data-zg-er-label-clearance',None)
            original=left.pop('transform','')
            match=re.fullmatch(r'translate\(0,([+\-0-9.eE]+)\) (.*)',transform or '')
            require(match is not None and match[2]==original and finite(float(match[1])) and float(match[1])!=0
                    and direction==('above' if float(match[1])<0 else 'below'),label+': guard moved a caption beyond vertical translation')
            owner=[node.get('data-id') for node in second.iter() if node.get('data-id')]
            require(len(owner)==1,label+': moved caption lost relation ownership')
            moved.append({'id':owner[0],'text':''.join(second.itertext()),'direction':direction,'transform':transform})
        require(left==right,label+': guard changed author paint, marker, text or route attributes')
    require(len(moved)==expected and row['moved']==moved,label+': actual moved-caption inventory')
    if control in ('clearance-above','clearance-below'):
        require(all(item['direction']==control.rsplit('-',1)[-1] for item in moved),label+': wrong tested clearance direction')


def validate_er_guard_input(original_raw, mutated_raw, control, request, label):
    original=ET.fromstring(original_raw); mutated=ET.fromstring(mutated_raw); expected=deepcopy(original)
    tag=lambda node:node.tag.rsplit('}',1)[-1]
    has=lambda node,name:name in node.get('class','').split()
    nodes=list(expected.iter()); actual=list(mutated.iter()); parents={child:node for node in expected.iter() for child in node}
    labels=[node for node in nodes if tag(node)=='g' and has(node,'edgeLabel')]
    edges=[node for node in nodes if tag(node)=='path' and has(node,'relationshipLine')]
    tables=[node for node in nodes if tag(node)=='g' and has(node,'node')]
    marker=next(node for node in nodes if tag(node)=='marker'); marker_path=next(node for node in marker if tag(node)=='path')
    inner=[node for label_node in labels for node in label_node.iter() if tag(node)=='g' and has(node,'label') and node.get('data-id')]
    require(len(labels)==len(edges)==len(inner)==2,label+': expected two historical relation labels')
    def counterpart(node): return actual[nodes.index(node)]
    def css(node,property_,value):
        def declarations(raw): return dict((part.split(':',1)[0].strip(),part.split(':',1)[1].strip()) for part in raw.split(';') if ':' in part)
        wanted={**declarations(node.get('style','')),property_:value}; found=counterpart(node).get('style','')
        require(declarations(found)==wanted,label+': wrong CSS mutation')
        node.set('style',found)
    backgrounds=[node for parent in labels for node in parent.iter() if tag(node)=='rect' and has(node,'background')]
    if control=='colored-background':
        for node in backgrounds: node.set('fill','#f4ecd8')
    elif control=='author-text-color':
        for parent in labels:
            for node in parent.iter():
                if tag(node) in ('text','tspan'): node.set('fill','#31708a')
    elif control in ('clearance-below','one-caption-blocked','both-directions-blocked','foreign-object','nested-svg','unknown-foreign-marker'):
        require(len(mutated)==len(expected)+1,label+': wrong added obstacle count')
        added=deepcopy(mutated[-1]); mutated.remove(mutated[-1])
        if control in ('foreign-object','nested-svg'):
            wanted='foreignObject' if control=='foreign-object' else 'svg'; size='1' if control=='foreign-object' else '100'
            require(tag(added)==wanted and added.attrib=={'width':size,'height':size} and len(added)==0,label+': wrong unknown element')
        elif control=='unknown-foreign-marker':
            require(tag(added)=='path' and added.attrib=={'d':'M100,70L150,70','marker-end':edges[0].get('marker-end'),'stroke':'#303437'},
                    label+': wrong foreign-marker mutation')
        else:
            require(tag(added)=='rect' and set(added.attrib)=={'x','y','width','height','fill','data-control-obstacle'}
                    and added.get('data-control-obstacle')==control and added.get('fill')=='#f8f8f8',label+': wrong obstacle mutation')
            box={key:float(added.get(key)) for key in ('x','y','width','height')}; _box(box,label)
            view=[float(value) for value in re.split(r'[\s,]+',expected.get('viewBox'))]
            require(box['y']==view[1] and box['width']>0 and box['height']>0,label+': obstacle did not cover the tested region')
            if control=='both-directions-blocked': _near(box,dict(zip(('x','y','width','height'),view)),label+' full obstacle')
            elif control=='clearance-below': require(abs(box['x']-view[0])<.0002 and abs(box['width']-view[2])<.0002 and box['height']<view[3],label+': upper obstacle region')
            else: require(abs(box['height']-view[3])<.0002,label+': blocked caption-column extent')
    elif control=='missing-edge-id': edges[0].attrib.pop('data-id')
    elif control=='duplicate-edge-id': edges[1].set('data-id',edges[0].get('data-id'))
    elif control=='missing-label-id': inner[0].attrib.pop('data-id')
    elif control=='duplicate-label-id': inner[1].set('data-id',inner[0].get('data-id'))
    elif control=='unknown-label-id': inner[0].set('data-id','unowned-control-label')
    elif control=='missing-node-id': tables[0].attrib.pop('id')
    elif control=='duplicate-node-id': tables[1].set('id',tables[0].get('id'))
    elif control=='unknown-marker-path': marker_path.set('d',marker_path.get('d')+' L100,100')
    elif control=='marker-viewbox': marker.set('viewBox','0 0 18 18')
    elif control=='marker-transform': marker.set('transform','translate(1,0)')
    elif control=='marker-css-transform': css(marker_path,'transform','translateX(1px)')
    elif control=='marker-unknown-units': marker.set('markerUnits','unknown')
    elif control=='marker-ref': marker.set('refX','1')
    elif control in ('relative-route','curved-route'):
        changed=counterpart(edges[0]).get('d',''); commands=re.findall(r'[A-DF-Za-df-z]',changed)
        require(commands==(['M','l'] if control=='relative-route' else ['M','Q']),label+': wrong route mutation')
        numbers=[float(value) for value in re.findall(r'[+\-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+\-]?\d+)?',changed)]
        require(len(numbers)==(4 if control=='relative-route' else 6) and all(finite(value) for value in numbers),label+': invalid route mutation')
        old_numbers=[float(value) for value in re.findall(r'[+\-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+\-]?\d+)?',edges[0].get('d'))]
        first,last=old_numbers[:2],old_numbers[-2:]
        wanted=first+[last[0]-first[0],last[1]-first[1]] if control=='relative-route' else first+[(first[0]+last[0])/2,first[1]-5]+last
        _near(numbers,wanted,label+' exact route mutation',.0002);edges[0].set('d',changed)
    elif control=='middle-marker': edges[0].set('marker-mid',edges[0].get('marker-start'))
    elif control=='label-css-transform': css(labels[0],'transform','translateY(1px)')
    elif control=='ancestor-filter': css(parents[labels[0]],'filter','blur(1px)')
    elif control=='fractional-scale': edges[0].set('transform','scale(1.0005)')
    elif control=='fractional-skew': edges[0].set('transform','matrix(1,0.0005,0,1,0,0)')
    elif control=='missing-viewbox': expected.attrib.pop('viewBox')
    elif control in ('bounded-height-growth','height-budget-blocked','height-growth-rollback'):
        view=[float(value) for value in re.split(r'[\s,]+',expected.get('viewBox'))]
        require(request and request['widthPt']==1000 and request['plannedScale']==1,label+': height-control request')
        _near(request['heightPt'],view[3]*.75 if control=='height-budget-blocked' else 1000,label+' exact height budget',.0001)
        for node in backgrounds:
            matrix=[1,0,0,1,0,0];chain=list(_ancestors(node,parents))
            for ancestor in list(reversed(chain[:-1]))+[node]: matrix=_mul(matrix,_svg_transform(ancestor.get('transform',''),label))
            altered=counterpart(node)
            _near(float(altered.get('y')),view[1]+4-matrix[5],label+' extended background y',.0002)
            _near(float(altered.get('height')),view[3]-8,label+' extended background height',.0002)
            node.set('y',altered.get('y'));node.set('height',altered.get('height'))
    else:
        require(control in ('clearance-above','late-measurement-rollback'),label+': unknown guard mutation')
    if control not in ('bounded-height-growth','height-budget-blocked','height-growth-rollback'):
        require(request is None,label+': unexpected guard paper request')
    require(_xml_signature(expected)==_xml_signature(mutated),label+': guard input changed beyond the declared mutation')


def check_er_guards(engine, core):
    sys.path.insert(0,str(ROOT/'tests')); inspector=import_module('inspect_er_visibility_controls')
    path=OUT/'er-controls'/f'visibility-controls-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'ER adapter guards')
    require(inspector.CONTROLS==ER_GUARD_EXPECTED,'ER guards: producer control expectations changed')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_er_visibility_controls.py')
            and record['measurementSHA256']==sha256(inspector.PROBE.encode()).hexdigest(),'ER guards: observer bytes')
    require(record['modulesSHA256']=={name:digest(ROOT/name) for name in (
        'src/native-er-clearance.ts','src/native-er-visibility.ts','src/engines/class-reflow.ts','tests/browser_er_visibility.ts')},
        'ER guards: actual transitive helper source')
    require(digest(contained_file(path.parent,record['probeFile'],'ER guards'))==record['probeSHA256'],'ER guards: saved probe bytes')
    with TemporaryDirectory(prefix='zugumi-er-visibility-probe-') as temporary:
        probe=Path(temporary)/'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_er_visibility.ts'),'--target=browser','--format=iife','--outfile='+str(probe)],cwd=ROOT,check=True,capture_output=True)
        require(digest(probe)==record['probeSHA256'],'ER guards: compiled current helper differs')
    old_path=ROOT/'evidence/rc21/er'/f'er-paper-fit-{engine}.json';old=read(old_path)
    require(record['inputReceiptSHA256']==digest(old_path) and old['coreSHA256']==BASE_CORE
            and record['environment']==old['environment'],'ER guards: actual historical SVG/environment')
    expected={name+'-'+control:(name,control,count) for name in ('er-audit-lr-preserve','er-fit-audit-rl') for control,count in ER_GUARD_EXPECTED.items()}
    require(set(record['cases'])==set(expected),'ER guards: complete LR/RL mutation inventory')
    adopted,refused=0,0
    for key,(name,control,count) in expected.items():
        row=record['cases'][key];original=old['cases'][name+'-A5']['after']
        actual_input=(old_path.parent/original['svgFile']).resolve()
        require(row['sourceFile']==original['sourceFile'] and row['sourceSHA256']==original['sourceSHA256']==digest(ROOT/original['sourceFile'])
                and row['inputCoreSHA256']==BASE_CORE and row['inputSVGFile']==actual_input.relative_to(ROOT).as_posix()
                and row['inputSVGSHA256']==original['svgSHA256']==digest(actual_input)
                and row['expectedMoved']==count and isinstance(row['mutation'],str) and row['mutation'],key+': guard source/previous SVG binding')
        snapshots={}
        for phase in ('before','after'):
            file=contained_file(path.parent,row[phase]['svgFile'],key)
            require(digest(file)==row[phase]['svgSHA256'],key+': actual guard SVG bytes')
            snapshots[phase]=file.read_text()
        validate_er_guard_input(actual_input.read_text(),snapshots['before'],control,row.get('request'),key)
        validate_er_guard_output(snapshots['before'],snapshots['after'],row,control,row.get('request'),key,expected=count)
        if count: adopted+=1
        else: refused+=1
    return {'controls':len(expected),'adopted':adopted,'refused':refused,'historicalInputs':2,
            'lateRollbackControls':4,'recordSHA256':digest(path),
            'scope':'Current compiled adapter on actual RC21 saved SVGs with declared mutations, exact static-ink preservation and rollback; SDK adoption is checked separately.'}


IMAGE_PIXEL_MUTATION = ('Original and controls use file-backed img documents; identity reserialization must paint identically; '
                        'only existing caption background visibility is hidden in the background control.')
IMAGE_ROUTE_MUTATION = ('Original and route-hidden images use file-backed img documents; only the single owning relationship '
                        'path visibility is hidden; original backgrounds are unchanged.')


def validate_delivery_control_svg(original_raw, control_raw, mode, label):
    """Bind each image counterfactual to only its declared visibility change."""
    require(mode in ('identity','background','route'),label+': unknown image control')
    original=ET.fromstring(original_raw);control=ET.fromstring(control_raw);expected=deepcopy(original)
    actual=list(control.iter());nodes=list(expected.iter())
    require(len(nodes)==len(actual),label+': image control changed element inventory')
    parents={child:node for node in nodes for child in node}
    local=lambda node:node.tag.rsplit('}',1)[-1]
    classes=lambda node:node.get('class','').split()
    changed=0
    for node,other in zip(nodes,actual):
        background=(local(node)=='rect' and 'background' in classes(node)
                    and any('edgeLabel' in classes(ancestor) for ancestor in _ancestors(node,parents)))
        route=local(node)=='path' and 'relationshipLine' in classes(node)
        if mode=='background' and background or mode=='route' and route:
            def declarations(raw):
                parts=[part.strip() for part in raw.split(';') if part.strip()]
                require(all(':' in part for part in parts),label+': malformed image-control style')
                values=[tuple(value.strip() for value in part.split(':',1)) for part in parts]
                require(len({key for key,_ in values})==len(values),label+': duplicate image-control declaration')
                return dict(values)
            require(declarations(other.get('style',''))=={**declarations(node.get('style','')),'visibility':'hidden'},
                    label+': image control changed paint beyond visibility')
            node.set('style',other.get('style'));changed+=1
    # Preserve qualified names here: changing an SVG node into an element in
    # another namespace is not an identity serialization.
    def signature(node):
        return (node.tag,tuple(sorted(node.attrib.items())),node.text or '',
                tuple((signature(child),child.tail or '') for child in node))
    require(signature(expected)==signature(control),label+': image control changed original content or geometry')
    require(changed==(0 if mode=='identity' else 1) if mode!='background' else changed>0,
            label+': image control targeted another relation or no background')
    return changed


def validate_image_repaint(path, row, label, original_raw):
    from PIL import Image, ImageChops
    repaint=row['imageRepaint']; normal_info=row['pixelProof'];proof=row['imagePixelProof']
    file=contained_file(path.parent,repaint['path'],label)
    normal_file=contained_file(path.parent,normal_info['normal'],label)
    require(repaint['sourceURLKind']=='file' and repaint['threshold']==8
            and repaint['role']=='diagnostic-only: inline and image documents may rasterize at different subpixel origins'
            and digest(file)==repaint['sha256'] and digest(normal_file)==normal_info['normalSHA256'],
            label+': delivered image repaint bytes or source kind')
    with Image.open(file) as first,Image.open(normal_file) as second:
        image,normal=first.convert('RGB'),second.convert('RGB')
    require(list(image.size)==repaint['size'] and list(normal.size)==repaint['inlineSize']==normal_info['size'],
            label+': delivered image or inline dimensions are misreported')
    count=None if image.size!=normal.size else sum(max(pixel)>=8 for pixel in ImageChops.difference(image,normal).get_flattened_data())
    require((repaint['differentPixels'] is None if count is None else type(repaint['differentPixels']) is int)
            and repaint['differentPixels']==count,label+': actual diagnostic inline/image pixel difference')
    require(proof['normal']==repaint['path'] and proof['normalSHA256']==repaint['sha256'] and proof['size']==repaint['size'],
            label+': image proof does not use the actual delivered file repaint')
    expected={'identity','background','route'} if row['ownRouteMustClear'] else {'identity','background'}
    require(set(proof['controls'])==expected,label+': image control inventory')
    paths=set()
    for mode,control in proof['controls'].items():
        svg=contained_file(path.parent,control['path'],label)
        require(svg.parent==path.parent/'delivery-svg' and svg not in paths and digest(svg)==control['sha256'],
                label+': actual image-control SVG bytes or ownership')
        paths.add(svg)
        validate_delivery_control_svg(original_raw,svg.read_text(),mode,label+' '+mode)
    identity=proof['identity']; identity_path=contained_file(path.parent,identity['path'],label)
    require(identity_path!=file and digest(identity_path)==identity['sha256'],label+': actual identity repaint bytes')
    with Image.open(identity_path) as second: identical=second.convert('RGB')
    require(identical.size==image.size,label+': identity repaint dimensions')
    identity_count=sum(max(pixel)>=8 for pixel in ImageChops.difference(image,identical).get_flattened_data())
    require(type(identity['differentPixels']) is int and identity['differentPixels']==identity_count==0,
            label+': same image document differs after identity serialization')
    observed={**row,'pixelProof':proof}
    validate_pixel_proof(path,observed,label+' image',clear=True,expected_mutation=IMAGE_PIXEL_MUTATION)
    if row['ownRouteMustClear']:
        observed['ownRoutePixelProof']=row['ownRouteImagePixelProof']
        validate_own_route_pixel_proof(path,observed,label+' image',clear=True,expected_mutation=IMAGE_ROUTE_MUTATION)
    return count


def check_er_delivery(engine, core):
    from base64 import b64decode
    from make_development_reader import portable
    path=OUT/'er'/f'delivery-visibility-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'ER delivered SVG',strict=True)
    require(record['release']==RELEASE and record['kind']=='final-portable-svg-repaint'
            and record['passed'] is True and record['failures']==[],'ER delivery: release/result scope')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_er_delivery_visibility.py')
            and record['probeFile']=='tests/browser_er_visibility.js'
            and record['probeSHA256']==digest(ROOT/record['probeFile'])
            and record['helperSHA256']=={name:digest(ROOT/name) for name in (
                'tests/inspect_er_visibility.py','scripts/make_development_reader.py','scripts/make_er_visibility_reader.py')},
            'ER delivery: actual observer and portable SVG helpers')
    require(record['readerPath']=='evidence/rc22/index.html' and record['readerSHA256']==digest(OUT/'index.html')
            and record['caseReportPath']=='evidence/rc22/cases/current-chromium.json'
            and record['caseReportSHA256']==digest(OUT/'cases/current-chromium.json'),
            'ER delivery: current reader and original measured catalogue')
    report=read(OUT/'cases/current-chromium.json')
    validate_receipt(report,core,'chromium','ER delivery source',strict=True)
    require(report['version']==RELEASE and report['mode']=='proof','ER delivery: source proof release')
    originals={case['id']:case for case in report['cases']}
    targets=[(name,paper) for name in ('er-visible-long-label-lr','er-visible-parallel-lr') for paper in PAPERS]
    targets.append(('er-audit-lr-preserve','A5'))
    require(list(record['cases'])==[name+'-'+paper for name,paper in targets],'ER delivery: exact final figure conditions')
    font_count=0; inline_differences={}
    for name,paper in targets:
        key=name+'-'+paper;row=record['cases'][key];original=originals[name];item=original['papers'][paper]
        source='fixtures/'+('paper-cases' if name=='er-audit-lr-preserve' else 'er-visibility-cases')+'/'+name+'.mmd'
        raw=OUT/'cases/current-svg'/item['svgFile'];artwork=OUT/'figures'/(key+'.svg')
        require(item['ok'] and row['id']==name and row['paper']==paper and row['sourceFile']==source
                and row['sourceSHA256']==original['sourceSHA256']==digest(ROOT/source)
                and row['rawSVGPath']==raw.relative_to(ROOT).as_posix()
                and row['rawSVGSHA256']==item['svgSHA256']==digest(raw)
                and row['inputSVGPath']==artwork.relative_to(ROOT).as_posix()
                and row['svgFile']=='../figures/'+artwork.name
                and row['inputSVGSHA256']==row['svgSHA256']==digest(artwork),key+': delivered source/figure identity')
        require(row['request']=={'paper':paper,'paperFit':'auto','nativeOrientation':'preserve'}
                and row['ownRouteMustClear'] is (name=='er-visible-long-label-lr'),key+': exact delivered condition')
        text=artwork.read_text()
        require(text==portable(raw.read_text()),key+': delivered SVG differs from the current measured SVG and embedded font conversion')
        geometry.validate_saved_drawing(raw.read_text(),text,item['svgSHA256'],row['svgSHA256'],key)
        fonts=[b64decode(value,validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)',text)]
        require(fonts and row['embeddedFonts']==[{'bytes':len(data),'sha256':sha256(data).hexdigest()} for data in fonts],
                key+': actual embedded Japanese font bytes')
        families=re.findall(r'@font-face\{font-family:"([^"]+)"',text)
        require(len(families)==len(fonts) and row['loadedFonts']
                and all(value['status']=='loaded' for value in row['loadedFonts'])
                and {value['family'].strip('"\'') for value in row['loadedFonts']}==set(families),
                key+': embedded fonts were not loaded before observation')
        font_count+=len(fonts)
        # The observer reads a saved SVG without invoking the SDK. Its route
        # IDs are also bound to the actual XML immediately below.
        observed={**row,'edges':[{'id':route['edgeId']} for route in row['visibility']['routes']]}
        validate_visibility_observation(observed,key+' delivered',clear=True)
        validate_visibility_svg(text,observed,key+' delivered')
        validate_pixel_proof(path,observed,key+' delivered',clear=True)
        if row['ownRouteMustClear']:validate_own_route_pixel_proof(path,observed,key+' delivered',clear=True)
        if name=='er-visible-parallel-lr':validate_parallel_association(observed,key+' delivered',clear=True)
        inline_differences[key]=validate_image_repaint(path,observed,key+' delivered',text)
    return {'conditions':len(targets),'embeddedFontsChecked':font_count,'imageRepaints':len(targets),
            'identityImagePairs':len(targets),'markerImagePairs':len(targets),'ownRouteImagePairs':2,
            'parallelAssociationConditions':2,'inlineImageDifferentPixels':inline_differences,'recordSHA256':digest(path),
            'scope':'Final distributed SVGs with actual embedded fonts, independently repainted inline and as file images. Identity and visibility controls use the same image path; inline/image raster differences are measured, not used as an equality gate. No SDK redraw.'}


def check_timing(engine):
    path = OUT / f'typography-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine,
                                     baseline_core=BASE_CORE, baseline_version=BASE_RELEASE)
    return {'cases': len(record['cases']),
            'verifiedRawSamples': sum(len(row[phase]['samples']) for row in record['cases'].values()
                                      for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False,
            'recordSHA256': digest(path)}


def verify(previous_archive, runtime):
    require(read(ROOT / 'package.json')['version'] == RELEASE, 'RC22 verifier called for another release')
    archived, old_catalogues, checks = baseline(previous_archive)
    bundles = bundle_hashes()
    core = bundles['dist/zugumi.js']
    checks['implementationScope'] = check_unchanged_implementation(previous_archive, archived)
    full_catalogues = {}
    for engine in ENGINES:
        full, catalogue = check_catalogue(engine, core, old_catalogues[engine])
        full_catalogues[engine] = full
        checks[engine] = {'catalogue': catalogue,
                         'savedReadability': check_saved_readability(engine, core, full),
                         'erPaperFit': check_er(engine, core),
                         'savedErPaperFit': check_saved_er(engine, core),
                         'erVisibility': check_er_visibility(engine, core),
                         'erGuards': check_er_guards(engine, core),
                         'erDeliveredSvg': check_er_delivery(engine, core),
                         'performance': check_timing(engine),
                         'reader': check_reader(engine, core, full)}
    checks['crossBrowserOutcomesMatch'] = checks['chromium']['catalogue']['outcomes'] == checks['webkit']['catalogue']['outcomes']
    checks['crossBrowserCatalogue'] = check_cross_browser_catalogue(full_catalogues)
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
              'historicalEvidence': 'RC21 evidence and all historical release verifiers are byte-bound to the original RC21 source archive. RC22 comparisons execute actual RC21 and current bundles. Historical state/sequence/routing guard receipts are preserved, not newly executed. Current catalogue, saved readability, ER table/visibility/guard, runtime, reader and PDF scopes are reported separately.',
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
