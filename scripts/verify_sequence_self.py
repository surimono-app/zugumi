"""Independent SVG/source/geometry checks for the RC27 self-message receipts."""
from hashlib import sha256
from importlib import import_module
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from browser_env import ROOT
from verify_rc24 import (canonical_svg_signature, compare_sequence_semantics,
                        contained_file, digest, require, svg_signature,
                        validate_height_observation, validate_receipt)

BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
RELEASE = '0.1.0-rc.27'
SOURCES = {
    'self-message': 'fixtures/sequence-height-cases/seq-height-self-message.mmd',
    'self-markers': 'fixtures/sequence-recovery-cases/seq-height-self-markers.mmd',
    'active-short': 'fixtures/sequence-self-cases/seq-self-active-short.mmd',
    'active-markers': 'fixtures/sequence-self-cases/seq-self-active-markers.mmd',
    'tight-control': 'fixtures/sequence-self-cases/seq-self-tight-control.mmd',
}
REFUSALS = (
    'source-body', 'source-endpoint', 'source-order', 'source-arrow',
    'source-frame-kind', 'source-frame-condition', 'source-branch',
    'source-inline-activation', 'source-message-break', 'wrong-message-id',
    'duplicate-message-id', 'wrong-frame-id', 'wrong-frame-label',
    'unknown-curve', 'displaced-activation', 'unknown-marker',
    'swapped-marker-kind', 'marker-viewbox', 'foreign-object',
    'nonuniform-label', 'nonfinite-coordinate', 'nonfinite-y', 'measurement-failure',
    'matrix-failure', 'late-measurement-rollback', 'late-write-rollback',
)
FAULTS = ('measurement-failure', 'matrix-failure', 'late-measurement-rollback', 'late-write-rollback')
N = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
MESSAGE = re.compile(r'^([A-Za-z_][\w-]*?)\s*(-->>|->>|-->|->|--x|-x|--\)|-\))\s*([A-Za-z_][\w-]*)\s*:\s*(\S.*)$')
tag = lambda node: node.tag.rsplit('}', 1)[-1]
has = lambda node, cls: cls in node.get('class', '').split()
compact = lambda text: re.sub(r'[\s\u200b]', '', text)


def saved_svg(base, reference, label):
    path = contained_file(Path(base), reference['svgFile'], label)
    require(digest(path) == reference['svgSHA256'], label + ': actual saved SVG hash')
    return path.read_text()


def message_rows(raw):
    root = ET.fromstring(raw); result = []
    parents = {child: parent for parent in root.iter() for child in parent}
    for event in root.iter():
        if event.get('data-et') != 'message': continue
        siblings = list(parents[event]); index = siblings.index(event) - 1; labels = []
        while index >= 0 and has(siblings[index], 'messageText'):
            labels.insert(0, siblings[index]); index -= 1
        for number, node in enumerate(labels):
            result.append(dict(id=event.get('data-id'), **{'from': event.get('data-from')},
                               to=event.get('data-to'), row=number, text=''.join(node.itertext()), x=node.get('x')))
    return result


def inspector(name):
    if str(ROOT / 'tests') not in sys.path:
        sys.path.insert(0, str(ROOT / 'tests'))
    return import_module(name)


