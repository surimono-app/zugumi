"""Diagnose two known keyword-tab limits without editing production or evidence.

Default mode performs read-only receipt checks and compiles the external probe.
--run-browser must be given after the root agent releases the browser slot.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PROBE_MODULES = {
    "native-sequence-caption-ink": "src/native-sequence-caption-ink.ts",
    "native-sequence-participants": "src/native-sequence-participants.ts",
    "native-sequence-self-clearance": "src/native-sequence-self-clearance.ts",
    "native-sequence-tab-clearance": "src/native-sequence-tab-clearance.ts",
    "native-sequence-tabs": "src/native-sequence-tabs.ts",
    "paper": "src/paper/index.ts",
}

DEFAULT_CASES = [
    "nested-triple-control-sumikei-A4-auto",
    "critical-narrow-control-sumikei-A4-auto",
    "nested-four-sumikei-A4-auto",
]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def resolved_probe_entry(source):
    """Resolve only the six declared source imports in a temporary entry."""
    text = (HERE / "keyword_gate_probe.ts").read_text()
    imports = re.findall(r'\bfrom\s+"([^"\n]+)"', text)
    expected = {"zugumi-source/" + name for name in PROBE_MODULES}
    if len(imports) != len(expected) or set(imports) != expected:
        raise ValueError("The diagnostic probe import inventory differs")
    if len(re.findall(r'^import\b', text, re.MULTILINE)) != len(expected) or re.search(r'\bimport\s*\(', text):
        raise ValueError("The diagnostic probe has an undeclared import")
    resolved = {}
    for specifier in imports:
        relative = PROBE_MODULES[specifier.removeprefix("zugumi-source/")]
        path = source / relative
        if path.is_symlink() or not path.is_file() or any(parent.is_symlink() for parent in path.parents):
            raise ValueError("The diagnostic source module is missing or linked: " + relative)
        text = text.replace(json.dumps(specifier), json.dumps(str(path)))
        resolved[specifier] = dict(sourceFile=relative, sourceSHA256=digest(path))
    if "zugumi-source/" in text:
        raise ValueError("An unresolved diagnostic source import remains")
    return text, resolved


def prepare(args):
    args.source = args.source.absolute()
    if args.source.is_symlink() or not args.source.is_dir() or any(parent.is_symlink() for parent in args.source.parents):
        raise ValueError("An explicit, unlinked source checkout directory is required")
    args.source = args.source.resolve()
    args.receipt, args.dist, args.output = args.receipt.resolve(), args.dist.resolve(), args.output.absolute()
    if args.output.exists():
        raise ValueError("Use a new output directory; existing evidence will not be overwritten")
    receipt = json.loads(args.receipt.read_text())
    if receipt.get("kind") != "sequence-nested-keyword-tabs" or receipt.get("passed") is not True:
        raise ValueError("A completed, passing nested-keyword receipt is required")
    if receipt.get("failures") or receipt.get("pageErrors") or receipt.get("externalRequests"):
        raise ValueError("The supplied receipt contains failures, page errors, or external requests")
    if receipt.get("browser") != args.browser:
        raise ValueError("Use the receipt from the same browser engine")
    if digest(args.dist / "zugumi.js") != receipt["coreSHA256"]:
        raise ValueError("The distribution does not match the saved receipt")
    frozen = receipt.get("inputSHA256", {})
    if not frozen:
        raise ValueError("Source binding is required")
    drift = [name for name, expected in frozen.items()
             if not (args.source / name).is_file() or digest(args.source / name) != expected]
    if drift:
        raise ValueError("Source drift from receipt: " + ", ".join(drift))
    selected = []
    for name in args.case or DEFAULT_CASES:
        row = receipt["cases"][name]
        source_file = args.source / row["sourceFile"]
        svg_file = args.receipt.parent / row["after"]["svgFile"]
        if digest(source_file) != row["sourceSHA256"] or digest(svg_file) != row["after"]["svgSHA256"]:
            raise ValueError("Source/SVG hash mismatch for " + name)
        if row["source"] != source_file.read_text():
            raise ValueError("Embedded source differs for " + name)
        if row["request"]["theme"] != "sumikei" or row["request"]["plannedScale"] != 1:
            raise ValueError("This diagnosis fixes ordinarySizePx to Sumikei scale 1 (12px)")
        selected.append((name, row, svg_file))
    entry, resolved_imports = resolved_probe_entry(args.source)
    args.output.mkdir(parents=True, exist_ok=False)
    probe = args.output / "keyword-gate-probe.js"
    with tempfile.TemporaryDirectory(prefix="zugumi-keyword-diagnostic-") as temporary:
        entry_path = Path(temporary) / "keyword-gate-entry.ts"
        entry_path.write_text(entry)
        subprocess.run(["bun", "build", str(entry_path), "--target", "browser",
                        "--format", "iife", "--outfile", str(probe)], check=True, capture_output=True, text=True)
    metadata = dict(
        analysisMode="saved-svg gate replay; not a public-render acceptance test",
        receipt=str(args.receipt.resolve()), receiptSHA256=digest(args.receipt),
        coreSHA256=receipt["coreSHA256"], sourceInputSHA256=frozen,
        sourceCheckout=str(args.source),
        sourceCommit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.source, text=True).strip(),
        resolvedProbeImports=resolved_imports,
        probeSourceSHA256=digest(HERE / "keyword_gate_probe.ts"), probeBundleSHA256=digest(probe),
        producerSHA256=digest(Path(__file__)), browser=args.browser, cases=[name for name, _, _ in selected],
        browserExecuted=False,
    )
    (args.output / "preparation.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
    return metadata, selected, probe


def run(args):
    metadata, selected, probe = prepare(args)
    if not args.run_browser:
        print(json.dumps({"prepared": True, "browserExecuted": False, "output": str(args.output)}, ensure_ascii=False))
        return
    sys.path.insert(0, str(args.source / "scripts"))
    from browser_env import browser_session

    host = args.output / "host.html"
    host.write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="keyword-gate-probe.js"></script><body></body></html>')
    rows, errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(host.as_uri())
        for name, row, svg_file in selected:
            result = page.evaluate("input => diagnoseKeywordGate(input)", dict(
                markup=svg_file.read_text(), source=row["source"],
                paper=row["after"]["paperBounds"], ordinarySizePx=12,
            ))
            for key, suffix in (("candidateSvg", "diagnostic-candidate"), ("transactionSvg", "transaction")):
                svg = result.pop(key)
                path = args.output / f"{name}-{suffix}.svg"
                path.write_text(svg)
                result[key + "File"] = path.name
                result[key + "SHA256"] = digest(path)
            result["inputSvgFile"] = str(svg_file.resolve())
            result["inputSvgSHA256"] = digest(svg_file)
            result["selectedPublicProfile"] = row["after"]["native"]["profile"]
            result["publicTrials"] = row["after"]["native"]["trials"]
            rows[name] = result
            print(json.dumps({"case": name, "rejected": result["firstRejectedPredicate"],
                "fit": result["retainedBoxes"], "applied": result["applied"],
                "newEventContacts": result["newEventContacts"], "newFrameContacts": result["newFrameContacts"],
                "afterCaptionPairs": len(result["candidate"]["captionPairs"]),
                "unchanged": result["transactionUnchanged"]}, ensure_ascii=False))
    metadata.update(browserExecuted=True, environment=environment, cases=rows, pageErrors=errors, externalRequests=network)
    (args.output / "diagnosis.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
    if errors or network:
        raise ValueError("Diagnostic browser had page errors or external requests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Explicit source checkout matching the receipt")
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--case", action="append")
    parser.add_argument("--run-browser", action="store_true")
    run(parser.parse_args())
