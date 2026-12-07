"""Prepare new RC38 release records only from completed, identity-bound evidence.

No existing output is replaced. An optional public-source equivalence receipt
must identify the same accepted Git tree; a bare commit ID is not equivalence
proof. Source, SDK and visual checks must already exist and pass.
"""

import argparse
from hashlib import sha256
import json
import lzma
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tempfile

VERSION = '0.1.0-rc.38'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
FEATURES = ('sequence-self-label-variants', 'er-identifier-clearance')

def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    value = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def git_tree(root, commit):
    require(isinstance(commit, str) and re.fullmatch('[a-f0-9]{40}', commit), 'Expected an immutable source commit')
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        environment.pop(name, None)
    kind = subprocess.check_output(['git', '-C', str(root), 'cat-file', '-t', commit], env=environment, text=True).strip()
    require(kind == 'commit', 'Source identity is not a commit object')
    return subprocess.check_output(['git', '-C', str(root), 'rev-parse', commit + '^{tree}'], env=environment, text=True).strip()


def ordinary(path, directory=False):
    path = Path(path).absolute()
    require(not path.is_symlink() and not any(parent.is_symlink() for parent in path.parents), 'Linked release input')
    require(path.is_dir() if directory else path.is_file() and stat.S_ISREG(path.stat().st_mode),
            'Expected an ordinary release input')
    return path.resolve()


def safe_name(name):
    require(isinstance(name, str) and name and not Path(name).is_absolute()
            and '\\' not in name and all(p not in ('', '.', '..') for p in name.split('/')),
            'Unsafe release record path')
    return name


def inventory(directory):
    result = {}
    for path in sorted(ordinary(directory, True).rglob('*')):
        require(not path.is_symlink(), 'Linked release inventory')
        if not path.is_dir():
            ordinary(path)
            result[path.relative_to(directory).as_posix()] = digest(path)
    return result


def verify_proof_pages(review, report, proofs, visual):
    """Bind each human review to one exact specimen, saved PDF and raster."""
    books = proofs.get('books', {})
    require(set(books) == {'A4', 'A5'} and books == report.get('proofs')
            and proofs.get('drawingBrowsers') == ['chromium', 'webkit']
            and proofs.get('printBrowser') == 'chromium'
            and proofs.get('externalRequests') == [] and proofs.get('pageErrors') == [],
            'Proof books do not match the final report')
    selected = report.get('selected', [])
    require(len(selected) == 3 and len({item['id'] for item in selected}) == 3,
            'The final proof specimen set differs')
    jobs = [(engine, item) for engine in ('chromium', 'webkit') for item in selected]
    expected = {}
    pages = []
    for paper, book in books.items():
        require(book.get('file') == f'proof-{paper}.pdf'
                and book.get('pageCount') == len(book.get('pages', [])) == len(jobs)
                and book.get('sha256') == digest(review / book['file'])
                == report['filesSHA256'].get(book['file']), 'Final PDF identity or page count differs')
        for number, (page, (engine, item)) in enumerate(zip(book['pages'], jobs), 1):
            drawing = item['browsers'][engine][paper]['after']
            require(page.get('page') == number and page.get('id') == item['id']
                    and page.get('drawingBrowser') == engine
                    and page.get('sourceSHA256') == item['sourceSHA256']
                    and page.get('svgSHA256') == drawing['svgSHA256']
                    and page.get('fits') == page.get('drawingPrinted') == drawing['fits']
                    and page.get('diagnostics') == drawing['diagnostics'],
                    'Proof page does not identify its selected source and drawing')
            image = f'proof-{paper}-{number}.png'
            image_hash = digest(review / image)
            require(image_hash == report['filesSHA256'].get(image), 'Final proof raster differs')
            expected[(paper, number)] = dict(image=image, imageSHA256=image_hash,
                pdfSHA256=book['sha256'], specimen=item['id'], drawingBrowser=engine,
                sourceSHA256=item['sourceSHA256'], svgSHA256=drawing['svgSHA256'],
                fits=drawing['fits'], drawingPrinted=page['drawingPrinted'], diagnostics=drawing['diagnostics'])
            pages.append(page)
    reviewed = visual.get('pages', [])
    require(len(reviewed) == len(expected) == 12
            and {(page.get('paper'), page.get('page')) for page in reviewed} == set(expected),
            'Visual review must cover every final page exactly once')
    for page in reviewed:
        require(page.get('passed') is True and isinstance(page.get('observations'), list)
                and bool(page['observations'])
                and all(isinstance(note, str) and note.strip() for note in page['observations'])
                and all(page.get(key) == value for key, value in expected[(page['paper'], page['page'])].items()),
                'Visual review does not match its final specimen, PDF and raster')
    return pages


