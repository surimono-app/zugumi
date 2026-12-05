"""Direct RC27 marker measurement and saved-RC26 message clearance controls.

Real diagram controls retain every SVG attribute except admitted message X
coordinates. Small marker controls separately exercise direction, units,
fallback geometry, and computed CSS references with independent observations.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from inspect_sequence_message_controls import OBSERVE
from sequence_marker_observation import independent_marker_envelopes, stroke_padding
from verify_rc26 import validate_message_shift_geometry, validate_message_dom_shift

REFERENCE_RELEASE = '0.1.0-rc.26'
REFERENCE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
HELPERS = (
    'src/native-sequence-message-clearance.ts', 'src/native-sequence-height.ts',
    'tests/browser_sequence_message_markers.ts', 'tests/sequence_marker_observation.py',
    'tests/inspect_sequence_message_controls.py', 'tests/inspect_sequence_height_controls.py',
    'scripts/browser_env.py', 'scripts/verify_rc26.py',
)

PROBE = r'''async ({input,source,clear,absoluteReference,postGuard}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));
 await document.fonts.ready;
 const svg=document.querySelector('svg');
 if(absoluteReference)svg.querySelector('line').style.markerEnd=`url("${document.URL}#head")`;
''' + OBSERVE + r'''
 const before=svg.outerHTML,beforeGeometry=observe();
 const measurement=SequenceMessageMarkerProbe.measure(svg);
 const measurementUnchanged=before===svg.outerHTML;
 let postWrite=null;
 if(postGuard){
  const target=svg.querySelector('[data-zg-marker-rollback-row]');
  const paint=()=>getComputedStyle(svg.querySelector('[data-zg-marker-rollback-target]')).getPropertyValue('d');
  const native=target.setAttribute.bind(target);
  postWrite={kind:postGuard,writes:0,selectorSupported:CSS.supports('selector(svg:has(text))'),beforeX:target.getAttribute('x'),attemptedX:null,beforePaint:paint(),attemptedPaint:null,afterPaint:null};
  target.setAttribute=(name,value)=>{native(name,value);if(name==='x'){postWrite.writes++;postWrite.attemptedX=target.getAttribute('x');postWrite.attemptedPaint=paint();}};
 }
 const applied=clear?SequenceMessageMarkerProbe.clear(svg,source):false;
 const after=svg.outerHTML,afterGeometry=observe();
 if(postWrite)postWrite.afterPaint=getComputedStyle(svg.querySelector('[data-zg-marker-rollback-target]')).getPropertyValue('d');
 let idempotent=null;
 if(applied){const once=svg.outerHTML;idempotent=!SequenceMessageMarkerProbe.clear(svg,source)&&svg.outerHTML===once;}
 return {before,after,beforeGeometry,afterGeometry,measurement,measurementUnchanged,
  applied,unchanged:before===after,idempotent,documentURL:document.URL,
  postWrite,
  cssPathSupported:CSS.supports('d','path("M 0 0 L 1 1")')};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def synthetic_cases(engine):
    def svg(*, line=None, path=None, marker='', child='', wrapper='', css='', extra=''):
        element = line or '<line x1="40" y1="40" x2="160" y2="40" marker-end="url(#head)" stroke="black" stroke-width="1.5" fill="none"/>'
        if path:
            element = path
        if wrapper:
            element = f'<g transform="{wrapper}">{element}</g>'
        child = child or '<path d="M -1 0 L 10 5 L 0 10 z" fill="black" stroke="black" stroke-width="1"/>'
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="240" viewBox="0 0 300 240">'
                f'<style>{css}</style><defs><marker id="head" refX="7.9" refY="5" markerUnits="userSpaceOnUse" markerWidth="20" markerHeight="20" orient="auto-start-reverse" {marker}>'
                f'{child}</marker>{extra}</defs>{element}</svg>')
    simple = svg()
    yield 'right-end', simple, True, False
    yield 'left-end', svg(line='<line x1="160" y1="40" x2="40" y2="40" marker-end="url(#head)" stroke="black" stroke-width="1.5" fill="none"/>'), True, False
    yield 'right-start-reverse', simple.replace('marker-end=', 'marker-start='), True, False
    yield 'right-start-auto', simple.replace('marker-end=', 'marker-start=').replace('auto-start-reverse', 'auto'), True, False
    yield 'left-start-reverse', svg(line='<line x1="160" y1="40" x2="40" y2="40" marker-start="url(#head)" stroke="black" stroke-width="1.5" fill="none"/>'), True, False
    yield 'scaled-stroke-units', svg(wrapper='translate(10 20) scale(1.5)').replace('markerUnits="userSpaceOnUse"', 'markerUnits="strokeWidth"'), True, False
    yield 'asymmetric-marker', svg(child='<path d="M 0 1 L 10 4 L 0 12 z" fill="black" stroke="black" stroke-width="1"/>'), True, False
    yield 'multiple-marker-children', svg(child='<path d="M -1 0 L 10 5 L 0 10 z" fill="black" stroke="black" stroke-width="1"/><circle cx="2" cy="15" r="2" fill="black" stroke="black" stroke-width="1"/>'), True, False
    yield 'diagonal-fallback', simple.replace('y2="40"', 'y2="70"'), True, False
    yield 'vertical-fallback', simple.replace('x2="160" y2="40"', 'x2="40" y2="160"'), True, False
    curve = '<path d="M 40,40 C 100,30 100,70 40,60" marker-end="url(#head)" stroke="black" stroke-width="1.5" fill="none"/>'
    yield 'path-fallback', svg(path=curve), True, False
    self_path = curve.replace('<path ', '<path class="messageLine0" data-et="message" data-from="P0" data-to="P0" ')
    yield 'known-self-curve', svg(path=self_path), True, False
    yield 'known-self-square-cap', svg(path=self_path.replace('fill="none"', 'fill="none" stroke-linecap="square"')), True, False
    yield 'different-endpoint-path', svg(path=self_path.replace('data-to="P0"', 'data-to="P1"')), True, False
    # Pinned WebKit does not implement CSS d, so these declarations do not
    # change its path. Chromium must refuse the actual attribute/paint mismatch.
    css_d_ignored = engine == 'webkit'
    yield 'css-multisegment-self', svg(path=self_path, css='path.messageLine0{d:path("M 40 40 L 100 30 L 100 70 L 40 60")}'), css_d_ignored, False
    yield 'css-different-cubic-self', svg(path=self_path, css='path.messageLine0{d:path("M 40 40 C 120 30 120 70 40 60")}'), css_d_ignored, False
    yield 'css-marker-path', svg(css='marker path{d:path("M -10 0 L 40 5 L 0 20 Z")}'), css_d_ignored, False
    yield 'absolute-local-css', simple, True, True
    for name, contents in (
        ('marker-viewbox', svg(marker='viewBox="0 0 20 20"')),
        ('marker-transform', simple.replace('<path d=', '<path transform="rotate(1)" d=')),
        ('unknown-orientation', simple.replace('auto-start-reverse', '30')),
        ('unknown-units', simple.replace('userSpaceOnUse', 'objectBoundingBox')),
        ('middle-marker', simple.replace('marker-end=', 'marker-mid=')),
        ('css-different-marker', svg(css='line{marker-end:url(#large)}', extra='<marker id="large" refX="0" refY="0"><path d="M0 0 L100 0 L0 100z"/></marker>')),
        ('css-external-same-id', svg(css='line{marker-end:url("file:///unrelated-proof.svg#head")}')),
    ):
        yield name, contents, False, False


def validate_measurement(row, expected_markers, stroke_padding):
    measurement = row['measurement']
    assert row['measurementUnchanged'], 'measurement mutated input'
    actual = measurement['markers']
    assert len(actual) == len(expected_markers)
    for a, b in zip(actual, expected_markers):
        assert all(abs(a[key] - b[key]) < .0002 for key in a), (a, b)
    nodes = list(ET.fromstring(row['before']).iter())[1:]
    shapes = row['beforeGeometry']['shapes']
    for measured in measurement['ink']:
        node = nodes[measured['nodeIndex']]
        observed = next(item for item in shapes if item['attributes'] == node.attrib
                        and item['tag'] == node.tag.rsplit('}', 1)[-1]
                        and (item['text'] is None or item['text'] == ''.join(node.itertext())))
        bounds, matrix = observed['box'], observed['matrix']
        pad = stroke_padding(observed) * matrix['a']
        expected = dict(left=bounds['x'] - pad, right=bounds['x'] + bounds['width'] + pad,
                        top=bounds['y'] - pad, bottom=bounds['y'] + bounds['height'] + pad)
        assert all(abs(measured['box'][key] - expected[key]) < .0002 for key in expected), (node.attrib, measured, expected)


POST_WRITE_PATHS = {
    'marker': 'M -1 0 L 24 3 L 0 18 Z',
    'path': 'M 5 5 L 15 10 L 5 15',
}


def post_write_input(original, kind):
    """The selector is inactive until the already accepted row's X changes."""
    # Preserve the SDK's default SVG namespace. Adding an arbitrary ns0 prefix
    # would also change how the HTML innerHTML parser restores SVG children.
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')
    root = ET.fromstring(original)
    namespace = root.tag.split('}', 1)[0] + '}'
    target = next(node for node in root.iter()
                  if 'messageText' in node.get('class', '').split() and ''.join(node.itertext()) == 'persisted')
    target.set('data-zg-marker-rollback-row', 'target')
    if kind == 'marker':
        marker = next(node for node in root.iter() if node.tag == namespace + 'marker' and node.get('refX') == '7.9' and node.get('refY') == '5')
        path = next(node for node in marker if node.tag == namespace + 'path')
    else:
        assert kind == 'path'
        path = ET.SubElement(root, namespace + 'path', dict(d='M 5 5 L 15 5', fill='none', stroke='black'))
        path.set('stroke-width', '1')
    path.set('data-zg-marker-rollback-target', kind)
    style = ET.SubElement(root, namespace + 'style')
    style.text = ('svg:has(text[data-zg-marker-rollback-row="target"]:not([x="' + target.get('x') + '"])) '
                  'path[data-zg-marker-rollback-target="' + kind + '"] { d: path("' + POST_WRITE_PATHS[kind] + '"); }')
    return ET.tostring(root, encoding='unicode')


