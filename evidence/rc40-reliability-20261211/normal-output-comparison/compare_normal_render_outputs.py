#!/usr/bin/env python3
"""Compare saved, non-injected ER cases without launching a browser.

This is an evidence-analysis utility, not an acceptance validator. It records
literal differences before applying narrowly described identity correspondence.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops


GENERATED_ID = re.compile(r"zg-[A-Za-z0-9]+-\d+-\d+\Z")
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
PATH_TOKEN = re.compile(r"[A-Za-z]|" + NUMBER)
EXCLUDED_PHASE_FIELDS = ("elapsedMs", "svgFile", "svgSHA256", "pngFile", "pngSHA256")
IDENTITY_FIELDS = (
    "kind", "version", "baselineVersion", "baselineCoreSHA256",
    "baselineModuleSHA256", "measurementSHA256", "browser",
    "strictEnvironment", "conditions", "targetOnly",
)


def digest(raw):
    return sha256(raw).hexdigest()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def read_receipt(path):
    raw = path.read_bytes()
    def reject_constant(value):
        raise ValueError("Non-finite JSON number: " + value)
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant), {
        "path": str(path), "sha256": digest(raw), "sizeBytes": len(raw),
    }


def saved_artifact(receipt_path, phase, kind):
    name, claimed = phase.get(kind + "File"), phase.get(kind + "SHA256")
    if name is None and claimed is None:
        return None
    if not isinstance(name, str) or not isinstance(claimed, str):
        raise ValueError("Incomplete " + kind + " artifact declaration")
    base = receipt_path.parent.resolve()
    path = (base / name).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError("Artifact escapes receipt directory or is absent: " + name)
    raw = path.read_bytes()
    actual = digest(raw)
    if actual != claimed:
        raise ValueError("Artifact hash mismatch: " + str(path))
    return path, raw, {"file": name, "sha256": actual, "sizeBytes": len(raw)}


def svg_identity(raw):
    # Preserve comments, processing instructions, text, and tails in comparisons.
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(raw, parser=parser)
    mapping = {}
    authored = []
    seen = set()
    for index, element in enumerate(root.iter()):
        value = element.get("id")
        if value is None:
            continue
        if value in seen:
            raise ValueError("Duplicate SVG id: " + value)
        seen.add(value)
        if GENERATED_ID.fullmatch(value):
            mapping[value] = "__zugumi_comparison_id_" + str(index) + "__"
        else:
            authored.append(value)
    if any(value.encode() in raw for value in mapping.values()):
        raise ValueError("Comparison ID token already exists in SVG")
    return root, mapping, authored


def replace_ids(value, mapping):
    if not isinstance(value, str):
        return value
    for old in sorted(mapping, key=len, reverse=True):
        value = re.sub(r"(?<![\w-])" + re.escape(old) + r"(?![\w-])", mapping[old], value)
    return value


def normalize_json_ids(value, mapping):
    if isinstance(value, dict):
        return {key: normalize_json_ids(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_json_ids(item, mapping) for item in value]
    return replace_ids(value, mapping)


def differences(left, right, path=""):
    rows = []
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            where = path + "/" + key.replace("~", "~0").replace("/", "~1")
            if key not in left or key not in right:
                rows.append({"path": where, "type": "key-presence", "oldPresent": key in left, "newPresent": key in right})
            else:
                rows.extend(differences(left[key], right[key], where))
    elif isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            rows.append({"path": path, "type": "list-length", "old": len(left), "new": len(right)})
        for index, (a, b) in enumerate(zip(left, right)):
            rows.extend(differences(a, b, path + "/" + str(index)))
    elif (isinstance(left, (int, float)) and not isinstance(left, bool)
          and isinstance(right, (int, float)) and not isinstance(right, bool)):
        if left != right:
            rows.append({"path": path, "type": "number", "old": left, "new": right, "absoluteDifference": abs(left - right)})
    elif type(left) is type(right) and left == right:
        return rows
    else:
        rows.append({"path": path, "type": "value", "old": left, "new": right})
    return rows


def measurement_summary(rows, tolerance):
    numeric = [row for row in rows if row["type"] == "number"]
    other = [row for row in rows if row["type"] != "number"]
    maximum = max((row["absoluteDifference"] for row in numeric), default=0)
    return {
        "exact": not rows,
        "numericDifferenceCount": len(numeric),
        "maximumAbsoluteNumericDifference": maximum,
        "nonNumericDifferenceCount": len(other),
        "numericToleranceForSeparateAssessment": tolerance,
        "withinNumericToleranceAndOtherwiseExact": not other and maximum <= tolerance,
        "differenceCountByTopLevelField": dict(sorted(Counter(row["path"].split("/")[1] for row in rows).items())),
        "differences": rows,
    }


def parse_explicit_mc_path(value):
    tokens, position = [], 0
    for match in PATH_TOKEN.finditer(value):
        if value[position:match.start()].strip(" ,\t\r\n"):
            return None
        tokens.append(match.group())
        position = match.end()
    if value[position:].strip(" ,\t\r\n"):
        return None
    result, index = [], 0
    while index < len(tokens):
        command = tokens[index]
        index += 1
        count = {"M": 2, "C": 6}.get(command)
        if count is None or index + count > len(tokens):
            return None
        try:
            values = tuple(Decimal(item) for item in tokens[index:index + count])
        except Exception:
            return None
        if not all(item.is_finite() for item in values):
            return None
        result.append((command, values))
        index += count
    return result or None


def prove_same_straight_cubic_locus(left, right):
    """A separate exact Decimal proof, never used for ID-only equality.

    Accept only explicit absolute M/C paths. Every command and endpoint must
    match, and each old/new cubic must have strictly ordered control points on
    the same horizontal or vertical line. No numeric tolerance is used.
    """
    old, new = parse_explicit_mc_path(left), parse_explicit_mc_path(right)
    if old is None or new is None or len(old) != len(new):
        return None
    endpoint, cubics, changed, maximum = None, 0, 0, Decimal(0)
    endpoints = []
    for (command, values), (new_command, new_values) in zip(old, new):
        if command != new_command:
            return None
        if command == "M":
            if values != new_values:
                return None
            endpoint = values
        else:
            if endpoint is None or values[-2:] != new_values[-2:]:
                return None
            end = values[-2:]
            for controls in (values, new_values):
                points = [endpoint, controls[:2], controls[2:4], end]
                if all(point[0] == endpoint[0] for point in points):
                    axis = 1
                elif all(point[1] == endpoint[1] for point in points):
                    axis = 0
                else:
                    return None
                coords = [point[axis] for point in points]
                if not (all(a < b for a, b in zip(coords, coords[1:]))
                        or all(a > b for a, b in zip(coords, coords[1:]))):
                    return None
            for a, b in zip(values[:4], new_values[:4]):
                if a != b:
                    changed += 1
                    maximum = max(maximum, abs(a - b))
            endpoint = end
            cubics += 1
        endpoints.append([command, *[str(value) for value in endpoint]])
    return {
        "proof": "exact-axis-aligned-strictly-monotone-cubic-locus",
        "cubicSegmentCount": cubics,
        "changedControlCoordinateCount": changed,
        "maximumControlCoordinateDifference": str(maximum),
        "commandsAndEndpointsSHA256": digest(json_bytes(endpoints)),
        "numericTolerance": 0,
        "pixelIdentityClaimed": False,
    }


def compare_svg(old_artifact, new_artifact):
    _, old_raw, old_meta = old_artifact
    _, new_raw, new_meta = new_artifact
    old_root, old_ids, old_authored = svg_identity(old_raw)
    new_root, new_ids, new_authored = svg_identity(new_raw)
    old_text = replace_ids(old_raw.decode("utf-8"), old_ids)
    new_text = replace_ids(new_raw.decode("utf-8"), new_ids)
    old_elements, new_elements = list(old_root.iter()), list(new_root.iter())
    changes = []
    if len(old_elements) != len(new_elements):
        changes.append({"type": "element-count", "old": len(old_elements), "new": len(new_elements)})
    for index, (left, right) in enumerate(zip(old_elements, new_elements)):
        left_tag, right_tag = str(left.tag), str(right.tag)
        if left.tag != right.tag or len(left) != len(right):
            changes.append({"type": "structure", "elementIndex": index, "oldTag": left_tag, "newTag": right_tag, "oldChildren": len(left), "newChildren": len(right)})
        for key in sorted(left.attrib.keys() | right.attrib.keys()):
            a, b = replace_ids(left.get(key), old_ids), replace_ids(right.get(key), new_ids)
            if a == b:
                continue
            change = {"type": "attribute", "elementIndex": index, "tag": left_tag, "attribute": key}
            proof = None
            if key == "d" and left.tag == right.tag and left_tag.endswith("}path") and a is not None and b is not None:
                proof = prove_same_straight_cubic_locus(a, b)
            if proof is not None:
                change.update(oldSHA256=digest(a.encode()), newSHA256=digest(b.encode()), straightCubicLocusProof=proof)
            else:
                change.update(old=a, new=b)
            changes.append(change)
        for key in ("text", "tail"):
            a, b = replace_ids(getattr(left, key), old_ids), replace_ids(getattr(right, key), new_ids)
            if a != b:
                changes.append({"type": key, "elementIndex": index, "old": a, "new": b})
    proved = [row for row in changes if "straightCubicLocusProof" in row]
    return {
        "old": old_meta, "new": new_meta,
        "rawBytesEqual": old_raw == new_raw,
        "oldGeneratedIdCount": len(old_ids), "newGeneratedIdCount": len(new_ids),
        "oldAuthoredIdsUnnormalized": old_authored, "newAuthoredIdsUnnormalized": new_authored,
        "generatedIdNormalizedBytesEqual": old_text == new_text,
        "oldGeneratedIdNormalizedSHA256": digest(old_text.encode()),
        "newGeneratedIdNormalizedSHA256": digest(new_text.encode()),
        "generatedIdNormalizedXmlExact": not changes,
        "xmlDifferences": changes,
        "straightCubicLocusProofCount": len(proved),
        "provedCubicSegmentCount": sum(row["straightCubicLocusProof"]["cubicSegmentCount"] for row in proved),
        "onlyProvedStraightCubicDifferences": bool(changes) and len(proved) == len(changes),
    }, old_ids, new_ids


def compare_png(old_artifact, new_artifact):
    if old_artifact is None and new_artifact is None:
        return None
    if old_artifact is None or new_artifact is None:
        return {"sameAvailability": False, "rawBytesEqual": False, "decodedRgbaExact": False}
    old_path, old_raw, old_meta = old_artifact
    new_path, new_raw, new_meta = new_artifact
    with Image.open(old_path) as old_image, Image.open(new_path) as new_image:
        old_rgba, new_rgba = old_image.convert("RGBA"), new_image.convert("RGBA")
        same_size = old_rgba.size == new_rgba.size
        same_pixels = same_size and old_rgba.tobytes() == new_rgba.tobytes()
        bbox = None
        if same_size and not same_pixels:
            bbox = ImageChops.difference(old_rgba, new_rgba).getbbox(alpha_only=False)
        return {
            "old": old_meta, "new": new_meta, "sameAvailability": True,
            "rawBytesEqual": old_raw == new_raw,
            "oldSize": list(old_rgba.size), "newSize": list(new_rgba.size),
            "oldMode": old_image.mode, "newMode": new_image.mode,
            "decodedRgbaExact": same_pixels,
            "oldDecodedRgbaSHA256": digest(old_rgba.tobytes()),
            "newDecodedRgbaSHA256": digest(new_rgba.tobytes()),
            "differentPixelBounds": bbox,
        }


def source_contract(old_root, new_root, producer, old_receipt, new_receipt):
    result = {"producer": producer, "functions": {}}
    parsed = []
    for label, root, receipt in (("old", old_root, old_receipt), ("new", new_root, new_receipt)):
        path = root / producer
        raw = path.read_bytes()
        if digest(raw) != receipt["producerSHA256"]:
            raise ValueError(label + " producer source does not match receipt")
        head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
        status = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True)
        result[label] = {"root": str(root), "commit": head, "producerSHA256": digest(raw), "workingTreeStatus": status}
        parsed.append({node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))})
    for function in ("cases", "run"):
        a, b = parsed[0][function], parsed[1][function]
        result["functions"][function] = {"astExact": a == b, "oldAstSHA256": digest(a.encode()), "newAstSHA256": digest(b.encode())}
        if a != b:
            raise ValueError("Normal producer function AST differs: " + function)
    return result


def compare(args):
    old, old_meta = read_receipt(args.old_receipt)
    new, new_meta = read_receipt(args.new_receipt)
    checks = []
    def require(condition, name):
        checks.append({"name": name, "passed": bool(condition)})
        if not condition:
            raise ValueError("Comparison contract failed: " + name)
    for key in IDENTITY_FIELDS:
        require(key in old and key in new and old[key] == new[key], "exact receipt identity: " + key)
    require(old["strictEnvironment"] is True, "strict environment")
    for label, receipt in (("old", old), ("new", new)):
        require(receipt["passed"] is True, label + " producer passed")
        for key in ("failures", "pageErrors", "externalRequests"):
            require(receipt[key] == [], label + " empty " + key)
        require(receipt["conditions"] == len(receipt["cases"]), label + " declared condition count")
    require(list(old["cases"]) == list(new["cases"]), "case keys and order")
    sources = source_contract(args.old_source, args.new_source, args.producer, old, new)
    rows = []
    for case, old_case in old["cases"].items():
        new_case = new["cases"][case]
        require({k: v for k, v in old_case.items() if k not in ("before", "after")} == {k: v for k, v in new_case.items() if k not in ("before", "after")}, "case source and request: " + case)
        for phase in ("before", "after"):
            a, b = old_case[phase], new_case[phase]
            old_svg, new_svg = saved_artifact(args.old_receipt, a, "svg"), saved_artifact(args.new_receipt, b, "svg")
            require(old_svg is not None and new_svg is not None, "saved SVG present: " + case + "/" + phase)
            svg, old_ids, new_ids = compare_svg(old_svg, new_svg)
            x = normalize_json_ids({k: v for k, v in a.items() if k not in EXCLUDED_PHASE_FIELDS}, old_ids)
            y = normalize_json_ids({k: v for k, v in b.items() if k not in EXCLUDED_PHASE_FIELDS}, new_ids)
            metrics = measurement_summary(differences(x, y), args.numeric_tolerance)
            png = compare_png(saved_artifact(args.old_receipt, a, "png"), saved_artifact(args.new_receipt, b, "png"))
            rows.append({"case": case, "phase": phase, "svg": svg, "measurements": metrics, "png": png})
    summary = {}
    for phase in ("before", "after", "both"):
        selected = [row for row in rows if phase == "both" or row["phase"] == phase]
        pngs = [row["png"] for row in selected if row["png"] is not None]
        summary[phase] = {
            "phaseCount": len(selected),
            "svgRawBytesEqual": sum(row["svg"]["rawBytesEqual"] for row in selected),
            "svgGeneratedIdNormalizedBytesEqual": sum(row["svg"]["generatedIdNormalizedBytesEqual"] for row in selected),
            "svgGeneratedIdNormalizedXmlExact": sum(row["svg"]["generatedIdNormalizedXmlExact"] for row in selected),
            "svgOnlyProvedStraightCubicDifferences": sum(row["svg"]["onlyProvedStraightCubicDifferences"] for row in selected),
            "svgUnexplainedXmlDifferences": sum(not row["svg"]["generatedIdNormalizedXmlExact"] and not row["svg"]["onlyProvedStraightCubicDifferences"] for row in selected),
            "provedStraightCubicPathCount": sum(row["svg"]["straightCubicLocusProofCount"] for row in selected),
            "provedStraightCubicSegmentCount": sum(row["svg"]["provedCubicSegmentCount"] for row in selected),
            "measurementExact": sum(row["measurements"]["exact"] for row in selected),
            "numericDifferenceCount": sum(row["measurements"]["numericDifferenceCount"] for row in selected),
            "maximumAbsoluteNumericDifference": max((row["measurements"]["maximumAbsoluteNumericDifference"] for row in selected), default=0),
            "nonNumericDifferenceCount": sum(row["measurements"]["nonNumericDifferenceCount"] for row in selected),
            "measurementWithinNumericToleranceAndOtherwiseExact": sum(row["measurements"]["withinNumericToleranceAndOtherwiseExact"] for row in selected),
            "pngPairs": len(pngs), "pngRawBytesEqual": sum(png["rawBytesEqual"] for png in pngs),
            "pngDecodedRgbaExact": sum(png["decodedRgbaExact"] for png in pngs),
        }
    return {
        "kind": "saved-normal-render-output-comparison", "schemaVersion": 1,
        "createdAtUTC": datetime.now(timezone.utc).isoformat(),
        "comparisonToolSHA256": digest(Path(__file__).read_bytes()),
        "oldReceipt": old_meta, "newReceipt": new_meta,
        "oldCoreSHA256": old["coreSHA256"], "newCoreSHA256": new["coreSHA256"],
        "oldModuleSHA256": old["moduleSHA256"], "newModuleSHA256": new["moduleSHA256"],
        "baselineCoreSHA256": old["baselineCoreSHA256"], "baselineModuleSHA256": old["baselineModuleSHA256"],
        "browser": old["browser"], "measurementSHA256": old["measurementSHA256"],
        "sourceContract": sources,
        "method": {
            "caseScope": "normal cases only; fault injection and direct controls excluded",
            "phases": {"before": "unchanged RC39 baseline control", "after": "old and new RC40 candidates"},
            "artifactHashesVerifiedBeforeComparison": True,
            "generatedIds": "Only zg-[A-Za-z0-9]+-digits-digits ids and exact token references map to the same XML element ordinal. Authored ids are not normalized.",
            "svgByteComparison": "Raw bytes first, then UTF-8 bytes after generated-id token replacement only; no whitespace, language, geometry, style or path normalization.",
            "svgXmlComparison": "Element order, attributes, text, tails, comments and processing instructions retained. Separate exact Decimal proof may explain changed explicit M/C axis-aligned monotone cubics; it never counts as byte or XML identity.",
            "excludedMeasurementTopLevelFields": list(EXCLUDED_PHASE_FIELDS),
            "measurementComparison": "Exact scalar comparison after the same generated-id mapping. Numeric difference counts and maximum are retained before the separate tolerance assessment.",
            "numericTolerance": args.numeric_tolerance,
            "pngComparison": "Raw bytes, then exact decoded RGBA byte arrays with equal dimensions. No threshold or color resampling.",
        },
        "checks": checks, "integrityAndContractPassed": True,
        "summary": summary, "cases": rows,
        "browserRunsPerformed": 0, "completeAcceptance": False,
        "acceptanceStageContribution": 0,
        "limitations": [
            "This compares only saved normal cases from the two named receipts; it does not certify other cases or engines.",
            "PNG identity is established only where both producers saved PNG files.",
            "Equal curve locus is not a claim that differing SVG strings or browser rasterization are identical.",
            "No historical native crash cause or full acceptance outcome is inferred.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-receipt", required=True, type=Path)
    parser.add_argument("--new-receipt", required=True, type=Path)
    parser.add_argument("--old-source", required=True, type=Path)
    parser.add_argument("--new-source", required=True, type=Path)
    parser.add_argument("--producer", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--numeric-tolerance", type=float, default=0.0001)
    args = parser.parse_args()
    if not math.isfinite(args.numeric_tolerance) or args.numeric_tolerance < 0:
        parser.error("numeric tolerance must be finite and nonnegative")
    for key in ("old_receipt", "new_receipt", "old_source", "new_source", "output"):
        setattr(args, key, getattr(args, key).resolve())
    result = compare(args)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(args.output), "sha256": digest(args.output.read_bytes()), "summary": result["summary"], "completeAcceptance": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
