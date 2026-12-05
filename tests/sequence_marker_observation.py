"""Independent primitive and marker bounds for the RC27 verifier.

The frozen RC26 message verifier already rotates horizontal marker bounds.
Its only required extension for mixed self/normal diagrams is a conservative
envelope for a non-horizontal line or a strictly recognized absolute path.
This module reads independent platform observations; it imports no product
geometry code. Existing DOM, observation-to-SVG, and source checks remain
mandatory before calling this function.
"""
from math import hypot, isfinite, sqrt
import re


def _number(value):
    number = float(str(value).removesuffix('px'))
    assert isfinite(number), 'non-finite SVG measurement'
    return number


def known_self_curve(item):
    attrs = item['attributes']
    if not (item['tag'] == 'path' and attrs.get('data-et') == 'message'
            and attrs.get('data-from') and attrs.get('data-from') == attrs.get('data-to')
            and set(attrs.get('class', '').split()) & {'messageLine0', 'messageLine1'}):
        return False
    data = attrs.get('d', '')
    match = re.fullmatch(r'M\s+([^MC]+)\s+C\s+([^MC]+)', data.strip())
    if len(data) > 512 or not match:
        return False
    numeric = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    values = []
    for group, expected in zip(match.groups(), (2, 6)):
        text = group.strip()
        if not text or re.search(r'^,|,$|,\s*,', text):
            return False
        tokens = re.split(r'[\s,]+', text)
        if len(tokens) != expected or any(not re.fullmatch(numeric, token) for token in tokens):
            return False
        values.extend(float(token) for token in tokens)
    if not all(isfinite(value) for value in values):
        return False
    x, y, a, b, c, d, end_x, end_y = values
    return x == end_x and y < end_y and a == c and a > x and b <= y and d >= end_y


def stroke_padding(item):
    """Upper bound for a primitive's stroke in its untransformed coordinates."""
    style, kind = item['style'], item['tag']
    assert kind in ('line', 'rect', 'circle', 'ellipse', 'path', 'polygon', 'polyline', 'text')
    stroke = 0 if style['stroke'] == 'none' else _number(style['strokeWidth'])
    join, cap = style['strokeLinejoin'], style['strokeLinecap']
    limit = _number(style['strokeMiterlimit'])
    assert stroke >= 0 and limit >= 1
    assert join in ('miter', 'round', 'bevel') and cap in ('butt', 'round', 'square')
    bounds = item['localBox']
    axis = kind == 'line' and (bounds['width'] == 0 or bounds['height'] == 0)
    joined = kind in ('path', 'polygon', 'polyline', 'text') and not known_self_curve(item)
    open_shape = kind in ('path', 'polyline', 'text') or (kind == 'line' and not axis)
    extension = max(1, limit if joined and join == 'miter' else 1,
                    sqrt(2) if open_shape and cap == 'square' else 1)
    return stroke * extension / 2


def _path_endpoints(data):
    """Only complete absolute M/L/C paths; unknown commands stay unverified."""
    token = r'[MLC]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    tokens = re.findall(token, data)
    assert re.sub(token, '', data).strip(' ,\t\r\n') == ''
    assert len(tokens) >= 6 and tokens[0] == 'M'
    first = (_number(tokens[1]), _number(tokens[2]))
    last, index = first, 3
    while index < len(tokens):
        command = tokens[index]
        assert command in ('L', 'C'), 'unknown path tangent'
        length = 2 if command == 'L' else 6
        coordinates = tokens[index + 1:index + 1 + length]
        assert len(coordinates) == length
        values = [_number(value) for value in coordinates]
        last = (values[-2], values[-1])
        index += length + 1
    return first, last


