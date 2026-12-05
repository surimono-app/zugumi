"""Reject stale, incomplete and fabricated RC20 release evidence."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import verify_rc20 as release


def digest(value):
    return sha256(value).hexdigest()


class ReleaseEvidenceTests(unittest.TestCase):
    def test_stationary_caption_patch_preserves_text_and_only_covers_the_caption(self):
        caption = {'text': '[condition]', 'svg': '<text>[condition]</text>',
                   'box': {'x': 10, 'y': 20, 'width': 40, 'height': 16},
                   'fill': 'rgb(32, 35, 38)', 'opacity': '0.75', 'patch': None}
        before = {'caption': [caption], 'lifelines': [{'x': 25, 'y': 0, 'width': 0, 'height': 80}],
                  'staticInkSHA256': 'a' * 64, 'frameInkSHA256': 'b' * 64}
        after = deepcopy(before)
        after['caption'][0]['patch'] = {'x': 9, 'y': 22, 'width': 42, 'height': 14,
                                        'fill': 'rgb(255, 255, 255)', 'opacity': '1'}
        release.validate_stationary_caption_pair(before, after, 'fixture', positive=True, color='rgb(255, 255, 255)')
        for mutation in ('text', 'position', 'style', 'narrow', 'too-wide', 'top', 'color', 'opacity', 'line'):
            bad = deepcopy(after)
            row = bad['caption'][0]
            if mutation == 'text':
                row['text'] = '[different]'
            elif mutation == 'position':
                row['box']['y'] += 1
            elif mutation == 'style':
                row['opacity'] = '1'
            elif mutation == 'narrow':
                row['patch']['width'] = 20
            elif mutation == 'too-wide':
                row['patch']['width'] = 80
            elif mutation == 'top':
                row['patch']['y'] = 25
            elif mutation == 'color':
                row['patch']['fill'] = 'rgb(0, 0, 0)'
            elif mutation == 'opacity':
                row['patch']['opacity'] = '.5'
            else:
                bad['lifelines'][0]['x'] = 70
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_stationary_caption_pair(before, bad, 'fixture', positive=True, color='rgb(255, 255, 255)')
        release.validate_stationary_caption_pair(before, deepcopy(before), 'unsafe', positive=False, color=None)
        with self.assertRaises(ValueError):
            release.validate_stationary_caption_pair(before, after, 'unsafe', positive=False, color=None)

    def test_er_hypothetical_width_rejects_changed_formula_inputs_and_totals(self):
        report = json.loads((ROOT / 'evidence/rc20/er-width-budget.json').read_text())
        for name, row in report['cases'].items():
            expected = release.validate_er_width_budget(row, report['assumptions'], name)
            self.assertAlmostEqual(expected, row['hypotheticalWidthAt8ptMm'])
            for mutation in ('width', 'table', 'column', 'gap', 'scale'):
                bad = deepcopy(row)
                if mutation == 'width':
                    bad['hypotheticalWidthAt8ptMm'] = 118
                elif mutation == 'table':
                    bad['hypotheticalTableSumPx'] = 1
                elif mutation == 'column':
                    bad['nodes'][0]['columns'][0]['minimum'] = 1
                elif mutation == 'gap':
                    bad['hypotheticalGapWidthsPx'][0] = 1
                else:
                    bad['layoutScale'] = 0
                with self.subTest(name=name, mutation=mutation), self.assertRaises(ValueError):
                    release.validate_er_width_budget(bad, report['assumptions'], name)

    def test_sequence_registry_keeps_historical_and_current_inventories_separate(self):
        sys.path.insert(0, str(ROOT / 'tests'))
        from inspect_sequence_typography import manuscripts
        old = manuscripts()
        current = manuscripts(include_rc20=True)
        added = json.loads((ROOT / 'fixtures/sequence-caption-cases/manifest.json').read_text())['cases']
        self.assertEqual(len(old), 33)
        self.assertEqual(current[:len(old)], old)
        self.assertEqual([row['id'] for row in current[len(old):]], [row['id'] for row in added])
        self.assertEqual(len({row['id'] for row in current}), len(current))

    def test_candidate_table_rejects_invented_zero_missing_rows_and_false_selection(self):
        recorded = json.loads((ROOT / 'evidence/rc19/native-trials-chromium.json').read_text())
        row = deepcopy(recorded['controls']['optionalFailure'])
        source_hash = digest((ROOT / 'fixtures/paper-cases/state-review-lr-preserve.mmd').read_bytes())
        row['sourceSHA256'] = source_hash
        options = dict(budget=4, paper=(118 * 72 / 25.4, 180 * 72 / 25.4))
        release.validate_candidate_table(row, 'fixture', source_hash, **options)
        for mutation in ('zero', 'missing', 'selected', 'source'):
            bad = deepcopy(row)
            if mutation == 'zero':
                missing = next(index for index, trial in enumerate(bad['native']['trials']) if not trial['rendered'])
                bad['tableRows'][missing][9] = '0'
            elif mutation == 'missing':
                bad['tableRows'].pop()
            elif mutation == 'selected':
                bad['tableRows'][0][0] = '採用 · 元の配置'
            else:
                bad['sourceSHA256'] = '0' * 64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_candidate_table(bad, 'fixture', source_hash, **options)

    def test_manuscript_archive_checks_actual_source_bytes_and_metadata(self):
        from package_local_fit_manuscripts import package
        from make_local_fit_reader import manuscripts
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / 'manuscripts.zip'
            package(target)
            with patch.object(release, 'OUT', root):
                result = release.check_manuscripts()
                self.assertEqual(result['sources'], len(manuscripts()))
                with ZipFile(target) as archive:
                    originals = {name: archive.read(name) for name in archive.namelist()}
                source = next(name for name in originals if name.endswith('.mmd'))
                for mutation in ('source', 'metadata', 'missing'):
                    payload = dict(originals)
                    if mutation == 'source':
                        payload[source] += b'\n%% source changed after inspection\n'
                    elif mutation == 'metadata':
                        manifest = json.loads(payload['manifest.json'])
                        manifest['cases'][0]['sourceSHA256'] = '0' * 64
                        payload['manifest.json'] = json.dumps(manifest).encode()
                    else:
                        del payload[source]
                    with ZipFile(target, 'w', compression=ZIP_DEFLATED) as archive:
                        for name, data in payload.items():
                            archive.writestr(name, data)
                    with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                        release.check_manuscripts()

    def test_original_source_cannot_be_removed_or_replaced(self):
        old = [{'id': 'one', 'sourceSHA256': digest(b'original')}]
        release.validate_source_history(old, old, 'catalogue')
        for altered in ([], [{'id': 'one', 'sourceSHA256': digest(b'changed')}], old * 2):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                release.validate_source_history(altered, old, 'catalogue')

    def test_additions_are_allowed_and_counted_without_a_fixed_inventory(self):
        old = [{'id': 'one', 'sourceSHA256': digest(b'original')}]
        current = old + [{'id': 'two', 'sourceSHA256': digest(b'new')}]
        self.assertEqual(release.validate_source_history(current, old, 'catalogue'), ['two'])

    def test_receipt_rejects_stale_core_errors_and_unpinned_environment(self):
        old = json.loads((ROOT / 'evidence/rc19/development-chromium.json').read_text())
        value = {key: deepcopy(old[key]) for key in ('browser', 'strictEnvironment', 'externalRequests', 'pageErrors', 'coreSHA256')}
        release.validate_receipt(value, old['coreSHA256'], 'chromium', 'fixture', strict=True)
        for key, bad in [('coreSHA256', '0' * 64), ('pageErrors', ['failed']),
                         ('externalRequests', ['https://example.invalid']), ('strictEnvironment', False)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.validate_receipt({**value, key: bad}, old['coreSHA256'], 'chromium', 'fixture', strict=True)
        changed = deepcopy(value)
        changed['browser']['fonts']['Noto Sans CJK JP']['index'] = 1
        with self.assertRaises(ValueError):
            release.validate_receipt(changed, old['coreSHA256'], 'chromium', 'fixture', strict=True)

    def test_paths_cannot_escape_the_evidence_root(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'ok.svg').write_text('safe')
            self.assertEqual(release.contained_file(root, 'ok.svg', 'fixture'), root / 'ok.svg')
            for name in ('../outside.svg', str(root.parent / 'outside.svg'), '', None):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    release.contained_file(root, name, 'fixture')

    def test_saved_svg_rejects_changed_bytes_even_when_measurements_are_clean(self):
        row = json.loads((ROOT / 'evidence/rc19/development-chromium.json').read_text())['cases'][0]
        item = row['papers']['A5']
        raw = (ROOT / 'evidence/rc19/development-svg-chromium' / item['svgFile']).read_text()
        release.validate_catalogue_svg(raw, item, row['anchors'], 'fixture')
        altered = raw.replace('注文API', '不正API')
        self.assertNotEqual(raw, altered)
        with self.assertRaises(ValueError):
            release.validate_catalogue_svg(altered, item, row['anchors'], 'fixture')

    def test_saved_svg_rejects_wrong_dimensions_or_missing_original_labels(self):
        row = json.loads((ROOT / 'evidence/rc19/development-chromium.json').read_text())['cases'][0]
        item = row['papers']['A5']
        raw = (ROOT / 'evidence/rc19/development-svg-chromium' / item['svgFile']).read_text()
        with self.assertRaises(ValueError):
            release.validate_catalogue_svg(raw, {**item, 'reportedWidthPt': 1}, row['anchors'], 'fixture')
        altered = raw.replace('注文API', '不正API')
        with self.assertRaises(ValueError):
            release.validate_catalogue_svg(altered, {**item, 'svgSHA256': digest(altered.encode())}, row['anchors'], 'fixture')

    def test_meaning_comparison_rejects_changed_edges_and_fixed_geometry(self):
        before = {'ok': True, 'sourcePreserved': True, 'fits': True,
                  'sourceSHA256': 'a' * 64, 'text': ['one', 'two'], 'edges': [['one', 'two']],
                  'geometry': [['rect', 1, 2]], 'minPaintPt': 9,
                  'captions': [['first', '', 'last']], 'blankRows': ['authored'],
                  'native': {'smallestTextPt': 9}}
        release.validate_pair_meaning(before, deepcopy(before), 'fixture', fixed=True)
        for change in ({'edges': [['two', 'one']]}, {'geometry': [['rect', 2, 2]]},
                       {'sourceSHA256': 'b' * 64}, {'fits': False}, {'minPaintPt': 7},
                       {'captions': [['first', 'last']]}, {'blankRows': []}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                release.validate_pair_meaning(before, {**before, **change}, 'fixture', fixed=True)

    def test_failed_baseline_is_recorded_without_claiming_geometry_equality(self):
        before = {'ok': False, 'sourcePreserved': True, 'sourceSHA256': 'a' * 64,
                  'diagnostics': [{'code': 'unsupported', 'message': 'old renderer failed'}]}
        after = {'ok': True, 'sourcePreserved': True, 'sourceSHA256': 'a' * 64,
                 'fits': True, 'text': ['one'], 'edges': [], 'native': {'smallestTextPt': 9}, 'minPaintPt': 9}
        result = release.validate_pair_meaning(before, after, 'fixture', fixed=True)
        self.assertFalse(result['sameBrowserGeometryCompared'])
        self.assertFalse(result['semanticComparisonAvailable'])
        self.assertEqual(result['baselineDiagnostics'], before['diagnostics'])
        with self.assertRaises(ValueError):
            release.validate_pair_meaning({**before, 'diagnostics': []}, after, 'fixture', fixed=True)

    def test_no_semantic_fields_cannot_count_as_a_comparison(self):
        row = {'ok': True, 'sourcePreserved': True, 'fits': True,
               'sourceSHA256': 'a' * 64, 'minPaintPt': 9, 'native': {'smallestTextPt': 9}}
        with self.assertRaises(ValueError):
            release.validate_pair_meaning(row, deepcopy(row), 'fixture')

    def test_fixed_comparison_requires_actual_geometry(self):
        row = {'ok': True, 'sourcePreserved': True, 'fits': True, 'text': ['one'], 'edges': [],
               'sourceSHA256': 'a' * 64, 'minPaintPt': 9, 'native': {'smallestTextPt': 9}}
        with self.assertRaises(ValueError):
            release.validate_pair_meaning(row, deepcopy(row), 'fixture', fixed=True)

    def test_pdf_measurements_are_checked_against_actual_page_bytes(self):
        record = json.loads((ROOT / 'evidence/rc19/printed.json').read_text())
        page = next(row for row in record['books']['A5']['pages'] if row['id'] == 'request-path')
        source = next(row for row in json.loads((ROOT / 'evidence/rc19/development-chromium.json').read_text())['cases'] if row['id'] == 'request-path')
        item = source['papers']['A5']
        with fitz.open(ROOT / 'evidence/rc19/paper-A5.pdf') as pdf:
            sheet = pdf[page['page'] - 1]
            release.validate_pdf_page(sheet, page, source, item, 'A5', 'valid PDF')
            with self.assertRaises(ValueError):
                release.validate_pdf_page(sheet, {**page, 'minTextPt': 0}, source, item, 'A5', 'false font')
            with self.assertRaises(ValueError):
                release.validate_pdf_page(sheet, page, source, item, 'A4', 'wrong paper')
            changed_page = {**page, 'anchors': ['存在しない原稿の本文']}
            changed_source = {**source, 'anchors': changed_page['anchors']}
            with self.assertRaises(ValueError):
                release.validate_pdf_page(sheet, changed_page, changed_source, item, 'A5', 'lost text')

    def test_overflow_does_not_hide_an_additional_readability_diagnosis(self):
        rows = json.loads((ROOT / 'evidence/rc19/development-chromium.json').read_text())['cases']
        source = next(row for row in rows if row['id'] == 'state-compact-identifiers')
        item = deepcopy(source['papers']['A5'])
        self.assertEqual(release.validate_declared_page(item, source, 'A5', 'overflow', 4), 'paper-limit')
        warning = {'code': 'native-label-readability', 'path': 'nativeLayout.readability', 'message': 'fractured identifier'}
        item['overflowInspection']['diagnostics'].append(warning)
        with self.assertRaises(ValueError):
            release.validate_declared_page(item, source, 'A5', 'false warning', 4)
        reading = next(row for row in rows if row['id'] == 'seq-english-six-caption')['papers']['A5']['profile']['readability']
        item['overflowInspection']['profile']['readability'] = deepcopy(reading)
        original = deepcopy(item)
        self.assertEqual(release.validate_declared_page(item, source, 'A5', 'overflow with genuine issue', 4), 'paper-limit')
        self.assertEqual(item, original, 'validation must not erase the original diagnosis')


if __name__ == '__main__':
    unittest.main()
