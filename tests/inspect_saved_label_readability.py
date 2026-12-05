"""Match public readability audits to their hashed, saved SVGs without rendering."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json


KINDS = {"stateDiagram", "stateDiagram-v2", "sequenceDiagram"}


def verify_digest(raw, expected, context):
    if not isinstance(expected, str) or not re.fullmatch(r'[a-f0-9]{64}', expected):
        raise ValueError(context + ': missing or invalid SHA256')
    actual = sha256(raw).hexdigest()
    if actual != expected:
        raise ValueError(f'{context}: SHA256 differs ({actual} != {expected})')
    return actual


def canonical_json(value):
    """Keep JSON types and array order while ignoring object key order."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def first_difference(recorded, measured, path='audit'):
    if type(recorded) is not type(measured):
        return path + ': JSON value types differ'
    if isinstance(recorded, dict):
        if recorded.keys() != measured.keys():
            return path + ': object fields differ'
        for key in sorted(recorded):
            mismatch = first_difference(recorded[key], measured[key], path + '.' + key)
            if mismatch:
                return mismatch
    elif isinstance(recorded, list):
        if len(recorded) != len(measured):
            return path + ': array lengths differ'
        for index, (left, right) in enumerate(zip(recorded, measured)):
            mismatch = first_difference(left, right, f'{path}[{index}]')
            if mismatch:
                return mismatch
    elif recorded != measured:
        return f'{path}: recorded={repr(recorded)[:120]}, savedSVG={repr(measured)[:120]}'
    return None


def compare_audit(recorded, measured, context):
    if not isinstance(recorded, dict) or not isinstance(measured, dict):
        raise ValueError(context + ': readability audit missing')
    if canonical_json(recorded) != canonical_json(measured):
        raise ValueError(context + ': ' + (first_difference(recorded, measured) or 'audit JSON differs'))


def catalogue_rows(record):
    if not isinstance(record, dict) or not isinstance(record.get('cases'), list):
        raise ValueError('Expected a development catalogue with a cases array')
    rows, seen = [], set()
    for manuscript in record['cases']:
        if not isinstance(manuscript, dict):
            raise ValueError('Malformed manuscript record')
        papers = manuscript.get('papers')
        if not isinstance(papers, dict):
            raise ValueError('Missing manuscript papers')
        for paper, printed in papers.items():
            if not isinstance(printed, dict):
                raise ValueError('Malformed printed result')
            profile = printed.get('profile')
            kind = profile.get('diagramType') if isinstance(profile, dict) else None
            if manuscript.get('type') not in KINDS and kind not in KINDS:
                continue
            if type(printed.get('ok')) is not bool:
                raise ValueError('Expected a boolean native print result')
            if not printed['ok']:
                continue
            key = str(manuscript.get('id')) + '-' + str(paper)
            if not isinstance(manuscript.get('id'), str) or not manuscript['id'] or key in seen:
                raise ValueError(key + ': missing or repeated manuscript ID')
            if kind not in KINDS or manuscript.get('type') not in KINDS:
                raise ValueError(key + ': native diagram type differs')
            if (kind == 'sequenceDiagram') != (manuscript['type'] == 'sequenceDiagram'):
                raise ValueError(key + ': native diagram family differs')
            if not isinstance(profile.get('readability'), dict) or not profile['readability']:
                raise ValueError(key + ': readability audit missing')
            seen.add(key)
            rows.append(dict(key=key, paper=paper, kind=kind, manuscript=manuscript, printed=printed))
    if not rows:
        raise ValueError('No successful state/sequence audits to inspect')
    return rows


def inside_directory(directory, relative, context):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError(context + ': expected a relative file path')
    base = directory.resolve()
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise ValueError(context + ': file is outside the supplied directory')
    if not path.is_file():
        raise ValueError(context + ': file missing: ' + relative)
    return path


def rejection_controls():
    audit = dict(
        complete=True, measuredLabels=1, unmeasuredLabels=0,
        wordSplitLabels=1, wordSplits=1, stackedLabels=0,
        signature='original label signature', reasons=[],
        details=[dict(role='node', label='AuthenticationService',
                      lines=['AuthenticationServ', 'ice'], wordSplits=1, stacked=False)],
    )
    row = dict(ok=True, profile=dict(diagramType='stateDiagram-v2', readability=audit))
    record = dict(cases=[dict(id='sample', type='stateDiagram-v2', path='fixtures/sample.mmd', papers=dict(A5=row))])
    controls = {}

    def rejected(name, action):
        try:
            action()
        except ValueError:
            controls[name] = True
        else:
            raise AssertionError(name + ': altered evidence was accepted')

    original = b'<svg><text>AuthenticationService</text></svg>'
    verify_digest(original, sha256(original).hexdigest(), 'valid SVG')
    compare_audit(audit, deepcopy(audit), 'valid audit')
    controls['validAuditAccepted'] = True
    rejected('svgTamperRejected', lambda: verify_digest(original.replace(b'Service', b'Server'), sha256(original).hexdigest(), 'changed SVG'))
    changed_lines = deepcopy(audit)
    changed_lines['details'][0]['lines'] = ['Authentication', 'Service']
    rejected('lineTamperRejected', lambda: compare_audit(changed_lines, audit, 'changed lines'))
    missing = deepcopy(record)
    del missing['cases'][0]['papers']['A5']['profile']['readability']
    rejected('missingAuditRejected', lambda: catalogue_rows(missing))
    rejected('sourceTamperRejected', lambda: verify_digest(b'changed source', sha256(b'original source').hexdigest(), 'changed source'))
    rejected('missingTargetsRejected', lambda: catalogue_rows(dict(cases=[])))
    wrong_type = deepcopy(audit)
    wrong_type['complete'] = 1
    rejected('auditTypeTamperRejected', lambda: compare_audit(wrong_type, audit, 'changed type'))
    return controls


