"""Reject false plain-branch success, stale geometry and unexercised rollback."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
from er_plain_branch_receipts import (CONTROL_NAMES, FAULT_CONTROLS, plain_branch_conditions,
    validate_plain_branch_controls, validate_plain_branch_geometry, validate_saved_plain_branch_geometry)
from er_plain_branch_controls import NAMES
from inspect_er_plain_branch_width import conditions


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawing_pair(font=9):
    def row(name, key='PK'):
        return dict(cells=[dict(kind=kind, text=value, lines=[value], fontPt=font if value else None)
                          for kind, value in zip(('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'),
                                                 ('string', name, key, ''))])
    boxes = dict(OPERATOR=dict(x=0, y=30, width=300, height=100),
                 AUDIT_EVENT=dict(x=400, y=0, width=100, height=100),
                 DOCUMENT=dict(x=400, y=150, width=100, height=60))
    tables = [dict(name=name, box=box, rows=[row(name.lower() + 'Identifier')]) for name, box in boxes.items()]
    tables[0]['rows'].append(row('UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS', 'FK'))
    padding = dict(complete=True, minimumClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')},
                   minimumTitleClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')})
    branch = dict(crossings=[], horizontalTangents=True)
    before = dict(fits=True, diagnostics=[], actualSmallestTextPt=8.1465)
    after = dict(fits=True, diagnostics=[], plainBranchCount=3, tables=tables,
                 dimensions=dict(widthPt=492.077, heightPt=216.001), actualSmallestTextPt=font,
                 native=dict(sourceDirection='LR', selectedDirection='LR'),
                 padding=padding, reopenedPadding=deepcopy(padding),
                 visibility=dict(markerInkTextContacts=0, opaqueOccludedInkSamples=0, captionConflicts=[]),
                 routes=dict(crossingPairs=[], nodeTraversals=[]), branchRoutes=branch, reopenedBranchRoutes=deepcopy(branch))
    return before, after


def controls_fixture():
    controls = {}
    for name in CONTROL_NAMES:
        positive = name == 'positive'
        injected = name in FAULT_CONTROLS
        controls[name] = dict(accepted=positive, unchanged=not positive, attributesRestored=True,
            restores=0 if positive else 1, shapes=3 if name.startswith('first-') else 6,
            trips=1 if injected else 0, secondAccepted=False, secondUnchanged=True,
            beforeSVGFile=name + '-before.svg', beforeSVGSHA256='a' * 64,
            afterSVGFile=name + '-after.svg', afterSVGSHA256=('b' if positive else 'a') * 64)
    return dict(directControls=controls,
                cases={'long-word-A4-fixed-8': dict(sourceSHA256='c' * 64, before=dict(svgSHA256='d' * 64))},
                directControlInputs=dict(sourceSHA256='c' * 64, rawSVGFile='raw.svg', rawSVGSHA256='d' * 64,
                                         probeFile='probe.js', probeSHA256='e' * 64))


class PlainBranchReceiptTests(unittest.TestCase):
    def test_producer_and_reader_independently_declare_the_complete_matrix(self):
        produced = {row['id']: (row['sourceFile'], {key: value for key, value in row.items()
                    if key not in ('id', 'sourceFile', 'improve')}) for row in conditions()}
        self.assertEqual(produced, plain_branch_conditions())
        self.assertEqual(len(produced), 24)
        self.assertEqual({row['id'] for row in conditions() if row['improve']},
                         {'long-word-A4-auto-8', 'long-word-A4-auto-10'})
        self.assertEqual(CONTROL_NAMES, set(NAMES))
        self.assertEqual(len(CONTROL_NAMES), 28)

    def test_requires_reproduced_overflow_or_loss_of_ordinary_type(self):
        before, after = drawing_pair()
        validate_plain_branch_geometry(before, after, require)
        before.update(fits=False, actualSmallestTextPt=10, diagnostics=[dict(code='paper.overflow')])
        validate_plain_branch_geometry(before, after, require)
        for floor in (9, None, float('nan')):
            before.update(fits=True, actualSmallestTextPt=floor)
            with self.subTest(floor=floor), self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_requires_ordinary_nine_point_and_requested_ten_point_type(self):
        for font, floor in ((9, 8), (10, 10)):
            before, after = drawing_pair(font)
            validate_plain_branch_geometry(before, after, require, floor=floor)
        for font, floor in ((8.5, 8), (9, 10), (float('nan'), 8)):
            before, after = drawing_pair(font)
            with self.subTest(font=font, floor=floor), self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require, floor=floor)

    def test_rejects_partial_layouts_and_false_fit_or_font_summaries(self):
        for change in (
            lambda row: row.update(plainBranchCount=2),
            lambda row: row.update(fits=False),
            lambda row: row.update(diagnostics=[dict(code='paper.overflow')]),
            lambda row: row['native'].update(selectedDirection='TB'),
            lambda row: row.update(actualSmallestTextPt=20),
        ):
            before, after = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_preserves_two_ranks_and_leaf_order(self):
        for index, position in ((0, dict(x=350)), (1, dict(y=180)), (2, dict(x=150))):
            before, after = drawing_pair()
            after['tables'][index]['box'].update(position)
            with self.subTest(index=index), self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_fit_flag_cannot_hide_missing_or_overflowing_physical_dimensions(self):
        for dimensions in ({}, dict(widthPt=0, heightPt=200), dict(widthPt=511, heightPt=200),
                           dict(widthPt=500, heightPt=757), dict(widthPt=float('nan'), heightPt=200)):
            before, after = drawing_pair()
            after['dimensions'] = dimensions
            with self.subTest(dimensions=dimensions), self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_long_identifier_cannot_be_split_moved_or_replaced(self):
        for change in (
            lambda tables: tables[0]['rows'][1]['cells'][1].update(lines=['UNINTERRUPTED', 'ORGANIZATIONIDENTIFIERWITHOUTBREAKS']),
            lambda tables: tables[0]['rows'][1]['cells'][1].update(text='UNINTERRUPTED'),
            lambda tables: tables[0]['rows'].pop(),
            lambda tables: tables.append(deepcopy(tables[0])),
        ):
            before, after = drawing_pair()
            change(after['tables'])
            with self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_requires_reopened_physical_gutters_and_clear_routes(self):
        changes = [
            lambda row: row['padding']['minimumClearancePt'].update(left=-1),
            lambda row: row['padding']['minimumTitleClearancePt'].pop('right'),
            lambda row: row['padding'].update(complete=False),
            lambda row: row['visibility'].update(markerInkTextContacts=1),
            lambda row: row['visibility'].update(captionConflicts=[dict(edgeId='changed')]),
            lambda row: row['routes'].update(nodeTraversals=['OPERATOR']),
            lambda row: row['branchRoutes'].update(horizontalTangents=False),
            lambda row: row['reopenedBranchRoutes'].update(crossings=[['a', 'b']]),
        ]
        for change in changes:
            before, after = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_plain_branch_geometry(before, after, require)

    def test_saved_path_or_transform_cannot_reuse_unchanged_measurements(self):
        original = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 200"><g class="node" transform="translate(40,50)"><path d="M0,0 L10,0 L10,10 Z"/></g><path class="relationshipLine" d="M50,50 L100,50"/></svg>'
        geometry = [dict(tag='svg', parent=-1, attributes={'viewBox': '0 0 500 200'}),
                    dict(tag='g', parent=0, attributes={'class': 'node', 'transform': 'translate(40,50)'}),
                    dict(tag='path', parent=1, attributes={'d': 'M0,0 L10,0 L10,10 Z'}),
                    dict(tag='path', parent=0, attributes={'class': 'relationshipLine', 'd': 'M50,50 L100,50'})]
        row = dict(geometry=geometry, reopenedGeometry=deepcopy(geometry))
        validate_saved_plain_branch_geometry(ET.fromstring(original), row, require)
        for index, attribute, value in ((1, 'transform', 'translate(0,0)'), (3, 'd', 'M0,0 L1,1')):
            root = ET.fromstring(original)
            list(root.iter())[index].set(attribute, value)
            with self.subTest(attribute=attribute), self.assertRaises(ValueError):
                validate_saved_plain_branch_geometry(root, row, require)
        root = ET.fromstring(original)
        relationship = root[1]
        root.remove(relationship)
        root[0].append(relationship)
        with self.assertRaises(ValueError):
            validate_saved_plain_branch_geometry(root, row, require)
        row['reopenedGeometry'][3]['attributes']['d'] = 'M0,0 L1,1'
        with self.assertRaises(ValueError):
            validate_saved_plain_branch_geometry(ET.fromstring(original), row, require)

    def test_controls_prove_reached_faults_idempotence_and_complete_rollback(self):
        data = controls_fixture()
        validate_plain_branch_controls(data, require, lambda *args, **kwargs: None)
        mutations = [
            lambda data: data['directControls'].pop('late-measurement'),
            lambda data: data['directControls']['positive'].update(shapes=3),
            lambda data: data['directControls']['positive'].update(secondUnchanged=False),
            lambda data: data['directControls']['first-content'].update(restores=2),
            lambda data: data['directControls']['first-content'].update(shapes=6),
            lambda data: data['directControls']['late-cell-position'].update(trips=0),
            lambda data: data['directControls']['node-write-corruption'].update(accepted=True),
            lambda data: data['directControls']['caption-write-corruption'].update(trips=0),
            lambda data: data['directControls']['namespace-final-write'].update(attributesRestored=False),
            lambda data: data['directControls']['final-write-root'].update(afterSVGSHA256='f' * 64),
            lambda data: data['directControlInputs'].update(sourceSHA256='f' * 64),
            lambda data: data['directControlInputs'].update(rawSVGSHA256='f' * 64),
        ]
        for change in mutations:
            invalid = deepcopy(data)
            change(invalid)
            with self.assertRaises(ValueError):
                validate_plain_branch_controls(invalid, require, lambda *args, **kwargs: None)


if __name__ == '__main__':
    unittest.main()
