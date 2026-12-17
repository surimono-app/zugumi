"""Run the fixed consumer against the published RC41 SDK and a freshly packed RC42 SDK."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import package_surface
from sdk_inputs import (FROZEN, SHIPPING, TOOLS, archive_files, bind_evidence, digest, exact_rc41_types,
                        explicit_types, inspect_files, parse, read, require)

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0-rc.42"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def snapshot():
    require(not git("status", "--porcelain", "--untracked-files=all").strip(), "Require a clean frozen candidate")
    files = {name: digest(read(ROOT / name)) for name in FROZEN}
    require(all(files[name] == digest(git("show", "HEAD:" + name)) for name in FROZEN),
            "Consumer code and fixtures must be committed")
    return {"sourceCommit": git("rev-parse", "HEAD").decode().strip(),
            "sourceTree": git("rev-parse", "HEAD^{tree}").decode().strip(), "filesSHA256": files,
            "distribution": {name: digest(read(ROOT / "dist" / name)) for name in SHIPPING}}


def versions(compiler):
    cmds = {"node": "node", "npm": "npm", "bun": "bun", "typescript": str(compiler)}
    actual = {key: subprocess.check_output([cmd, "--version"], text=True).strip() for key, cmd in cmds.items()}
    require(actual == TOOLS, "SDK gate requires these exact tools: " + json.dumps(TOOLS))
    return actual


def check_archive(role, raw, expected, dist, version, pins, compiler, temporary, manifest_hash=None):
    files = archive_files(raw, expected)
    root_declarations = inspect_files(files, version, dist)
    if role == "predecessor":
        require(digest(files["package.json"]) == manifest_hash, "Published installed manifest differs")
        types = explicit_types(read(ROOT / "tests/consumer-surface/consumer.mts").decode())
        exact_rc41_types(root_declarations, types, pins["valueKinds"])
    else:
        for name, data in files.items():
            require(data == read(ROOT / name), "Candidate package content differs from source: " + name)
    consumer = temporary / role
    installed = consumer / "node_modules/zugumi"
    for name, contents in files.items():
        path = installed / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(contents)
    (consumer / "package.json").write_text('{"type":"module"}\n')
    runtime, surface = package_surface.check(consumer, installed, compiler, version, pins, role)
    return {"version": version, "archiveSHA256": digest(raw), "bytes": len(raw), "distribution": dist,
            "license": "MIT", "unpackedBytes": sum(map(len, files.values())), "files": len(files),
            "runtime": runtime, "types": surface}


def run(predecessor_archive, supplement, output=None):
    pins = parse(read(ROOT / "tests/consumer-surface/predecessor.json"))
    previous_dist, manifest_hash = bind_evidence(pins, supplement)
    # Read once: inspect and install the exact immutable bytes that were hashed.
    old = read(predecessor_archive)
    require(digest(old) == pins["acceptedPackageSHA256"], "Restore the exact published RC41 tgz")
    compiler = ROOT / "node_modules/.bin/tsc"
    tools = versions(compiler)
    before = snapshot()
    if output:
        require(not output.exists() and not output.resolve().is_relative_to(ROOT), "Use fresh external output")
    with tempfile.TemporaryDirectory(prefix="zugumi-dual-sdk-") as scratch:
        temporary = Path(scratch).resolve()
        predecessor = check_archive("predecessor", old, pins["acceptedPackageSHA256"], previous_dist,
                                    "0.1.0-rc.41", pins, compiler, temporary, manifest_hash)
        env = dict(os.environ, npm_config_cache=str(temporary / "cache"))
        packed = subprocess.check_output(["npm", "pack", "--json", "--ignore-scripts", "--offline",
                                          "--pack-destination", str(temporary)], cwd=ROOT, env=env)
        pack, = parse(packed)
        name = f"zugumi-{VERSION}.tgz"
        require(pack["filename"] == name, "Unexpected packed candidate")
        raw = read(temporary / name)
        integrity = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
        require(pack["integrity"] == integrity, "Candidate differs from npm pack output")
        candidate = check_archive("candidate", raw, digest(raw), before["distribution"], VERSION, pins,
                                  compiler, temporary)
        require(snapshot() == before and old == read(predecessor_archive)
                and bind_evidence(pins, supplement) == (previous_dist, manifest_hash), "SDK gate inputs changed")
        result = {"kind": "zugumi-rc42-dual-sdk", "schemaVersion": 1, "passed": True, **before,
                  "tools": tools, "predecessorPins": pins, "predecessor": predecessor, "candidate": candidate,
                  "archive": name, "archiveSHA256": digest(raw), "version": VERSION, "license": "MIT",
                  "coreSHA256": before["distribution"]["zugumi.js"], "moduleSHA256": before["distribution"]["index.js"],
                  "bytes": candidate["bytes"], "unpackedBytes": candidate["unpackedBytes"], "files": candidate["files"],
                  "isolatedNodeImport": candidate["runtime"]["esm"], "classicNodeImport": candidate["runtime"]["classic"],
                  "typescript": candidate["types"]["modes"], "publishedToRegistry": False}
        if output:
            output.mkdir()
            (output / name).write_bytes(raw)
            (output / "package-check.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predecessor-archive", type=Path, required=True)
    parser.add_argument("--supplement", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
