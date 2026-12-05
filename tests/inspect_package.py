"""Exercise the packed SDK as a consumer outside the repository.

Run after ``bun run build``. This check never publishes a package or downloads
dependencies; npm only creates a local tarball from the already-built files.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run(*, output=None):
    package = json.loads((ROOT / "package.json").read_text())
    entry = package.get("exports", {}).get(".")
    if not isinstance(entry, dict) or "import" not in entry or "types" not in entry:
        raise AssertionError("The SDK must expose an ESM entry with TypeScript declarations")

    with tempfile.TemporaryDirectory(prefix="zugumi-package-consumer-") as temporary:
        directory = Path(temporary)
        environment = dict(os.environ, npm_config_cache=str(directory / "npm-cache"))
        packed = subprocess.run(
            ["npm", "pack", "--json", "--ignore-scripts", "--offline", "--pack-destination", str(directory)],
            cwd=ROOT, env=environment, text=True, capture_output=True, check=True,
        )
        receipt = json.loads(packed.stdout)[0]
        archive_path = directory / receipt["filename"]
        consumer = directory / "consumer"
        installed = consumer / "node_modules" / package["name"]
        installed.mkdir(parents=True)
        with tarfile.open(archive_path) as archive:
            members = archive.getmembers()
            names = {member.name.removeprefix("package/") for member in members if member.isfile()}
            for required in ["LICENSE", "THIRD-PARTY-NOTICES.md", entry["import"].removeprefix("./"), entry["types"].removeprefix("./")]:
                assert required in names, f"Missing consumer file: {required}"
            assert archive.extractfile("package/LICENSE").read() == (ROOT / "LICENSE").read_bytes(), "The package must include the current project license"
            packed_package = json.loads(archive.extractfile("package/package.json").read())
            assert packed_package["license"] == package["license"], "The packed license metadata differs from the project"
            assert not any(name.startswith(("evidence/", "tests/", "src/", ".git/", "node_modules/")) for name in names), "The consumer package contains development data"
            assert any(name.startswith("licenses/elk-sources/") for name in names), "Corresponding ELK sources must travel with the optional engine"
            assert receipt["unpackedSize"] < 30_000_000, "The SDK package unexpectedly contains large development artifacts"
            archive.extractall(directory / "unpacked", filter="data")
        import shutil
        shutil.copytree(directory / "unpacked/package", installed, dirs_exist_ok=True)
        (consumer / "package.json").write_text('{"type":"module"}\n')
        (consumer / "verify.mjs").write_text(
            "import assert from 'node:assert/strict';\n"
            f"import * as sdk from {json.dumps(package['name'])};\n"
            f"assert.equal(sdk.version, {json.dumps(package['version'])});\n"
            "assert.equal(globalThis.Zugumi, undefined);\n"
            "assert.equal(typeof sdk.renderDiagram, 'function');\n"
            "const paper = sdk.resolvePaper(sdk.paperPreset('A5', 15, 1));\n"
            "assert.equal(paper.ok, true);\n"
            "assert.ok(Math.abs(sdk.ptToMm(paper.value.widthPt) - 118) < 0.00001);\n"
            "const result = await sdk.renderDiagram({source:'preserve me', engine:'invalid'});\n"
            "assert.equal(result.ok, false);\n"
            "assert.equal(result.source, 'preserve me');\n"
            "assert.equal(result.diagnostics[0].code, 'request.invalid');\n"
            "console.log(JSON.stringify({version:sdk.version,exports:Object.keys(sdk).sort()}));\n"
        )
        node = subprocess.run(["node", "verify.mjs"], cwd=consumer, text=True, capture_output=True, check=True)
        (consumer / "consumer.mts").write_text(
            f"import {{ renderDiagram, paperPreset, type DiagramRequest, type DiagramResult }} from {json.dumps(package['name'])};\n"
            f"import {json.dumps(package['name'] + '/browser')};\n"
            f"import {json.dumps(package['name'] + '/surimono-bridge')};\n"
            f"import {json.dumps(package['name'] + '/beautiful')};\n"
            "const bridge = ZugumiSurimono.renderBlock;\n"
            "const version: string = Zugumi.version;\n"
            "const request: DiagramRequest = { source: 'flowchart TD\\nA --> B', engine: 'print', paper: paperPreset('A5') };\n"
            "const result: DiagramResult = await renderDiagram(request);\n"
            "if (result.ok) { const svg: string = result.svg; console.log(svg); }\n"
        )
        compiler = ROOT / "node_modules/.bin/tsc"
        for resolution, module in [("NodeNext", "NodeNext"), ("Bundler", "ESNext")]:
            subprocess.run(
                [str(compiler), "--noEmit", "--strict", "--target", "ES2022", "--module", module,
                 "--moduleResolution", resolution, "--lib", "ES2022,DOM,DOM.Iterable", "--types", "", "--noUncheckedSideEffectImports", "consumer.mts"],
                cwd=consumer, text=True, capture_output=True, check=True,
            )
        result = {
            "version": package["version"],
            "license": package["license"],
            "coreSHA256": hashlib.sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest(),
            "moduleSHA256": hashlib.sha256((ROOT / "dist/index.js").read_bytes()).hexdigest(),
            "archive": receipt["filename"],
            "archiveSHA256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            "bytes": archive_path.stat().st_size,
            "unpackedBytes": receipt["unpackedSize"],
            "files": len(names),
            "isolatedNodeImport": json.loads(node.stdout),
            "typescript": ["NodeNext", "Bundler"],
            "publishedToRegistry": False,
        }
        if output:
            output = Path(output)
            output.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(archive_path, output / archive_path.name)
            (output / "package-check.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    run(output=parser.parse_args().output)