def verify_individual_visual_receipts(evidence, proofs, visual):
    receipts = visual.get('receipts', {})
    require(set(receipts) == {'proof-visual-review-A4.json', 'proof-visual-review-A5.json'},
            'Both independent six-page visual receipts are required')
    combined = {(row['paper'], row['page']): row for row in visual['pages']}
    paths = []
    for paper in PAPERS:
        name = f'proof-visual-review-{paper}.json'
        identity = receipts[name]
        path = ordinary(evidence / name)
        require(digest(path) == identity['sha256'] and path.stat().st_size == identity['bytes'],
                'An independent visual receipt changed')
        row = read(path)
        require(row.get('paper') == paper and row.get('passed') is True
                and all(row.get(key) == visual[key] for key in ('kind', 'version', 'coreSHA256',
                    'acceptanceSHA256', 'reportSHA256', 'proofsSHA256'))
                and row.get('openedEachPageIndividually') is True
                and row.get('actualFinalPDFRasterBindingChecked') is True
                and row.get('physicalPrinterChecked') is False and row.get('macOSWKWebViewChecked') is False
                and row.get('pdfFile') == proofs['books'][paper]['file']
                and row.get('pdfSHA256') == proofs['books'][paper]['sha256'],
                'An independent visual receipt identifies another build or PDF')
        pages = row.get('pages', [])
        require(isinstance(pages, list) and len(pages) == 6
                and {(page.get('paper'), page.get('page')) for page in pages} == {(paper, number) for number in range(1, 7)}
                and all(page == combined[(paper, page['page'])] for page in pages),
                'Independent visual observations differ from the combined review')
        paths.append(path)
    return paths


def catalogue_records(accepted, report, core):
    summaries, identities, diagnostics = {}, {}, {}
    for engine in ENGINES:
        catalogue = read(ordinary(accepted / ('development-' + engine + '.json')))
        comparison = read(ordinary(accepted / ('catalogue-comparison-' + engine + '.json')))
        cases = catalogue['cases']
        require(catalogue.get('version') == VERSION and catalogue.get('coreSHA256') == core
                and isinstance(cases, list) and cases and len({row['id'] for row in cases}) == len(cases)
                and all(set(row['papers']) == {'A4', 'A5'} for row in cases),
                'Final catalogue identity or manuscript inventory differs')
        identities[engine] = [(row['id'], row['sourceSHA256']) for row in cases]
        summary = dict(conditions=comparison['counts']['sharedConditions'], regressions=len(comparison['regressions']),
            newCleanPasses=len(comparison['newPasses']),
            retainedDiagnosticConditions=comparison['counts']['retainedDiagnosticConditions'])
        require(summary['conditions'] == len(cases) * 2 and summary['regressions'] == 0
                and report['summary'][engine] == summary, 'Catalogue summary does not match the actual final comparison')
        summaries[engine] = {**summary, 'manuscripts': len(cases)}
        diagnostics[engine] = catalogue_diagnostic_rows(cases)
    require(identities['chromium'] == identities['webkit'], 'The two catalogues used different manuscript inventories')
    return summaries, diagnostics


def catalogue_diagnostic_rows(cases):
    """Keep unsupported results distinct from measured overflow inspections."""
    result = []
    for row in cases:
        for paper, drawing in row['papers'].items():
            if not drawing['diagnostics'] and drawing.get('fits') is True:
                continue
            measured = drawing.get('overflowInspection') or drawing
            result.append(dict(id=row['id'], paper=paper, fits=measured.get('fits'),
                widthPt=measured.get('widthPt'), heightPt=measured.get('heightPt'),
                minTextPt=measured.get('minPt'), diagnostics=drawing['diagnostics'],
                measurementSource='overflowInspection' if drawing.get('overflowInspection') else 'primary-result'))
    return result


def complete_stage_archive(root, accepted, target, receipt, core):
    before = inventory(accepted)
    files = [dict(path=(accepted / name).relative_to(root).as_posix(), bytes=(accepted / name).stat().st_size,
                  sha256=checksum) for name, checksum in before.items() if Path(name).suffix.lower() not in ('.svg', '.png')]
    require(files, 'No complete-stage records to archive')
    with lzma.open(target, 'wb', preset=6) as compressed:
        with tarfile.open(fileobj=compressed, mode='w|', format=tarfile.PAX_FORMAT) as archive:
            for row in files:
                path = ordinary(root / row['path'])
                info = tarfile.TarInfo(row['path'])
                info.size, info.mode, info.mtime = row['bytes'], 0o644, 0
                with path.open('rb') as stream:
                    archive.addfile(info, stream)
                require(digest(path) == row['sha256'], 'A stage record changed during compression')
    with tarfile.open(target, 'r:xz') as archive:
        members = archive.getmembers()
        require([row.name for row in members] == [row['path'] for row in files], 'Saved stage archive inventory differs')
        for member, row in zip(members, files):
            require(member.isfile() and member.size == row['bytes'], 'Saved stage member differs')
            value = sha256()
            with archive.extractfile(member) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    value.update(block)
            require(value.hexdigest() == row['sha256'], 'Saved stage bytes differ')
    require(inventory(accepted) == before, 'Acceptance changed during record compression')
    return dict(kind='rc38-complete-stage-records', version=VERSION, passed=True, coreSHA256=core,
        acceptanceSHA256=digest(accepted / 'acceptance.json'), stageCount=len(receipt['steps']),
        archive=target.name, archiveSHA256=digest(target), archiveBytes=target.stat().st_size, files=files)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def feature_records(accepted, receipt, core):
    stages = {row['name']: row for row in receipt['steps']}
    summaries, records = {}, {}
    for family in FEATURES:
        summaries[family], records[family] = {}, {}
        for engine in ENGINES:
            name = f'{family}/{engine}/{family}-{engine}.json'
            path = ordinary(accepted / name)
            stage = stages[family + '-' + engine]
            record = read(path)
            observed = record.get('environment', record.get('browser'))
            observed = observed.get('engine') if isinstance(observed, dict) else observed
            require(stage['filesSHA256'].get(name) == digest(path)
                    and record.get('passed') is True and record.get('version') == VERSION
                    and record.get('coreSHA256') == core and observed == engine,
                    'A feature record differs from its accepted stage')
            require(all(not record.get(field) for field in ('failures', 'pageErrors', 'externalRequests', 'network'))
                    and not record.get('developmentOnly') and not record.get('targetOnly'),
                    'A feature record is incomplete or contains a failure')
            require(len(record.get('cases', {})) == (48 if family == FEATURES[0] else 24)
                    and len(record.get('directControls', {})) == (17 if family == FEATURES[0] else 19),
                    'Feature condition or control count differs')
            summaries[family][engine] = dict(file=name, sha256=digest(path), conditions=len(record['cases']),
                directControls=len(record['directControls']), includedInAcceptance=True)
            records[family][engine] = record
    return summaries, records


