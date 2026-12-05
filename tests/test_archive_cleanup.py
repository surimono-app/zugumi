"""Only verified temporary trees are freed before the remaining archive gates."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_archive


class ArchiveCleanupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.unpacked = self.work / "unpacked"
        (self.unpacked / "zugumi").mkdir(parents=True)
        (self.unpacked / "zugumi/keep.txt").write_text("current product")
        self.version = {
            "baselineCommit": "baseline",
            "candidateTree": "current-tree",
            "previousCandidateCommit": "previous-commit",
            "previousCandidateTree": "previous-tree",
            "previousCandidatePatch": "review/changes-since-rc4.patch",
            "previousArchiveSHA256": "previous-hash",
        }
        self.previous = self.work / "previous.zip"
        self.previous_work = self.work
        self.events = []
        self.fail_tree = False
        self.fail_increment = False
        self.trees = iter(["current-tree", "previous-tree", "current-tree"])

    def clone(self, command, *, check):
        self.assertTrue(check)
        (self.work / "git-rehearsal").mkdir()
        return subprocess.CompletedProcess(command, 0)

    def git(self, command, *, text):
        action = command[3]
        if action == "apply":
            incremental = command[-1].endswith("changes-since-rc4.patch")
            self.events.append(("check" if "--check" in command else "apply", incremental))
            if incremental:
                self.assertFalse((self.previous_work / "previous").exists())
                self.assertTrue((self.work / "git-rehearsal").is_dir())
                if self.fail_increment:
                    raise subprocess.CalledProcessError(1, command)
        return next(self.trees) if action == "write-tree" else ""

    def validate(self, path, dest):
        self.assertEqual(path, self.previous)
        self.previous_work = dest.parent
        (dest / "zugumi").mkdir(parents=True)
        return {
            "archiveSHA256": "previous-hash",
            "version": {
                "version": "0.1.0-rc.4",
                "baselineCommit": "baseline",
                "candidateCommit": "previous-commit",
                "candidateTree": "previous-tree",
            },
        }

    def tree(self, repo, project, tree):
        self.events.append(("tree", tree))
        self.assertTrue(project.is_dir())
        if tree == "previous-tree" and self.fail_tree:
            raise ValueError("previous tree differs")
        return 3 if tree == "previous-tree" else 4

    def verify(self, **options):
        with ExitStack() as stack:
            for name, replacement in (
                ("subprocess.run", self.clone),
                ("subprocess.check_output", self.git),
                ("validate", self.validate),
                ("check_expanded_tree", self.tree),
            ):
                stack.enter_context(patch("check_archive." + name, side_effect=replacement))
            return check_archive.check_git(
                self.work, self.work, self.unpacked, self.version, self.previous,
                **options,
            )

    def test_frees_previous_after_tree_check_and_before_independent_incremental_apply(self):
        result = self.verify()
        self.assertEqual(self.events, [
            ("check", False), ("apply", False), ("tree", "current-tree"),
            ("check", False), ("apply", False), ("tree", "previous-tree"),
            ("check", True), ("apply", True),
        ])
        self.assertEqual(result["patchTree"], "current-tree")
        self.assertEqual(result["fromPreviousCandidateTree"], "current-tree")
        self.assertEqual(result["previousTrackedFilesMatchGitTree"], 3)
        self.assertFalse((self.work / "previous").exists())
        self.assertFalse((self.work / "git-rehearsal").exists())
        self.assertEqual((self.unpacked / "zugumi/keep.txt").read_text(), "current product")
        cleanup = result["method"]["temporaryStorageCleanup"]
        self.assertEqual(cleanup["removedDirectories"], ["previous", "git-rehearsal"])

    def test_failed_previous_tree_does_not_skip_to_incremental_apply(self):
        self.fail_tree = True
        with self.assertRaisesRegex(ValueError, "previous tree differs"):
            self.verify()
        self.assertNotIn(("check", True), self.events)
        self.assertTrue((self.work / "previous").is_dir())
        self.assertTrue((self.work / "git-rehearsal").is_dir())

    def test_failed_incremental_apply_does_not_return_a_completed_receipt(self):
        self.fail_increment = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.verify()
        self.assertFalse((self.work / "previous").exists())
        self.assertTrue((self.work / "git-rehearsal").is_dir())

    def test_cleanup_failure_prevents_the_remaining_gates(self):
        with patch("check_archive.shutil.rmtree", side_effect=OSError("cannot release previous")):
            with self.assertRaisesRegex(OSError, "cannot release previous"):
                self.verify()
        self.assertNotIn(("check", True), self.events)

    def test_failed_verification_never_writes_a_success_report(self):
        report = self.work / "receipt.json"
        with (
            patch.object(check_archive, "validate", return_value={"version": {}}),
            patch.object(check_archive, "rebuild", side_effect=ValueError("rebuild failed")),
            patch.object(check_archive.subprocess, "run") as preview,
            redirect_stdout(io.StringIO()) as output,
        ):
            with self.assertRaisesRegex(ValueError, "rebuild failed"):
                check_archive.main([
                    str(self.work / "candidate.zip"), "--rebuild", "--open-preview",
                    "--report", str(report),
                ])
        self.assertFalse(report.exists())
        self.assertEqual(output.getvalue(), "")
        preview.assert_not_called()

    def test_cleanup_rejects_the_current_product_and_a_symlink(self):
        with self.assertRaisesRegex(ValueError, "Unexpected temporary Git input"):
            check_archive.cleanup_git_inputs(self.work, ("unpacked",))
        (self.work / "previous").symlink_to(self.unpacked, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            check_archive.cleanup_git_inputs(self.work, ("previous",))
        self.assertEqual((self.unpacked / "zugumi/keep.txt").read_text(), "current product")

    def test_previous_archive_can_use_a_separate_owned_temporary_directory(self):
        with tempfile.TemporaryDirectory() as outside:
            parent = Path(outside)
            keep = parent / "keep.txt"
            keep.write_text("unrelated parent contents")
            result = self.verify(previous_temp_root=parent)
            self.assertEqual(self.previous_work.parent, parent)
            self.assertNotEqual(self.previous_work, self.work)
            self.assertFalse(self.previous_work.exists())
            self.assertEqual(list(parent.iterdir()), [keep])
        self.assertEqual(result["patchTree"], "current-tree")
        self.assertEqual(result["fromPreviousCandidateTree"], "current-tree")
        self.assertEqual(result["previousTrackedFilesMatchGitTree"], 3)
        self.assertEqual(
            result["method"]["temporaryStorageCleanup"]["previousTemporaryRoot"],
            str(parent),
        )
        self.assertEqual((self.unpacked / "zugumi/keep.txt").read_text(), "current product")

    def test_separate_previous_directory_is_reclaimed_when_its_tree_fails(self):
        self.fail_tree = True
        with tempfile.TemporaryDirectory() as outside:
            parent = Path(outside)
            with self.assertRaisesRegex(ValueError, "previous tree differs"):
                self.verify(previous_temp_root=parent)
            self.assertEqual(list(parent.iterdir()), [])
        self.assertNotIn(("check", True), self.events)
        self.assertTrue((self.work / "git-rehearsal").is_dir())

    def test_previous_temporary_root_cannot_silently_disable_the_previous_archive_gate(self):
        with self.assertRaisesRegex(ValueError, "previous archive"):
            check_archive.check_git(
                self.work, self.work, self.unpacked, self.version,
                previous_temp_root=self.work,
            )
        self.assertFalse((self.work / "git-rehearsal").exists())
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as stopped:
            check_archive.main([
                str(self.work / "candidate.zip"), "--baseline-repo", str(self.work),
                "--previous-temp-root", str(self.work),
            ])
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("--previous-temp-root requires --previous-candidate", stderr.getvalue())

    def test_cli_passes_the_selected_previous_temporary_root_to_verification(self):
        with patch.object(check_archive, "verify", return_value={}) as verify, redirect_stdout(io.StringIO()):
            check_archive.main([
                str(self.work / "candidate.zip"), "--baseline-repo", str(self.work),
                "--previous-candidate", str(self.previous),
                "--previous-temp-root", str(self.work),
            ])
        self.assertEqual(verify.call_args.args[0].previous_temp_root, self.work)


if __name__ == "__main__":
    unittest.main()
