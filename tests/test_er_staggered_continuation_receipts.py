"""Reject optimistic four-table receipts and altered saved geometry.

Fixtures are deliberately small SVGs. They do not copy release measurements or
call the production planner, so a changed writer cannot silently update their
expected source ownership, outside paths or numerical clipping contract.
"""
from contextlib import redirect_stderr
from copy import deepcopy
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
from er_plain_branch_receipts import GEOMETRY_ATTRIBUTES
from er_staggered_continuation_cases import conditions
from er_staggered_continuation_controls import NAMES
from er_staggered_continuation_receipts import (
    BASELINE_CORE, BASELINE_MODULE, CONTROL_NAMES, MARK, POLICY, TARGET,
    _bind_direct_original, _browser_rectangle, _control_source, _expected_route_owners,
    _float32, _marker_local_ink, _original_float32, _points, continuation_conditions, continuation_roles,
    source_records, validate_continuation_controls, validate_continuation_data,
    validate_continuation_geometry, validate_continuation_numerics,
    validate_continuation_paint, validate_continuation_paint_identity, validate_continuation_retained,
    validate_continuation_stage, validate_saved_continuation_geometry,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def snapshot(root):
    elements = list(root.iter())
    index = {element: i for i, element in enumerate(elements)}
    parents = {child: index[parent] for parent in elements for child in parent}
    return [dict(tag=element.tag.rsplit('}', 1)[-1], parent=parents.get(element, -1),
                 attributes={key: value for key, value in element.attrib.items() if key in GEOMETRY_ATTRIBUTES})
            for element in elements]


def geometry_fixture():
    namespace = 'http://www.w3.org/2000/svg'
    root = ET.Element('{' + namespace + '}svg', {'viewBox': '-10 -10 540 550', 'width': '405pt', 'height': '412.5pt'})
    coordinates = dict(ACCOUNT=(0, 300, 300, 400), LEDGER=(220, 150, 320, 230),
                       ARCHIVE=(220, 450, 320, 530), REVIEW=(330, 0, 430, 80))
    audit = dict(traversals=[], tableContacts=[], nodes=[], paths=[], endpointOwners=[],
                 viewBox=dict(x=-10, y=-10, width=540, height=550))
    for index, (name, (left, top, right, bottom)) in enumerate(coordinates.items()):
        node = ET.SubElement(root, '{' + namespace + '}g', {'class': 'node', 'id': f'entity-{name}-{index}',
                            MARK: 'true', 'data-zg-er-row-layout': 'stacked'})
        outer = ET.SubElement(node, '{' + namespace + '}g', {'class': 'outer-path'})
        for stroke in ('none', 'rgb(48, 52, 55)'):
            ET.SubElement(outer, '{' + namespace + '}path', {'d': f'M{left},{top} H{right} V{bottom} H{left} Z',
                          'fill': 'white', 'stroke': stroke, 'stroke-width': '1'})
        title = ET.SubElement(node, '{' + namespace + '}g', {'class': 'label name'})
        ET.SubElement(title, '{' + namespace + '}text').text = name
        audit['nodes'].append(dict(id=node.get('id'), name=name, left=left, top=top, right=right, bottom=bottom, stroke=1))
    routes = (
        ('ACCOUNT', 'LEDGER', 'M300,325 L500,325 L500,275 L170,275 L170,190 L220,190'),
        ('ACCOUNT', 'ARCHIVE', 'M300,375 L480,375 L480,425 L190,425 L190,490 L220,490'),
        ('LEDGER', 'REVIEW', 'M320,190 L520,190 L520,120 L300,120 L300,40 L330,40'),
    )
    for index, (start, end, raw) in enumerate(routes):
        identity = f'id_entity-{start}-{list(coordinates).index(start)}_entity-{end}-{list(coordinates).index(end)}_{index}'
        path = ET.SubElement(root, '{' + namespace + '}path', {'class': 'relationshipLine', 'data-id': identity,
                             'd': raw, 'stroke': 'rgb(48, 52, 55)', 'stroke-width': '1', 'fill': 'none'})
        points = _points(path, {path: root}, require)
        audit['paths'].append(dict(id=identity, points=points, stroke=1))
        owners = []
        for point, name in ((points[0], start), (points[-1], end)):
            distances = sorted((math.hypot(max(a-point['x'], 0, point['x']-c), max(b-point['y'], 0, point['y']-d)), owner)
                for owner, (a, b, c, d) in coordinates.items())
            owners.append(dict(owner=name, distance=distances[0][0], secondDistance=distances[1][0]))
        audit['endpointOwners'].append(dict(id=identity, owners=owners))
    row = dict(staggeredGeometry=audit, reopenedStaggeredGeometry=deepcopy(audit), geometry=snapshot(root),
               reopenedGeometry=snapshot(root), captions=[], visibility=dict(markers=[]))
    tables = [dict(name=name, box=dict(x=a, y=b, width=c-a, height=d-b)) for name, (a, b, c, d) in coordinates.items()]
    pair = dict(source=(ROOT / TARGET).read_text(), request=dict(paper='A5', fit='auto', orientation='preserve',
                minFontSizePt=10, erRankPolicy=POLICY), control=dict(tables=tables))
    return root, row, pair


def paint_fixture(pair):
    markers, parts = [], []
    for edge, owners in _expected_route_owners(pair, require).items():
        for side, owner in zip(('start', 'end'), owners):
            markers.append(dict(edgeId=edge, side=side, parts=[{}]))
            parts.append(dict(edge=edge, side=side, part=0, samples=100, visible=80,
                occludedByNode={owner: 20}, occludedByOtherShape=0, visibleTextContacts={},
                visibleOtherRouteContacts={}, visibleOtherMarkerContacts={}, outsideViewBox=0))
    audit = dict(samplingStep=.5, parts=parts, visibleTextContacts=0, visibleOtherRouteContacts=0,
                 visibleOtherMarkerContacts=0, outsideViewBox=0)
    return dict(visibility=dict(markers=markers), paintAudit=audit, reopenedPaintAudit=deepcopy(audit))


def measured_fixture():
    root, geometry, pair = geometry_fixture()
    row = paint_fixture(pair)
    source, _edges, _direction = source_records(pair['source'], require)
    tables = deepcopy(pair['control']['tables'])
    for table in tables:
        table.update(layout='stacked', rows=[dict(cells=[dict(text=value, lines=[value], fontPt=10)
                     for value in record]) for record in source[table['name']]])
    branch = dict(crossings=[], horizontalTangents=True)
    row.update(fits=True, continuationCount=4, tables=tables, actualSmallestTextPt=10,
        native=dict(erRankPolicy=POLICY, erStaggeredApplied=True, sourceDirection='LR', selectedDirection='LR'),
        diagnostics=[], branchRoutes=branch, reopenedBranchRoutes=deepcopy(branch),
        routes=dict(crossingPairs=[], nodeTraversals=[]))
    row['visibility'].update(unknown=[], idsUnique=True, labelsMapped=True, captionConflicts=[],
                            markerInkTextContacts=0, opaqueOccludedInkSamples=0)
    return root, row, pair


def numerical_fixture():
    root, geometric, pair = geometry_fixture()
    namespace = '{http://www.w3.org/2000/svg}'
    defs = ET.SubElement(root, namespace + 'defs')
    for name, ref_x, ref_y, path in (('start', 0, 9, 'M9,0 L9,18 M15,0 L15,18'),
                                   ('end', 3, 5, 'M0,0 L0,10 M6,0 L6,10')):
        marker = ET.SubElement(defs, namespace + 'marker', {'id': name, 'refX': str(ref_x), 'refY': str(ref_y),
            'markerWidth': '18', 'markerHeight': '18', 'orient': 'auto', 'fill': 'none', 'stroke': 'black'})
        ET.SubElement(marker, namespace + 'path', {'d': path})
    nodes = [{key: value for key, value in node.items() if key not in ('id', 'stroke')} for node in geometric['staggeredGeometry']['nodes']]
    boxes = {node['name']: {key: value for key, value in node.items() if key != 'name'} for node in nodes}
    owners = _expected_route_owners(pair, require)
    ports, parts = [], []
    for path in [el for el in root if 'relationshipLine' in el.get('class', '').split()]:
        path.set('marker-start', 'url(#start)')
        path.set('marker-end', 'url(#end)')
        points = _points(path, {path: root}, require)
        identity = path.get('data-id')
        endpoints = []
        for index, (side, point, owner) in enumerate(zip(('start', 'end'), (points[0], points[-1]), owners[identity])):
            box = boxes[owner]
            distances = sorted((math.hypot(max(v['left']-point['x'], 0, point['x']-v['right']),
                max(v['top']-point['y'], 0, point['y']-v['bottom'])), key) for key, v in boxes.items())
            endpoints.append(dict(side=side, owner=owner, parsedLocal=deepcopy(point), actualLocal=deepcopy(point),
                point=deepcopy(point), gap=0, relativeY=(point['y']-(box['top']+box['bottom'])/2)/(box['bottom']-box['top']),
                tangent=dict(x=.02, y=0), nearest=dict(name=distances[0][1], distance=distances[0][0]),
                secondNearest=dict(name=distances[1][1], distance=distances[1][0])))
            if side == 'start':
                visible = [f'{x},{y/2+.25}' for y in range(36) for x in (8.75, 9.25, 14.75, 15.25)]
                hidden, clip, ink = [], None, dict(left=7, right=17, top=-2, bottom=20)
            else:
                visible = [f'{x},{y/2+.25}' for y in range(20) for x in (-.25, .25)]
                hidden = [f'{x},{y/2+.25}' for y in range(20) for x in (5.75, 6.25)]
                clip, ink = dict(left=3, right=8, top=-2, bottom=12), dict(left=-2, right=8, top=-2, bottom=12)
            parts.append(dict(edge=identity, side=side, part=0, samples=len(visible)+len(hidden), visible=len(visible),
                visibleSamples=visible, ownOccludedSamples=hidden, sourceOwner=owner, ownedMaskRoot=deepcopy(box),
                ownedMaskClip=clip, markerLocalInk=ink, rootUnitsPerMarkerUnit=1, physicalPtPerRootUnit=.75,
                occludedByNode={owner: len(hidden)} if hidden else {}, occludedByOtherShape=0,
                visibleTextContacts={}, visibleOtherRouteContacts={}, visibleOtherMarkerContacts={}, outsideViewBox=0))
        ports.append(dict(id=identity, d=path.get('d'), matrix=dict(a=1, b=0, c=0, d=1, e=0, f=0), ports=endpoints))
    port_audit = dict(nodes=nodes, paths=ports, physicalPtPerRootUnit=.75)
    paint = dict(numericalToleranceApplied=False, samplingStep=.5, parts=parts)
    row = dict(portAuditBefore=deepcopy(port_audit), portAuditAfter=port_audit, reopenedPortAudit=deepcopy(port_audit),
        rawPaintBefore=deepcopy(paint), rawPaintAfter=paint, reopenedRawPaint=deepcopy(paint),
        paintAudit=dict(parts=deepcopy(parts)))
    return root, deepcopy(root), row, pair


def paint_identity_fixture():
    root, _delivered, _row, pair = numerical_fixture()
    tables, _edges, _direction = source_records(pair['source'], require)
    nodes = [el for el in root if 'node' in el.get('class', '').split()]
    paths = [el for el in root if 'relationshipLine' in el.get('class', '').split()]
    others = [el for el in root if el not in nodes and el not in paths]
    root[:] = [*paths, *nodes, *others]
    for node, records in zip(nodes, tables.values()):
        for index, _record in enumerate(records):
            group = ET.SubElement(node, '{http://www.w3.org/2000/svg}g', {'class': 'row-rect-' + ('odd' if index % 2 else 'even')})
            for stroke in ('none', 'black'):
                ET.SubElement(group, '{http://www.w3.org/2000/svg}path',
                    {'d': 'M0,0 H20 V10 H0 Z', 'fill': 'white', 'stroke': stroke, 'stroke-width': '1'})
    return root, deepcopy(root), pair


class ContinuationReceiptTests(unittest.TestCase):
    def test_readback_cli_accepts_stable_and_historical_versions_but_still_requires_frozen_rc40(self):
        from er_staggered_continuation_receipts import _main
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            dist = source / 'dist'
            dist.mkdir()
            for name in ('zugumi.js', 'index.js'):
                (dist / name).write_text('fictional asset')
            receipt = source / 'receipt.json'
            output = source / 'readback.json'
            argv = ['reader', '--source', str(source), '--previous-dist', str(dist),
                    '--receipt', str(receipt), '--output', str(output)]
            for version, options in (('0.1.0-rc.41', []), ('0.1.0-rc.42', ['--expected-version', '0.1.0-rc.42']),
                                     ('1.0.0', ['--expected-version', '1.0.0'])):
                (source / 'package.json').write_text(json.dumps({'version': version}))
                receipt.write_text(json.dumps(dict(kind='er-staggered-continuation-comparison',
                    passed=True, version=version, strictEnvironment=True, targetOnly=False, failures=[],
                    pageErrors=[], externalRequests=[], completeReleaseAcceptance=False,
                    baselineVersion='0.1.0-rc.42')))
                with self.subTest(version=version), patch.object(sys, 'argv', argv + options), \
                        self.assertRaisesRegex(ValueError, 'unaccepted RC40 checkpoint identity differs'):
                    _main()
            with patch.object(sys, 'argv', argv + ['--expected-version', '1.0.1']), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as rejected:
                _main()
            self.assertEqual(rejected.exception.code, 2)
            self.assertFalse(output.exists())

    def test_independent_request_and_fault_matrix(self):
        produced = {case['id']: (case['sourceFile'], {key: value for key, value in case.items()
            if key not in ('id', 'sourceFile', 'expectation')}, case['expectation']) for case in conditions()}
        self.assertEqual(continuation_conditions(), produced)
        self.assertEqual(len(produced), 26)
        self.assertEqual(CONTROL_NAMES, set(NAMES))
        self.assertEqual(len(CONTROL_NAMES), 45)

    def test_source_cardinality_mutation_changes_only_the_first_occurrence(self):
        source = (ROOT / TARGET).read_text()
        changed = _control_source(source, 'source-cardinality')
        self.assertEqual(changed.count('ACCOUNT |o--o{'), 1)
        self.assertEqual(changed.count('ACCOUNT ||--o{'), 1)

    def test_accepts_complete_saved_four_table_geometry(self):
        validate_saved_continuation_geometry(*geometry_fixture(), require)

    def test_rejects_saved_route_change_even_with_optimistic_empty_contact_lists(self):
        for mutated in ('M300,325 L500,325 L500,350 L170,350 L170,190 L220,190',
                        'M300,325 L500,325 L500,275 L170,275 L170,190 L220,190 L0,0'):
            root, row, pair = geometry_fixture()
            next(el for el in root if 'relationshipLine' in el.get('class', '').split()).set('d', mutated)
            with self.assertRaises(ValueError):
                validate_saved_continuation_geometry(root, row, pair, require)

    def test_reconstructs_route_points_when_both_geometry_snapshots_are_updated(self):
        root, row, pair = geometry_fixture()
        path = next(el for el in root if 'relationshipLine' in el.get('class', '').split())
        path.set('d', path.get('d').replace('L500,275', 'L500,350'))
        row['geometry'] = row['reopenedGeometry'] = snapshot(root)
        with self.assertRaises(ValueError):
            validate_saved_continuation_geometry(root, row, pair, require)

    def test_rejects_changed_rectangle_and_forged_table_measurement(self):
        root, row, pair = geometry_fixture()
        node = next(el for el in root if 'node' in el.get('class', '').split())
        node[0][0].set('d', 'M0,300 H310 V400 H0 Z')
        row['geometry'] = row['reopenedGeometry'] = snapshot(root)
        with self.assertRaises(ValueError):
            validate_saved_continuation_geometry(root, row, pair, require)

    def test_rejects_relationship_fill_ink(self):
        root, row, pair = geometry_fixture()
        path = next(el for el in root if 'relationshipLine' in el.get('class', '').split())
        path.set('fill', 'red')
        with self.assertRaisesRegex(ValueError, 'closed fill'):
            validate_saved_continuation_geometry(root, row, pair, require)

    def test_rejects_inline_fill_or_clipping_even_with_updated_geometry_receipts(self):
        for field, value in (('style', 'fill:red'), ('clip-path', 'url(#hidden)'),
                             ('mask', 'url(#hidden)'), ('filter', 'url(#hidden)'), ('opacity', '0')):
            root, row, pair = geometry_fixture()
            path = next(el for el in root if 'relationshipLine' in el.get('class', '').split())
            path.set(field, value)
            row['geometry'] = row['reopenedGeometry'] = snapshot(root)
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_saved_continuation_geometry(root, row, pair, require)

    def test_rejects_terminal_owner_change(self):
        root, row, pair = geometry_fixture()
        pair['source'] = pair['source'].replace('LEDGER }o--|| REVIEW', 'ARCHIVE }o--|| REVIEW')
        if pair['source'] == (ROOT / TARGET).read_text():
            pair['source'] = pair['source'].replace('LEDGER', 'SWAPPED', 1)
        with self.assertRaises(ValueError):
            validate_saved_continuation_geometry(root, row, pair, require)

    def test_rejects_lower_tied_or_nonfinite_original_continuation(self):
        for kind in ('lower', 'tie', 'nonfinite'):
            _root, _row, pair = geometry_fixture()
            upper = pair['control']['tables'][1]['box']
            upper['y'] = {'lower': 600, 'tie': 450, 'nonfinite': math.nan}[kind]
            with self.assertRaises(ValueError):
                continuation_roles(pair, require)

    def test_accepts_requested_floor_and_rejects_optimistic_flags(self):
        with patch('er_staggered_continuation_receipts.validate_saved_continuation_geometry'), \
             patch('er_staggered_continuation_receipts.validate_continuation_gutters'):
            validate_continuation_geometry(*measured_fixture(), require)
            for field, value in (('fits', False), ('continuationCount', 3), ('actualSmallestTextPt', 9)):
                root, row, pair = measured_fixture()
                row[field] = value
                with self.assertRaises(ValueError):
                    validate_continuation_geometry(root, row, pair, require)
            root, row, pair = measured_fixture()
            row['tables'][0]['rows'][1]['cells'][1]['lines'] = ['organization', 'identifier']
            with self.assertRaises(ValueError):
                validate_continuation_geometry(root, row, pair, require)

    def test_rejects_missing_marker_or_foreign_owned_occlusion(self):
        pair = geometry_fixture()[2]
        for change in ('missing', 'owner', 'contact', 'count'):
            row = paint_fixture(pair)
            if change == 'missing':
                row['paintAudit']['parts'].pop()
            elif change == 'owner':
                row['paintAudit']['parts'][0]['occludedByNode'] = {'REVIEW': 20}
            elif change == 'contact':
                row['paintAudit']['parts'][0]['visibleTextContacts'] = {'accountIdentifier': 1}
            else:
                row['paintAudit']['parts'][0]['samples'] = 101
            row['reopenedPaintAudit'] = deepcopy(row['paintAudit'])
            with self.assertRaises(ValueError):
                validate_continuation_paint(row, pair, require)

    def test_compares_saved_paint_by_complete_source_owned_roles(self):
        validate_continuation_paint_identity(*paint_identity_fixture(), require)

    def test_rejects_invisible_or_recolored_routes_without_trusting_receipt_paint(self):
        for field, value in (('stroke', 'transparent'), ('stroke', 'red'), ('stroke-width', '9')):
            before, after, pair = paint_identity_fixture()
            next(el for el in after if 'relationshipLine' in el.get('class', '').split()).set(field, value)
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, 'effective saved paint changed'):
                validate_continuation_paint_identity(before, after, pair, require)

    def test_rejects_changed_table_fill_outline_record_or_marker_parent_paint(self):
        for role in ('table-fill', 'outline', 'record', 'marker'):
            before, after, pair = paint_identity_fixture()
            node = next(el for el in after if 'node' in el.get('class', '').split())
            if role == 'table-fill':
                node[0][0].set('fill', 'black')
            elif role == 'outline':
                node[0][1].set('stroke', 'red')
            elif role == 'record':
                next(el for el in node if el.get('class', '').startswith('row-rect-'))[0].set('fill', 'black')
            else:
                next(el for el in after.iter() if el.tag.endswith('}marker')).set('stroke', 'transparent')
            with self.subTest(role=role), self.assertRaisesRegex(ValueError, 'effective saved paint changed'):
                validate_continuation_paint_identity(before, after, pair, require)

    def test_source_owner_must_still_paint_after_its_relation_marker(self):
        before, after, pair = paint_identity_fixture()
        path = next(el for el in after if 'relationshipLine' in el.get('class', '').split())
        after.remove(path)
        after.append(path)
        with self.assertRaisesRegex(ValueError, 'owner no longer paints after'):
            validate_continuation_paint_identity(before, after, pair, require)

    def test_accepts_independently_reconstructed_ports_masks_and_sample_sets(self):
        result = validate_continuation_numerics(*numerical_fixture(), require)
        self.assertTrue(result['rawSampleSetsEqual'])
        self.assertEqual(result['maximumContinuousClipDifference'], 0)
        self.assertFalse(result['exactContinuousInkIdentityClaimed'])

    def test_only_original_svg_endpoint_reconstruction_allows_an_exact_float32_tie(self):
        local = 493.96803283691406
        low, high = 493.968017578125, 493.968048095703125
        self.assertEqual(_float32(local), low)
        self.assertEqual(_original_float32(local, low), low)
        self.assertEqual(_original_float32(local, high), high)
        self.assertEqual(_original_float32(local - 1e-12, high), low)
        self.assertEqual(_original_float32(local, high + 1e-12), low)

    def test_rejects_actual_endpoint_shift_despite_unchanged_path_bytes(self):
        original, delivered, row, pair = numerical_fixture()
        port = row['portAuditAfter']['paths'][0]['ports'][0]
        port['actualLocal']['x'] += .01
        port['point']['x'] += .01
        row['reopenedPortAudit'] = deepcopy(row['portAuditAfter'])
        with self.assertRaisesRegex(ValueError, 'Float32'):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_ceiling_is_not_a_general_endpoint_movement_allowance(self):
        original, delivered, row, pair = numerical_fixture()
        path = next(el for el in delivered if 'relationshipLine' in el.get('class', '').split())
        path.set('d', path.get('d').replace('M300,325', 'M300.0001,325'))
        audit = row['portAuditAfter']['paths'][0]
        audit['d'] = path.get('d')
        port = audit['ports'][0]
        port['parsedLocal']['x'] = 300.0001
        port['actualLocal']['x'] = port['point']['x'] = _float32(300.0001)
        port['gap'] = port['point']['x'] - 300
        port['nearest']['distance'] = port['gap']
        row['reopenedPortAudit'] = deepcopy(row['portAuditAfter'])
        with self.assertRaises(ValueError):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_rejects_changed_raw_sample_sets_when_counts_are_identical(self):
        original, delivered, row, pair = numerical_fixture()
        part = row['rawPaintAfter']['parts'][1]
        part['visibleSamples'][0], part['ownOccludedSamples'][0] = part['ownOccludedSamples'][0], part['visibleSamples'][0]
        row['reopenedRawPaint'] = deepcopy(row['rawPaintAfter'])
        with self.assertRaisesRegex(ValueError, 'sample set changed'):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_rejects_optimistic_clips_even_when_both_phases_claim_equality(self):
        for field in ('ownedMaskClip', 'markerLocalInk', 'ownedMaskRoot'):
            original, delivered, row, pair = numerical_fixture()
            for phase in ('rawPaintBefore', 'rawPaintAfter'):
                row[phase]['parts'][1][field]['left'] += .01
            row['reopenedRawPaint'] = deepcopy(row['rawPaintAfter'])
            with self.assertRaises(ValueError):
                validate_continuation_numerics(original, delivered, row, pair, require)

    def test_rejects_false_owned_mask_sample_classification_in_both_phases(self):
        original, delivered, row, pair = numerical_fixture()
        for phase in ('rawPaintBefore', 'rawPaintAfter'):
            part = row[phase]['parts'][1]
            part['visibleSamples'][0], part['ownOccludedSamples'][0] = part['ownOccludedSamples'][0], part['visibleSamples'][0]
        row['reopenedRawPaint'] = deepcopy(row['rawPaintAfter'])
        with self.assertRaisesRegex(ValueError, 'owned-mask classification'):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_rejects_paint_counts_that_disagree_with_raw_sets(self):
        original, delivered, row, pair = numerical_fixture()
        row['paintAudit']['parts'][0]['visible'] -= 1
        with self.assertRaisesRegex(ValueError, 'separate paint observer'):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_rejects_non_source_port_owner(self):
        original, delivered, row, pair = numerical_fixture()
        row['portAuditAfter']['paths'][0]['ports'][1]['owner'] = 'ARCHIVE'
        row['reopenedPortAudit'] = deepcopy(row['portAuditAfter'])
        with self.assertRaises(ValueError):
            validate_continuation_numerics(original, delivered, row, pair, require)

    def test_binds_float32_rectangles_without_a_free_geometric_epsilon(self):
        root = ET.fromstring('<g transform="translate(294.0120849609375,562.250636100769)">'
            '<path d="M-80,-38.25006580352783 H80 V38.25006580352783 H-80 Z"/></g>')
        result = _browser_rectangle(root[0], {root[0]: root}, require)
        self.assertEqual(result, dict(left=214.0120849609375, right=374.0120849609375,
                                     top=524.000545501709, bottom=600.500675201416))

    def test_rebuilds_quadratic_marker_extrema(self):
        root = ET.fromstring('<marker stroke="black" fill="none"><path d="M21,18 Q39,0 57,18 Q39,36 21,18"/></marker>')
        self.assertEqual(_marker_local_ink(root[0], {root[0]: root}, require), dict(left=19, right=59, top=7, bottom=29))

    def test_direct_normalizer_rejects_unreported_preexisting_path_change(self):
        root, _row, _pair = geometry_fixture()
        for el in root.iter():
            el.attrib.pop(MARK, None)
        original = deepcopy(root)
        _bind_direct_original(root, original, 'source-empty', require)
        next(el for el in original if 'relationshipLine' in el.get('class', '').split()).set('stroke-width', '4')
        with self.assertRaisesRegex(ValueError, 'named injection'):
            _bind_direct_original(root, original, 'source-empty', require)

    def test_direct_normalizer_requires_the_named_fill_mutation(self):
        root, _row, _pair = geometry_fixture()
        original = deepcopy(root)
        with self.assertRaises(ValueError):
            _bind_direct_original(root, original, 'relationship-fill', require)
        next(el for el in original if 'relationshipLine' in el.get('class', '').split()).set('style', 'fill: rgb(255, 0, 0);')
        _bind_direct_original(root, original, 'relationship-fill', require)

    def test_rejects_incomplete_fault_matrix(self):
        with self.assertRaisesRegex(ValueError, 'matrix is incomplete'):
            validate_continuation_controls(dict(directControls={}), require, lambda *_a, **_k: None)

    def test_rejects_release_acceptance_or_accepted_checkpoint_claim(self):
        data = dict(kind='er-staggered-continuation-comparison', passed=True, version='0.1.0-rc.41',
            strictEnvironment=True, targetOnly=False, failures=[], pageErrors=[], externalRequests=[],
            completeReleaseAcceptance=True)
        with self.assertRaisesRegex(ValueError, 'release acceptance'):
            validate_continuation_data(data, {}, require, lambda *_a, **_k: None)
        data.update(completeReleaseAcceptance=False, baselineVersion='0.1.0-rc.40', baselineAccepted=True,
                    baselineCoreSHA256=BASELINE_CORE, baselineModuleSHA256=BASELINE_MODULE)
        with self.assertRaisesRegex(ValueError, 'unaccepted RC40 checkpoint'):
            validate_continuation_data(data, {}, require, lambda *_a, **_k: None)

    def test_retained_condition_cannot_hide_a_type_change(self):
        row = dict(continuationCount=0, native={}, tables=[], captions=[], routes={}, dimensions={}, fits=False,
                   diagnostics=[], textFloors=[], identifierBounds=[], visibility={}, text=[], edges=[], actualSmallestTextPt=10)
        changed = deepcopy(row)
        changed['actualSmallestTextPt'] = 9
        with self.assertRaises(ValueError):
            validate_continuation_retained(row, changed, require)


if __name__ == '__main__':
    unittest.main()
