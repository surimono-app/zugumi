"""Continuation kits must preserve actual public history and accepted bytes.

The tiny test repository and schema receipts are fictional. No browser run or
historical release acceptance is established by these packaging tests.
"""

from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_public_handoff as packager
import reproduce_rc35 as release
from test_verify_frozen_acceptance import AcceptanceFixture


class PublicHandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-public-handoff-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.baselines = {}
        cores = {}
        for role in ("previous", "rc33", "rc32", "rc31", "rc30", "rc29"):
            directory = self.root / role / "dist"
            directory.mkdir(parents=True)
            data = ("// fictional pinned " + role + " core\n").encode()
            (directory / "zugumi.js").write_bytes(data)
            self.baselines[role], cores[role] = directory, sha256(data).hexdigest()
        catalogue_data = {
            engine: json.dumps({"version": release.BASELINE_VERSION, "coreSHA256": cores["previous"],
                                "strictEnvironment": True, "browser": {"engine": engine}}).encode()
            for engine in release.ENGINES
        }
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(release, "BASELINE_CORE", cores["previous"]))
        stack.enter_context(patch.object(release, "HISTORICAL_CORES", {key: value for key, value in cores.items()
                                                                    if key != "previous"}))
        stack.enter_context(patch.object(release, "CATALOGUE_SHA256", {
            engine: sha256(data).hexdigest() for engine, data in catalogue_data.items()
        }))
        self.fixture = AcceptanceFixture(self.root)
        self.repo, self.evidence = self.fixture.root, self.fixture.evidence
        self.output = self.root / "delivery"
        self.runtime = self.root / "runtime.zip"
        self.runtime.write_bytes(b"fictional accepted runtime archive; unit test only\n")
        runtime_sha = packager.digest(self.runtime)
        self.fixture.identities["runtimeArchive"] = runtime_sha
        self.fixture.receipt["runtimeArchiveSHA256"] = runtime_sha
        for index, stage in enumerate(self.fixture.stages):
            if stage.name.startswith("runtime-"):
                self.fixture.rewrite_stage(index, lambda data: data.update(archiveSHA256=runtime_sha))
        self.fixture.save()
        source_archive = b"fictional corresponding source bytes\n"
        source_sha = sha256(source_archive).hexdigest()
        for name, data in {
            ".gitignore": b"dist/\nnode_modules/\n",
            "LICENSE": b"Fixture MIT license\n",
            "THIRD-PARTY-NOTICES.md": b"Fixture corresponding source notices\n",
            "README.md": b"Fictional public project for packaging tests\n",
            "licenses/elk-sources/source.zip": source_archive,
            "licenses/elk-sources.json": json.dumps([{
                "wrapperArchive": "elk-sources/source.zip", "archiveSha256": source_sha,
                "selectedCoreArchive": "elk-sources/source.zip", "selectedCoreArchiveSha256": source_sha,
            }]).encode(),
            "licenses/elk-java/inventory.json": json.dumps([{
                "included": "elk-sources/source.zip", "sha256": source_sha,
            }]).encode(),
            **{packager.CATALOGUE_PATH + "/development-" + engine + ".json": data
               for engine, data in catalogue_data.items()},
        }.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.git("init", "--quiet", "-b", "main")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Fictional public source import")
        self.head = self.git("rev-parse", "HEAD").strip()

    def git(self, *arguments, cwd=None):
        return subprocess.check_output([
            "git", "-C", str(cwd or self.repo), "-c", "user.name=Public Handoff Fixture",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *arguments,
        ], stderr=subprocess.PIPE).decode()

    def package(self, output=None):
        return packager.create_public_handoff(
            output or self.output, repository=self.repo, acceptance=self.evidence,
            runtime=self.runtime, distributions=self.baselines,
        )

    def assert_archive(self, path):
        with ZipFile(path) as archive:
            self.assertEqual(archive.namelist(), sorted(set(archive.namelist())))
            rows = [line.split("  ", 1) for line in archive.read("SHA256SUMS.txt").decode().splitlines()]
            self.assertEqual({name for _, name in rows}, set(archive.namelist()) - {"SHA256SUMS.txt"})
            for checksum, name in rows:
                self.assertEqual(sha256(archive.read(name)).hexdigest(), checksum, name)
            for row in archive.infolist():
                self.assertEqual(row.date_time, (1980, 1, 1, 0, 0, 0))

    def test_complete_kit_binds_public_history_all_six_controls_runtime_and_evidence(self):
        result = self.package()
        self.assertFalse(result["originalRecoveredHistoryIncluded"])
        self.assertEqual(result["git"]["head"], self.head)
        for row in result["archives"]:
            self.assert_archive(self.output / row["name"])
            self.assertEqual(packager.digest(self.output / row["name"]), row["sha256"])
        continuation = self.output / ("zugumi-" + release.VERSION + "-continuation.zip")
        with ZipFile(continuation) as archive:
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertEqual(manifest["kind"], "public-source-continuation")
            self.assertFalse(manifest["originalRecoveredHistoryIncluded"])
            self.assertEqual(set(manifest["baselines"]), {"rc34", "rc33", "rc32", "rc31", "rc30", "rc29"})
            self.assertEqual(manifest["acceptance"]["stages"], 44)
            for engine in release.ENGINES:
                self.assertIn(packager.CATALOGUE_PATH + "/development-" + engine + ".json", archive.namelist())
            self.assertEqual(archive.read(manifest["runtime"]["path"]), self.runtime.read_bytes())
            self.assertEqual(archive.read(manifest["acceptance"]["path"]),
                             (self.evidence / "acceptance.json").read_bytes())
            self.assertIn("licenses/elk-sources/source.zip", archive.namelist())
            self.assertIn("dist/zugumi.js", archive.namelist())
            self.assertNotIn(".git/config", archive.namelist())
        history = self.output / ("zugumi-" + release.VERSION + "-public-history.zip")
        with ZipFile(history) as archive:
            manifest = json.loads(archive.read("MANIFEST.json"))
            self.assertEqual(manifest["kind"], "public-git-history")
            self.assertFalse(manifest["originalRecoveredHistoryIncluded"])
            self.assertNotIn("baseline", manifest)
            bundle = self.root / "restored.bundle"
            bundle.write_bytes(archive.read("zugumi.git.bundle"))
        restored = self.root / "restored.git"
        self.git("clone", "--mirror", str(bundle), str(restored))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=restored).strip(), self.head)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")

    def test_repeated_packaging_is_byte_reproducible(self):
        first = self.package()
        second = self.package(self.root / "delivery-again")
        self.assertEqual(first, second)
        self.assertEqual((self.output / "DELIVERY.json").read_bytes(),
                         (self.root / "delivery-again/DELIVERY.json").read_bytes())

    def test_pinned_predecessor_catalogues_ship_without_extending_the_source_selection(self):
        # A release can pin a later successful attempt outside the historical
        # source-export allowlist. Other records in that folder must stay out.
        directory = "evidence/rc34/accepted-later"
        for engine in release.ENGINES:
            original = self.repo / packager.CATALOGUE_PATH / ("development-" + engine + ".json")
            target = self.repo / directory / original.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes())
        (self.repo / directory / "unrelated.json").write_text('{"notAccepted":true}\n')
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Pin a later predecessor catalogue attempt")
        self.head = self.git("rev-parse", "HEAD").strip()
        with patch.object(packager, "CATALOGUE_PATH", directory):
            result = self.package()
            continuation = self.output / ("zugumi-" + release.VERSION + "-continuation.zip")
            with ZipFile(continuation) as archive:
                manifest = json.loads(archive.read("HANDOFF.json"))
                public = json.loads(archive.read("PUBLIC-SOURCE.json"))
                self.assertEqual(packager.public_source.tree_oid(public["files"]), result["publicTree"])
                self.assertNotIn(directory + "/unrelated.json", archive.namelist())
                self.assertNotIn("packagingAdapter", manifest)
                for engine in release.ENGINES:
                    name = directory + "/development-" + engine + ".json"
                    self.assertNotIn(name, public["files"])
                    row = manifest["catalogueInputs"][name]
                    self.assertFalse(row["sourceSelectionMember"])
                    self.assertEqual(row["sourceCommit"], self.head)
                    self.assertEqual(row["gitBlob"], self.git("rev-parse", self.head + ":" + name).strip())
                    self.assertEqual(sha256(archive.read(name)).hexdigest(), release.CATALOGUE_SHA256[engine])
                restored = self.root / "restored-continuation"
                archive.extractall(restored)
            packager.verify_catalogue_inputs(restored, repository=self.repo, head=self.head,
                receipt=self.fixture.receipt, public_files=public["files"],
                records=manifest["catalogueInputs"], release=release)

    def test_existing_delivery_is_never_overwritten(self):
        self.output.mkdir()
        marker = self.output / "keep.txt"
        marker.write_text("old handoff")
        with self.assertRaisesRegex(ValueError, "never overwritten"):
            self.package()
        self.assertEqual(marker.read_text(), "old handoff")

    def test_parent_alias_cannot_hide_delivery_inside_source(self):
        other = self.root / "other"
        other.mkdir()
        output = other / ".." / self.repo.name / "delivery"
        with self.assertRaisesRegex(ValueError, "outside the source checkout"):
            self.package(output)
        self.assertFalse((self.repo / "delivery").exists())

    def test_delivery_cannot_mutate_accepted_evidence_or_baseline_directories(self):
        for directory in (self.evidence, self.baselines["previous"], self.baselines["rc29"]):
            with self.subTest(directory=directory):
                before = packager.inventory(directory)
                with self.assertRaisesRegex(ValueError, "outside the source checkout"):
                    self.package(directory / "delivery")
                self.assertEqual(packager.inventory(directory), before)

    def test_wrong_baseline_is_rejected_without_a_delivery(self):
        (self.baselines["previous"] / "zugumi.js").write_text("another release")
        with self.assertRaisesRegex(ValueError, "exact pinned baseline"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_unrecorded_baseline_javascript_is_rejected(self):
        (self.baselines["rc29"] / "added.js").write_text("unaccepted baseline asset")
        with self.assertRaisesRegex(ValueError, "Baseline asset inventory"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_symlink_baseline_and_dirty_distribution_are_rejected(self):
        directory = self.baselines["rc30"]
        link = self.root / "linked-baseline"
        link.symlink_to(directory, target_is_directory=True)
        self.baselines["rc30"] = link
        with self.assertRaisesRegex(ValueError, "regular directory"):
            self.package()
        self.baselines["rc30"] = directory
        (self.repo / "dist/zugumi.js").write_text("changed current distribution")
        with self.assertRaisesRegex(ValueError, "Distribution differs"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_truncated_receipt_is_rejected_before_any_archive(self):
        self.fixture.receipt["steps"].pop()
        self.fixture.save()
        with self.assertRaisesRegex(ValueError, "truncated"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_changed_runtime_and_tracked_source_are_rejected(self):
        original = self.runtime.read_bytes()
        self.runtime.write_bytes(b"another runtime")
        with self.assertRaisesRegex(ValueError, "Runtime differs"):
            self.package()
        self.runtime.write_bytes(original)
        (self.repo / "README.md").write_text("uncommitted public source")
        with self.assertRaisesRegex(ValueError, "Tracked files are dirty"):
            self.package()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
