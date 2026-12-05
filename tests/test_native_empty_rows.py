import sys
from hashlib import sha256
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_native_empty_rows import with_legacy_empty_row_count


SVG = '<svg xmlns="http://www.w3.org/2000/svg" font-size="16px"><text>A</text><text class="noteText"><tspan>\u200b</tspan></text></svg>'


class NativeEmptyRows(unittest.TestCase):
    def test_only_real_zero_width_row_changes_legacy_count(self):
        row = {'labelCount': 1, 'blankRows': ['noteText'], 'messages': [], 'geometry': [], 'minPaintPt': 12}
        adapted = with_legacy_empty_row_count(SVG, row, 'fixture')
        self.assertEqual(adapted['labelCount'], 2)
        self.assertEqual(row['labelCount'], 1)
        self.assertEqual({k: v for k, v in adapted.items() if k != 'labelCount'},
                         {k: v for k, v in row.items() if k != 'labelCount'})

    def test_visible_text_is_never_discounted(self):
        row = {'labelCount': 2, 'blankRows': [], 'messages': [], 'geometry': []}
        visible = SVG.replace('\u200b', 'AB')
        self.assertIs(with_legacy_empty_row_count(visible, row, 'fixture'), row)

    def test_unknown_or_forged_row_count_is_rejected(self):
        for row in [
            {'labelCount': 1, 'messages': [], 'geometry': []},
            {'labelCount': 1, 'blankRows': [], 'messages': [], 'geometry': []},
            {'labelCount': 2, 'blankRows': ['noteText'], 'messages': [], 'geometry': []},
        ]:
            with self.assertRaises(ValueError):
                with_legacy_empty_row_count(SVG, row, 'fixture')

    def test_explicit_width_or_spacing_is_not_assumed_invisible(self):
        row = {'labelCount': 1, 'blankRows': ['noteText'], 'messages': [], 'geometry': []}
        for attribute in ['textLength="20"', 'letter-spacing="2px"', 'style="letter-spacing:2px"']:
            with self.assertRaises(ValueError):
                with_legacy_empty_row_count(SVG.replace('<tspan>', '<tspan ' + attribute + '>'), row, 'fixture')

    def test_blank_character_inside_visible_owner_is_not_reclassified(self):
        row = {'labelCount': 1, 'blankRows': [], 'messages': [], 'geometry': []}
        mixed = SVG.replace('<tspan>\u200b</tspan>', '<tspan>\u200b</tspan><tspan>B</tspan>')
        self.assertIs(with_legacy_empty_row_count(mixed, row, 'fixture'), row)

    def test_original_source_hash_does_not_allow_deleted_or_replaced_blank_rows(self):
        source_sha = sha256(b'sequenceDiagram\nparticipant A\nNote over A: A<br/><br/>B').hexdigest()
        row = {'labelCount': 1, 'blankRows': ['noteText'], 'messages': [],
               'geometry': [], 'sourceSHA256': source_sha}
        for damaged in [SVG.replace('<text class="noteText"><tspan>\u200b</tspan></text>', ''),
                        SVG.replace('\u200b', 'changed')]:
            with self.assertRaises(ValueError):
                with_legacy_empty_row_count(damaged, row, 'fixture')
        self.assertEqual(row['sourceSHA256'], source_sha)


if __name__ == '__main__':
    unittest.main()