def validate_post_write(row, engine, kind):
    observation = row['postWrite']
    assert observation['kind'] == kind and observation['writes'] == 1
    assert observation['selectorSupported'] is True
    assert float(observation['beforeX']) != float(observation['attemptedX'])
    assert observation['afterPaint'] == observation['beforePaint']
    if engine == 'chromium':
        assert row['applied'] is False and row['unchanged'] is True
        assert observation['attemptedPaint'] == 'path("' + POST_WRITE_PATHS[kind] + '")'
        assert observation['attemptedPaint'] != observation['beforePaint']
    else:
        assert engine == 'webkit' and row['cssPathSupported'] is False
        assert row['applied'] is True and row['unchanged'] is False
        assert observation['beforePaint'] == observation['attemptedPaint'] == observation['afterPaint'] == ''


def control_requests(engine):
    requests = []
    for id_, folder in (('seq-height-par-branches', 'sequence-height-cases'), ('seq-message-tight-control', 'sequence-message-cases')):
        for paper in ('A4', 'A5'):
            source = ROOT / 'fixtures' / folder / (id_ + '.mmd')
            image = ROOT / 'evidence/rc26/figures' / f'{id_}-{paper}.svg'
            requests.append((id_ + '-' + paper, image.read_text(), source.read_text(), True,
                             id_ == 'seq-height-par-branches' and paper == 'A5', False,
                             dict(sourceFile=source.relative_to(ROOT).as_posix(), sourceSHA256=digest(source),
                                  inputSVG=image.relative_to(ROOT).as_posix(), inputSHA256=digest(image)), None))
    for name, svg, accepted, absolute in synthetic_cases(engine):
        requests.append((name, svg, '', False, accepted, absolute,
                         dict(inputSHA256=sha256(svg.encode()).hexdigest()), None))
    source = ROOT / 'fixtures/sequence-height-cases/seq-height-par-branches.mmd'
    image = ROOT / 'evidence/rc26/figures/seq-height-par-branches-A5.svg'
    for kind in POST_WRITE_PATHS:
        svg = post_write_input(image.read_text(), kind)
        requests.append(('post-write-css-d-' + kind, svg, source.read_text(), True, engine == 'webkit', False,
                         dict(sourceFile=source.relative_to(ROOT).as_posix(), sourceSHA256=digest(source),
                              referenceSVG=image.relative_to(ROOT).as_posix(), referenceSHA256=digest(image),
                              inputSHA256=sha256(svg.encode()).hexdigest()), kind))
    return requests


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    probe = args.output / f'marker-probe-{args.browser}.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_message_markers.ts'),
                    '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    cases, errors, failures = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<!doctype html><html lang="ja"><body></body></html>')
        page.add_script_tag(path=str(probe))
        for name, input_, source, clear, accepted, absolute, provenance, post_guard in control_requests(args.browser):
            row = page.evaluate(PROBE, dict(input=input_, source=source, clear=clear, absoluteReference=absolute, postGuard=post_guard))
            try:
                assert row['cssPathSupported'] is (args.browser == 'chromium')
                if post_guard:
                    validate_post_write(row, args.browser, post_guard)
                else:
                    assert row['postWrite'] is None
                if clear:
                    assert row['applied'] is accepted
                    row['independentShift'] = validate_message_shift_geometry(row, row['before'], row['after'], name)
                    shifts = validate_message_dom_shift(row['before'], row['after'], name)
                    nodes = list(ET.fromstring(row['before']).iter())
                    changed = [''.join(nodes[index].itertext()) for index in shifts]
                    assert changed == (['persisted'] if accepted else []), changed
                    row['changedText'] = changed
                else:
                    assert (row['measurement'] is not None) is accepted
                    assert row['unchanged']
                if row['measurement'] is not None:
                    expected = independent_marker_envelopes(row['beforeGeometry']['shapes'], row['beforeGeometry']['markers'])
                    validate_measurement(row, expected, stroke_padding)
                    row['independentMarkers'] = expected
            except (AssertionError, ValueError, KeyError, TypeError) as error:
                failures.append([name, str(error)])
            for phase in ('before', 'after'):
                path = args.output / 'svg' / f'{name}-{phase}-{args.browser}.svg'
                path.write_text(row.pop(phase))
                row[phase] = dict(file=path.relative_to(args.output).as_posix(), sha256=digest(path))
            row.update(provenance, expected=accepted, operation='clear' if clear else 'measure')
            cases[name] = row
        page.close()
        assert not errors and not network, (errors, network)
    record = dict(kind='sequence-message-marker-controls', subject='source-module-direct-probe',
                  release=json.loads((ROOT / 'package.json').read_text())['version'],
                  referenceRelease=REFERENCE_RELEASE, referenceCoreSHA256=REFERENCE_CORE,
                  environment=environment, strictEnvironment=True,
                  generatorSHA256=digest(Path(__file__)), probeSHA256=digest(probe), probeFile=probe.name,
                  measurementSHA256=sha256(PROBE.encode()).hexdigest(),
                  helperSHA256={name: digest(ROOT / name) for name in HELPERS},
                  cases=cases, pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    output = args.output / f'marker-controls-{args.browser}.json'
    write_json(output, record)
    print(json.dumps(dict(browser=args.browser, cases=len(cases), failures=failures, output=str(output))))
    assert not failures, failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
