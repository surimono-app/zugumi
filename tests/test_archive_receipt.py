"""Check the delivered ZIP independently of its outer manifest and incremental patch."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_archive import check_git, rebuild, validate
from package_candidate import validate_delivery_path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_zip(path, contents):
    manifest = "".join(
        f"{sha(data)}  {name}\n" for name, data in sorted(contents.items())
    )
    with ZipFile(path, "w") as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
        archive.writestr("SHA256SUMS.txt", manifest)


def shipment(release, previous_hash=None):
    version = f"0.1.0-rc.{release}"
    data = version.encode()
    checksum = sha(data)
    proof = f"zugumi/evidence/rc{release}/"
    documented = {"previousArchiveSHA256": previous_hash} if previous_hash else {}
    return {
        "zugumi/package.json": json.dumps({"version": version}).encode(),
        "zugumi/dist/renderer.js": data,
        "zugumi/comparison/app.js": data,
        "zugumi/distribution/open-kit.html": b"open the comparison",
        "OPEN.html": b"open the comparison",
        "review/version.json": json.dumps({"version": version, **documented}).encode(),
        proof + "proof.txt": data,
        proof + "verification.json": json.dumps(
            {
                "release": version,
                "browserChecks": documented,
                "bundleSHA256": {"dist/renderer.js": checksum},
                "distributionSHA256": {"dist/renderer.js": checksum},
                "comparisonSHA256": {"comparison/app.js": checksum},
                "evidenceSHA256": {"proof.txt": checksum},
            }
        ).encode(),
    }


class ArchiveReceiptTest(unittest.TestCase):
    def test_only_authored_manuscripts_and_their_manifest_are_delivered_in_coverage(self):
        for name in ("desk.mmd", "manifest.json"):
            validate_delivery_path("zugumi/fixtures/coverage/" + name)
        for name in ("lcov.info", "summary.json", "build/desk.mmd"):
            with self.assertRaisesRegex(ValueError, "Unexpected file"):
                validate_delivery_path("zugumi/fixtures/coverage/" + name)

    def test_self_consistent_manifest_cannot_hide_unverified_files(self):
        for name, error in (
            ("zugumi/dist/renderer.js", "verified bytes"),
            ("zugumi/evidence/rc5/proof.txt", "evidence inventory or contents"),
            ("zugumi/comparison/app.js", "verified bytes"),
            ("zugumi/dist/unverified.d.ts", "Distribution file inventory"),
            ("OPEN.html", "OPEN.html differs"),
            ("zugumi/package.json", "versions differ"),
            ("zugumi/coverage/summary.json", "Unexpected file in delivery"),
            ("zugumi/scripts/scratch.pyc", "Unexpected file in delivery"),
        ):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                content = shipment(5, previous_hash="0" * 64)
                content[name] = (
                    b'{"version":"0.1.0-rc.4"}'
                    if name.endswith("package.json")
                    else b"other"
                )
                archive = folder / "candidate.zip"
                write_zip(archive, content)
                with self.assertRaisesRegex(ValueError, error):
                    validate(archive, folder / "expanded")

    def test_rc8_requires_the_recorded_delta_even_without_the_baseline(self):
        filename = "review/changes-since-rc7.patch"
        original = b"the committed delta"
        for change in ("valid", "missing", "empty", "renamed", "replaced"):
            with self.subTest(change=change), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                content = shipment(8, previous_hash="0" * 64)
                version = json.loads(content["review/version.json"])
                version.update(previousCandidatePatch=filename, previousCandidatePatchSHA256=sha(original))
                content[filename] = original
                if change == "missing":
                    del content[filename]
                elif change == "empty":
                    content[filename] = b""
                elif change == "renamed":
                    wrong = "review/changes-since-rc6.patch"
                    version["previousCandidatePatch"] = wrong
                    content[wrong] = content.pop(filename)
                elif change == "replaced":
                    content[filename] = b"different delta with refreshed outer manifest"
                content["review/version.json"] = json.dumps(version).encode()
                archive = folder / "candidate.zip"
                write_zip(archive, content)
                if change == "valid":
                    self.assertEqual(validate(archive, folder / "expanded")["version"], version)
                else:
                    with self.assertRaisesRegex(ValueError, "(?i)previous candidate patch"):
                        validate(archive, folder / "expanded")

    def test_extra_file_in_expanded_tree_is_reported(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            archive = folder / "candidate.zip"
            write_zip(archive, shipment(5, previous_hash="0" * 64))
            expanded = folder / "expanded"
            expanded.mkdir()
            (expanded / "old-note.txt").write_text("left over")
            with self.assertRaisesRegex(ValueError, "Expanded files differ"):
                validate(archive, expanded)

    def test_rc5_records_the_predecessor_used_for_browser_comparison(self):
        for supplied in (None, "1" * 64):
            with (
                self.subTest(previousArchiveSHA256=supplied),
                TemporaryDirectory() as tmp,
            ):
                folder = Path(tmp)
                content = shipment(5, previous_hash="0" * 64)
                version = {"version": "0.1.0-rc.5"}
                if supplied:
                    version["previousArchiveSHA256"] = supplied
                content["review/version.json"] = json.dumps(version).encode()
                archive = folder / "candidate.zip"
                write_zip(archive, content)
                with self.assertRaisesRegex(ValueError, "previous ZIP hash"):
                    validate(archive, folder / "expanded")

    def test_both_patches_reconstruct_identical_expanded_tree(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args])

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@localhost")
            git("commit", "--allow-empty", "-qm", "baseline")
            baseline = git("rev-parse", "HEAD").decode().strip()

            def create_commit(number, previous_hash=None):
                files = shipment(number, previous_hash)
                for name, data in files.items():
                    if name.startswith("zugumi/") and not name.startswith(
                        "zugumi/dist/"
                    ):
                        path = repo / name.removeprefix("zugumi/")
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                git("add", ".")
                git("commit", "-qm", f"candidate {number}")
                meta = {
                    "version": f"0.1.0-rc.{number}",
                    "baselineCommit": baseline,
                    "candidateCommit": git("rev-parse", "HEAD").decode().strip(),
                    "candidateTree": git("rev-parse", "HEAD^{tree}").decode().strip(),
                }
                for name in git("ls-files", "-z").decode().split("\0"):
                    if name:
                        files["zugumi/" + name] = (repo / name).read_bytes()
                files["review/changes.patch"] = git(
                    "diff", "--binary", baseline, "HEAD"
                )
                files["review/version.json"] = json.dumps(meta).encode()
                return files, meta

            old, prior_meta = create_commit(4)
            archive = root / "rc4.zip"
            write_zip(archive, old)
            current, version = create_commit(5, sha(archive.read_bytes()))
            label = "review/changes-since-rc4.patch"
            version.update(
                previousCandidateCommit=prior_meta["candidateCommit"],
                previousCandidateTree=prior_meta["candidateTree"],
                previousCandidatePatch=label,
                previousArchiveSHA256=sha(archive.read_bytes()),
            )
            current["review/version.json"] = json.dumps(version).encode()
            current[label] = git(
                "diff", "--binary", prior_meta["candidateTree"], "HEAD"
            )
            packed = root / "rc5.zip"
            write_zip(packed, current)
            unpacked = root / "received"
            receipt = validate(packed, unpacked)
            self.assertEqual(receipt["verifiedRelease"]["evidenceFiles"], 1)
            work = root / "check"
            work.mkdir()
            result = check_git(repo, work, unpacked, version, archive)
            self.assertEqual(result["patchTree"], result["fromPreviousCandidateTree"])
            self.assertEqual(result["previousArchiveSHA256"], sha(archive.read_bytes()))
            self.assertEqual(
                result["fromPreviousCandidateTree"], version["candidateTree"]
            )
            # A source-restored release records the predecessor tree directly.
            # Its historical commit can be absent from the local repository.
            tree_version = {
                **version,
                "baselineCommit": "f" * 40,
                "baselineTree": prior_meta["candidateTree"],
            }
            (unpacked / "review/changes.patch").write_bytes(current[label])
            tree_work = root / "tree-check"
            tree_work.mkdir()
            tree_result = check_git(repo, tree_work, unpacked, tree_version, archive)
            self.assertEqual(tree_result["patchTree"], version["candidateTree"])
            self.assertEqual(tree_result["fromPreviousCandidateTree"], version["candidateTree"])
            # A separate predecessor extraction keeps both real Git applies
            # and source checks while reclaiming only its owned scratch tree.
            separate_work = root / "separate-check"
            separate_work.mkdir()
            previous_parent = root / "previous-storage"
            previous_parent.mkdir()
            separate_result = check_git(
                repo, separate_work, unpacked, tree_version, archive,
                previous_temp_root=previous_parent,
            )
            for key in (
                "patchTree", "fromPreviousCandidateTree", "trackedFilesMatchGitTree",
                "previousTrackedFilesMatchGitTree", "previousArchiveSHA256",
            ):
                self.assertEqual(separate_result[key], tree_result[key])
            self.assertEqual(list(previous_parent.iterdir()), [])
            (unpacked / "review/changes.patch").write_bytes(current["review/changes.patch"])
            # A different ZIP with the same declared Git identity is not the published predecessor.
            other = root / "other.zip"
            write_zip(other, {**old, "START-HERE.md": b"different cover note"})
            other_work = root / "other-check"
            other_work.mkdir()
            with self.assertRaisesRegex(ValueError, "previous ZIP"):
                check_git(repo, other_work, unpacked, version, other)
            # A valid addition applies cleanly to RC4 but yields the wrong tree.
            (repo / "independent.txt").write_text("unrelated")
            git("add", "independent.txt")
            wrong = git("diff", "--cached", "--binary", "HEAD", "--", "independent.txt")
            (unpacked / label).write_bytes(wrong)
            wrong_work = root / "wrong-increment"
            wrong_work.mkdir()
            with self.assertRaisesRegex(ValueError, "Patched tree"):
                check_git(repo, wrong_work, unpacked, version, archive)

    def test_stale_catalog_cannot_substitute_for_a_missing_rebuild(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "project"
            (app / "comparison").mkdir(parents=True)
            (app / "dist").mkdir()
            (app / "dist/renderer.js").write_bytes(b"renderer")
            (app / "comparison/catalog.js").write_bytes(b"catalog")

            def command(args, **kwargs):
                if args[-1] == "build":
                    (app / "dist").mkdir()
                    (app / "dist/renderer.js").write_bytes(b"renderer")
                return subprocess.CompletedProcess(args, 0, stdout="")

            with patch("check_archive.subprocess.run", side_effect=command):
                with self.assertRaisesRegex(ValueError, "catalog"):
                    rebuild(app, root)