def er_gutters(row):
    padding = row.get('reopenedPadding', {})
    if padding.get('complete') is not True:
        return None, None
    groups = [padding.get(field, {}) for field in ('minimumClearancePt', 'minimumTitleClearancePt')]
    require(all(finite(group.get(side)) for group in groups for side in ('top', 'bottom', 'left', 'right')),
            'A saved ER gutter is not finite')
    return (min(group[side] for group in groups for side in ('top', 'bottom')),
            min(group[side] for group in groups for side in ('left', 'right')))


def measured_er_type(row):
    values = [cell['fontPt'] for table in row.get('tables', []) for record in table['rows']
              for cell in record['cells'] if cell.get('fontPt')]
    require(values and all(finite(value) and value > 0 for value in values), 'Measured ER type is unavailable')
    return min(values)


def selected_measurements(report, records):
    result = {}
    for item in report['selected']:
        result[item['id']] = dict(sourceFile=item['sourcePath'], sourceSHA256=item['sourceSHA256'], browsers={})
        for engine in ENGINES:
            result[item['id']]['browsers'][engine] = {}
            for paper in PAPERS:
                pair = records[item['family']][engine]['cases'][item['case'] + '-' + paper + '-auto']
                require(pair['sourceFile'] == item['sourcePath'] and pair['sourceSHA256'] == item['sourceSHA256'],
                        'Selected measurements identify another manuscript')
                phases = {}
                for phase in ('before', 'after'):
                    raw, shown = pair[phase], item['browsers'][engine][paper][phase]
                    require(raw['svgSHA256'] == shown['rawSvgSHA256'] and raw.get('sourcePreserved') is True,
                            'Selected measurements identify another saved SVG')
                    row = dict(fits=shown['fits'], widthPt=shown['widthPt'], heightPt=shown['heightPt'],
                        reportedMinTextPt=shown['minPt'], diagnostics=shown['diagnostics'],
                        rawSvgSHA256=raw['svgSHA256'], displayedSvgSHA256=shown['svgSHA256'])
                    if item['family'] == FEATURES[0]:
                        require(raw['messageInkContacts'] == raw['reopenedMessageInkContacts']
                                and raw['allCaptionContacts'] == raw['reopenedCaptionContacts'],
                                'Saved sequence measurements differ')
                        row.update(minTextPt=raw['minPaintPt'], messageInkContacts=len(raw['messageInkContacts']),
                            conditionCaptionContacts=len(raw['allCaptionContacts']), wordSplits=raw['savedAudit']['wordSplits'])
                    else:
                        vertical, horizontal = er_gutters(raw)
                        require(vertical is not None and horizontal is not None, 'Selected ER padding is incomplete')
                        row.update(minTextPt=measured_er_type(raw), minimumVerticalClearancePt=vertical,
                            minimumHorizontalClearancePt=horizontal, sourceDirection=raw['native'].get('sourceDirection'),
                            selectedDirection=raw['native'].get('selectedDirection'))
                    phases[phase] = row
                result[item['id']]['browsers'][engine][paper] = phases
    return result


