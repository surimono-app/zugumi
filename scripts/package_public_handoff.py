"""Package an immutable continuation from the maintained public history.

This command does not claim to recover the original pre-public Git history.
It preserves the actual public refs and supplies source, audited assets, all
exact regression distributions, runtime and complete browser evidence.
Run only after acceptance is complete and intended source changes are committed.
"""

import argparse
from dataclasses import replace
from hashlib import sha1, sha256
import importlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import quote

import export_public_source as public_source
import package_oss_handoff as archive_tools
import reproduce_rc35 as release
from reproduce_rc28 import ROOT, digest
from verify_frozen_acceptance import (
    inventory, local_inputs, regular_directory, regular_file, require, verify_acceptance,
)


EVIDENCE_PATH = "evidence/rc35/acceptance-final"
CATALOGUE_PATH = "evidence/rc34/acceptance-5"
RELEASE_MODULES = {"rc35": "reproduce_rc35", "rc36": "reproduce_rc36", "rc37": "reproduce_rc37",
                   "rc38": "reproduce_rc38", "rc39": "reproduce_rc39"}


def pinned_baselines(release=release):
    return {"previous": release.BASELINE_CORE, **release.HISTORICAL_CORES}


def release_paths(release=release):
    name = release.VERSION.removeprefix("0.1.0-").replace("rc.", "rc", 1)
    return "evidence/" + name + "/acceptance-final", getattr(release, "CATALOGUE_PATH", CATALOGUE_PATH)


def release_module(version):
    for name, module in RELEASE_MODULES.items():
        if version in (name, "0.1.0-rc." + name[2:]):
            return importlib.import_module(module)
    raise ValueError("No continuation contract is registered for " + str(version))


def regression_roles():
    """Expose only historical controls declared by registered release contracts."""
    roles = {role for name in RELEASE_MODULES for role in release_module(name).HISTORICAL_CORES}
    require(all(role.startswith("rc") and role[2:].isdigit() for role in roles),
            "Registered regression roles must identify exact release candidates")
    return tuple(sorted(roles, key=lambda role: int(role[2:]), reverse=True))


def catalogue_entries(repository, head, receipt, public_files, release=release):
    """Bind required comparison data to Git independently of the source allowlist."""
    _, directory = release_paths(release)
    records = public_source.committed_catalogues(repository, head, directory=directory,
        version=release.BASELINE_VERSION, core_sha256=release.BASELINE_CORE,
        sha256_by_engine=release.CATALOGUE_SHA256)
    entries = []
    for name, row in records.items():
        require(receipt["inputSHA256"].get("catalogueBaseline-" + row["browser"]) == row["sha256"],
                "The predecessor catalogue pin differs from acceptance: " + name)
        selected = name in public_files
        if selected:
            require(all(public_files[name].get(key) == row[key] for key in ("mode", "gitBlob", "bytes", "sha256")),
                    "The selected source catalogue differs from its committed Git blob: " + name)
        else:
            entries.append(archive_tools.Entry(name, int(row["mode"], 8), row["bytes"],
                "pinned-predecessor-catalogue", oid=row["gitBlob"], expected_sha256=row["sha256"]))
        row["sourceSelectionMember"] = selected
    return entries, records


def verify_catalogue_inputs(directory, *, repository, head, receipt, public_files, records, release=release):
    """Rebind restored catalogue bytes to the public Git history and frozen pins."""
    directory = regular_directory(directory)
    _, expected = catalogue_entries(repository, head, receipt, public_files, release=release)
    require(records == expected, "The restored catalogue provenance differs from its committed Git inputs")
    for name, row in expected.items():
        path = regular_file(directory / name)
        require(path.stat().st_size == row["bytes"] and digest(path) == row["sha256"]
                and bool(path.stat().st_mode & 0o111) == (row["mode"] == "100755"),
                "The restored catalogue bytes or mode differ from their committed Git input: " + name)
    return expected