def source_contract(raw, source, label):
    """Read the manuscript independently and bind every event and frame."""
    root = ET.fromstring(raw)
    lines = [line.strip() for line in source.splitlines() if line.strip() and not line.strip().startswith('%%')]
    require(lines.pop(0) == 'sequenceDiagram', label + ': source diagram')
    actors, events, frames, stack, active = [], [], [], [], {}
    statements = []
    for line in lines:
        actor = re.fullmatch(r'participant\s+([A-Za-z_][\w-]*)(?:\s+as\s+.+)?', line)
        if actor: actors.append(actor[1])
        else: statements.append(line)
    for number, line in enumerate(statements):
        message = MESSAGE.fullmatch(line)
        if message:
            sender, arrow, receiver, text = message.groups()
            events.append(dict(id=f'i{number}', sender=sender, receiver=receiver, arrow=arrow, text=text,
                               active=active.get(sender, 0), frames=[(frame, len(frame['conditions']) - 1) for frame in stack]))
        elif line.startswith(('activate ', 'deactivate ')):
            action, actor = line.split()
            active[actor] = active.get(actor, 0) + (1 if action == 'activate' else -1)
        elif line == 'end':
            require(bool(stack), label + ': unbalanced source frame')
            stack.pop()['id'] = f'i{number}'
        elif (opening := re.fullmatch(r'(alt|opt|loop|par|critical|break)\s+(.+)', line)):
            frame = dict(kind=opening[1], conditions=[opening[2]], id=None)
            frames.append(frame); stack.append(frame)
        elif (branch := re.fullmatch(r'(else|and|option)(?:\s+(.*))?', line)):
            require(bool(stack), label + ': source branch without frame')
            stack[-1]['conditions'].append(branch[2] or '')
        else:
            raise ValueError(label + ': unsupported independent source statement ' + line)
    require(not stack and all(value == 0 for value in active.values()), label + ': incomplete source')
    actual_actors = [node.get('data-id') or node.get('name') for node in root.iter() if tag(node) == 'line' and has(node, 'actor-line')]
    require(set(actual_actors) == set(actors) and len(actual_actors) == len(actors), label + ': participant identity inventory')
    actual = [node for node in root.iter() if node.get('data-et') == 'message']
    parents = {child: parent for parent in root.iter() for child in parent}
    bindings = {}
    require(len(actual) == len(events), label + ': event inventory')
    for expected, event in zip(events, actual):
        require((event.get('data-id'), event.get('data-from'), event.get('data-to')) ==
                (expected['id'], expected['sender'], expected['receiver']), label + ': source event identity/order/endpoints')
        siblings = list(parents[event]); index = siblings.index(event) - 1; rows = []
        while index >= 0 and has(siblings[index], 'messageText'):
            rows.insert(0, siblings[index]); index -= 1
        require(rows and compact(''.join(''.join(node.itertext()) for node in rows)) == compact(expected['text']), label + ': source message text')
        require(has(event, 'messageLine1' if expected['arrow'].startswith('--') else 'messageLine0'), label + ': source message dash class')
        if expected['sender'] == expected['receiver']:
            require(tag(event) == 'path' and re.fullmatch(r'M\s+[^MC]+\s+C\s+[^MC]+', event.get('d', '')), label + ': known self curve')
            points = [float(value) for value in re.findall(N, event.get('d'))]
            require(len(points) == 8 and points[0] == points[6] and points[1] < points[7]
                    and points[2] == points[4] > points[0] and points[3] <= points[1] and points[5] >= points[7], label + ': self curve geometry')
            reference = event.get('marker-end')
            marker = next((node for node in root.iter() if tag(node) == 'marker' and reference == 'url(#' + node.get('id') + ')'), None)
            kind = re.sub(r'^--?', '', expected['arrow'])
            if kind == '>': require(marker is None and reference in (None, 'none'), label + ': markerless source')
            else:
                require(marker is not None and len(marker) == 1 and tag(marker[0]) == 'path', label + ': self marker definition')
                known = {'>>': 'M -1 0 L 10 5 L 0 10 z', 'x': 'M 1 2 L 6 7 M 6 2 L 1 7', ')': 'M 18 7 L 9 13 L 14 7 L 9 1 z'}
                tokenize = lambda value: tuple(float(token) if re.fullmatch(N, token) else token.upper()
                                              for token in re.findall(r'[MLZz]|' + N, value))
                require(tokenize(marker[0].get('d', '')) == tokenize(known[kind]), label + ': source arrow kind')
        for row in rows: bindings[row] = (expected, event)
    all_rows = [node for node in root.iter() if tag(node) == 'text' and has(node, 'messageText')]
    require(set(bindings) == set(all_rows), label + ': no unowned message text')
    groups = [node for node in root.iter() if node.get('data-et') == 'control-structure']
    require(len(groups) == len(frames) and {node.get('data-id') for node in groups} == {frame['id'] for frame in frames}, label + ': source frame identity')
    for frame in frames:
        group = next(node for node in groups if node.get('data-id') == frame['id'])
        titles = [node for node in group.iter() if has(node, 'labelText')]
        conditions = [node for node in group.iter() if has(node, 'loopText') or has(node, 'sectionTitle')]
        wanted = ''.join('[' + re.sub(r'<br\s*/?\s*>', '', text, flags=re.I) + ']' for text in frame['conditions'])
        require(len(titles) == 1 and ''.join(titles[0].itertext()) == frame['kind'] and compact(''.join(''.join(node.itertext()) for node in conditions)) == compact(wanted), label + ': source frame/branch headings')
    return root, bindings, actors