def remaining_controls(records):
    result = {'sequence': [], 'er': []}
    for engine in ENGINES:
        for name, pair in records[FEATURES[0]][engine]['cases'].items():
            request, before, after = pair['request'], pair['before'], pair['after']
            if request['paperFit'] != 'auto' or request['appearance']:
                continue
            if after['messageInkContacts'] or after['allCaptionContacts'] or not after['fits']:
                result['sequence'].append(dict(case=name, engine=engine, request=request,
                    sourceFile=pair['sourceFile'], sourceSHA256=pair['sourceSHA256'], svgSHA256=after['svgSHA256'],
                    beforeMessageContacts=len(before['messageInkContacts']), messageContacts=len(after['messageInkContacts']),
                    captionContacts=len(after['allCaptionContacts']), fits=after['fits'],
                    widthPt=after['widthPt'], heightPt=after['heightPt'], minTextPt=after['minPaintPt'],
                    diagnostics=after['diagnostics']))
        for name, pair in records[FEATURES[1]][engine]['cases'].items():
            request, after = pair['request'], pair['after']
            if request['fit'] != 'auto' or 'appearance' in request or 'theme' in request:
                continue
            vertical, horizontal = er_gutters(after)
            if not after['fits'] or vertical is None or min(vertical, horizontal) < 1.5:
                result['er'].append(dict(case=name, engine=engine, request=request,
                    sourceFile=pair['sourceFile'], sourceSHA256=pair['sourceSHA256'], svgSHA256=after['svgSHA256'],
                    fits=after['fits'], widthPt=after['widthPt'], heightPt=after['heightPt'],
                    minTextPt=measured_er_type(after), minimumVerticalClearancePt=vertical,
                    minimumHorizontalClearancePt=horizontal, diagnostics=after['diagnostics'],
                    sourceDirection=after['native'].get('sourceDirection'), selectedDirection=after['native'].get('selectedDirection')))
    return result


def selected_tab_insets(report, records):
    """Keep keyword-tab geometry distinct from message and condition-caption contacts."""
    result = []
    for item in report['selected']:
        if item['family'] != FEATURES[0]:
            continue
        for engine in ENGINES:
            for paper in PAPERS:
                name = item['case'] + '-' + paper + '-auto'
                pair = records[FEATURES[0]][engine]['cases'][name]
                before, after = pair['before'], pair['after']
                a, b = before.get('fragmentTabInsetPt'), after.get('fragmentTabInsetPt')
                require(finite(a) and finite(b), 'Selected fragment-tab insets are unavailable')
                if b >= 0:
                    continue
                require(pair['sourceFile'] == item['sourcePath'] and pair['sourceSHA256'] == item['sourceSHA256'],
                        'Selected fragment-tab measurements identify another source')
                result.append(dict(specimen=item['id'], case=name, engine=engine, paper=paper,
                    request=pair['request'], sourceFile=pair['sourceFile'], sourceSHA256=pair['sourceSHA256'],
                    beforeSvgSHA256=before['svgSHA256'], afterSvgSHA256=after['svgSHA256'],
                    beforeFragmentTabInsetPt=a, afterFragmentTabInsetPt=b,
                    retained=abs(a - b) <= .0001,
                    beforeMessageInkContacts=len(before['messageInkContacts']),
                    afterMessageInkContacts=len(after['messageInkContacts']),
                    beforeConditionCaptionContacts=len(before['allCaptionContacts']),
                    afterConditionCaptionContacts=len(after['allCaptionContacts'])))
    return result


