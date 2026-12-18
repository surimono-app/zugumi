"""Independently bind upper-continuation receipts to their saved SVGs.

The browser's finite glyph boxes remain measured inputs. This reader checks their
complete source inventories and SVG-bound geometry, while rebuilding rectangles,
paths, relationships, type scales and conservative ink clearance from XML. It
never treats a runtime layout flag as proof of a fitting or source-preserving SVG.
"""
from copy import deepcopy
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from er_plain_branch_receipts import validate_saved_plain_branch_geometry
from er_staggered_branch_receipts import _inherited, _matrix, _numbers, _points, _rectangle, _segment_hits, _stroke, finite
from rc37_receipts import same_json
from rc39_receipts import same_geometry
from rc40_er_receipts import records_equal
from rc40_er_saved import validate_saved_er_phase
from rc40_er_source import classes, source_records, tag
from rc40_receipt_common import file_reader, saved_dimensions

POLICY = "staggered-continuation"
MARK = "data-zg-er-staggered-continuation"
TARGET = "fixtures/rc33-er-cases/four-table-unbroken-control.mmd"
LOWER = "fixtures/rc41-er-cases/lower-continuation-control.mmd"
BASELINE_CORE = "a154852bfff740a615efaf53291e77acec2057dfd9d250204b81d63b5f16ef3d"
BASELINE_MODULE = "3cc30daa268edc55043286c8af869dfa9ad7be02f092ae1144b18275e374595c"
BASELINE_SOURCE = "5217d5c3ca6ae482d3d95a35e493c04549756190"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
CONTROL_NAMES = {
    "positive-10", "source-empty", "source-type", "source-name", "source-key", "source-comment",
    "source-relation", "source-cardinality", "source-caption", "source-direction", "duplicate-entity",
    "unknown-child", "unknown-route", "unknown-marker", "duplicate-node-id", "duplicate-relation-id", "heavy-rule",
    "node-opacity", "outer-opacity", "node-visibility", "outer-display", "body-tspan-stroke", "caption-tspan-stroke",
    "height-limit", "width-limit", "invalid-paper", "late-route-throw", "late-measurement-throw", "namespace-rollback",
    "late-route-geometry", "late-node-geometry", "late-row-geometry", "late-marker-paint", "late-text",
    "late-caption", "late-final-identity", "tied-children", "nonfinite-child", "lower-continuation",
    "source-extra-relation", "parent-opacity", "late-endpoint-shift", "late-interior-write", "unsupported-scale",
    "relationship-fill",
}
FAULT_CONTROLS = {name for name in CONTROL_NAMES if name.startswith("late-")} | {"namespace-rollback"}


