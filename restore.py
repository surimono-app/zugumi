"""Verify and restore a local immutable raw-evidence archive using the stdlib."""

import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path, PurePosixPath
import re
import zlib

KIND = "zugumi-raw-evidence-segment-archive"
INDEX_KIND = "zugumi-raw-evidence-file-index"
MAX_PACK = 4_194_245
INDEX_LIMIT = 1_048_576
HASH = re.compile(r"[0-9a-f]{64}")
GIT_HASH = re.compile(r"[0-9a-f]{40}")


def require(value, message):
    if not value:
        raise ValueError(message)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def safe_name(value):
    require(isinstance(value, str) and value and "\\" not in value
            and not any(ord(char) < 32 or ord(char) == 127 for char in value)
            and not re.match(r"^[A-Za-z]:", value), "Unsafe archive path")
    path = PurePosixPath(value)
    require(path.parts and not path.is_absolute() and str(path) == value
            and all(part not in ("", ".", "..") for part in path.parts), "Unsafe archive path")
    return value


def regular_path(path, *, directory=False):
    path = Path(path).absolute()
    require(not path.is_symlink() and all(not parent.is_symlink() for parent in path.parents),
            "Symbolic links are not archive inputs")
    require(path.is_dir() if directory else path.is_file(), "Missing or nonregular archive input: " + str(path))
    return path.resolve()


def identity(path):
    path = regular_path(path)
    size = path.stat().st_size
    digest, git = sha256(), sha1(b"blob " + str(size).encode() + b"\0")
    observed = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1_048_576), b""):
            observed += len(chunk)
            digest.update(chunk)
            git.update(chunk)
    require(observed == size, "File changed while hashing")
    return dict(bytes=size, sha256=digest.hexdigest(), gitBlobSHA1=git.hexdigest())


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result
    def constant(_value):
        raise ValueError("Nonfinite JSON value")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def inflate(raw, size):
    require(integer(size), "Invalid decoded size")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        decoded = decoder.decompress(raw, size + 1)
    except zlib.error as error:
        raise ValueError("Invalid gzip segment") from error
    require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
            and len(decoded) == size, "Gzip size, trailer or member boundary differs")
    return decoded


def input_inventory(inputs):
    files, directories = {}, set()
    for namespace, supplied in sorted(inputs.items()):
        safe_name(namespace)
        source = Path(supplied).absolute()
        source = regular_path(source, directory=source.is_dir())
        members = [source] if source.is_file() else [source, *sorted(source.rglob("*"))]
        for path in members:
            require(not path.is_symlink(), "Symbolic link in evidence source")
            name = namespace if path == source else namespace + "/" + path.relative_to(source).as_posix()
            safe_name(name)
            if path.is_dir():
                require(name not in files, "Conflicting evidence input paths")
                directories.add(name)
            else:
                regular_path(path)
                require(name not in files and name not in directories, "Duplicate evidence file path")
                files[name] = path
            directories.update(str(parent) for parent in PurePosixPath(name).parents if str(parent) != ".")
    require(not set(files) & directories, "An evidence file is also a directory")
    return files, directories


def mappings(values):
    result = {}
    for value in values:
        require("=" in value, "Inputs use NAME=PATH")
        name, path = value.split("=", 1)
        safe_name(name)
        require(name not in result and path, "Duplicate or empty evidence input")
        result[name] = Path(path)
    return result


def _checked_object(archive, name, expected):
    safe_name(name)
    require(isinstance(expected, dict) and integer(expected.get("bytes"))
            and isinstance(expected.get("sha256"), str) and HASH.fullmatch(expected["sha256"])
            and isinstance(expected.get("gitBlobSHA1"), str) and GIT_HASH.fullmatch(expected["gitBlobSHA1"]),
            "Incomplete archive object identity")
    path = regular_path(archive / name)
    require(identity(path) == {key: expected[key] for key in ("bytes", "sha256", "gitBlobSHA1")},
            "Archive object bytes differ: " + name)
    return path


