"""Compare complete check_development_print records without hiding known limits.

Example:
  python scripts/compare_catalogues.py --before evidence/rc27/development-chromium.json \
    --after evidence/rc28/development-chromium.json --before-version 0.1.0-rc.27 \
    --after-version 0.1.0-rc.28 --after-bundle dist/zugumi.js --output comparison.json

Source hashes, browser/font environments and request settings must match before
layout outcomes can be compared. Retained diagnostics remain known limitations;
new diagnostics and lost successful output fail the comparison. This check does
not replace SVG semantic comparisons or visual inspection.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re


SHA256 = re.compile(r"^[0-9a-f]{64}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def _hash(value):
    return isinstance(value, str) and bool(SHA256.fullmatch(value))


def _number(value, minimum=0):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= minimum


def _validate_record(record, label):
    errors, indexed = [], {}
    if not isinstance(record, dict):
        return [f"{label}: expected a catalogue object"], indexed
    if not isinstance(record.get("version"), str) or not VERSION.fullmatch(record["version"]):
        errors.append(f"{label}: missing or invalid version")
    if not _hash(record.get("coreSHA256")):
        errors.append(f"{label}: missing or invalid coreSHA256")
    for key in ("pageErrors", "externalRequests"):
        if record.get(key) != []:
            errors.append(f"{label}: {key} must be an explicitly recorded empty list")
    if record.get("mode") not in ("proof", "view"):
        errors.append(f"{label}: missing or invalid rendering mode")
    if not isinstance(record.get("theme"), str) or not record["theme"]:
        errors.append(f"{label}: missing theme")
    if not isinstance(record.get("strictEnvironment"), bool):
        errors.append(f"{label}: missing strictEnvironment status")
    environment = record.get("browser")
    if not isinstance(environment, dict):
        errors.append(f"{label}: missing browser environment")
    else:
        engine = environment.get("engine")
        if not isinstance(engine, str) or not isinstance(environment.get(engine), str) or not environment.get(engine):
            errors.append(f"{label}: missing browser engine/version")
        for key in ("playwrightPython", "pillowPython"):
            if not isinstance(environment.get(key), str) or not environment[key]:
                errors.append(f"{label}: missing {key} version")
        fonts = environment.get("fonts")
        if not isinstance(fonts, dict) or not fonts:
            errors.append(f"{label}: missing font environment")
        else:
            for name, font in fonts.items():
                if not isinstance(font, dict) or not _hash(font.get("sha256")) or not isinstance(font.get("family"), str) or not isinstance(font.get("postScriptName"), str) or type(font.get("index")) is not int or font["index"] < 0:
                    errors.append(f"{label}: invalid font identity for {name}")
    cases = record.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append(f"{label}: cases must be a nonempty list")
        return errors, indexed
    for index, case in enumerate(cases):
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
            errors.append(f"{label}: case {index} has no valid ID")
            continue
        name = case["id"]
        if name in indexed:
            errors.append(f"{label}: duplicate case ID {name}")
            continue
        indexed[name] = case
        if not _hash(case.get("sourceSHA256")):
            errors.append(f"{label}/{name}: missing or invalid sourceSHA256")
        papers = case.get("papers")
        if not isinstance(papers, dict) or not papers:
            errors.append(f"{label}/{name}: missing paper observations")
            continue
        for paper, result in papers.items():
            errors.extend(_validate_observation(result, f"{label}/{name}/{paper}"))
    return errors, indexed


def _validate_observation(result, label):
    if not isinstance(result, dict):
        return [f"{label}: expected a paper observation"]
    errors = []
    if not isinstance(result.get("ok"), bool):
        errors.append(f"{label}: missing Boolean output status")
    if result.get("sourcePreserved") is not True:
        errors.append(f"{label}: source was not confirmed unchanged")
    diagnostics = result.get("diagnostics")
    if not isinstance(diagnostics, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("code"), str) or not row["code"]
        or (row.get("path") is not None and not isinstance(row["path"], str))
        for row in diagnostics
    ):
        errors.append(f"{label}: missing or invalid diagnostics")
    if result.get("ok") is True:
        if not isinstance(result.get("fits"), bool):
            errors.append(f"{label}: missing Boolean paper-fit status")
        for key in ("minPt", "widthPt", "heightPt"):
            if not _number(result.get(key)) or (key != "minPt" and result[key] == 0):
                errors.append(f"{label}: missing or nonfinite {key}")
        for key in ("missing", "outside", "broken"):
            if not isinstance(result.get(key), list) or any(not isinstance(value, str) for value in result[key]):
                errors.append(f"{label}: missing or invalid {key} observations")
    if "overflowInspection" in result:
        inspected = result["overflowInspection"]
        if not isinstance(inspected, dict) or "overflowInspection" in inspected:
            errors.append(f"{label}: invalid overflow inspection")
        else:
            errors.extend(_validate_observation(inspected, label + "/overflowInspection"))
    return errors


def _diagnostics(row):
    # Wording can change through localization or clearer explanations. Code,
    # source location and multiplicity identify the recorded observation.
    return Counter((item["code"], item.get("path")) for item in row["diagnostics"])


def _diagnostic_list(values):
    return [dict(code=code, path=path, count=count)
            for (code, path), count in sorted(values.items(), key=lambda item: (item[0][0], item[0][1] or ""))]


def _clean(row):
    return row["ok"] and row["fits"] and not row["diagnostics"] and not any(row[key] for key in ("missing", "outside", "broken"))


def _identity(record):
    result = {key: record.get(key) if isinstance(record.get(key), str) else None
              for key in ("version", "coreSHA256", "mode", "theme")}
    result["strictEnvironment"] = record.get("strictEnvironment") if isinstance(record.get("strictEnvironment"), bool) else None
    return result


def _environment_identity(environment):
    if not isinstance(environment, dict) or not isinstance(environment.get("fonts"), dict):
        return None
    engine = environment.get("engine")
    if not isinstance(engine, str):
        return None
    return {
        "engine": engine, "version": environment.get(engine),
        "playwrightPython": environment.get("playwrightPython"),
        "pillowPython": environment.get("pillowPython"),
        "fonts": {name: {key: face.get(key) for key in ("family", "index", "postScriptName", "sha256")}
                  for name, face in environment["fonts"].items() if isinstance(face, dict)},
    }


def compare_catalogues(before, after, *, before_version=None, after_version=None,
                       before_core=None, after_core=None, font_tolerance_pt=.05,
                       dimension_tolerance_pt=.25):
    """Return a reviewable report; malformed or incomparable records cannot pass."""
    if not _number(font_tolerance_pt) or not _number(dimension_tolerance_pt):
        raise ValueError("Comparison tolerances must be finite and nonnegative")
    errors_before, first = _validate_record(before, "before")
    errors_after, second = _validate_record(after, "after")
    errors = errors_before + errors_after
    for label, record, version, core in (("before", before, before_version, before_core), ("after", after, after_version, after_core)):
        if not isinstance(record, dict):
            continue
        if version is not None and record.get("version") != version:
            errors.append(f"{label}: version differs from expected {version}")
        if core is not None and record.get("coreSHA256") != core:
            errors.append(f"{label}: coreSHA256 differs from the expected bundle")
    metadata_matches = isinstance(before, dict) and isinstance(after, dict)
    if metadata_matches:
        for key in ("browser", "mode", "theme"):
            old_value, new_value = before.get(key), after.get(key)
            if key == "browser":
                old_value, new_value = _environment_identity(old_value), _environment_identity(new_value)
            if old_value != new_value:
                errors.append(f"{key}: before and after are not comparable")
                metadata_matches = False
    report = {
        "schemaVersion": 1, "kind": "catalogue-regression-comparison",
        "before": _identity(before) if isinstance(before, dict) else {},
        "after": _identity(after) if isinstance(after, dict) else {},
        "tolerances": {"minimumFontPt": font_tolerance_pt, "dimensionPt": dimension_tolerance_pt},
        "scope": "Recorded outcomes, diagnostics and physical dimensions for unchanged sources in matching environments. Full SVG semantics and visual quality require separate checks.",
        "addedIds": sorted(set(second) - set(first)),
        "removedIds": sorted(set(first) - set(second)),
        "validationErrors": errors, "regressions": [], "heightImprovements": [],
        "dimensionChanges": [], "newPasses": [], "newSuccessfulDrawings": [],
        "resolvedDiagnostics": [], "retainedDiagnostics": [],
        "counts": {"beforeDocuments": len(first), "afterDocuments": len(second),
                   "sharedDocuments": len(set(first) & set(second)), "sharedConditions": 0,
                   "retainedDiagnosticConditions": 0},
    }
    if report["removedIds"]:
        errors.append("Previously recorded manuscript IDs are missing from the current catalogue")
    initial_errors = bool(errors)

    def compare_condition(name, paper, old, new, context="proof"):
        key = {"id": name, "paper": paper}
        if context != "proof":
            key["context"] = context
        findings = []
        if old["ok"] and not new["ok"]:
            findings.append({**key, "kind": "drawing-failed"})
        previous_diagnostics, current_diagnostics = _diagnostics(old), _diagnostics(new)
        added = current_diagnostics - previous_diagnostics
        if added:
            findings.append({**key, "kind": "new-diagnostics", "added": _diagnostic_list(added)})
        retained = current_diagnostics & previous_diagnostics
        if retained:
            report["retainedDiagnostics"].append({**key, "diagnostics": _diagnostic_list(retained)})
            if context == "proof":
                report["counts"]["retainedDiagnosticConditions"] += 1
        removed = previous_diagnostics - current_diagnostics
        if removed:
            report["resolvedDiagnostics"].append({**key, "diagnostics": _diagnostic_list(removed)})
        if old["ok"] and new["ok"]:
            if old["fits"] and not new["fits"]:
                findings.append({**key, "kind": "paper-fit-lost"})
            for metric in ("missing", "outside", "broken"):
                added_items = Counter(new[metric]) - Counter(old[metric])
                if added_items:
                    findings.append({**key, "kind": "new-" + metric, "added": sorted(added_items.elements())})
            if old["minPt"] - new["minPt"] > font_tolerance_pt + 1e-9:
                findings.append({**key, "kind": "minimum-font-reduced", "beforePt": old["minPt"], "afterPt": new["minPt"]})
            changed = any(abs(old[metric] - new[metric]) > dimension_tolerance_pt for metric in ("widthPt", "heightPt"))
            if changed:
                dimensions = {**key, "before": {metric: old[metric] for metric in ("widthPt", "heightPt", "minPt")},
                              "after": {metric: new[metric] for metric in ("widthPt", "heightPt", "minPt")}}
                report["dimensionChanges"].append(dimensions)
                saved = old["heightPt"] - new["heightPt"]
                if saved > dimension_tolerance_pt and not findings and context == "proof":
                    report["heightImprovements"].append({**dimensions, "savedPt": round(saved, 6),
                        "savedMm": round(saved * 25.4 / 72, 6), "reductionPercent": round(saved / old["heightPt"] * 100, 3)})
        elif new["ok"]:
            for metric in ("missing", "outside", "broken"):
                if new[metric]:
                    findings.append({**key, "kind": "new-" + metric, "added": new[metric]})
            if context == "proof":
                report["newSuccessfulDrawings"].append(key)
        if context == "proof" and not _clean(old) and _clean(new):
            report["newPasses"].append(key)
        report["regressions"].extend(findings)
        if isinstance(old.get("overflowInspection"), dict) and isinstance(new.get("overflowInspection"), dict):
            compare_condition(name, paper, old["overflowInspection"], new["overflowInspection"], "overflow-inspection")

    if not initial_errors and metadata_matches:
        for name in sorted(set(first) & set(second)):
            old, new = first[name], second[name]
            if old["sourceSHA256"] != new["sourceSHA256"]:
                errors.append(f"{name}: sourceSHA256 changed; outcomes are not a renderer comparison")
                continue
            if old.get("anchors") != new.get("anchors"):
                errors.append(f"{name}: anchors changed; text-presence coverage is not comparable")
                continue
            if set(old["papers"]) != set(new["papers"]):
                errors.append(f"{name}: paper inventory changed")
                continue
            for paper in sorted(old["papers"]):
                previous, current = old["papers"][paper], new["papers"][paper]
                if "overflowInspection" in previous and not current["ok"] and "overflowInspection" not in current:
                    errors.append(f"{name}/{paper}: retained failure lost its overflowInspection measurements")
                    continue
                report["counts"]["sharedConditions"] += 1
                compare_condition(name, paper, previous, current)
    report["heightImprovements"].sort(key=lambda row: (-row["savedPt"], row["id"], row["paper"]))
    report["comparable"] = not errors
    report["passed"] = report["comparable"] and not report["regressions"]
    return report


def file_hash(path):
    checksum = sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
    return checksum.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    for side in ("before", "after"):
        parser.add_argument(f"--{side}-version")
        identity = parser.add_mutually_exclusive_group()
        identity.add_argument(f"--{side}-bundle", type=Path)
        identity.add_argument(f"--{side}-core")
    parser.add_argument("--font-tolerance-pt", type=float, default=.05)
    parser.add_argument("--dimension-tolerance-pt", type=float, default=.25)
    args = parser.parse_args()
    expected = {}
    for side in ("before", "after"):
        bundle = getattr(args, side + "_bundle")
        expected[side + "_version"] = getattr(args, side + "_version")
        expected[side + "_core"] = file_hash(bundle) if bundle else getattr(args, side + "_core")
    report = compare_catalogues(json.loads(args.before.read_text()), json.loads(args.after.read_text()),
        **expected, font_tolerance_pt=args.font_tolerance_pt, dimension_tolerance_pt=args.dimension_tolerance_pt)
    report["recordSHA256"] = {"before": file_hash(args.before), "after": file_hash(args.after)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print("PASS" if report["passed"] else "FAIL", report["counts"]["sharedConditions"], "shared conditions;",
          len(report["regressions"]), "regressions;", len(report["heightImprovements"]), "shorter layouts;",
          len(report["newPasses"]), "new clean passes")
    for error in report["validationErrors"]:
        print("Invalid comparison:", error)
    if report["regressions"]:
        print(json.dumps(report["regressions"], ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
