"""Shared saved-file and source checks for the new RC40 focused receipts."""

from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET

from package_oss_handoff import safe_name
from rc37_receipts import same_json
from rc38_receipts import finite
from reproduce_rc28 import digest
from verify_rc24 import canonical_svg_signature


def canonical_checksum(root):
    signature = canonical_svg_signature(ET.tostring(root, encoding="unicode"))
    return sha256(json.dumps(signature, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def saved_dimensions(root, row, require):
    """Bind positive paper dimensions to the saved SVG, including its viewBox."""
    for attribute, field in (("width", "widthPt"), ("height", "heightPt")):
        value = root.get(attribute)
        match = re.fullmatch(r"([+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)pt", value or "")
        require(match is not None, "Saved SVG has no physical point dimension: " + attribute)
        points = float(match[1])
        # Client rectangles can round a declared point extent to a browser
        # subpixel. Keep that small tolerance separate from exact SVG metadata.
        require(finite(points) and points > 0 and finite(row.get(field))
                and abs(points - row[field]) <= .02, "Saved SVG dimension differs from its measurement: " + attribute)
        require(isinstance(row.get("dimensions"), dict) and finite(row["dimensions"].get(field))
                and abs(points - row["dimensions"][field]) <= .0001,
                "Saved SVG dimension differs from its declared summary: " + attribute)
    try:
        view = [float(value) for value in re.split(r"[\s,]+", root.get("viewBox", "").strip())]
    except ValueError as error:
        raise ValueError("Saved SVG viewBox is malformed") from error
    require(len(view) == 4 and all(finite(value) for value in view) and view[2] > 0 and view[3] > 0,
            "Saved SVG viewBox is not finite and positive")
    require(root.get("transform") is None and not re.search(r"(?:^|;)\s*transform\s*:", root.get("style", ""), re.I),
            "Saved SVG has an unmeasured root transform")
    dimensions = row.get("dimensions")
    require(isinstance(dimensions, dict) and all(finite(dimensions.get(field))
            and abs(dimensions[field] - row[field]) <= .02 for field in ("widthPt", "heightPt")),
            "Saved SVG dimension summaries differ")


def file_reader(folder, require):
    seen = set()

    def read(filename, checksum, *, svg=True):
        require(isinstance(filename, str) and isinstance(checksum, str)
                and re.fullmatch(r"[0-9a-f]{64}", checksum), "Saved file identity is incomplete")
        safe_name(filename)
        require(filename not in seen, "Focused conditions reuse a saved file")
        seen.add(filename)
        path = folder / filename
        require(path.is_file() and not path.is_symlink()
                and not any(parent.is_symlink() for parent in path.parents), "Saved file is not a regular file")
        require(digest(path) == checksum, "Saved file differs from its receipt")
        if not svg:
            return path.read_bytes()
        try:
            root = ET.fromstring(path.read_bytes())
        except ET.ParseError as error:
            raise ValueError("Saved SVG is malformed") from error
        require(root.tag == "{http://www.w3.org/2000/svg}svg", "Saved drawing has no SVG root")
        return root

    return read


def bind_pairs(data, expected, identities, require, read):
    cases = data.get("cases")
    require(isinstance(cases, dict) and set(cases) == set(expected), "Focused request matrix is incomplete")
    if "conditions" in data:
        require(type(data["conditions"]) is int and data["conditions"] == len(expected), "Condition count differs")
    roots = {}
    for name, (source_file, request) in expected.items():
        pair = cases[name]
        require(isinstance(pair, dict) and pair.get("sourceFile") == source_file
                and source_file in identities and isinstance(pair.get("source"), str), "Source fixture identity is incomplete")
        require(sha256(pair["source"].encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Source fixture differs from the frozen input")
        require(same_json(pair.get("request"), request), "Request differs from its named condition")
        roots[name] = {}
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True and type(row.get("fits")) is bool,
                    "Focused rendering has incomplete source or fit measurements")
            require(all(finite(row.get(key)) and row[key] > 0 for key in ("widthPt", "heightPt")),
                    "Focused dimensions are not finite and positive")
            roots[name][phase] = read(row.get("svgFile"), row.get("svgSHA256"))
            saved_dimensions(roots[name][phase], row, require)
            if "canonicalSHA256" in row:
                require(row["canonicalSHA256"] == canonical_checksum(roots[name][phase]),
                        "Canonical drawing identity differs from the saved SVG")
        require(not pair["before"]["fits"] or pair["after"]["fits"], "Focused result lost an accepted paper fit")
    return cases, roots


def compare_contacts(before, after, field, require):
    require(isinstance(before.get(field), list) and isinstance(after.get(field), list), "Contact measurements are incomplete: " + field)
    def identities(row):
        if field == "allCaptionContacts":
            require(all(isinstance(value, dict) and all(key in value for key in ("condition", "kind", "index"))
                        for value in row[field]), "Caption contact identity is incomplete")
            return {(value["condition"], value["kind"], value["index"]) for value in row[field]}
        return {json.dumps(value, sort_keys=True) for value in row[field]}
    old, current = identities(before), identities(after)
    require(current <= old, "Focused result introduced a contact: " + field)


def source_input_hashes(data, identities, expected, require):
    hashes = data.get("inputSHA256")
    require(isinstance(hashes, dict) and set(hashes) == set(expected), "Source input hash inventory is incomplete")
    require(all(name in identities and identities[name] == value for name, value in hashes.items()),
            "A focused source input differs from the frozen source")


def sequence_invariants(before, after, require):
    for field in ("semanticEvents", "semanticFrames", "frameMembers", "messages", "activations", "actorRows", "fragmentRows"):
        require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)),
                "Sequence meaning changed: " + field)
    require(type(before.get("actors")) is int and before["actors"] > 0 and after.get("actors") == before["actors"],
            "Sequence participant count changed")
    require(finite(before.get("minPaintPt")) and finite(after.get("minPaintPt"))
            and after["minPaintPt"] >= 7.99 and after["minPaintPt"] >= before["minPaintPt"] - .01,
            "Sequence physical type became smaller")
    compare_contacts(before, after, "messageInkContacts", require)
    compare_contacts(before, after, "allCaptionContacts", require)
