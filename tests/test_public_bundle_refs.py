"""Public history must retain captured refs without linked-worktree pseudo-refs."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_oss_handoff as handoff


class PublicBundleRefsTests(unittest.TestCase):
    def test_detached_linked_worktree_preserves_real_refs_and_its_own_head(self):
        with tempfile.TemporaryDirectory(prefix="zugumi-bundle-refs-") as temporary:
            root = Path(temporary)
            main, linked, staging = (root / name for name in ("main", "linked", "staging"))
            staging.mkdir()

            def git(repository, *args):
                return subprocess.check_output([
                    "git", "-C", str(repository), "-c", "user.name=Bundle Fixture",
                    "-c", "user.email=bundle@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args,
                ], stderr=subprocess.PIPE).decode().strip()

            subprocess.run(["git", "init", "--quiet", "-b", "main", str(main)], check=True)
            (main / "fixture.txt").write_text("Historical public fixture\n")
            git(main, "add", "fixture.txt")
            git(main, "commit", "--quiet", "-m", "Historical public fixture")
            original = git(main, "rev-parse", "HEAD")
            git(main, "branch", "historical", original)
            git(main, "tag", "-a", "baseline", "-m", "Public baseline", original)
            (main / "fixture.txt").write_text("Current public fixture\n")
            git(main, "commit", "--quiet", "-am", "Current public fixture")
            git(main, "worktree", "add", "--detach", str(linked), original)
            state = handoff.snapshot(linked)
            self.assertEqual(state["head"], original)
            self.assertNotEqual(state["head"], state["refs"]["refs/heads/main"])
            bundle = root / "public.git.bundle"
            handoff.create_bundle(linked, bundle, state, staging)
            advertised = {name: oid for oid, name in (
                line.split(" ", 1) for line in git(linked, "bundle", "list-heads", str(bundle)).splitlines()
            )}
            self.assertEqual(advertised, {**state["refs"], "HEAD": original})
            self.assertNotIn("main-worktree/HEAD", advertised)
            restored = root / "restored.git"
            git(root, "clone", "--mirror", str(bundle), str(restored))
            self.assertEqual(git(restored, "rev-parse", "HEAD"), original)
            restored_refs = {name: oid for oid, name in (
                line.split(" ", 1) for line in git(restored, "for-each-ref", "--format=%(objectname) %(refname)").splitlines()
            )}
            self.assertEqual(restored_refs, state["refs"])
            git(restored, "fsck", "--full", "--strict")


if __name__ == "__main__":
    unittest.main()
