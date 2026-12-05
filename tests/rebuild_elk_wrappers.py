"""Rebuild the published JS wrappers from third-party source and compare bytes.

The supplied GWT worker is the input to this JavaScript-stage test. The
upstream Java compilation is a separate stage.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args, where):
    subprocess.run(args, cwd=where, check=True)


def rebuild(tmp, entry, offline, npm_cache):
    version = entry["elkjs"]
    archive = ROOT / "licenses" / entry["wrapperArchive"]
    if digest(archive) != entry["archiveSha256"]:
        raise ValueError(f"Unexpected wrapper archive {version}")
    out = tmp / version
    with tarfile.open(archive) as tar:
        tar.extractall(out, filter="data")
    tree = next(out.iterdir())
    original = (tree / "package.json").read_bytes()
    if version == "0.9.3":
        lock = json.loads((ROOT / "tests/elk-0.9.3-tools-lock.json").read_text())
        # The historical release has no npm lock. This development-only lock
        # reproduces its output with the exact same web-worker module bytes.
        (tree / "package.json").write_text(
            json.dumps({**lock["packages"][""], "private": True})
        )
        shutil.copyfile(
            ROOT / "tests/elk-0.9.3-tools-lock.json", tree / "package-lock.json"
        )
    cmd = ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"]
    if offline:
        cmd.append("--offline")
    if npm_cache:
        cmd.extend(["--cache", str(npm_cache.resolve())])
    run(cmd, tree)
    (tree / "package.json").write_bytes(original)
    js = tree / "build/js"
    js.mkdir(parents=True, exist_ok=True)
    worker = tree / "lib/elk-worker.min.js"
    shutil.copy2(worker, js / worker.name)
    tools = tree / "node_modules/.bin"
    run([tools / "babel", "src/js/", "-d", "build/js/"], tree)
    run(
        [
            tools / "browserify",
            "build/js/main-node.js",
            "-s",
            "ELK",
            "--outfile",
            "build/rebuilt.js",
        ],
        tree,
    )
    reconstructed = tree / "build/rebuilt.js"
    expected = entry["upstreamBundleSha256"]
    if not digest(reconstructed) == digest(tree / "lib/elk.bundled.js") == expected:
        raise ValueError(
            f"Reconstructed elkjs {version} differs from the published bundle"
        )
    return {
        "version": version,
        "bytes": reconstructed.stat().st_size,
        "sha256": expected,
        "inputWorkerSHA256": digest(worker),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use an existing npm cache without network access",
    )
    parser.add_argument("--npm-cache", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="zugumi-elk-wrapper-build-") as tmp:
        rows = [
            rebuild(Path(tmp), x, args.offline, args.npm_cache)
            for x in json.loads((ROOT / "licenses/elk-sources.json").read_text())
        ]
    result = {
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "npm": subprocess.check_output(["npm", "--version"], text=True).strip(),
        "offlineNpm": args.offline,
        "bundles": rows,
        "scope": "JavaScript wrappers assembled from the editable JS and the original published GWT worker.",
    }
    output = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(output)
    print(output)
