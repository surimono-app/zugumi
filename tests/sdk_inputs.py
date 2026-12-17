"""Verify the predecessor evidence chain and inspect immutable package bytes."""
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

SHIPPING = ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js")
TOOLS = {"node": "v24.18.0", "npm": "11.16.0", "bun": "1.3.14", "typescript": "Version 7.0.2"}
FROZEN = ("tests/inspect_dual_sdk.py", "tests/package_surface.py", "tests/sdk_inputs.py",
          "tests/consumer-surface/predecessor.json", "tests/consumer-surface/consumer.mts",
          "tests/consumer-surface/runtime.mjs")
SUBPATHS = ["browser", "beautiful", "surimono-bridge", "package.json"]
CASES = ["packed", "missing-type", "requires-dispose-argument", "optional-field"]
MODES = ["NodeNext", "Bundler"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require_pin(value, width):
    require(isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{width}}}", value)
            and int(value, 16) != 0, "Register the accepted nonzero digest or commit before running")


def read(path):
    path = Path(path).absolute()
    require(path.resolve() == path and path.is_file(), f"Restore the regular offline input: {path}")
    return path.read_bytes()


def parse(raw):
    def unique(entries):
        result = dict(entries)
        require(len(result) == len(entries), "Duplicate JSON key")
        return result
    return json.loads(raw, object_pairs_hook=unique)


def bind_evidence(pins, supplement):
    for key, size in (("acceptedSourceCommit", 40), ("acceptedPackageSHA256", 64),
                      ("acceptedInventorySHA256", 64), ("acceptedPreparedSHA256", 64)):
        require_pin(pins[key], size)
    inv = read(supplement / "inventory.json")
    prepared = read(supplement / "sdk/prepared.json")
    require(digest(inv) == pins["acceptedInventorySHA256"] and
            digest(prepared) == pins["acceptedPreparedSHA256"], "Published proof digest differs")
    public = parse(inv)
    require(public["kind"] == "zugumi-rc41-supplement-inventory" and type(public["schemaVersion"]) is int
            and public["schemaVersion"] == 1 and public["sourceCommit"] == pins["acceptedSourceCommit"]
            and public["files"]["sdk/prepared.json"] == {"bytes": len(prepared), "sha256": digest(prepared)},
            "Published SDK evidence does not match the accepted source")
    proof = parse(prepared)
    require(proof["tgz"] == pins["acceptedPackageSHA256"], "Published predecessor tarball differs")
    return {name: proof["dist"][name] for name in SHIPPING}, proof["installedPackage"]


def archive_files(raw, expected):
    require_pin(expected, 64)
    require(digest(raw) == expected, "Archive digest differs before opening")
    files = {}
    seen = set()
    length = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for item in archive:
            parts = item.name.split("/")
            require(parts[0] == "package" and len(parts) > 1 and
                    not set(parts) & {"", ".", ".."} and "\\" not in item.name and
                    item.name not in seen and (item.isdir() or item.type in (tarfile.REGTYPE, tarfile.AREGTYPE))
                    and not item.sparse, "Unsafe, duplicate or special SDK archive entry")
            seen.add(item.name)
            name = "/".join(parts[1:])
            require(parts[1] not in ("evidence", "tests", "src", ".git", "node_modules"), "Development input in SDK")
            if not item.isdir():
                length += item.size
                require(0 <= item.size and length < 30_000_000, "SDK exceeds its unpacked budget")
                files[name] = archive.extractfile(item).read()
    for path in seen:
        require(not any(str(p).removeprefix("package/") in files for p in Path(path).parents
                        if str(p).startswith("package/")), "SDK file also serves as a directory")
    return files


def exact_rc41_types(declarations, expected, values=None):
    # RC41's generated root consists solely of these full declaration forms.
    # An unknown export (including a wildcard) requires a new reviewed parser.
    declarations = re.sub(r"/\*[\s\S]*?\*/", "", declarations)
    names, runtime = [], []
    for stmt in declarations.split(";"):
        stmt = stmt.strip()
        if not stmt or re.fullmatch(r"""import (?:type )?\{[^{};]+\} from ["'][^"']+["']""", stmt):
            continue
        named = re.fullmatch(r"""export (type )?\{([^{}]*)\}(?: from ["'][^"']+["'])?""", stmt, re.S)
        if named:
            for spec in named[2].strip().rstrip(",").split(","):
                symbol = re.fullmatch(r"(type\s+)?(\w+)(?:\s+as\s+(\w+))?", spec.strip())
                require(symbol, "Unknown root export specifier")
                (names if named[1] or symbol[1] else runtime).append(symbol[3] or symbol[2])
            continue
        direct = re.fullmatch(r"export declare (?:const|function) (\w+)(?:\s*=\s*[^;{}]+|\([^;{}]*\):[^;{}]+)", stmt)
        require(direct, "Unknown root declaration in accepted RC41 package")
        runtime.append(direct[1])
    require(sorted(names) == sorted(expected), "Predecessor type exports differ")
    if values is not None:
        require(sorted(runtime) == sorted(values), "Predecessor declaration value exports differ")
    return sorted(names)


def explicit_types(fixture):
    imports = re.findall(r'import type \{([^}]+)\} from "zugumi";', fixture)
    require(len(imports) == 1, "Expected one fixed type client")
    result = [x.strip() for x in imports[0].split(",") if x.strip()]
    require(len(result) == len(set(result)) == 33, "Expected 33 fixed types")
    return result


def inspect_files(files, version, dist):
    manifest = parse(files["package.json"])
    require(manifest["name"] == "zugumi" and manifest["version"] == version
            and manifest["license"] == "MIT" and files["LICENSE"] and files["THIRD-PARTY-NOTICES.md"]
            and any(k.startswith("licenses/elk-sources/") for k in files), "SDK identity or licenses differ")
    for name in SHIPPING:
        require(digest(files["dist/" + name]) == dist[name], "Shipping bundle differs: " + name)
    exports = manifest["exports"]
    require(exports["."]["import"] == "./dist/index.js" and exports["./browser"]["default"] == "./dist/zugumi.js"
            and exports["./beautiful"] == "./dist/beautiful-1.1.3.js"
            and exports["./surimono-bridge"]["default"] == "./dist/surimono-bridge.js"
            and exports["./package.json"] == "./package.json", "Runtime export targets differ")
    for name in (".", "./browser", "./surimono-bridge"):
        target = exports[name]["types"]
        require(target.startswith("./") and target[2:] in files, "Declaration target missing")
    return files[exports["."]["types"][2:]].decode()
