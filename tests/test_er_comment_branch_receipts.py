"""A new LR repair must not excuse corrupted legacy or successor receipts."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from er_comment_branch_receipts import validate_comment_branch_pair, validate_legacy_comment_branch


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pair_fixture(table_count=3, mixed=False):
    source_file = ('fixtures/rc36-er-cases/unbroken-lr.mmd' if table_count == 3
                   else 'fixtures/rc40-er-cases/lr-comment-three-leaves.mmd')
    if mixed:
        source_file = ('fixtures/rc40-er-cases/lr-comment-mixed-rows.mmd' if table_count == 3
                       else 'fixtures/rc40-er-cases/lr-comment-three-leaves-mixed-comments.mmd')
    source = (ROOT / source_file).read_text()
    records = [
        ('PURCHASE', [('string', 'purchaseIdentifier', 'PK', '利用者に通知する注文の識別子'),
                      ('string', 'paymentRequestIdentifier', '', '外部決済サービスへ渡す要求識別子')]),
        ('PAYMENT_ATTEMPT', [('string', 'paymentattemptidentifier', 'PK', '決済を再照会するための受付番号')]),
        ('CUSTOMER', [('string', 'customerIdentifier', 'PK', '購入を行った利用者の識別子')]),
    ]
    if table_count == 4:
        records.append(('SHIPMENT', [('string', 'trackingIdentifier', 'PK', '配送状況を追跡するための識別子')]))
    if mixed:
        records[0][1][1] = ('string', 'paymentRequestIdentifier', '', '')
        if table_count == 4:
            records[2][1][0] = ('string', 'customerIdentifier', 'PK', '')
    relationships = [('purchase-payment', 'PAYMENT_ATTEMPT', 'requests'), ('purchase-customer', 'CUSTOMER', 'belongs')]
    if table_count == 4:
        relationships.append(('purchase-shipment', 'SHIPMENT', 'dispatches'))
    paint = lambda text: [[text, 'rgb(32, 35, 38)', 'Noto Sans CJK JP', '400', 'normal', 'none']]
    tables = [dict(name=name, title=dict(text=name, paint=paint(name)), colors=['opaque'], layout='stacked',
                   rows=[dict(index=index, cells=[dict(rowIndex=index, kind=kind, text=value,
                              paint=paint(value), fontPt=9 if value else None)
                         for kind, value in zip(('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'), values)])
                         for index, values in enumerate(rows)]) for name, rows in records]
    text = [cell['text'] for table in tables for record in table['rows'] for cell in record['cells']]
    fonts = [dict(text=cell['text'], role='body', fontPt=9)
             for table in tables for record in table['rows'] for cell in record['cells'] if cell['text']]
    fonts += [dict(text=table['name'], role='heading', fontPt=9) for table in tables]
    fonts += [dict(text=label, role='relationship', fontPt=7.5) for _edge, _target, label in relationships]
    markers = [dict(edgeId=edge, side=side, markerClass='known', definition='<path d="M0,0 L1,1"/>',
                    units='strokeWidth', refX=0, refY=9, parts=[dict(paint=dict(stroke='black'))])
               for edge, _target, _label in relationships for side in ('start', 'end')]
    labels = [dict(edgeId=edge, text=label, paints=[dict(text=label, fill='black')])
              for edge, _target, label in relationships]
    visibility = dict(idsUnique=True, labelsMapped=True, unknown=[], markerInkTextContacts=0,
                      opaqueOccludedInkSamples=0, captionConflicts=[], markers=markers, labels=labels)
    gutters = dict(minimumClearancePt=2, records=[dict(table=table['name'], index=record['index'], minimumClearancePt=2)
                    for table in tables for record in table['rows']])
    identifiers = [dict(text='paymentattemptidentifier', lines=['paymentattemptidentifier'])]
    routes = dict(endpoints=[dict(id=edge, nodes=['PURCHASE', target]) for edge, target, _label in relationships],
                  crossingPairs=[], nodeTraversals=[])
    row = dict(sourcePreserved=True, sourceSHA256=sha256(source.encode()).hexdigest(),
               tables=tables, reopenedTables=dict(tables=deepcopy(tables)),
               text=text, edges=[edge for edge, _target, _label in relationships],
               native=dict(sourceDirection='LR', selectedDirection='LR'), routes=routes, visibility=visibility,
               identifierBounds=identifiers, reopenedIdentifiers=deepcopy(identifiers),
               textFloors=fonts, reopenedTextFloors=deepcopy(fonts),
               recordGutters=gutters, reopenedRecordGutters=deepcopy(gutters),
               branchRoutes=dict(crossings=[], horizontalTangents=True),
               reopenedBranchRoutes=dict(crossings=[], horizontalTangents=True),
               fits=True, widthPt=334.4, heightPt=220, commentBranchTableCount=table_count,
               paperWidthPt=118 * 72 / 25.4, paperHeightPt=180 * 72 / 25.4,
               diagnostics=[], svgFile='after.svg')
    before = deepcopy(row)
    before.update(fits=False, widthPt=420, heightPt=180, commentBranchTableCount=0,
                  diagnostics=[dict(code='paper.overflow')], svgFile='before.svg')
    return dict(source=source, sourceFile=source_file, sourceSHA256=sha256(source.encode()).hexdigest(),
                request=dict(paper='A5', fit='auto', orientation='preserve'), before=before, after=row)


class CommentBranchReceiptTests(unittest.TestCase):
    def validate(self, pair, **kwargs):
        return validate_comment_branch_pair(pair['before'], pair['after'], require, **kwargs)

    def test_mixed_comments_keep_empty_fields_bound_to_their_own_records(self):
        for count in (3, 4):
            with self.subTest(table_count=count):
                pair = pair_fixture(count, mixed=True)
                self.assertTrue(self.validate(pair, table_count=count))
                for mutation in ('invented-comment', 'omitted-empty-cell', 'moved-comment'):
                    changed = deepcopy(pair)
                    cells = changed['after']['tables'][0]['rows'][1]['cells']
                    if mutation == 'invented-comment':
                        cells[-1]['text'] = '追加された説明'
                    elif mutation == 'omitted-empty-cell':
                        cells.pop()
                    else:
                        first = changed['after']['tables'][0]['rows'][0]['cells'][-1]
                        cells[-1], first['text'] = deepcopy(first), ''
                    with self.assertRaises(ValueError):
                        self.validate(changed, table_count=count)

    def test_four_table_branch_requires_its_explicit_count_without_weakening_legacy(self):
        pair = pair_fixture(4)
        self.assertTrue(self.validate(pair, table_count=4))
        with self.assertRaises(ValueError):
            self.validate(pair)
        with self.assertRaises(ValueError):
            self.validate(pair_fixture(), table_count=4)

    def test_four_table_branch_cannot_omit_the_third_relationship_or_leaf(self):
        changes = {
            'third-route': lambda row: row['routes']['endpoints'].pop(),
            'third-markers': lambda row: row['visibility']['markers'].__delitem__(slice(-2, None)),
            'third-caption': lambda row: row['visibility']['labels'].pop(),
            'fourth-table': lambda row: row['tables'].pop(),
            'partial-markers': lambda row: row.update(commentBranchTableCount=3),
            'third-caption-owner': lambda row: row['visibility']['labels'][-1].update(edgeId='purchase-customer'),
            'third-route-owner': lambda row: row['routes']['endpoints'][-1].update(nodes=['CUSTOMER', 'SHIPMENT']),
            'third-route-crossing': lambda row: row['branchRoutes'].update(crossings=[['purchase-payment', 'purchase-shipment']]),
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                pair = pair_fixture(4)
                change(pair['after'])
                with self.assertRaises(ValueError):
                    self.validate(pair, table_count=4)

    def test_complete_reopened_branch_and_a4_body_floor(self):
        self.assertTrue(self.validate(pair_fixture()))
        pair = pair_fixture()
        for row in (pair['before'], pair['after']):
            for table in row['tables']:
                for record in table['rows']:
                    for cell in record['cells']:
                        if cell['text']:
                            cell['fontPt'] = 10
            row['reopenedTables'] = dict(tables=deepcopy(row['tables']))
            for font in row['textFloors']:
                if font['role'] != 'relationship':
                    font['fontPt'] = 10
            row['reopenedTextFloors'] = deepcopy(row['textFloors'])
            row.update(paperWidthPt=180 * 72 / 25.4, paperHeightPt=267 * 72 / 25.4)
        pair['before']['widthPt'] = 540
        self.assertTrue(self.validate(pair, floor=10, paper='A4'))
        with self.assertRaises(ValueError):
            self.validate(pair, floor=10, paper='A5')

    def test_source_paint_type_route_and_saved_measurement_corruption(self):
        def omit_role(row, role):
            row['textFloors'] = [text for text in row['textFloors'] if text['role'] != role]
            row['reopenedTextFloors'] = deepcopy(row['textFloors'])

        mutations = {
            'source': lambda row: row.update(sourceSHA256='different'),
            'record': lambda row: row['tables'][0]['rows'][0]['cells'][1].update(text='different'),
            'heading-paint': lambda row: row['tables'][0]['title']['paint'][0].__setitem__(1, 'red'),
            'cell-paint': lambda row: row['tables'][0]['rows'][0]['cells'][1]['paint'][0].__setitem__(1, 'red'),
            'body-floor': lambda row: (row['textFloors'][0].update(fontPt=7),
                                       row['reopenedTextFloors'][0].update(fontPt=7)),
            'relationship-floor': lambda row: (row['textFloors'][-1].update(fontPt=7),
                                               row['reopenedTextFloors'][-1].update(fontPt=7)),
            'missing-heading-measurement': lambda row: omit_role(row, 'heading'),
            'missing-relationship-measurement': lambda row: omit_role(row, 'relationship'),
            'saved-gutter': lambda row: row['reopenedRecordGutters'].update(minimumClearancePt=0),
            'gutter': lambda row: (row['recordGutters'].update(minimumClearancePt=0),
                                   row['reopenedRecordGutters'].update(minimumClearancePt=0)),
            'endpoint': lambda row: row['routes']['endpoints'][0].update(nodes=['CUSTOMER', 'PAYMENT_ATTEMPT']),
            'marker': lambda row: row['visibility']['markers'][0].update(definition='different'),
            'caption-owner': lambda row: row['visibility']['labels'][0].update(edgeId='different'),
            'caption-paint': lambda row: row['visibility']['labels'][0]['paints'][0].update(fill='red'),
            'crossing': lambda row: row['branchRoutes'].update(crossings=[['a', 'b']]),
            'tangent': lambda row: row['branchRoutes'].update(horizontalTangents=False),
            'width': lambda row: row.update(widthPt=1000),
            'unmeasured-width': lambda row: row.update(paperWidthPt=None),
            'false-fit': lambda row: row.update(fits=False),
            'partial-layout': lambda row: row.update(commentBranchTableCount=2),
            'hidden-overflow': lambda row: row.update(diagnostics=[dict(code='paper.overflow')]),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                pair = pair_fixture()
                mutate(pair['after'])
                with self.assertRaises(ValueError):
                    self.validate(pair)

    def test_only_the_exact_unprotected_legacy_condition_can_change(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'after.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg">' +
                '<g data-zg-er-comment-branch="true" data-zg-er-row-layout="stacked"/>' * 3 + '</svg>')
            pair = pair_fixture()
            self.assertTrue(validate_legacy_comment_branch('unbroken-lr-A5-auto', pair, folder, require))
            for request in (dict(paper='A5', fit='fixed', orientation='preserve'),
                            dict(paper='A4', fit='auto', orientation='preserve'),
                            dict(paper='A5', fit='auto', orientation='auto'),
                            dict(paper='A5', fit='auto', orientation='preserve', appearance={'paddingPt': 12})):
                with self.subTest(request=request):
                    pair['request'] = request
                    with self.assertRaises(ValueError):
                        validate_legacy_comment_branch('unbroken-lr-A5-auto', pair, folder, require)
            pair = pair_fixture()
            (folder / 'after.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
            with self.assertRaises(ValueError):
                validate_legacy_comment_branch('unbroken-lr-A5-auto', pair, folder, require)


if __name__ == '__main__':
    unittest.main()
