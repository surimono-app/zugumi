"""Repaint RC26 refinement figures and retain an actual RC24 failing control.

The RC24 producer and its nine-condition contract remain unchanged. This suite
adds the new recovery targets, using the same independent image controls and
pixel threshold. It measures the distributed SVGs, not a fresh SDK rendering.
"""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from inspect_native_label_readability import inspect as audit_saved
from inspect_sequence_delivery_characters import verify_mapping
from inspect_sequence_layout_delivery import (
    LOAD_FONTS, MEASURE, VARIANTS, check_case, repaint, sha_file,
)

RELEASE = '0.1.0-rc.26'
BASE_RELEASE = '0.1.0-rc.24'
BASE_CORE = 'ec92918701ca731203cb5f86b5308ca46ed3442aeb4cf9055f5b01704194b782'
RECOVERIES = (
    'seq-lane-japanese-control',
    'seq-height-par-branches',
    'seq-height-authored-blank',
    'seq-height-self-message',
    'seq-height-self-markers',
    'seq-height-authored-two-blanks',
    'seq-recovery-japanese-punctuation',
    'seq-recovery-japanese-mixed',
    'seq-recovery-par-short',
)
REGRESSIONS = (
    ('seq-clearance-critical-both-six', 'A4'),
    ('seq-clearance-critical-both-six', 'A5'),
    ('seq-clearance-critical-long-six', 'A5'),
    ('seq-identifier-authored-blank', 'A4'),
    ('seq-identifier-authored-blank', 'A5'),
    ('seq-identifier-nested-active', 'A4'),
    ('seq-identifier-nested-active', 'A5'),
    ('seq-identifier-unbroken-control', 'A5'),
)
TARGETS = REGRESSIONS + tuple((name, paper) for name in RECOVERIES for paper in ('A4', 'A5'))
BASELINE_CONTROL = ('seq-clearance-critical-long-six', 'A4')
HELPERS = (
    'scripts/browser_env.py', 'scripts/make_development_reader.py',
    'tests/inspect_sequence_layout_delivery.py',
    'tests/inspect_native_label_readability.py',
    'tests/browser_native_readability.ts',
    'tests/inspect_sequence_delivery_characters.py',
)


def contained(base, relative):
    path = (base / relative).resolve()
    assert path.is_relative_to(base.resolve()) and path.is_file(), relative
    return path


def inputs(evidence, expected_release, expected_core):
    reader = evidence / 'index.html'
    report_path = evidence / 'cases/current-chromium.json'
    report = json.loads(report_path.read_text())
    assert report['version'] == expected_release and report['coreSHA256'] == expected_core
    assert report['mode'] == 'proof' and report['theme'] == 'sumikei'
    assert not report['pageErrors'] and not report['externalRequests']
    originals = {row['id']: row for row in report['cases']}
    assert len(originals) == len(report['cases'])
    match = re.search(r'<script id="records" type="application/json">(.*?)</script>', reader.read_text(), re.S)
    assert match, 'reader must expose its exact displayed source records'
    displayed = json.loads(match[1])
    assert set(displayed) == set(originals)
    return dict(reader=reader, report_path=report_path, report=report,
                originals=originals, displayed=displayed, evidence=evidence)


