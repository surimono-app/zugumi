"""Validate new RC39 repairs against exact requests and saved RC38 drawings.

The release must demonstrate the advertised contacts or horizontal gutters,
preserve source meaning and physical type, and retain its explicit controls.
Earlier release stages keep their original baseline-specific validators.
"""

from hashlib import sha256
import json
import xml.etree.ElementTree as ET

from package_oss_handoff import safe_name
from rc37_receipts import same_json
from rc38_receipts import (
    ER_CONTROL_NAMES as PREVIOUS_ER_CONTROLS, SEQUENCE_CONTROL_NAMES, finite, minimum_gutters,
    feature_conditions as previous_conditions,
    validate_stage_receipt as validate_retained_receipt,
)
from reproduce_rc28 import digest
from rc39_keyword_receipts import KEYWORD_TARGETS, keyword_conditions, validate_keyword_receipt
from er_comment_branch_receipts import validate_legacy_comment_branch


FEATURE_PRODUCERS = {
    "sequence-scaled-clearance": "tests/inspect_sequence_scaled_clearance.py",
    "er-horizontal-clearance": "tests/inspect_er_horizontal_clearance.py",
    "sequence-keyword-tab-clearance": "tests/inspect_sequence_keyword_tab_clearance.py",
}
SEQUENCE_CONTROL_NAMES = SEQUENCE_CONTROL_NAMES | {
    "message-horizontal-transform", "message-css-transform", "message-positive-time-transform",
    "message-css-3d-transform",
}
SEQUENCE_TARGETS = {
    f"self-tight-{theme}-scale-125-A5-auto" for theme in ("sumikei", "benigara")
}
ER_TARGETS = {name + "-A5-auto" for name in ("unbroken-auto", "unbroken-tb")}
ER_CONTROL_NAMES = (PREVIOUS_ER_CONTROLS - {"commentless-layout", "four-table-layout"}) | {
    "gap-too-small", "occupied-inner-gap", "horizontal-marker-tangent", "marker-near-inner-edge",
}


