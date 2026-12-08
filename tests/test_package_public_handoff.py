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
            self.assertNotIn("continuationDocuments", manifest)
            self.assertNotIn("delivery/NEXT-STEPS.md", archive.read("HANDOFF.md").decode())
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

    def add_continuation_documents(self):
        documents = {
            "delivery/NEXT-STEPS.md": "docs/next-steps.md",
            "delivery/REMAINING-LIMITS.md": "evidence/rc35/remaining-layout-limits.md",
        }
        for path, content in {
            "docs/next-steps.md": "# Next implementation steps\n\nInspect the fictional open condition.\n",
            "evidence/rc35/remaining-layout-limits.md": "# Remaining limits\n\nNo physical printer was checked.\n",
        }.items():
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Describe fictional follow-up work and limitations")
        self.head = self.git("rev-parse", "HEAD").strip()
        return documents

    def test_required_continuation_documents_ship_with_committed_provenance(self):
        documents = self.add_continuation_documents()
        with patch.object(release, "HANDOFF_DOCUMENTS", documents, create=True):
            result = self.package()
            continuation = self.output / ("zugumi-" + release.VERSION + "-continuation.zip")
            self.assert_archive(continuation)
            with ZipFile(continuation) as archive:
                manifest = json.loads(archive.read("HANDOFF.json"))
                public = json.loads(archive.read("PUBLIC-SOURCE.json"))
                self.assertEqual(packager.public_source.tree_oid(public["files"]), result["publicTree"])
                self.assertNotIn("evidence/rc35/remaining-layout-limits.md", public["files"])
                self.assertNotIn("evidence/rc35/remaining-layout-limits.md", archive.namelist())
                for destination, source in documents.items():
                    data = (self.repo / source).read_bytes()
                    self.assertEqual(archive.read(destination), data)
                    self.assertIn("](" + destination + ")", archive.read("HANDOFF.md").decode())
                    row = manifest["continuationDocuments"][destination]
                    self.assertEqual(row, dict(sourcePath=source, sourceCommit=self.head,
                        gitBlob=self.git("rev-parse", self.head + ":" + source).strip(),
                        mode="100644", bytes=len(data), sha256=sha256(data).hexdigest(),
                        sourceSelectionMember=source in public["files"]))
                restored = self.root / "restored-with-documents"
                archive.extractall(restored)
            records = manifest["continuationDocuments"]
            packager.verify_continuation_documents(restored, repository=self.repo, head=self.head,
                public_files=public["files"], records=records, release=release)
            target = restored / "delivery/NEXT-STEPS.md"
            original = target.read_bytes()
            target.write_text("Unbound follow-up instructions\n")
            with self.assertRaisesRegex(ValueError, "restored continuation document"):
                packager.verify_continuation_documents(restored, repository=self.repo, head=self.head,
                    public_files=public["files"], records=records, release=release)
            target.write_bytes(original)
            records["delivery/NEXT-STEPS.md"]["sourceCommit"] = "0" * 40
            with self.assertRaisesRegex(ValueError, "document provenance"):
                packager.verify_continuation_documents(restored, repository=self.repo, head=self.head,
                    public_files=public["files"], records=records, release=release)

    def test_untracked_required_document_cannot_replace_a_missing_committed_note(self):
        path = self.repo / "docs/untracked-next-steps.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Not committed\n")
        documents = {"delivery/NEXT-STEPS.md": path.relative_to(self.repo).as_posix()}
        with patch.object(release, "HANDOFF_DOCUMENTS", documents, create=True):
            with self.assertRaisesRegex(ValueError, "absent from the committed Git tree"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_required_document_must_be_a_regular_utf8_markdown_file(self):
        documents = self.add_continuation_documents()
        path = self.repo / documents["delivery/REMAINING-LIMITS.md"]
        for content, message in ((b"\xff\xfe", "UTF-8 Markdown"), (b" \n", "non-empty Markdown")):
            with self.subTest(content=content):
                path.write_bytes(content)
                self.git("add", "--all")
                self.git("commit", "--quiet", "-m", "Invalid fictional note")
                with patch.object(release, "HANDOFF_DOCUMENTS", documents, create=True):
                    with self.assertRaisesRegex(ValueError, message):
                        self.package()
                self.assertFalse(self.output.exists())
        path.unlink()
        path.symlink_to("../../README.md")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Symlink is not a continuation document")
        with patch.object(release, "HANDOFF_DOCUMENTS", documents, create=True):
            with self.assertRaisesRegex(ValueError, "regular committed Markdown"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_document_contract_rejects_unsafe_or_conflicting_destinations(self):
        documents = self.add_continuation_documents()
        for destination in ("../NEXT-STEPS.md", "delivery/NEXT-STEPS.txt", "README.md"):
            with self.subTest(destination=destination):
                contract = {destination: documents["delivery/NEXT-STEPS.md"]}
                with patch.object(release, "HANDOFF_DOCUMENTS", contract, create=True):
                    with self.assertRaises(ValueError):
                        self.package()
                self.assertFalse(self.output.exists())
        target = self.repo / "delivery/NEXT-STEPS.md"
        target.parent.mkdir()
        target.write_text("# Independently committed document\n")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Keep conflicting source destination intact")
        with patch.object(release, "HANDOFF_DOCUMENTS", documents, create=True):
            with self.assertRaisesRegex(ValueError, "conflicts with selected source"):
                self.package()
        self.assertFalse(self.output.exists())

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