def continuation_document_entries(repository, head, public_files, release=release):
    """Include the release's required human handoff without widening source export.

    Documents are separate committed inputs, not new browser evidence. Read their
    immutable blobs so an untracked note cannot silently replace a missing handoff.
    """
    contract = getattr(release, "HANDOFF_DOCUMENTS", {})
    require(isinstance(contract, dict), "Continuation documents require a path mapping")
    if not contract:
        return [], {}
    require(all(isinstance(destination, str) and isinstance(source, str)
                for destination, source in contract.items()), "Continuation document paths must be strings")
    require(isinstance(head, str) and len(head) == 40 and all(char in "0123456789abcdef" for char in head),
            "Continuation documents require an immutable Git commit")
    resolved = public_source.git(repository, "rev-parse", "--verify", "--end-of-options", head + "^{commit}").decode().strip()
    require(resolved == head, "Continuation documents require the exact committed source identity")
    tracked = {entry.path: (entry, kind) for entry, kind in public_source.entries_at(repository, head)}
    entries, records = [], {}
    for destination, source in sorted(contract.items()):
        public_source.safe_path(destination)
        public_source.safe_path(source)
        require(destination.startswith("delivery/") and destination.endswith(".md") and source.endswith(".md"),
                "Continuation documents must be Markdown files delivered under delivery/")
        require(destination not in public_files, "Continuation document conflicts with selected source: " + destination)
        require(source in tracked, "Required continuation document is absent from the committed Git tree: " + source)
        entry, kind = tracked[source]
        require(kind == "blob" and entry.mode in ("100644", "100755"),
                "Continuation document must be a regular committed Markdown file: " + source)
        data = public_source.git(repository, "cat-file", "blob", entry.oid)
        blob = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(len(data) == entry.size and blob == entry.oid,
                "Committed continuation document identity differs: " + source)
        try:
            markdown = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("Continuation document must be UTF-8 Markdown: " + source) from error
        require(markdown.strip() and "\0" not in markdown,
                "Continuation document must be non-empty Markdown text: " + source)
        record = dict(sourcePath=source, sourceCommit=head, gitBlob=entry.oid, mode=entry.mode,
                      bytes=entry.size, sha256=sha256(data).hexdigest(), sourceSelectionMember=source in public_files)
        if source in public_files:
            require(all(public_files[source].get(key) == record[key]
                        for key in ("mode", "gitBlob", "bytes", "sha256")),
                    "Continuation document differs from its selected source: " + source)
        records[destination] = record
        entries.append(archive_tools.Entry(destination, int(entry.mode, 8), entry.size,
            "committed-continuation-document", oid=entry.oid, expected_sha256=record["sha256"]))
    return entries, records


def verify_continuation_documents(directory, *, repository, head, public_files, records, release=release):
    """Rebind restored follow-up documents to their declared committed inputs."""
    directory = regular_directory(directory)
    _, expected = continuation_document_entries(repository, head, public_files, release=release)
    require(records == expected, "The restored continuation document provenance differs from committed inputs")
    for name, row in expected.items():
        path = regular_file(directory / name)
        require(path.stat().st_size == row["bytes"] and digest(path) == row["sha256"]
                and bool(path.stat().st_mode & 0o111) == (row["mode"] == "100755"),
                "The restored continuation document bytes or mode differ from committed inputs: " + name)
    return expected


def frozen_entries(directory, prefix, origin):
    identities = inventory(directory)
    entries = archive_tools.file_entries(directory, prefix, origin)
    return [replace(entry, expected_sha256=identities[entry.path.relative_to(directory).as_posix()])
            for entry in entries]


def baseline_entries(distributions, receipt, release=release):
    require(set(distributions) == set(pinned_baselines(release)), "All exact baseline distributions are required")
    entries, records = [], {}
    for role, expected in pinned_baselines(release).items():
        directory = regular_directory(distributions[role])
        hashes = inventory(directory)
        require(hashes.get("zugumi.js") == expected, "The exact pinned baseline is required: " + role)
        prefix = "baseline-" + role + "/"
        frozen = {name[len(prefix):]: checksum for name, checksum in receipt["inputSHA256"].items()
                  if name.startswith(prefix)}
        require({name: checksum for name, checksum in hashes.items() if name.endswith(".js")} == frozen,
                "Baseline asset inventory differs from acceptance: " + role)
        name = "rc" + release.BASELINE_VERSION.rsplit(".", 1)[-1] if role == "previous" else role
        destination = "baselines/" + name + "/dist"
        entries.extend(frozen_entries(directory, destination, name + "-baseline"))
        records[name] = dict(version="0.1.0-rc." + name[2:], coreSHA256=expected,
                             distributionPath=destination, files=len(hashes))
    return entries, records


