"""Check source publication boundaries against independent small Git histories."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import export_public_source as exporter


class PublicSourceExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory(prefix="zugumi-public-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repository"
        self.repo.mkdir()
        self.git("init", "--quiet", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        archive = b"immutable corresponding source\x00\xff\r\n"
        self.files = {
            "LICENSE": b"Fixture MIT copyright and permission notice\n",
            "THIRD-PARTY-NOTICES.md": b"Preserve corresponding sources\n",
            "README.md": b"The authored README must not be rewritten.\r\n",
            "package.json": b'{"name":"zugumi","version":"0.1.0-rc.29"}\n',
            "src/index.ts": b"export const immutable = true;\n",
            "scripts/tool.sh": b"#!/bin/sh\nexit 0\n",
            "fixtures/日本語 sample.mmd": "flowchart LR\nA[確認] --> B[印刷]\n".encode(),
            "comparison/vendor/engine.js": b"// Original offline dependency bytes\r\n",
            "licenses/elk-sources/source.zip": archive,
            "licenses/elk-sources.json": json.dumps([{
                "wrapperArchive": "elk-sources/source.zip",
                "archiveSha256": hashlib.sha256(archive).hexdigest(),
                "selectedCoreArchive": "elk-sources/source.zip",
                "selectedCoreArchiveSha256": hashlib.sha256(archive).hexdigest(),
            }]).encode(),
            "licenses/elk-java/inventory.json": json.dumps([{
                "included": "elk-sources/source.zip",
                "sha256": hashlib.sha256(archive).hexdigest(),
            }]).encode(),
            "licenses/other/NOTICE": b"A notice outside the known inventories\n",
            "evidence/bundle-contents.json": b'{"version":"fixture"}\n',
            "evidence/rc8/fonts/surimono-font-demo.woff2": b"fictional WOFF2 data\x00\xff",
            "evidence/rc8/fonts/surimono-font-demo-OFL.txt": b"Fixture font copyright and OFL\n",
            "evidence/rc10/systems/editor-font.js": b"globalThis.FontFixture = {};\n",
            "evidence/rc10/systems/fonts-OFL.txt": b"Fixture editor font copyright and OFL\n",
            "evidence/rc28/development-chromium.json": b'{"baseline":"chromium"}\n',
            "evidence/rc28/development-webkit.json": b'{"baseline":"webkit"}\n',
            "evidence/rc29/acceptance-retry-1/development-chromium.json": b'{"baseline":"final-rc29-chromium"}\n',
            "evidence/rc29/acceptance-retry-1/development-webkit.json": b'{"baseline":"final-rc29-webkit"}\n',
            "evidence/rc28/license-mit/verification.json": b'{"license":"MIT"}\n',
            "evidence/elk-gwt-build.json": b'{"worker":"incomplete"}\n',
            "evidence/elk-wrapper-rebuild.json": b'{"wrappers":"matched"}\n',
            "evidence/rc29/verification.json": b'{"accepted":true}\n',
            "evidence/rc29/report.json": b'{"release":"rc29"}\n',
            "evidence/rc29/source-checks.json": b'{"tests":1}\n',
            "evidence/rc29/catalogue-comparison-chromium.json": b'{"regressions":0}\n',
            "evidence/rc29/catalogue-comparison-webkit.json": b'{"regressions":0}\n',
            "evidence/rc29/acceptance.json": b'{"accepted":true}\n',
            "evidence/rc29/site-check.json": b'{"privateSession":"fixture-only"}\n',
            "evidence/rc29/arbitrary.json": b'{"notReviewedForPublication":true}\n',
            "evidence/rc29/nested/verification.json": b'{"notAnAllowedRootReceipt":true}\n',
            "evidence/rc29/current.svg": b"<svg/>\n",
            "evidence/rc27/verification.json": b'{"historical":true}\n',
            ".docs/private-history.md": b"Historical private working notes\n",
        }
        for name, data in self.files.items():
            self.write(name, data)
        (self.repo / "scripts/tool.sh").chmod(0o755)
        self.commit("Fixture source baseline")
        self.head = self.git("rev-parse", "HEAD").strip()
        self.output = self.root / "public"

    def git(self, *args, cwd=None):
        return subprocess.check_output([
            "git", "-C", str(cwd or self.repo), "-c", f"core.excludesFile={os.devnull}",
            "-c", "maintenance.auto=false", "-c", "gc.auto=0",
            "-c", "user.name=Source Export Fixture",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args,
        ], stderr=subprocess.PIPE).decode()

    def write(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", message)

    def export(self, output=None, **kwargs):
        return exporter.export_public_source(output or self.output, repository=self.repo, **kwargs)

    def test_immutable_source_boundaries_notices_bytes_and_modes(self):
        index = (self.repo / ".git/index").read_bytes()
        self.write("src/index.ts", b"dirty working changes must not publish\n")
        self.write("untracked.txt", b"not committed\n")
        record = self.export()
        excluded = {
            ".docs/private-history.md", "evidence/rc27/verification.json",
            "evidence/rc29/site-check.json", "evidence/rc29/arbitrary.json",
            "evidence/rc29/nested/verification.json", "evidence/rc29/current.svg",
        }
        self.assertEqual(set(record["files"]), set(self.files) - excluded)
        self.assertEqual(record["sourceCommit"], self.head)
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.head)
        for name in record["files"]:
            self.assertEqual((self.output / "source" / name).read_bytes(), self.files[name], name)
        self.assertTrue((self.output / "source/scripts/tool.sh").stat().st_mode & 0o111)
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_deterministic_manifest_tree_matches_git_and_public_clone_reexports(self):
        first = self.export()
        second = self.root / "second"
        self.export(second)
        self.assertEqual((self.output / "manifest.json").read_bytes(), (second / "manifest.json").read_bytes())
        public = self.root / "public-checkout"
        shutil.copytree(self.output / "source", public)
        self.git("init", "--quiet", cwd=public)
        self.git("config", "core.autocrlf", "false", cwd=public)
        self.git("add", "--all", cwd=public)
        self.assertEqual(self.git("write-tree", cwd=public).strip(), first["publicTree"])
        self.git("commit", "--quiet", "-m", "Public source import", cwd=public)
        exported = exporter.export_public_source(self.root / "public-again", repository=public)
        self.assertEqual(exported["files"], first["files"])
        self.assertEqual(exported["publicTree"], first["publicTree"])

    def test_only_explicit_small_current_release_receipts_are_selected(self):
        self.write("evidence/rc29/report.json", b" " * (exporter.MAX_CURRENT_RECEIPT_BYTES + 1))
        self.write("evidence/rc28/acceptance.json", b'{}')
        self.commit("Oversized current receipt")
        record = self.export()
        self.assertNotIn("evidence/rc29/report.json", record["files"])
        self.assertNotIn("evidence/rc28/acceptance.json", record["files"])
        self.assertEqual(record["omitted"]["oversizedCurrentReceipts"], [{
            "path": "evidence/rc29/report.json", "bytes": exporter.MAX_CURRENT_RECEIPT_BYTES + 1,
        }])
        self.assertIn("evidence/rc28/development-chromium.json", record["files"])

    def test_selected_commit_determines_release_and_ignores_later_work(self):
        self.write("package.json", b'{"version":"0.1.0-rc.30"}')
        self.write("evidence/rc30/verification.json", b'{}')
        self.commit("Next release")
        record = self.export(ref=self.head)
        self.assertEqual(record["version"], "0.1.0-rc.29")
        self.assertNotIn("evidence/rc30/verification.json", record["files"])
        self.assertIn("evidence/rc29/verification.json", record["files"])

    def test_rc30_keeps_only_the_exact_final_rc29_catalogues_as_historical_baselines(self):
        self.write("package.json", b'{"version":"0.1.0-rc.30"}')
        self.write("evidence/rc30/verification.json", b'{"current":true}')
        for name in (
            "evidence/rc29/acceptance-retry-1/acceptance.json",
            "evidence/rc29/acceptance-retry-1/site-check.json",
            "evidence/rc29/failed-attempt/development-chromium.json",
        ):
            self.write(name, b'{"unselected":true}')
        self.commit("Advance to RC30 with retained comparison inputs")
        record = self.export()
        historical = {name for name in record["files"] if name.startswith("evidence/rc29/")}
        expected = {
            "evidence/rc29/acceptance-retry-1/development-chromium.json",
            "evidence/rc29/acceptance-retry-1/development-webkit.json",
        }
        self.assertEqual(historical, expected)
        self.assertIn("evidence/rc30/verification.json", record["files"])
        for name in expected:
            self.assertEqual((self.output / "source" / name).read_bytes(), self.files[name])
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_rc31_retains_final_rc30_catalogues_without_selecting_other_historical_receipts(self):
        self.write("package.json", b'{"version":"0.1.0-rc.31"}')
        self.write("evidence/rc31/verification.json", b'{"current":true}')
        expected = {
            f"evidence/rc30/acceptance-1/development-{engine}.json":
                json.dumps({"baseline": "final-rc30-" + engine}).encode()
            for engine in ("chromium", "webkit")
        }
        for name, data in expected.items():
            self.write(name, data)
        for name in (
            "evidence/rc30/verification.json", "evidence/rc30/report.json",
            "evidence/rc30/acceptance-1/acceptance.json",
            "evidence/rc30/acceptance-1/site-check.json",
            "evidence/rc30/failed-attempt/development-chromium.json",
        ):
            self.write(name, b'{"unselected":true}')
        self.commit("Advance to RC31 while preserving exact comparison inputs")
        record = self.export()
        historical = {name for name in record["files"] if name.startswith("evidence/rc30/")}
        self.assertEqual(historical, set(expected))
        self.assertIn("evidence/rc31/verification.json", record["files"])
        self.assertEqual(record["selection"]["currentReleasePrefix"], "evidence/rc31/")
        for name, data in expected.items():
            self.assertEqual((self.output / "source" / name).read_bytes(), data)
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc29/acceptance-retry-1/development-{engine}.json"
            self.assertEqual((self.output / "source" / name).read_bytes(), self.files[name])
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_rc32_keeps_exact_rc31_catalogues_without_promoting_other_old_receipts(self):
        self.write("package.json", b'{"version":"0.1.0-rc.32"}')
        self.write("evidence/rc32/verification.json", b'{"current":true}')
        expected = {
            f"evidence/rc31/acceptance-1/development-{engine}.json":
                json.dumps({"baseline": "final-rc31-" + engine}).encode()
            for engine in ("chromium", "webkit")
        }
        for name, data in expected.items():
            self.write(name, data)
        for name in ("evidence/rc31/verification.json", "evidence/rc31/report.json",
                     "evidence/rc31/acceptance-1/acceptance.json", "evidence/rc31/failed-attempt/development-chromium.json"):
            self.write(name, b'{"unselected":true}')
        self.commit("Advance to RC32 with exact RC31 catalogue inputs")
        record = self.export()
        historical = {name for name in record["files"] if name.startswith("evidence/rc31/")}
        self.assertEqual(historical, set(expected))
        self.assertIn("evidence/rc32/verification.json", record["files"])
        self.assertEqual(record["selection"]["currentReleasePrefix"], "evidence/rc32/")
        for name, data in expected.items():
            self.assertEqual((self.output / "source" / name).read_bytes(), data)
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_existing_files_directories_and_symlinks_are_never_overwritten(self):
        for kind in ("file", "directory", "symlink"):
            path = self.root / kind
            if kind == "file":
                path.write_text("keep this")
            elif kind == "directory":
                path.mkdir()
                (path / "user.txt").write_text("keep this")
            else:
                path.symlink_to(self.root / "missing-target", target_is_directory=True)
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "already exists"):
                self.export(path)
            if kind == "file":
                self.assertEqual(path.read_text(), "keep this")
            elif kind == "directory":
                self.assertEqual((path / "user.txt").read_text(), "keep this")
            else:
                self.assertTrue(path.is_symlink())

    def test_rc33_keeps_final_rc32_catalogues_and_excludes_failed_attempts_and_other_receipts(self):
        self.write("package.json", b'{"version":"0.1.0-rc.33"}')
        self.write("evidence/rc33/verification.json", b'{"current":true}')
        expected = {
            f"evidence/rc32/acceptance-2/development-{engine}.json":
                json.dumps({"baseline": "final-rc32-" + engine}).encode()
            for engine in ("chromium", "webkit")
        }
        for name, data in expected.items():
            self.write(name, data)
        for name in ("evidence/rc32/verification.json", "evidence/rc32/report.json",
                     "evidence/rc32/acceptance-2/acceptance.json", "evidence/rc32/acceptance-1/development-chromium.json",
                     "evidence/rc32/report-postprocessing-amendment.json"):
            self.write(name, b'{"unselected":true}')
        self.commit("Advance to RC33 with exact final RC32 comparison inputs")
        record = self.export()
        historical = {name for name in record["files"] if name.startswith("evidence/rc32/")}
        self.assertEqual(historical, set(expected))
        self.assertIn("evidence/rc33/verification.json", record["files"])
        self.assertEqual(record["selection"]["currentReleasePrefix"], "evidence/rc33/")
        for name, data in expected.items():
            self.assertEqual((self.output / "source" / name).read_bytes(), data)
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_rc34_keeps_final_rc33_catalogues_and_excludes_failed_attempts_and_other_receipts(self):
        self.write("package.json", b'{"version":"0.1.0-rc.34"}')
        self.write("evidence/rc34/verification.json", b'{"current":true}')
        expected = {
            f"evidence/rc33/acceptance-2/development-{engine}.json":
                json.dumps({"baseline": "final-rc33-" + engine}).encode()
            for engine in ("chromium", "webkit")
        }
        for name, data in expected.items():
            self.write(name, data)
        for name in ("evidence/rc33/verification.json", "evidence/rc33/report.json",
                     "evidence/rc33/acceptance-2/acceptance.json", "evidence/rc33/acceptance-1/development-chromium.json"):
            self.write(name, b'{"unselected":true}')
        self.commit("Advance to RC34 with exact final RC33 comparison inputs")
        record = self.export()
        historical = {name for name in record["files"] if name.startswith("evidence/rc33/")}
        self.assertEqual(historical, set(expected))
        self.assertIn("evidence/rc34/verification.json", record["files"])
        self.assertEqual(record["selection"]["currentReleasePrefix"], "evidence/rc34/")
        for name, data in expected.items():
            self.assertEqual((self.output / "source" / name).read_bytes(), data)
        self.assertEqual(record, exporter.verify_export(self.output))

    def test_source_destination_and_parent_alias_are_checked_before_writing(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.export(self.repo / "export")
        alias = self.root / "checkout-alias"
        alias.symlink_to(self.repo, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.export(alias / "export")
        self.assertFalse((self.repo / "export").exists())

    def test_symlink_or_submodule_input_is_rejected(self):
        path = self.repo / "src/link"
        path.symlink_to("../../outside")
        self.commit("Tracked symbolic link")
        with self.assertRaisesRegex(ValueError, "symlink or submodule"):
            self.export()
        self.assertFalse(self.output.exists())
        self.git("rm", "--quiet", "src/link")
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.head + ",vendor/submodule")
        self.git("commit", "--quiet", "-m", "Tracked submodule")
        with self.assertRaisesRegex(ValueError, "symlink or submodule"):
            self.export()

    def test_font_fixture_without_its_notice_cannot_be_exported(self):
        (self.repo / "evidence/rc8/fonts/surimono-font-demo-OFL.txt").unlink()
        self.commit("Missing font notice")
        with self.assertRaisesRegex(ValueError, "Font fixture requires"):
            self.export()
        self.assertFalse(self.output.exists())

    def test_missing_or_changed_corresponding_sources_fail_before_publication(self):
        archive = "licenses/elk-sources/source.zip"
        self.write(archive, b"modified source bytes")
        self.commit("Changed source archive")
        with self.assertRaisesRegex(ValueError, "pinned hash"):
            self.export()
        self.assertFalse(self.output.exists())
        (self.repo / archive).unlink()
        self.commit("Missing source archive")
        with self.assertRaisesRegex(ValueError, "pinned hash"):
            self.export()
        self.assertFalse(self.output.exists())

    def test_file_tampering_mode_changes_and_unlisted_files_fail_verification(self):
        self.export()
        target = self.output / "source/src/index.ts"
        original = target.read_bytes()
        target.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "bytes or mode"):
            exporter.verify_export(self.output)
        target.write_bytes(original)
        target.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "bytes or mode"):
            exporter.verify_export(self.output)
        target.chmod(0o644)
        (self.output / "source/unlisted.txt").write_text("unexpected")
        with self.assertRaisesRegex(ValueError, "Unexpected export file"):
            exporter.verify_export(self.output)

    def test_tree_checksum_and_tampered_policy_are_verified_independently(self):
        record = self.export()
        manifest = self.output / "manifest.json"
        altered = deepcopy(record)
        altered["publicTree"] = "0" * 40
        manifest.write_text(json.dumps(altered))
        with self.assertRaisesRegex(ValueError, "tree checksum"):
            exporter.verify_export(self.output)
        raw = b'{"private":"must not be automatically published"}'
        name = "evidence/rc29/site-check.json"
        (self.output / "source" / name).write_bytes(raw)
        record["files"][name] = {
            "mode": "100644", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "gitBlob": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(),
        }
        record["publicTree"] = exporter.tree_oid(record["files"])
        manifest.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "selection policy"):
            exporter.verify_export(self.output)

    def test_destination_created_during_export_is_not_replaced(self):
        original = exporter.verify_export
        def racing_verification(path):
            result = original(path)
            self.output.mkdir()
            (self.output / "user.txt").write_text("keep this newer directory")
            return result
        with patch.object(exporter, "verify_export", side_effect=racing_verification):
            with self.assertRaises(FileExistsError):
                self.export()
        self.assertEqual((self.output / "user.txt").read_text(), "keep this newer directory")

    def test_unsafe_paths_and_case_collisions_are_rejected(self):
        for name in (".", "../escape", "/absolute", "a//b", "a/./b", "a/../b", "a\\b", "C:drive", ".Git/config", "a\nname"):
            with self.subTest(path=name), self.assertRaises(ValueError):
                exporter.safe_path(name)
        # Test the committed source tree, not the case sensitivity of this disk.
        blob = self.git("rev-parse", "HEAD:README.md").strip()
        names = {"Case/first.txt", "case/second.txt"}
        for name in sorted(names):
            self.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
        self.git("commit", "--quiet", "-m", "Case-sensitive-only directory names")
        self.assertTrue(names <= set(self.git("ls-tree", "-r", "--name-only", "HEAD").splitlines()))
        with self.assertRaisesRegex(ValueError, "collide"):
            self.export()


if __name__ == "__main__":
    unittest.main()