def load_archive(archive, expected_manifest=None):
    archive = regular_path(archive, directory=True)
    manifest_path = regular_path(archive / "manifest.json")
    manifest_hash = identity(manifest_path)["sha256"]
    require(expected_manifest is None or manifest_hash == expected_manifest, "Manifest hash differs from immutable identity")
    manifest = parse_json(manifest_path.read_bytes())
    require(isinstance(manifest, dict) and set(manifest) == {
        "kind", "schemaVersion", "maximumPackBytes", "fileCount", "originalBytes", "directories",
        "indexes", "packs", "provenance"} and manifest["kind"] == KIND and type(manifest["schemaVersion"]) is int
        and manifest["schemaVersion"] == 1 and integer(manifest["maximumPackBytes"], 1)
        and manifest["maximumPackBytes"] <= MAX_PACK and isinstance(manifest["provenance"], dict),
        "Unsupported raw-evidence archive manifest")
    for field in ("fileCount", "originalBytes"):
        require(integer(manifest[field]), "Invalid archive total")
    directories = manifest["directories"]
    require(isinstance(directories, list) and all(isinstance(name, str) for name in directories)
            and directories == sorted(set(directories)), "Invalid directory inventory")
    for name in directories:
        safe_name(name)
    files, objects = {}, {"manifest.json": identity(manifest_path)}
    require(isinstance(manifest["indexes"], dict) and isinstance(manifest["packs"], dict), "Missing archive indexes or packs")
    for name, record in sorted(manifest["indexes"].items()):
        require(re.fullmatch(r"indexes/files-\d{4,}\.json\.gz", name)
                and isinstance(record, dict) and set(record) == {"bytes", "sha256", "gitBlobSHA1", "decodedBytes", "fileCount"}
                and integer(record["decodedBytes"], 1) and record["decodedBytes"] <= INDEX_LIMIT
                and integer(record["fileCount"], 1) and 0 < record["bytes"] <= MAX_PACK, "Invalid file-index declaration")
        path = _checked_object(archive, name, record)
        shard = parse_json(inflate(path.read_bytes(), record["decodedBytes"]))
        require(isinstance(shard, dict) and set(shard) == {"kind", "schemaVersion", "files"}
                and shard["kind"] == INDEX_KIND and type(shard["schemaVersion"]) is int and shard["schemaVersion"] == 1
                and isinstance(shard["files"], dict) and len(shard["files"]) == record["fileCount"], "Invalid file index")
        for original, entry in shard["files"].items():
            safe_name(original)
            require(original not in files and original not in directories, "Duplicate file or directory identity")
            require(isinstance(entry, dict) and set(entry) == {"bytes", "sha256", "gitBlobSHA1", "segments"}
                    and integer(entry["bytes"]) and isinstance(entry["sha256"], str) and HASH.fullmatch(entry["sha256"])
                    and isinstance(entry["gitBlobSHA1"], str) and GIT_HASH.fullmatch(entry["gitBlobSHA1"])
                    and isinstance(entry["segments"], list), "Invalid original file identity")
            files[original] = entry
        objects[name] = identity(path)
    spans = {name: [] for name in manifest["packs"]}
    for name, record in manifest["packs"].items():
        require(re.fullmatch(r"packs/pack-\d{4,}\.bin", name)
                and isinstance(record, dict) and set(record) == {"bytes", "sha256", "gitBlobSHA1"}
                and integer(record["bytes"], 1) and record["bytes"] <= manifest["maximumPackBytes"], "Invalid pack declaration")
        objects[name] = identity(_checked_object(archive, name, record))
    for name, entry in files.items():
        require(all(str(parent) == "." or str(parent) in directories for parent in PurePosixPath(name).parents),
                "Missing original parent directory")
        decoded = 0
        for segment in entry["segments"]:
            require(isinstance(segment, dict) and set(segment) == {"pack", "offset", "bytes", "decodedBytes", "codec", "sha256"}
                    and segment.get("pack") in spans and integer(segment.get("offset"))
                    and integer(segment.get("bytes"), 1) and integer(segment.get("decodedBytes"), 1)
                    and segment["decodedBytes"] <= min(INDEX_LIMIT, manifest["maximumPackBytes"])
                    and segment.get("codec") in ("identity", "gzip")
                    and isinstance(segment.get("sha256"), str) and HASH.fullmatch(segment["sha256"]), "Invalid evidence segment")
            require(segment["codec"] != "identity" or segment["bytes"] == segment["decodedBytes"], "Identity segment size differs")
            spans[segment["pack"]].append((segment["offset"], segment["bytes"]))
            decoded += segment["decodedBytes"]
        require(decoded == entry["bytes"], "Original file segment total differs")
    for name, values in spans.items():
        offset = 0
        for start, size in sorted(values):
            require(start == offset, "Pack segments overlap or leave unused bytes")
            offset += size
        require(offset == manifest["packs"][name]["bytes"], "Pack coverage differs")
    for folder, wanted in (("packs", set(manifest["packs"])), ("indexes", set(manifest["indexes"]))):
        actual = set()
        for path in (archive / folder).rglob("*") if (archive / folder).exists() else ():
            require(not path.is_symlink(), "Symbolic link in archive objects")
            require(path.is_file() or path.is_dir(), "Nonregular archive object")
            if path.is_file(): actual.add(path.relative_to(archive).as_posix())
        require(actual == wanted, "Archive object inventory differs")
    require(len(files) == manifest["fileCount"] and sum(row["bytes"] for row in files.values()) == manifest["originalBytes"],
            "Archive file or byte total differs")
    return archive, manifest, files, objects


