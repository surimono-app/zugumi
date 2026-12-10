"""Execution fingerprints bind tool bytes without depending on cache writes."""

from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import acceptance_environment as environment


class EnvironmentFingerprintTests(unittest.TestCase):
    def directory(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-environment-unit-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "tool").write_bytes(b"original tool")
        return root

    def test_same_named_distribution_with_changed_bytes_changes_identity(self):
        root = self.directory()
        before = environment.directory_fingerprint(root)
        (root / "tool").write_bytes(b"replaced tool")
        self.assertNotEqual(environment.directory_fingerprint(root), before)

    def test_added_distribution_file_changes_identity(self):
        root = self.directory()
        before = environment.directory_fingerprint(root)
        (root / "library").write_bytes(b"extra shared library")
        self.assertNotEqual(environment.directory_fingerprint(root), before)

    def test_regular_file_links_bind_target_bytes_but_linked_directories_are_refused(self):
        root = self.directory()
        (root / "alias").symlink_to(root / "tool")
        before = environment.directory_fingerprint(root)
        (root / "tool").write_bytes(b"changed selected library")
        self.assertNotEqual(environment.directory_fingerprint(root), before)
        (root / "linked-directory").symlink_to(root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Linked tool subdirectories"):
            environment.directory_fingerprint(root)

    def test_python_package_cache_is_excluded_but_distributed_source_is_bound(self):
        root = self.directory()
        cache = root / "__pycache__/fixture.pyc"
        cache.parent.mkdir()
        cache.write_bytes(b"transient interpreter cache")
        package = SimpleNamespace(files=[Path("tool"), Path("__pycache__/fixture.pyc")], locate_file=lambda item: root / item)
        with patch.object(environment, "distribution", return_value=package), patch.object(environment, "version", return_value="1.0"):
            before = environment.package_fingerprint("fictional")
            cache.write_bytes(b"different generated cache")
            self.assertEqual(environment.package_fingerprint("fictional"), before)
            (root / "tool").write_bytes(b"modified package source")
            self.assertNotEqual(environment.package_fingerprint("fictional"), before)


if __name__ == "__main__":
    unittest.main()
