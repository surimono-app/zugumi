# Package a reproducible public handoff

A continuation must contain the exact comparison inputs required by its release,
even when the public source-export policy excludes their historical evidence
directory. The maintained packager now supplies the two pinned predecessor
catalogues from their committed Git blobs. It preserves the selected source
tree and records the additional comparison data separately.

The same packaging path supports a normal checkout and a detached linked
worktree. Its history bundle contains the captured Git refs and that checkout's
own HEAD. Linked-worktree pseudo-refs are not added to the history manifest.

Use the [RC41 evidence index](../evidence/rc41/README.md) to find the exact
source, browser checks, proofs, original files and their verification receipts.
The [RC41 reproduction procedure](rc41-acceptance.md) requires the original
historical distributions and three RC40 checkpoints. Keep the immutable
asset ZIP unchanged. Normal development records commits, measurements and
remaining work in Git. Produce a distribution kit only for a requested delivery.

The archive instructions below describe the older RC39 kit. Its options,
filenames and acceptance contract apply to that release.

## Required inputs

Use a complete, committed checkout of the intended public source. A shallow or
partial clone, dirty tracked source, changed acceptance input, unsupported release
contract, or existing output directory is rejected. The source and bundle
restore checks preserve the actual maintained history; they do not reconstruct
an unavailable original development-history archive.

The current distribution must match the committed build audit. Supply a complete
frozen acceptance run, the runtime used by that run, and every distribution named
by the registered release contract. Historical controls keep their own exact
baseline versions. For RC39 this means the final RC38 build plus RC37 through
RC29: ten distributions in total.

Each predecessor catalogue must exist in the selected Git commit at the path
declared by the release contract. Its SHA-256, version, core, browser identity and
strict-environment flag must match the frozen acceptance. An untracked or modified
local file cannot replace a missing or different committed record.

## Create the archives

Choose a new output directory outside the source, accepted evidence and baseline
directories. Its parent must already exist. For example, from an accepted RC39
checkout with the comparison inputs at the paths shown:

```sh
python3 scripts/package_public_handoff.py /path/to/new-delivery \
  --repository . \
  --release rc39 \
  --acceptance evidence/rc39/acceptance-final \
  --runtime /path/to/zugumi-0.1.0-rc.39-runtime.zip \
  --previous-dist /path/to/rc38/dist \
  --rc37-regression-dist /path/to/rc37/dist \
  --rc36-regression-dist /path/to/rc36/dist \
  --rc35-regression-dist /path/to/rc35/dist \
  --rc34-regression-dist /path/to/rc34/dist \
  --rc33-regression-dist /path/to/rc33/dist \
  --rc32-regression-dist /path/to/rc32/dist \
  --rc31-regression-dist /path/to/rc31/dist \
  --rc30-regression-dist /path/to/rc30/dist \
  --rc29-regression-dist /path/to/rc29/dist
```

The acceptance directory can have any new run name; the example uses
`acceptance-final`. Packaging does not rename or modify its inputs. The archived
copy is placed at the release's documented `acceptance-final` path.

The output contains a public-history ZIP, a continuation ZIP, `DELIVERY.json` and
an outer `SHA256SUMS.txt`. Both ZIPs contain their own complete checksum lists.
Generate or extract each archive into its own directory so its checksum list
does not replace the outer list. Packaging verifies every immutable input again
before installing the completed output directory.

## Source tree and comparison data

`PUBLIC-SOURCE.json` describes exactly the normal source-export selection and its
Git tree. The packager does not change that selection to make a release pass.
`HANDOFF.json` has a separate `catalogueInputs` map for the two predecessor records.
Each entry identifies its source commit, Git blob, mode, byte count, SHA-256,
release, browser and `sourceSelectionMember` flag.

If the source selection already contains a required catalogue, it is verified
and included once. Otherwise, it is added at its original path as a
`pinned-predecessor-catalogue` entry. Other files in the same folder are not
included by this rule. `catalogueSHA256` remains available for consumers of the
existing handoff schema.

## Required continuation notes

RC39 also requires two committed Markdown documents. The archive includes
`docs/next-steps.md` at `delivery/NEXT-STEPS.md` and the accepted
`evidence/rc39/remaining-layout-limits.md` at `delivery/REMAINING-LIMITS.md`.
These aliases contain the exact committed bytes. Their original source path,
commit, Git blob, mode, size, SHA-256 and source-selection membership appear in
`HANDOFF.json` under `continuationDocuments`. Adding these documents does not
change the public source-export selection.

A missing, empty, untracked, modified or symlinked required document fails
packaging. A destination collision also fails. The handoff index links the
notes only after they have been copied and verified. During a cold restore,
`package_public_handoff.verify_continuation_documents` recomputes their
provenance from the restored Git commit and checks the extracted bytes. This
prevents a continuation from referring to a next-work note that was never
included in the archive.

## Verify a restored continuation

First verify the ZIP checksums, restore the public-history bundle as described in
its `RESTORE.md`, and compare the restored HEAD, tree and refs with the trusted
publication record. Run the shared frozen-acceptance reader against the extracted
continuation using the explicitly selected release module. This verifies saved
evidence; it does not rerun the browsers.

For a programmatic cold-restoration check,
`package_public_handoff.verify_catalogue_inputs` takes the extracted directory,
restored Git repository and immutable HEAD, frozen acceptance receipt, verified
`PUBLIC-SOURCE.json` file map, `HANDOFF.json` catalogue records, and release module.
It recomputes the expected provenance from Git and the release's pins, then checks
the restored file bytes and modes. A forged manifest, substituted file, missing
browser record, or false source-selection membership fails this check.

The source export, complete acceptance, runtime and all baseline inventories
remain separate required checks. A matching catalogue alone does not establish
that the rest of a continuation is complete.

## Focused maintenance checks

The packaging regressions use small fictional Git repositories and schema
fixtures. They need no browser execution or historical evidence archive:

```sh
PYTHONPATH=tests python3 -m unittest \
  test_handoff_catalogues test_public_bundle_refs test_package_public_handoff
```

These checks exercise excluded-but-pinned predecessor records, source selection
preservation, cold-restoration substitutions, linked-worktree history refs,
unchanged inputs, and failure without overwriting an existing delivery.