def current_distribution_entries(repository, head, receipt):
    entries = archive_tools.distribution_entries(repository, head)
    audited = archive_tools.committed_json(repository, head, "evidence/bundle-contents.json")["files"]
    for entry in entries:
        relative = entry.name.removeprefix("dist/")
        require(relative in audited or (relative.startswith("types/") and relative.endswith(".d.ts")),
                "Distribution contains an unaudited non-declaration file: " + relative)
        if relative in audited:
            require(audited[relative].get("sha256") == receipt["inputSHA256"].get(entry.name),
                    "Distribution was not part of acceptance: " + relative)
    # Type declarations have no browser execution claim; their delivered bytes
    # are fixed here and included individually in the continuation manifest.
    return [replace(entry, expected_sha256=digest(entry.path)) for entry in entries]


def history_guide(state, continuation_name):
    return f"""# Restore the maintained public Git history

This archive contains every advertised ref and HEAD from the maintained public
repository. The original recovered RC27 development-history archive was not
available for this continuation and is not included or reconstructed here.
The included Git history starts wherever the public repository actually starts.
Local configuration, credentials, dependencies and uncommitted files are excluded.

Expected HEAD: `{state['head']}`

Expected HEAD tree: `{state['tree']}`

From the extracted archive directory:

```sh
sha256sum -c SHA256SUMS.txt
git clone --mirror zugumi.git.bundle zugumi.git
git -C zugumi.git bundle verify ../zugumi.git.bundle
git -C zugumi.git fsck --full
git -C zugumi.git rev-parse HEAD^{{tree}}
git clone zugumi.git zugumi
git -C zugumi checkout --detach {state['head']}
```

On macOS, use `shasum -a 256 -c SHA256SUMS.txt`. Compare the tree output with
the value above. `MANIFEST.json` records all preserved refs. The companion
`{continuation_name}` contains the source snapshot, build and exact comparison
inputs needed for another browser acceptance run.
"""


def continuation_guide(state, history_name, runtime_name, release=release, documents=None):
    evidence_path, catalogue_path = release_paths(release)
    name = release.VERSION.removeprefix("0.1.0-").replace("rc.", "rc", 1)
    previous = "rc" + release.BASELINE_VERSION.rsplit(".", 1)[-1]
    controls = "/".join((previous.upper(), *(role[2:] for role in release.HISTORICAL_CORES)))
    baseline_arguments = "\n".join(
        f"  --{role}-regression-dist baselines/{role}/dist " + chr(92)
        for role in release.HISTORICAL_CORES)
    document_guide = ""
    if documents:
        labels = {"delivery/NEXT-STEPS.md": "Next implementation steps",
                  "delivery/REMAINING-LIMITS.md": "Remaining layout limits"}
        links = "\n".join(f"- [{labels.get(name, quote(name))}]({quote(name, safe='/')})"
                          for name in sorted(documents))
        document_guide = ("\n## Continue from the recorded open work\n\n" + links + "\n\n"
            "These documents describe follow-up work and known limits; they are not additional browser\n"
            "acceptance results. `HANDOFF.json` records each document's source path, commit and Git blob.\n"
            "Their bytes are preserved even when the source-export policy excludes the original path.\n")
    return f"""# Continue development from Zugumi {release.VERSION}

This kit contains the maintained public source at `{state['head']}`, current
audited JavaScript, type declarations, all {len(pinned_baselines(release))} pinned {controls}
comparison distributions, the delivered runtime and complete saved {name.upper()} browser
evidence. `PUBLIC-SOURCE.json` identifies the immutable source selection and Git
tree; `HANDOFF.json` and `SHA256SUMS.txt` bind every delivered file.
The two required predecessor catalogues retain their original paths. When the
source-export policy excludes them, they are supplied as separate comparison
inputs, not added to the selected source tree. `catalogueInputs` in `HANDOFF.json`
binds their release, browser, Git blob, size, mode and acceptance SHA-256.

The companion `{history_name}` preserves the actual public repository history.
It does not contain or claim to reconstruct the unavailable original recovered
RC27 development history. Existing historical catalogues are comparison inputs,
not new test execution. The saved {name.upper()} acceptance is separate from any new run.

## Verify and reproduce

From this extracted directory, verify the checksums before using the files:

```sh
sha256sum -c SHA256SUMS.txt
bun install --frozen-lockfile
python scripts/reproduce_{name}.py \\
  --previous-dist baselines/{previous}/dist \\
{baseline_arguments}
  --runtime delivery/{runtime_name} \\
  --output evidence/{name}/new-acceptance
```

On macOS, replace the checksum command with `shasum -a 256 -c SHA256SUMS.txt`.
Install the versions and fonts in `scripts/browser-lock.json` as described in
`docs/development.md`; browser dependencies are not included. Use normal Python
execution with assertions enabled, and always choose a new output directory.
The previous catalogues default to `{catalogue_path}`. The retained final run
is `{evidence_path}/acceptance.json`; it must not be overwritten.

Changes to source require a new build, bundle audit, runtime archive and browser
acceptance. Consult `docs/development.md` for those commands. Browser rendering
evidence does not establish macOS WKWebView or physical-printer acceptance.
""" + document_guide


