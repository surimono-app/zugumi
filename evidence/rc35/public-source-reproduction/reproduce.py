"""Rebuild the public Git objects in a new checkout without touching acceptance inputs."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
CHECKOUT = ROOT / "checkout"
ACCEPTED = Path("/workspace/scratch/d277936a2e07/zugumi")
BUN = Path("/workspace/scratch/d277936a2e07/toolchain/node_modules/.bin/bun")
REMOTE_COMMIT = "830c7695ae9fef7ae7faa21384886f26d90eedb0"
LOCAL_COMMIT = "ef314ee92b114d6ad29dbbd0adc933bbb17f5b31"
TREE = "0f01f05f86fa71202655df59b62f2166a1428f13"
EXPECTED_CORE = "5833fc01519af2683ec8b809f08c17dea2cef0fa0fa60a4dbb08af6b6ab43bcd"
EXPECTED_MODULE = "13f41116926688c6e17fae15aa25f076c755e62e0692417b0091f999c29bc589"
ENV = dict(os.environ, PATH=str(BUN.parent) + os.pathsep + os.environ["PATH"], GIT_TERMINAL_PROMPT="0")
ENV.pop("PYTHONOPTIMIZE", None)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_git(repository: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=repository, env=ENV)


def source_inventory(repository: Path, revision: str) -> list[dict]:
    records = []
    for entry in read_git(repository, "ls-tree", "-rz", revision).split(b"\0"):
        if not entry:
            continue
        metadata, relative = entry.split(b"\t", 1)
        mode, kind, blob = metadata.decode().split()
        name = relative.decode()
        if kind != "blob":
            raise AssertionError(f"Unexpected Git entry kind: {name}: {kind}")
        path = repository / name
        data = os.readlink(path).encode() if mode == "120000" else path.read_bytes()
        actual_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if actual_blob != blob:
            raise AssertionError(f"Working file differs from immutable Git blob: {name}")
        if mode in ("100644", "100755") and bool(path.stat().st_mode & 0o111) != (mode == "100755"):
            raise AssertionError(f"Executable mode differs from immutable Git entry: {name}")
        records.append({"path": name, "mode": mode, "gitBlob": blob, "bytes": len(data), "sha256": digest(data)})
    return records


def distribution_inventory(directory: Path) -> dict:
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            result[path.relative_to(directory).as_posix()] = {"bytes": len(data), "sha256": digest(data)}
    return result


def require_equal(expected, actual, description: str) -> None:
    if actual != expected:
        raise AssertionError(description)


def main() -> None:
    if sys.flags.optimize:
        raise AssertionError("Optimized Python disables consumer assertions")
    require_equal(REMOTE_COMMIT, read_git(CHECKOUT, "rev-parse", "HEAD").decode().strip(), "Wrong public checkout commit")
    require_equal(LOCAL_COMMIT, read_git(ACCEPTED, "rev-parse", "HEAD").decode().strip(), "Acceptance HEAD moved")
    for repository in (CHECKOUT, ACCEPTED):
        require_equal(TREE, read_git(repository, "rev-parse", "HEAD^{tree}").decode().strip(), "Source trees differ")
        require_equal(b"", read_git(repository, "status", "--porcelain", "--untracked-files=no"), "Tracked source is dirty")

    source_before = source_inventory(CHECKOUT, REMOTE_COMMIT)
    require_equal(source_before, source_inventory(ACCEPTED, LOCAL_COMMIT), "Public and accepted source file inventories differ")
    (ROOT / "source-inventory.json").write_text(json.dumps(source_before, indent=2) + "\n")
    accepted_before = distribution_inventory(ACCEPTED / "dist")
    require_equal(EXPECTED_CORE, accepted_before["zugumi.js"]["sha256"], "Acceptance core is not the pinned final build")
    require_equal(EXPECTED_MODULE, accepted_before["index.js"]["sha256"], "Acceptance module is not the pinned final build")

    commands = json.loads((ROOT / "fetch-commands.json").read_text())
    tools = {}

    def run(label: str, command: list[str]) -> str:
        name = f"{len(commands) + 1:02d}-{label}.log"
        started = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with (ROOT / "logs" / name).open("w") as log:
            result = subprocess.run(command, cwd=CHECKOUT, env=ENV, stdout=log, stderr=subprocess.STDOUT, text=True)
        commands.append({"command": command, "cwd": str(CHECKOUT), "log": "logs/" + name, "exitCode": result.returncode,
                         "startedUTC": started, "finishedUTC": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        (ROOT / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        output = (ROOT / "logs" / name).read_text()
        print(json.dumps({"stage": label, "exitCode": result.returncode, "log": "logs/" + name}), flush=True)
        if result.returncode:
            print(output[-4000:], flush=True)
            raise AssertionError(f"Command failed: {label}")
        return output.strip()

    for label, command in [("bun-version", [str(BUN), "--version"]), ("node-version", ["node", "--version"]),
                           ("npm-version", ["npm", "--version"]), ("python-version", [sys.executable, "--version"])]:
        tools[label.removesuffix("-version")] = run(label, command)
    require_equal("1.3.14", tools["bun"], "Wrong Bun version")
    run("frozen-install", [str(BUN), "install", "--frozen-lockfile"])
    run("build", [str(BUN), "run", "build"])

    rebuilt = distribution_inventory(CHECKOUT / "dist")
    differences = {name: {"accepted": accepted_before.get(name), "rebuilt": rebuilt.get(name)}
                   for name in sorted(set(accepted_before) | set(rebuilt)) if accepted_before.get(name) != rebuilt.get(name)}
    (ROOT / "distribution-comparison.json").write_text(json.dumps({"accepted": accepted_before, "rebuilt": rebuilt, "differences": differences}, indent=2) + "\n")
    require_equal({}, differences, "Rebuilt distribution differs from final accepted distribution")
    require_equal(source_before, source_inventory(CHECKOUT, REMOTE_COMMIT), "Build changed tracked public source")

    run("package-consumer", [sys.executable, "tests/inspect_package.py", "--output", str(ROOT / "package-consumer")])
    package = json.loads((ROOT / "package-consumer/package-check.json").read_text())
    require_equal(EXPECTED_CORE, package["coreSHA256"], "Consumer package core differs")
    require_equal(EXPECTED_MODULE, package["moduleSHA256"], "Consumer package module differs")
    require_equal("0.1.0-rc.35", package["version"], "Consumer package version differs")

    require_equal(source_before, source_inventory(CHECKOUT, REMOTE_COMMIT), "Consumer test changed tracked public source")
    require_equal(source_before, source_inventory(ACCEPTED, LOCAL_COMMIT), "Acceptance source changed during reproduction")
    require_equal(accepted_before, distribution_inventory(ACCEPTED / "dist"), "Acceptance distribution changed during reproduction")
    require_equal(rebuilt, distribution_inventory(CHECKOUT / "dist"), "Consumer test changed rebuilt distribution")
    for repository in (CHECKOUT, ACCEPTED):
        require_equal(b"", read_git(repository, "status", "--porcelain", "--untracked-files=no"), "Tracked source is dirty after reproduction")

    artifacts = {}
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.is_relative_to(CHECKOUT) or path.name == "reproduction.json":
            continue
        artifacts[path.relative_to(ROOT).as_posix()] = {"bytes": path.stat().st_size, "sha256": digest(path.read_bytes())}
    result = {
        "schema": "zugumi-public-source-reproduction-v1", "passed": True,
        "repository": "https://github.com/surimono-app/zugumi", "remoteCommit": REMOTE_COMMIT,
        "acceptedLocalCommit": LOCAL_COMMIT, "treeSHA": TREE,
        "fetchedExactCommitFromGitHub": True, "refsPublishedByThisCheck": False,
        "coreSHA256": EXPECTED_CORE, "moduleSHA256": EXPECTED_MODULE,
        "toolVersions": tools, "sourceFiles": len(source_before),
        "sourceInventorySHA256": artifacts["source-inventory.json"]["sha256"],
        "allTrackedSourceFilesMatchGitBlobsAndAcceptedSource": True,
        "allDistributionFilesIdentical": True, "distributionFiles": len(rebuilt),
        "javaScriptFiles": sum(name.endswith(".js") for name in rebuilt),
        "declarationFiles": sum(name.endswith((".d.ts", ".d.mts", ".d.cts")) for name in rebuilt),
        "acceptanceSourceAndDistributionUnchanged": True,
        "packageConsumer": package, "commands": commands, "artifacts": artifacts,
    }
    (ROOT / "reproduction.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("passed", "remoteCommit", "treeSHA", "sourceFiles", "distributionFiles", "javaScriptFiles", "declarationFiles", "coreSHA256", "moduleSHA256")}, indent=2), flush=True)


if __name__ == "__main__":
    main()
