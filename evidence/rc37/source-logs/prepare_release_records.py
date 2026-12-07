"""Prepare release summaries only from completed, independently bound RC37 evidence."""

import argparse
from hashlib import sha256
import json
import lzma
from pathlib import Path
import shutil
import os
import stat
import tempfile
import sys
import tarfile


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



def verify_proof_pages(review, report, proofs, visual):
    """Bind each human review to one exact specimen, saved PDF and raster."""
    books = proofs.get('books', {})
    require(set(books) == {'A4', 'A5'} and books == report.get('proofs')
            and proofs.get('drawingBrowsers') == ['chromium', 'webkit']
            and proofs.get('printBrowser') == 'chromium'
            and proofs.get('externalRequests') == [] and proofs.get('pageErrors') == [],
            'Proof books do not match the final report')
    selected = report.get('selected', [])
    require(len(selected) == 5 and len({item['id'] for item in selected}) == 5,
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
                pdfSHA256=book['sha256'], specimen=item['id'], drawingBrowser=engine)
            pages.append(page)
    reviewed = visual.get('pages', [])
    require(len(reviewed) == len(expected) == 20
            and {(page.get('paper'), page.get('page')) for page in reviewed} == set(expected),
            'Visual review must cover every final page exactly once')
    for page in reviewed:
        require(page.get('passed') is True and isinstance(page.get('observations'), list)
                and bool(page['observations'])
                and all(isinstance(note, str) and note.strip() for note in page['observations'])
                and all(page.get(key) == value for key, value in expected[(page['paper'], page['page'])].items()),
                'Visual review does not match its final specimen, PDF and raster')
    return pages


FEATURES = ('sequence-self-label-clearance', 'er-single-table-width', 'svg-language-context')
ENGINES = ('chromium', 'webkit')
VERSION = '0.1.0-rc.37'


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


def new_backup_directory(path, source):
    candidate = Path(path).absolute()
    require(candidate.name not in ('', '.', '..'), 'Invalid backup directory name')
    backup = ordinary(candidate.parent, True) / candidate.name
    source = ordinary(source, True)
    require(not backup.exists() and not backup.is_symlink(), 'Use a new backup directory')
    require(not backup.is_relative_to(source) and not source.is_relative_to(backup),
            'Backup must be outside the immutable source and all accepted evidence')
    return backup


def feature_records(accepted, receipt, core):
    """Read only feature records already covered by their successful frozen stage."""
    stages = {row['name']: row for row in receipt['steps']}
    result, records = {}, {}
    for family in FEATURES:
        result[family], records[family] = {}, {}
        for engine in ENGINES:
            stage = stages.get(family + '-' + engine)
            relative = family + '/' + engine + '/' + family + '-' + engine + '.json'
            path = ordinary(accepted / relative)
            require(stage is not None and stage.get('status') == 'passed' and stage.get('exitCode') == 0
                    and stage.get('filesSHA256', {}).get(relative) == digest(path),
                    'Feature record is not bound to its completed acceptance stage')
            record = read(path)
            observed_engines = []
            for name in ('environment', 'browser'):
                value = record.get(name)
                if value is None:
                    continue
                observed_engines.append(value if name == 'browser' and isinstance(value, str)
                                        else value.get('engine') if isinstance(value, dict) else None)
            require(record.get('passed') is True and record.get('coreSHA256') == core
                    and record.get('version') == VERSION and observed_engines
                    and all(value == engine for value in observed_engines),
                    'Feature record describes another release or browser')
            for key in ('failures', 'pageErrors', 'externalRequests', 'network'):
                require(not record.get(key), 'Feature record contains a recorded failure')
            cases = record.get('cases', {})
            require(isinstance(cases, dict) and cases, 'Feature record has no completed cases')
            controls = record.get('directControls', record.get('controls', {}))
            require(isinstance(controls, dict) and all(row.get('passed') is True for row in controls.values()),
                    'Feature direct control did not pass')
            result[family][engine] = dict(file=relative, sha256=digest(path), conditions=len(cases),
                directControls=len(controls), includedInAcceptance=True)
            records[family][engine] = record
    return result, records


