"""The expanded sources, the cumulative patch and the recorded tree must agree."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_archive import check_git
from package_candidate import check_verified_files
import hashlib
import json


class CandidateTreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo, self.work, self.unpacked = root / "repo", root / "work", root / "kit"
        self.repo.mkdir()
        self.work.mkdir()
        (self.unpacked / "review").mkdir(parents=True)
        (self.unpacked / "zugumi").mkdir()
        self.git("init", "-q")
        for message in ("previous", "current"):
            (self.repo / "note.txt").write_text(message)
            self.git("add", "note.txt")
            self.git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@localhost",
                "commit",
                "-qm",
                message,
            )
        baseline = self.git("rev-parse", "HEAD~1").strip()
        self.version = {
            "baselineCommit": baseline,
            "candidateTree": self.git("rev-parse", "HEAD^{tree}").strip(),
        }
        (self.unpacked / "review/changes.patch").write_text(
            self.git("diff", baseline, "HEAD")
        )
        self.note = self.unpacked / "zugumi/note.txt"
        self.note.write_text("current")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True)

    def verify(self):
        return check_git(self.repo, self.work, self.unpacked, self.version)

    def test_matches_committed_bytes(self):
        self.assertEqual(self.verify()["trackedFilesMatchGitTree"], 1)

    def test_committed_file_check_does_not_read_the_entire_file(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")):
            self.assertEqual(self.verify()["trackedFilesMatchGitTree"], 1)

    def test_reconstructed_baseline_uses_the_verified_tree(self):
        self.version["baselineTree"] = self.git("rev-parse", "HEAD~1^{tree}").strip()
        self.version["baselineCommit"] = "f" * 40
        self.assertEqual(self.verify()["trackedFilesMatchGitTree"], 1)

    def test_rejects_stale_file_even_when_patch_applies(self):
        self.note.write_text("previous")
        with self.assertRaisesRegex(ValueError, "Archive differs from committed file"):
            self.verify()

    def test_rejects_extra_development_file(self):
        (self.note.parent / "local.txt").write_text("untracked")
        with self.assertRaisesRegex(ValueError, "expanded project differ"):
            self.verify()


class VerifiedCandidateTest(unittest.TestCase):
    def setUp(self):
        checksum = hashlib.sha256(b"verified").hexdigest()
        evidence = {
            "release": "0.1.0-rc.3",
            "distributionSHA256": {"dist/renderer.js": checksum},
            "bundleSHA256": {"dist/renderer.js": checksum},
            "comparisonSHA256": {"comparison/chooser.js": checksum},
        }
        self.files = {
            "zugumi/dist/renderer.js": b"verified",
            "zugumi/comparison/chooser.js": b"verified",
            "zugumi/evidence/rc3/verification.json": json.dumps(evidence).encode(),
        }
        self.version = evidence["release"]

    def test_accepts_the_verified_distribution(self):
        check_verified_files(self.files, self.version)

    def test_rejects_changed_renderer_and_comparison_files(self):
        for path in ("zugumi/dist/renderer.js", "zugumi/comparison/chooser.js"):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ValueError, "verified bytes"),
            ):
                check_verified_files({**self.files, path: b"other build"}, self.version)

    def test_rejects_unverified_outputs_and_another_release(self):
        with self.assertRaisesRegex(ValueError, "inventory"):
            check_verified_files(
                {**self.files, "zugumi/dist/other.js": b"extra"}, self.version
            )
        with self.assertRaisesRegex(ValueError, "different release"):
            check_verified_files(self.files, "0.1.0-rc.2")

    def test_rc4_proofs_match_the_frozen_evidence_inventory(self):
        version = "0.1.0-rc.4"
        evidence = json.loads(self.files["zugumi/evidence/rc3/verification.json"])
        proof = "zugumi/evidence/rc4/specimens/proof.pdf"
        evidence.update(
            release=version,
            evidenceSHA256={"specimens/proof.pdf": hashlib.sha256(b"proof").hexdigest()},
        )
        files = {
            **self.files,
            proof: b"proof",
            "zugumi/evidence/rc4/verification.json": json.dumps(evidence).encode(),
        }
        check_verified_files(files, version)
        for altered in (
            {k: v for k, v in files.items() if k != proof},
            {**files, proof: b"regenerated"},
            {**files, "zugumi/evidence/rc4/extra.png": b"unreviewed"},
        ):
            with self.assertRaisesRegex(ValueError, "evidence inventory or contents"):
                check_verified_files(altered, version)