def capture(page, context, name, paper, output, engine, *, clear):
    original = context['originals'][name]
    item = original['papers'][paper]
    assert item['ok'] and item['sourcePreserved']
    if clear:
        assert item['fits'] and not item['diagnostics'], (name, paper, item['diagnostics'])
    raw_path = contained(context['evidence'] / 'cases/current-svg', item['svgFile'])
    assert sha_file(raw_path) == item['svgSHA256']
    image_path = contained(context['evidence'], context['displayed'][name]['papers'][paper]['image'])
    source = image_path.read_text()
    if clear:
        assert source == portable(raw_path.read_text()), 'portable SVG differs from current-core output'
    manuscript = contained(ROOT, original['path'])
    assert sha_file(manuscript) == original['sourceSHA256']
    fonts = page.evaluate(LOAD_FONTS, source)
    visibility = page.evaluate(MEASURE)
    audit = audit_saved(page, manuscript.read_text(), source, 'sequenceDiagram')
    assert audit == item['profile']['readability'], 'portable audit differs from the saved SDK audit'
    embedded = [b64decode(data, validate=True) for data in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', source)]
    row = dict(id=name, paper=paper, requiresClear=clear,
               release=context['report']['version'], coreSHA256=context['report']['coreSHA256'],
               sourceFile=manuscript.relative_to(ROOT).as_posix(), sourceSHA256=sha_file(manuscript),
               inputSVGPath=image_path.relative_to(ROOT).as_posix(), inputSVGSHA256=sha_file(image_path),
               svgFile=image_path.relative_to(ROOT).as_posix(), svgSHA256=sha_file(image_path),
               rawSVGPath=raw_path.relative_to(ROOT).as_posix(), rawSVGSHA256=sha_file(raw_path),
               request=dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'),
               visibility=visibility, sourceAudit=audit, loadedFonts=fonts,
               embeddedFonts=[dict(bytes=len(data), sha256=sha256(data).hexdigest()) for data in embedded])
    role = 'current' if clear else 'baseline-control'
    repaint(page, row, source, image_path, output, f'recovery-{role}-{name}-{paper}-{engine}')
    assert sha_file(image_path) == row['svgSHA256']
    return row


def inspect(args):
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    core = sha_file(args.dist / 'zugumi.js')
    current = inputs(args.evidence, RELEASE, core)
    previous = inputs(ROOT / 'evidence/rc24', BASE_RELEASE, BASE_CORE)
    rows, controls, failures, errors = {}, {}, [], []
    # Use the same local-file context as the distributed reader. WebKit can
    # reject workspace images when the host document is opened from /tmp.
    with tempfile.TemporaryDirectory(prefix='zugumi-recovery-delivery-', dir=current['reader'].parent) as temp:
        directory = Path(temp)
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'),
                        '--target', 'browser', '--outfile', str(directory / 'probe.js')],
                       check=True, capture_output=True, text=True)
        (directory / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="probe.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((directory / 'host.html').as_uri())
            characters = verify_mapping(page, MEASURE)
            assert characters['passed'], characters['failures']
            for name, paper in TARGETS:
                key = name + '-' + paper
                try:
                    rows[key] = capture(page, current, name, paper, output, args.browser, clear=True)
                    check_case(rows[key])
                except AssertionError as error:
                    failures.append(dict(case=key, error=str(error)))
            name, paper = BASELINE_CONTROL
            key = name + '-' + paper
            try:
                controls[key] = capture(page, previous, name, paper, output, args.browser, clear=False)
                check_case(controls[key])
            except AssertionError as error:
                failures.append(dict(case=key, role='baseline-control', error=str(error)))
            page.close()
            assert not network and not errors
    assert core == sha_file(args.dist / 'zugumi.js')
    receipt = dict(kind='final-portable-sequence-refinement', release=RELEASE, coreSHA256=core,
                   baselineRelease=BASE_RELEASE, baselineCoreSHA256=BASE_CORE,
                   environment=environment, strictEnvironment=True,
                   generatorSHA256=sha_file(Path(__file__)),
                   measurementSHA256=sha256((LOAD_FONTS + '\n' + MEASURE + '\n' + VARIANTS).encode()).hexdigest(),
                   helperSHA256={name: sha_file(ROOT / name) for name in HELPERS},
                   readerPath=current['reader'].relative_to(ROOT).as_posix(), readerSHA256=sha_file(current['reader']),
                   caseReportPath=current['report_path'].relative_to(ROOT).as_posix(), caseReportSHA256=sha_file(current['report_path']),
                   baselineReaderSHA256=sha_file(previous['reader']), baselineCaseReportSHA256=sha_file(previous['report_path']),
                   cases=rows, baselineControls=controls, characterMapping=characters,
                   pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    write_json(output, receipt)
    assert not failures, failures
    print(args.browser, len(rows), 'current portable recoveries and', len(controls), 'actual RC24 negative control passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--evidence', type=Path, default=ROOT / 'evidence/rc26')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    inspect(parser.parse_args())
