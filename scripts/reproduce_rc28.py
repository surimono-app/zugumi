"""Reproduce RC28 browser acceptance serially with the real RC27 baseline.

Build the current project and run tests/inspect_bundle.py first. This command
uses locally installed browsers and fonts; it does not fetch dependencies.
Serial execution avoids competing browser processes on small development hosts.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
RC27_CORE = "46dee54dacdc7c08b9809104c1d0a89736cec49dab57f4db77772fe51e3362ef"


def digest(path):
    checksum = sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
    return checksum.hexdigest()


def input_hashes(paths):
    return {name: digest(path) for name, path in paths.items()}


def acceptance_inputs(runtime, version):
    """Bind every tested build asset and the delivered ZIP to the current audit."""
    audit_path = ROOT / "evidence/bundle-contents.json"
    audit = json.loads(audit_path.read_text())["files"]
    required = {"zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"}
    if not isinstance(audit, dict) or not required <= set(audit):
        raise ValueError("The bundle audit is missing required RC28 assets")
    paths = {"package.json": ROOT / "package.json", "bundleAudit": audit_path, "runtimeArchive": runtime}
    for name, row in audit.items():
        path = ROOT / "dist" / name
        if Path(name).name != name or not isinstance(row, dict) or digest(path) != row.get("sha256"):
            raise ValueError(f"The current distribution differs from its audit: {name}")
        paths["dist/" + name] = path
    vendor = ROOT / "comparison/vendor/mermaid-12.2.0.min.js"
    paths["hostMermaid"] = vendor
    expected = input_hashes(paths)
    with ZipFile(runtime) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Runtime archive contains duplicate paths")
        details = json.loads(archive.read("runtime.json"))
        if details.get("version") != version:
            raise ValueError("Runtime archive version differs from the current RC28 build")
        scripts = details.get("scripts")
        runtime_required = {"dist/zugumi.js", "dist/beautiful-1.1.3.js", "dist/surimono-bridge.js"}
        if not isinstance(scripts, dict) or not runtime_required <= set(scripts):
            raise ValueError("Runtime archive is missing required build scripts")
        matching = {name: value for name, value in expected.items() if name.startswith("dist/")}
        matching["dist/mermaid-12.2.0.min.js"] = expected["hostMermaid"]
        if details.get("mermaid", {}).get("sha256") != expected["hostMermaid"]:
            raise ValueError("Runtime archive identifies a different Mermaid engine")
        for name, value in scripts.items():
            if name not in matching or value != matching[name]:
                raise ValueError(f"Runtime archive differs from the current build: {name}")
            checksum = sha256()
            with archive.open(name) as stream:
                while chunk := stream.read(1024 * 1024):
                    checksum.update(chunk)
            if checksum.hexdigest() != value:
                raise ValueError(f"Runtime archive bytes differ from its manifest: {name}")
    if input_hashes(paths) != expected:
        raise RuntimeError("Acceptance inputs changed during identity checks")
    return paths, expected


def write_receipt(path, record):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    os.replace(temporary, path)


def commands(previous, output, engines, runtime, bun):
    def python(script, *arguments):
        return [sys.executable, ROOT / script, *arguments]

    for engine in engines:
        yield f"message-columns-{engine}", python(
            "tests/inspect_sequence_message_columns.py", "--browser", engine,
            "--previous-dist", previous, "--dist", ROOT / "dist", "--bun", bun,
            "--output", output / "sequence-message-columns" / engine,
        )
        yield f"caption-whitespace-{engine}", python(
            "tests/inspect_sequence_caption_whitespace.py", "--browser", engine,
            "--previous-dist", previous, "--dist", ROOT / "dist", "--bun", bun,
            "--output", output / "caption-whitespace" / engine,
        )
        yield f"legacy-sequence-columns-{engine}", python(
            "tests/inspect_sequence_columns.py", "--browser", engine,
            "--previous-dist", previous, "--output", output / "legacy-columns" / engine,
        )
        yield f"module-{engine}", python(
            "tests/inspect_module_browser.py", "--browser", engine,
            "--strict-environment", "--output", output / "module",
        )
        yield f"example-{engine}", python(
            "tests/inspect_browser_example.py", "--browser", engine,
            "--strict-environment", "--output", output / "example" / engine,
        )
        yield f"runtime-{engine}", python(
            "tests/inspect_runtime_delivery.py", runtime, "--browser", engine,
            "--strict-environment", "--host-mermaid", ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
            "--output", output / f"runtime-{engine}.json",
        )
        yield f"catalogue-{engine}", python(
            "scripts/check_development_print.py", "--browser", engine,
            "--strict-environment", "--output", output / f"development-{engine}.json",
            "--artwork", output / f"development-svg-{engine}",
        )
        yield f"catalogue-comparison-{engine}", python(
            "scripts/compare_catalogues.py", "--before", ROOT / f"evidence/rc27/development-{engine}.json",
            "--after", output / f"development-{engine}.json",
            "--before-version", "0.1.0-rc.27", "--after-version", "0.1.0-rc.28",
            "--before-bundle", previous / "zugumi.js", "--after-bundle", ROOT / "dist/zugumi.js",
            "--output", output / f"catalogue-comparison-{engine}.json",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc28")
    parser.add_argument("--browser", choices=("chromium", "webkit"), action="append")
    parser.add_argument("--bun", default="bun")
    parser.add_argument("--only", help="Run one named stage, for an explicit targeted retry")
    args = parser.parse_args()
    previous, output = args.previous_dist.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    logs = output / "logs"
    logs.mkdir(exist_ok=True)
    suffix = "-" + args.only if args.only else "-" + "-".join(args.browser or ["all"])
    record = {"version": "0.1.0-rc.28", "baselineCoreSHA256": RC27_CORE,
              "startedAt": datetime.now(timezone.utc).isoformat(), "steps": [], "passed": False,
              "status": "preparing", "runnerSHA256": digest(Path(__file__))}
    receipt = output / f"acceptance-run{suffix}.json"
    selected = [(name, command) for name, command in commands(
        previous, output, args.browser or ["chromium", "webkit"], args.runtime.resolve(), args.bun,
    ) if not args.only or args.only == name]
    if not selected:
        raise ValueError("Unknown acceptance stage")
    record["selectedStages"] = [name for name, _ in selected]
    # Invalidate an older successful receipt before preflight or process startup
    # can fail. A later retry must not silently retain the earlier PASS.
    write_receipt(receipt, record)
    active_step, log = None, None
    try:
        if digest(previous / "zugumi.js") != RC27_CORE:
            raise ValueError("The actual RC27 browser bundle is required; its SHA-256 differs")
        version = json.loads((ROOT / "package.json").read_text())["version"]
        if version != "0.1.0-rc.28":
            raise ValueError("This acceptance runner is pinned to RC28")
        paths, identities = acceptance_inputs(args.runtime.resolve(), version)
        paths["previousCore"] = previous / "zugumi.js"
        identities["previousCore"] = RC27_CORE
        record.update(coreSHA256=identities["dist/zugumi.js"], inputSHA256=identities,
                      runtimeArchiveSHA256=identities["runtimeArchive"], status="running")
        write_receipt(receipt, record)
        for name, command in selected:
            active_step = None
            if input_hashes(paths) != identities:
                raise RuntimeError("Acceptance inputs changed; rebuild and restart")
            print("START", name, flush=True)
            log = logs / f"{name}.log"
            active_step = {"name": name, "exitCode": None, "status": "running",
                           "log": log.relative_to(output).as_posix()}
            record["steps"].append(active_step)
            write_receipt(receipt, record)
            with log.open("w") as stream:
                result = subprocess.run([str(part) for part in command], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            active_step.update(exitCode=result.returncode, logSHA256=digest(log),
                               status="passed" if result.returncode == 0 else "failed")
            if result.returncode:
                record.update(status="failed", finishedAt=datetime.now(timezone.utc).isoformat())
                write_receipt(receipt, record)
                print("FAIL", name, flush=True)
                print("\n".join(log.read_text().splitlines()[-24:]), flush=True)
                return result.returncode
            if input_hashes(paths) != identities:
                raise RuntimeError("Acceptance inputs changed during a stage; rebuild and restart")
            write_receipt(receipt, record)
            print("PASS", name, flush=True)
        record.update(passed=True, status="passed", finishedAt=datetime.now(timezone.utc).isoformat())
        write_receipt(receipt, record)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        message = f"{type(error).__name__}: {error}"
        record.update(passed=False, status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                      error=message, finishedAt=datetime.now(timezone.utc).isoformat())
        if active_step is not None:
            active_step.update(status="failed", error=message)
            if log is not None and log.exists():
                active_step["logSHA256"] = digest(log)
        write_receipt(receipt, record)
        print("FAIL", message, flush=True)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    raise SystemExit(main())