def pad(item, smooth=False):
    style = item['style']; stroke = 0 if style['stroke'] == 'none' else float(style['strokeWidth'].removesuffix('px'))
    joined = item['tag'] in ('path', 'polygon', 'polyline', 'text') and not smooth
    factor = float(style['strokeMiterlimit']) if joined and style['strokeLinejoin'] == 'miter' else 1
    diagonal = item['tag'] in ('path', 'polyline', 'text') or (item['tag'] == 'line' and item['localBox']['width'] and item['localBox']['height'])
    if diagonal and style['strokeLinecap'] == 'square': factor = max(factor, math.sqrt(2))
    return stroke * factor / 2


def validate_self_geometry(before, after, bg, ag, source, label, *, applied=True, normalize_ids=False):
    old_root, old_shapes = validate_height_observation(bg, before, label + ' before', numeric=applied)
    new_root, new_shapes = validate_height_observation(ag, after, label + ' after', numeric=applied)
    if not applied:
        require(before == after, label + ': refusal changed SVG bytes')
        return dict(changedRows=0, independentPaintPairs=0)
    root, bindings, actors = source_contract(before, source, label)
    own_nodes = list(root.iter()); old_nodes = list(old_root.iter()); new_nodes = list(new_root.iter())
    require(len(old_nodes) == len(new_nodes) == len(own_nodes), label + ': complete DOM inventory')
    positions = {node: index for index, node in enumerate(own_nodes)}
    index_by_old = {node: index for index, node in enumerate(old_shapes)}
    changed = {}
    for node, (expected, event) in bindings.items():
        position = positions[node]; old, new = old_nodes[position], new_nodes[position]
        if old.get('x') == new.get('x'): continue
        require(expected['sender'] == expected['receiver'], label + ': a non-self row moved')
        dx = float(new.get('x')) - float(old.get('x'))
        require(math.isfinite(dx) and dx > 0, label + ': self row did not move right')
        changed[index_by_old[old]] = (dx, expected, old_nodes[positions[event]])
        new.set('x', old.get('x'))
    signature = canonical_svg_signature if normalize_ids else lambda value: svg_signature(ET.fromstring(value))
    require(signature(before) == signature(ET.tostring(new_root, encoding='unicode')), label + ': changed more than self X')
    require(changed, label + ': accepted transformation made no self movement')
    for index, (old, new) in enumerate(zip(bg['shapes'], ag['shapes'])):
        require(old['style'] == new['style'] and old['matrix'] == new['matrix'], label + ': font/paint/transform changed')
        dx = changed.get(index, (0,))[0]
        for field in ('localBox', 'box'):
            scale = old['matrix']['a'] if field == 'box' else 1
            require(all(abs(new[field][key] - old[field][key] - (dx * scale if key == 'x' else 0)) < .04 for key in ('x', 'y', 'width', 'height')), label + ': unexpected geometry change')
    def ink(item):
        style, box, matrix = item['style'], item['box'], item['matrix']
        if style['display'] == 'none' or style['visibility'] == 'hidden' or float(style['opacity']) == 0 or (style['fill'] == 'none' and style['stroke'] == 'none'): return None
        attrs = item['attributes']
        smooth = item['tag'] == 'path' and attrs.get('data-et') == 'message' and attrs.get('data-from') == attrs.get('data-to')
        spread = pad(item, smooth) * matrix['a']
        return dict(left=box['x'] - spread, right=box['x'] + box['width'] + spread,
                    top=box['y'] - spread, bottom=box['y'] + box['height'] + spread)
    boxes = [ink(item) for item in ag['shapes']]
    markers = {item['attributes']['id']: item for item in ag['markers']}; marker_boxes = []
    for item in ag['shapes']:
        attrs, m = item['attributes'], item['matrix']
        for side in ('marker-start', 'marker-end'):
            reference = attrs.get(side)
            if reference in (None, 'none'): continue
            match = re.fullmatch(r'url\(#([^\s)]+)\)', reference)
            require(match and match[1] in markers, label + ': unresolved observed marker')
            marker = markers[match[1]]; ma = marker['attributes']
            multiplier = 1 if ma.get('markerUnits', 'strokeWidth') == 'userSpaceOnUse' else float(item['style']['strokeWidth'].removesuffix('px'))
            if item['tag'] == 'line':
                x = float(attrs['x1' if side == 'marker-start' else 'x2']); y = float(attrs['y1' if side == 'marker-start' else 'y2'])
                direction = 1 if float(attrs['x2']) > float(attrs['x1']) else -1
                if side == 'marker-start' and ma.get('orient') == 'auto-start-reverse': direction *= -1
            else:
                values = [float(v) for v in re.findall(N, attrs['d'])]; x, y = values[:2] if side == 'marker-start' else values[-2:]
                direction = None
            for child in marker['children']:
                b = child['localBox']; spread = pad(child)
                left, right = b['x'] - spread - float(ma['refX']), b['x'] + b['width'] + spread - float(ma['refX'])
                top, bottom = b['y'] - spread - float(ma['refY']), b['y'] + b['height'] + spread - float(ma['refY'])
                if direction is None:
                    radius = math.hypot(max(abs(left), abs(right)), max(abs(top), abs(bottom))) * multiplier * m['a']
                    center_x, center_y = x * m['a'] + m['e'], y * m['d'] + m['f']
                    marker_boxes.append(dict(left=center_x-radius, right=center_x+radius, top=center_y-radius, bottom=center_y+radius))
                else:
                    xs = [(x + direction * v * multiplier) * m['a'] + m['e'] for v in (left, right)]
                    ys = [(y + direction * v * multiplier) * m['d'] + m['f'] for v in (top, bottom)]
                    marker_boxes.append(dict(left=min(xs), right=max(xs), top=min(ys), bottom=max(ys)))
    actor_boxes = {item['attributes'].get('data-id'): item['box'] for item in ag['shapes'] if 'actor-line' in item['attributes'].get('class', '').split()}
    require(sorted(actor_boxes, key=lambda actor: actor_boxes[actor]['x']) == actors, label + ': source participant order')
    event_shapes = {item['attributes'].get('data-id'): item for item in ag['shapes'] if item['attributes'].get('data-et') == 'message'}
    checked = 0
    for index, (_, expected, event) in changed.items():
        bounds = boxes[index]; shape = event_shapes[event.get('data-id')]; points = [float(v) for v in re.findall(N, event.get('d'))]
        origin = points[0] * shape['matrix']['a'] + shape['matrix']['e']
        right = actor_boxes[actors[actors.index(expected['sender']) + 1]]['x'] if actors.index(expected['sender']) + 1 < len(actors) else math.inf
        require(bounds['left'] >= origin + 2 - .04 and bounds['right'] <= right - 2 + .04 and
                (bounds['left'] + bounds['right']) / 2 <= shape['box']['x'] + shape['box']['width'] + .04, label + ': moved self text left its own curve lane')
        for frame, branch in expected['frames']:
            group = next(node for node in old_root.iter() if node.get('data-et') == 'control-structure' and node.get('data-id') == frame['id'])
            frame_lines = [ag['shapes'][index_by_old[node]]['box'] for node in group.iter() if has(node, 'loopLine')]
            horizontal = sorted([b for b in frame_lines if b['height'] == 0], key=lambda b: b['y'])
            require(bounds['left'] >= min(b['x'] for b in frame_lines) and bounds['right'] <= max(b['x']+b['width'] for b in frame_lines)
                    and bounds['top'] >= horizontal[branch]['y'] and bounds['bottom'] <= horizontal[branch+1]['y'], label + ': source frame/branch membership changed')
        for other, obstacle in list(enumerate(boxes)) + [(None, box) for box in marker_boxes]:
            if other == index or obstacle is None or (other is not None and old_shapes[other].get('data-zg-role') == 'paper'): continue
            separated = bounds['right'] + 2 <= obstacle['left'] + .04 or bounds['left'] - 2 >= obstacle['right'] - .04 or bounds['bottom'] + 2 <= obstacle['top'] + .04 or bounds['top'] - 2 >= obstacle['bottom'] - .04
            require(separated, label + ': moved self text has insufficient independent ink clearance')
            checked += 1
    compare_sequence_semantics(before, after, label)
    return dict(changedRows=len(changed), independentPaintPairs=checked,
                onlySelfXChanged=True, sourceEventsAndFramesPreserved=True)