def independent_marker_envelopes(shapes, markers):
    """One conservative envelope per referenced marker, in root coordinates.

    Horizontal line endpoints use oriented padded rectangles. A path, a
    diagonal, or a vertical line uses a rotation-independent square. No paint
    is hidden and no clearance allowance is reduced by this calculation.
    """
    definitions = {marker['attributes']['id']: marker for marker in markers}
    result = []
    for item in shapes:
        attrs, matrix = item['attributes'], item['matrix']
        assert all(isfinite(matrix[key]) for key in ('a', 'b', 'c', 'd', 'e', 'f'))
        assert matrix['a'] > 0 and abs(matrix['a'] - matrix['d']) <= 1e-6
        assert abs(matrix['b']) <= 1e-6 and abs(matrix['c']) <= 1e-6
        assert attrs.get('marker-mid', 'none') == 'none'
        for edge in ('marker-start', 'marker-end'):
            reference = attrs.get(edge)
            if not reference or reference == 'none':
                continue
            match = re.fullmatch(r'url\(#([^\s)]+)\)', reference)
            assert match and match[1] in definitions
            marker = definitions[match[1]]
            settings = marker['attributes']
            assert 'viewBox' not in settings and 'transform' not in settings
            assert settings['orient'] in ('auto', 'auto-start-reverse')
            unit = settings.get('markerUnits', 'strokeWidth')
            assert unit in ('userSpaceOnUse', 'strokeWidth')
            factor = 1 if unit == 'userSpaceOnUse' else _number(item['style']['strokeWidth'])
            assert factor > 0
            if item['tag'] == 'line':
                start = (_number(attrs['x1']), _number(attrs['y1']))
                end = (_number(attrs['x2']), _number(attrs['y2']))
                horizontal = start[1] == end[1] and start[0] != end[0]
            else:
                assert item['tag'] == 'path'
                start, end = _path_endpoints(attrs['d'])
                horizontal = False
            endpoint = start if edge == 'marker-start' else end
            reference_point = (_number(settings['refX']), _number(settings['refY']))
            assert 1 <= len(marker['children']) <= 8
            child_corners = []
            for child in marker['children']:
                assert 'transform' not in child['attributes']
                bounds = child['localBox']
                assert bounds['width'] >= 0 and bounds['height'] >= 0
                pad = stroke_padding(child)
                child_corners.extend((x - reference_point[0], y - reference_point[1])
                                     for x in (bounds['x'] - pad, bounds['x'] + bounds['width'] + pad)
                                     for y in (bounds['y'] - pad, bounds['y'] + bounds['height'] + pad))
            center = (endpoint[0] * matrix['a'] + matrix['e'],
                      endpoint[1] * matrix['d'] + matrix['f'])
            if horizontal:
                direction = 1 if end[0] > start[0] else -1
                if edge == 'marker-start' and settings['orient'] == 'auto-start-reverse':
                    direction *= -1
                xs = [center[0] + x * direction * factor * matrix['a'] for x, _ in child_corners]
                ys = [center[1] + y * direction * factor * matrix['d'] for _, y in child_corners]
                envelope = dict(left=min(xs), right=max(xs), top=min(ys), bottom=max(ys))
            else:
                radius = max(hypot(x, y) for x, y in child_corners) * factor * matrix['a']
                envelope = dict(left=center[0] - radius, right=center[0] + radius,
                                top=center[1] - radius, bottom=center[1] + radius)
            assert all(isfinite(value) for value in envelope.values())
            result.append(envelope)
    return result