def limits_document(measurements, catalogues, diagnostics, limits, source, tab_insets):
    number = lambda value: f'{value:.3f}' if finite(value) else 'not measurable'
    selected = []
    for identifier, item in measurements.items():
        for engine, papers in item['browsers'].items():
            for paper, phases in papers.items():
                before, after = phases['before'], phases['after']
                detail = (f"message contacts {before['messageInkContacts']} → {after['messageInkContacts']}; "
                          f"caption contacts {after['conditionCaptionContacts']}; word splits {after['wordSplits']}"
                          if 'messageInkContacts' in after else
                          f"vertical gutter {before['minimumVerticalClearancePt']:.3f} → {after['minimumVerticalClearancePt']:.3f} pt; "
                          f"horizontal gutter {after['minimumHorizontalClearancePt']:.3f} pt")
                selected.append(f"| {identifier} | {engine} | {paper} | {after['widthPt']:.3f} × {after['heightPt']:.3f} | "
                    f"{after['minTextPt']:.3f} | {'yes' if after['fits'] else 'no'} | {detail} |")
    text = '''# RC38 measured results and remaining limits

RC38 improves recognized sequence self-message spacing under theme changes and
adds a bounded vertical-spacing fallback for exactly three plain ER tables whose
attributes all have nonblank descriptive comments and complete identifiers.
The measurements below come from the completed RC38 acceptance records and the
saved drawings selected for the report. Paper fit, measured contacts, type size
and horizontal/vertical cell clearance are separate results.

## Selected saved drawings

| Specimen | Engine | Paper | Final size (pt) | Measured minimum type (pt) | Fits | Measured change |
|---|---|---|---:|---:|---|---|
''' + '\n'.join(selected) + '''

Measured ER type is the minimum saved cell type, while the report also retains
the native renderer's reported minimum. The values can differ slightly after
physical scaling. Neither identifier splitting nor smaller type is counted as
the vertical-spacing repair.

## Retained sequence keyword-tab clearance

The A4 visual review separately observed the descender of the keyword `loop`
at the lower tab rule in the two selected sequence specimens from both engines.
The table below binds that retained limitation to the exact before/after
manuscripts, requests and saved SVG measurements. `fragmentTabInsetPt` measures
the minimum fragment-tab inset; negative values report text bounds extending
beyond a tab edge. Message-ink and condition-caption contact counts do not
measure keyword-to-tab-border clearance, so their zero values do not resolve
this separate limitation.

| Exact selected condition | Engine | Tab inset RC37 (pt) | Tab inset RC38 (pt) | Retained | Message contacts RC37 → RC38 | Condition-caption contacts RC37 → RC38 |
|---|---|---:|---:|---|---:|---:|
''' + '\n'.join(f"| {row['case']} | {row['engine']} | {row['beforeFragmentTabInsetPt']:.9f} | "
        f"{row['afterFragmentTabInsetPt']:.9f} | {'yes' if row['retained'] else 'no'} | "
        f"{row['beforeMessageInkContacts']} → {row['afterMessageInkContacts']} | "
        f"{row['beforeConditionCaptionContacts']} → {row['afterConditionCaptionContacts']} |" for row in tab_insets) + '''

Full precision, source/SVG hashes and complete requests are retained in
`verification.json` under `retainedSelectedSequenceTabInsets`. This release does
not claim to repair the existing keyword-tab contact.

## Automatic sequence controls with remaining contacts or overflow

| Exact condition | Engine | Message contacts RC37 → RC38 | Caption contacts | Final size (pt) | Fits |
|---|---|---:|---:|---:|---|
'''
    text += '\n'.join(f"| {row['case']} | {row['engine']} | {row['beforeMessageContacts']} → {row['messageContacts']} | "
        f"{row['captionContacts']} | {row['widthPt']:.3f} × {row['heightPt']:.3f} | {'yes' if row['fits'] else 'no'} |"
        for row in limits['sequence']) or '\nNo remaining condition in this focused automatic matrix.\n'
    text += '''

A successful fit result does not make a drawing free of contacts. Fixed layout
and explicit padding remain authored controls; they are not counted as automatic
repairs. Unsupported geometry, source membership changes, new contacts, or
unproved frame containment cause the optional candidate to restore the previous
drawing. No claim is made that every theme, scale or manuscript is repaired.

## ER horizontal clearance and paper limits

| Exact condition | Engine | Requested scale | Font floor (pt) | Vertical gutter (pt) | Horizontal gutter (pt) | Final size (pt) | Fits |
|---|---|---:|---:|---:|---:|---:|---|
'''
    text += '\n'.join(f"| {row['case']} | {row['engine']} | {row['request'].get('plannedScale', 1)} | "
        f"{row['request'].get('minFontSizePt', 8)} | {number(row['minimumVerticalClearancePt'])} | "
        f"{number(row['minimumHorizontalClearancePt'])} | {row['widthPt']:.3f} × {row['heightPt']:.3f} | "
        f"{'yes' if row['fits'] else 'no'} |" for row in limits['er'])
    text += '''

A negative gutter denotes measured overlap. The fallback applies to the verified
three-table layout with a descriptive comment on every attribute. It preserves horizontal
positions, column widths and whole rows; improved vertical clearance does not
certify or repair horizontal clearance. An authored LR arrangement may still
exceed the paper width. A larger explicit type floor can preserve overflow.
An incomplete measurement is retained as a diagnostic control, not reported as
a successful clearance measurement.

## Complete retained catalogue

'''
    text += '\n'.join(f"- {engine}: {row['manuscripts']} manuscripts; {row['conditions']} A4/A5 conditions; "
        f"{row['regressions']} regressions; {row['newCleanPasses']} new clean passes; "
        f"{row['retainedDiagnosticConditions']} retained diagnostic conditions." for engine, row in catalogues.items())
    text += '\n\n| Engine | Catalogue case | Paper | Fits | Final measured size (pt) | Diagnostic codes |\n|---|---|---|---|---:|---|\n'
    text += '\n'.join(f"| {engine} | {row['id']} | {row['paper']} | {row['fits']} | "
        f"{number(row['widthPt'])} × {number(row['heightPt'])} | "
        + ', '.join(item.get('code', 'unknown') for item in row['diagnostics']) + ' |'
        for engine, rows in diagnostics.items() for row in rows)
    text += f'''

Unsupported auto-orientation results and measured overflow are kept distinct in
the verification JSON. All earlier repair stages retain their original pinned
baselines; passing an older control is not a new RC38 improvement.

## Verification scope and continuation

The current-source gate records {source['python']['testsRun']} successful Python tests
and {source['historicalPythonMethodsExcluded']} explicitly excluded historical methods.
{source['unavailableOriginalHistoricalInputs']} original immutable inputs remain unavailable;
the historical suite and original full history are not represented as recovered.
Linux Chromium/WebKit and twelve digital PDF pages were checked. Native macOS
WKWebView and a physical printer were not checked. Continue with the pinned
browser/font setup and a fresh acceptance directory for any further layout change.
'''
    return text


