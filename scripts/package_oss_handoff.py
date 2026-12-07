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
RC28_MIT_CORE_SHA256 = "679e1f4b15d93735463e7925969185b98b830296b52616674b7c1f8b7fbae683"
RC29_CORE_SHA256 = "6e990490a0202ba707c8e0cccbc3564d2bc5de5f97daca31db78cb9e88df5508"
RC29_CATALOGUE_SHA256 = {
    "evidence/rc29/acceptance-retry-1/development-chromium.json": "55aa2e0c2d3048d518e0024afb980b2e98c121632785b78d8d24cb6564d2672b",
    "evidence/rc29/acceptance-retry-1/development-webkit.json": "ca3977a54adfd3ce65f72867c508274e515cd3a050f4110b9b1f63e3a2013677",
}
RC30_CORE_SHA256 = "d566c38989851120d051a3544757e7cde05324495ed7d88da371f61cc81b8aec"
RC30_CATALOGUE_SHA256 = {
    "evidence/rc30/acceptance-1/development-chromium.json": "2f2ba69ac118507c180d28f0d448c19dc13acc493664c2ebe69326af38c090b6",
    "evidence/rc30/acceptance-1/development-webkit.json": "1d50a9bac74ca37cfe7d73ea76bf69d249865633f31a97c9cc4431a3ce0968d7",
}
RC31_CORE_SHA256 = "b4971b98c36e6949b4483c02de763eae2687c5648736b2b6ebe27e8560debb96"
RC31_CATALOGUE_SHA256 = {
    "evidence/rc31/acceptance-1/development-chromium.json": "340c0d6a8990cd634741763106aaec84236729c6a817d86e74b843c87d160903",
    "evidence/rc31/acceptance-1/development-webkit.json": "6241b36980ff8b7d566bfa6bc57ac736e68537115b4d7b58a3f43310367a6b60",
}
RC32_CORE_SHA256 = "30a878f5e06ce1c8593f4b920da868c2afbb699e2f706f6162ac01ea3291b140"
RC32_CATALOGUE_SHA256 = {
    "evidence/rc32/acceptance-2/development-chromium.json": "0853937c4d94cad5c1ab36c288289d795a83564f752074f66192e46e2f6b1441",
    "evidence/rc32/acceptance-2/development-webkit.json": "5e1794d030ac5fee3d73bbbd9a2a14551d28be22286622213661653ff824cd8a",
}
RC33_CORE_SHA256 = "0b99a61b840257b20966d8cbe95cfe7ad238dcd9270113808a56eeaefdfd4598"
RC33_CATALOGUE_SHA256 = {
    "evidence/rc33/acceptance-2/development-chromium.json": "2ef2cdcae3c527e02e68f07821a95e88980b691ced96a6b075629b1c1b2ad4bc",
    "evidence/rc33/acceptance-2/development-webkit.json": "9a77d8a58f770567373e7155d847288dfebe4369431755361795e00a06c998a1",
}
GITHUB_URL = "https://github.com/surimono-app/zugumi.git"
RETAINED_EVIDENCE = {
    "evidence/bundle-contents.json",
    "evidence/rc27/development-chromium.json",
    "evidence/rc27/development-webkit.json",
    "evidence/rc28/development-chromium.json",
    "evidence/rc28/development-webkit.json",
    "evidence/rc28/license-mit/payload-comparison.json",
    "evidence/elk-gwt-build.json",
    "evidence/elk-wrapper-rebuild.json",
    "evidence/rc8/fonts/surimono-font-demo.woff2",
    "evidence/rc8/fonts/surimono-font-demo-OFL.txt",
    "evidence/rc10/systems/editor-font.js",
    "evidence/rc10/systems/fonts-OFL.txt",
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


def release_evidence_prefix(version):
    """Keep the existing rcN evidence convention, including later candidates."""
    candidate = re.search(r"(?:^|-)rc\.([0-9]+)(?:$|[.+-])", version)
    release = "rc" + candidate[1] if candidate else version
    return safe_name("evidence/" + release) + "/"


def comparison_baseline_for(version):
    """Select a known comparison build without guessing a future release's pin."""
    release = release_evidence_prefix(version)
    if release == "evidence/rc34/":
        return {
            "version": "0.1.0-rc.33", "release": "rc33", "license": "MIT",
            "coreSHA256": RC33_CORE_SHA256, "runner": "scripts/reproduce_rc34.py",
            "distributionPath": "baselines/rc33/dist",
            "catalogueSHA256": dict(RC33_CATALOGUE_SHA256),
        }
    if release == "evidence/rc33/":
        return {
            "version": "0.1.0-rc.32", "release": "rc32", "license": "MIT",
            "coreSHA256": RC32_CORE_SHA256, "runner": "scripts/reproduce_rc33.py",
            "distributionPath": "baselines/rc32/dist",
            "catalogueSHA256": dict(RC32_CATALOGUE_SHA256),
        }
    if release == "evidence/rc32/":
        return {
            "version": "0.1.0-rc.31", "release": "rc31", "license": "MIT",
            "coreSHA256": RC31_CORE_SHA256, "runner": "scripts/reproduce_rc32.py",
            "distributionPath": "baselines/rc31/dist",
            "catalogueSHA256": dict(RC31_CATALOGUE_SHA256),
        }
    if release == "evidence/rc31/":
        return {
            "version": "0.1.0-rc.30", "release": "rc30", "license": "MIT",
            "coreSHA256": RC30_CORE_SHA256, "runner": "scripts/reproduce_rc31.py",
            "distributionPath": "baselines/rc30/dist",
            "catalogueSHA256": dict(RC30_CATALOGUE_SHA256),
        }
    if release == "evidence/rc30/":
        return {
            "version": "0.1.0-rc.29", "release": "rc29", "license": "MIT",
            "coreSHA256": RC29_CORE_SHA256, "runner": "scripts/reproduce_rc30.py",
            "distributionPath": "baselines/rc29/dist",
            "catalogueSHA256": dict(RC29_CATALOGUE_SHA256),
        }
    if release in ("evidence/rc28/", "evidence/rc29/"):
        return {
            "version": "0.1.0-rc.28", "release": "rc28", "license": "MIT",
            "coreSHA256": RC28_MIT_CORE_SHA256, "runner": "scripts/reproduce_rc29.py",
            "distributionPath": "baselines/rc28/dist", "catalogueSHA256": {},
        }
    return None


def regression_baseline_for(version):
    """Keep inherited defect controls separate from the previous release."""
    release = release_evidence_prefix(version)
    if release not in ("evidence/rc31/", "evidence/rc32/", "evidence/rc33/", "evidence/rc34/"):
        return None
    return {
        "version": "0.1.0-rc.29", "release": "rc29", "license": "MIT",
        "role": "historical-regression", "coreSHA256": RC29_CORE_SHA256,
        "runner": "scripts/reproduce_" + release.split("/")[1] + ".py",
        "distributionPath": "baselines/rc29/dist",
        "stages": (["class-authored-titles", "native-provider-errors"] if release == "evidence/rc34/"
                   else ["sequence-caption-replies", "class-authored-titles", "native-provider-errors"]),
    }


def rc30_regression_baseline_for(version):
    """Retain the original padding and timeline defect control in later kits."""
    release = release_evidence_prefix(version)
    if release not in ("evidence/rc32/", "evidence/rc33/", "evidence/rc34/"):
        return None
    return {
        "version": "0.1.0-rc.30", "release": "rc30", "license": "MIT",
        "role": "historical-regression", "coreSHA256": RC30_CORE_SHA256,
        "runner": "scripts/reproduce_" + release.split("/")[1] + ".py",
        "distributionPath": "baselines/rc30/dist",
        "stages": ["er-cell-padding", "box-padding", "timeline-title-clearance"],
    }


def rc31_regression_baseline_for(version):
    """Keep RC32's sequence and ER repairs bound to their original defect build."""
    release = release_evidence_prefix(version)
    if release not in ("evidence/rc33/", "evidence/rc34/"):
        return None
    return {
        "version": "0.1.0-rc.31", "release": "rc31", "license": "MIT",
        "role": "historical-regression", "coreSHA256": RC31_CORE_SHA256,
        "runner": "scripts/reproduce_" + release.split("/")[1] + ".py",
        "distributionPath": "baselines/rc31/dist",
        "stages": (["er-branch-fit"] if release == "evidence/rc34/"
                   else ["sequence-caption-space", "er-branch-fit"]),
    }


def rc32_regression_baseline_for(version):
    """Keep four-table and cyclic ER fitting bound to the original defect build."""
    if release_evidence_prefix(version) != "evidence/rc34/":
        return None
    return {
        "version": "0.1.0-rc.32", "release": "rc32", "license": "MIT",
        "role": "historical-regression", "coreSHA256": RC32_CORE_SHA256,
        "runner": "scripts/reproduce_rc34.py", "distributionPath": "baselines/rc32/dist",
        "stages": ["er-four-table-fit", "er-cycle-fit"],
    }


def tracked_entries(repo, head, evidence_prefix, retained_evidence=RETAINED_EVIDENCE):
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
            name.startswith(evidence_prefix) or name in retained_evidence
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


def baseline_distribution_entries(directory, release, expected_sha256, label):
    """Pin the baseline core and retain that identity through archive writing."""
    if directory is None:
        return []
    directory = Path(directory).resolve()
    core = directory / "zugumi.js"
    if not core.is_file() or core.is_symlink() or sha_file(core) != expected_sha256:
        identity = "MIT RC28" if release == "rc28" else release.upper()
        raise ValueError(f"The {label} distribution does not match the pinned {identity} core SHA-256.")
    prefix = f"baselines/{release}/dist"
    entries = file_entries(directory, prefix, f"{release}-build")
    return [
        Entry(**{**entry.__dict__, "expected_sha256": expected_sha256})
        if entry.name == prefix + "/zugumi.js" else entry
        for entry in entries
    ]


def verify_comparison_catalogues(repo, head, comparison):
    if comparison is None:
        return
    for name, expected in comparison["catalogueSHA256"].items():
        data = git(repo, "show", f"{head}:{name}").stdout
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("The committed comparison catalogue differs from its pinned SHA-256: " + name)
        record = json.loads(data)
        engine = Path(name).stem.removeprefix("development-")
        if (
            record.get("version") != comparison["version"]
            or record.get("coreSHA256") != comparison["coreSHA256"]
            or record.get("strictEnvironment") is not True
            or record.get("browser", {}).get("engine") != engine
        ):
            raise ValueError("The committed comparison catalogue has a different release identity: " + name)


def create_bundle(repo, destination, state, staging):
    # --all also expands linked-worktree pseudo-refs. Capture only the genuine
    # refs in the reviewed snapshot, plus this checkout's own detached HEAD.
    git(repo, "-c", "pack.threads=1", "-c", "pack.windowMemory=32m",
        "bundle", "create", str(destination), *sorted(state["refs"]), "HEAD")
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

## Continue development in the public repository

This recovered development archive and the public repository have separate histories.
The archive preserves the original RC27 lineage and historical evidence; the
public repository provides the maintained open-source tree. Keep the recovered
mirror as an archive and use a fresh public clone for ordinary contributions:

```sh
git clone {GITHUB_URL} zugumi-public
cd zugumi-public
bun install --frozen-lockfile
```

Do not force-push this archive's HEAD or mirror its refs over the public repository.
To carry an intentional change from the recovered tree into the public clone,
review its file diff against the public branch and commit that change there.
Archive commit IDs prove the recovered history; they are not public commit IDs.
README.md and docs/development.md explain the pinned build and validation tools.
"""


def compact_guide(state, full_name, previous, comparison, evidence_prefix, comparison_baseline,
                  regression=False, regression_baseline=None,
                  rc30_regression=False, rc30_regression_baseline=None,
                  rc31_regression=False, rc31_regression_baseline=None,
                  rc32_regression=False, rc32_regression_baseline=None):
    baseline_note = (
        "The verified RC27 distribution is included at `baselines/rc27/dist`; pass that path to this handoff packager's `--previous-dist`, or to the historical `scripts/reproduce_rc28.py` runner."
        if previous else
        "The RC27 distribution is not included. Rebuild it from the complete Git backup before running comparisons requiring `--previous-dist`."
    )
    if comparison_baseline is None:
        comparison_note = "No comparison distribution is pinned for this release. Add an explicit release/core identity before supplying `--comparison-dist`; the packager does not infer a future baseline from an older build."
    else:
        release = comparison_baseline["release"].upper()
        label = "MIT-amended RC28" if release == "RC28" else "final " + release
        path = comparison_baseline["distributionPath"]
        runner = comparison_baseline["runner"]
        comparison_note = (
            f"The {label} comparison distribution is included at `{path}`. Its core matches the pinned {release} SHA-256. Use `--previous-dist {path}` with `{runner}`; `--comparison-dist {path}` is the option for repackaging this handoff."
            if comparison else
            f"The {label} comparison distribution is not included. Obtain that exact build before running `{runner}`, then pass its directory to this packager's `--comparison-dist`."
        )
        if release == "RC28":
            comparison_note += " The original pre-amendment RC28 build has a different core identity."
        else:
            comparison_note += f" The retained final {release} catalogue measurements identify this same core bundle."
    regression_note = ""
    if regression_baseline is not None:
        release = regression_baseline["release"].upper()
        path = regression_baseline["distributionPath"]
        runner = regression_baseline["runner"]
        regression_note = (
            f"The exact final {release} regression distribution is included at `{path}`."
            if regression else
            f"The exact final {release} regression distribution is not included; obtain that pinned build separately."
        )
        if evidence_prefix == "evidence/rc34/":
            regression_note += (
                f" Pass `--rc29-regression-dist {path}` to `{runner}`."
                f" This handoff packager retains the older option name `--regression-dist {path}`."
                " The inherited class-heading and provider-error contracts use this older defect control;"
            )
        else:
            regression_note += (
                f" Pass `--regression-dist {path}` to `{runner}` and to this handoff packager."
                " The inherited sequence, class-heading and provider-error contracts use this older defect control;"
            )
        regression_note += (
            " new release and catalogue comparisons use the previous release selected above."
            " Regression controls are not new improvements over the previous release."
        )
    rc30_regression_note = ""
    if rc30_regression_baseline is not None:
        path = rc30_regression_baseline["distributionPath"]
        runner = rc30_regression_baseline["runner"]
        rc30_regression_note = (
            f"The exact final RC30 regression distribution is included at `{path}`."
            if rc30_regression else
            "The exact final RC30 regression distribution is not included; obtain that pinned build separately."
        )
        rc30_regression_note += (
            f" Pass `--rc30-regression-dist {path}` to `{runner}` and to this handoff packager."
            " ER cell padding, class padding and timeline title clearance retain RC30 as their original defect control."
            f" These inherited fixes are not new {evidence_prefix.split('/')[1].upper()} improvements over {comparison_baseline['release'].upper()}."
        )
    rc31_regression_note = ""
    if rc31_regression_baseline is not None:
        path = rc31_regression_baseline["distributionPath"]
        runner = rc31_regression_baseline["runner"]
        rc31_regression_note = (
            f"The exact final RC31 regression distribution is included at `{path}`."
            if rc31_regression else
            "The exact final RC31 regression distribution is not included; obtain that pinned build separately."
        )
        rc31_regression_note += (
            f" Pass `--rc31-regression-dist {path}` to `{runner}` and to this handoff packager."
        )
        if evidence_prefix == "evidence/rc34/":
            rc31_regression_note += " ER branch paper fitting retains RC31 as its original defect control."
        else:
            rc31_regression_note += " Sequence caption space and ER branch paper fitting retain RC31 as their original defect control."
        rc31_regression_note += (
            f" These inherited fixes are not new {evidence_prefix.split('/')[1].upper()} improvements over {comparison_baseline['release'].upper()}."
        )
    rc32_regression_note = ""
    if rc32_regression_baseline is not None:
        path = rc32_regression_baseline["distributionPath"]
        runner = rc32_regression_baseline["runner"]
        rc32_regression_note = (
            f"The exact final RC32 regression distribution is included at `{path}`."
            if rc32_regression else
            "The exact final RC32 regression distribution is not included; obtain that pinned build separately."
        )
        rc32_regression_note += (
            f" Pass `--rc32-regression-dist {path}` to `{runner}` and to this handoff packager."
            " Four-table and cyclic ER paper fitting retain RC32 as their original defect control."
            " These inherited fixes are not new RC34 improvements over RC33."
        )
    return f"""# Compact Zugumi source handoff

This kit contains maintained tracked files from commit `{state['head']}`, its
built `dist/` assets, current evidence under `{evidence_prefix}`, the committed
bundle audit, the retained RC27/RC28 development catalogue records, and any exact
catalogue baseline pinned for this release. The RC28 MIT amendment receipt stays
with the historical RC28 measurements. The font fixtures required by source tests
and the retained engineering editor, their licenses, and the ELK rebuild
provenance records are also included. License
texts, third-party corresponding sources, vendored engines, fonts, manuscripts,
tests, scripts and documentation are retained.

Historical evidence outside those explicit exceptions is omitted to keep this
kit smaller. Historical documents and scripts may refer to omitted files. Use
the companion `{full_name}` and its RESTORE.md to recover the complete repository
and every historical evidence file. This kit does not contain Git history.

{baseline_note}

{comparison_note}

{regression_note}

{rc30_regression_note}

{rc31_regression_note}

{rc32_regression_note}

Run `sha256sum -c SHA256SUMS.txt` (or `shasum -a 256 -c SHA256SUMS.txt` on macOS)
to verify every delivered entry. `HANDOFF.json` records the original Git tree,
baseline commit, each file's hash and origin, and the evidence exclusion rule.
The JS files in `dist/` were checked against the bundle audit committed at HEAD;
the manifest also records generated declarations and other distribution files.

The archival Git history and the public repository have separate histories.
For ongoing public development, clone `{GITHUB_URL}` and review changes against
its current branch. The full-history archive is for provenance and recovery;
it must not be force-pushed over the public repository.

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


def create_handoff(output, *, repository=ROOT, baseline_commit=RC27_COMMIT, previous_dist=None,
                   comparison_dist=None, regression_dist=None, rc30_regression_dist=None,
                   rc31_regression_dist=None, rc32_regression_dist=None):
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
    evidence_prefix = release_evidence_prefix(version)
    comparison_baseline = comparison_baseline_for(version)
    regression_baseline = regression_baseline_for(version)
    rc30_regression_baseline = rc30_regression_baseline_for(version)
    rc31_regression_baseline = rc31_regression_baseline_for(version)
    rc32_regression_baseline = rc32_regression_baseline_for(version)
    if comparison_dist is not None and comparison_baseline is None:
        raise ValueError("No comparison distribution is pinned for package version " + version)
    if regression_dist is not None and regression_baseline is None:
        raise ValueError("No historical regression distribution is pinned for package version " + version)
    if rc30_regression_dist is not None and rc30_regression_baseline is None:
        raise ValueError("No RC30 regression distribution is pinned for package version " + version)
    if rc31_regression_dist is not None and rc31_regression_baseline is None:
        raise ValueError("No RC31 regression distribution is pinned for package version " + version)
    if rc32_regression_dist is not None and rc32_regression_baseline is None:
        raise ValueError("No RC32 regression distribution is pinned for package version " + version)
    retained_evidence = RETAINED_EVIDENCE | set(
        comparison_baseline["catalogueSHA256"] if comparison_baseline else ()
    )
    tracked, omitted = tracked_entries(repository, state["head"], evidence_prefix, retained_evidence)
    names = {entry.name for entry in tracked}
    required = {"LICENSE", "THIRD-PARTY-NOTICES.md", "package.json", *retained_evidence}
    if not required <= names:
        raise ValueError("Committed source is missing required handoff files: " + ", ".join(sorted(required - names)))
    verify_comparison_catalogues(repository, state["head"], comparison_baseline)
    generated = distribution_entries(repository, state["head"])
    previous = baseline_distribution_entries(previous_dist, "rc27", RC27_CORE_SHA256, "previous")
    comparison = baseline_distribution_entries(
        comparison_dist, comparison_baseline["release"], comparison_baseline["coreSHA256"], "comparison",
    ) if comparison_baseline else []
    regression = baseline_distribution_entries(
        regression_dist, regression_baseline["release"], regression_baseline["coreSHA256"], "historical regression",
    ) if regression_baseline else []
    rc30_regression = baseline_distribution_entries(
        rc30_regression_dist, rc30_regression_baseline["release"],
        rc30_regression_baseline["coreSHA256"], "RC30 regression",
    ) if rc30_regression_baseline else []
    rc31_regression = baseline_distribution_entries(
        rc31_regression_dist, rc31_regression_baseline["release"],
        rc31_regression_baseline["coreSHA256"], "RC31 regression",
    ) if rc31_regression_baseline else []
    rc32_regression = baseline_distribution_entries(
        rc32_regression_dist, rc32_regression_baseline["release"],
        rc32_regression_baseline["coreSHA256"], "RC32 regression",
    ) if rc32_regression_baseline else []
    full_name = f"zugumi-{version}-full-history.zip"
    compact_name = f"zugumi-{version}-compact-source.zip"
    output.mkdir(parents=True, exist_ok=True)
    with staging_directory(output) as staging:
        bundle = staging / "zugumi.git.bundle"
        create_bundle(repository, bundle, state, staging)
        bundle_sha = sha_file(bundle)
        base = {
            "schema": 1, "version": version, "git": state, "baseline": baseline,
            "comparisonBaseline": comparison_baseline,
            "regressionBaseline": regression_baseline,
            "rc30RegressionBaseline": rc30_regression_baseline,
            **({"rc31RegressionBaseline": rc31_regression_baseline} if rc31_regression_baseline else {}),
            **({"rc32RegressionBaseline": rc32_regression_baseline} if rc32_regression_baseline else {}),
        }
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
            *tracked, *generated, *previous, *comparison, *regression,
            *rc30_regression, *rc31_regression, *rc32_regression,
            text_entry("HANDOFF.md", compact_guide(
                state, full_name, bool(previous), bool(comparison), evidence_prefix, comparison_baseline,
                bool(regression), regression_baseline, bool(rc30_regression), rc30_regression_baseline,
                bool(rc31_regression), rc31_regression_baseline,
                bool(rc32_regression), rc32_regression_baseline,
            )),
        ], "HANDOFF.json", {
            **base, "kind": "compact-source", "fullHistoryArchive": full_name,
            "bundleSHA256": bundle_sha,
            "historicalEvidence": {
                "omitted": omitted, "includedPrefix": evidence_prefix,
                "includedFiles": sorted(retained_evidence),
                "rule": "All other tracked evidence/ files are omitted; all tracked files outside evidence/ are retained.",
            },
            "previousDistributionIncluded": bool(previous),
            "comparisonDistributionIncluded": bool(comparison),
            "regressionDistributionIncluded": bool(regression),
            "rc30RegressionDistributionIncluded": bool(rc30_regression),
            **({"rc31RegressionDistributionIncluded": bool(rc31_regression)} if rc31_regression_baseline else {}),
            **({"rc32RegressionDistributionIncluded": bool(rc32_regression)} if rc32_regression_baseline else {}),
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
    parser.add_argument("--comparison-dist", type=Path, help="Include the pinned previous release: final RC33 for RC34, RC32 for RC33, RC31 for RC32, RC30 for RC31, RC29 for RC30, or MIT RC28 for RC28/RC29.")
    parser.add_argument("--regression-dist", type=Path, help="Optionally include final RC29 for inherited fix contracts in RC31 through RC34 kits. The RC34 runner calls this --rc29-regression-dist.")
    parser.add_argument("--rc30-regression-dist", type=Path, help="Optionally include final RC30 for retained padding and timeline fixes in RC32 through RC34.")
    parser.add_argument("--rc31-regression-dist", type=Path, help="Optionally include final RC31 for inherited ER-branch fixes in RC33/RC34 and sequence-caption space in RC33.")
    parser.add_argument("--rc32-regression-dist", type=Path, help="Optionally include final RC32 for RC34's inherited four-table and cyclic ER fitting fixes.")
    args = parser.parse_args()
    try:
        result = create_handoff(
            args.output, repository=args.repository,
            previous_dist=args.previous_dist, comparison_dist=args.comparison_dist,
            regression_dist=args.regression_dist, rc30_regression_dist=args.rc30_regression_dist,
            rc31_regression_dist=args.rc31_regression_dist,
            rc32_regression_dist=args.rc32_regression_dist,
        )
    except (ValueError, OSError) as error:
        parser.exit(1, f"Handoff packaging failed: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