def continuation_conditions():
    """Declare the complete request matrix independently of the producer."""
    base = dict(fit="auto", orientation="preserve", erRankPolicy=POLICY)
    result = {f"{role}-{paper}-{floor}": (path, dict(base, paper=paper, minFontSizePt=floor),
              "apply" if (role, paper, floor) == ("upper", "A5", 10) else "observe" if role == "upper" else "retain")
              for role, path in (("upper", TARGET), ("lower", LOWER))
              for paper in ("A4", "A5") for floor in (8, 9, 10)}
    for name, changes in (
        ("fixed", dict(fit="fixed")), ("separate", dict(erRankPolicy="separate")),
        ("existing-staggered", dict(erRankPolicy="staggered")), ("default", dict(erRankPolicy=None)),
        ("explicit-padding", dict(appearance={"paddingPt": 12})),
        ("required-padding", dict(theme={"schemaVersion": 1, "id": "continuation-padding", "version": "1",
            "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]})),
        ("scale-075", dict(plannedScale=.75)), ("scale-125", dict(plannedScale=1.25)),
        ("floor-12", dict(minFontSizePt=12)),
    ):
        request = dict(base, paper="A5", minFontSizePt=10)
        request.update(changes)
        if request.get("erRankPolicy") is None:
            del request["erRankPolicy"]
        result[name] = TARGET, request, "retain"
    for name, path in (
        ("comments", "fixtures/rc33-er-cases/four-table-comments.mmd"),
        ("authored-break", "fixtures/rc33-er-cases/four-table-authored-break-control.mmd"),
        ("three-tables", "fixtures/rc32-er-cases/branch-unbroken-control.mmd"),
        ("reversed", "fixtures/rc32-er-cases/branch-rl.mmd"),
        ("chain", "fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd"),
    ):
        result[name] = path, dict(base, paper="A5", minFontSizePt=10), "retain"
    return result


def continuation_roles(pair, require):
    tables, edges, direction = source_records(pair["source"], require)
    require(direction == "LR" and len(tables) == 4 and len(edges) == 3,
            "Four-table continuation source is outside the supported topology")
    outgoing = {name: [] for name in tables}
    incoming = {name: [] for name in tables}
    for a, b, *_ in edges:
        require(a != b and b not in outgoing[a], "Four-table continuation duplicates a relationship")
        outgoing[a].append(b)
        incoming[b].append(a)
    hubs = [name for name in tables if len(outgoing[name]) == 2 and not incoming[name]]
    require(len(hubs) == 1, "Four-table continuation hub is ambiguous")
    hub = hubs[0]
    previous = pair.get("control", {}).get("tables")
    require(isinstance(previous, list) and len(previous) == 4
            and {table.get("name") for table in previous} == set(tables),
            "Four-table original positions are missing")
    boxes = {table["name"]: table.get("box") for table in previous}
    require(all(isinstance(box, dict) and set(box) == {"x", "y", "width", "height"}
                and all(finite(v) for v in box.values()) and box["width"] > 0 and box["height"] > 0
                for box in boxes.values()), "Four-table original positions are nonfinite")
    upper, lower = sorted(outgoing[hub], key=lambda name: boxes[name]["y"])
    require(boxes[upper]["y"] + boxes[upper]["height"] < boxes[lower]["y"]
            and len(outgoing[upper]) == 1 and not outgoing[lower]
            and incoming[upper] == incoming[lower] == [hub],
            "Only the original disjoint upper branch may continue")
    terminal = outgoing[upper][0]
    require(terminal not in (hub, upper, lower) and not outgoing[terminal]
            and incoming[terminal] == [upper], "Four-table terminal identity is ambiguous")
    return hub, upper, lower, terminal


def validate_saved_continuation_geometry(root, row, pair, require):
    """Reconstruct table boxes and route ports from the delivered SVG itself."""
    validate_saved_plain_branch_geometry(root, row, require)
    audit = row.get("staggeredGeometry")
    require(isinstance(audit, dict) and same_geometry(audit, row.get("reopenedStaggeredGeometry")),
            "Four-table ER reopened geometry differs")
    require(audit.get("traversals") == [] and audit.get("tableContacts") == [],
            "Four-table ER independent geometry contains ink contacts")
    elements = list(root.iter())
    parents = {child: parent for parent in elements for child in parent}
    for element in elements:
        if element.get('style'):
            require(tag(element) == 'text' and re.fullmatch(r'\s*white-space\s*:\s*pre\s*!important\s*;?\s*', element.get('style')),
                    'Four-table saved paint contains an unmeasured inline style')
        require(all(element.get(field, 'none') == 'none' for field in ('clip-path', 'mask', 'filter'))
                and element.get('display') != 'none' and element.get('visibility') not in ('hidden', 'collapse'),
                'Four-table saved paint contains an unmeasured visibility or clipping operation')
        for field in ('opacity', 'fill-opacity', 'stroke-opacity'):
            require(element.get(field, '1') in ('1', '1.0'), 'Four-table saved paint contains unmeasured transparency')
    source_tables, edges, direction = source_records(pair["source"], require)
    require(direction == "LR" and len(source_tables) == 4 and len(edges) == 3,
            "Four-table ER target source differs")
    nodes = [element for element in elements if "node" in classes(element)]
    observed_nodes = audit.get("nodes")
    require(isinstance(observed_nodes, list) and len(observed_nodes) == len(nodes) == 4
            and {item.get("name") for item in observed_nodes} == set(source_tables),
            "Four-table ER measured table inventory differs")
    boxes, strokes = {}, {}
    for node in nodes:
        names = [child for child in node if {"label", "name"} <= classes(child)]
        require(len(names) == 1, "Four-table ER table name is not source-owned")
        name = "".join(names[0].itertext())
        outer = [child for child in node if "outer-path" in classes(child)]
        require(len(outer) == 1 and len(outer[0]) == 2 and all(tag(child) == "path" for child in outer[0]),
                "Four-table ER table boundary inventory differs")
        bounds = [_rectangle(path, parents, require) for path in outer[0]]
        require(same_geometry(bounds[0], bounds[1]), "Four-table ER fill and outline rectangles differ")
        boxes[name] = bounds[0]
        strokes[name] = max(_stroke(path, parents, require) for path in outer[0])
        measured = next(item for item in observed_nodes if item["name"] == name)
        require(measured.get("id") == node.get("id")
                and all(finite(measured.get(key)) and abs(measured[key] - value) <= .0001 for key, value in boxes[name].items())
                and finite(measured.get("stroke")) and abs(measured["stroke"] - strokes[name]) <= .0001,
                "Four-table ER table measurements differ from saved rectangles")
    hub, upper, lower, terminal = continuation_roles(pair, require)
    center = lambda name: (boxes[name]["left"] + boxes[name]["right"]) / 2
    require(center(hub) < min(center(upper), center(lower))
            and center(terminal) > max(center(upper), center(lower)),
            "Four-table ER center LR order changed")
    order = (terminal, upper, hub, lower)
    require(all(boxes[a]["bottom"] < boxes[b]["top"] for a, b in zip(order, order[1:])),
            "Four-table ER complete vertical bands are not disjoint")
    paths = [element for element in elements if tag(element) == "path" and "relationshipLine" in classes(element)]
    observed_paths = audit.get("paths")
    expected_ids = {f"id_entity-{a}-{list(source_tables).index(a)}_entity-{b}-{list(source_tables).index(b)}_{index}": (a, b)
                    for index, (a, b, *_rest) in enumerate(edges)}
    require(isinstance(observed_paths, list) and len(observed_paths) == len(paths) == 3
            and {item.get("id") for item in observed_paths} == set(expected_ids),
            "Four-table ER route measurement inventory differs")
    segments, endpoint_owners = [], []
    for path in paths:
        identity = path.get("data-id")
        require(identity in expected_ids, "Four-table ER relationship is not source-owned")
        require(_inherited(path, 'fill', parents, 'black') == 'none',
                'Four-table ER relationship has unmeasured closed fill ink')
        require(_stroke(path, parents, require) > 0, 'Four-table ER relationship has no visible stroke')
        start_name, end_name = expected_ids[identity]
        points, stroke = _points(path, parents, require), _stroke(path, parents, require)
        measured = next(item for item in observed_paths if item["id"] == identity)
        require(same_geometry(points, measured.get("points")) and finite(measured.get("stroke"))
                and abs(stroke - measured["stroke"]) <= .0001,
                "Four-table ER route measurement differs from its saved path")
        p, start, end = points, boxes[start_name], boxes[end_name]
        near = lambda a, b: abs(a - b) <= .0001
        require(near(p[0]["y"], p[1]["y"]) and near(p[1]["x"], p[2]["x"])
                and near(p[2]["y"], p[3]["y"]) and near(p[3]["x"], p[4]["x"])
                and near(p[4]["y"], p[5]["y"]) and p[1]["x"] > p[0]["x"]
                and p[3]["x"] < p[2]["x"] and p[5]["x"] > p[4]["x"],
                "Four-table ER side ports or outside route changed")
        require(start["right"] - .02 <= p[0]["x"] <= start["right"] + 24
                and end["left"] - 24 <= p[-1]["x"] <= end["left"] + .02
                and start["top"] < p[0]["y"] < start["bottom"]
                and end["top"] < p[-1]["y"] < end["bottom"],
                "Four-table ER endpoint moved away from its source-owned side")
        require((end["bottom"] < p[2]["y"] < start["top"]) if end_name != lower
                else (start["bottom"] < p[2]["y"] < end["top"]),
                "Four-table ER detour does not use the gap between its owned table bands")
        owners = []
        for point, owner in ((p[0], start_name), (p[-1], end_name)):
            nearest = sorted((math.hypot(max(box["left"] - point["x"], 0, point["x"] - box["right"]),
                max(box["top"] - point["y"], 0, point["y"] - box["bottom"])), name) for name, box in boxes.items())
            require(nearest[0][1] == owner and nearest[1][0] > nearest[0][0] + .5,
                    "Four-table ER endpoint ownership is ambiguous")
            owners.append(dict(owner=owner, distance=nearest[0][0], secondDistance=nearest[1][0]))
        endpoint_owners.append(dict(id=identity, owners=owners))
        for index, (a, b) in enumerate(zip(points, points[1:])):
            for name, box in boxes.items():
                if (index == 0 and name == start_name) or (index == 4 and name == end_name):
                    continue
                require(not _segment_hits(a, b, box, (strokes[name] + stroke) / 2 - .0001),
                        "Saved four-table ER route crosses a table")
            segments.append((identity, a, b, stroke))
    for index, (identity, a, b, stroke) in enumerate(segments):
        for other, c, d, other_stroke in segments[index + 1:]:
            if other == identity:
                continue
            box = dict(left=min(c["x"], d["x"]), right=max(c["x"], d["x"]),
                       top=min(c["y"], d["y"]), bottom=max(c["y"], d["y"]))
            require(not _segment_hits(a, b, box, (stroke + other_stroke) / 2),
                    "Saved four-table ER relationships cross")
    viewport = _numbers(root.get("viewBox"), 4, require)
    require(same_geometry(dict(zip(("x", "y", "width", "height"), viewport)), audit.get("viewBox")),
            "Four-table ER measured viewport differs from saved SVG")
    require(same_geometry(endpoint_owners, audit.get("endpointOwners")),
            "Four-table ER observed endpoint ownership differs from saved routes")
    ink = [{key: value + (strokes[name] / 2 if key in ("right", "bottom") else -strokes[name] / 2)
            for key, value in box.items()} for name, box in boxes.items()]
    ink.extend(dict(left=min(a["x"], b["x"]) - stroke / 2, right=max(a["x"], b["x"]) + stroke / 2,
                    top=min(a["y"], b["y"]) - stroke / 2, bottom=max(a["y"], b["y"]) + stroke / 2)
               for _identity, a, b, stroke in segments)
    for box in [item.get("box") for item in row.get("captions", [])] + [
            part.get("box") for marker in row.get("visibility", {}).get("markers", []) for part in marker.get("parts", [])]:
        require(isinstance(box, dict) and set(box) == {"x", "y", "width", "height"}
                and all(finite(value) for value in box.values()) and box["width"] > 0 and box["height"] > 0,
                "Four-table ER painted bounds are incomplete")
        ink.append(dict(left=box["x"], right=box["x"] + box["width"], top=box["y"], bottom=box["y"] + box["height"]))
    factor = .75 * pair["request"].get("plannedScale", 1)
    require(finite(factor) and factor > 0 and all(min(box["left"] - viewport[0], box["top"] - viewport[1],
                viewport[0] + viewport[2] - box["right"], viewport[1] + viewport[3] - box["bottom"]) * factor >= 1.98
            for box in ink), "Four-table ER visible ink lost its physical outside clearance")



def _expected_route_owners(pair, require):
    tables, edges, _ = source_records(pair['source'], require)
    return {f'id_entity-{a}-{list(tables).index(a)}_entity-{b}-{list(tables).index(b)}_{index}': (a, b)
            for index, (a, b, *_rest) in enumerate(edges)}


def _effective_paint(element, parents, require):
    """Read supported presentation attributes without trusting paint receipts."""
    chain, current = [], element
    while current is not None:
        chain.append(current)
        current = parents.get(current)
    require(all(not el.get('style') for el in chain), 'Four-table paint ancestry has unsupported inline CSS')
    require(all(el.get('display') != 'none' and el.get('visibility') not in ('hidden', 'collapse')
                and all(el.get(field, 'none') == 'none' for field in ('clip-path', 'mask', 'filter'))
                for el in chain), 'Four-table source paint has unmeasured visibility or clipping')
    numeric = {'stroke-width': 1, 'stroke-miterlimit': 4, 'stroke-dashoffset': 0,
               'fill-opacity': 1, 'stroke-opacity': 1}
    result = {}
    for field, default in numeric.items():
        raw = _inherited(element, field, parents, str(default))
        match = re.fullmatch('(' + NUMBER + r')(?:px)?', raw)
        require(match is not None and finite(float(match[1])), 'Four-table saved paint value is nonfinite or unsupported')
        result[field] = float(match[1])
    for field, default in {'fill': 'black', 'stroke': 'none', 'stroke-linecap': 'butt',
                           'stroke-linejoin': 'miter', 'stroke-dasharray': 'none', 'fill-rule': 'nonzero'}.items():
        result[field] = re.sub(r'\s+', '', _inherited(element, field, parents, default)).lower()
    result['opacity'] = 1
    for el in chain:
        raw = el.get('opacity', '1')
        require(re.fullmatch(NUMBER, raw) is not None and finite(float(raw)), 'Four-table paint opacity is invalid')
        result['opacity'] *= float(raw)
    return result


def validate_continuation_paint_identity(original, delivered, pair, require):
    """Bind source-owned route, marker and table paint to both saved SVGs.

    Geometry and generated DOM IDs can change. The complete semantic paint
    roles and their effective presentation attributes cannot. In particular,
    matching optimistic marker counts cannot conceal a transparent route or a
    changed opaque table background in the delivered bytes.
    """
    source_tables, _edges, _direction = source_records(pair['source'], require)
    owners = _expected_route_owners(pair, require)
    def inventory(root):
        elements = list(root.iter())
        parents = {child: parent for parent in elements for child in parent}
        position = {el: index for index, el in enumerate(elements)}
        result, masks = {}, {}
        nodes = [el for el in elements if tag(el) == 'g' and 'node' in classes(el)]
        require(len(nodes) == len(source_tables) == 4, 'Four-table paint node inventory is incomplete')
        names = set()
        for node in nodes:
            headings = [el for el in node if {'label', 'name'} <= classes(el)]
            require(len(headings) == 1, 'Four-table paint owner has no unique source heading')
            name = ''.join(headings[0].itertext())
            require(name in source_tables and name not in names, 'Four-table table paint owner differs from source')
            names.add(name)
            outer = [el for el in node if 'outer-path' in classes(el)]
            rows = [el for el in node if classes(el) & {'row-rect-odd', 'row-rect-even'}]
            require(len(outer) == 1 and len(rows) == len(source_tables[name]),
                    'Four-table source-owned fill or outline inventory differs')
            for role, group in [('outer', outer[0]), *[(f'record-{index}', value) for index, value in enumerate(rows)]]:
                require(len(group) == 2 and all(tag(el) == 'path' for el in group),
                        'Four-table source fill or outline is incomplete')
                for index, shape in enumerate(group):
                    result['table', name, role, index] = _effective_paint(shape, parents, require)
            masks[name] = position[outer[0][0]]
        paths = [el for el in elements if tag(el) == 'path' and 'relationshipLine' in classes(el)]
        require(len(paths) == 3 and {path.get('data-id') for path in paths} == set(owners),
                'Four-table paint route inventory differs from source')
        ids = {}
        for el in elements:
            if el.get('id'):
                require(el.get('id') not in ids, 'Four-table saved paint contains a duplicate ID')
                ids[el.get('id')] = el
        for path in paths:
            identity = path.get('data-id')
            result['relationship', identity] = _effective_paint(path, parents, require)
            for index, side in enumerate(('start', 'end')):
                require(position[path] < masks[owners[identity][index]],
                        'Four-table source owner no longer paints after its marker')
                reference = re.fullmatch(r'url\([\"\']?#([^\"\')]+)[\"\']?\)', path.get('marker-' + side, ''))
                require(reference is not None and reference[1] in ids and tag(ids[reference[1]]) == 'marker',
                        'Four-table marker paint has no saved source reference')
                marker = ids[reference[1]]
                require(len(marker) > 0, 'Four-table marker paint is empty')
                for part, shape in enumerate(marker):
                    require(tag(shape) in ('path', 'circle'), 'Four-table marker paint uses an unsupported shape')
                    result['marker', identity, side, part] = _effective_paint(shape, parents, require)
        return result
    before, after = inventory(original), inventory(delivered)
    require(before.keys() == after.keys(), 'Four-table saved source paint roles changed')
    for role in before:
        require(before[role] == after[role], 'Four-table effective saved paint changed: ' + '/'.join(map(str, role)))


def validate_continuation_paint(row, pair, require):
    audit = row.get('paintAudit')
    require(isinstance(audit, dict) and same_geometry(audit, row.get('reopenedPaintAudit'))
            and audit.get('samplingStep') == .5, 'Four-table marker paint was not reopened')
    for field in ('visibleTextContacts', 'visibleOtherRouteContacts', 'visibleOtherMarkerContacts', 'outsideViewBox'):
        require(type(audit.get(field)) is int and audit[field] == 0, 'Four-table marker interference: ' + field)
    markers, parts = row.get('visibility', {}).get('markers'), audit.get('parts')
    owners = _expected_route_owners(pair, require)
    require(isinstance(markers, list) and len(markers) == 6 and isinstance(parts, list) and parts,
            'Four-table marker inventory is incomplete')
    expected = {(marker['edgeId'], marker['side'], index)
                for marker in markers for index in range(len(marker.get('parts', [])))}
    require(len(parts) == len(expected) and {(p.get('edge'), p.get('side'), p.get('part')) for p in parts} == expected,
            'Four-table marker parts omit or duplicate source ink')
    for part in parts:
        require(part.get('edge') in owners and part.get('side') in ('start', 'end'),
                'Four-table marker owner is missing')
        owner = owners[part['edge']][0 if part['side'] == 'start' else 1]
        masked = part.get('occludedByNode')
        require(type(part.get('samples')) is int and part['samples'] > 0
                and type(part.get('visible')) is int and 0 < part['visible'] <= part['samples']
                and isinstance(masked, dict) and set(masked) <= {owner}
                and all(type(v) is int and v >= 0 for v in masked.values())
                and sum(masked.values()) + part['visible'] == part['samples'],
                'Four-table marker lost source-owned samples or gained a foreign mask')
        require(part.get('occludedByOtherShape') == 0 and part.get('visibleTextContacts') == {}
                and part.get('visibleOtherRouteContacts') == {} and part.get('visibleOtherMarkerContacts') == {}
                and part.get('outsideViewBox') == 0, 'Four-table marker paint has unreported interference')


def _box_values(value, require):
    require(isinstance(value, dict) and set(value) == {'x', 'y', 'width', 'height'}
            and all(finite(v) for v in value.values()) and value['width'] > 0 and value['height'] > 0,
            'Four-table measured rectangle is incomplete')
    return dict(left=value['x'], top=value['y'], right=value['x'] + value['width'], bottom=value['y'] + value['height'])


def validate_continuation_gutters(root, row, request, require):
    """Rebuild complete record rectangles; compare all measured glyph boxes."""
    elements = list(root.iter())
    parents = {child: parent for parent in elements for child in parent}
    nodes = [el for el in elements if tag(el) == 'g' and 'node' in classes(el)]
    tables = row.get('tables')
    require(isinstance(tables, list) and len(tables) == len(nodes) == 4, 'Four-table gutter inventory differs')
    factor = .75 * request.get('plannedScale', 1)
    body, heading = [], []
    for node, table in zip(nodes, tables):
        outer = next((el for el in node if 'outer-path' in classes(el)), None)
        require(outer is not None and len(outer) == 2, 'Four-table outer rectangle is incomplete')
        bounds = _rectangle(outer[0], parents, require)
        measured = _box_values(table.get('box'), require)
        require(all(abs(bounds[k] - measured[k]) <= .0001 for k in bounds), 'Four-table table rectangle differs from XML')
        stroke = max(_stroke(el, parents, require) for el in node.iter() if tag(el) == 'path') / 2
        fills = [el for el in node if classes(el) & {'row-rect-even', 'row-rect-odd'}]
        records = table.get('rows')
        require(isinstance(records, list) and len(fills) == len(records) and fills, 'Four-table complete record inventory differs')
        first = _rectangle(fills[0][0], parents, require)
        title = _box_values(table.get('title', {}).get('box'), require)
        heading.append({key: (value - stroke) * factor for key, value in {
            'left': title['left'] - bounds['left'], 'right': bounds['right'] - title['right'],
            'top': title['top'] - bounds['top'], 'bottom': first['top'] - title['bottom']}.items()})
        for fill, record in zip(fills, records):
            require(len(fill) == 2 and all(tag(child) == 'path' for child in fill), 'Four-table record paint is incomplete')
            rectangle = _rectangle(fill[0], parents, require)
            require(same_geometry(rectangle, _rectangle(fill[1], parents, require)), 'Four-table record fill and outline differ')
            measured = _box_values(record.get('box'), require)
            require(all(abs(rectangle[k] - measured[k]) <= .0001 for k in rectangle), 'Four-table record rectangle differs from XML')
            for cell in record.get('cells', []):
                if not cell.get('text', '').strip():
                    continue
                glyph = _box_values(cell.get('box'), require)
                body.append({key: (value - stroke) * factor for key, value in {
                    'left': glyph['left'] - rectangle['left'], 'right': rectangle['right'] - glyph['right'],
                    'top': glyph['top'] - rectangle['top'], 'bottom': rectangle['bottom'] - glyph['bottom']}.items()})
    require(body and heading and all(v >= 1.98 for value in body + heading for v in value.values()),
            'Four-table source glyph lost its measured physical gutter')
    padding = row.get('padding')
    require(isinstance(padding, dict) and padding.get('complete') is True and same_geometry(padding, row.get('reopenedPadding')),
            'Four-table gutters were not independently reopened')
    for field, values in (('minimumClearancePt', body), ('minimumTitleClearancePt', heading)):
        recorded = padding.get(field)
        require(isinstance(recorded, dict) and set(recorded) == {'left', 'right', 'top', 'bottom'}
                and all(finite(recorded[k]) and recorded[k] >= 1.98
                        and abs(recorded[k] - min(v[k] for v in values)) <= .02 for k in recorded),
                'Four-table gutter summary differs from saved rectangles and glyphs')


def validate_continuation_geometry(root, row, pair, require):
    request = pair['request']
    require(row.get('fits') is True and type(row.get('continuationCount')) is int and row['continuationCount'] == 4,
            'Four-table continuation did not select a fitting complete layout')
    native = row.get('native', {})
    require(native.get('erRankPolicy') == POLICY and native.get('erStaggeredApplied') is True
            and native.get('sourceDirection') == native.get('selectedDirection') == 'LR',
            'Four-table continuation policy or direction differs')
    require(request.get('plannedScale', 1) == 1 and request.get('fit') == 'auto'
            and request.get('orientation') == 'preserve', 'Four-table continuation escaped the proved request scope')
    require(not any(item.get('code') == 'paper.overflow' for item in row.get('diagnostics', [])),
            'Four-table continuation still reports paper overflow')
    floor = request.get('minFontSizePt')
    tables = row.get('tables')
    require(finite(floor) and isinstance(tables, list) and len(tables) == 4
            and all(table.get('layout') == 'stacked' for table in tables), 'Four-table records are not complete stacked tables')
    values = [cell.get('fontPt') for table in tables for record in table.get('rows', [])
              for cell in record.get('cells', []) if cell.get('text', '').strip()]
    require(values and all(finite(v) and v >= floor - .01 for v in values)
            and finite(row.get('actualSmallestTextPt')) and abs(row['actualSmallestTextPt'] - min(values)) <= .01,
            'Four-table physical body size fell below its requested floor')
    hub, _upper, _lower, _terminal = continuation_roles(pair, require)
    source_tables, _edges, _direction = source_records(pair['source'], require)
    by_name = {table['name']: table for table in tables}
    for record, original in zip(by_name[hub]['rows'], source_tables[hub]):
        field = record['cells'][1]
        require(field.get('text') == original[1] and field.get('lines') == [original[1]],
                'Four-table hub identifier was broken or replaced')
    visibility = row.get('visibility', {})
    require(visibility.get('unknown') == [] and visibility.get('idsUnique') is True
            and visibility.get('labelsMapped') is True and visibility.get('captionConflicts') == []
            and visibility.get('markerInkTextContacts') == 0 and visibility.get('opaqueOccludedInkSamples') == 0,
            'Four-table marker/caption visibility is incomplete')
    branch, routes = row.get('branchRoutes', {}), row.get('routes', {})
    require(branch.get('crossings') == [] and branch.get('horizontalTangents') is True
            and routes.get('crossingPairs') == [] and routes.get('nodeTraversals') == []
            and same_geometry(branch, row.get('reopenedBranchRoutes')),
            'Four-table routes changed on reopening or contain contacts')
    validate_saved_continuation_geometry(root, row, pair, require)
    validate_continuation_gutters(root, row, request, require)
    validate_continuation_paint(row, pair, require)


def _native_without_policy(value):
    result = deepcopy(value)
    if isinstance(result, dict):
        result.pop('erRankPolicy', None)
        result.pop('erStaggeredApplied', None)
    return result


def validate_continuation_retained(control, after, require):
    require(after.get('continuationCount') == 0
            and after.get('native', {}).get('erStaggeredApplied') in (None, False),
            'A protected four-table request applied the optional layout')
    for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics', 'textFloors',
                  'identifierBounds', 'visibility', 'text', 'edges', 'actualSmallestTextPt'):
        require(field in control and field in after and same_geometry(control[field], after[field]),
                'A protected four-table request changed current output: ' + field)
    require(same_geometry(_native_without_policy(control.get('native')), _native_without_policy(after.get('native'))),
            'A protected four-table request changed current native metadata')


def _phase(root, row, pair, require):
    dimensions = row.get('dimensions')
    require(isinstance(dimensions, dict), 'Four-table dimensions are missing')
    measured = {**dimensions, **row}
    saved_dimensions(root, measured, require)
    if pair['request'].get('fit') == 'fixed':
        # A fixed request intentionally ignores the automatic minimum-size
        # option. Exact predecessor/control type retention is checked separately.
        require(same_json(row.get('request'), pair['request']), 'Fixed request identity differs')
        request = {**pair['request'], 'minFontSizePt': 0}
        projected = {**pair, 'request': request}
        measured = {**measured, 'request': request}
    else:
        projected = pair
    validate_saved_er_phase(root, measured, projected, require)
    validate_saved_plain_branch_geometry(root, measured, require)
    require(same_geometry(row.get('tables'), row.get('reopenedTables', {}).get('tables'))
            and same_geometry(row.get('identifierBounds'), row.get('reopenedIdentifiers')),
            'Four-table saved table or identifier measurements were not reopened')


def _control_source(source, name):
    replacements = {
        'source-type': ('string accountIdentifier', 'int accountIdentifier'),
        'source-name': ('accountIdentifier', 'otherIdentifier'),
        'source-key': ('accountIdentifier PK', 'accountIdentifier FK'),
        'source-comment': ('accountIdentifier PK', 'accountIdentifier PK "Changed comment"'),
        'source-relation': ('ACCOUNT ||--o{ LEDGER', 'ARCHIVE ||--o{ LEDGER'),
        'source-cardinality': ('ACCOUNT ||--o{', 'ACCOUNT |o--o{'),
        'source-caption': (': records', ': different'),
        'source-direction': ('direction LR', 'direction TB'),
    }
    if name == 'source-empty':
        return ''
    if name == 'duplicate-entity':
        return source + '\nACCOUNT {\n string duplicate\n}\n'
    if name == 'source-extra-relation':
        return source + '\nARCHIVE ||--o{ REVIEW : unexpected\n'
    return source.replace(*replacements[name], 1) if name in replacements else source

def _near(actual, expected, tolerance, require, message):
    require(finite(actual) and finite(expected) and abs(actual - expected) <= tolerance, message)


def _float32(value):
    import struct
    try:
        return struct.unpack('f', struct.pack('f', value))[0]
    except (OverflowError, struct.error):
        return math.copysign(math.inf, value)


def _source_rectangle(path, parents, require):
    value = path.get('d', '')
    if re.search(r'[HV]', value):
        return _rectangle(path, parents, require)
    if 'C' in value:
        # Mermaid's unmodified rectangular outline repeats each straight side
        # as two collinear cubic strokes. Their control points cannot enlarge
        # the opaque fill or its group bbox.
        pattern = r'M\s*(' + NUMBER + r')[,\s]+(' + NUMBER + r')\s*C\s*'
        pattern += r'[,\s]+'.join('(' + NUMBER + ')' for _ in range(6))
        matches = list(re.finditer(pattern, value))
        end, segments = 0, []
        for match in matches:
            require(not value[end:match.start()].strip(), 'Four-table source outline has unknown commands')
            numbers = list(map(float, match.groups()))
            require(all(map(finite, numbers)), 'Four-table source outline is nonfinite')
            segments.append(list(zip(numbers[::2], numbers[1::2])))
            end = match.end()
        require(len(segments) == 8 and not value[end:].strip(), 'Four-table source outline is incomplete')
        corners = {point for segment in segments for point in (segment[0], segment[-1])}
        require(len(corners) == 4 and len({p[0] for p in corners}) == len({p[1] for p in corners}) == 2,
                'Four-table source outline corners are not rectangular')
        edges = []
        for segment in segments:
            a, b = segment[0], segment[-1]
            require(a != b and ((a[0] == b[0]) != (a[1] == b[1]))
                    and all(min(a[k], b[k]) <= point[k] <= max(a[k], b[k]) for point in segment for k in (0, 1)),
                    'Four-table source outline curves outside a rectangle side')
            edges.append(tuple(sorted((a, b))))
        require(len(set(edges)) == 4 and all(edges.count(edge) == 2 for edge in set(edges)),
                'Four-table source outline omits a rectangle side')
        scale, dx, dy = _matrix(path, parents, require)
        return dict(left=min(p[0] for p in corners)*scale+dx, right=max(p[0] for p in corners)*scale+dx,
                    top=min(p[1] for p in corners)*scale+dy, bottom=max(p[1] for p in corners)*scale+dy)
    matches = list(re.finditer(r'([ML])\s*(' + NUMBER + r')[,\s]+(' + NUMBER + r')', value))
    require(len(matches) == 4 and [m[1] for m in matches] == ['M', 'L', 'L', 'L'],
            'Four-table source mask is not a complete rectangle')
    end = 0
    for match in matches:
        require(not value[end:match.start()].strip(), 'Four-table source mask has unknown path commands')
        end = match.end()
    require(value[end:].strip() in ('', 'Z'), 'Four-table source mask has trailing path commands')
    points = [(float(m[2]), float(m[3])) for m in matches]
    require(all(math.isfinite(n) for p in points for n in p)
            and len({p[0] for p in points}) == len({p[1] for p in points}) == 2
            and all((a[0] == b[0]) != (a[1] == b[1]) for a, b in zip(points, points[1:] + points[:1])),
            'Four-table source mask is not an axis-aligned rectangle')
    scale, dx, dy = _matrix(path, parents, require)
    return dict(left=min(p[0] for p in points) * scale + dx, right=max(p[0] for p in points) * scale + dx,
                top=min(p[1] for p in points) * scale + dy, bottom=max(p[1] for p in points) * scale + dy)


def _browser_rectangle(path, parents, require):
    """Rebuild the browser's Float32 SVG path box and transform components.

    This is a representation model, not a free geometric tolerance. The
    endpoint-specific clipping allowance is computed independently below.
    """
    local = deepcopy(path)
    local.attrib.pop('transform', None)
    box = _source_rectangle(local, {}, require)
    x, y, element = 0, 0, path
    while element is not None:
        value, end = element.get('transform', ''), 0
        for match in re.finditer(r'(translate|scale)\(([^)]*)\)', value):
            require(not value[end:match.start()].strip(), 'Four-table mask has an unsupported transform')
            count = len(re.split(r'[\s,]+', match[2].strip()))
            require(count in (1, 2), 'Four-table mask transform is incomplete')
            numbers = _numbers(match[2], count, require)
            if match[1] == 'scale':
                require(all(v == 1 for v in numbers), 'Four-table mask is not a unit translation')
            else:
                x += _float32(numbers[0])
                y += _float32(numbers[1] if count == 2 else 0)
            end = match.end()
        require(not value[end:].strip(), 'Four-table mask transform is unmeasured')
        element = parents.get(element)
    left, top = _float32(box['left']), _float32(box['top'])
    return dict(left=left + x, right=left + _float32(box['right'] - box['left']) + x,
                top=top + y, bottom=top + _float32(box['bottom'] - box['top']) + y)


def _original_float32(expected, measured):
    """Select the other exact Float32 only at an original path's parsed midpoint."""
    predicted = _float32(expected)
    delta = measured - expected
    if (delta != 0 and abs(delta) <= 1 / 8192 and delta == expected - predicted
            and _float32(measured) == measured):
        return measured
    return predicted


def _port_bindings(root, audit, pair, require, *, original=False):
    """Reconstruct ownership, matrix and endpoint values from actual path XML."""
    require(isinstance(audit, dict), 'Four-table endpoint observation is missing')
    elements = list(root.iter())
    parents = {child: parent for parent in elements for child in parent}
    tables, _edges, _direction = source_records(pair['source'], require)
    nodes = [el for el in elements if tag(el) == 'g' and 'node' in classes(el)]
    measured_nodes = audit.get('nodes')
    require(isinstance(measured_nodes, list) and len(measured_nodes) == len(nodes) == 4
            and {item.get('name') for item in measured_nodes} == set(tables), 'Four-table endpoint owner inventory differs')
    boxes = {}
    for node in nodes:
        name_group = next((el for el in node if {'label', 'name'} <= classes(el)), None)
        require(name_group is not None, 'Four-table endpoint table has no source name')
        name = ''.join(name_group.itertext())
        outer = next((el for el in node if 'outer-path' in classes(el)), None)
        require(outer is not None and len(outer) == 2, 'Four-table endpoint owner has no complete rectangle')
        exact = _browser_rectangle(outer[0], parents, require)
        measured = next(item for item in measured_nodes if item['name'] == name)
        require(_browser_rectangle(outer[1], parents, require) == exact,
                'Four-table endpoint fill and outline boxes differ')
        arithmetic = 16 * sys.float_info.epsilon * max(1, *map(abs, exact.values()))
        for field, value in exact.items():
            _near(measured.get(field), value, arithmetic, require, 'Four-table endpoint owner box differs from XML')
        boxes[name] = {field: measured[field] for field in exact}
    paths = [el for el in elements if tag(el) == 'path' and 'relationshipLine' in classes(el)]
    measured_paths = audit.get('paths')
    owners = _expected_route_owners(pair, require)
    require(isinstance(measured_paths, list) and len(measured_paths) == len(paths) == 3
            and {p.get('id') for p in measured_paths} == set(owners), 'Four-table endpoint route inventory differs')
    result = {}
    for path in paths:
        identity, raw = path.get('data-id'), path.get('d')
        require(identity in owners and isinstance(raw, str), 'Four-table endpoint path lacks source identity')
        observed = next(p for p in measured_paths if p['id'] == identity)
        require(observed.get('d') == raw, 'Four-table endpoint audit used different path bytes')
        numeric = [float(value) for value in re.findall(NUMBER, raw)]
        require(len(numeric) >= 4 and all(map(math.isfinite, numeric)), 'Four-table endpoint path is nonfinite')
        scale, dx, dy = _matrix(path, parents, require)
        matrix = observed.get('matrix')
        require(isinstance(matrix, dict) and set(matrix) == {'a', 'b', 'c', 'd', 'e', 'f'}, 'Four-table endpoint matrix is incomplete')
        for field, value in dict(a=scale, b=0, c=0, d=scale, e=dx, f=dy).items():
            _near(matrix.get(field), value, 1e-12 * max(1, abs(value)), require, 'Four-table endpoint matrix differs from XML')
        require(abs(scale - 1) <= 1e-12, 'Four-table direct endpoint matrix is outside unit translations')
        ports = observed.get('ports')
        require(isinstance(ports, list) and len(ports) == 2, 'Four-table endpoint inventory is incomplete')
        for index, port in enumerate(ports):
            side, owner = ('start', 'end')[index], owners[identity][index]
            expected_local = dict(zip(('x', 'y'), numeric[:2] if index == 0 else numeric[-2:]))
            require(port.get('side') == side and port.get('owner') == owner
                    and port.get('parsedLocal') == expected_local, 'Four-table endpoint source or parsed coordinate differs')
            local, point = port.get('actualLocal'), port.get('point')
            require(isinstance(local, dict) and set(local) == {'x', 'y'}
                    and isinstance(point, dict) and set(point) == {'x', 'y'}, 'Four-table actual endpoint is incomplete')
            values = [*expected_local.values(), dx, dy, *point.values()]
            require(all(map(finite, values)), 'Four-table actual endpoint is nonfinite')
            arithmetic = 16 * sys.float_info.epsilon * max(1, *map(abs, values))
            rounding = {}
            for axis, translation in (('x', dx), ('y', dy)):
                coordinate = expected_local[axis]
                predicted = _original_float32(coordinate, local[axis]) if original else _float32(coordinate)
                _near(local[axis], predicted, arithmetic, require, 'Four-table actual endpoint escaped its Float32 path value')
                _near(point[axis], predicted + translation, arithmetic, require, 'Four-table root endpoint differs from its actual path value')
                rounding[axis] = abs(predicted + translation - (expected_local[axis] + translation)) + arithmetic
                require(rounding[axis] <= 1 / 8192, 'Four-table endpoint precision loss exceeds its refusal threshold')
            owned = boxes[owner]
            gap = point['x'] - owned['right'] if index == 0 else owned['left'] - point['x']
            relative_y = (point['y'] - (owned['top'] + owned['bottom']) / 2) / (owned['bottom'] - owned['top'])
            _near(port.get('gap'), gap, 1e-9, require, 'Four-table side gap differs from the owned rectangle')
            _near(port.get('relativeY'), relative_y, 1e-9, require, 'Four-table normalized side port differs from the owned rectangle')
            require(-arithmetic <= gap <= 24 + arithmetic and abs(relative_y) < .48,
                    'Four-table endpoint escaped its source-owned side')
            tangent = port.get('tangent', {})
            require(finite(tangent.get('x')) and tangent['x'] > 0 and finite(tangent.get('y'))
                    and abs(tangent['y']) <= 1e-9, 'Four-table source marker tangent is not forward horizontal')
            distances = sorted((math.hypot(max(box['left'] - point['x'], 0, point['x'] - box['right']),
                                max(box['top'] - point['y'], 0, point['y'] - box['bottom'])), name)
                               for name, box in boxes.items())
            require(distances[0][1] == owner and distances[1][0] > distances[0][0] + .5,
                    'Four-table observed endpoint ownership is ambiguous')
            for field, (distance, name) in zip(('nearest', 'secondNearest'), distances):
                observed_nearest = port.get(field, {})
                require(observed_nearest.get('name') == name, 'Four-table nearest endpoint owner differs')
                _near(observed_nearest.get('distance'), distance, .0001, require, 'Four-table nearest endpoint distance differs')
            result[identity, side] = dict(port=port, owner=owned, rounding=rounding, arithmetic=arithmetic,
                                         path=path, parents=parents)
    return result


def _marker_local_ink(part, parents, require):
    """Compute conservative bounds for the supported circle/MLQ marker ink."""
    require(not part.get('transform') and not part.get('style'), 'Four-table marker part is transformed or styled')
    if tag(part) == 'circle':
        values = [float(part.get(field, 'nan')) for field in ('cx', 'cy', 'r')]
        require(all(map(finite, values)) and values[2] > 0, 'Four-table marker circle is incomplete')
        x, y, radius = values
        box = dict(left=x-radius, right=x+radius, top=y-radius, bottom=y+radius)
    else:
        require(tag(part) == 'path', 'Four-table marker geometry is unsupported')
        raw = part.get('d', '')
        token = re.findall(r'[MLQ]|' + NUMBER, raw)
        require(''.join(re.findall(r'[^\s,]+', re.sub(r'[MLQ]|' + NUMBER, '', raw))) == '',
                'Four-table marker has unsupported path commands')
        points, current, at = [], None, 0
        while at < len(token):
            command = token[at]
            require(command in ('M', 'L', 'Q'), 'Four-table marker path omits a command')
            count = 4 if command == 'Q' else 2
            require(at + count < len(token), 'Four-table marker path is incomplete')
            values = token[at+1:at+count+1]
            require(all(re.fullmatch(NUMBER, value) for value in values), 'Four-table marker path has a nonnumeric point')
            values = list(map(float, values))
            require(all(map(finite, values)), 'Four-table marker path is nonfinite')
            endpoint = tuple(values[-2:])
            if command == 'Q':
                require(current is not None, 'Four-table marker curve has no start')
                control = tuple(values[:2])
                for axis in (0, 1):
                    divisor = current[axis] - 2*control[axis] + endpoint[axis]
                    if divisor:
                        t = (current[axis] - control[axis]) / divisor
                        if 0 < t < 1:
                            points.append(tuple((1-t)**2*current[k] + 2*(1-t)*t*control[k] + t*t*endpoint[k]
                                                for k in (0, 1)))
            points.append(endpoint)
            current, at = endpoint, at + count + 1
        require(points, 'Four-table marker has no painted bounds')
        box = dict(left=min(p[0] for p in points), right=max(p[0] for p in points),
                   top=min(p[1] for p in points), bottom=max(p[1] for p in points))
    stroke = _stroke(part, parents, require)
    join = _inherited(part, 'stroke-linejoin', parents, 'miter')
    limit = float(_inherited(part, 'stroke-miterlimit', parents, '4'))
    require(finite(limit) and limit >= 1, 'Four-table marker miter limit is invalid')
    pad = stroke / 2 * (limit if join == 'miter' and tag(part) != 'circle' else 1)
    return {field: value + (pad if field in ('right', 'bottom') else -pad) for field, value in box.items()}


def _bind_raw_clip(part, endpoint, require):
    path, parents = endpoint['path'], endpoint['parents']
    root = path
    while root in parents:
        root = parents[root]
    reference = re.fullmatch(r'url\(#([^\s)]+)\)', path.get('marker-' + part['side'], ''))
    require(reference is not None, 'Four-table raw marker reference is incomplete')
    markers = [el for el in root.iter() if tag(el) == 'marker' and el.get('id') == reference[1]]
    require(len(markers) == 1 and type(part.get('part')) is int and 0 <= part['part'] < len(markers[0]),
            'Four-table raw marker part is not in its saved definition')
    marker = markers[0]
    require(marker.get('orient') == 'auto' and not marker.get('viewBox') and not marker.get('transform'),
            'Four-table raw marker has an unsupported coordinate system')
    units = marker.get('markerUnits', 'strokeWidth')
    require(units in ('strokeWidth', 'userSpaceOnUse'), 'Four-table raw marker units are unknown')
    scale = _stroke(path, parents, require) if units == 'strokeWidth' else 1
    require(scale > 0, 'Four-table raw marker scale is not positive')
    _near(part.get('rootUnitsPerMarkerUnit'), scale, 16*sys.float_info.epsilon*max(1, scale), require,
          'Four-table raw marker scale differs from its saved path')
    ink = _marker_local_ink(marker[part['part']], parents, require)
    require(part.get('markerLocalInk') == ink, 'Four-table raw marker bounds differ from its saved definition')
    ref = dict(x=float(marker.get('refX', '0')), y=float(marker.get('refY', '0')))
    owner, point = endpoint['owner'], endpoint['port']['point']
    arithmetic = 32 * sys.float_info.epsilon * max(1, *map(abs, owner.values()), *map(abs, point.values())) / scale
    observed_owner = part.get('ownedMaskRoot')
    require(isinstance(observed_owner, dict) and set(observed_owner) == set(owner), 'Four-table raw owner mask is incomplete')
    for field, value in owner.items():
        _near(observed_owner[field], value, arithmetic*scale, require, 'Four-table raw mask differs from its source-owned rectangle')
    local = {field: (value-point['x' if field in ('left', 'right') else 'y'])/scale
             + ref['x' if field in ('left', 'right') else 'y'] for field, value in owner.items()}
    clip = {field: (max if field in ('left', 'top') else min)(local[field], ink[field]) for field in ink}
    expected = clip if clip['left'] < clip['right'] and clip['top'] < clip['bottom'] else None
    observed = part.get('ownedMaskClip')
    if expected is None:
        require(observed is None, 'Four-table raw clip invents an intersection')
    else:
        require(isinstance(observed, dict) and set(observed) == set(expected), 'Four-table raw clipping bounds are incomplete')
        for field, value in expected.items():
            _near(observed[field], value, arithmetic, require, 'Four-table raw clipping bounds differ from XML-derived geometry')
    for field in ('visibleSamples', 'ownOccludedSamples'):
        values = part.get(field)
        require(isinstance(values, list) and all(isinstance(value, str) for value in values),
                'Four-table raw samples are not coordinate identities')
        for value in values:
            x, y = _numbers(value, 2, require)
            require(ink['left'] <= x <= ink['right'] and ink['top'] <= y <= ink['bottom']
                    and abs((x-ink['left']-.25)*2-round((x-ink['left']-.25)*2)) < 1e-12
                    and abs((y-ink['top']-.25)*2-round((y-ink['top']-.25)*2)) < 1e-12,
                    'Four-table raw sample is outside the saved marker lattice')
            inside = local['left'] <= x <= local['right'] and local['top'] <= y <= local['bottom']
            require(inside is (field == 'ownOccludedSamples'), 'Four-table raw sample has an incorrect owned-mask classification')


def validate_continuation_numerics(original, delivered, row, pair, require):
    """Keep raw sample equality separate from the continuous clipping bound."""
    before = _port_bindings(original, row.get('portAuditBefore'), pair, require, original=True)
    after = _port_bindings(delivered, row.get('portAuditAfter'), pair, require)
    require(same_geometry(row.get('portAuditAfter'), row.get('reopenedPortAudit')),
            'Four-table numerical endpoint evidence was not reopened')
    max_rounding, max_clip = 0, 0
    for identity, current in after.items():
        previous = before[identity]
        old, new, owned = previous['port'], current['port'], current['owner']
        intended = dict(x=owned['right'] + old['gap'] if identity[1] == 'start' else owned['left'] - old['gap'],
                        y=(owned['top'] + owned['bottom']) / 2 + old['relativeY'] * (owned['bottom'] - owned['top']))
        for axis in ('x', 'y'):
            _near(new['point'][axis], intended[axis], current['rounding'][axis] + current['arithmetic'], require,
                  'Four-table endpoint moved beyond its source-bound rounding allowance')
            max_rounding = max(max_rounding, current['rounding'][axis])
    old_paint, new_paint = row.get('rawPaintBefore'), row.get('rawPaintAfter')
    require(isinstance(old_paint, dict) and isinstance(new_paint, dict)
            and old_paint.get('samplingStep') == new_paint.get('samplingStep') == .5
            and old_paint.get('numericalToleranceApplied') is False
            and new_paint.get('numericalToleranceApplied') is False
            and same_geometry(new_paint, row.get('reopenedRawPaint')),
            'Four-table raw paint sets were not independently reopened')
    old_parts, new_parts = old_paint.get('parts'), new_paint.get('parts')
    require(isinstance(old_parts, list) and isinstance(new_parts, list) and old_parts
            and len(old_parts) == len(new_parts), 'Four-table raw paint part inventory differs')
    keys = lambda values: [(p.get('edge'), p.get('side'), p.get('part')) for p in values]
    require(keys(old_parts) == keys(new_parts) and len(set(keys(old_parts))) == len(old_parts),
            'Four-table raw paint source identities differ')
    audited = {(p['edge'], p['side'], p['part']): p for p in row.get('paintAudit', {}).get('parts', [])}
    expected_keys = set(audited)
    require(set(keys(new_parts)) == expected_keys, 'Four-table raw paint omits measured marker ink')
    for old, new in zip(old_parts, new_parts):
        identity = new['edge'], new['side']
        require(identity in after, 'Four-table raw paint has no source endpoint')
        owner = after[identity]['port']['owner']
        require(old.get('sourceOwner') == new.get('sourceOwner') == owner,
                'Four-table raw paint changed source ownership')
        for field in ('visibleSamples', 'ownOccludedSamples'):
            a, b = old.get(field), new.get(field)
            require(isinstance(a, list) and isinstance(b, list) and a == b and len(a) == len(set(a)),
                    'Four-table raw marker sample set changed: ' + field)
        observed = audited[new['edge'], new['side'], new['part']]
        require(all(old.get(field) == new.get(field) == observed.get(field)
                    for field in ('samples', 'visible', 'occludedByNode', 'occludedByOtherShape')),
                'Four-table raw sample counts differ from the separate paint observer')
        for part in (old, new):
            require(type(part.get('samples')) is int and type(part.get('visible')) is int
                    and len(part['visibleSamples']) == part['visible']
                    and len(part['visibleSamples']) + len(part['ownOccludedSamples']) == part['samples'],
                    'Four-table raw marker sets do not account for all samples')
            require(set(part['visibleSamples']).isdisjoint(part['ownOccludedSamples']),
                    'Four-table raw visible and masked sets overlap')
            require(isinstance(part.get('occludedByNode'), dict) and set(part['occludedByNode']) <= {owner}
                    and part['occludedByNode'].get(owner, 0) == len(part['ownOccludedSamples'])
                    and part.get('occludedByOtherShape') == 0,
                    'Four-table raw samples have an unreported or foreign owner mask')
            _near(part.get('physicalPtPerRootUnit'), .75, 1e-12, require,
                  'Four-table raw paint is not measured at the delivered physical scale')
            if part is new:
                require(part.get('occludedByOtherShape') == 0 and part.get('visibleTextContacts') == {}
                        and part.get('visibleOtherRouteContacts') == {} and part.get('visibleOtherMarkerContacts') == {}
                        and part.get('outsideViewBox') == 0, 'Four-table raw marker audit has interference')
        require(old.get('markerLocalInk') == new.get('markerLocalInk')
                and finite(new.get('rootUnitsPerMarkerUnit')) and new['rootUnitsPerMarkerUnit'] > 0,
                'Four-table marker coordinate or ink bounds changed')
        for phase, part in ((before, old), (after, new)):
            _bind_raw_clip(part, phase[identity], require)
        a, b = old.get('ownedMaskClip'), new.get('ownedMaskClip')
        if a is None or b is None:
            require(a is b, 'Four-table marker acquired or lost a continuous clipping intersection')
            continue
        require(isinstance(a, dict) and isinstance(b, dict) and set(a) == set(b) == {'left', 'right', 'top', 'bottom'},
                'Four-table continuous clipping bounds are incomplete')
        for field in a:
            axis = 'x' if field in ('left', 'right') else 'y'
            band = after[identity]['rounding'][axis] / new['rootUnitsPerMarkerUnit']
            # The observer's inverse matrix adds/subtracts the endpoint twice;
            # retain only its bounded binary64 arithmetic, not a layout epsilon.
            arithmetic = 16 * sys.float_info.epsilon * max(1, abs(a[field]), abs(b[field]),
                          *map(abs, after[identity]['owner'].values()))
            _near(b[field], a[field], band + arithmetic, require,
                  'Four-table continuous marker clipping escaped its endpoint rounding band')
            max_clip = max(max_clip, abs(a[field] - b[field]))
    return dict(rawSampleSetsEqual=True, maximumEndpointRounding=max_rounding,
                maximumContinuousClipDifference=max_clip, exactContinuousInkIdentityClaimed=False)


def _xml_identity(root, *, omit_root_dimensions=False):
    """Compare saved XML while ignoring only serialization-only spelling."""
    def attributes(element, is_root):
        result = dict(element.attrib)
        if is_root and omit_root_dimensions:
            for field in ('width', 'height', 'viewBox'):
                result.pop(field, None)
        if 'style' in result:
            declarations = [part.strip() for part in result['style'].split(';') if part.strip()]
            result['style'] = sorted(tuple(piece.strip() for piece in part.split(':', 1)) for part in declarations)
        if 'transform' in result:
            # Attribute formatting can change when a fault uses the browser's
            # SVGTransform list, while the actual requested numbers stay equal.
            result['transform'] = re.sub(NUMBER, lambda m: repr(float(m[0])), result['transform'])
            result['transform'] = re.sub(r'\s+', '', result['transform'])
        return result
    def walk(element, is_root=False):
        return (element.tag, attributes(element, is_root), element.text or '', element.tail or '',
                tuple(walk(child) for child in element))
    return walk(root, True)


def _bind_direct_original(input_root, original, name, require):
    """Prove that each injection started from the declared standalone input."""
    expected = deepcopy(input_root)
    parents = {child: parent for parent in expected.iter() for child in parent}
    scaled = [child for child in expected if tag(child) == 'g' and child.get('transform', '').startswith('scale(')]
    require(len(scaled) <= 1, 'Four-table direct input has ambiguous export scale')
    scale = 1
    if scaled:
        match = re.fullmatch(r'scale\((' + NUMBER + r')\)', scaled[0].get('transform', ''))
        require(match is not None, 'Four-table direct export scale is malformed')
        scale = float(match[1])
        del scaled[0].attrib['transform']
    require(finite(scale) and scale > 0, 'Four-table direct export scale is invalid')
    for element in list(expected.iter()):
        if tag(element) == 'rect' and element.get('data-zg-role') == 'paper':
            parents[element].remove(element)
    raw_view = _numbers(input_root.get('viewBox'), 4, require)
    view = [_float32(value) / scale for value in raw_view]
    actual_view = _numbers(original.get('viewBox'), 4, require)
    for actual, predicted, raw in zip(actual_view, view, raw_view):
        # Blink's SVG decimal parser can round a float one adjacent value away
        # from conversion through a JS double. Bound that specific conversion
        # to one Float32 ULP; this is unrelated to endpoint clipping tolerance.
        ulp = max(2**-149, math.ldexp(1, math.frexp(abs(raw))[1]-24)) if raw else 2**-149
        _near(actual, predicted, ulp/scale + 16*sys.float_info.epsilon*max(1, abs(predicted)), require,
              'Four-table direct input viewport was not normalized from its saved source')
    for index, field in ((2, 'width'), (3, 'height')):
        value = original.get(field, '')
        match = re.fullmatch('(' + NUMBER + ')pt', value)
        require(match is not None, 'Four-table direct input has no physical size')
        _near(float(match[1]), _float32(actual_view[index])*.75, 1e-10, require,
              'Four-table direct input physical size differs from its unit-scale viewport')
    nodes = [el for el in expected.iter() if 'node' in classes(el)]
    paths = [el for el in expected.iter() if 'relationshipLine' in classes(el)]
    require(len(nodes) == 4 and len(paths) == 3, 'Four-table direct source inventory is incomplete')
    node, path = nodes[0], paths[0]
    outer = next(el for el in node if 'outer-path' in classes(el))
    if name == 'unknown-child':
        ET.SubElement(node, '{http://www.w3.org/2000/svg}rect', {'width': '3'})
    elif name == 'unknown-route':
        path.set('d', 'm' + path.get('d')[1:])
    elif name == 'relationship-fill':
        path.set('style', 'fill: rgb(255, 0, 0);')
    elif name == 'unknown-marker':
        identity = re.search(r'#([^)]*)', path.get('marker-start', ''))
        require(identity is not None, 'Four-table unknown-marker control lacks its original reference')
        marker = next((el for el in expected.iter() if el.get('id') == identity[1]), None)
        require(marker is not None, 'Four-table unknown-marker control has no source marker')
        parents[marker].remove(marker)
    elif name == 'duplicate-node-id':
        nodes[1].set('id', node.get('id'))
    elif name == 'duplicate-relation-id':
        paths[1].set('data-id', path.get('data-id'))
    elif name == 'heavy-rule':
        for element in node.iter():
            if tag(element) == 'path':
                element.set('style', 'stroke-width: 4px;')
    elif name in ('node-opacity', 'outer-opacity', 'node-visibility', 'outer-display', 'parent-opacity'):
        target = outer if name.startswith('outer-') else parents[node] if name == 'parent-opacity' else node
        target.set('style', {'node-opacity': 'opacity: 0.5;', 'outer-opacity': 'opacity: 0.5;',
            'parent-opacity': 'opacity: 0.5;', 'node-visibility': 'visibility: hidden;',
            'outer-display': 'display: none;'}[name])
    elif name in ('body-tspan-stroke', 'caption-tspan-stroke'):
        group = (next(el for el in node if 'attribute-name' in classes(el)) if name.startswith('body-')
                 else next(el for el in expected.iter() if 'edgeLabel' in classes(el)))
        spans = [el for el in group.iter() if tag(el) == 'tspan' and parents[el][-1] is el]
        require(spans, 'Four-table styled-span control lacks its source span')
        spans[0].set('style', 'stroke: red; stroke-width: 20px;')
    elif name == 'namespace-rollback':
        expected.set('{urn:zugumi:retained}state', 'original')
    elif name in ('tied-children', 'nonfinite-child', 'lower-continuation'):
        named = {''.join(next(el for el in n if {'label', 'name'} <= classes(el)).itertext()): n for n in nodes}
        upper, lower = named['LEDGER'], named['ARCHIVE']
        if name == 'nonfinite-child':
            upper.set('transform', 'translate(NaN,0)')
        else:
            a = _matrix(upper, {}, require)
            b = _matrix(lower, {}, require)
            if name == 'tied-children':
                lower.set('transform', f'translate({_float32(b[1])},{_float32(a[2])})')
            else:
                upper.set('transform', f'translate({_float32(a[1])},{_float32(b[2])+100})')
    require(_xml_identity(expected, omit_root_dimensions=True) == _xml_identity(original, omit_root_dimensions=True),
            'Four-table direct original is not the declared input plus its named injection: ' + name)


def validate_continuation_direct_positive(original, delivered, row, pair, require):
    request = dict(paper='A5', fit='auto', orientation='preserve', minFontSizePt=10,
                   plannedScale=1, erRankPolicy=POLICY)
    dimensions = {}
    for attribute, field in (('width', 'widthPt'), ('height', 'heightPt')):
        match = re.fullmatch('(' + NUMBER + ')pt', delivered.get(attribute, ''))
        require(match is not None, 'Four-table direct drawing lacks physical dimensions')
        dimensions[field] = float(match[1])
    control = pair['control']
    measured = {**control, **row, **dimensions, 'dimensions': dimensions, 'request': request,
        'sourceFile': pair['sourceFile'], 'sourceSHA256': pair['sourceSHA256'],
        'fits': dimensions['widthPt'] <= 118*72/25.4+.01 and dimensions['heightPt'] <= 180*72/25.4+.01,
        'diagnostics': [], 'native': {**control['native'], 'erRankPolicy': POLICY, 'erStaggeredApplied': True}}
    before = row.get('tablesBefore')
    require(isinstance(before, dict) and isinstance(before.get('tables'), list), 'Four-table direct source tables are missing')
    projected = {**pair, 'request': request, 'control': {**control, **before}}
    saved_dimensions(delivered, measured, require)
    validate_continuation_paint_identity(original, delivered, projected, require)
    validate_continuation_geometry(delivered, measured, projected, require)
    font_root = deepcopy(delivered)
    for element in font_root.iter():
        if element.get('style'):
            require(tag(element) == 'text' and re.fullmatch(r'\s*white-space\s*:\s*pre\s*!important\s*;?\s*', element.get('style')),
                    'Four-table direct drawing contains unmeasured inline paint')
            del element.attrib['style']
    validate_saved_er_phase(font_root, measured, projected, require)
    require(row.get('reopenedContinuationCount') == 4
            and same_geometry(row.get('tables'), row.get('reopenedTables', {}).get('tables'))
            and same_geometry(row.get('captions'), row.get('reopenedTables', {}).get('captions'))
            and same_geometry(row.get('identifierBounds'), row.get('reopenedIdentifiers')),
            'Four-table direct source measurements were not reopened')
    records_equal(projected['control'], measured, require)
    return validate_continuation_numerics(original, delivered, row, projected, require)


def validate_continuation_controls(data, require, read):
    controls = data.get('directControls')
    require(isinstance(controls, dict) and set(controls) == CONTROL_NAMES,
            'Four-table direct source, paint and fault matrix is incomplete')
    pair = data.get('cases', {}).get('upper-A5-10')
    require(isinstance(pair, dict) and isinstance(pair.get('control'), dict), 'Four-table direct source condition is missing')
    input_identity, probe_identity, input_root, summary = None, None, None, None
    for name in sorted(CONTROL_NAMES):
        row, positive = controls[name], name == 'positive-10'
        require(isinstance(row, dict) and row.get('accepted') is positive and row.get('unchanged') is (not positive)
                and all(type(row.get(field)) is int and row[field] >= 0 for field in ('trips', 'routeWrites'))
                and isinstance(row.get('errors'), list) and all(isinstance(error, str) for error in row['errors'])
                and row.get('scale') == 1, 'Four-table direct transaction measurements are incomplete')
        identity = row.get('inputSVGFile'), row.get('inputSVGSHA256')
        require(identity[1] == pair['control'].get('svgSHA256'), 'Four-table direct input differs from current separate output')
        if input_identity is None:
            input_root = read(*identity)
            input_identity = identity
        require(identity == input_identity, 'Four-table direct controls used different initial drawings')
        identity = row.get('probeFile'), row.get('probeSHA256')
        if probe_identity is None:
            probe = read(*identity, svg=False)
            require(isinstance(probe, bytes) and probe, 'Four-table compiled direct probe is empty')
            probe_identity = identity
        require(identity == probe_identity, 'Four-table direct controls used different compiled adapters')
        source = read(row.get('sourceFile'), row.get('sourceSHA256'), svg=False)
        require(source == _control_source(pair['source'], name).encode(), 'Four-table direct source mutation differs: ' + name)
        original = read(row.get('beforeSVGFile'), row.get('beforeSVGSHA256'))
        after = read(row.get('afterSVGFile'), row.get('afterSVGSHA256'))
        _bind_direct_original(input_root, original, name, require)
        require((row['beforeSVGSHA256'] == row['afterSVGSHA256']) is row['unchanged'],
                'Four-table direct rollback differs from its saved bytes')
        if positive:
            require(row.get('secondAccepted') is False and row.get('secondUnchanged') is True
                    and row['trips'] == 0 and row['routeWrites'] == 3 and row['errors'] == [],
                    'Four-table positive control did not prove all routes and idempotence')
            require(len([el for el in after.iter() if el.get(MARK) == 'true']) == 4
                    and not any(MARK in el.attrib for el in original.iter()), 'Four-table direct applied marks are incomplete')
            delivered = read(row.get('deliveredSVGFile'), row.get('deliveredSVGSHA256'))
            require(_xml_identity(after, omit_root_dimensions=True) == _xml_identity(delivered, omit_root_dimensions=True)
                    and after.get('viewBox') == delivered.get('viewBox'),
                    'Four-table direct delivered SVG changed after the measured transaction')
            summary = validate_continuation_direct_positive(original, delivered, row, pair, require)
        else:
            require(row.get('attributesRestored') is True and original.attrib == after.attrib,
                    'Four-table direct root attributes were not restored')
            if name == 'namespace-rollback':
                require(original.get('{urn:zugumi:retained}state') == after.get('{urn:zugumi:retained}state') == 'original',
                        'Four-table direct namespace attribute was not restored')
            if name in FAULT_CONTROLS:
                require(row['trips'] > 0, 'Four-table declared late fault did not reach its mutation')
                if name in {'late-route-throw', 'late-measurement-throw', 'namespace-rollback'}:
                    require(row['errors'], 'Four-table injected exception was not observed')
            else:
                require(row['trips'] == row['routeWrites'] == 0,
                        'Four-table unsupported input reached a route rewrite')
    return summary


def _validate_environment(data, identities, require):
    path = Path(__file__).with_name('browser-lock.json')
    raw = path.read_bytes()
    require(identities.get('scripts/browser-lock.json') == sha256(raw).hexdigest(),
            'Four-table browser lock differs from the independent reader')
    lock, environment = json.loads(raw), data.get('browser')
    require(isinstance(environment, dict) and environment.get('engine') in ('chromium', 'webkit'),
            'Four-table browser engine is missing')
    engine = environment['engine']
    require(all(environment.get(field) == lock[field] for field in (engine, 'playwrightPython', 'pillowPython')),
            'Four-table browser or measurement dependency is not pinned')
    fonts = environment.get('fonts')
    require(isinstance(fonts, dict) and set(fonts) == set(lock['fonts']), 'Four-table font inventory differs')
    for name, checksum in lock['fonts'].items():
        face = fonts[name]
        require(isinstance(face, dict) and face.get('family') == name and face.get('sha256') == checksum
                and all(face.get(field) == value for field, value in lock['fontFaces'][name].items()),
                'Four-table font bytes or selected Japanese face differ')


def validate_continuation_data(data, identities, require, read, *, target_only=False, expected_version='0.1.0-rc.41'):
    require(isinstance(data, dict) and data.get('kind') == 'er-staggered-continuation-comparison'
            and data.get('passed') is True and data.get('version') == expected_version
            and data.get('strictEnvironment') is True and data.get('targetOnly') is target_only
            and data.get('failures') == data.get('pageErrors') == data.get('externalRequests') == []
            and data.get('completeReleaseAcceptance') is False,
            'Four-table focused execution did not complete, or claims release acceptance')
    require(data.get('baselineVersion') == '0.1.0-rc.40' and data.get('baselineAccepted') is False
            and data.get('baselineSourceCommit') == BASELINE_SOURCE
            and data.get('baselineCoreSHA256') == BASELINE_CORE == identities.get('baseline-rc40-frozen/zugumi.js')
            and data.get('baselineModuleSHA256') == BASELINE_MODULE == identities.get('baseline-rc40-frozen/index.js'),
            'Four-table unaccepted RC40 checkpoint identity differs')
    require(data.get('coreSHA256') == identities.get('dist/zugumi.js')
            and data.get('moduleSHA256') == identities.get('dist/index.js'), 'Four-table candidate distribution differs')
    expected = continuation_conditions()
    if target_only:
        expected = {key: value for key, value in expected.items() if key == 'upper-A5-10'}
    required = {name for name in identities if name.startswith('src/') and name.endswith('.ts')}
    required.update(path for path, _request, _expectation in expected.values())
    required.update({'package.json', 'bun.lock', 'scripts/browser_env.py', 'scripts/browser-lock.json',
        'tests/inspect_er_staggered_continuation.py', 'tests/er_staggered_continuation_cases.py',
        'tests/er_staggered_continuation_controls.py', 'tests/browser_er_staggered_continuation.ts',
        'tests/browser_er_continuation_ports.js', 'tests/browser_er_continuation_paint.js',
        'tests/browser_er_staggered_geometry.js', 'tests/browser_er_staggered_paint.js',
        'tests/inspect_er_staggered_branch.py', 'tests/inspect_er_four_table_fit.py',
        'tests/inspect_er_cell_padding.py', 'tests/inspect_er_paper_fit.py', 'tests/inspect_er_visibility.py',
        'tests/browser_er_visibility.js', 'tests/er_evidence_inputs.py', 'comparison/vendor/mermaid-12.2.0.min.js'})
    hashes = data.get('inputSHA256')
    require(isinstance(hashes, dict) and required <= set(hashes)
            and all(name in identities and value == identities[name] for name, value in hashes.items()),
            'Four-table source or measurement input inventory differs')
    _validate_environment(data, identities, require)
    cases = data.get('cases')
    require(isinstance(cases, dict) and set(cases) == set(expected)
            and type(data.get('conditions')) is int and data['conditions'] == len(expected),
            'Four-table public request matrix is incomplete')
    roots = {}
    for name, (source_file, request, expectation) in expected.items():
        pair = cases[name]
        require(isinstance(pair, dict) and pair.get('sourceFile') == source_file
                and pair.get('expectation') == expectation and isinstance(pair.get('source'), str)
                and same_json(pair.get('request'), request)
                and sha256(pair['source'].encode()).hexdigest() == pair.get('sourceSHA256') == identities.get(source_file),
                'Four-table source or named request differs: ' + name)
        roots[name] = {}
        for phase in ('previous', 'control', 'after'):
            row = pair.get(phase)
            actual_request = request if phase == 'after' else {**request, 'erRankPolicy': 'separate'}
            require(isinstance(row, dict) and row.get('ok') is True and row.get('sourcePreserved') is True
                    and row.get('broken') == [] and type(row.get('fits')) is bool,
                    'Four-table rendering did not preserve complete measured source')
            root = read(row.get('svgFile'), row.get('svgSHA256'))
            roots[name][phase] = root
            _phase(root, row, {**pair, 'request': actual_request}, require)
            marked = [el for el in root.iter() if MARK in el.attrib]
            require(type(row.get('continuationCount')) is int and row['continuationCount'] == len(marked)
                    and row.get('reopenedContinuationCount') == len(marked) and len(marked) in (0, 4)
                    and all(el.get(MARK) == 'true' and 'node' in classes(el)
                            and el.get('data-zg-er-row-layout') == 'stacked' for el in marked),
                    'Four-table applied claim differs from saved node marks')
            native = row.get('native', {})
            policy = actual_request.get('erRankPolicy')
            if policy == POLICY:
                require(native.get('erRankPolicy') == POLICY and native.get('erStaggeredApplied') is bool(marked),
                        'Four-table native policy summary differs from its SVG')
            else:
                require(not marked, 'Four-table layout affected another policy')
                if policy == 'staggered':
                    require(native.get('erRankPolicy') == 'staggered' and native.get('erStaggeredApplied') is False,
                            'Existing three-table policy metadata changed on four tables')
                else:
                    require('erRankPolicy' not in native and 'erStaggeredApplied' not in native,
                            'Separate/default four-table output acquired opt-in metadata')
            require(same_geometry(row.get('captions'), row.get('reopenedTables', {}).get('captions'))
                    and same_geometry(row.get('padding'), row.get('reopenedPadding'))
                    and same_geometry(row.get('branchRoutes'), row.get('reopenedBranchRoutes')),
                    'Four-table reopened captions, gutters or route measurements differ')
            if 'pngFile' in row or 'pngSHA256' in row:
                picture = read(row.get('pngFile'), row.get('pngSHA256'), svg=False)
                require(picture.startswith(b'\x89PNG\r\n\x1a\n'), 'Four-table screenshot is not a saved PNG')
        previous, control, after = (pair[phase] for phase in ('previous', 'control', 'after'))
        records_equal(previous, control, require)
        records_equal(control, after, require)
        validate_continuation_retained(previous, control, require)
        require((not previous['fits'] or after['fits']) and (not control['fits'] or after['fits']),
                'Four-table optional layout lost an existing physical paper fit')
        require(expectation != 'apply' or after['continuationCount'] == 4,
                'Nominated A5 / 10 pt four-table layout was not selected')
        require(expectation != 'retain' or after['continuationCount'] == 0,
                'A protected four-table request used the optional layout')
        if after['continuationCount']:
            validate_continuation_paint_identity(roots[name]['control'], roots[name]['after'], pair, require)
            validate_continuation_geometry(roots[name]['after'], after, pair, require)
        else:
            validate_continuation_retained(control, after, require)
    if target_only:
        require(data.get('directControls') == {}, 'A target-only receipt claims direct fault coverage')
    else:
        validate_continuation_controls(data, require, read)
    return cases, roots


def validate_continuation_stage(stage, output, identities, *, expected_version='0.1.0-rc.41'):
    path = output / stage.artifact
    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ': ' + message)
    require(stage.baseline == 'rc40-frozen', 'Four-table stage has no frozen unaccepted RC40 checkpoint role')
    return validate_continuation_data(json.loads(path.read_text()), identities, require, file_reader(path.parent, require),
                                      expected_version=expected_version)


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--dist', type=Path)
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--expected-version', choices=('0.1.0-rc.41', '0.1.0-rc.42', '1.0.0'), default='0.1.0-rc.41')
    args = parser.parse_args()
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(not args.output.exists(), 'Independent readback output already exists')
    require(json.loads((args.source / 'package.json').read_text())['version'] == args.expected_version,
            'Focused candidate source version differs')
    raw = args.receipt.read_bytes()
    data = json.loads(raw)
    identities = {path.relative_to(args.source).as_posix(): sha256(path.read_bytes()).hexdigest()
                  for path in (args.source / 'src').rglob('*.ts')}
    from package_oss_handoff import safe_name
    for name in data.get('inputSHA256', {}):
        safe_name(name)
        path = args.source / name
        require(path.is_file() and not path.is_symlink(), 'Independent source input is not a regular file')
        identities[name] = sha256(path.read_bytes()).hexdigest()
    for role, folder in (('dist', args.dist or args.source / 'dist'), ('baseline-rc40-frozen', args.previous_dist)):
        for name in ('zugumi.js', 'index.js'):
            identities[f'{role}/{name}'] = sha256((folder / name).read_bytes()).hexdigest()
    cases, _roots = validate_continuation_data(data, identities, require,
        file_reader(args.receipt.parent, require), target_only=args.target_only,
        expected_version=args.expected_version)
    summary = dict(kind='er-staggered-continuation-independent-readback', passed=True,
        version=data['version'], engine=data['browser']['engine'], targetOnly=args.target_only,
        conditions=len(cases), applied=[name for name, pair in cases.items() if pair['after']['continuationCount'] == 4],
        directControls=len(data['directControls']), sourceReceiptSHA256=sha256(raw).hexdigest(),
        readerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), coreSHA256=data['coreSHA256'],
        moduleSHA256=data['moduleSHA256'], baselineSourceCommit=BASELINE_SOURCE, baselineAccepted=False,
        completeReleaseAcceptance=False, exactContinuousInkIdentityClaimed=False)
    if not args.target_only:
        row = data['directControls']['positive-10']
        original = ET.parse(args.receipt.parent / row['beforeSVGFile']).getroot()
        delivered = ET.parse(args.receipt.parent / row['deliveredSVGFile']).getroot()
        summary['directNumerics'] = validate_continuation_numerics(original, delivered, row, cases['upper-A5-10'], require)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        stream.write(json.dumps(summary, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    _main()