def verify_source_checks(root, evidence, receipt, source, package):
    core, module = digest(root / 'dist/zugumi.js'), digest(root / 'dist/index.js')
    acceptance_hash = digest(evidence / receipt['_directory'] / 'acceptance.json')
    require(source.get('kind') == 'rc38-source-checks' and source.get('sourceCommit') == receipt['sourceCommit']
            and source.get('acceptanceReceiptSHA256') == acceptance_hash,
            'Source checks do not identify this complete acceptance and source commit')
    tree = git_tree(root, receipt['sourceCommit'])
    require(source.get('sourceTree') == tree, 'Source checks identify a different accepted Git tree')
    require(source.get('moduleSHA256') == module == package.get('moduleSHA256')
            and all(source.get(key) is True for key in ('typecheckPassed', 'buildPassed', 'bundleAuditPassed',
                'distributionBytesReproduced', 'distributionModesReproduced', 'trackedSourceModesVerified')),
            'The clean source checks or SDK module are incomplete')
    require(source.get('lint', {}).get('passed') is True and source['lint'].get('errors') == 0,
            'Source lint did not pass')
    python = source.get('python', {})
    require(python.get('passed') is True and type(python.get('testsRun')) is int and python['testsRun'] > 0
            and python.get('successfulTests') == python.get('selectedTests') == python['testsRun']
            and python.get('sourceAndDistributionUnchanged') is True
            and all(python.get(key) == [] for key in ('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses'))
            and type(source.get('bunTests')) is int and source['bunTests'] > 0
            and type(source.get('bunAssertions')) is int and source['bunAssertions'] > 0,
            'The source-test counts are not completed successes')
    require(type(source.get('historicalPythonMethodsExcluded')) is int
            and source['historicalPythonMethodsExcluded'] >= 0
            and python.get('discoveredTests') == python['testsRun'] + source['historicalPythonMethodsExcluded']
            and type(source.get('unavailableOriginalHistoricalInputs')) is int
            and source['unavailableOriginalHistoricalInputs'] >= 0
            and source.get('historicalPythonSuitePassed') is False
            and source.get('originalRecoveredHistoryIncluded') is False,
            'The historical exclusion scope is incomplete')
    distribution = inventory(root / 'dist')
    require(len(distribution) == source.get('distributionFiles')
            and sum(name.endswith('.d.ts') for name in distribution) == source.get('typeDeclarations'),
            'Distribution counts differ from the clean source checks')
    records = source.get('records', {})
    require(isinstance(records, dict) and records, 'Source supporting records are missing')
    for name, checksum in records.items():
        require(digest(ordinary(evidence / safe_name(name))) == checksum, 'A source supporting record changed')
    require(package.get('publishedToRegistry') is False and package.get('coreSHA256') == core
            and package.get('isolatedNodeImport', {}).get('version') == VERSION
            and {'renderDiagram', 'renderStandardDiagram'} <= set(package['isolatedNodeImport'].get('exports', []))
            and sorted(package.get('typescript', [])) == ['Bundler', 'NodeNext']
            and re.fullmatch('[a-f0-9]{64}', package.get('archiveSHA256', ''))
            and type(package.get('bytes')) is int and package['bytes'] > 0,
            'SDK checks or publication scope differ')
    for file_key, hash_key in (('originalReceipt', 'originalReceiptSHA256'), ('executionLog', 'executionLogSHA256')):
        require(digest(ordinary(evidence / safe_name(package[file_key]))) == package[hash_key]
                == records.get(package[file_key]), 'SDK supporting record changed')
    raw = read(evidence / package['originalReceipt'])
    require(raw == read(evidence / package['executionLog'])
            and all(package.get(key) == value for key, value in raw.items()), 'SDK raw result differs from its execution log')
    return tree


