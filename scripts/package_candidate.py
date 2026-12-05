"""Package a committed candidate, its complete Git patch and offline build products."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "51dc9e609f498295acc945f2ef65cca111fb30fd"
BASELINE_TREE = "1f8823c871d283d3419337faa549859c8ed52290"
# RC27 continues the exact committed RC26 source delivered in the previous ZIP.
PREVIOUS = BASELINE
PREVIOUS_TREE = BASELINE_TREE
CHUNK_SIZE = 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


@dataclass(frozen=True)
class GitBlob:
    object_id: str
    size: int


class GitBlobs:
    """Read immutable committed blobs through one bounded cat-file stream."""

    def __enter__(self):
        self.failed = False
        self.errors = tempfile.TemporaryFile()
        try:
            self.process = subprocess.Popen(
                ["git", "-C", str(ROOT), "cat-file", "--batch"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.errors,
            )
        except BaseException:
            self.errors.close()
            raise
        return self

    def __exit__(self, exc_type, exc, traceback):
        try:
            if (exc_type or self.failed) and self.process.poll() is None:
                self.process.terminate()
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            code = self.process.wait()
            if code and not exc_type and not self.failed:
                self.errors.seek(0)
                raise subprocess.CalledProcessError(
                    code, self.process.args, stderr=self.errors.read(3500)
                )
        finally:
            self.process.stdout.close()
            self.errors.close()

    def chunks(self, source):
        if self.failed:
            raise ValueError("Git blob stream is no longer usable.")
        try:
            self.process.stdin.write(source.object_id.encode("ascii") + b"\n")
            self.process.stdin.flush()
            header = self.process.stdout.readline(256).split()
            if header != [source.object_id.encode("ascii"), b"blob", str(source.size).encode()]:
                raise ValueError(f"Unexpected Git blob response for {source.object_id}.")
            remaining = source.size
            while remaining:
                chunk = self.process.stdout.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    raise ValueError(f"Incomplete Git blob: {source.object_id}.")
                remaining -= len(chunk)
                yield chunk
            if self.process.stdout.read(1) != b"\n":
                raise ValueError(f"Incomplete Git blob delimiter: {source.object_id}.")
        except BaseException:
            self.failed = True
            if self.process.poll() is None:
                self.process.terminate()
            raise


def committed_sources(head):
    sources = {}
    for item in git("ls-tree", "-r", "-l", "-z", head).split(b"\0"):
        if not item:
            continue
        header, name = item.split(b"\t", 1)
        mode, kind, object_id, size = header.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Unexpected Git entry for {name!r}")
        sources["zugumi/" + name.decode()] = GitBlob(object_id.decode(), int(size))
    return sources


def source_chunks(source, blobs=None):
    if isinstance(source, GitBlob):
        if blobs is None:
            raise ValueError("A Git blob reader is required for committed sources.")
        yield from blobs.chunks(source)
    elif isinstance(source, Path):
        with source.open("rb") as stream:
            while chunk := stream.read(CHUNK_SIZE):
                yield chunk
    elif isinstance(source, bytes):
        for offset in range(0, len(source), CHUNK_SIZE):
            yield memoryview(source)[offset : offset + CHUNK_SIZE]
    else:
        raise TypeError(f"Unsupported package source: {type(source).__name__}")


def source_size(source):
    if isinstance(source, GitBlob):
        return source.size
    if isinstance(source, Path):
        return source.stat().st_size
    return len(source)


def source_hash(source, blobs=None):
    checksum = hashlib.sha256()
    for chunk in source_chunks(source, blobs):
        checksum.update(chunk)
    return checksum.hexdigest()


def hash_sources(sources, blobs=None):
    # Alias entries and identical Git objects need only one initial hash pass.
    checked = {}
    hashes = {}
    for name, source in sources.items():
        if source not in checked:
            checked[source] = source_hash(source, blobs)
        hashes[name] = checked[source]
    return hashes


def patch_sources(work, head, previous_patch):
    sources = {}
    generated = {}
    for name, base in (
        ("review/changes.patch", BASELINE_TREE),
        (previous_patch, PREVIOUS_TREE),
    ):
        if base not in generated:
            path = work / f"changes-{len(generated)}.patch"
            with path.open("wb") as output:
                subprocess.run(
                    ["git", "-C", str(ROOT), "diff", "--full-index", "--binary", "--no-ext-diff", base, head],
                    stdout=output,
                    check=True,
                )
            generated[base] = path
        # Both delivery names remain independently usable by the receiver.
        sources[name] = generated[base]
    return sources


def write_archive(output, sources, hashes, stamp, blobs=None):
    """Write the existing deterministic ZIP format without retaining its payloads."""
    if set(sources) != set(hashes):
        raise ValueError("Package source and hash inventory differ.")
    for name in sources:
        validate_delivery_path(name)
    output = output.resolve()
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(
        dir=output.parent, prefix=output.name + ".", suffix=".tmp", delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w") as archive:
            for name, source in sorted(sources.items()):
                info = zipfile.ZipInfo(
                    name, datetime.fromtimestamp(stamp, timezone.utc).timetuple()[:6]
                )
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.file_size = source_size(source)
                info.compress_type = zipfile.ZIP_DEFLATED
                # This is the field writestr(compresslevel=7) sets on Python 3.12.
                info._compresslevel = 7
                expected_size = info.file_size
                written = 0
                checksum = hashlib.sha256()
                with archive.open(info, "w") as target:
                    for chunk in source_chunks(source, blobs):
                        target.write(chunk)
                        checksum.update(chunk)
                        written += len(chunk)
                if written != expected_size or checksum.hexdigest() != hashes[name]:
                    raise ValueError(f"Package source changed after hashing: {name}")
        checksum = source_hash(temporary)
        temporary.replace(output)
        return checksum
    finally:
        temporary.unlink(missing_ok=True)


def validate_delivery_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or str(path) != name:
        raise ValueError(f"Invalid delivery path: {name}")
    excluded = {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        ".ruff_cache",
        ".pytest_cache",
        ".mypy_cache",
        ".DS_Store",
        "reference",
    }
    coverage_fixture = (
        path.parts[:3] == ("zugumi", "fixtures", "coverage")
        and len(path.parts) == 4
        and (path.suffix == ".mmd" or path.name == "manifest.json")
    )
    if (
        ("coverage" in path.parts and not coverage_fixture)
        or excluded.intersection(path.parts)
        or path.suffix in {".pyc", ".pyo"}
    ):
        raise ValueError(f"Unexpected file in delivery: {name}")


def verification_path(version):
    candidate = version.rsplit("-rc.", 1)[-1]
    if not candidate.isdecimal():
        raise ValueError("Verification belongs to a different release.")
    return f"zugumi/evidence/rc{candidate}/verification.json"


def check_verified_hashes(hashes, version, record):
    key = verification_path(version)
    if record["release"] != version or key not in hashes:
        raise ValueError("Verification belongs to a different release.")
    dist = {
        name.removeprefix("zugumi/")
        for name in hashes
        if name.startswith("zugumi/dist/")
    }
    if not dist or dist != set(record["distributionSHA256"]):
        raise ValueError(
            "Distribution file inventory differs from the verified release."
        )
    required_hashes = ["bundleSHA256", "comparisonSHA256", "distributionSHA256"]
    if int(version.rsplit("-rc.", 1)[-1]) >= 11:
        required_hashes.append("reviewFilesSHA256")
    for category in required_hashes:
        if not record[category]:
            raise ValueError(f"Missing verified files in {category}.")
        for name, expected in record[category].items():
            path = "zugumi/" + name
            if path not in hashes or hashes[path] != expected:
                raise ValueError(f"Package differs from verified bytes: {name}")
    actual = {}
    if int(version.rsplit("-rc.", 1)[-1]) >= 4:
        prefix = key.removesuffix("verification.json")
        actual = {
            name.removeprefix(prefix): checksum
            for name, checksum in hashes.items()
            if name.startswith(prefix) and name != key
        }
        if not actual or actual != record.get("evidenceSHA256"):
            raise ValueError(
                "Review evidence inventory or contents changed after verification."
            )
    return {
        "release": version,
        "distributionFiles": len(dist),
        "comparisonFiles": len(record["comparisonSHA256"]),
        "evidenceFiles": len(actual),
        "verificationSHA256": hashes[key],
    }


def check_verified_files(files, version):
    key = verification_path(version)
    if key not in files:
        raise ValueError("Verification belongs to a different release.")
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return check_verified_hashes(hashes, version, json.loads(files[key]))


def package(output):
    if git("status", "--porcelain"):
        raise ValueError(
            "Commit all intended source, tests and evidence before packaging."
        )
    head = git("rev-parse", "HEAD").decode().strip()
    version = json.loads(git("show", head + ":package.json"))["version"]
    revision = "rc" + version.rsplit("-rc.", 1)[-1]
    previous_version = json.loads(git("show", PREVIOUS_TREE + ":package.json"))["version"]
    previous_revision = "rc" + previous_version.rsplit("-rc.", 1)[-1]
    previous_patch = f"review/changes-since-{previous_revision}.patch"
    stamp = int(git("show", "-s", "--format=%ct", head))
    files = committed_sources(head)
    dist = ROOT / "dist"
    for path in sorted(dist.rglob("*")):
        if path.is_file():
            files["zugumi/" + str(path.relative_to(ROOT))] = path
    for target in (
        f".docs/{revision}-acceptance.md",
        f"evidence/{revision}/verification.json",
        f"evidence/{revision}/index.html",
        f"evidence/{revision}/paper-A4.pdf",
        f"evidence/{revision}/paper-A5.pdf",
        f".docs/{previous_revision}-acceptance.md",
        f"evidence/{previous_revision}/verification.json",
        f"evidence/{previous_revision}/index.html",
        f"evidence/{previous_revision}/paper-A4.pdf",
        f"evidence/{previous_revision}/paper-A5.pdf",
        ".docs/rc25-acceptance.md",
        "evidence/rc25/verification.json",
        "evidence/rc25/index.html",
        "evidence/rc25/paper-A4.pdf",
        "evidence/rc25/paper-A5.pdf",
        ".docs/rc24-acceptance.md",
        "evidence/rc24/verification.json",
        "evidence/rc24/index.html",
        "evidence/rc24/paper-A4.pdf",
        "evidence/rc24/paper-A5.pdf",
        ".docs/rc23-acceptance.md",
        "evidence/rc23/verification.json",
        "evidence/rc23/index.html",
        "evidence/rc23/paper-A4.pdf",
        "evidence/rc23/paper-A5.pdf",
        ".docs/rc22-acceptance.md",
        "evidence/rc22/verification.json",
        "evidence/rc22/index.html",
        "evidence/rc22/paper-A4.pdf",
        "evidence/rc22/paper-A5.pdf",
        ".docs/rc21-acceptance.md",
        "evidence/rc21/verification.json",
        "evidence/rc21/index.html",
        "evidence/rc21/paper-A4.pdf",
        "evidence/rc21/paper-A5.pdf",
        ".docs/rc20-acceptance.md",
        "evidence/rc20/verification.json",
        "evidence/rc20/index.html",
        "evidence/rc20/paper-A4.pdf",
        "evidence/rc20/paper-A5.pdf",
        ".docs/rc19-acceptance.md",
        "evidence/rc19/verification.json",
        "evidence/rc19/index.html",
        "evidence/rc19/paper-A4.pdf",
        "evidence/rc19/paper-A5.pdf",
        ".docs/rc18-acceptance.md",
        "evidence/rc18/verification.json",
        "evidence/rc18/index.html",
        "evidence/rc18/paper-A4.pdf",
        "evidence/rc18/paper-A5.pdf",
        ".docs/rc17-acceptance.md",
        "evidence/rc17/verification.json",
        "evidence/rc17/index.html",
        "evidence/rc17/paper-A4.pdf",
        "evidence/rc17/paper-A5.pdf",
        ".docs/rc16-acceptance.md",
        "evidence/rc16/verification.json",
        "evidence/rc16/index.html",
        "evidence/rc16/paper-A4.pdf",
        "evidence/rc16/paper-A5.pdf",
        ".docs/rc15-acceptance.md",
        "evidence/rc15/verification.json",
        "evidence/rc15/index.html",
        "evidence/rc15/paper-A4.pdf",
        "evidence/rc15/paper-A5.pdf",
        ".docs/rc14-acceptance.md",
        "evidence/rc14/verification.json",
        "evidence/rc14/index.html",
        "evidence/rc14/paper-A4.pdf",
        "evidence/rc14/paper-A5.pdf",
        ".docs/rc13-acceptance.md",
        "evidence/rc13/verification.json",
        "evidence/rc13/index.html",
        ".docs/rc12-acceptance.md",
        "evidence/rc12/verification.json",
        "evidence/rc12/index.html",
        ".docs/rc10-acceptance.md",
        "evidence/rc11/verification.json",
        ".docs/rc11-acceptance.md",
        ".docs/rc9-acceptance.md",
        "evidence/rc9/verification.json",
        ".docs/rc8-acceptance.md",
        "evidence/rc8/verification.json",
        "evidence/rc8/patterns/index.html",
        ".docs/rc7-acceptance.md",
        "evidence/rc7/verification.json",
        ".docs/rc6-acceptance.md",
        "evidence/rc6/verification.json",
        "evidence/rc6/gallery.html",
        "evidence/rc6/specimen-book.pdf",
        "fixtures/coverage/manifest.json",
        ".docs/rc5-acceptance.md",
        "evidence/rc5/verification.json",
        "evidence/rc5/specimens/field-notes-proof.pdf",
        "evidence/rc5/specimens/routing-detail.png",
        "evidence/rc5/field-notes-overlay.html",
        ".docs/rc4-acceptance.md",
        "evidence/rc4/verification.json",
        "evidence/rc4/specimens/field-notes-proof.pdf",
        "evidence/rc4/specimens/comparison-a5.png",
        "evidence/rc4/specimens/routing-detail.png",
        ".docs/rc3-acceptance.md",
        "scripts/export_diagrams.py",
        "evidence/rc3/verification.json",
        "evidence/rc3/gallery/index.html",
        "evidence/rc3/gallery/themes-a5.pdf",
        "evidence/rc3/theme-specimens.png",
        "dist/zugumi.js",
        "dist/beautiful-1.1.3.js",
        "dist/surimono-bridge.js",
        "dist/types/surimono-bridge.d.ts",
        "comparison/font-data.js",
        "comparison/fonts.js",
        "evidence/portable-preview/chromium.json",
        "evidence/portable-preview/webkit.json",
        "evidence/portable-preview/beautiful-book-a4-a5.pdf",
        "evidence/paper-samples.pdf",
        "evidence/host-roundtrip-chromium.json",
        "evidence/host-roundtrip-webkit.json",
        "evidence/runtime-delivery-chromium.json",
        "evidence/runtime-delivery-webkit.json",
        "evidence/elk-wrapper-rebuild.json",
        "evidence/elk-gwt-build.json",
        "evidence/portable-preview/mixed-chromium.json",
        "evidence/portable-preview/mixed-webkit.json",
        "evidence/portable-preview/matrix-chromium.json",
        "evidence/portable-preview/matrix-webkit.json",
        "integration/macos/README.md",
        "dist/types/browser.d.ts",
        "evidence/comparison-print.pdf",
        "evidence/pdf-inspection.json",
        "evidence/verification.json",
        "evidence/host-soak.json",
        "evidence/performance.json",
        "evidence/specimens.json",
        "evidence/chromium-corpus.json",
        "evidence/webkit-corpus.json",
    ):
        if "zugumi/" + target not in files:
            raise ValueError(f"Missing required evidence or product: {target}")
    for name in files:
        validate_delivery_path(name)
    with tempfile.TemporaryDirectory(prefix="zugumi-package-") as tmp, GitBlobs() as blobs:
        work = Path(tmp)
        hashes = hash_sources(files, blobs)
        proof = json.loads(b"".join(source_chunks(files[verification_path(version)], blobs)))
        check_verified_hashes(hashes, version, proof)
        previous_archive_sha256 = proof["browserChecks"]["previousArchiveSHA256"]
        patches = patch_sources(work, head, previous_patch)
        files.update(patches)
        hashes.update(hash_sources(patches))
        metadata = (
            json.dumps(
                {
                    "project": "Zugumi",
                    "version": version,
                    "baselineCommit": BASELINE,
                    "baselineTree": BASELINE_TREE,
                    "baselineVersion": json.loads(git("show", BASELINE_TREE + ":package.json"))["version"],
                    "candidateCommit": head,
                    "previousVersion": previous_version,
                    "previousCandidateCommit": PREVIOUS,
                    "previousCandidateTree": PREVIOUS_TREE,
                    "previousArchiveSHA256": previous_archive_sha256,
                    "previousCandidatePatch": previous_patch,
                    "previousCandidatePatchSHA256": hashes[previous_patch],
                    "candidateTree": git("rev-parse", head + "^{tree}").decode().strip(),
                    "comparisonEntry": "zugumi/comparison/index.html",
                    "patch": "review/changes.patch",
                    "fileManifest": "SHA256SUMS.txt",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        ).encode()
        files["review/version.json"] = metadata
        hashes["review/version.json"] = hashlib.sha256(metadata).hexdigest()
        for name, source in (
            ("START-HERE.md", "zugumi/distribution/start-here.md"),
            ("OPEN.html", "zugumi/distribution/open-kit.html"),
        ):
            files[name] = files[source]
            hashes[name] = hashes[source]
        manifest = work / "SHA256SUMS.txt"
        with manifest.open("w", encoding="utf-8", newline="\n") as stream:
            for name in sorted(hashes):
                stream.write(f"{hashes[name]}  {name}\n")
        files["SHA256SUMS.txt"] = manifest
        hashes["SHA256SUMS.txt"] = source_hash(manifest)
        output = output.resolve()
        checksum = write_archive(output, files, hashes, stamp, blobs)
    print(
        f"{output}\n{len(files)} files, {output.stat().st_size} bytes\nSHA-256 {checksum}\nGit {head}"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    package(p.parse_args().output)
