"""Package one committed revision as a complete Git backup and a compact kit.

Tracked source is read from Git objects. Generated distribution files are
checked against the committed bundle audit before inclusion. Neither archive
changes repository history, refs, the index, or the working tree.
"""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
RC27_COMMIT = "6cc23193563f2645751d9479e31db99f5678013e"
RC27_CORE_SHA256 = "46dee54dacdc7c08b9809104c1d0a89736cec49dab57f4db77772fe51e3362ef"
GITHUB_URL = "https://github.com/surimono-app/zugumi.git"
RETAINED_EVIDENCE = {
    "evidence/bundle-contents.json",
    "evidence/rc27/development-chromium.json",
    "evidence/rc27/development-webkit.json",
    "evidence/rc10/systems/editor-font.js",
}
CHUNK = 1024 * 1024
STAMP = (1980, 1, 1, 0, 0, 0)


class ArchiveRecoveryError(OSError):
    """Preserve the staging directory when an earlier delivery cannot be restored."""


@contextmanager
def staging_directory(output):
    directory = Path(tempfile.mkdtemp(prefix=".zugumi-handoff-", dir=output))
    preserve = False
    try:
        yield directory
    except ArchiveRecoveryError:
        preserve = True
        raise
    finally:
        if not preserve:
            shutil.rmtree(directory)


def git_environment():
    return {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1"}


def git(repo, *args, allow_failure=False):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, env=git_environment()
    )
    if result.returncode and not allow_failure:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"git {args[0]} failed: {detail}")
    return result


def safe_name(name):
    path = PurePosixPath(name)
    if (
        not name or path.is_absolute() or path.as_posix() != name
        or any(part in (".", "..", ".git") for part in path.parts)
        or "\\" in name or ":" in path.parts[0]
        or any(ord(char) < 32 or ord(char) == 127 for char in name)
    ):
        raise ValueError(f"Unsupported archive path: {name!r}")
    return name


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class Entry:
    name: str
    mode: int
    size: int
    origin: str
    oid: str | None = None
    path: Path | None = None
    data: bytes | None = None
    expected_sha256: str | None = None


def text_entry(name, text):
    data = text.encode() if isinstance(text, str) else text
    return Entry(safe_name(name), 0o100644, len(data), "handoff", data=data)