def validate_mutation(original, original_source, before, row, name):
    root = ET.fromstring(original); nodes = list(root.iter()); source = original_source
    events = [node for node in nodes if node.get('data-et') == 'message']; selfs = [node for node in events if node.get('data-from') == node.get('data-to')]
    message = selfs[0]; parent = next(node for node in nodes if message in list(node)); first = list(parent)[list(parent).index(message)-1]
    marker = next(node for node in nodes if tag(node) == 'marker' and message.get('marker-end') == 'url(#' + node.get('id') + ')')
    replacements = {
        'source-body': ('P1->>P1: inspect', 'P1->>P1: changed'),
        'source-endpoint': ('P1->>P1: inspect', 'P1->>P2: inspect'),
        'source-order': ('P1->>P1: inspect\nP1-->>P1: inspected', 'P1-->>P1: inspected\nP1->>P1: inspect'),
        'source-arrow': ('P1->>P1: inspect', 'P1-xP1: inspect'),
        'source-frame-kind': ('loop OrderService', 'opt OrderService'),
        'source-frame-condition': ('OrderService is active', 'OtherService is active'),
        'source-branch': ('XMLParserReady is valid', 'OtherBranch is valid'),
        'source-inline-activation': ('P1->>P1: inspect', 'P1->>+P1: inspect'),
        'source-message-break': (': inspect\n', ': inspect<br/>again\n'),
    }
    if name in replacements: source = source.replace(*replacements[name], 1)
    elif name == 'wrong-message-id': message.set('data-id', 'i99')
    elif name == 'duplicate-message-id': selfs[1].set('data-id', message.get('data-id'))
    elif name == 'wrong-frame-id': next(n for n in nodes if n.get('data-et') == 'control-structure').set('data-id', 'i99')
    elif name == 'wrong-frame-label':
        title = next(n for n in nodes if has(n, 'labelText'))
        for child in list(title): title.remove(child)
        title.text = 'wrong'
    elif name == 'unknown-curve': message.set('d', message.get('d') + ' L 0 0')
    elif name == 'displaced-activation':
        active = next(n for n in nodes if n.get('class', '').startswith('activation'))
        active.set('x', format(float(active.get('x')) - 7, '.15g'))
    elif name == 'unknown-marker': message.set('marker-end', 'url(#missing-proof-marker)')
    elif name == 'swapped-marker-kind': marker[0].set('d', 'M 1,2 L 6,7 M 6,2 L 1,7')
    elif name == 'marker-viewbox': marker.set('viewBox', '0 0 12 12')
    elif name == 'foreign-object': root.append(ET.Element('{http://www.w3.org/2000/svg}foreignObject', {'width': '20', 'height': '20'}))
    elif name == 'nonuniform-label': first.set('transform', 'scale(1,0.9)')
    elif name == 'nonfinite-coordinate': first.set('x', 'NaN')
    elif name == 'nonfinite-y': first.set('y', 'Infinity')
    if name == 'displaced-activation':
        target = next(n for n in ET.fromstring(before).iter() if n.get('class', '').startswith('activation'))
        require(abs(float(active.get('x')) - float(target.get('x'))) < .0000001, name + ': activation mutation')
        active.set('x', target.get('x'))
    require(row['source'] == source and row['originalSource'] == original_source and svg_signature(root) == svg_signature(ET.fromstring(before)), name + ': actual controlled input')