def public_source_identity(args, source, core, root):
    commit = args.public_source_commit
    if commit is not None:
        require(re.fullmatch('[a-f0-9]{40}', commit), 'Use an immutable public source commit')
    if args.source_equivalence is None:
        return dict(publicSourceCommit=commit, equivalentGitHubSourceCommit=None,
            publicSourceEquivalenceVerified=False,
            sourceIdentityNote='The accepted local source tree is verified. No public Git tree equivalence is claimed by this record.'), None
    path = ordinary(args.source_equivalence)
    record = read(path)
    commit = commit or record.get('publicSourceCommit')
    require(isinstance(commit, str) and re.fullmatch('[a-f0-9]{40}', commit)
            and record.get('passed') is True and record.get('version') == VERSION
            and record.get('coreSHA256') == core and record.get('publicSourceCommit') == commit
            and record.get('acceptedLocalSourceCommit') == source['sourceCommit']
            and record.get('acceptedSourceTreeSHA') == record.get('publicSourceTreeSHA') == source['sourceTree'],
            'Public source identity must prove the same accepted Git tree')
    require(git_tree(root, commit) == git_tree(root, source['sourceCommit']) == source['sourceTree'],
            'Public and accepted commit objects do not have the recorded identical Git tree')
    return dict(publicSourceCommit=commit, equivalentGitHubSourceCommit=commit,
        publicSourceEquivalenceVerified=True, sourceEquivalenceSHA256=digest(path),
        sourceIdentityNote='The public and accepted local commits identify the same Git tree, including file contents and modes. Their commit metadata may differ; this record does not claim an additional public-source build.'), path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'acceptance', 'review'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--public-source-commit', help='Immutable public commit; equivalence requires the receipt below')
    parser.add_argument('--source-equivalence', type=Path, help='Passed RC38 receipt binding accepted/public commit and identical source trees')
    parser.add_argument('--runtime', type=Path, help='Optionally recheck the actual accepted runtime archive bytes')
    parser.add_argument('--sdk', type=Path, help='Optionally recheck the actual checked SDK archive bytes')
    args = parser.parse_args()
    root, accepted, review = [ordinary(path, True) for path in (args.source, args.acceptance, args.review)]
    evidence = root / 'evidence/rc38'
    require(accepted.parent == evidence and review.parent == evidence and accepted != review,
            'Use the complete RC38 acceptance directory and a separate sibling report')
    names = ['acceptance-records.tar.xz', 'acceptance-records-manifest.json', 'remaining-layout-limits.md', 'verification.json']
    require(all(not (evidence / name).exists() and not (evidence / name).is_symlink() for name in names),
            'Existing release records must not be overwritten')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / 'scripts'))
    import reproduce_rc38 as release
    import make_rc38_report as report_module
    from verify_frozen_acceptance import verify_acceptance, expected_stages
    receipt = verify_acceptance(accepted, root=root, release=release)
    stages = expected_stages(root, accepted, release=release)
    require(release.VERSION == VERSION and len(stages) == len(receipt['steps']) == 60,
            'The complete sixty-stage RC38 plan is required')
    acceptance_hash, core = digest(accepted / 'acceptance.json'), digest(root / 'dist/zugumi.js')
    paths = [evidence / 'source-checks.json', evidence / 'package-check.json', review / 'report.json',
             review / 'proofs.json', evidence / 'proof-visual-review.json']
    source, package, report, proofs, visual = [read(ordinary(path)) for path in paths]
    require(all(row.get('version') == VERSION and row.get('coreSHA256') == core
                for row in (source, package, report, proofs, visual))
            and all(row.get('passed') is True for row in (source, package, proofs, visual)),
            'A final prerequisite is incomplete or identifies another build')
    tree = verify_source_checks(root, evidence, {**receipt, '_directory': accepted.name}, source, package)
    require(report.get('kind') == 'rc38-review' and proofs.get('kind') == 'rc38-physical-proof'
            and report.get('acceptedStageCount') == len(stages) and report.get('acceptanceSHA256') == acceptance_hash
            and visual.get('kind') == 'rc38-proof-visual-review' and visual.get('acceptanceSHA256') == acceptance_hash
            and visual.get('reportSHA256') == digest(review / 'report.json')
            and visual.get('proofsSHA256') == digest(review / 'proofs.json')
            and visual.get('openedEachPageIndividually') is True
            and visual.get('actualFinalPDFRasterBindingChecked') is True
            and report.get('generatorSHA256') == receipt['inputSHA256']['scripts/make_rc38_report.py']
            and report.get('generatorDependencies') == {name: receipt['inputSHA256'][name]
                for name in ('scripts/release_proofs.py', 'scripts/make_rc36_report.py')},
            'The report or actual page-by-page visual review is incomplete or stale')
    require(all(row.get(key) is False for row in (source, report, proofs, visual)
                for key in ('physicalPrinterChecked', 'macOSWKWebViewChecked')),
            'Digital evidence cannot establish native macOS or physical printing')
    require(report['filesSHA256'] == {name: checksum for name, checksum in inventory(review).items() if name != 'report.json'},
            'Final review inventory changed')
    with tempfile.TemporaryDirectory(prefix='.rc38-report-rebind-', dir=evidence.parent) as temporary:
        selected = report_module.select_drawings(accepted, Path(temporary))
        require(selected == report['selected'] and all(report['filesSHA256'].get(name) == checksum
            for name, checksum in inventory(Path(temporary)).items()), 'The report differs from accepted source or saved SVGs')
    pages = verify_proof_pages(review, report, proofs, visual)
    import fitz
    for paper in PAPERS:
        book = proofs['books'][paper]
        require(len(book['pages']) == 6 and all(book.get('fonts', {}).get(key) is True
                for key in ('embedded', 'subset', 'unicodeMaps')), 'Proof page/font verification is incomplete')
        with fitz.open(review / book['file']) as document:
            width, height = {'A4': (210, 297), 'A5': (148, 210)}[paper]
            require(len(document) == 6 and all(abs(page.rect.width - width * 72 / 25.4) < .01
                    and abs(page.rect.height - height * 72 / 25.4) < .01 for page in document),
                    'Actual PDF page count or dimensions differ')
            for number, page in enumerate(document, 1):
                raster = page.get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).tobytes('png')
                require(sha256(raster).hexdigest() == report['filesSHA256'][f'proof-{paper}-{number}.png'],
                        'Final PDF raster bytes differ from the reviewed PNG')
    paths.extend(verify_individual_visual_receipts(evidence, proofs, visual))
    public, equivalent = public_source_identity(args, source, core, root)
    if equivalent is not None:
        paths.append(equivalent)
        if not equivalent.is_relative_to(evidence):
            names.append('public-source-equivalence.json')
            require(not (evidence / names[-1]).exists() and not (evidence / names[-1]).is_symlink(),
                    'An existing public source identity must not be replaced')
    for path, checksum in ((args.runtime, receipt['runtimeArchiveSHA256']), (args.sdk, package['archiveSHA256'])):
        if path is not None:
            require(digest(ordinary(path)) == checksum, 'An optional runtime/SDK archive differs')
            paths.append(path)
    if args.sdk is not None:
        require(args.sdk.stat().st_size == package['bytes'], 'SDK archive byte count differs')
    watched = {ordinary(path): digest(path) for path in paths}
    watched[ordinary(Path(__file__))] = digest(__file__)
    watched.update({ordinary(evidence / safe_name(name)): checksum for name, checksum in source['records'].items()})
    features, records = feature_records(accepted, receipt, core)
    measurements = selected_measurements(report, records)
    catalogues, diagnostics = catalogue_records(accepted, report, core)
    limits = remaining_controls(records)
    tab_insets = selected_tab_insets(report, records)
    baselines = ['rc' + release.BASELINE_VERSION.rsplit('.', 1)[-1], *release.HISTORICAL_CORES]
    require(len(baselines) == len(set(baselines)) == 9, 'All nine pinned baseline releases are required')
    with tempfile.TemporaryDirectory(prefix='.rc38-release-records-', dir=evidence.parent) as temporary:
        staging = Path(temporary)
        archive = staging / names[0]
        manifest = complete_stage_archive(root, accepted, archive, receipt, core)
        save(staging / names[1], manifest)
        (staging / names[2]).write_text(limits_document(measurements, catalogues, diagnostics, limits, source, tab_insets))
        if equivalent is not None and not equivalent.is_relative_to(evidence):
            (staging / 'public-source-equivalence.json').write_bytes(equivalent.read_bytes())
        contacts = {identifier: {engine: {paper: phases['after']['messageInkContacts']
            for paper, phases in papers.items()} for engine, papers in row['browsers'].items()}
            for identifier, row in measurements.items() if 'messageInkContacts' in row['browsers']['chromium']['A4']['after']}
        result = dict(kind='rc38-final-verification', version=VERSION, passed=True, coreSHA256=core,
            moduleSHA256=digest(root / 'dist/index.js'), acceptedLocalSourceCommit=receipt['sourceCommit'],
            sourceTreeSHA=tree, **public, acceptanceSHA256=acceptance_hash,
            acceptedStages=len(stages), requiredStages=[stage.name for stage in stages],
            baselineReleases=baselines, baselineCount=len(baselines), frozenInputCount=len(receipt['inputSHA256']),
            savedArtifactCount=sum(len(step['filesSHA256']) for step in receipt['steps']),
            catalogue=report['summary'], catalogueManuscripts={engine: row['manuscripts'] for engine, row in catalogues.items()},
            retainedCatalogueDiagnostics=diagnostics, featureChecks=features, selectedMeasurements=measurements,
            remainingAutomaticControls=limits, bunTests=source['bunTests'], bunAssertions=source['bunAssertions'],
            retainedSelectedSequenceTabInsets=tab_insets,
            pythonSelfContainedTests=source['python']['testsRun'], pythonHistoricalMethodsExcluded=source['historicalPythonMethodsExcluded'],
            unavailableOriginalHistoricalInputs=source['unavailableOriginalHistoricalInputs'], completeHistoricalSuitePassed=False,
            distributionFiles=source['distributionFiles'], typeDeclarations=source['typeDeclarations'],
            proofPages=len(pages), visualPagesReviewed=len(visual['pages']), actualDrawingsPrinted=sum(page['drawingPrinted'] for page in pages),
            actualFinalPDFRastersReproduced=True,
            retainedOverflowDiagnosticPages=sum(not page['drawingPrinted'] for page in pages),
            retainedSelfMessageContactPages=sum(count > 0 for item in contacts.values() for papers in item.values() for count in papers.values()),
            retainedSelfMessageContacts=contacts, runtimeArchiveSHA256=receipt['runtimeArchiveSHA256'],
            sdkArchiveSHA256=package['archiveSHA256'], runtimeBytesRechecked=args.runtime is not None,
            sdkBytesRechecked=args.sdk is not None, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
            originalFullHistoryRecovered=False, historicalCandidateRetentionCounted=False, producerSHA256=digest(__file__))
        artifacts = {accepted.name + '/acceptance.json': accepted / 'acceptance.json',
            **{name: staging / name for name in names if name != 'verification.json'},
            **{path.relative_to(evidence).as_posix(): path for path in paths if path.is_relative_to(evidence)}}
        artifacts.update({review.name + '/proof-' + paper + '.pdf': review / ('proof-' + paper + '.pdf') for paper in PAPERS})
        result['artifacts'] = {name: dict(sha256=digest(path), bytes=path.stat().st_size) for name, path in artifacts.items()}
        save(staging / 'verification.json', result)
        verify_acceptance(accepted, root=root, release=release)
        require(digest(accepted / 'acceptance.json') == acceptance_hash
                and all(digest(path) == checksum for path, checksum in watched.items()),
                'A final release input changed during preparation')
        installed = []
        try:
            for name in names:
                # Hard-link creation is exclusive: a concurrent file is never replaced.
                os.link(staging / name, evidence / name)
                installed.append(name)
        except Exception:
            for name in reversed(installed):
                target = evidence / name
                if target.exists() and os.path.samefile(target, staging / name):
                    target.unlink()
            raise
    print(json.dumps({key: result[key] for key in ('passed', 'coreSHA256', 'acceptedStages', 'savedArtifactCount',
        'proofPages', 'actualDrawingsPrinted', 'bunTests', 'pythonSelfContainedTests', 'publicSourceEquivalenceVerified')}, indent=2))


if __name__ == '__main__':
    main()
