"""Release dispatch keeps old entry points and forwards concrete RC20 inputs."""

from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_candidate


class VerifierDispatchTests(unittest.TestCase):
    def test_legacy_verify_and_main_are_called_without_new_arguments(self):
        for release, name in (("0.1.0-rc.19", "verify"), ("0.1.0-rc.3", "main")):
            entry = Mock()
            with self.subTest(release=release), patch.object(
                verify_candidate, "import_module", return_value=SimpleNamespace(**{name: entry})
            ):
                verify_candidate.verify_release(release)
            entry.assert_called_once_with()

    def test_rc20_receives_archive_and_runtime_as_paths(self):
        entry = Mock()
        with patch.object(verify_candidate, "import_module", return_value=SimpleNamespace(verify=entry)):
            verify_candidate.verify_release("0.1.0-rc.20", previous=Path("rc19.zip"), runtime=Path("runtime.zip"))
        entry.assert_called_once_with(Path("rc19.zip"), Path("runtime.zip"))

    def test_rc20_missing_archive_or_runtime_is_explicitly_rejected(self):
        for options in ({}, {"previous": Path("rc19.zip")}, {"runtime": Path("runtime.zip")}):
            entry = Mock()
            with self.subTest(options=options), patch.object(
                verify_candidate, "import_module", return_value=SimpleNamespace(verify=entry)
            ), self.assertRaisesRegex(ValueError, "--previous.*--runtime"):
                verify_candidate.verify_release("0.1.0-rc.20", **options)
            entry.assert_not_called()

    def test_rc21_receives_its_own_previous_archive_and_runtime(self):
        entry = Mock()
        with patch.object(verify_candidate, "import_module", return_value=SimpleNamespace(verify=entry)):
            verify_candidate.verify_release("0.1.0-rc.21", previous=Path("rc20.zip"), runtime=Path("rc21-runtime.zip"))
        entry.assert_called_once_with(Path("rc20.zip"), Path("rc21-runtime.zip"))

    def test_rc21_missing_concrete_archive_inputs_is_rejected(self):
        entry = Mock()
        with patch.object(verify_candidate, "import_module", return_value=SimpleNamespace(verify=entry)), self.assertRaisesRegex(ValueError, "--previous.*--runtime"):
            verify_candidate.verify_release("0.1.0-rc.21")
        entry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
