"""Rank-width evidence must prove the intended layout, not only report success."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
from er_rank_width_receipts import (CONTROL_NAMES, FAULT_CONTROLS, rank_width_conditions,
                                    validate_allocation_geometry, validate_rank_controls)
from er_rank_width_controls import NAMES
from inspect_er_rank_width import conditions


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawing_pair(font=9):
    def row(name, key='PK'):
        return dict(cells=[dict(kind=kind, text=value, lines=[value], fontPt=font if value else None)
                          for kind, value in zip(('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'),
                                                 ('string', name, key, ''))])
    boxes = dict(ACCOUNT=dict(x=0, y=30, width=300, height=100),
                 LEDGER=dict(x=400, y=0, width=100, height=100),
                 ARCHIVE=dict(x=400, y=150, width=100, height=60),
                 REVIEW=dict(x=600, y=0, width=100, height=60))
    tables = [dict(name=name, box=box, rows=[row(name.lower() + 'Identifier')]) for name, box in boxes.items()]
    tables[0]['rows'].append(row('organizationidentifierwithoutanylegalwordboundary', 'FK'))
    padding = dict(complete=True, minimumClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')},
                   minimumTitleClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')})
    branch = dict(crossings=[], horizontalTangents=True)
    before = dict(fits=False, diagnostics=[dict(code='paper.overflow')])
    after = dict(fits=True, diagnostics=[], rankWidthCount=4, fourTableCount=4, tables=tables,
                 dimensions=dict(widthPt=509.49, heightPt=183.75),
                 actualSmallestTextPt=font, native=dict(sourceDirection='LR', selectedDirection='LR'),
                 padding=padding, reopenedPadding=deepcopy(padding),
                 visibility=dict(markerInkTextContacts=0, opaqueOccludedInkSamples=0, captionConflicts=[]),
                 routes=dict(crossingPairs=[], nodeTraversals=[]), branchRoutes=branch, reopenedBranchRoutes=deepcopy(branch))
    return before, after


def controls_fixture():
    controls = {}
    for name in CONTROL_NAMES:
        positive = name == 'positive'
        injected = name in FAULT_CONTROLS
        row = dict(accepted=positive, unchanged=not positive, attributesRestored=True,
                   restores=1 if positive or name.startswith('first-') or not injected else 2,
                   firstShapes=4, secondShapes=8 if positive or (injected and not name.startswith('first-')) else 0,
                   trips=1 if injected else 0, secondAccepted=False, secondUnchanged=True,
                   beforeSVGFile=name + '-before.svg', beforeSVGSHA256='a' * 64,
                   afterSVGFile=name + '-after.svg', afterSVGSHA256=('b' if positive else 'a') * 64)
        controls[name] = row
    return dict(directControls=controls,
                cases={'long-word-A4-fixed-8': dict(sourceSHA256='c' * 64)},
                directControlInputs=dict(sourceSHA256='c' * 64, rawSVGFile='raw.svg', rawSVGSHA256='d' * 64,
                                         probeFile='probe.js', probeSHA256='e' * 64))


class RankWidthReceiptTests(unittest.TestCase):
    def test_producer_and_independent_reader_declare_the_same_complete_matrix(self):
        produced = {row['id']: (row['sourceFile'], {key: value for key, value in row.items()
                    if key not in ('id', 'sourceFile', 'improve')}) for row in conditions()}
        self.assertEqual(produced, rank_width_conditions())
        self.assertEqual({row['id'] for row in conditions() if row['improve']},
                         {'long-word-A4-auto-8', 'long-word-A4-auto-10'})
        self.assertEqual(CONTROL_NAMES, set(NAMES))
        self.assertEqual(len(CONTROL_NAMES), 26)

    def test_requires_the_original_size_and_the_explicit_ten_point_floor(self):
        for font, floor in ((9, 8), (10, 10)):
            before, after = drawing_pair(font)
            validate_allocation_geometry(before, after, require, floor=floor)
        for font, floor in ((8.5, 8), (9, 10), (float('nan'), 8)):
            before, after = drawing_pair(font)
            with self.subTest(font=font, floor=floor), self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require, floor=floor)

    def test_rejects_partial_allocations_and_false_fit_claims(self):
        for change in (
            lambda row: row.update(rankWidthCount=3),
            lambda row: row.update(fourTableCount=0),
            lambda row: row.update(fits=False),
            lambda row: row.update(diagnostics=[dict(code='paper.overflow')]),
            lambda row: row['native'].update(selectedDirection='TB'),
            lambda row: row.update(actualSmallestTextPt=20),
        ):
            before, after = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require)

    def test_preserves_the_three_ranks_and_middle_table_order(self):
        for index, position in ((0, dict(x=350)), (1, dict(y=180)), (3, dict(x=480))):
            before, after = drawing_pair()
            after['tables'][index]['box'].update(position)
            with self.subTest(index=index), self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require)

    def test_fit_flag_cannot_hide_missing_or_overflowing_physical_dimensions(self):
        for dimensions in ({}, dict(widthPt=0, heightPt=200), dict(widthPt=511, heightPt=200),
                           dict(widthPt=500, heightPt=757), dict(widthPt=float('nan'), heightPt=200)):
            before, after = drawing_pair()
            after['dimensions'] = dimensions
            with self.subTest(dimensions=dimensions), self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require)

    def test_long_name_cannot_be_split_moved_or_replaced(self):
        for change in (
            lambda tables: tables[0]['rows'][1]['cells'][1].update(lines=['organization', 'identifierwithoutanylegalwordboundary']),
            lambda tables: tables[0]['rows'][1]['cells'][1].update(text='organization'),
            lambda tables: tables[0]['rows'].pop(),
            lambda tables: tables.append(deepcopy(tables[0])),
        ):
            before, after = drawing_pair()
            change(after['tables'])
            with self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require)

    def test_requires_reopened_physical_gutters_and_clear_routes(self):
        changes = [
            lambda row: row['padding']['minimumClearancePt'].update(left=-1),
            lambda row: row['padding']['minimumTitleClearancePt'].pop('right'),
            lambda row: row['padding'].update(complete=False),
            lambda row: row['visibility'].update(markerInkTextContacts=1),
            lambda row: row['visibility'].update(captionConflicts=[dict(edgeId='changed')]),
            lambda row: row['routes'].update(nodeTraversals=['ACCOUNT']),
            lambda row: row['branchRoutes'].update(horizontalTangents=False),
            lambda row: row['reopenedBranchRoutes'].update(crossings=[['a', 'b']]),
        ]
        for change in changes:
            before, after = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_allocation_geometry(before, after, require)

    def test_controls_prove_retry_idempotence_and_saved_rollback(self):
        data = controls_fixture()
        validate_rank_controls(data, require, lambda *args, **kwargs: None)
        mutations = [
            lambda data: data['directControls'].pop('retry-final-content'),
            lambda data: data['directControls']['positive'].update(secondShapes=4),
            lambda data: data['directControls']['positive'].update(secondUnchanged=False),
            lambda data: data['directControls']['first-content'].update(restores=2),
            lambda data: data['directControls']['first-content'].update(secondShapes=4),
            lambda data: data['directControls']['late-cell-position'].update(trips=0),
            lambda data: data['directControls']['namespace-final-write'].update(attributesRestored=False),
            lambda data: data['directControls']['final-write-root'].update(afterSVGSHA256='f' * 64),
            lambda data: data['directControlInputs'].update(sourceSHA256='f' * 64),
        ]
        for change in mutations:
            invalid = deepcopy(data)
            change(invalid)
            with self.assertRaises(ValueError):
                validate_rank_controls(invalid, require, lambda *args, **kwargs: None)


if __name__ == '__main__':
    unittest.main()
