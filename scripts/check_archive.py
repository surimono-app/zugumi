"""Verify a candidate ZIP, optionally applying its Git patch and rebuilding offline."""

import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from package_candidate import (
    check_verified_hashes,
    validate_delivery_path,
    verification_path,
)


def file_sha256(path):
    hash_value = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            hash_value.update(chunk)
    return hash_value.hexdigest()


def validate(zip_path, dest):
    """Extract into a scratch directory and check the files the receiver will use."""
    with ZipFile(zip_path) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate ZIP entry.")
        for name in names:
            validate_delivery_path(name)
        # ZipFile checks each member's CRC while decompressing it.
        archive.extractall(dest)
    expanded = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    if expanded != set(names):
        raise ValueError("Expanded files differ from the ZIP inventory.")
    manifest = {}
    for line in (dest / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        checksum, name = line.split("  ", 1)
        if name in manifest:
            raise ValueError("Duplicate manifest key.")
        manifest[name] = checksum
    if set(manifest) != expanded - {"SHA256SUMS.txt"}:
        raise ValueError("Manifest does not cover the archive.")
    for name, checksum in manifest.items():
        if file_sha256(dest / name) != checksum:
            raise ValueError(f"Hash mismatch: {name}")
    version = json.loads((dest / "review/version.json").read_bytes())
    release = version["version"]
    if release != json.loads((dest / "zugumi/package.json").read_bytes())["version"]:
        raise ValueError("Review and package versions differ.")
    result = {
        "archiveSHA256": file_sha256(zip_path),
        "fileCount": len(names),
        "checkedSHA256": len(manifest),
        "version": version,
    }
    candidate = re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-rc\.([1-9][0-9]*)", release)
    if not candidate:
        raise ValueError("Invalid release candidate version.")
    number = int(candidate[1])
    if number >= 3:
        key = verification_path(release)
        proof = json.loads((dest / key).read_bytes())
        result["verifiedRelease"] = check_verified_hashes(manifest, release, proof)
        if manifest["OPEN.html"] != manifest["zugumi/distribution/open-kit.html"]:
            raise ValueError("OPEN.html differs from the verified project entry.")
        if number >= 5:
            prior_hash = version.get("previousArchiveSHA256", "")
            if (
                not isinstance(prior_hash, str)
                or not re.fullmatch("[0-9a-f]{64}", prior_hash)
                or prior_hash
                != proof.get("browserChecks", {}).get("previousArchiveSHA256")
            ):
                raise ValueError(
                    "The previous ZIP hash is missing or differs from the browser comparison evidence."
                )
        if number >= 8:
            previous_version = version.get("previousVersion")
            if previous_version is None:
                previous_number = number - 1
            else:
                match = re.fullmatch(r"0\.1\.0-rc\.(\d+)", previous_version)
                if not match or not 0 < int(match[1]) < number:
                    raise ValueError("Invalid previous release in the patch receipt.")
                previous_number = int(match[1])
            expected_patch = f"review/changes-since-rc{previous_number}.patch"
            if (
                version.get("previousCandidatePatch") != expected_patch
                or expected_patch not in manifest
                or not (dest / expected_patch).stat().st_size
            ):
                raise ValueError("Missing or incorrectly named previous candidate patch.")
            if version.get("previousCandidatePatchSHA256") != manifest[expected_patch]:
                raise ValueError("Previous candidate patch differs from the recorded SHA-256.")
    return result


def check_expanded_tree(repo, project, tree):
    tracked = set()
    git_tree = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "-rz", tree])
    for item in git_tree.split(b"\0"):
        if not item:
            continue
        header, name = item.split(b"\t", 1)
        mode, kind, object_id = header.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Unexpected Git entry for {name!r}")
        path = project / name.decode()
        digest_name = "sha1" if len(object_id) == 40 else "sha256"
        blob = hashlib.new(digest_name)
        blob.update(f"blob {path.stat().st_size}\0".encode())
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                blob.update(chunk)
        if blob.hexdigest().encode() != object_id:
            raise ValueError(f"Archive differs from committed file: {name.decode()}")
        tracked.add(path)
    shipped = {
        path
        for path in project.rglob("*")
        if path.is_file() and not path.is_relative_to(project / "dist")
    }
    if shipped != tracked:
        raise ValueError("Files in expanded project differ from the committed tree.")
    return len(tracked)