class GitBlobs:
    """Read immutable blobs in bounded chunks without one process per file."""

    def __init__(self, repo):
        self.process = subprocess.Popen(
            ["git", "-C", str(repo), "cat-file", "--batch"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=git_environment(),
        )

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        self.process.stdin.close()
        if kind:
            self.process.kill()
        self.process.stdout.close()
        error = self.process.stderr.read()
        self.process.stderr.close()
        code = self.process.wait()
        if code and not kind:
            raise ValueError("Git object stream failed: " + error.decode(errors="replace"))

    def chunks(self, entry):
        self.process.stdin.write((entry.oid + "\n").encode("ascii"))
        self.process.stdin.flush()
        header = self.process.stdout.readline().decode("ascii").strip().split()
        if header != [entry.oid, "blob", str(entry.size)]:
            raise ValueError(f"Unexpected Git object identity for {entry.name}")
        remaining = entry.size
        while remaining:
            chunk = self.process.stdout.read(min(CHUNK, remaining))
            if not chunk:
                raise ValueError(f"Truncated Git object: {entry.name}")
            remaining -= len(chunk)
            yield chunk
        if self.process.stdout.read(1) != b"\n":
            raise ValueError(f"Invalid Git object boundary: {entry.name}")


def chunks(entry, blobs):
    if entry.oid:
        yield from blobs.chunks(entry)
    elif entry.path is not None:
        with entry.path.open("rb") as stream:
            yield from iter(lambda: stream.read(CHUNK), b"")
    else:
        yield entry.data or b""


def snapshot(repo):
    if git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == b"true":
        raise ValueError("A shallow repository cannot provide a complete history backup.")
    if git(repo, "config", "--get", "extensions.partialClone", allow_failure=True).stdout.strip():
        raise ValueError("A partial clone cannot provide an offline complete history backup.")
    if git(repo, "status", "--porcelain=v1", "--untracked-files=no", "-z").stdout:
        raise ValueError("Tracked files are dirty. Commit the intended changes before packaging.")
    head = git(repo, "rev-parse", "HEAD^{commit}").stdout.decode().strip()
    refs = {}
    for row in git(repo, "for-each-ref", "--format=%(objectname) %(refname)").stdout.decode().splitlines():
        oid, name = row.split(" ", 1)
        refs[name] = oid
    return {
        "head": head,
        "tree": git(repo, "rev-parse", f"{head}^{{tree}}").stdout.decode().strip(),
        "headRef": git(repo, "symbolic-ref", "-q", "HEAD", allow_failure=True).stdout.decode().strip() or None,
        "refs": dict(sorted(refs.items())),
    }


def tracked_entries(repo, head):
    rows = git(repo, "ls-tree", "-r", "-l", "-z", head).stdout
    entries, omitted_count, omitted_bytes = [], 0, 0
    for row in rows.split(b"\0"):
        if not row:
            continue
        header, raw_name = row.split(b"\t", 1)
        mode, kind, oid, size = header.decode("ascii").split()
        name = safe_name(raw_name.decode("utf-8"))
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError(f"Unsupported tracked object (including symlinks or submodules): {name}")
        if name.startswith("evidence/") and not (
            name.startswith("evidence/rc28/") or name in RETAINED_EVIDENCE
        ):
            omitted_count += 1
            omitted_bytes += int(size)
            continue
        entries.append(Entry(name, int(mode, 8), int(size), "git", oid=oid))
    return entries, {"files": omitted_count, "bytes": omitted_bytes}


def file_entries(directory, prefix, origin):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"Expected a regular directory: {directory}")
    entries = []
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Generated files must not contain symlinks: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Generated file is not a regular file: {path}")
        name = safe_name(prefix + "/" + path.relative_to(directory).as_posix())
        entries.append(Entry(name, 0o100644, path.stat().st_size, origin, path=path))
    return entries


def committed_json(repo, head, path):
    return json.loads(git(repo, "show", f"{head}:{path}").stdout)


def distribution_entries(repo, head):
    audit = committed_json(repo, head, "evidence/bundle-contents.json")
    entries = file_entries(repo / "dist", "dist", "build")
    by_name = {entry.name: entry for entry in entries}
    audited = audit.get("files")
    if not isinstance(audited, dict) or "zugumi.js" not in audited:
        raise ValueError("The committed bundle audit does not identify zugumi.js.")
    for name, record in audited.items():
        entry = by_name.get(safe_name("dist/" + name))
        if entry is None or sha_file(entry.path) != record.get("sha256"):
            raise ValueError(f"Distribution differs from the committed bundle audit: {name}")
        if "bytes" in record and entry.size != record["bytes"]:
            raise ValueError(f"Distribution size differs from the committed bundle audit: {name}")
        by_name[entry.name] = Entry(**{**entry.__dict__, "expected_sha256": record["sha256"]})
    return sorted(by_name.values(), key=lambda entry: entry.name)


def create_bundle(repo, destination, state, staging):
    git(repo, "-c", "pack.threads=1", "-c", "pack.windowMemory=32m",
        "bundle", "create", str(destination), "--all", "HEAD")
    advertised = {}
    for line in git(repo, "bundle", "list-heads", str(destination)).stdout.decode().splitlines():
        oid, ref = line.split(" ", 1)
        if ref in advertised:
            raise ValueError(f"Duplicate bundle ref: {ref}")
        advertised[ref] = oid
    if advertised != {**state["refs"], "HEAD": state["head"]}:
        raise ValueError("Bundle refs do not match the captured repository revision.")
    verification = staging / "bundle-verification.git"
    git(staging, "init", "--bare", "--quiet", str(verification))
    git(verification, "bundle", "verify", str(destination))


