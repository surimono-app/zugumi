"""Read saved ER evidence without launching a browser or changing the checkout.

This is a backlog analysis, not an acceptance receipt. A complete current-core
width stage is validated when available; historical observations stay separate.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compact(row):
    native = row["native"]
    return dict(dimensions=row["dimensions"], fits=row["fits"], diagnostics=row["diagnostics"],
                direction={key: native.get(key) for key in ("sourceDirection", "selectedDirection", "orientationPolicy")},
                layoutScale=native.get("layoutScale"), reportedSmallestTextPt=native.get("smallestTextPt"),
                trials=native.get("trials"), widthConstraint=row.get("widthConstraint"),
                svgFile=row.get("svgFile"), svgSHA256=row.get("svgSHA256"))


def historical_controls(source):
    archive = source / "evidence/rc39/acceptance-records.tar.xz"
    manifest_path = source / "evidence/rc39/acceptance-records-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    require(digest(archive) == manifest["archiveSHA256"], "Historical archive hash differs")
    members = {item["path"]: item for item in manifest["files"]}
    results = []
    with tarfile.open(archive) as stream:
        for family, fixture, stem in (
            ("er-branch-fit", "fixtures/rc32-er-cases/branch-unbroken-control.mmd", "unbroken-control"),
            ("er-four-table-fit", "fixtures/rc33-er-cases/four-table-unbroken-control.mmd", "long-word-control"),
        ):
            for engine in ("chromium", "webkit"):
                member = f"evidence/rc39/acceptance-2/{family}/{engine}/{family}-{engine}.json"
                raw = stream.extractfile(member).read()
                require(sha256(raw).hexdigest() == members[member]["sha256"], "Historical member hash differs")
                data = json.loads(raw)
                for paper in ("A4", "A5"):
                    name = f"{stem}-{paper}"
                    row = data["cases"][name]["after"]
                    require(row["sourceSHA256"] == digest(source / fixture), "Historical fixture no longer matches")
                    view = row["visibility"]["viewBox"]
                    point_scale = row["dimensions"]["widthPt"] / view["width"]
                    words = []
                    for table in row["tables"]:
                        for record in table["rows"]:
                            for cell in record["cells"]:
                                if cell["kind"] == "attribute-name" and len(cell["text"]) > 30:
                                    words.append(dict(table=table["name"], rowIndex=record["index"],
                                        text=cell["text"], lines=cell["lines"], fontPt=cell["fontPt"],
                                        widthPt=cell["box"]["width"] * point_scale,
                                        widthAt8Pt=cell["box"]["width"] * point_scale * 8 / cell["fontPt"]))
                    results.append(dict(status="historical-only-not-current-core", family=family, case=name, engine=engine,
                        coreSHA256=data["coreSHA256"], sourceFile=fixture, sourceSHA256=row["sourceSHA256"],
                        archiveFile=str(archive), archiveSHA256=manifest["archiveSHA256"], member=member,
                        receiptSHA256=members[member]["sha256"], after=compact(row), measuredLongWords=words,
                        tableLayouts=[dict(name=t["name"], layout=t["layout"]) for t in row["tables"]],
                        svgAvailableInThisArchive=False))
    return results


def old_chain(source):
    folder = source / "evidence/rc40-work"
    index = folder / "selected-cases.json"
    summary = json.loads((folder / "summary.json").read_text())
    results = []
    for selected in json.loads(index.read_text())["cases"]:
        if not selected["id"].startswith("width-limit-"):
            continue
        row = selected["phases"]["after"]
        svg = folder / row["svg"]
        require(digest(source / selected["sourceFile"]) == selected["sourceSHA256"], "Historical chain source differs")
        require(digest(svg) == row["svgSHA256"], "Historical selected SVG differs")
        results.append(dict(status="historical-only-not-current-core", case=selected["case"], engine=selected["engine"],
            coreSHA256=summary["distributionSHA256"]["zugumi.js"], sourceFile=selected["sourceFile"],
            sourceSHA256=selected["sourceSHA256"], indexFile=str(index), indexSHA256=digest(index),
            svgFile=str(svg), svgSHA256=digest(svg), after=compact(row)))
    return results


def current_width(source, focus, checkpoint, expected_core):
    sys.path[:0] = [str(source / "scripts")]
    from rc40_feature_conditions import feature_conditions
    from rc40_feature_inputs import expected_inputs
    from rc40_receipt_common import bind_pairs, file_reader, source_input_hashes
    from rc40_er_receipts import validate_width

    results = []
    identities = checkpoint["inputSHA256"]
    for engine in ("chromium", "webkit"):
        file = focus / "er-authored-width-limits" / engine / f"er-authored-width-limits-{engine}.json"
        if not file.is_file():
            results.append(dict(engine=engine, status="pending-current-core-stage", expectedReceipt=str(file)))
            continue
        data = json.loads(file.read_text())
        require(data["coreSHA256"] == expected_core, "Current width core differs")
        require(data["moduleSHA256"] == identities["dist/index.js"], "Current width module differs")
        require(data["passed"] is True and all(data[key] == [] for key in ("failures", "pageErrors", "externalRequests")),
                "Current width execution did not pass completely")
        source_input_hashes(data, identities, expected_inputs("er-authored-width-limits", identities), require)
        require(data["producerSHA256"] == identities["tests/inspect_er_authored_width_limits.py"],
                "Current width producer differs from the frozen focus")
        reader = file_reader(file.parent, require)
        cases, roots = bind_pairs(data, feature_conditions("er-authored-width-limits"), identities, require, reader)
        validate_width(cases, roots, require)
        results.append(dict(engine=engine, status="current-core-saved-width-contract-validated", receiptFile=str(file),
            receiptSHA256=digest(file), coreSHA256=data["coreSHA256"], moduleSHA256=data["moduleSHA256"],
            sourceCommit=checkpoint["sourceCommit"], cases={name: dict(request=pair["request"],
                sourceFile=pair["sourceFile"], sourceSHA256=pair["sourceSHA256"], after=compact(pair["after"]))
                for name, pair in cases.items()}))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--focus", type=Path, required=True)
    parser.add_argument("--expected-core", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, focus = args.source.resolve(), args.focus.resolve()
    output = args.output.resolve()
    require(not output.is_relative_to(source), "Output must stay outside the checkout")
    require(not output.exists(), "Use a new output file")
    checkpoint = json.loads((focus / "acceptance.json").read_text())
    require(checkpoint["coreSHA256"] == args.expected_core == digest(source / "dist/zugumi.js"),
            "Focus and current distribution are not the requested core")
    require(checkpoint["inputSHA256"]["dist/index.js"] == digest(source / "dist/index.js"), "Module differs")
    result = dict(kind="er-width-backlog-analysis", acceptance=False, browserExecuted=False,
        sourceCommit=checkpoint["sourceCommit"], targetCoreSHA256=args.expected_core,
        targetModuleSHA256=checkpoint["inputSHA256"]["dist/index.js"],
        focusFile=str(focus / "acceptance.json"), focusFileSHA256=digest(focus / "acceptance.json"),
        focusStatusAtRead=checkpoint["status"],
        currentWidth=current_width(source, focus, checkpoint, args.expected_core),
        historicalChain=old_chain(source), historicalCandidateControls=historical_controls(source),
        note="Historical rows are separate backlog leads. They never authorize a current-core pass. Run the unexecuted probe before claiming either shorter long-word candidate still overflows.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(dict(output=str(output), currentWidth=[row["status"] for row in result["currentWidth"]],
                          historicalChain=len(result["historicalChain"]), historicalCandidateControls=len(result["historicalCandidateControls"]))))


if __name__ == "__main__":
    main()
