# Export the public source tree

The public GitHub repository contains the renderer, SDK sources, development
fixtures, pinned offline assets, maintained guides, and third-party notices and
corresponding sources. The recovered development repository additionally keeps
large historical SVG/PDF books and original design records. Those archives are
useful acceptance evidence, but they do not need to be copied into every public
source checkout.

`scripts/export_public_source.py` produces a source directory and a manifest
from one immutable Git commit. It uses no network access or credentials and does
not create commits, move refs, run build hooks, or publish to GitHub. A normal
public clone can export itself; the tool does not require the recovered RC27
history or the complete evidence archive.

## Produce and verify an export

Run the command from a checkout with Python 3.10 or later and Git installed.
Choose a new destination outside that checkout. Its parent directory must
already exist.

```sh
python3 scripts/export_public_source.py /tmp/zugumi-public-source --ref HEAD
python3 scripts/export_public_source.py /tmp/zugumi-public-source --verify
```

Use `--repository /path/to/zugumi` to select another local checkout. A branch or
tag passed to `--ref` is resolved once to its commit; all subsequent reads use
that immutable commit. Uncommitted edits, untracked files, and generated `dist/`
files that are not tracked in the selected commit do not enter the export.

The output contains:

| Path | Purpose |
| --- | --- |
| `source/` | The exact selected file bytes and Git executable modes. Build this directory using the normal development commands. |
| `manifest.json` | The source commit/tree, selected public Git tree, selection policy, omitted-file totals, and each file's Git blob ID, SHA-256, byte count, and mode. |

Two exports of the same commit produce identical file bytes and manifests.
Filesystem modification times are not part of this identity. The exporter does
not rewrite the README or otherwise adjust authored contents for publication.
Prepare any source-specific documentation changes in a normal commit first.

An existing destination, including an empty directory or symbolic link, is
rejected. The source checkout and Git metadata cannot be used as the destination.
Parent directory aliases are resolved before that boundary check. The exporter
stages and verifies the result, then reserves the destination name exclusively;
a directory created by another process during export is not replaced.

## What is included

Every tracked regular source file is retained except the historical `.docs/`
and `evidence/` directories. This includes all tracked `licenses/` files,
corresponding source archives, binary dependencies, fixtures, upstream integration
inputs, and maintained documentation. There is no extension-based filter that
would accidentally discard JAR, ZIP, font, or other binary source inputs.

The following evidence exceptions are explicit:

| Retained input | Reason |
| --- | --- |
| `evidence/bundle-contents.json` | Bind builds and packaging checks to their recorded assets. |
| `evidence/elk-gwt-build.json`, `evidence/elk-wrapper-rebuild.json` | Preserve the original build provenance and its stated limitations. |
| `evidence/rc8/fonts/surimono-font-demo.woff2` and `surimono-font-demo-OFL.txt` | Keep the source-test font together with its copyright and license notice. |
| `evidence/rc10/systems/editor-font.js` and `fonts-OFL.txt` | Keep the engineering editor's font data and notice together. |
| `evidence/rc28/development-chromium.json`, `development-webkit.json` | Supply the unchanged RC28 catalogue baselines for later comparisons. |
| `evidence/rc29/acceptance-retry-1/development-chromium.json`, `development-webkit.json` | Supply the exact final RC29 catalogue baselines for RC30 comparisons. Both identify the same MIT core bundle executed by the focused comparisons. |
| `evidence/rc30/acceptance-1/development-chromium.json`, `development-webkit.json` | Supply the unchanged final RC30 catalogue observations for RC31 comparisons. The older RC29 bundle remains a separate defect control for inherited RC30 repair tests. |
| `evidence/rc31/acceptance-1/development-chromium.json`, `development-webkit.json` | Supply the exact final RC31 catalogue observations for RC32 comparisons. RC30 remains the defect control for inherited padding and timeline fixes, while RC29 retains the earlier sequence, authored class-title and provider-error contracts. |
| `evidence/rc32/acceptance-2/development-chromium.json`, `development-webkit.json` | Supply the exact final RC32 catalogue observations for RC33 comparisons. RC31 remains the defect control for inherited sequence-caption and ER-branch repairs; the earlier RC30 and RC29 regression roles remain separate. |
| `evidence/rc33/acceptance-2/development-chromium.json`, `development-webkit.json` | Preserve the final RC33 catalogue used by the RC34 comparison contract. |
| `evidence/rc34/acceptance-5/development-chromium.json`, `development-webkit.json` | Preserve the final RC34 catalogue used by the RC35 comparison contract. |
| `evidence/rc28/license-mit/verification.json`, `payload-comparison.json`, `package-check.json` | Preserve the original MIT-amendment identity and verification records. |