def verify(archive, output=None, compare=None, expected_manifest=None):
    archive, manifest, files, objects = load_archive(archive, expected_manifest)
    source_files = None
    if compare is not None:
        source_files, source_directories = input_inventory(compare)
        require(set(source_files) == set(files) and source_directories == set(manifest["directories"]),
                "Original source inventory differs")
    if output is not None:
        output = Path(output).absolute()
        require(not output.exists() and not output.is_symlink()
                and all(not parent.is_symlink() for parent in output.parents), "Use a fresh disjoint restore directory")
        output = output.resolve()
        require(not output.is_relative_to(archive) and not archive.is_relative_to(output), "Restore overlaps archive")
        for source in (compare or {}).values():
            source = Path(source).resolve()
            require(not output.is_relative_to(source) and not source.is_relative_to(output), "Restore overlaps original evidence")
        output.mkdir(parents=True)
        for directory in manifest["directories"]:
            (output / directory).mkdir(parents=True, exist_ok=True)
    for name, entry in sorted(files.items()):
        digest, git = sha256(), sha1(b"blob " + str(entry["bytes"]).encode() + b"\0")
        stream = (output / name).open("xb") if output is not None else None
        original = source_files[name].open("rb") if source_files is not None else None
        try:
            for segment in entry["segments"]:
                with (archive / segment["pack"]).open("rb") as packed:
                    packed.seek(segment["offset"])
                    raw = packed.read(segment["bytes"])
                require(len(raw) == segment["bytes"], "Short archive segment")
                decoded = inflate(raw, segment["decodedBytes"]) if segment["codec"] == "gzip" else raw
                require(len(decoded) == segment["decodedBytes"] and sha256(decoded).hexdigest() == segment["sha256"],
                        "Decoded segment hash differs")
                digest.update(decoded)
                git.update(decoded)
                if stream is not None: stream.write(decoded)
                if original is not None: require(original.read(len(decoded)) == decoded, "Original evidence bytes differ: " + name)
            require(digest.hexdigest() == entry["sha256"] and git.hexdigest() == entry["gitBlobSHA1"],
                    "Restored original file identity differs: " + name)
            if original is not None: require(original.read(1) == b"", "Original evidence grew")
        finally:
            if stream is not None: stream.close()
            if original is not None: original.close()
        if output is not None:
            require(identity(output / name) == {key: entry[key] for key in ("bytes", "sha256", "gitBlobSHA1")},
                    "Restored file readback differs: " + name)
    if output is not None:
        restored, directories = input_inventory({"restored": output})
        require({name.removeprefix("restored/") for name in restored} == set(files)
                and {name.removeprefix("restored/") for name in directories if name != "restored"} == set(manifest["directories"]),
                "Restored output inventory differs")
    if source_files is not None:
        final_files, final_directories = input_inventory(compare)
        require(final_files == source_files and final_directories == set(manifest["directories"])
                and all(identity(path) == {key: files[name][key] for key in ("bytes", "sha256", "gitBlobSHA1")}
                        for name, path in final_files.items()), "Original evidence changed during verification")
    require(all(identity(archive / name) == record for name, record in objects.items()), "Archive changed during restoration")
    return dict(kind="zugumi-raw-evidence-restoration", schemaVersion=1, passed=True,
                manifestSHA256=objects["manifest.json"]["sha256"], verifiedFiles=len(files),
                verifiedDirectories=len(manifest["directories"]), originalBytes=manifest["originalBytes"],
                packCount=len(manifest["packs"]), indexCount=len(manifest["indexes"]),
                sourceCompared=source_files is not None, restoredFilesReadBack=len(files) if output is not None else 0,
                networkUsed=False, browserExecuted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compare", action="append", default=[], metavar="NAME=PATH")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    comparison = mappings(args.compare) if args.compare else None
    if args.receipt:
        require(not args.receipt.exists() and not args.receipt.is_symlink(), "Receipt already exists")
        require(all(not parent.is_symlink() for parent in args.receipt.absolute().parents), "Receipt uses a symbolic link")
        args.receipt = args.receipt.resolve()
        for path in (args.archive, args.output):
            require(path is None or not args.receipt.is_relative_to(path.resolve()), "Receipt must be outside archive and restoration")
        for path in (comparison or {}).values():
            source = path.resolve()
            require(not args.receipt.is_relative_to(source) and not source.is_relative_to(args.receipt),
                    "Receipt must be disjoint from original evidence")
    result = verify(args.archive, args.output, comparison, args.manifest_sha256)
    if args.receipt:
        with args.receipt.open("xb") as stream: stream.write(json_bytes(result))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
