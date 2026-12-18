# Immutable raw evidence archive

This format preserves named evidence files, their original bytes and empty
directories. It is separate from the RC39 Site archive and from the compact
current Site assets. It does not implement Site routes or MIME responses.
Successful packing or restoration does **not** establish release acceptance.
Only archive the final successful acceptance, source checks, review PDFs/PNGs
and completed visual receipt after their own gates have passed.

The tools require Python 3.10 or later and the standard library. They make no
network requests, read no credentials and execute no archived code. Download
the committed objects separately when restoring from an immutable public Git
location, then run the reviewed `restore.py` against those local files.

## Create once after acceptance

Use a new directory outside every input. A named input may be a directory or an
individual file. The namespace becomes its exact relative restoration path.

```sh
python pack.py \
  --input acceptance-rc40-v2=/absolute/results/acceptance-rc40-v2 \
  --input source-gates-v2=/absolute/results/source-gates-v2 \
  --input review-rc40=/absolute/results/review-rc40 \
  --input visual/proof-visual-review.json=/absolute/results/proof-visual-review.json \
  --provenance /absolute/results/raw-archive-provenance.json \
  --output /absolute/results/raw-archive
```

Provenance is an optional JSON object. Record the tested source commit and the
actual acceptance/report/visual-receipt hashes there. The helper preserves that
data; the release owner remains responsible for its truth. The publication
commit cannot be embedded in its own hashed files. Record the final immutable
public URL and the manifest/publication hashes externally after publication.

Generation checks that the source files and directory inventory remain
unchanged, decodes every segment and compares its bytes with the originals.
It leaves a failure output in place for diagnosis and refuses to overwrite it.
No timestamps, absolute input paths or filesystem permissions are serialized.
The same inputs, provenance, pack limit and compression implementation produce
the same archive objects. Original file contents and paths are preserved;
modification times and permission bits are outside this format.

## Structure and identity

- `manifest.json` has kind `zugumi-raw-evidence-segment-archive`, schema 1. It
  identifies every pack and compressed file-index shard, total original bytes,
  the directory inventory and supplied provenance.
- `indexes/files-NNNN.json.gz` lists each original path, byte size, SHA-256,
  Git blob SHA-1 and ordered segments. Index shards decode to at most 1 MiB.
- `packs/pack-NNNN.bin` concatenates encoded segments and is at most
  **4,194,245 bytes**. A file larger than that limit is split into independent
  pieces. Each piece uses deterministic gzip only when smaller than its original
  bytes; otherwise it uses identity encoding. Every piece has its own decoded
  size and SHA-256. Empty files have no segments and retain their empty hashes.
- All packs and index objects have their exact size, SHA-256 and Git blob SHA-1
  in the manifest. Segments must cover their packs exactly, without overlap,
  gaps or unused bytes. Extra pack/index files are rejected.
- `restore.py` and this README are included for independent local recovery.
  `build-receipt.json` records the real packing checks; it explicitly does not
  claim release acceptance. `publication.json` supplies all upload-object
  identities except its own, whose hash belongs in the external publication
  record.

Do not concatenate a segment's compressed bytes and then decompress the whole
file. Decode each declared segment independently and append the decoded bytes
in order, as the restorer does. Both segment and complete-file hashes are
verified. Gzip trailers, excessive decoded output and trailing/extra gzip
members are rejected.

## Verify and restore with complete readback

```sh
python restore.py --archive /absolute/downloaded/raw-archive \
  --manifest-sha256 EXPECTED_MANIFEST_SHA256 \
  --output /absolute/results/raw-roundtrip \
  --compare acceptance-rc40-v2=/absolute/results/acceptance-rc40-v2 \
  --compare source-gates-v2=/absolute/results/source-gates-v2 \
  --compare review-rc40=/absolute/results/review-rc40 \
  --compare visual/proof-visual-review.json=/absolute/results/proof-visual-review.json \
  --receipt /absolute/results/raw-roundtrip.json
```

Omit `--compare` when the originals are unavailable. Omit `--output` for a
read-only integrity check; that result reports zero restored-file readbacks.
A real roundtrip uses `--output`, writes every file exclusively into a fresh
disjoint directory, then rereads every restored file and its exact inventory.
The receipt must be outside the archive, restored tree and compared originals. A failed operation
does not write a successful receipt. Empty directories and zero-byte files are
included. Source/archive symlinks, absolute paths, parent traversal and malformed
JSON indexes are rejected.

The manifest hash must come from the trusted publication record when checking
downloaded objects. Hashes inside an untrusted replacement manifest alone do
not establish the intended archive identity. This tool makes no claim about
remote HTTP status, response ranges, MIME behavior or deployed Site capacity.

## Local focused tests

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s . -p test_archive.py -v
```

The tests use small temporary inputs and an intentionally smaller pack budget.
They exercise multi-segment files, binary and compressible text, Unicode paths,
empty files/directories, deterministic output, corruption, unsafe paths and
protection against overwriting existing input or output.
