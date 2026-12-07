"""Export an immutable, auditable public source tree without network access.

The recovered development repository contains large historical rendering books.
The public source checkout keeps the implementation and reproducible inputs,
with an explicit exception list for small acceptance records and font fixtures.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
MAX_CURRENT_RECEIPT_BYTES = 200_000
CURRENT_RECEIPTS = frozenset({
    "verification.json", "report.json", "source-checks.json",
    "catalogue-comparison-chromium.json", "catalogue-comparison-webkit.json",
    "acceptance.json",
})
RETAINED_EVIDENCE = frozenset({
    "evidence/bundle-contents.json",
    "evidence/elk-gwt-build.json",
    "evidence/elk-wrapper-rebuild.json",
    "evidence/rc8/fonts/surimono-font-demo.woff2",
    "evidence/rc8/fonts/surimono-font-demo-OFL.txt",
    "evidence/rc10/systems/editor-font.js",
    "evidence/rc10/systems/fonts-OFL.txt",
    "evidence/rc28/development-chromium.json",
    "evidence/rc28/development-webkit.json",
    "evidence/rc29/acceptance-retry-1/development-chromium.json",
    "evidence/rc29/acceptance-retry-1/development-webkit.json",
    "evidence/rc30/acceptance-1/development-chromium.json",
    "evidence/rc30/acceptance-1/development-webkit.json",
    "evidence/rc31/acceptance-1/development-chromium.json",
    "evidence/rc31/acceptance-1/development-webkit.json",
    "evidence/rc32/acceptance-2/development-chromium.json",
    "evidence/rc32/acceptance-2/development-webkit.json",
    "evidence/rc33/acceptance-2/development-chromium.json",
    "evidence/rc33/acceptance-2/development-webkit.json",
    "evidence/rc34/acceptance-5/development-chromium.json",
    "evidence/rc34/acceptance-5/development-webkit.json",
    "evidence/rc28/license-mit/verification.json",
    "evidence/rc28/license-mit/payload-comparison.json",
    "evidence/rc28/license-mit/package-check.json",
})
FONT_NOTICES = {
    "evidence/rc8/fonts/surimono-font-demo.woff2": "evidence/rc8/fonts/surimono-font-demo-OFL.txt",
    "evidence/rc10/systems/editor-font.js": "evidence/rc10/systems/fonts-OFL.txt",
}
CHUNK = 1024 * 1024


def git(repository, *args):
    result = subprocess.run(
        ["git", "-C", str(repository), *args], capture_output=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1"},
    )
    if result.returncode:
        raise ValueError(f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def safe_path(name):
    path = PurePosixPath(name)
    if (
        not name or name in (".", "..") or path.is_absolute() or str(path) != name
        or any(part in (".", "..") or part.casefold() == ".git" for part in path.parts)
        or "\\" in name or ":" in name
        or any(ord(char) < 32 or ord(char) == 127 for char in name)
    ):
        raise ValueError(f"Unsafe source path: {name!r}")
    return path


@dataclass(frozen=True)
class Entry:
    path: str
    mode: str
    oid: str
    size: int


def entries_at(repository, commit):
    entries = []
    for raw in git(repository, "ls-tree", "-r", "-l", "-z", commit).split(b"\0"):
        if not raw:
            continue
        header, name = raw.split(b"\t", 1)
        mode, kind, oid, size = header.decode("ascii").split()
        name = name.decode("utf-8")
        safe_path(name)
        # Submodules and symlinks cannot be faithfully copied as regular files.
        entries.append((Entry(name, mode, oid, int(size) if size != "-" else 0), kind))
    return entries


def committed_catalogues(repository, commit, *, directory, version, core_sha256, sha256_by_engine):
    """Read two pinned predecessor catalogues without changing source selection.

    Comparison data can be required even when the source-export policy excludes
    its historical directory. Read only the specified immutable Git objects;
    uncommitted local files cannot supply or replace these inputs.
    """
    candidate = re.fullmatch(r"0\.1\.0-rc\.([0-9]+)", version) if isinstance(version, str) else None
    if not candidate or not isinstance(directory, str):
        raise ValueError("A predecessor catalogue requires an explicit release and directory.")
    safe_path(directory)
    prefix = "evidence/rc" + candidate[1]
    if directory != prefix and not directory.startswith(prefix + "/"):
        raise ValueError("The catalogue directory must belong to the pinned predecessor release.")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Catalogue inputs require an immutable Git commit.")
    if (not isinstance(core_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", core_sha256)
            or not isinstance(sha256_by_engine, dict) or set(sha256_by_engine) != {"chromium", "webkit"}
            or not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                       for value in sha256_by_engine.values())):
        raise ValueError("Both predecessor catalogue and core SHA-256 pins are required.")
    resolved = git(repository, "rev-parse", "--verify", "--end-of-options", commit + "^{commit}").decode().strip()
    if resolved != commit:
        raise ValueError("Catalogue inputs must identify the exact selected Git commit.")
    tracked = {entry.path: (entry, kind) for entry, kind in entries_at(repository, commit)}
    records = {}
    for engine, expected in sorted(sha256_by_engine.items()):
        name = directory + "/development-" + engine + ".json"
        if name not in tracked:
            raise ValueError("The pinned catalogue is absent from the committed Git tree: " + name)
        entry, kind = tracked[name]
        if kind != "blob" or entry.mode not in ("100644", "100755"):
            raise ValueError("The pinned catalogue must be a regular committed file: " + name)
        data = git(repository, "cat-file", "blob", entry.oid)
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if len(data) != entry.size or blob != entry.oid or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("The committed catalogue differs from its pinned bytes: " + name)
        record = json.loads(data)
        if (not isinstance(record, dict) or record.get("version") != version
                or record.get("coreSHA256") != core_sha256 or record.get("strictEnvironment") is not True
                or not isinstance(record.get("browser"), dict) or record["browser"].get("engine") != engine):
            raise ValueError("The committed catalogue has a different predecessor identity: " + name)
        records[name] = dict(version=version, browser=engine, sourceCommit=commit,
                             mode=entry.mode, gitBlob=entry.oid, bytes=entry.size, sha256=expected)
    return records


def select_entries(entries, version):
    release = re.search(r"-rc\.(\d+)$", version)
    prefix = f"evidence/rc{release[1]}/" if release else None
    selected, omitted, oversized, normalized = [], Counter(), [], {}
    for entry, kind in entries:
        path = entry.path
        safe_path(path)
        reason = None
        if path.startswith(".docs/"):
            reason = "historicalDocumentation"
        elif path.startswith("evidence/") and path not in RETAINED_EVIDENCE:
            current = prefix and path.startswith(prefix) and path[len(prefix):] in CURRENT_RECEIPTS
            if current and entry.size > MAX_CURRENT_RECEIPT_BYTES:
                reason = "oversizedCurrentReceipt"
                oversized.append({"path": path, "bytes": entry.size})
            elif not current:
                reason = "historicalOrUnlistedEvidence"
        if reason:
            omitted[reason + "Files"] += 1
            omitted[reason + "Bytes"] += entry.size
            continue
        if kind != "blob" or entry.mode not in ("100644", "100755"):
            raise ValueError(f"Unsupported source object (symlink or submodule): {path}")
        parts = PurePosixPath(path).parts
        for count in range(1, len(parts) + 1):
            prefix_path = "/".join(parts[:count])
            key = unicodedata.normalize("NFC", prefix_path).casefold()
            if key in normalized and normalized[key] != prefix_path:
                raise ValueError(f"Source paths collide on common filesystems: {normalized[key]} and {prefix_path}")
            normalized[key] = prefix_path
        selected.append(entry)
    names = {entry.path for entry in selected}
    for required in ("LICENSE", "THIRD-PARTY-NOTICES.md", "package.json"):
        if required not in names:
            raise ValueError(f"Required distribution notice or metadata is missing: {required}")
    if not any(name.startswith("licenses/") for name in names):
        raise ValueError("The tracked third-party licenses and corresponding sources are missing.")
    for font, notice in FONT_NOTICES.items():
        if font in names and notice not in names:
            raise ValueError(f"Font fixture requires its copyright and license notice: {notice}")
    return sorted(selected, key=lambda entry: entry.path), {
        **dict(sorted(omitted.items())), "oversizedCurrentReceipts": oversized,
    }, prefix


def tree_oid(files):
    root = {}
    for name, entry in files.items():
        parts = safe_path(name).parts
        node = root
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = (entry["mode"], entry["gitBlob"])

    def digest(node):
        records = []
        for name, value in node.items():
            if isinstance(value, dict):
                mode, oid, order = "40000", digest(value), (name + "/").encode()
            else:
                mode, oid = value
                order = name.encode()
            records.append((order, mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)))
        body = b"".join(record for _, record in sorted(records))
        return hashlib.sha1(b"tree " + str(len(body)).encode() + b"\0" + body).hexdigest()

    return digest(root)


def copy_blobs(repository, entries, destination):
    records = {}
    process = subprocess.Popen(
        ["git", "-C", str(repository), "cat-file", "--batch"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1"},
    )
    try:
        for entry in entries:
            process.stdin.write((entry.oid + "\n").encode("ascii"))
            process.stdin.flush()
            header = process.stdout.readline().decode("ascii").strip().split()
            if header != [entry.oid, "blob", str(entry.size)]:
                raise ValueError(f"Unexpected immutable Git blob: {entry.path}")
            target = destination / entry.path
            target.parent.mkdir(parents=True, exist_ok=True)
            blob = hashlib.sha1(b"blob " + str(entry.size).encode() + b"\0")
            sha256, remaining = hashlib.sha256(), entry.size
            with target.open("xb") as output:
                while remaining:
                    data = process.stdout.read(min(CHUNK, remaining))
                    if not data:
                        raise ValueError(f"Truncated Git blob: {entry.path}")
                    remaining -= len(data)
                    blob.update(data)
                    sha256.update(data)
                    output.write(data)
            if process.stdout.read(1) != b"\n" or blob.hexdigest() != entry.oid:
                raise ValueError(f"Git blob checksum mismatch: {entry.path}")
            target.chmod(0o755 if entry.mode == "100755" else 0o644)
            records[entry.path] = {
                "mode": entry.mode, "bytes": entry.size, "gitBlob": entry.oid,
                "sha256": sha256.hexdigest(),
            }
        process.stdin.close()
        error = process.stderr.read()
        if process.wait():
            raise ValueError("Git object read failed: " + error.decode(errors="replace"))
    finally:
        if process.poll() is None:
            process.kill()
        for pipe in (process.stdin, process.stdout, process.stderr):
            if not pipe.closed:
                pipe.close()
        process.wait()
    return records


def validate_corresponding_sources(source, records):
    """Keep pinned ELK/EMF/Xtext sources, including their exact archive hashes."""
    def read(name):
        if name not in records:
            raise ValueError(f"Required corresponding-source inventory is missing: {name}")
        return json.loads((source / name).read_text(encoding="utf-8"))

    def check(path, expected):
        name = "licenses/" + str(safe_path(path))
        if name not in records or records[name]["sha256"] != expected:
            raise ValueError(f"Corresponding source is missing or differs from its pinned hash: {name}")

    for row in read("licenses/elk-sources.json"):
        check(row["wrapperArchive"], row["archiveSha256"])
        check(row["selectedCoreArchive"], row["selectedCoreArchiveSha256"])
    for row in read("licenses/elk-java/inventory.json"):
        if row.get("included"):
            check(row["included"], row["sha256"])


def verify_export(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or manifest.get("gitObjectFormat") != "sha1":
        raise ValueError("Unsupported public source manifest.")
    source, records = directory / "source", manifest["files"]
    selected, _, _ = select_entries([
        (Entry(name, row["mode"], row["gitBlob"], row["bytes"]), "blob")
        for name, row in records.items()
    ], manifest["version"])
    if {entry.path for entry in selected} != set(records):
        raise ValueError("Export includes files outside the public source selection policy.")
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Export source must be a regular directory.")
    found = set()
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Export contains a symbolic link: {path.relative_to(source)}")
        if path.is_dir():
            continue
        name = str(path.relative_to(source).as_posix())
        safe_path(name)
        if name not in records or not stat.S_ISREG(path.stat().st_mode):
            raise ValueError(f"Unexpected export file: {name}")
        found.add(name)
    if found != set(records):
        raise ValueError("The exported file inventory is incomplete.")
    for name, record in records.items():
        safe_path(name)
        if record["mode"] not in ("100644", "100755"):
            raise ValueError(f"Unsupported exported mode: {name}")
        path = source / name
        blob = hashlib.sha1(b"blob " + str(record["bytes"]).encode() + b"\0")
        checksum, size = hashlib.sha256(), 0
        with path.open("rb") as stream:
            for data in iter(lambda: stream.read(CHUNK), b""):
                checksum.update(data)
                blob.update(data)
                size += len(data)
        if (
            size != record["bytes"] or blob.hexdigest() != record["gitBlob"]
            or checksum.hexdigest() != record["sha256"]
            or bool(path.stat().st_mode & 0o111) != (record["mode"] == "100755")
        ):
            raise ValueError(f"Exported bytes or mode do not match the manifest: {name}")
    if tree_oid(records) != manifest["publicTree"]:
        raise ValueError("Exported Git tree checksum does not match the manifest.")
    validate_corresponding_sources(source, records)
    return manifest


def export_public_source(destination, *, repository=ROOT, ref="HEAD"):
    repository = Path(repository).resolve(strict=True)
    worktree = Path(git(repository, "rev-parse", "--show-toplevel").decode().rstrip("\n")).resolve()
    requested = Path(destination).absolute()
    if requested.is_symlink() or requested.exists():
        raise ValueError("Export destination already exists; choose a new directory.")
    parent = requested.parent.resolve(strict=True)
    destination = parent / requested.name
    common = Path(git(repository, "rev-parse", "--git-common-dir").decode().rstrip("\n"))
    common = (repository / common).resolve() if not common.is_absolute() else common.resolve()
    if any(destination == root or root in destination.parents for root in (worktree, common)):
        raise ValueError("Export destination must be outside the source checkout and Git metadata.")
    if git(repository, "rev-parse", "--show-object-format").strip() != b"sha1":
        raise ValueError("The GitHub source export currently requires a SHA-1 Git repository.")
    commit = git(repository, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    original_tree = git(repository, "rev-parse", commit + "^{tree}").decode().strip()
    package = json.loads(git(repository, "show", commit + ":package.json"))
    version = package.get("version")
    if not isinstance(version, str):
        raise ValueError("The selected commit does not declare a package version.")
    selected, omitted, prefix = select_entries(entries_at(repository, commit), version)
    with tempfile.TemporaryDirectory(prefix=".zugumi-public-", dir=parent) as temporary:
        staging = Path(temporary)
        source = staging / "source"
        source.mkdir()
        records = copy_blobs(repository, selected, source)
        manifest = {
            "schema": 1, "gitObjectFormat": "sha1", "sourceCommit": commit,
            "sourceTree": original_tree, "publicTree": tree_oid(records), "version": version,
            "selection": {
                "historicalDirectoriesExcluded": [".docs/", "evidence/"],
                "retainedEvidence": sorted(RETAINED_EVIDENCE),
                "currentReleasePrefix": prefix,
                "currentReceiptNames": sorted(CURRENT_RECEIPTS),
                "maximumCurrentReceiptBytes": MAX_CURRENT_RECEIPT_BYTES,
            },
            "omitted": omitted, "files": records,
        }
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        verify_export(staging)
        # Reserve the final name exclusively before replacing our own empty slot.
        # A destination that appeared during export is never overwritten.
        destination.mkdir()
        try:
            os.replace(staging, destination)
        except OSError:
            try:
                destination.rmdir()
            except OSError:
                pass
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New output directory, or an existing export with --verify")
    parser.add_argument("--repository", type=Path, default=ROOT)
    parser.add_argument("--ref", default="HEAD", help="Immutable commit or ref to resolve once; working changes are excluded")
    parser.add_argument("--verify", action="store_true", help="Check an existing export without writing files")
    args = parser.parse_args()
    try:
        manifest = verify_export(args.destination) if args.verify else export_public_source(
            args.destination, repository=args.repository, ref=args.ref,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Public source export failed: {error}\n")
    print(json.dumps({
        "sourceCommit": manifest["sourceCommit"], "publicTree": manifest["publicTree"],
        "files": len(manifest["files"]), "verified": True,
    }))


if __name__ == "__main__":
    main()