def create_public_handoff(output, *, repository=ROOT, acceptance, runtime, distributions, release=release):
    evidence_path, catalogue_path = release_paths(release)
    release_name = release.VERSION.removeprefix("0.1.0-").replace("rc.", "rc", 1)
    repository = regular_directory(repository)
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(),
            "Choose a new delivery directory; previous handoffs are never overwritten")
    parent = regular_directory(output.parent)
    output = parent / output.name
    acceptance = regular_directory(acceptance)
    distributions = {role: regular_directory(path) for role, path in distributions.items()}
    for directory in (repository, acceptance, *distributions.values()):
        require(not output.is_relative_to(directory),
                "Delivery must be outside the source checkout, accepted evidence and baseline directories")
    state = archive_tools.snapshot(repository)
    package = archive_tools.committed_json(repository, state["head"], "package.json")
    require(package.get("version") == release.VERSION, "The continuation contract and source release differ")
    runtime = regular_file(Path(runtime).absolute())
    receipt = verify_acceptance(acceptance, repository, release=release)
    require(digest(runtime) == receipt["runtimeArchiveSHA256"], "Runtime differs from the accepted archive")
    baseline_files, baselines = baseline_entries(distributions, receipt, release=release)
    distribution = current_distribution_entries(repository, state["head"], receipt)
    evidence_files = frozen_entries(acceptance, evidence_path, release_name + "-browser-evidence")
    evidence_sha = digest(acceptance / "acceptance.json")
    runtime_name = "zugumi-" + release.VERSION + "-runtime.zip"
    runtime_entry = archive_tools.Entry("delivery/" + runtime_name, 0o100644, runtime.stat().st_size,
                                       "accepted-runtime", path=runtime, expected_sha256=digest(runtime))
    history_name = "zugumi-" + release.VERSION + "-public-history.zip"
    continuation_name = "zugumi-" + release.VERSION + "-continuation.zip"
    with tempfile.TemporaryDirectory(prefix=".zugumi-public-handoff-", dir=parent) as temporary:
        staging = Path(temporary)
        exported = public_source.export_public_source(staging / "public-source", repository=repository,
                                                      ref=state["head"])
        public_files = exported["files"]
        # Every tested local source must exist in the immutable public selection.
        for name, path in local_inputs(repository, release=release).items():
            if name.startswith("dist/"):
                continue
            actual = path.relative_to(repository).as_posix()
            require(actual in public_files and public_files[actual]["sha256"] == receipt["inputSHA256"][name],
                    "Accepted source is absent from the committed public tree: " + actual)
        catalogue_files, catalogue_inputs = catalogue_entries(
            repository, state["head"], receipt, public_files, release=release)
        document_files, document_inputs = continuation_document_entries(
            repository, state["head"], public_files, release=release)
        catalogues = {name: row["sha256"] for name, row in catalogue_inputs.items()}
        source_files = [archive_tools.Entry(name, int(row["mode"], 8), row["bytes"], "public-git-source",
                                           oid=row["gitBlob"], expected_sha256=row["sha256"])
                        for name, row in public_files.items()]
        bundle = staging / "zugumi.git.bundle"
        archive_tools.create_bundle(repository, bundle, state, staging)
        bundle_sha = digest(bundle)
        history = dict(schema=1, kind="public-git-history", version=release.VERSION, git=state,
                       originalRecoveredHistoryIncluded=False, bundleSHA256=bundle_sha)
        history_archive = staging / history_name
        history_result = archive_tools.write_archive(repository, history_archive, [
            archive_tools.Entry(bundle.name, 0o100644, bundle.stat().st_size, "public-git-history",
                                path=bundle, expected_sha256=bundle_sha),
            archive_tools.text_entry("RESTORE.md", history_guide(state, continuation_name)),
        ], "MANIFEST.json", history)
        manifest = dict(
            schema=1, kind="public-source-continuation", version=release.VERSION, git=state,
            publicTree=exported["publicTree"], originalRecoveredHistoryIncluded=False,
            publicHistoryArchive=history_result, baselines=baselines, catalogueSHA256=catalogues,
            catalogueInputs=catalogue_inputs,
            **({"continuationDocuments": document_inputs} if document_inputs else {}),
            runtime=dict(path=runtime_entry.name, sha256=runtime_entry.expected_sha256, bytes=runtime_entry.size),
            acceptance=dict(path=evidence_path + "/acceptance.json", sha256=evidence_sha,
                            coreSHA256=receipt["coreSHA256"], completeAcceptance=True,
                            stages=len(receipt["steps"]), files=len(evidence_files),
                            sourceCommit=receipt.get("sourceCommit"),
                            macosWKWebViewChecked=False, physicalPrinterChecked=False),
        )
        continuation = staging / continuation_name
        continuation_result = archive_tools.write_archive(repository, continuation, [
            *source_files, *distribution, *baseline_files, *catalogue_files, *document_files, *evidence_files, runtime_entry,
            archive_tools.text_entry("PUBLIC-SOURCE.json", archive_tools.json_bytes(exported)),
            archive_tools.text_entry("HANDOFF.md", continuation_guide(state, history_name, runtime_name,
                                                                    release=release, documents=document_inputs)),
        ], "HANDOFF.json", manifest)
        require(archive_tools.snapshot(repository) == state, "Public Git state changed during packaging")
        require(digest(runtime) == runtime_entry.expected_sha256, "Runtime changed during packaging")
        verify_acceptance(acceptance, repository, release=release)
        final_baselines, _ = baseline_entries(distributions, receipt, release=release)
        final_distribution = current_distribution_entries(repository, state["head"], receipt)
        for initial, final in ((baseline_files, final_baselines), (distribution, final_distribution)):
            require({entry.name: entry.expected_sha256 for entry in initial}
                    == {entry.name: entry.expected_sha256 for entry in final},
                    "Distribution inventory or bytes changed during packaging")
        completed = staging / "completed"
        completed.mkdir()
        for path in (history_archive, continuation):
            os.replace(path, completed / path.name)
        result = dict(version=release.VERSION, git=state, publicTree=exported["publicTree"],
                      originalRecoveredHistoryIncluded=False, archives=[history_result, continuation_result])
        (completed / "DELIVERY.json").write_bytes(archive_tools.json_bytes(result))
        (completed / "SHA256SUMS.txt").write_text("".join(
            f"{digest(path)}  {path.name}\n" for path in sorted(completed.iterdir())
        ))
        # Reserve only after every input and generated archive has been verified.
        output.mkdir()
        try:
            os.replace(completed, output)
        except OSError:
            output.rmdir()
            raise
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New delivery directory outside the source checkout")
    parser.add_argument("--repository", type=Path, default=ROOT)
    parser.add_argument("--release", choices=tuple(RELEASE_MODULES), help="Defaults to the source package version")
    parser.add_argument("--acceptance", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    roles = regression_roles()
    for role in roles:
        parser.add_argument("--" + role + "-regression-dist", type=Path)
    args = parser.parse_args()
    try:
        selected = release_module(args.release or json.loads((args.repository / "package.json").read_text())["version"])
        distributions = {"previous": args.previous_dist}
        for role in roles:
            value = getattr(args, role + "_regression_dist")
            require((value is not None) == (role in selected.HISTORICAL_CORES),
                    "Supply exactly the required regression distributions; mismatch: " + role)
            if value is not None:
                distributions[role] = value
        result = create_public_handoff(args.output, repository=args.repository, acceptance=args.acceptance,
                                       runtime=args.runtime, distributions=distributions, release=selected)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, "Public continuation packaging failed: " + str(error) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