def cleanup_git_inputs(work, names):
    """Release only the owned temporary trees whose verification has finished."""
    removed = []
    for name in names:
        if name not in {"previous", "git-rehearsal"}:
            raise ValueError(f"Unexpected temporary Git input: {name}")
        target = work / name
        if target.is_symlink():
            raise ValueError(f"Temporary Git input is a symlink: {name}")
        if target.exists():
            if not target.is_dir():
                raise ValueError(f"Temporary Git input is not a directory: {name}")
            shutil.rmtree(target)
            removed.append(name)
    return removed


def check_git(
    baseline_repo, work, unpacked, version, previous_zip=None, previous_temp_root=None
):
    if previous_temp_root is None:
        return _check_git(baseline_repo, work, unpacked, version, previous_zip, work)
    if previous_zip is None:
        raise ValueError("A previous archive is required for a separate temporary root.")
    previous_temp_root = previous_temp_root.resolve()
    # The caller selects the filesystem; only this newly owned directory is
    # managed. Never link or partially extract the predecessor to save space.
    with tempfile.TemporaryDirectory(
        prefix="zugumi-previous-", dir=previous_temp_root
    ) as temporary:
        result = _check_git(
            baseline_repo, work, unpacked, version, previous_zip, Path(temporary)
        )
    result["method"]["temporaryStorageCleanup"]["previousTemporaryRoot"] = str(
        previous_temp_root
    )
    return result


def _check_git(baseline_repo, work, unpacked, version, previous_zip, previous_work):
    repo = work / "git-rehearsal"
    subprocess.run(
        [
            "git",
            "clone",
            "-q",
            "--no-checkout",
            str(baseline_repo.resolve()),
            str(repo),
        ],
        check=True,
    )

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()

    def apply(base, patch, expected_tree):
        git("read-tree", base)
        git("apply", "--cached", "--check", "--whitespace=nowarn", str(patch))
        git("apply", "--cached", "--whitespace=nowarn", str(patch))
        tree = git("write-tree")
        if tree != expected_tree:
            raise ValueError(
                f"Patched tree {tree} differs from expected {expected_tree}."
            )
        return tree

    result = {
        "patchTree": apply(
            version.get("baselineTree", version["baselineCommit"]),
            unpacked / "review/changes.patch",
            version["candidateTree"],
        )
    }
    result["trackedFilesMatchGitTree"] = check_expanded_tree(
        repo, unpacked / "zugumi", result["patchTree"]
    )
    removed = []
    checkpoints = []
    if previous_zip:
        previous = previous_work / "previous"
        prior_receipt = validate(previous_zip, previous)
        prior = prior_receipt["version"]
        prior_hash = prior_receipt["archiveSHA256"]
        if version.get("previousArchiveSHA256", prior_hash) != prior_hash:
            raise ValueError(
                "The supplied previous ZIP differs from the recorded SHA-256."
            )
        result["previousArchiveSHA256"] = prior_hash
        if (
            prior["candidateCommit"] != version.get("previousCandidateCommit")
            or prior["candidateTree"] != version.get("previousCandidateTree")
        ):
            raise ValueError(
                "The supplied previous ZIP is not the predecessor recorded by this candidate."
            )
        if version.get("baselineTree") == prior["candidateTree"]:
            predecessor = prior["candidateTree"]
        else:
            if prior["baselineCommit"] != version["baselineCommit"]:
                raise ValueError("The previous ZIP has a different historical baseline.")
            predecessor = apply(
                prior["baselineCommit"],
                previous / "review/changes.patch",
                prior["candidateTree"],
            )
        previous_patch = version["previousCandidatePatch"]
        prior_number = prior["version"].rsplit("-rc.", 1)[-1]
        if (
            not prior_number.isdecimal()
            or previous_patch != f"review/changes-since-rc{prior_number}.patch"
        ):
            raise ValueError("Invalid previous candidate patch path.")
        result["previousTrackedFilesMatchGitTree"] = check_expanded_tree(
            repo, previous / "zugumi", predecessor
        )
        # The predecessor's archive hash, identity, patch and expanded tree are
        # now verified. Its bytes are no longer inputs to the incremental apply.
        released_previous = cleanup_git_inputs(previous_work, ("previous",))
        removed.extend(released_previous)
        checkpoints.append({
            "after": "check_expanded_tree(previous/zugumi)",
            "before": "incremental patch apply",
            "removedDirectories": released_previous,
            "checkedFiles": result["previousTrackedFilesMatchGitTree"],
            "checkedTree": predecessor,
        })
        result["fromPreviousCandidateTree"] = apply(
            predecessor,
            unpacked / previous_patch,
            version["candidateTree"],
        )
    # Rebuild and browser entry checks use only the current extracted product.
    released_repo = cleanup_git_inputs(work, ("git-rehearsal",))
    removed.extend(released_repo)
    checkpoints.append({
        "after": "all Git patch and expanded tree checks",
        "before": "offline rebuild or entry inspection",
        "removedDirectories": released_repo,
    })
    result["method"] = {
        "temporaryStorageCleanup": {
            "removedDirectories": removed,
            "checkpoints": checkpoints,
        }
    }
    return result