def selected_measurements(report, records):
    """Bind every displayed metric to its accepted, saved before/after SVG pair."""
    result = {}
    for item in report['selected']:
        family = item['family']
        require(family in records, 'Report specimen has no accepted feature family')
        result[item['id']] = dict(sourceFile=item['sourcePath'], sourceSHA256=item['sourceSHA256'], browsers={})
        for engine in ENGINES:
            result[item['id']]['browsers'][engine] = {}
            for paper in ('A4', 'A5'):
                pair = records[family][engine]['cases'][item['case'] + '-' + paper + '-auto']
                require(pair['sourceFile'] == item['sourcePath'] and pair['sourceSHA256'] == item['sourceSHA256'],
                        'Selected metrics identify another source manuscript')
                phases = {}
                for phase in ('before', 'after'):
                    raw, shown = pair[phase], item['browsers'][engine][paper][phase]
                    require(raw['svgSHA256'] == shown['rawSvgSHA256'] and raw.get('sourcePreserved') is True,
                            'Selected metrics identify another saved SVG')
                    row = dict(fits=shown['fits'], widthPt=shown['widthPt'], heightPt=shown['heightPt'],
                               minTextPt=shown['minPt'], diagnostics=shown['diagnostics'],
                               rawSvgSHA256=raw['svgSHA256'], displayedSvgSHA256=shown['svgSHA256'])
                    if family == 'sequence-self-label-clearance':
                        require(isinstance(raw['messageInkContacts'], list)
                                and raw['captionContactCount'] == len(raw['allCaptionContacts']),
                                'Saved sequence contact measurement is incomplete')
                        row.update(messageInkContacts=len(raw['messageInkContacts']),
                                   conditionCaptionContacts=raw['captionContactCount'],
                                   wordSplits=raw['savedAudit']['wordSplits'])
                    else:
                        require(raw['reopenedPadding']['complete'] is True
                                and raw['commentRows'] == raw['reopenedRows'], 'Saved ER measurement is incomplete')
                        row.update(commentRows=raw['commentRowCount'],
                            minimumCellClearancePt=min(raw['reopenedPadding']['minimumClearancePt'].values()))
                    phases[phase] = row
                result[item['id']]['browsers'][engine][paper] = phases
    return result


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


