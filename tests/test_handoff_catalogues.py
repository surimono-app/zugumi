"""Predecessor inputs remain bound to Git and frozen acceptance after restoration.

These small fictional catalogues test packaging identity, not browser acceptance.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_public_handoff as handoff


class HandoffCatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-catalogue-inputs-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository, self.restored = self.root / "repository", self.root / "restored"
        self.repository.mkdir()
        self.restored.mkdir()
        self.git("init", "--quiet", "-b", "main")
        self.core = "b" * 64
        self.prefix = "evidence/rc36/acceptance-5"
        self.names = {engine: self.prefix + "/development-" + engine + ".json"
                      for engine in ("chromium", "webkit")}
        self.data = {engine: json.dumps(dict(version="0.1.0-rc.36", coreSHA256=self.core,
                    strictEnvironment=True, browser=dict(engine=engine))).encode()
                     for engine in self.names}
        self.pins = {engine: sha256(data).hexdigest() for engine, data in self.data.items()}
        for engine, name in self.names.items():
            path = self.repository / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.data[engine])
            saved = self.restored / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(self.data[engine])
        self.commit()
        self.release = SimpleNamespace(VERSION="0.1.0-rc.37", BASELINE_VERSION="0.1.0-rc.36",
            BASELINE_CORE=self.core, CATALOGUE_PATH=self.prefix, CATALOGUE_SHA256=self.pins)
        self.receipt = dict(inputSHA256={"catalogueBaseline-" + engine: checksum
                                       for engine, checksum in self.pins.items()})

    def git(self, *args):
        return subprocess.check_output([
            "git", "-C", str(self.repository), "-c", "user.name=Catalogue Fixture",
            "-c", "user.email=catalogue@example.invalid", "-c", "commit.gpgsign=false", *args,
        ], stderr=subprocess.PIPE).decode().strip()

    def commit(self):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Fictional pinned catalogue inputs")
        self.head = self.git("rev-parse", "HEAD")

    def entries(self, public=None):
        return handoff.catalogue_entries(self.repository, self.head, self.receipt,
                                         {} if public is None else public, release=self.release)

    def verify(self, records, public=None):
        return handoff.verify_catalogue_inputs(self.restored, repository=self.repository, head=self.head,
            receipt=self.receipt, public_files={} if public is None else public,
            records=records, release=self.release)

    def test_two_comparison_inputs_restore_without_changing_source_selection(self):
        public = {"src/example.ts": dict(sha256="a" * 64)}
        original = deepcopy(public)
        entries, records = self.entries(public)
        self.assertEqual(public, original)
        self.assertEqual(set(records), set(self.names.values()))
        self.assertTrue(all(entry.path is None and entry.oid for entry in entries))
        self.assertTrue(all(row["sourceSelectionMember"] is False for row in records.values()))
        self.assertEqual(self.verify(records, public), records)

    def test_catalogues_already_in_the_source_selection_are_not_duplicated(self):
        _, records = self.entries()
        public = {name: {key: row[key] for key in ("mode", "gitBlob", "bytes", "sha256")}
                  for name, row in records.items()}
        entries, records = self.entries(public)
        self.assertEqual(entries, [])
        self.assertTrue(all(row["sourceSelectionMember"] is True for row in records.values()))
        self.assertEqual(self.verify(records, public), records)

    def test_changed_acceptance_pin_cannot_borrow_a_committed_catalogue(self):
        self.receipt["inputSHA256"]["catalogueBaseline-chromium"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "pin differs from acceptance"):
            self.entries()

    def test_uncommitted_local_replacement_is_never_a_comparison_input(self):
        (self.repository / self.names["chromium"]).write_bytes(b"Uncommitted replacement")
        entries, records = self.entries()
        self.assertEqual(records[self.names["chromium"]]["sha256"], self.pins["chromium"])
        self.assertTrue(all(entry.path is None for entry in entries))

    def test_missing_git_object_is_not_filled_from_a_local_file(self):
        path = self.repository / self.names["webkit"]
        path.unlink()
        self.commit()
        path.write_bytes(self.data["webkit"])
        with self.assertRaisesRegex(ValueError, "absent from the committed Git tree"):
            self.entries()

    def test_committed_byte_change_cannot_reuse_a_passing_pin(self):
        (self.repository / self.names["chromium"]).write_bytes(b"Another committed record")
        self.commit()
        with self.assertRaisesRegex(ValueError, "differs from its pinned bytes"):
            self.entries()

    def test_pinned_bytes_still_require_the_exact_release_core_browser_and_strict_environment(self):
        for field, value in (("version", "0.1.0-rc.35"), ("coreSHA256", "c" * 64),
                             ("browser", {"engine": "webkit"}), ("strictEnvironment", False)):
            with self.subTest(field=field):
                record = json.loads(self.data["chromium"])
                record[field] = value
                data = json.dumps(record).encode()
                (self.repository / self.names["chromium"]).write_bytes(data)
                self.commit()
                self.pins["chromium"] = sha256(data).hexdigest()
                self.receipt["inputSHA256"]["catalogueBaseline-chromium"] = self.pins["chromium"]
                with self.assertRaisesRegex(ValueError, "different predecessor identity"):
                    self.entries()

    def test_committed_symlink_cannot_supply_a_catalogue(self):
        path = self.repository / self.names["chromium"]
        path.unlink()
        path.symlink_to("development-webkit.json")
        self.commit()
        with self.assertRaisesRegex(ValueError, "regular committed file"):
            self.entries()

    def test_directory_cannot_name_another_release_or_escape_evidence(self):
        for directory in ("evidence/rc35/acceptance-1", "evidence/rc36/../private", "/private"):
            with self.subTest(directory=directory):
                self.release.CATALOGUE_PATH = directory
                with self.assertRaises(ValueError):
                    self.entries()

    def test_selected_source_row_must_match_the_same_git_blob(self):
        _, records = self.entries()
        public = {name: {key: row[key] for key in ("mode", "gitBlob", "bytes", "sha256")}
                  for name, row in records.items()}
        public[self.names["chromium"]]["gitBlob"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "selected source catalogue differs"):
            self.entries(public)

    def test_forged_restored_provenance_cannot_replace_the_git_blob_or_membership(self):
        _, original = self.entries()
        for field, value in (("gitBlob", "f" * 40), ("sourceCommit", "f" * 40),
                             ("sourceSelectionMember", True), ("sha256", "0" * 64)):
            with self.subTest(field=field):
                records = deepcopy(original)
                records[self.names["chromium"]][field] = value
                with self.assertRaisesRegex(ValueError, "provenance differs"):
                    self.verify(records)

    def test_missing_or_extra_restored_catalogue_record_is_rejected(self):
        _, original = self.entries()
        for missing in (True, False):
            records = deepcopy(original)
            if missing:
                del records[self.names["chromium"]]
            else:
                records["evidence/rc36/unaccepted.json"] = deepcopy(records[self.names["chromium"]])
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "provenance differs"):
                self.verify(records)

    def test_changed_restored_bytes_and_modes_are_rejected(self):
        _, records = self.entries()
        path = self.restored / self.names["chromium"]
        path.write_bytes(b"Changed after extraction")
        with self.assertRaisesRegex(ValueError, "bytes or mode differ"):
            self.verify(records)
        path.write_bytes(self.data["chromium"])
        path.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "bytes or mode differ"):
            self.verify(records)


class RegisteredHandoffContractsTests(unittest.TestCase):
    def test_rc37_resolves_exactly_and_exposes_all_eight_distribution_roles(self):
        release = handoff.release_module("rc37")
        self.assertIs(release, handoff.release_module("0.1.0-rc.37"))
        expected = {"previous", "rc35", "rc34", "rc33", "rc32", "rc31", "rc30", "rc29"}
        self.assertEqual(set(handoff.pinned_baselines(release)), expected)
        self.assertTrue((expected - {"previous"}) <= set(handoff.regression_roles()))
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.36")

    def test_unknown_or_ambiguous_release_names_do_not_guess_a_contract(self):
        for name in ("rc999", "0.1.0-rc38", "rc.37", "0.1.0-rc37", "latest", None):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "No continuation contract"):
                handoff.release_module(name)

    def test_rc38_keeps_all_nine_exact_distribution_roles(self):
        release = handoff.release_module("rc38")
        self.assertIs(release, handoff.release_module("0.1.0-rc.38"))
        expected = {"previous", "rc36", "rc35", "rc34", "rc33", "rc32", "rc31", "rc30", "rc29"}
        self.assertEqual(set(handoff.pinned_baselines(release)), expected)
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.37")
        self.assertEqual(handoff.release_paths(release),
                         ("evidence/rc38/acceptance-final", "evidence/rc37/acceptance-4"))

    def test_rc39_keeps_ten_baselines_and_requires_the_continuation_notes(self):
        release = handoff.release_module("rc39")
        self.assertIs(release, handoff.release_module("0.1.0-rc.39"))
        expected = {"previous", "rc37", "rc36", "rc35", "rc34", "rc33", "rc32", "rc31", "rc30", "rc29"}
        self.assertEqual(set(handoff.pinned_baselines(release)), expected)
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.38")
        self.assertEqual(handoff.release_paths(release),
                         ("evidence/rc39/acceptance-final", "evidence/rc38/acceptance-3"))
        self.assertEqual(set(release.HANDOFF_DOCUMENTS),
                         {"delivery/NEXT-STEPS.md", "delivery/REMAINING-LIMITS.md"})


if __name__ == "__main__":
    unittest.main()