def same_geometry(left, right):
    """Allow native floating-point noise and generated node IDs, not layout changes."""
    if finite(left) and finite(right):
        return abs(left - right) <= .0001
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            key == "nodeId" or same_geometry(left[key], right[key]) for key in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same_geometry(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def er_content(row, require):
    """Measure whole records and rendered cell type independently of the summary."""
    tables = row.get("tables")
    require(isinstance(tables, list) and len(tables) > 0, "ER table measurements are missing")
    records, type_sizes = [], []
    for table in tables:
        require(isinstance(table, dict) and isinstance(table.get("name"), str)
                and isinstance(table.get("rows"), list) and isinstance(table.get("colors"), list),
                "ER table identity or row measurements are incomplete")
        attributes = []
        for record in table["rows"]:
            cells = record.get("cells")
            require(isinstance(cells, list) and len(cells) == 4, "ER attribute columns are incomplete")
            values = []
            for cell in cells:
                require(isinstance(cell, dict) and isinstance(cell.get("text"), str)
                        and isinstance(cell.get("kind"), str) and type(cell.get("rowIndex")) is int
                        and isinstance(cell.get("paint"), list), "ER cell content or paint is incomplete")
                if cell["text"].strip():
                    require(finite(cell.get("fontPt")) and cell["fontPt"] > 0,
                            "ER rendered cell type is unmeasured")
                    type_sizes.append(cell["fontPt"])
                paint = [(character, *run[1:]) for run in cell["paint"] for character in run[0]]
                values.append((cell["rowIndex"], cell["kind"], cell["text"], paint))
            attributes.append(values)
        records.append((table["name"], attributes, table["colors"]))
    require(bool(type_sizes), "ER rendered type has no measured cells")
    return sorted(records), min(type_sizes)


def feature_conditions(family):
    if family == "sequence-keyword-tab-clearance":
        return keyword_conditions()
    old_family = {
        "sequence-scaled-clearance": "sequence-self-label-variants",
        "er-horizontal-clearance": "er-identifier-clearance",
    }.get(family)
    if old_family is None:
        raise ValueError("Unknown RC39 feature family: " + family)
    return previous_conditions(old_family)


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    validate_retained_receipt(stage, output, identities, baseline, version, lock)
    family, _engine = stage.name.rsplit("-", 1)
    if family not in FEATURE_PRODUCERS:
        return
    data = json.loads((output / stage.artifact).read_text())

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    producer = FEATURE_PRODUCERS[family]
    require(producer in identities and data.get("producerSHA256") == identities[producer],
            "Feature producer differs from the frozen source")
    require(data.get("developmentOnly") is not True and data.get("targetOnly") is not True,
            "A focused development run is incomplete")
    cases = data.get("cases")
    expected = feature_conditions(family)
    require(isinstance(cases, dict) and set(cases) == set(expected),
            "Feature conditions are missing, unexpected or incomplete")
    folder = (output / stage.artifact).parent
    seen = set()

    def saved_svg(filename, checksum):
        require(isinstance(filename, str), "Saved feature SVG is missing")
        safe_name(filename)
        require(filename not in seen, "Feature conditions reuse a saved SVG path")
        seen.add(filename)
        path = folder / filename
        require(path.is_file() and not path.is_symlink()
                and all(not parent.is_symlink() for parent in path.parents
                        if parent != folder and parent.is_relative_to(folder))
                and digest(path) == checksum, "Saved feature SVG differs from its record")
        try:
            root = ET.fromstring(path.read_bytes())
        except ET.ParseError as error:
            raise ValueError(stage.name + ": Saved feature SVG is malformed") from error
        require(root.tag == "{http://www.w3.org/2000/svg}svg", "Saved feature document is not an SVG")

    if family == "sequence-keyword-tab-clearance":
        validate_keyword_receipt(data, cases, expected, identities, require, saved_svg)
        return

    controls = data.get("directControls")
    control_names = SEQUENCE_CONTROL_NAMES if family == "sequence-scaled-clearance" else ER_CONTROL_NAMES
    require(isinstance(controls, dict) and set(controls) == control_names,
            "Transaction controls are missing or incomplete")
    for name, row in controls.items():
        require(isinstance(row, dict), "Transaction control is malformed")
        if family == "sequence-scaled-clearance":
            require(row.get("passed") is True and row.get("kind") == name,
                    "Scaled self-message transaction control failed")
            source = cases["self-tight-sumikei-scale-125-A5-auto"]["source"]
            if name == "source-mismatch":
                source = source.replace("InventoryTransactionReady", "DifferentTransactionReady")
            elif name == "actor-alias":
                source = source.replace("受付窓口", "別の窓口")
            require(row.get("source") == source
                    and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                    "Scaled self-message control source differs")
            require(row.get("applied") is (name == "available")
                    and row.get("unchanged") is (name != "available"),
                    "Scaled self-message control did not reach its expected decision")
            require(all(type(row.get(field)) is int and row[field] >= 0 for field in ("trips", "writes")),
                    "Scaled self-message fault counters are missing")
            if name in ("available", "idempotent"):
                require(isinstance(row.get("audit"), dict) and row["audit"].get("contacts") == [],
                        "Scaled self-message positive control retained contacts")
            if name == "idempotent":
                require(row.get("firstApplied") is True, "Idempotence setup did not apply")
            if "failure" in name or name == "late-frame-curve-clipping":
                require(row["trips"] > 0, "Scaled self-message fault was not reached")
            if name in ("available", "late-measurement-failure", "write-failure", "late-frame-curve-clipping"):
                require(row["writes"] > 0, "Scaled self-message control did not reach a write")
            require(isinstance(row.get("beforeFrameMembers"), list)
                    and same_json(row["beforeFrameMembers"], row.get("afterFrameMembers")),
                    "Scaled self-message repair changed frame membership")
            for phase in ("before", "after"):
                saved_svg(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
            require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                    "Scaled self-message rollback differs from its saved drawings")
        else:
            source = cases["unbroken-auto-A5-auto"]["source"]
            if name == "missing-source":
                source = ""
            elif name == "mismatched-record":
                source = source.replace("paymentRequestIdentifier", "otherRequestIdentifier")
            elif name == "authored-comment":
                source = source.replace("決済を再照会するための受付番号", "決済を再照会する<br/>ための受付番号")
            elif name == "duplicate-entity":
                source += "\n PURCHASE {\n string anotherIdentifier\n }\n"
            require(row.get("source") == source
                    and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                    "ER direct control source differs")
            require(row.get("setup") == "RC38 saved row geometry, root scale removed, row-padding marker cleared before direct full-padding call",
                    "ER direct control setup is not identified")
            for phase in ("before", "after"):
                saved_svg(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
            require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row.get("unchanged"),
                    "ER rollback differs from its saved drawings")
            require(row.get("accepted") is (name == "positive"),
                    "ER control did not reach its expected decision")
            if name == "positive":
                require(row.get("unchanged") is False and row.get("secondAccepted") is False
                        and row.get("secondUnchanged") is True,
                        "Repeated ER padding changed the drawing")
            else:
                require(row.get("unchanged") is True and row.get("attributesRestored") is True,
                        "Rejected ER padding failed to restore the original drawing")
            if name.endswith("rollback"):
                require(type(row.get("trips")) is int and row["trips"] > 0,
                        "ER rollback control did not reach its fault")

    improved = set()
    for name, pair in cases.items():
        source_file, request = expected[name]
        require(isinstance(pair, dict) and pair.get("sourceFile") == source_file
                and source_file in identities and isinstance(pair.get("source"), str),
                "Feature source must identify its frozen fixture")
        require(sha256(pair["source"].encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Feature source differs from its frozen fixture")
        require(same_json(pair.get("request"), request), "Feature request differs from its named condition")
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True
                    and isinstance(row.get("fits"), bool), "Feature rendering is incomplete")
            require(all(finite(row.get(key)) and row[key] > 0 for key in ("widthPt", "heightPt")),
                    "Feature dimensions must be finite and positive")
            saved_svg(row.get("svgFile"), row.get("svgSHA256"))
        before, after = pair["before"], pair["after"]
        require(not before["fits"] or after["fits"], "Feature repair lost an established paper fit")
        if family == "sequence-scaled-clearance":
            for row in (before, after):
                require(isinstance(row.get("messageInkContacts"), list)
                        and isinstance(row.get("allCaptionContacts"), list),
                        "Sequence contact measurements are missing")
                require(same_json(row["messageInkContacts"], row.get("reopenedMessageInkContacts"))
                        and same_json(row["allCaptionContacts"], row.get("reopenedCaptionContacts")),
                        "Saved sequence contacts differ from the live drawing")
                require(finite(row.get("minPaintPt")) and row["minPaintPt"] > 0
                        and isinstance(row.get("savedAudit"), dict)
                        and row["savedAudit"].get("complete") is True,
                        "Sequence physical type or saved readability is incomplete")
            for field in ("semanticEvents", "semanticFrames", "frameMembers", "messages", "activations", "actorRows", "fragmentRows", "eventTimeCoordinates"):
                require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)),
                        "Sequence source meaning changed: " + field)
            require(type(before.get("actors")) is int and before["actors"] > 0
                    and after.get("actors") == before["actors"], "Sequence participant count changed")
            require(after["minPaintPt"] >= before["minPaintPt"] - .01, "Sequence physical type became smaller")
            contacts = lambda row: {json.dumps(value, sort_keys=True) for value in row["messageInkContacts"]}
            captions = lambda row: {(value["condition"], value["kind"], value["index"])
                                    for value in row["allCaptionContacts"]}
            require(contacts(after) <= contacts(before) and captions(after) <= captions(before),
                    "Sequence repair introduced another contact")
            if request["paperFit"] == "fixed" or request["appearance"]:
                require(isinstance(before.get("canonicalSHA256"), str)
                        and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                        "Explicit sequence presentation changed")
            elif len(after["messageInkContacts"]) < len(before["messageInkContacts"]):
                improved.add(name)
        else:
            if validate_legacy_comment_branch(name, pair, folder, require):
                improved.add(name)
                continue
            if not before.get("reopenedPadding", {}).get("complete"):
                require(name.startswith("unbroken-limit-") and not before["fits"] and not after["fits"]
                        and after.get("reopenedPadding", {}).get("complete") is False,
                        "An incomplete ER control was promoted to a measured repair")
                require(any(item.get("code") == "paper.overflow" for item in after.get("diagnostics", [])),
                        "The retained ER width limit lost its overflow diagnostic")
                continue
            old_vertical, old_horizontal = minimum_gutters(before, require)
            vertical, horizontal = minimum_gutters(after, require)
            old_content, old_type = er_content(before, require)
            content, physical_type = er_content(after, require)
            require(same_json(old_content, content), "ER record association, full text or paint changed")
            require(physical_type >= old_type - .01, "ER rendered cell type became smaller")
            for field in ("text", "edges"):
                require(field in before and field in after and same_json(before[field], after[field]),
                        "ER diagram meaning changed: " + field)
            for row in (before, after):
                require(isinstance(row.get("routes"), dict)
                        and isinstance(row["routes"].get("endpoints"), list),
                        "ER relationship endpoint measurements are missing")
                for field in ("crossingPairs", "nodeTraversals"):
                    require(isinstance(row["routes"].get(field), list),
                            "ER route measurement is incomplete: " + field)
            require(same_json(before["routes"]["endpoints"], after["routes"]["endpoints"]),
                    "ER relationship endpoint ownership changed")
            require(all(len(after["routes"][field]) <= len(before["routes"][field])
                        for field in ("crossingPairs", "nodeTraversals")),
                    "ER repair introduced a route crossing")
            require(vertical >= old_vertical - .05 and horizontal >= old_horizontal - .05,
                    "ER clearance became smaller")
            require(finite(before.get("native", {}).get("smallestTextPt"))
                    and finite(after.get("native", {}).get("smallestTextPt"))
                    and after["native"]["smallestTextPt"] >= before["native"]["smallestTextPt"] - .01,
                    "ER physical type became smaller or unmeasured")
            if request["fit"] == "fixed" or "appearance" in request or "theme" in request:
                for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics"):
                    require(field in before and field in after
                            and same_geometry(before[field], after[field]),
                            "Explicit ER presentation changed: " + field)
            if name in ER_TARGETS:
                require(old_horizontal < 1.48 and horizontal >= 1.48 and vertical >= 1.48,
                        "ER horizontal clearance repair was not established")
                require(after["fits"] and before["fits"]
                        and after["widthPt"] <= before["widthPt"] + .02,
                        "ER horizontal repair enlarged the drawing or lost paper fit")
                improved.add(name)
    targets = SEQUENCE_TARGETS if family == "sequence-scaled-clearance" else ER_TARGETS
    require(targets <= improved, "An advertised repair was not demonstrated")
