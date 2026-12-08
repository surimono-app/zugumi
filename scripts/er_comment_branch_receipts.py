"""Accept the narrow LR record repair without weakening older ER contracts."""

import math
import xml.etree.ElementTree as ET
from collections import Counter


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def same(left, right):
    if finite(left) and finite(right):
        return abs(left - right) <= .0001
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(key == 'nodeId' or same(left[key], right[key]) for key in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def content(row, require, table_count=3):
    tables = row.get('tables')
    require(table_count in (3, 4) and isinstance(tables, list) and len(tables) == table_count,
            'Comment branch must contain every expected table')
    result, sizes = [], []
    for table in tables:
        require(isinstance(table, dict) and isinstance(table.get('name'), str)
                and isinstance(table.get('rows'), list) and bool(table['rows'])
                and isinstance(table.get('colors'), list), 'Comment branch table is incomplete')
        title = table.get('title', {})
        require(title.get('text') == table['name'] and isinstance(title.get('paint'), list),
                'Comment branch heading content or paint is incomplete')
        title_paint = [(character, *run[1:]) for run in title['paint'] for character in run[0]]
        rows = []
        for record in table['rows']:
            cells = record.get('cells')
            require(isinstance(cells, list) and len(cells) == 4
                    and [cell.get('kind') for cell in cells] == ['attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'],
                    'Comment branch record fields are incomplete')
            values = []
            for cell in cells:
                require(isinstance(cell.get('text'), str) and isinstance(cell.get('paint'), list)
                        and type(cell.get('rowIndex')) is int, 'Comment branch record text or paint is incomplete')
                if cell['text'].strip():
                    require(finite(cell.get('fontPt')) and cell['fontPt'] >= 7.99, 'Comment branch body type is below its floor')
                    sizes.append(cell['fontPt'])
                values.append((cell['rowIndex'], cell['kind'], cell['text'],
                               [(character, *run[1:]) for run in cell['paint'] for character in run[0]]))
            rows.append(values)
        result.append((table['name'], title_paint, rows, table['colors']))
    require(bool(sizes), 'Comment branch physical type is unmeasured')
    return sorted(result), min(sizes)


def validate_comment_branch_pair(before, after, require, *, floor=8, paper='A5', require_improvement=True, table_count=3):
    """Validate measured complete-record semantics, physical type and route ink.

    The caller binds both source and SVG hashes and admits the request. This
    function checks the independently reopened measurement payloads only.
    """
    require(table_count in (3, 4) and after.get('commentBranchTableCount') == table_count,
            'Comment branch is partial or unmeasured')
    require(before.get('sourceSHA256') == after.get('sourceSHA256')
            and isinstance(before.get('sourceSHA256'), str), 'Comment branch source identity changed')
    old_content, old_size = content(before, require, table_count)
    new_content, new_size = content(after, require, table_count)
    require(same(old_content, new_content), 'Comment branch changed complete records, ownership or paint')
    require(new_size >= max(floor, old_size) - .01, 'Comment branch reduced physical body type')
    for field in ('text', 'edges'):
        require(field in before and same(before[field], after.get(field)), 'Comment branch changed diagram meaning: ' + field)
    for row in (before, after):
        require(row.get('sourcePreserved') is True, 'Comment branch lost its original manuscript')
        native = row.get('native', {})
        require(native.get('sourceDirection') == native.get('selectedDirection') == 'LR', 'Comment branch rotated an authored rank')
        require(same(row.get('tables'), row.get('reopenedTables', {}).get('tables')), 'Saved comment branch tables differ')
        require(isinstance(row.get('identifierBounds'), list)
                and same(row['identifierBounds'], row.get('reopenedIdentifiers', row.get('reopenedIdentifierBounds'))), 'Saved comment branch identifiers differ')
        identifiers = [item for item in row['identifierBounds'] if item.get('text') == 'paymentattemptidentifier']
        require(len(identifiers) == 1 and identifiers[0].get('lines') == ['paymentattemptidentifier'],
                'Comment branch split or replaced an indivisible identifier')
        fonts = row.get('textFloors')
        require(isinstance(fonts, list) and bool(fonts) and same(fonts, row.get('reopenedTextFloors')), 'Saved comment branch physical type differs')
        for text in fonts:
            require(isinstance(text, dict) and isinstance(text.get('text'), str)
                    and text.get('role') in ('body', 'heading', 'relationship') and finite(text.get('fontPt'))
                    and text['fontPt'] >= (7.49 if text['role'] == 'relationship' else floor - .01),
                    'Comment branch role-specific physical type is below its floor')
        visibility = row.get('visibility')
        require(isinstance(visibility, dict) and isinstance(visibility.get('labels'), list)
                and all(isinstance(label, dict) and isinstance(label.get('text'), str) for label in visibility['labels']),
                'Comment branch caption type cannot be bound to its source')
        expected_text = [('heading', table['name']) for table in row['tables']]
        expected_text += [('body', cell['text']) for table in row['tables'] for record in table['rows']
                          for cell in record['cells'] if cell['text'].strip()]
        expected_text += [('relationship', label['text']) for label in visibility['labels'] if label['text'].strip()]
        require(Counter((text['role'], text['text']) for text in fonts) == Counter(expected_text),
                'Comment branch physical type measurements omit or duplicate source labels')
        routes = row.get('routes', {})
        require(isinstance(routes.get('endpoints'), list) and len(routes['endpoints']) == table_count - 1
                and all(isinstance(routes.get(field), list) for field in ('crossingPairs', 'nodeTraversals')),
                'Comment branch route ownership or interference is unmeasured')
    require(same(before['routes']['endpoints'], after['routes']['endpoints']), 'Comment branch changed relationship owners')
    require(all(len(after['routes'][field]) <= len(before['routes'][field]) for field in ('crossingPairs', 'nodeTraversals')),
            'Comment branch introduced a route crossing')
    old_visibility, visibility = before.get('visibility', {}), after.get('visibility', {})
    require(visibility.get('idsUnique') is True and visibility.get('labelsMapped') is True
            and visibility.get('unknown') == [], 'Comment branch marker/caption identity is unmeasured')
    for field in ('markerInkTextContacts', 'opaqueOccludedInkSamples'):
        require(finite(old_visibility.get(field)) and finite(visibility.get(field))
                and visibility[field] <= old_visibility[field], 'Comment branch introduced ' + field)
    require(isinstance(visibility.get('captionConflicts'), list)
            and len(visibility['captionConflicts']) <= len(old_visibility.get('captionConflicts', [])),
            'Comment branch introduced caption interference')
    old_markers, markers = old_visibility.get('markers'), visibility.get('markers')
    require(isinstance(old_markers, list) and isinstance(markers, list) and len(old_markers) == len(markers) == 2 * (table_count - 1),
            'Comment branch marker count changed')
    for old, marker in zip(old_markers, markers):
        for field in ('edgeId', 'side', 'markerClass', 'definition', 'units', 'refX', 'refY'):
            require(field in old and same(old[field], marker.get(field)), 'Comment branch marker identity changed: ' + field)
        require(same([part['paint'] for part in old['parts']], [part['paint'] for part in marker['parts']]),
                'Comment branch marker paint changed')
    old_labels, labels = old_visibility.get('labels'), visibility.get('labels')
    require(isinstance(old_labels, list) and isinstance(labels, list) and len(old_labels) == len(labels) == table_count - 1,
            'Comment branch captions are incomplete')
    for old, label in zip(old_labels, labels):
        for field in ('edgeId', 'text', 'paints'):
            require(field in old and same(old[field], label.get(field)), 'Comment branch caption ownership or paint changed')
    gutters = after.get('recordGutters', {})
    require(same(gutters, after.get('reopenedRecordGutters')) and finite(gutters.get('minimumClearancePt'))
            and gutters['minimumClearancePt'] >= 1.48, 'Saved comment branch physical record gutters are insufficient')
    expected_records = [(table['name'], record['index']) for table in after['tables'] for record in table['rows']]
    require([(record.get('table'), record.get('index')) for record in gutters.get('records', [])] == expected_records
            and all(finite(record.get('minimumClearancePt')) and record['minimumClearancePt'] >= 1.48 for record in gutters['records']),
            'Comment branch record gutter measurements are incomplete')
    branch_routes = after.get('branchRoutes', {})
    require(branch_routes.get('crossings') == [] and branch_routes.get('horizontalTangents') is True
            and same(branch_routes, after.get('reopenedBranchRoutes')), 'Saved comment branch route lanes changed or intersect')
    require(after.get('fits') is True and (not require_improvement or before.get('fits') is False),
            'Comment branch did not repair the preceding paper overflow')
    require(finite(before.get('widthPt')) and finite(after.get('paperWidthPt')),
            'Comment branch width comparison is unmeasured')
    require(not require_improvement or before['widthPt'] > after['paperWidthPt'] + .02,
            'Comment branch baseline does not reproduce a width overflow')
    for field, limit in (('widthPt', 'paperWidthPt'), ('heightPt', 'paperHeightPt')):
        require(finite(after.get(field)) and finite(after.get(limit)) and 0 < after[field] <= after[limit] + .02,
                'Comment branch exceeds its measured paper: ' + field)
    require(paper in ('A4', 'A5'), 'Comment branch has an unknown paper request')
    width_mm, height_mm = (210, 297) if paper == 'A4' else (148, 210)
    require(abs(after['paperWidthPt'] - (width_mm - 30) * 72 / 25.4) <= .0001
            and abs(after['paperHeightPt'] - (height_mm - 30) * 72 / 25.4) <= .0001,
            'Comment branch paper budget differs from its request')
    old_diagnostics = [item for item in before.get('diagnostics', []) if item.get('code') != 'paper.overflow']
    new_diagnostics = [item for item in after.get('diagnostics', []) if item.get('code') != 'paper.overflow']
    require(same(old_diagnostics, new_diagnostics), 'Comment branch changed unrelated diagnostics')
    require(not any(item.get('code') == 'paper.overflow' for item in after.get('diagnostics', [])),
            'Fitting comment branch retained an overflow diagnostic')
    return True


def validate_legacy_comment_branch(name, pair, folder, require):
    """Return true only for a fully measured successor of the exact old case.

    The surrounding validator checks source hashes and saved SVG hashes first.
    Other requests keep their previous padding and geometry requirements.
    """
    before, after = pair['before'], pair['after']
    root = ET.fromstring((folder / after['svgFile']).read_bytes())
    marked = [element for element in root.iter() if element.get('data-zg-er-comment-branch') == 'true']
    if not marked and not after.get('commentBranchTableCount'):
        return False
    require(name == 'unbroken-lr-A5-auto'
            and pair.get('sourceFile') == 'fixtures/rc36-er-cases/unbroken-lr.mmd'
            and pair.get('request') == dict(paper='A5', fit='auto', orientation='preserve'),
            'Comment branch appeared outside its exact unprotected LR condition')
    require(len(marked) == after.get('commentBranchTableCount') == 3
            and all(element.get('data-zg-er-row-layout') == 'stacked' for element in marked),
            'Saved comment branch is partial or differs from its measured layout')
    validate_comment_branch_pair(before, after, require)
    return True
