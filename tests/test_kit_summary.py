"""Human-facing entry counts must match the packaged catalogue and PDF list."""

import unittest

from inspect_kit_entry import validate_entry_counts


class KitSummaryTest(unittest.TestCase):
    def check_counts(self, **changes):
        values = {
            'catalogue': '工程図など26書式・348原稿をA4とA5で試せます。',
            'papers': '今回のPDFは各18ページです。',
            'reader': 'RC24の18原稿を確認する',
            'a4': 'RC24の18原稿をA4の原寸で確認する（PDF・18ページ）',
            'a5': 'RC24の18原稿をA5の原寸で確認する（PDF・18ページ）',
        }
        values.update(changes)
        validate_entry_counts(values, documents=348, formats=26, manuscripts=18)

    def test_correct_visible_counts(self):
        self.check_counts()

    def test_stale_catalogue_text_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'catalogue'):
            self.check_counts(catalogue='工程図など26書式・311原稿を試せます。')

    def test_stale_pdf_summary_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'PDF'):
            self.check_counts(papers='今回のPDFは各26ページです。')

    def test_each_pdf_link_and_reader_count_are_checked(self):
        for key in ('reader', 'a4', 'a5'):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.check_counts(**{key: 'RC24の19原稿（PDF・19ページ）'})


if __name__ == '__main__':
    unittest.main()