def validate_self_controls(path, core=None):
    path = Path(path); record = json.loads(path.read_text()); test = inspector('inspect_sequence_self_controls')
    core = core or digest(ROOT / 'dist/zugumi.js'); engine = record['environment']['engine']
    validate_receipt(record, core, engine, 'self direct controls', strict=True, before=BASE_CORE)
    require(record['kind'] == 'sequence-self-direct-controls' and record['release'] == RELEASE and record['baselineRelease'] == '0.1.0-rc.26' and record['passed'] and not record['failures'], 'self: release and pass')
    require(test.SOURCES == SOURCES and test.REFUSALS == REFUSALS and test.FAULTS == FAULTS, 'self: independent control inventory')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_self_controls.py') and record['helperSHA256'] == {name: digest(ROOT / name) for name in test.HELPERS}
            and record['measurementSHA256'] == sha256((test.MEASURE + '\n' + test.PROBE).encode()).hexdigest(), 'self: actual producer and helpers')
    probe = contained_file(path.parent, record['probeFile'], 'self probe')
    require(digest(probe) == record['probeSHA256'], 'self: actual probe bytes')
    with TemporaryDirectory(prefix='zugumi-self-probe-') as directory:
        rebuilt = Path(directory) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_self_clearance.ts'), '--target=browser', '--format=iife', '--outfile=' + str(rebuilt)], cwd=ROOT, check=True, capture_output=True)
        require(rebuilt.read_bytes() == probe.read_bytes(), 'self: current source reproduces probe')
    expected = {f'{name}-{paper}': (f'{name}-{paper}', name != 'tight-control') for name in SOURCES for paper in ('A4', 'A5')}
    expected.update({name: ('self-message-A4', False) for name in REFUSALS})
    require(set(record['input']) == {f'{name}-{paper}' for name in SOURCES for paper in ('A4', 'A5')} and set(record['cases']) == set(expected), 'self: exact input and case inventory')
    originals = {}
    for key, item in record['input'].items():
        relative = SOURCES[key.rsplit('-', 1)[0]]
        require(item['sourceFile'] == relative and item['sourceSHA256'] == digest(ROOT / relative) and item['sdk']['sourcePreserved'], key + ': baseline input bytes')
        originals[key] = ((ROOT / relative).read_text(), saved_svg(path.parent, item, key))
    checked = {}
    for name, (source_id, accepted) in expected.items():
        row = record['cases'][name]
        require(row['inputSource'] == source_id and row['alteration'] == name and row['applied'] is accepted and row['mutated'] is (name in REFUSALS) and row['trips'] == (1 if name in FAULTS else 0), name + ': exact control outcome')
        drawings = {}
        for phase in ('before', 'after'):
            drawings[phase] = saved_svg(path.parent, row[phase], name + ' ' + phase)
        source, original = originals[source_id]
        validate_mutation(original, source, drawings['before'], row, name)
        old_rows, new_rows = message_rows(drawings['before']), message_rows(drawings['after'])
        require(row['beforeRows'] == old_rows and row['afterRows'] == new_rows and len(old_rows) == len(new_rows)
                and row['moves'] == [new for old, new in zip(old_rows, new_rows) if old['x'] != new['x']], name + ': actual message/movement inventory')
        checked[name] = validate_self_geometry(drawings['before'], drawings['after'], row['beforeGeometry'], row['afterGeometry'], source, name, applied=accepted)
        if accepted:
            count = 4 if name.startswith('active-markers') else 2 if name.endswith('A4') else 1
            texts = ['cancel', 'canceled', 'retry', 'retried'] if name.startswith('active-markers') else ['inspect', 'inspected'] if name.endswith('A4') else ['inspect']
            require(checked[name]['changedRows'] == count and [move['text'] for move in row['moves']] == texts and row['onlySelfXChanged'] and row['idempotent'] is True and not row['unchanged'], name + ': exact accepted movement')
        else: require(row['unchanged'] and row['idempotent'] is None and not row['moves'], name + ': refusal and rollback')
    require(record['accepted'] == 8 and record['refused'] == 28, 'self: actual admission totals')
    return dict(conditions=36, applied=8, refused=28, injectedFailures=4, independentGeometry=checked, recordSHA256=digest(path))


