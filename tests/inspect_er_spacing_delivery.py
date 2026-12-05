"""Repaint final RC23 ER figures as independent, font-embedded SVG images."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from inspect_er_delivery_visibility import LOAD_FONTS, record_image_pixels
from inspect_er_paper_fit import TABLES, semantic_tables
from inspect_er_spacing import SPACING, MIN_CLEARANCE_PT
from inspect_er_visibility import PROBE, PROBE_PATH, record_pixels, parallel_association, check_parallel_association, sha_file
from verify_er_spacing import spacing_metrics, spacing_failures, relation_bindings
from verify_rc21 import er_cell_issues


TARGETS = tuple((name, paper) for name in (
    'er-visible-parallel-lr',
    'er-spacing-attributes-rl',
    'er-spacing-comments-lr',
) for paper in ('A4', 'A5'))
HELPERS = (
    'tests/inspect_er_delivery_visibility.py',
    'tests/inspect_er_visibility.py',
    'tests/inspect_er_spacing.py',
    'tests/inspect_er_paper_fit.py',
    'scripts/verify_er_spacing.py',
    'scripts/verify_rc21.py',
    'scripts/make_development_reader.py',
    'scripts/make_compact_labels_reader.py',
)


def inspect(args):
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    reader = ROOT / 'evidence/rc23/index.html'
    case_report = ROOT / 'evidence/rc23/cases/current-chromium.json'
    report = json.loads(case_report.read_text())
    core = sha_file(ROOT / 'dist/zugumi.js')
    assert report['coreSHA256'] == core and report['version'] == '0.1.0-rc.23'
    assert report['mode'] == 'proof' and not report['pageErrors'] and not report['externalRequests']
    records = {row['id']: row for row in report['cases']}
    reader_records = json.loads(re.search(r'<script id="records" type="application/json">(.*?)</script>', reader.read_text(), re.S)[1])
    manuscript_files = {path.stem: path for folder in ('er-visibility-cases', 'er-spacing-cases')
                        for path in (ROOT / 'fixtures' / folder).glob('*.mmd')}
    rows, errors, failures = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        # This file host has no SDK or reader CSS. Embedded fonts must work
        # both in the inline observation and the separate image documents.
        with tempfile.NamedTemporaryFile(prefix='zugumi-er-spacing-', suffix='.html', dir=reader.parent) as temporary:
            host = Path(temporary.name)
            host.write_text('<!doctype html><meta charset="utf-8"><body></body>')
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(host.as_uri())
            for id_, paper in TARGETS:
                key = id_ + '-' + paper
                original = records[id_]
                raw_record = original['papers'][paper]
                assert raw_record['ok']
                raw_path = reader.parent / 'cases/current-svg' / raw_record['svgFile']
                assert sha_file(raw_path) == raw_record['svgSHA256']
                image_path = reader.parent / reader_records[id_]['papers'][paper]['image']
                source = image_path.read_text()
                assert source == portable(raw_path.read_text()), 'portable SVG differs from current SDK output'
                manuscript_path = manuscript_files[id_]
                assert sha_file(manuscript_path) == original['sourceSHA256']
                embedded = [b64decode(data) for data in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', source)]
                assert embedded, 'missing embedded Japanese font'
                fonts = page.evaluate(LOAD_FONTS, source)
                assert fonts and all(font['status'] == 'loaded' for font in fonts), fonts
                visibility = page.evaluate(PROBE, source)
                visibility['parallelAssociation'] = parallel_association(visibility)
                # Read physical distances before the pixel proof enlarges the
                # image to 1200 px. The evidence never consults layout flags.
                spacing = page.evaluate(SPACING)
                tables = page.evaluate(TABLES)
                reopened = context.new_page()
                reopened.goto(image_path.as_uri())
                reopened.evaluate('document.fonts.ready')
                saved = dict(spacing=reopened.evaluate(SPACING), **reopened.evaluate(TABLES))
                reopened.close()
                row = dict(
                    id=id_, paper=paper, sourceFile=manuscript_path.relative_to(ROOT).as_posix(),
                    sourceSHA256=original['sourceSHA256'], inputSVGPath=image_path.relative_to(ROOT).as_posix(),
                    inputSVGSHA256=sha_file(image_path), svgFile='../figures/' + image_path.name,
                    svgSHA256=sha_file(image_path), rawSVGPath=raw_path.relative_to(ROOT).as_posix(),
                    rawSVGSHA256=sha_file(raw_path), request=dict(paper=paper, paperFit='auto', nativeOrientation='preserve'),
                    ownRouteMustClear=False, visibility=visibility, spacing=spacing,
                    reopened=saved, loadedFonts=fonts,
                    embeddedFonts=[dict(bytes=len(data), sha256=sha256(data).hexdigest()) for data in embedded],
                    **tables,
                )
                visibility['retainedOwnRouteConflicts'] = []
                record_pixels(page, row, output, 'delivery-spacing-' + key + '-' + args.browser)
                record_image_pixels(page, row, source, image_path, output, 'delivery-spacing-' + key + '-' + args.browser)
                rows[key] = row
                try:
                    assert visibility['svgUnchanged'] and visibility['idsUnique'] and visibility['labelsMapped']
                    assert not visibility['unknown'] and len(visibility['routes']) == 2 and len(visibility['markers']) == 4
                    assert all(part['inkSamples'] > 0 and part['strokeSamples'] > 0 for marker in visibility['markers'] for part in marker['parts'])
                    assert not visibility['opaqueBackgroundBoxContacts']
                    assert visibility['opaqueOccludedInkSamples'] == visibility['markerInkTextContacts'] == 0
                    assert not visibility['captionConflicts']
                    check_parallel_association(visibility['parallelAssociation'])
                    assert not spacing_failures(spacing) and not spacing_failures(saved['spacing']), 'attribute too close to painted rule'
                    assert not er_cell_issues(row, key) and not er_cell_issues(saved, key + ' reopened'), 'attribute escaped its record'
                    assert semantic_tables(row) == semantic_tables(saved), 'saved attribute association or paint changed'
                    assert relation_bindings(spacing) == relation_bindings(saved['spacing']), 'saved endpoint association changed'
                    first, second = spacing_metrics(spacing), spacing_metrics(saved['spacing'])
                    assert len(first) == len(second)
                    for before, after in zip(first, second):
                        assert all(before[k] == after[k] for k in ('table', 'row', 'kind', 'text'))
                        assert max(abs(before[k] - after[k]) for k in ('leftPt', 'rightPt')) < .05, 'saved physical spacing changed'
                    assert all(part['differentPixels'] == 0 for part in row['pixelProof']['parts'])
                    assert row['imagePixelProof']['identity']['differentPixels'] == 0, 'identity serialization repaints differently'
                    assert all(part['differentPixels'] == 0 for part in row['imagePixelProof']['parts']), 'actual image document hides marker paint'
                except (AssertionError, ValueError) as error:
                    failures.append(dict(case=key, error=str(error)))
                assert sha_file(image_path) == row['svgSHA256'], 'distributed SVG was modified'
            page.close()
        assert not errors and not network, (errors, network)
    assert sha_file(ROOT / 'dist/zugumi.js') == core
    receipt = dict(
        kind='final-portable-er-spacing-repaint', release=report['version'], coreSHA256=core,
        environment=environment, strictEnvironment=True, generatorSHA256=sha_file(Path(__file__)),
        probeSHA256=sha_file(PROBE_PATH), probeFile=PROBE_PATH.relative_to(ROOT).as_posix(),
        spacingMeasurementSHA256=sha256(SPACING.encode()).hexdigest(),
        tableMeasurementSHA256=sha256(TABLES.encode()).hexdigest(),
        minimumHorizontalClearancePt=MIN_CLEARANCE_PT,
        helperSHA256={name:sha_file(ROOT/name) for name in HELPERS},
        readerPath=reader.relative_to(ROOT).as_posix(), readerSHA256=sha_file(reader),
        caseReportPath=case_report.relative_to(ROOT).as_posix(), caseReportSHA256=sha_file(case_report),
        cases=rows, pageErrors=errors, externalRequests=network, failures=failures, passed=not failures,
    )
    write_json(output, receipt)
    print(json.dumps(dict(browser=args.browser, cases=len(rows), failures=failures, output=str(output))))
    assert not failures, failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--output', type=Path, default=ROOT/'evidence/rc23/er/delivery-spacing-chromium.json')
    inspect(parser.parse_args())