def limits_document(features, measurements, catalogues, diagnostics, extra=''):
    rows = []
    for identifier, item in measurements.items():
        for engine, papers in item['browsers'].items():
            for paper, phases in papers.items():
                before, after = phases['before'], phases['after']
                detail = (f"message contacts {before['messageInkContacts']} → {after['messageInkContacts']}; "
                          f"caption contacts {after['conditionCaptionContacts']}; word splits {after['wordSplits']}"
                          if 'messageInkContacts' in after else
                          f"comment rows {before['commentRows']} → {after['commentRows']}; "
                          f"cell clearance {after['minimumCellClearancePt']:.3f} pt")
                rows.append(f"| {identifier} | {engine} | {paper} | {after['widthPt']:.3f} × {after['heightPt']:.3f} | "
                            f"{after['minTextPt']:.3f} | {'yes' if after['fits'] else 'no'} | {detail} |")
    counts = '\n'.join(f"- {engine}: {row['manuscripts']} manuscripts, {row['conditions']} A4/A5 conditions, "
        f"{row['retainedDiagnosticConditions']} conditions retain diagnostics; {row['regressions']} measured regressions."
        for engine, row in catalogues.items())
    unbroken = [f"| {engine} | {row['id']} | {row['paper']} | {row['widthPt']:.3f} × {row['heightPt']:.3f} | "
                f"{row['minTextPt']:.3f} |" for engine, rows in diagnostics.items() for row in rows
                if 'unbroken' in row['id'] and row['fits'] is False]
    body = '''# RC37 measured results, retained limits and continuation scope

RC37 improves complete self-message labels and isolated ER comment layout only
when the final saved SVG satisfies the preserved source, geometry and readability
contract. The table below comes from the exact accepted pairs used by the report.
Fit is a physical paper result; it does not imply universal collision-free layout.

## Selected saved drawings

| Specimen | Drawing engine | Paper | Final size (pt) | Minimum type (pt) | Fits | Measured detail |
|---|---|---|---:|---:|---|---|
''' + '\n'.join(rows) + '''

The self-message candidate keeps each source word and authored line intact. It
requires recognized participant, activation, frame and marker geometry and rejects
new contacts. Fixed layout and explicit padding retain their preceding contract.
The ER width candidate applies to one plain, unconnected table. It must reduce
comment rows and height without reducing type, violating cell clearance, changing
keys/records, or changing authored direction. Connected tables and authored comment
line breaks remain outside this additional candidate's scope.

Language metadata now accompanies a saved SVG when the measured document supplies
a language context. This preserves that context when reopened with the same fonts;
it does not bundle system fonts or establish rendering equivalence on an untested
platform. The A4/A5 language comparison and its direct DOM controls are formal
acceptance stages, separate from the five selected proof specimens.

## Complete retained catalogue

''' + counts + '\n'
    if unbroken:
        body += '''
The following unbroken-identifier catalogue cases still exceed their paper body.
RC37 does not shorten identifiers or silently change their authored direction.

| Drawing engine | Catalogue case | Paper | Final size (pt) | Minimum type (pt) |
|---|---|---|---:|---:|
''' + '\n'.join(unbroken) + '\n'
    body += '''
The final `development-*.json` and `catalogue-comparison-*.json` records identify
every retained diagnostic. Earlier RC36 supplemental candidate-retention and host
studies remain historical evidence; they are not new RC37 executions.

Native macOS WKWebView and physical-printer acceptance have not been performed.
The original unavailable history inputs and the 47 explicitly excluded historical
Python methods remain outside the current-source gate. Continue with the pinned
browser/font setup and a new output directory for any further layout change.
'''
    if extra.strip():
        body += '\n## Additional reviewed release notes\n\n' + extra.strip() + '\n'
    return body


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
    return dict(kind='rc37-complete-stage-records', version=VERSION, passed=True, coreSHA256=core,
        acceptanceSHA256=digest(accepted / 'acceptance.json'), stageCount=len(receipt['steps']),
        archive=target.name, archiveSHA256=digest(target), archiveBytes=target.stat().st_size, files=files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'acceptance', 'review', 'runtime', 'sdk'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--limits', type=Path, help='Optional reviewed notes appended after measured retained limits')
    parser.add_argument('--backup', type=Path, help='New directory preserving any earlier RC37 summary outputs')
    args = parser.parse_args()
    root, accepted, review = [ordinary(p, True) for p in (args.source, args.acceptance, args.review)]
    evidence = accepted.parent
    require(evidence == root / 'evidence/rc37' and review.parent == evidence, 'Use the final RC37 evidence and sibling reader')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / 'scripts'))
    import reproduce_rc37 as release
    import make_rc37_report as report_module
    from verify_frozen_acceptance import verify_acceptance, expected_stages
    receipt = verify_acceptance(accepted, root, release=release)
    stages = expected_stages(root, accepted, release=release)
    core, acceptance_hash = digest(root / 'dist/zugumi.js'), digest(accepted / 'acceptance.json')
    source, package, public, report, proofs, visual = [read(ordinary(path)) for path in (
        evidence / 'source-checks.json', evidence / 'package-check.json', evidence / 'public-source-reproduction.json',
        review / 'report.json', review / 'proofs.json', evidence / 'proof-visual-review.json')]
    require(release.VERSION == VERSION and len(receipt['steps']) == len(stages)
            and all(row.get('coreSHA256') == core for row in (receipt, source, package, public, report, proofs, visual)),
            'Current release identities or complete plan differ')
    require(all(row.get('passed') is True for row in (receipt, source, package, public, proofs, visual)),
            'A prerequisite has not passed')
    require(source['sourceCommit'] == public['acceptedLocalSourceCommit'] == receipt['sourceCommit']
            and source['sourceTree'] == public['acceptedSourceTreeSHA'] == public['publicSourceTreeSHA'],
            'Source verification does not map to the accepted source tree')
    require(report.get('kind') == 'rc37-review' and report.get('version') == VERSION
            and report['acceptedStageCount'] == len(stages) and report['acceptanceSHA256'] == acceptance_hash
            and visual['acceptanceSHA256'] == acceptance_hash and visual['reportSHA256'] == digest(review / 'report.json')
            and report['generatorSHA256'] == receipt['inputSHA256']['scripts/make_rc37_report.py']
            and report['generatorDependencies'] == {name: receipt['inputSHA256'][name]
                for name in ('scripts/release_proofs.py', 'scripts/make_rc36_report.py')}, 'Report or visual review is stale')
    require(digest(ordinary(args.runtime)) == receipt['runtimeArchiveSHA256'], 'Runtime bytes differ')
    require(digest(ordinary(args.sdk)) == package['archiveSHA256'] and args.sdk.stat().st_size == package['bytes']
            and package['moduleSHA256'] == digest(root / 'dist/index.js') and package['publishedToRegistry'] is False,
            'SDK bytes or publication scope differ')
    require(report['filesSHA256'] == {name: value for name, value in inventory(review).items() if name != 'report.json'},
            'Final review inventory differs')
    with tempfile.TemporaryDirectory(prefix='.rc37-report-rebind-', dir=evidence.parent) as temporary:
        selected = report_module.select_drawings(accepted, Path(temporary))
        require(selected == report['selected'] and all(report['filesSHA256'].get(name) == value
            for name, value in inventory(Path(temporary)).items()), 'Report is not bound to accepted drawings and source')
    pages = verify_proof_pages(review, report, proofs, visual)
    require(public.get('fetchedExactCommitFromGitHub') is True and public.get('allDistributionFilesIdentical') is True
            and public.get('unitTests') == source['bunTests'] and public.get('unitAssertions') == source['bunAssertions']
            and public.get('distributionFiles') == source['distributionFiles']
            and public.get('declarationFiles') == source['typeDeclarations']
            and public.get('pythonSuccessfulTests') == source['python']['testsRun']
            and source.get('historicalPythonMethodsExcluded') == 47
            and source.get('unavailableOriginalHistoricalInputs') == 10
            and source.get('historicalPythonSuitePassed') is False, 'Source reproduction counts or historical scope differ')
    for name, checksum in source['records'].items():
        require(digest(ordinary(evidence / safe_name(name))) == checksum, 'Source supporting record differs')
    features, records = feature_records(accepted, receipt, core)
    measurements = selected_measurements(report, records)
    catalogues, diagnostics = catalogue_records(accepted, report, core)
    baseline_releases = ['rc' + release.BASELINE_VERSION.rsplit('.', 1)[-1], *release.HISTORICAL_CORES]
    require(len(baseline_releases) == len(set(baseline_releases)) == 8, 'All eight pinned baseline releases are required')
    extra = ordinary(args.limits).read_text() if args.limits else ''
    names = ('acceptance-records.tar.xz', 'acceptance-records-manifest.json', 'remaining-layout-limits.md', 'verification.json', 'README.md')
    existing = [evidence / name for name in names if (evidence / name).exists() or (evidence / name).is_symlink()]
    for path in existing:
        ordinary(path)
    require(not existing or args.backup is not None, 'Existing final summaries need an explicit new backup directory')
    backup = None
    if args.backup:
        backup = new_backup_directory(args.backup, root)
    watched = {path: digest(path) for path in (evidence / 'source-checks.json', evidence / 'package-check.json',
        evidence / 'public-source-reproduction.json', review / 'report.json', review / 'proofs.json',
        evidence / 'proof-visual-review.json', ordinary(args.runtime), ordinary(args.sdk))}
    with tempfile.TemporaryDirectory(prefix='.rc37-release-records-', dir=evidence.parent) as temporary:
        staging = Path(temporary)
        archive = staging / names[0]
        archive_manifest = complete_stage_archive(root, accepted, archive, receipt, core)
        save(staging / names[1], archive_manifest)
        (staging / names[2]).write_text(limits_document(features, measurements, catalogues, diagnostics, extra))
        self_contacts = {identifier: {engine: {paper: phases['after']['messageInkContacts']
            for paper, phases in papers.items()} for engine, papers in row['browsers'].items()}
            for identifier, row in measurements.items() if 'messageInkContacts' in row['browsers']['chromium']['A4']['after']}
        result = dict(kind='rc37-final-verification', version=VERSION, passed=True,
            coreSHA256=core, moduleSHA256=digest(root / 'dist/index.js'),
            acceptedLocalSourceCommit=receipt['sourceCommit'], equivalentGitHubSourceCommit=public['publicSourceCommit'],
            sourceTreeSHA=source['sourceTree'],
            sourceIdentityNote='The freshly fetched public source matches the accepted Git tree, blobs and modes. The independent clean build reproduces every distribution byte. Commit metadata may differ; the source tree does not.',
            acceptanceSHA256=acceptance_hash, acceptedStages=len(stages), requiredStages=[s.name for s in stages],
            baselineReleases=baseline_releases, baselineCount=len(baseline_releases),
            frozenInputCount=len(receipt['inputSHA256']), savedArtifactCount=sum(len(s['filesSHA256']) for s in receipt['steps']),
            catalogue={engine: report['summary'][engine] for engine in ENGINES}, catalogueManuscripts={e:r['manuscripts'] for e,r in catalogues.items()},
            featureChecks=features, selectedMeasurements=measurements,
            bunTests=source['bunTests'], bunAssertions=source['bunAssertions'],
            pythonSelfContainedTests=source['python']['testsRun'], pythonHistoricalMethodsExcluded=47,
            unavailableOriginalHistoricalInputs=10, completeHistoricalSuitePassed=False,
            distributionFiles=source['distributionFiles'], typeDeclarations=source['typeDeclarations'],
            proofPages=len(pages), visualPagesReviewed=len(visual['pages']), actualDrawingsPrinted=sum(p['drawingPrinted'] for p in pages),
            retainedOverflowDiagnosticPages=sum(not p['drawingPrinted'] for p in pages),
            retainedSelfMessageContactPages=sum(count > 0 for row in self_contacts.values() for papers in row.values() for count in papers.values()),
            retainedSelfMessageContacts=self_contacts, runtimeArchiveSHA256=digest(args.runtime), sdkArchiveSHA256=digest(args.sdk),
            physicalPrinterChecked=False, macOSWKWebViewChecked=False, originalFullHistoryRecovered=False,
            historicalCandidateRetentionCounted=False, producerSHA256=digest(Path(__file__)))
        artifacts = {accepted.relative_to(evidence).as_posix() + '/acceptance.json': accepted / 'acceptance.json',
            names[0]: archive, names[1]: staging / names[1], names[2]: staging / names[2],
            review.name + '/report.json': review / 'report.json', review.name + '/proofs.json': review / 'proofs.json',
            **{review.name + '/proof-' + paper + '.pdf': review / ('proof-' + paper + '.pdf') for paper in ('A4', 'A5')},
            **{name: evidence / name for name in ('proof-visual-review.json', 'source-checks.json', 'package-check.json', 'public-source-reproduction.json')}}
        for paper in ('A4', 'A5'):
            name = 'proof-visual-review-' + paper + '.json'
            if (evidence / name).exists(): artifacts[name] = ordinary(evidence / name)
        result['artifacts'] = {name: dict(sha256=digest(path), bytes=path.stat().st_size) for name, path in artifacts.items()}
        save(staging / 'verification.json', result)
        feature_lines = '\n'.join('- ' + family + ': ' + '; '.join(engine + ' ' + str(row['conditions']) + ' conditions and '
            + str(row['directControls']) + ' direct controls' for engine, row in engines.items()) + '.' for family, engines in features.items())
        catalogue_lines = '\n'.join('- ' + engine + ': ' + str(row['manuscripts']) + ' manuscripts / ' + str(row['conditions'])
            + ' A4–A5 conditions; zero regressions; ' + str(row['retainedDiagnosticConditions']) + ' conditions retain diagnostics.'
            for engine,row in catalogues.items())
        (staging / 'README.md').write_text(f'''# RC37 verified release evidence

RC37 keeps long self-message labels whole while clearing measured sequence ink,
uses available paper width to shorten isolated ER tables, and carries the measured
language context into saved SVGs. The maintained handoff now supplies exact prior
catalogues without changing public source selection and preserves real public Git
refs when packaging a linked worktree. The original design remains complete.

## Recorded result

- All **{len(stages)} formal acceptance stages** passed on pinned Chromium and Linux WebKit.
{catalogue_lines}
{feature_lines}
- **{source['bunTests']} Bun tests** and **{source['python']['testsRun']} current-source Python tests** passed.
  Lint, type checks, build, bundle audit and isolated SDK consumers passed.
- An independent clean snapshot reproduced all **{source['distributionFiles']} distribution files**,
  including **{source['typeDeclarations']} type declarations**. Fresh GitHub retrieval binds the same accepted tree and frozen inputs.
- All **{len(pages)} digital proof pages** were individually reviewed: {result['actualDrawingsPrinted']} printed drawings and
  {result['retainedOverflowDiagnosticPages']} explicit overflow pages. Measured remaining contacts and dimensions are recorded separately.

The [verification receipt](verification.json) binds these results. The
[complete-stage archive](acceptance-records.tar.xz) and its [manifest](acceptance-records-manifest.json)
contain every final receipt, log and non-artwork probe. Full SVG/PNG artwork is retained
in the continuation and verification downloads. The continuation supplies all {len(baseline_releases)}
exact prior distributions; its canonical catalogueInputs are checked against actual public Git blobs.

## Review and continue

- [Shared comparison reader and exact-size PDFs](https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc37/{review.name}/online.html)
- [Source checks and their scope](source-checks.json)
- [Fresh public-source identity and independent reproduction](public-source-reproduction.json)
- [Measured retained limits and next actions](remaining-layout-limits.md)
- [Development and reproduction guide](../../docs/development.md)

No package registry publication is claimed. The same 47 historical Python methods
remain explicitly excluded because ten original immutable inputs were unavailable.
The public-history bundle preserves actual public Git history, without reconstructing
the unavailable original history. Earlier RC36 supplemental checks are not counted
as RC37 executions. Native macOS WKWebView and physical-printer acceptance remain unperformed.
''')
        verify_acceptance(accepted, root, release=release)
        require(digest(accepted / 'acceptance.json') == acceptance_hash
                and all(digest(path) == value for path, value in watched.items()), 'Final release input changed during packaging')
        moved, installed = [], []
        if backup: backup.mkdir()
        try:
            for path in existing:
                shutil.move(str(path), backup / path.name)
                moved.append(path.name)
            for name in names:
                require(not (evidence / name).exists(), 'Final record target appeared during preparation')
                os.replace(staging / name, evidence / name)
                installed.append(name)
        except Exception:
            for name in reversed(installed): os.replace(evidence / name, staging / name)
            for name in reversed(moved): shutil.move(str(backup / name), evidence / name)
            raise
    print(json.dumps({key: result[key] for key in ('passed', 'coreSHA256', 'acceptedStages', 'savedArtifactCount',
        'proofPages', 'actualDrawingsPrinted', 'bunTests', 'pythonSelfContainedTests')}, indent=2))


if __name__ == '__main__':
    main()