def validate_self_themes(path, core=None):
    path = Path(path); record = json.loads(path.read_text()); test = inspector('inspect_sequence_self_themes')
    themes = inspector('inspect_sequence_message_themes')
    core = core or digest(ROOT / 'dist/zugumi.js'); engine = record['environment']['engine']
    validate_receipt(record, core, engine, 'self theme contract', strict=True, before=BASE_CORE)
    require(record['kind'] == 'sequence-self-theme-contract' and record['release'] == RELEASE and record['baselineRelease'] == '0.1.0-rc.26', 'self themes: release')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_self_themes.py') and record['helperSHA256'] == {name: digest(ROOT / name) for name in test.HELPERS}
            and record['measurementSHA256'] == sha256(test.RENDER.encode()).hexdigest(), 'self themes: producer and helpers')
    require(record['sourceFile'] == test.SOURCE_PATH and record['sourceSHA256'] == digest(ROOT / test.SOURCE_PATH) and record['externalThemeFile'] == test.EXTERNAL_THEME_PATH and record['externalThemeSHA256'] == digest(ROOT / test.EXTERNAL_THEME_PATH), 'self themes: manuscript and external theme bytes')
    source = (ROOT / test.SOURCE_PATH).read_text()
    specs = {row['id']: row for row in test.requests()}
    require(len(specs) == 64 and set(record['cases']) == set(specs), 'self themes: full 8-theme matrix')
    changed, preserved, declined = {}, 0, 0
    for key, spec in specs.items():
        pair = record['cases'][key]; require(pair['specification'] == spec, key + ': specification')
        before, after = pair['before'], pair['after']; protected = spec['fit'] == 'fixed' or spec['paddingPt'] is not None
        for row in (before, after):
            request = row['request']
            require(row['sourcePreserved'] and request['mode'] == 'proof' and request['allowThemeDifferences'] == [] and request['allowFontFallback'] is False and request['allowOverflow'] is False
                    and request['paper'] == spec['paper'] and request['paperFit'] == spec['fit'] and request['appearance'] == (None if spec['paddingPt'] is None else {'paddingPt': spec['paddingPt']}), key + ': strict request')
        require(before['version'] == '0.1.0-rc.26' and after['version'] == RELEASE and before['requestedTheme'] == after['requestedTheme'] and before['theme'] == after['theme'], key + ': exact renderer/theme')
        require(before['ok'] is (spec['fit'] == 'auto') and after['ok'] is (spec['fit'] == 'auto'), key + ': independently declared proof drawing/refusal policy')
        if not before['ok'] or not after['ok']:
            require(not before['ok'] and not after['ok'] and before['diagnostics'] == after['diagnostics'] and before['diagnostics'] and all(item['code'] == 'paper.overflow' for item in before['diagnostics']) and 'svgFile' not in before and 'svgFile' not in after, key + ': preserved proof refusal')
            declined += 1; continue
        raw = {}
        for phase, row in (('before', before), ('after', after)):
            raw[phase] = saved_svg(path.parent, row, key + ' ' + phase)
            validate_height_observation(row['geometryObservation'], raw[phase], key + ' ' + phase)
            require(row['fits'] and not row['diagnostics'], key + ': strict proof drawing')
            require({item['color'] for item in row['appearance']['text']} == {themes.rgb(row['theme']['colors']['ink'])} and
                    {item['color'] for item in row['appearance']['rules']} == {themes.rgb(row['theme']['colors']['rule'])}, key + ': exact required theme inks')
        for field in ('fonts', 'appearance', 'placement', 'viewBox', 'events', 'frames'):
            require(before[field] == after[field], key + ': preserved ' + field)
        if protected:
            require(canonical_svg_signature(raw['before']) == canonical_svg_signature(raw['after']), key + ': fixed/padding drawing changed')
            preserved += 1
        else:
            changed[key] = validate_self_geometry(raw['before'], raw['after'], before['geometryObservation'], after['geometryObservation'], source, key, normalize_ids=True)
            require(changed[key]['changedRows'] == (2 if spec['paper'] == 'A4' or spec['theme'] == 'benigara' else 1), key + ': independently declared self movement count')
    require(len(changed) == 16 and preserved == 16 and declined == 32, 'self themes: exact improvement/protected/refusal totals')
    return dict(conditions=64, automaticChanged=len(changed), protectedDrawings=preserved, preservedRefusals=declined, changedRows={key: value['changedRows'] for key, value in changed.items()}, recordSHA256=digest(path))