def validate_marker_control_receipt(root, directory, engine):
    """Bind saved controls to current adapter bytes and recompute their checks.

    This receipt runs a source-module probe on frozen RC26 SVGs. It does not
    claim that the final SDK bundle was executed; main catalogue checks bind
    that separate bundle to the same source candidate.
    """
    from copy import deepcopy
    from hashlib import sha256
    import importlib
    import json
    from pathlib import Path
    import subprocess
    import sys
    from tempfile import TemporaryDirectory
    import xml.etree.ElementTree as ET

    root, directory = Path(root), Path(directory)
    sys.path.insert(0, str(root / 'scripts'))
    sys.path.insert(0, str(root / 'tests'))
    inspector = importlib.import_module('inspect_sequence_message_markers')
    verifier = importlib.import_module('verify_rc26')
    observer = importlib.import_module('verify_rc24')
    digest = lambda path: sha256(Path(path).read_bytes()).hexdigest()
    path = directory / f'marker-controls-{engine}.json'
    record = json.loads(path.read_text())
    assert record['kind'] == 'sequence-message-marker-controls'
    assert record['subject'] == 'source-module-direct-probe'
    assert record['release'] == json.loads((root / 'package.json').read_text())['version']
    assert record['referenceRelease'] == inspector.REFERENCE_RELEASE
    assert record['referenceCoreSHA256'] == inspector.REFERENCE_CORE
    assert record['strictEnvironment'] is True
    pin = json.loads((root / 'scripts/browser-lock.json').read_text())
    environment = record['environment']
    assert environment['engine'] == engine and environment[engine] == pin[engine]
    for key in ('playwrightPython', 'pillowPython'):
        assert environment[key] == pin[key]
    assert set(environment['fonts']) == set(pin['fonts'])
    for family, checksum in pin['fonts'].items():
        face = environment['fonts'][family]
        assert face['family'] == family and face['sha256'] == checksum
        assert all(face[key] == value for key, value in pin['fontFaces'][family].items())
    assert record['generatorSHA256'] == digest(root / 'tests/inspect_sequence_message_markers.py')
    assert record['helperSHA256'] == {name: digest(root / name) for name in inspector.HELPERS}
    assert record['measurementSHA256'] == sha256(inspector.PROBE.encode()).hexdigest()
    assert record['probeFile'] == f'marker-probe-{engine}.js'
    probe = directory / record['probeFile']
    assert record['probeSHA256'] == digest(probe)
    with TemporaryDirectory(prefix='zugumi-rc27-marker-probe-') as scratch:
        rebuilt = Path(scratch) / 'probe.js'
        subprocess.run(['bun', 'build', str(root / 'tests/browser_sequence_message_markers.ts'),
                        '--target=browser', '--format=iife', '--outfile=' + str(rebuilt)],
                       cwd=root, check=True, capture_output=True)
        assert rebuilt.read_bytes() == probe.read_bytes()
    requests = inspector.control_requests(engine)
    assert set(record['cases']) == {request[0] for request in requests}
    accepted, refused, changed_rows = 0, 0, 0
    post_write_rollbacks = 0
    for name, original, source, clear, expected, absolute, provenance, post_guard in requests:
        row = record['cases'][name]
        assert row['expected'] is expected and row['operation'] == ('clear' if clear else 'measure')
        assert row['documentURL'] == 'about:blank'
        assert row['cssPathSupported'] is (engine == 'chromium')
        assert row['measurementUnchanged'] is True
        if post_guard:
            inspector.validate_post_write(row, engine, post_guard)
            if engine == 'chromium':
                post_write_rollbacks += 1
        else:
            assert row['postWrite'] is None
        for key, value in provenance.items():
            assert row[key] == value
        documents = {}
        for phase in ('before', 'after'):
            value = row[phase]
            assert value['file'] == f'svg/{name}-{phase}-{engine}.svg'
            saved = directory / value['file']
            assert value['sha256'] == digest(saved)
            documents[phase] = saved.read_text()
        original_root = ET.fromstring(original)
        actual_root = ET.fromstring(documents['before'])
        # Setting style through CSSOM serializes quotes differently across
        # engines. Only the absolute same-document marker override is allowed.
        if absolute:
            line = next(node for node in actual_root.iter() if node.tag.endswith('}line'))
            css = line.attrib.pop('style')
            assert re.fullmatch(r'marker-end:\s*url\(["\']?about:blank#head["\']?\);?', css)
        assert observer.svg_signature(original_root) == observer.svg_signature(actual_root)
        for phase in ('before', 'after'):
            observer.validate_height_observation(row[phase + 'Geometry'], documents[phase], name + ' ' + phase)
        if clear:
            assert row['applied'] is expected
            checked = verifier.validate_message_shift_geometry(row, documents['before'], documents['after'], name)
            assert row['independentShift'] == checked
            shifts = verifier.validate_message_dom_shift(documents['before'], documents['after'], name)
            nodes = list(ET.fromstring(documents['before']).iter())
            text = [''.join(nodes[index].itertext()) for index in shifts]
            assert text == row['changedText'] == (['persisted'] if expected else [])
            if not post_guard:
                changed_rows += len(shifts)
        else:
            assert (row['measurement'] is not None) is expected
            assert row['applied'] is False and row['idempotent'] is None
            assert row['unchanged'] is True and documents['before'] == documents['after']
        if row['measurement'] is not None:
            markers = independent_marker_envelopes(row['beforeGeometry']['shapes'], row['beforeGeometry']['markers'])
            assert row['independentMarkers'] == markers
            inspector.validate_measurement({**deepcopy(row), **documents}, markers, stroke_padding)
            accepted += 1
        else:
            refused += 1
    assert record['pageErrors'] == record['externalRequests'] == record['failures'] == []
    assert record['passed'] is True
    assert changed_rows == 1
    assert accepted == (21 if engine == 'chromium' else 24)
    assert refused == (10 if engine == 'chromium' else 7)
    assert post_write_rollbacks == (2 if engine == 'chromium' else 0)
    assert len(requests) == 31
    return dict(engine=engine, cases=len(requests), measured=accepted, refused=refused,
                changedRows=changed_rows, onlyChangedMessage='persisted',
                postWriteRollbacks=post_write_rollbacks,
                unsupportedCssPathControls=2 if engine == 'webkit' else 0,
                immutableReference=inspector.REFERENCE_RELEASE,
                referenceCoreSHA256=inspector.REFERENCE_CORE,
                receiptSHA256=digest(path), independentlyRebuiltProbe=True)
