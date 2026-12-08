"""Retain representative drawings from an independently verified RC40 focus.

This selects implementation evidence. Complete release acceptance remains a
separate gate, and the full raw focus is not duplicated here.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "evidence", "verification", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    source, evidence, output = args.source.resolve(), args.evidence.resolve(), args.output.resolve()
    if output.exists() or output == evidence or evidence in output.parents:
        raise ValueError("Choose a fresh selected-evidence directory")
    verified = json.loads(args.verification.read_text())
    if not (verified.get("passed") is True and verified.get("completeAcceptance") is False
            and verified.get("verifiedFocusedStages") == 22):
        raise ValueError("Independent focused verification is incomplete")
    head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if verified["sourceCommit"] != head or digest(evidence / "acceptance.json") != verified["acceptanceSHA256"]:
        raise ValueError("Focused source or execution receipt differs")
    receipt = json.loads((evidence / "acceptance.json").read_text())
    files = {}
    for step in receipt["steps"]:
        for name, checksum in step["filesSHA256"].items():
            if name in files:
                raise ValueError("Duplicate frozen evidence path")
            files[name] = checksum
    sys.path.insert(0, str(source / "scripts"))
    from make_rc40_report import SPECS, selected_case, selected_measurements

    output.mkdir(parents=True)
    (output / "figures").mkdir()
    selected = []
    png_specs = {"er-comment-density", "ordinary-keyword-clearance", "same-row-self-calls",
                 "nested-keyword-tabs", "authored-lr-mixed-records", "authored-lr-mixed-tables"}

    def copy_frozen(path, destination):
        relative = path.relative_to(evidence).as_posix()
        if relative not in files or digest(path) != files[relative]:
            raise ValueError("Selected file differs from frozen evidence: " + relative)
        shutil.copyfile(path, output / destination)
        return digest(output / destination)

    for spec in SPECS:
        for engine in ("chromium", "webkit"):
            directory = evidence / spec["family"] / engine
            record = json.loads((directory / f'{spec["family"]}-{engine}.json').read_text())
            for paper in ("A4", "A5"):
                pair = selected_case(spec, paper, record)
                selected_pair = dict(id=spec["id"], family=spec["family"], case=spec["case"].format(paper=paper),
                                     engine=engine, paper=paper, title=spec["title"], note=spec["note"],
                                     sourceFile=spec["source"], sourceSHA256=pair["sourceSHA256"], request=pair["request"])
                for phase in ("before", "after"):
                    row = pair[phase]
                    minimum, measurements = selected_measurements(spec, row)
                    stem = f'{spec["id"]}-{engine}-{paper}-{phase}'
                    filename = "figures/" + stem + ".svg"
                    checksum = copy_frozen(directory / row["svgFile"], filename)
                    if checksum != row["svgSHA256"]:
                        raise ValueError("Selected SVG differs from its case")
                    item = dict(file=filename, svgSHA256=checksum, fits=row["fits"],
                                widthPt=row["widthPt"], heightPt=row["heightPt"],
                                minPaintPt=minimum, measurements=measurements, diagnostics=row["diagnostics"])
                    if spec["id"] in png_specs and "pngFile" in row and (phase == "after" or paper == "A5"):
                        png = "figures/" + stem + ".png"
                        png_hash = copy_frozen(directory / row["pngFile"], png)
                        if png_hash != row["pngSHA256"]:
                            raise ValueError("Selected screenshot differs from its case")
                        item.update(pngFile=png, pngSHA256=png_hash)
                    selected_pair[phase] = item
                selected.append(selected_pair)
    (output / "selected-measurements.json").write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n")
    shutil.copyfile(args.verification, output / "focused-verification.json")
    (output / "source-inputs.json").write_text(json.dumps({
        "sourceCommit": head, "coreSHA256": verified["coreSHA256"],
        "inputSHA256": receipt["inputSHA256"],
        "requiredStages": receipt["requiredStages"], "selectedStages": receipt["selectedStages"],
        "completeAcceptance": False,
    }, indent=2) + "\n")
    manifest = {path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*")) if path.is_file()}
    (output / "selection-manifest.json").write_text(json.dumps({
        "kind": "zugumi-selected-focused-evidence", "sourceCommit": head,
        "completeAcceptance": False, "filesSHA256": manifest,
    }, indent=2) + "\n")
    print(json.dumps(dict(sourceCommit=head, selectedPairs=len(selected),
                         savedSVGs=sum(name.endswith(".svg") for name in manifest),
                         savedPNGs=sum(name.endswith(".png") for name in manifest),
                         bytes=sum(path.stat().st_size for path in output.rglob("*") if path.is_file()))))


if __name__ == "__main__":
    main()
