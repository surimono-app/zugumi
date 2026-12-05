"""An ER comparison must execute the declared historical build."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inspect_er_paper_fit as inspector


class ErFitBaselineTests(unittest.TestCase):
    def test_only_known_rc20_to_rc22_bytes_are_accepted(self):
        for release, checksum in (
            ('rc20', '22dd778adc489861fcd73725ce838cccb82c5696a9f0f96ee6cee304fb39c3a3'),
            ('rc21', 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'),
            ('rc22', '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'),
        ):
            with self.subTest(release=release):
                self.assertEqual(inspector.validate_baseline(release, checksum),
                                 '0.1.0-rc.' + release[2:])

    def test_another_releases_bytes_or_runtime_version_are_rejected(self):
        core = 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'
        with self.assertRaisesRegex(ValueError, 'bundle'):
            inspector.validate_baseline('rc20', core)
        with self.assertRaisesRegex(ValueError, 'runtime'):
            inspector.validate_baseline('rc21', core, '0.1.0-rc.20')
        self.assertEqual(inspector.validate_baseline('rc21', core, '0.1.0-rc.21'),
                         '0.1.0-rc.21')

    def test_unlisted_builds_cannot_become_a_baseline(self):
        for release in ('rc19', 'rc23', '0.1.0-rc.21', ''):
            with self.subTest(release=release), self.assertRaisesRegex(ValueError, 'Unknown'):
                inspector.validate_baseline(release, 'a' * 64)


if __name__ == '__main__':
    unittest.main()
