"""Compare natural identifier column donation with an immutable prior bundle.

Read final SVG geometry in both browser engines, including saved-file audits.
The repaired A5 right-hand frame must lose its caption contacts without smaller
type. Self loops, the blocked left-hand reply, fixed layouts and explicit padding
remain protected controls. No runtime network requests are permitted.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature
from inspect_sequence_lanes import MEASURE, INK, pair_checks
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_native_label_readability import inspect as audit_saved


def cases():
    folder = ROOT / "fixtures/sequence-lane-cases"
    result = []
    for row in json.loads((folder / "manifest.json").read_text())["cases"]:
        path = folder / (row["id"] + ".mmd")
        result.append(dict(id=row["id"], source=path.read_text(),
                           sourcePath=path.relative_to(ROOT).as_posix()))
    target = next(row for row in result if row["id"] == "seq-lane-right-both")
    for name, replacements in (
        ("opaque-token-control", {"ReservationService": "reservationsservice",
                                  "ReconciliationService": "reconciliationservice"}),
        ("authored-break-control", {"ReservationService": "Reservation<br/><br/>Service",
                                    "ReconciliationService": "Reconciliation<br/>Service"}),
    ):
        source = target["source"]
        for old, new in replacements.items():
            source = source.replace(old, new)
        result.append(dict(id=name, source=source, sourcePath=target["sourcePath"],
                           replacements=replacements))
    return result


def message_contacts(row):
    """Independent final-SVG overlap check, including endpoint activations."""
    def overlaps(a, b):
        return (a["x"] < b["x"] + b["width"] - .01
                and a["x"] + a["width"] > b["x"] + .01
                and a["y"] < b["y"] + b["height"] - .01
                and a["y"] + a["height"] > b["y"] + .01)
    obstacles = [("lifeline", line["id"], line["box"])
                 for line in row["lifelineBoxes"]]
    obstacles += [("activation", index, box)
                  for index, box in enumerate(row["activationBoxes"])]
    return sorted((label["id"], label["row"], kind, str(index))
                  for label in row["messageLabelRows"]
                  for kind, index, box in obstacles if overlaps(label["box"], box))


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    corpus = cases()
    conditions = [("A4", "auto", None), ("A5", "auto", None),
                  ("A5", "fixed", None), ("A5", "auto", 8)]
    records, errors, failures = {}, [], []
    bundles = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest()
              for phase, dist in bundles.items()}
    with tempfile.TemporaryDirectory(prefix="zugumi-natural-columns-") as tmp:
        temporary = Path(tmp)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_native_readability.ts"),
                        "--target", "browser", "--outfile", str(temporary / "probe.js")],
                       check=True, capture_output=True, text=True)
        (temporary / "host.html").write_text(
            '<!doctype html><meta charset="utf-8"><script src="probe.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.goto((temporary / "host.html").as_uri())
            for phase, dist in bundles.items():
                for case in corpus:
                    # Bound Mermaid's retained browser state between sources.
                    with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        for paper, fit, padding in conditions:
                            suffix = "padding" if padding is not None else fit
                            key = case["id"] + "-" + paper + "-" + suffix
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            row = page.evaluate(MEASURE, dict(source=case["source"], paper=paper,
                                fit=fit, theme="sumikei", changes=changes))
                            row.update(page.evaluate(EXTRA))
                            row.update(page.evaluate(STRUCTURE))
                            row.update(page.evaluate(INK))
                            svg = row.pop("svg")
                            svg_path = args.output / "svg" / (key + "-" + phase + ".svg")
                            svg_path.write_text(svg)
                            row.update(svgFile=svg_path.relative_to(args.output).as_posix(),
                                svgSHA256=sha256(svg.encode()).hexdigest(),
                                canonicalSHA256=sha256(json.dumps(canonical_svg_signature(svg),
                                    ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
                                widthPt=row["dimensions"]["widthPt"],
                                heightPt=row["dimensions"]["heightPt"],
                                minTextPt=row["minPaintPt"],
                                captionContactCount=len(row["allCaptionContacts"]),
                                contactedCaptionCount=len(row["contactConditions"]),
                                messageInkContacts=message_contacts(row))
                            row["savedAudit"] = audit_saved(saved_page, case["source"],
                                                             svg_path.read_text(), "sequenceDiagram")
                            if row["savedAudit"] != row["native"].get("readability"):
                                failures.append([key, phase, "saved-file-audit"])
                            pair = records.setdefault(key, dict(source=case["source"],
                                sourcePath=case["sourcePath"],
                                replacements=case.get("replacements", {}),
                                sourceSHA256=sha256(case["source"].encode()).hexdigest(),
                                request=dict(paper=paper, paperFit=fit, appearance=changes.get("appearance"))))
                            pair[phase] = row
                            if case["id"] in ("seq-lane-right-both", "seq-lane-remote-control") and paper == "A5" and suffix == "auto":
                                png = args.output / (key + "-" + phase + ".png")
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                            if phase == "after":
                                before = pair["before"]
                                pair_checks(before, row, key, failures, fixed=fit == "fixed")
                                if not set(map(tuple, row["messageInkContacts"])) <= set(map(tuple, before["messageInkContacts"])):
                                    failures.append([key, "new-message-activation-or-lifeline-contact"])
                                protected = fit == "fixed" or padding is not None or case["id"] in (
                                    "seq-lane-self-control", "seq-lane-left-both", "seq-lane-middle-both",
                                    "seq-lane-nested-control", "opaque-token-control", "authored-break-control")
                                if protected and before["canonicalSHA256"] != row["canonicalSHA256"]:
                                    failures.append([key, "protected-final-svg"])
                        print(args.browser, phase, case["id"], "captured", flush=True)
            for key in ("seq-lane-right-both-A5-auto", "seq-lane-remote-control-A5-auto"):
                before, after = records[key]["before"], records[key]["after"]
                if not (before["captionContactCount"] > 0 and after["captionContactCount"] == 0
                        and before["savedAudit"]["wordSplits"] > 0 and after["savedAudit"]["wordSplits"] == 0
                        and after["fits"] and after["minTextPt"] >= before["minTextPt"] - .01
                        and after["widthPt"] <= before["widthPt"] + .01
                        and after["heightPt"] < before["heightPt"] - 1):
                    failures.append([key, "known-natural-lane-repair"])
            if records["seq-lane-right-both-A4-auto"]["before"]["canonicalSHA256"] != records["seq-lane-right-both-A4-auto"]["after"]["canonicalSHA256"]:
                failures.append(["seq-lane-right-both-A4-auto", "whole-word-preference"])
    if network or errors:
        failures.append(["environment", network, errors])
    if hashes != {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest()
                  for phase, dist in bundles.items()}:
        failures.append(["bundle-changed-during-comparison"])
    modules = ("scripts/browser_env.py", "scripts/verify_rc24.py", "tests/inspect_sequence_lanes.py",
               "tests/inspect_sequence_density.py", "tests/inspect_sequence_columns.py",
               "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
               "tests/inspect_native_label_readability.py", "tests/browser_native_readability.ts",
               "src/native-sequence-caption-columns.ts", "src/native-sequence-identifier.ts")
    write_json(args.output / ("sequence-natural-columns-" + args.browser + ".json"), dict(
        environment=environment, beforeSHA256=hashes["before"], coreSHA256=hashes["after"],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        measurementSHA256=sha256((MEASURE + INK + EXTRA + STRUCTURE).encode()).hexdigest(),
        modulesSHA256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in modules},
        cases=records, externalRequests=network, pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "natural sequence column comparisons passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc29/sequence-natural-columns")
    run(parser.parse_args())