AUDIT_SAVED_SVG = r"""async ({svg, kind, source}) => {
  const parsed = new DOMParser().parseFromString(svg, 'image/svg+xml');
  if (parsed.querySelector('parsererror') || parsed.documentElement.localName !== 'svg')
    throw Error('Saved artwork is not an SVG document');
  if (parsed.querySelector('script,foreignObject,iframe,object,embed'))
    throw Error('Expected a static SVG document');
  document.body.replaceChildren();
  const root = document.importNode(parsed.documentElement, true);
  document.body.append(root);
  await document.fonts.ready;
  const before = root.outerHTML;
  const measured = ZugumiNativeReadabilityProbe(root, kind, source);
  if (before !== root.outerHTML) throw Error('Readability audit changed the SVG');
  return measured;
}"""


def run(args):
    record_bytes = args.record.read_bytes()
    record = json.loads(record_bytes)
    rows = catalogue_rows(record)
    browser = args.browser or record.get('browser', {}).get('engine')
    if browser not in ('chromium', 'webkit'):
        raise ValueError('The record must identify Chromium or WebKit')
    if record.get('browser', {}).get('engine') != browser:
        raise ValueError('Record and audit browser engines differ')
    if record.get('externalRequests') or record.get('pageErrors'):
        raise ValueError('The rendering record contains network requests or page errors')
    controls = rejection_controls()
    errors, results = [], {}
    with tempfile.TemporaryDirectory(prefix='zugumi-saved-labels-') as tmp:
        folder = Path(tmp)
        probe = folder / 'probe.js'
        subprocess.run(
            ['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'), '--target', 'browser', '--outfile', str(probe)],
            check=True, capture_output=True, text=True,
        )
        (folder / 'host.html').write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'self\' file:; style-src \'unsafe-inline\'; font-src \'self\' data:; img-src data:; connect-src \'none\'">'
            '<script src="probe.js"></script><body></body></html>',
            encoding='utf-8',
        )
        with browser_session(engine=browser, strict=True) as (ctx, environment, network):
            if record['browser'] != environment:
                raise ValueError('Recorded browser/font environment differs from the inspector')
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((folder / 'host.html').as_uri())
            for entry in rows:
                key, manuscript, printed = entry['key'], entry['manuscript'], entry['printed']
                source_path = inside_directory(args.source_root, manuscript.get('path'), key + ' source')
                # check_development_print reads text with universal newlines;
                # hash exactly that source string, as sent to the public API.
                source = source_path.read_text(encoding='utf-8')
                source_hash = verify_digest(source.encode('utf-8'), manuscript.get('sourceSHA256'), key + ' source')
                svg_path = inside_directory(args.artwork, printed.get('svgFile'), key + ' SVG')
                svg_bytes = svg_path.read_bytes()
                svg_hash = verify_digest(svg_bytes, printed.get('svgSHA256'), key + ' SVG')
                recorded = printed['profile']['readability']
                measured = page.evaluate(AUDIT_SAVED_SVG, dict(svg=svg_bytes.decode('utf-8'), kind=entry['kind'], source=source))
                compare_audit(recorded, measured, key)
                results[key] = dict(
                    id=manuscript['id'], paper=entry['paper'], type=entry['kind'],
                    path=manuscript['path'], sourceSHA256=source_hash,
                    svgFile=printed['svgFile'], svgSHA256=svg_hash,
                    recordedAuditSHA256=sha256(canonical_json(recorded)).hexdigest(),
                    measuredAuditSHA256=sha256(canonical_json(measured)).hexdigest(),
                    complete=measured['complete'], measuredLabels=measured['measuredLabels'],
                    unmeasuredLabels=measured['unmeasuredLabels'], wordSplits=measured['wordSplits'],
                    stackedLabels=measured['stackedLabels'],
                )
            if network or errors:
                raise ValueError('Inspector encountered external requests or page errors: ' + repr((network, errors)))
        output = dict(
            environment=environment, recordSHA256=sha256(record_bytes).hexdigest(),
            coreSHA256=record.get('coreSHA256'),
            moduleSHA256=sha256((ROOT / 'src/native-label-readability.ts').read_bytes()).hexdigest(),
            probeSHA256=sha256(probe.read_bytes()).hexdigest(),
            checkedCases=len(results), cases=results, controls=controls,
            externalRequests=network, pageErrors=errors,
        )
    write_json(args.output, output)
    print(browser, len(results), 'saved SVG audits exactly match their public records')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--record', type=Path)
    parser.add_argument('--artwork', type=Path)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    parser.add_argument('--browser', choices=('chromium', 'webkit'))
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc19/saved-label-readability.json')
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(rejection_controls(), ensure_ascii=False))
    else:
        if not args.record or not args.artwork:
            parser.error('--record and --artwork are required unless --self-test is used')
        run(args)