def record_entries(repo, entries):
    records = {}
    with GitBlobs(repo) as blobs:
        for entry in sorted(entries, key=lambda item: item.name):
            safe_name(entry.name)
            if entry.name in records:
                raise ValueError(f"Archive path collision: {entry.name}")
            digest, size = hashlib.sha256(), 0
            for chunk in chunks(entry, blobs):
                digest.update(chunk)
                size += len(chunk)
            value = digest.hexdigest()
            if size != entry.size or (entry.expected_sha256 and value != entry.expected_sha256):
                raise ValueError(f"Input changed while packaging: {entry.name}")
            records[entry.name] = {
                "sha256": value, "bytes": size, "mode": f"{entry.mode:o}", "origin": entry.origin,
                **({"gitBlob": entry.oid} if entry.oid else {}),
            }
    return records


def write_archive(repo, path, entries, manifest_name, manifest):
    records = record_entries(repo, entries)
    manifest = {**manifest, "files": records}
    metadata = text_entry(manifest_name, json_bytes(manifest))
    if manifest_name in records or "SHA256SUMS.txt" in records:
        raise ValueError("Tracked files collide with handoff metadata.")
    expected = {name: row["sha256"] for name, row in records.items()}
    expected[manifest_name] = hashlib.sha256(metadata.data).hexdigest()
    sums = text_entry("SHA256SUMS.txt", "".join(f"{value}  {name}\n" for name, value in sorted(expected.items())))
    expected[sums.name] = hashlib.sha256(sums.data).hexdigest()
    all_entries = sorted([*entries, metadata, sums], key=lambda item: item.name)
    with GitBlobs(repo) as blobs, ZipFile(path, "w", allowZip64=True) as archive:
        for entry in all_entries:
            info = ZipInfo(entry.name, date_time=STAMP)
            info.create_system = 3
            info.external_attr = entry.mode << 16
            info.file_size = entry.size
            info.compress_type = ZIP_STORED if entry.name.endswith(".git.bundle") else ZIP_DEFLATED
            digest, size = hashlib.sha256(), 0
            with archive.open(info, "w") as output:
                for chunk in chunks(entry, blobs):
                    output.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            if size != entry.size or digest.hexdigest() != expected[entry.name]:
                raise ValueError(f"Input changed during archive creation: {entry.name}")
    with ZipFile(path) as archive:
        if archive.namelist() != sorted(expected):
            raise ValueError("Archive membership changed during creation.")
        for name, expected_sha in expected.items():
            digest = hashlib.sha256()
            with archive.open(name) as stream:
                for chunk in iter(lambda: stream.read(CHUNK), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected_sha:
                raise ValueError(f"Archive readback differs: {name}")
    return {"name": path.name, "sha256": sha_file(path), "bytes": path.stat().st_size}


def restore_guide(state, baseline, compact_name):
    return f"""# Restore the complete Zugumi repository

This archive contains one self-contained Git bundle of every ref and HEAD from
the source repository. It restores committed history, including historical
evidence omitted from `{compact_name}`. Local Git configuration, credentials,
hooks, ignored build files, dependencies and uncommitted files are not Git
history and are not included. The companion compact kit includes built assets.

Expected HEAD: `{state['head']}`

Expected HEAD tree: `{state['tree']}`

Original RC27 baseline: `{baseline['commit']}`

## Verify and restore

Run these commands from the extracted archive directory. On macOS, use
`shasum -a 256 -c SHA256SUMS.txt` in place of `sha256sum`.

```sh
sha256sum -c SHA256SUMS.txt
git clone --mirror zugumi.git.bundle zugumi.git
git -C zugumi.git bundle verify ../zugumi.git.bundle
git -C zugumi.git fsck --full
git -C zugumi.git rev-parse {state['head']}^{{tree}}
git clone zugumi.git zugumi
git -C zugumi checkout --detach {state['head']}
```

Compare the tree output with the expected tree above. The mirror preserves all
advertised refs; `MANIFEST.json` records their exact object IDs. The ordinary
working clone is convenient for development, while the mirror retains refs
that a normal clone does not create as local branches.

## Publish to the authorized public repository

GitHub access must be available in your local Git credentials. These commands
publish the saved branches and tags without forcing or deleting remote refs.
The final command configures the working clone for subsequent development.

```sh
git -C zugumi.git remote set-url origin {GITHUB_URL}
git -C zugumi.git config --unset remote.origin.mirror
git -C zugumi.git push origin --all
git -C zugumi.git push origin --tags
git -C zugumi remote set-url origin {GITHUB_URL}
```

If GitHub already contains unrelated commits, review and reconcile those commits
before pushing. For continued work, check out the intended local branch after
verifying the saved HEAD. The repository's README and docs/development.md explain
the pinned build and validation tools.
"""


def compact_guide(state, full_name, previous):
    baseline_note = (
        "The verified RC27 distribution is included at `baselines/rc27/dist`; pass that path to `--previous-dist`."
        if previous else
        "The RC27 distribution is not included. Rebuild it from the complete Git backup before running comparisons requiring `--previous-dist`."
    )
    return f"""# Compact Zugumi source handoff

This kit contains maintained tracked files from commit `{state['head']}`, its
built `dist/` assets, current RC28 evidence, the committed bundle audit, and the
two RC27 development catalogue records needed for release comparison. The font
asset required by the retained engineering editor is also included. License
texts, third-party corresponding sources, vendored engines, fonts, manuscripts,
tests, scripts and documentation are retained.

Historical evidence outside those explicit exceptions is omitted to keep this
kit smaller. Historical documents and scripts may refer to omitted files. Use
the companion `{full_name}` and its RESTORE.md to recover the complete repository
and every historical evidence file. This kit does not contain Git history.

{baseline_note}

Run `sha256sum -c SHA256SUMS.txt` (or `shasum -a 256 -c SHA256SUMS.txt` on macOS)
to verify every delivered entry. `HANDOFF.json` records the original Git tree,
baseline commit, each file's hash and origin, and the evidence exclusion rule.
The JS files in `dist/` were checked against the bundle audit committed at HEAD;
the manifest also records generated declarations and other distribution files.

Read README.md for use and docs/development.md for the pinned build and browser
tools. Original code uses MIT; third-party components retain their own licenses
and corresponding-source obligations. Keep LICENSE, THIRD-PARTY-NOTICES.md and
the licenses directory with the sources. Retain the original-code copyright
and permission notice in copies or substantial portions of that software.
"""


def publish(candidates, output, staging):
    """Replace only completed archives; restore prior deliveries on failure."""
    backups, installed = {}, []
    for candidate in candidates:
        destination = output / candidate.name
        if destination.exists() or destination.is_symlink():
            if destination.is_symlink() or not destination.is_file():
                raise ValueError(f"Output is not a regular archive file: {destination}")
            backup = staging / (candidate.name + ".previous")
            try:
                os.link(destination, backup)
            except OSError:
                shutil.copyfile(destination, backup)
            backups[destination] = backup
    try:
        for candidate in candidates:
            destination = output / candidate.name
            os.replace(candidate, destination)
            installed.append(destination)
    except BaseException as original_error:
        recovery_errors = []
        for destination in reversed(installed):
            try:
                if destination in backups:
                    os.replace(backups[destination], destination)
                else:
                    destination.unlink()
            except OSError as error:
                recovery_errors.append(f"{destination.name}: {error}")
        if recovery_errors:
            raise ArchiveRecoveryError(
                f"Archive installation and recovery failed. Earlier bytes and staged files are retained at {staging}. "
                + "; ".join(recovery_errors)
            ) from original_error
        raise


def create_handoff(output, *, repository=ROOT, baseline_commit=RC27_COMMIT, previous_dist=None):
    repository = Path(repository).resolve()
    top = Path(git(repository, "rev-parse", "--show-toplevel").stdout.decode().strip()).resolve()
    if top != repository:
        raise ValueError("Use the repository root, not a subdirectory.")
    output = Path(output).resolve()
    git_dir = Path(git(repository, "rev-parse", "--absolute-git-dir").stdout.decode().strip()).resolve()
    common = Path(git(repository, "rev-parse", "--git-common-dir").stdout.decode().strip())
    common = (repository / common).resolve() if not common.is_absolute() else common.resolve()
    if any(output.is_relative_to(directory) for directory in (repository, git_dir, common)):
        raise ValueError("Handoff output must be outside the source repository.")
    state = snapshot(repository)
    baseline_id = git(repository, "rev-parse", f"{baseline_commit}^{{commit}}").stdout.decode().strip()
    if git(repository, "merge-base", "--is-ancestor", baseline_id, state["head"], allow_failure=True).returncode:
        raise ValueError("The original baseline is not an ancestor of HEAD.")
    baseline = {
        "version": "0.1.0-rc.27", "commit": baseline_id,
        "tree": git(repository, "rev-parse", f"{baseline_id}^{{tree}}").stdout.decode().strip(),
        "coreSHA256": RC27_CORE_SHA256,
    }
    version = committed_json(repository, state["head"], "package.json")["version"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._+-]*", version):
        raise ValueError("Package version is not a safe archive name.")
    tracked, omitted = tracked_entries(repository, state["head"])
    names = {entry.name for entry in tracked}
    required = {"LICENSE", "THIRD-PARTY-NOTICES.md", "package.json", *RETAINED_EVIDENCE}
    if not required <= names:
        raise ValueError("Committed source is missing required handoff files: " + ", ".join(sorted(required - names)))
    generated = distribution_entries(repository, state["head"])
    previous = []
    if previous_dist is not None:
        previous_dist = Path(previous_dist).resolve()
        core = previous_dist / "zugumi.js"
        if not core.is_file() or core.is_symlink() or sha_file(core) != RC27_CORE_SHA256:
            raise ValueError("The previous distribution does not match the pinned RC27 core SHA-256.")
        previous = file_entries(previous_dist, "baselines/rc27/dist", "rc27-build")
        previous = [Entry(**{**entry.__dict__, "expected_sha256": RC27_CORE_SHA256})
                    if entry.name == "baselines/rc27/dist/zugumi.js" else entry for entry in previous]
    full_name = f"zugumi-{version}-full-history.zip"
    compact_name = f"zugumi-{version}-compact-source.zip"
    output.mkdir(parents=True, exist_ok=True)
    with staging_directory(output) as staging:
        bundle = staging / "zugumi.git.bundle"
        create_bundle(repository, bundle, state, staging)
        bundle_sha = sha_file(bundle)
        base = {"schema": 1, "version": version, "git": state, "baseline": baseline}
        full_path, compact_path = staging / full_name, staging / compact_name
        full = write_archive(repository, full_path, [
            Entry(bundle.name, 0o100644, bundle.stat().st_size, "git-bundle", path=bundle, expected_sha256=bundle_sha),
            text_entry("RESTORE.md", restore_guide(state, baseline, compact_name)),
        ], "MANIFEST.json", {
            **base, "kind": "complete-git-history", "bundleSHA256": bundle_sha,
            "bundleVerification": {"allRefsAndHeadMatch": True, "selfContainedInEmptyRepository": True},
            "companion": compact_name,
        })
        compact = write_archive(repository, compact_path, [
            *tracked, *generated, *previous,
            text_entry("HANDOFF.md", compact_guide(state, full_name, bool(previous))),
        ], "HANDOFF.json", {
            **base, "kind": "compact-source", "fullHistoryArchive": full_name,
            "bundleSHA256": bundle_sha,
            "historicalEvidence": {
                "omitted": omitted, "includedPrefix": "evidence/rc28/",
                "includedFiles": sorted(RETAINED_EVIDENCE),
                "rule": "All other tracked evidence/ files are omitted; all tracked files outside evidence/ are retained.",
            },
            "previousDistributionIncluded": bool(previous),
        })
        if snapshot(repository) != state:
            raise ValueError("Repository HEAD, refs or tracked files changed during packaging.")
        publish([full_path, compact_path], output, staging)
    return {**base, "archives": [full, compact]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Output directory outside the repository.")
    parser.add_argument("--repository", type=Path, default=ROOT)
    parser.add_argument("--previous-dist", type=Path, help="Optionally include the hash-verified RC27 distribution.")
    args = parser.parse_args()
    try:
        result = create_handoff(args.output, repository=args.repository, previous_dist=args.previous_dist)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Handoff packaging failed: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