def rebuild(project, work):
    before = work / "received-dist"
    shutil.move(project / "dist", before)

    def hashes(folder):
        return {
            str(p.relative_to(folder)): file_sha256(p)
            for p in folder.rglob("*")
            if p.is_file()
        }

    expected = hashes(before)
    catalog_path = project / "comparison/catalog.js"
    catalog = file_sha256(catalog_path)
    for cmd in (
        ["bun", "install", "--offline", "--frozen-lockfile"],
        ["bun", "run", "check"],
        ["bun", "run", "build"],
    ):
        if cmd[-1] == "build":
            catalog_path.unlink()
        p = subprocess.run(
            cmd,
            cwd=project,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if p.returncode:
            raise RuntimeError(f"{cmd}: {p.stdout[-3500:]}")
    actual = hashes(project / "dist")
    if (
        actual != expected
        or not catalog_path.is_file()
        or file_sha256(catalog_path) != catalog
    ):
        raise ValueError(
            "Rebuilt distribution differs from the supplied JS, declarations or catalog."
        )
    return {
        "distFilesByteIdentical": len(actual),
        "offlineBunInstall": True,
        "unitLintTypecheck": True,
        "catalogIdentical": True,
    }


def verify(args):
    with tempfile.TemporaryDirectory(prefix="zugumi-rehearsal-") as tmp:
        work = Path(tmp)
        unpacked = work / "unpacked"
        result = validate(args.zip, unpacked)
        if args.baseline_repo:
            result.update(
                check_git(
                    args.baseline_repo,
                    work,
                    unpacked,
                    result["version"],
                    args.previous_candidate,
                    previous_temp_root=getattr(args, "previous_temp_root", None),
                )
            )
        if args.rebuild:
            result["rebuild"] = rebuild(unpacked / "zugumi", work)
        if args.open_preview:
            # Use the inspected local test driver. The document, JS and PDF files all come from the received archive.
            report = work / "entry.json"
            runner = Path(__file__).resolve().parents[1] / "tests/inspect_kit_entry.py"
            subprocess.run(
                [sys.executable, str(runner), str(unpacked), "--report", str(report)],
                check=True,
            )
            result["openedKit"] = json.loads(report.read_text())
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("zip", type=Path)
    parser.add_argument("--baseline-repo", type=Path)
    parser.add_argument(
        "--previous-candidate",
        type=Path,
        help="Verify the incremental patch against the previously delivered ZIP.",
    )
    parser.add_argument(
        "--previous-temp-root",
        type=Path,
        help="Create the complete previous ZIP extraction under this directory, allowing a separate filesystem.",
    )
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument(
        "--open-preview",
        action="store_true",
        help="On Linux, exercise the extracted OPEN.html and local PDFs in Chromium and WebKit.",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    if args.previous_candidate and not args.baseline_repo:
        parser.error("--previous-candidate requires --baseline-repo")
    if args.previous_temp_root and not args.previous_candidate:
        parser.error("--previous-temp-root requires --previous-candidate")
    result = verify(args)
    record = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.write_text(record)
    print(record)


if __name__ == "__main__":
    main()
