"""Reopen saved ER SVGs and remeasure actual attribute ownership and paint."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from inspect_er_paper_fit import TABLES
from inspect_saved_label_readability import canonical_json, inside_directory, verify_digest

FIELDS = ('coordinateSpace', 'tables', 'captions')
TOLERANCE = .0001


def compare_measurements(recorded, measured, path='tables'):
    """Ignore only floating point rounding; never coerce identities or flags."""
    if isinstance(recorded, bool) or isinstance(measured, bool):
        if type(recorded) is not type(measured) or recorded != measured:
            raise ValueError(path + ': boolean value differs')
        return 0
    numeric = (int, float)
    if isinstance(recorded, numeric) and isinstance(measured, numeric):
        if path.rsplit('.', 1)[-1] in ('index', 'rowIndex'):
            if type(recorded) is not int or type(measured) is not int or recorded != measured:
                raise ValueError(path + ': attribute-row identity differs')
        if not isfinite(recorded) or not isfinite(measured) or abs(recorded - measured) > TOLERANCE:
            raise ValueError(path + ': saved SVG geometry differs')
        return abs(recorded - measured)
    if type(recorded) is not type(measured):
        raise ValueError(path + ': JSON value types differ')
    if isinstance(recorded, dict):
        if recorded.keys() != measured.keys():
            raise ValueError(path + ': object fields differ')
        return max((compare_measurements(recorded[key], measured[key], path + '.' + key)
                    for key in recorded), default=0)
    if isinstance(recorded, list):
        if len(recorded) != len(measured):
            raise ValueError(path + ': array lengths differ')
        return max((compare_measurements(a, b, path + '[' + str(index) + ']')
                    for index, (a, b) in enumerate(zip(recorded, measured))), default=0)
    if recorded != measured:
        raise ValueError(path + ': recorded text, role or paint differs')
    return 0


def table_rows(record):
    result = {}
    for section in ('cases', 'fixed'):
        for name, pair in record[section].items():
            if set(pair) != {'before', 'after'}:
                raise ValueError(name + ': both actual comparison phases are required')
            for phase, row in pair.items():
                if not row.get('ok') or not all(key in row for key in FIELDS):
                    raise ValueError(name + ': missing actual table measurements')
                result[section + '/' + name + '/' + phase] = row
    # Rollback probes may contain XML snapshots instead of table measurements;
    # their exact identity is verified separately by the release verifier.
    for name, row in record.get('controls', {}).items():
        if isinstance(row, dict) and all(key in row for key in FIELDS):
            result['controls/' + name] = row
    if not result:
        raise ValueError('No saved ER comparisons to inspect')
    return result


def run(args):
    receipt_bytes = args.record.read_bytes()
    receipt = json.loads(receipt_bytes)
    if receipt['environment']['engine'] != args.browser:
        raise ValueError('Recorded ER browser differs from the inspector')
    if receipt['pageErrors'] or receipt['externalRequests']:
        raise ValueError('Recorded ER capture contains errors or external requests')
    observations, errors = {}, []
    measure = '''async svg => {
      const parsed = new DOMParser().parseFromString(svg, 'image/svg+xml');
      if (parsed.querySelector('parsererror,script,foreignObject,iframe,object,embed') || parsed.documentElement.localName !== 'svg')
        throw Error('Expected a static saved SVG');
      document.body.replaceChildren(document.importNode(parsed.documentElement, true));
      await document.fonts.ready;
      const before = document.querySelector('svg').outerHTML;
      const measured = (''' + TABLES + ''')();
      if (before !== document.querySelector('svg').outerHTML) throw Error('Table inspection changed the SVG');
      return measured;
    }'''
    with TemporaryDirectory(prefix='zugumi-saved-er-') as temporary:
        host = Path(temporary) / 'host.html'
        host.write_text('<!doctype html><html lang="ja"><meta charset="utf-8">'
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:; connect-src \'none\'">'
                        '<body></body></html>')
        with browser_session(engine=args.browser, strict=True) as (context, environment, network):
            if receipt['environment'] != environment:
                raise ValueError('Recorded ER browser/font environment differs from reinspection')
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(host.as_uri())
            for key, row in table_rows(receipt).items():
                source = inside_directory(ROOT, row['sourceFile'], key + ' source').read_text()
                source_hash = verify_digest(source.encode(), row['sourceSHA256'], key + ' source')
                artwork = inside_directory(args.record.parent, row['svgFile'], key + ' SVG')
                raw = artwork.read_bytes()
                svg_hash = verify_digest(raw, row['svgSHA256'], key + ' SVG')
                recorded = {field: row[field] for field in FIELDS}
                measured = page.evaluate(measure, raw.decode())
                difference = compare_measurements(recorded, measured, key)
                observations[key] = {'sourceSHA256': source_hash, 'svgSHA256': svg_hash,
                                     'recordedSHA256': sha256(canonical_json(recorded)).hexdigest(),
                                     'measuredSHA256': sha256(canonical_json(measured)).hexdigest(),
                                     'maximumNumericDelta': difference, 'measured': measured}
            if errors or network:
                raise ValueError('Saved ER reinspection contains errors or external requests')
    write_json(args.output, {'environment': environment, 'strictEnvironment': True,
        'coreSHA256': receipt['coreSHA256'], 'beforeSHA256': receipt['beforeSHA256'],
        'recordSHA256': sha256(receipt_bytes).hexdigest(),
        'generatorSHA256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'measurementScriptSHA256': sha256((ROOT / 'tests/inspect_er_paper_fit.py').read_bytes()).hexdigest(),
        'numericTolerance': TOLERANCE, 'cases': observations,
        'pageErrors': errors, 'externalRequests': network})
    print(args.browser, len(observations), 'saved ER table snapshots remeasured', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--record', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