For a package version ending in `-rc.N`, the exporter also considers these exact
files directly under `evidence/rcN/`:

- `verification.json`
- `report.json`
- `source-checks.json`
- `catalogue-comparison-chromium.json`
- `catalogue-comparison-webkit.json`
- `acceptance.json`

Each current-release receipt must be at most **200,000 bytes**. An oversized
receipt is omitted and listed with its size in the manifest. Nested files,
arbitrary JSON, Site access/deployment records, session metadata, SVGs, PNGs, and
PDFs receive no automatic exception. A stable version without `-rc.N` does not
select a current-release evidence directory. Review summary contents before
committing them: an explicit filename policy is not a content-redaction tool.

Historical measurements retain their original bytes and release identity. Their
presence does not mean that a new renderer has rerun those measurements. The
complete historical Python acceptance suite still requires the corresponding
archive inputs described in the [development guide](development.md).

### Required comparison inputs outside the source selection

A later release can require two predecessor catalogues that this source policy
does not select. A source export alone does not promote an entire historical
folder or guess which attempt succeeded. The maintained
[public handoff packager](public-handoff.md) reads the exact predecessor paths
and SHA-256 pins from the selected release contract and includes those two files
as separate comparison inputs when needed.

The callable `committed_catalogues` helper reads their immutable Git blobs and
checks the release, core, browser, strict-environment flag, size and checksums.
It does not change `RETAINED_EVIDENCE`, `PUBLIC-SOURCE.json`, or the selected
`publicTree`. A continuation's `catalogueInputs` records whether each file was
already in that source selection. Both comparison inputs remain covered by the
continuation's complete file manifest and checksum list. Unrelated records,
other attempts and local uncommitted files receive no exception.

## What verification guarantees

The exporter reads Git objects rather than the working tree and recomputes every
blob ID while copying. It preserves raw bytes, including line endings, and
regular-file/executable modes. It independently constructs the selected Git
tree using Git's directory ordering rules. The manifest identifies this
`publicTree` separately from the complete `sourceTree`, which can include
excluded history and evidence.

After writing, verification checks the exact file inventory, Git blob IDs,
SHA-256 values, sizes, executable modes, and the selected tree hash. The ELK,
EMF, Xtext, and Xtend source archives referenced by the tracked inventories must
exist and match their pinned SHA-256 values. Retained font fixtures must have
their paired notice files. Missing or modified corresponding sources fail the
export before publication.

Selected symbolic links and submodules are rejected instead of silently
dereferenced or omitted. Unsafe paths and names that collide under common
case-insensitive or Unicode-normalizing filesystems are rejected. This version
supports SHA-1 Git repositories, matching the current GitHub repository.

`--verify` checks an existing export's internal consistency without modifying
it. A checksum manifest is not an independent signature of authorship; compare
its source commit and public tree with a trusted release or publication record
when receiving an export from another party.

## Publish and preserve history

Upload or commit only the contents of `source/`; keep `manifest.json` as the
publication receipt. A GitHub tree whose SHA matches `publicTree` contains the
same paths, modes, and file bytes. The exporter does not assume a particular
authentication or upload method.

The initial public repository was imported through the GitHub API. Its commit
identifiers differ from the recovered development commits because the public
tree omits large historical inputs and has a separate publication history.
Subsequent public commits retain the corresponding recovered commit identifier
in their messages where applicable. Do not force-push the recovered repository
over this public history. The full-history handoff remains the restoration path
for the original commits and archival evidence.

The focused exporter checks can run in either checkout without browser or
historical evidence inputs:

```sh
python3 -m unittest discover -s tests -p test_public_source_export.py
```
