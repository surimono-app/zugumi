"""Streaming must keep the existing ZIP bytes and reject changed inputs."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_candidate as candidate


class StreamingZipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.stamp = 1735689601

    def test_same_bytes_order_time_mode_and_compression_as_legacy_writer(self):
        contents = {
            "zugumi/日本語.txt": "紙面の原稿\n".encode() * 1200,
            "OPEN.html": b"<html>open</html>\n",
            "zugumi/empty.txt": b"",
            "review/changes.patch": bytes(range(256)) * 100,
            "review/changes-since-rc26.patch": bytes(range(256)) * 100,
        }
        contents["SHA256SUMS.txt"] = "".join(
            f"{hashlib.sha256(data).hexdigest()}  {name}\n"
            for name, data in sorted(contents.items())
        ).encode()
        sources = {}
        for index, (name, data) in enumerate(contents.items()):
            path = self.root / f"source-{index}"
            path.write_bytes(data)
            sources[name] = path
        legacy = self.root / "legacy.zip"
        with zipfile.ZipFile(legacy, "w") as archive:
            for name, data in sorted(contents.items()):
                info = zipfile.ZipInfo(
                    name,
                    datetime.fromtimestamp(self.stamp, timezone.utc).timetuple()[:6],
                )
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(
                    info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7
                )
        actual = self.root / "streamed.zip"
        # Deliberately split both UTF-8 text and the compression input into small reads.
        with (
            patch.object(candidate, "CHUNK_SIZE", 37),
            patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")),
        ):
            hashes = candidate.hash_sources(sources)
            checksum = candidate.write_archive(actual, sources, hashes, self.stamp)
        self.assertEqual(actual.read_bytes(), legacy.read_bytes())
        self.assertEqual(checksum, hashlib.sha256(legacy.read_bytes()).hexdigest())
        with zipfile.ZipFile(actual) as archive:
            self.assertEqual(archive.namelist(), sorted(contents))
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                {info.filename: archive.read(info) for info in archive.infolist()},
                contents,
            )

    def test_change_after_hashing_never_replaces_a_completed_archive(self):
        source = self.root / "product.js"
        source.write_bytes(b"verified product")
        sources = {"zugumi/dist/product.js": source}
        hashes = candidate.hash_sources(sources)
        source.write_bytes(b"modified product")
        output = self.root / "candidate.zip"
        output.write_bytes(b"previous completed archive")
        with self.assertRaisesRegex(ValueError, "changed after hashing"):
            candidate.write_archive(output, sources, hashes, self.stamp)
        self.assertEqual(output.read_bytes(), b"previous completed archive")
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_unhashed_or_invalid_entries_cannot_be_published(self):
        for sources, hashes, error in (
            ({"zugumi/a": b"a"}, {}, "inventory"),
            ({"../escape": b"a"}, {"../escape": hashlib.sha256(b"a").hexdigest()}, "path"),
        ):
            with self.subTest(sources=sources):
                output = self.root / "candidate.zip"
                with self.assertRaisesRegex(ValueError, error):
                    candidate.write_archive(output, sources, hashes, self.stamp)
                self.assertFalse(output.exists())


class GitSourceStreamingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@localhost")
        self.original = {"日本語.txt": "元の原稿\n".encode(), "empty": b""}
        for name, data in self.original.items():
            (self.repo / name).write_bytes(data)
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        (self.repo / "binary.dat").write_bytes(bytes(range(256)) * 250)
        self.git("add", ".")
        self.git("commit", "-qm", "candidate")
        self.head = self.git("rev-parse", "HEAD").decode().strip()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def test_one_batch_process_reads_committed_bytes_in_bounded_chunks(self):
        output = self.root / "candidate.zip"
        with patch.object(candidate, "ROOT", self.repo):
            sources = candidate.committed_sources(self.head)
            (self.repo / "日本語.txt").write_text("uncommitted change")
            with (
                patch.object(candidate, "CHUNK_SIZE", 1024),
                patch.object(candidate.subprocess, "Popen", wraps=subprocess.Popen) as popen,
                patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")),
                candidate.GitBlobs() as blobs,
            ):
                hashes = candidate.hash_sources(sources, blobs)
                candidate.write_archive(output, sources, hashes, 1735689600, blobs)
            self.assertEqual(popen.call_count, 1)
        with zipfile.ZipFile(output) as archive:
            for name, data in self.original.items():
                self.assertEqual(archive.read("zugumi/" + name), data)
            self.assertEqual(archive.read("zugumi/binary.dat"), bytes(range(256)) * 250)

    def test_missing_git_object_stops_the_hash_pass(self):
        with patch.object(candidate, "ROOT", self.repo), candidate.GitBlobs() as blobs:
            with self.assertRaisesRegex(ValueError, "Git blob"):
                candidate.hash_sources({"zugumi/a": candidate.GitBlob("0" * 40, 1)}, blobs)

    def test_equal_bases_share_one_patch_file_but_keep_both_delivery_names(self):
        work = self.root / "patches"
        work.mkdir()
        previous = "review/changes-since-rc26.patch"
        with (
            patch.object(candidate, "ROOT", self.repo),
            patch.object(candidate, "BASELINE_TREE", self.base),
            patch.object(candidate, "PREVIOUS_TREE", self.base),
            patch.object(candidate.subprocess, "run", wraps=subprocess.run) as run,
        ):
            sources = candidate.patch_sources(work, self.head, previous)
        self.assertEqual(set(sources), {"review/changes.patch", previous})
        self.assertEqual(sources["review/changes.patch"], sources[previous])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(
            sources[previous].read_bytes(),
            self.git("diff", "--full-index", "--binary", "--no-ext-diff", self.base, self.head),
        )

    def test_different_bases_keep_their_independent_patch_bytes(self):
        work = self.root / "patches"
        work.mkdir()
        previous = "review/changes-since-rc26.patch"
        current_tree = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        with (
            patch.object(candidate, "ROOT", self.repo),
            patch.object(candidate, "BASELINE_TREE", self.base),
            patch.object(candidate, "PREVIOUS_TREE", current_tree),
        ):
            sources = candidate.patch_sources(work, self.head, previous)
        self.assertNotEqual(sources["review/changes.patch"], sources[previous])
        self.assertGreater(sources["review/changes.patch"].stat().st_size, 0)
        self.assertEqual(sources[previous].read_bytes(), b"")

    def test_failed_git_diff_is_not_accepted_as_an_empty_patch(self):
        work = self.root / "patches"
        work.mkdir()
        with (
            patch.object(candidate, "ROOT", self.repo),
            patch.object(candidate, "BASELINE_TREE", "0" * 40),
            patch.object(candidate, "PREVIOUS_TREE", self.base),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                candidate.patch_sources(work, self.head, "review/changes-since-rc26.patch")

    def test_wrong_blob_size_stops_the_batch_instead_of_hanging_on_unread_bytes(self):
        object_id = self.git("rev-parse", "HEAD:binary.dat").decode().strip()
        with patch.object(candidate, "ROOT", self.repo), candidate.GitBlobs() as blobs:
            with self.assertRaisesRegex(ValueError, "Git blob"):
                candidate.hash_sources({"zugumi/binary.dat": candidate.GitBlob(object_id, 1)}, blobs)


if __name__ == "__main__":
    unittest.main()
