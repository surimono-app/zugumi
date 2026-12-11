"""Independently bind the opt-in staggered ER policy to its saved drawings.

The policy retains source-owned side ports and LR center order. Its complete
tables occupy disjoint vertical bands; horizontal table ranges may overlap.
"""

from copy import deepcopy
from hashlib import sha256
import json
import math
import re

from er_plain_branch_receipts import validate_saved_plain_branch_geometry
from rc37_receipts import same_json
from rc39_receipts import same_geometry
from rc40_er_receipts import records_equal
from rc40_er_saved import validate_saved_er_phase
from rc40_er_source import classes, source_records, tag
from rc40_receipt_common import file_reader, saved_dimensions

TARGET = "fixtures/rc32-er-cases/branch-unbroken-control.mmd"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
BASELINE_CORE = "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"
BASELINE_MODULE = "f0aac092d311941db3ac13d764595e7d9c1bde19bcee1a7b0297760811a353bd"
TARGETS = {"long-word-A5-auto-8", "long-word-A5-auto-9", "long-word-A5-auto-10"}
DYNAMIC_TARGETS = {"long-word-scale-075", "long-word-scale-125"}
CONTROL_NAMES = {
    "positive-8", "positive-9", "positive-10", "source-empty", "source-type", "source-name", "source-key",
    "source-comment", "source-relation", "source-cardinality", "source-caption", "source-direction", "duplicate-entity",
    "unknown-child", "unknown-route", "unknown-marker", "duplicate-node-id", "duplicate-relation-id", "heavy-rule",
    "node-opacity", "outer-opacity", "node-visibility", "outer-display", "body-tspan-stroke", "caption-tspan-stroke",
    "height-limit", "width-limit", "invalid-paper",
    "late-route-throw", "late-measurement-throw", "namespace-rollback", "late-route-geometry", "late-node-geometry",
    "late-row-geometry", "late-marker-paint", "late-text", "late-caption", "late-final-identity",
}
FAULT_CONTROLS = {name for name in CONTROL_NAMES if name.startswith("late-")} | {"namespace-rollback"}


def staggered_branch_conditions():
    """Keep the accepted public requests independent of the browser producer."""
    base = dict(paper="A5", fit="auto", orientation="preserve", minFontSizePt=8, erRankPolicy="staggered")
    result = {f"long-word-{paper}-auto-{floor}": (TARGET, {**base, "paper": paper, "minFontSizePt": floor})
              for paper, floors in (("A4", (8, 10)), ("A5", (8, 9, 10))) for floor in floors}
    result.update({"long-word-" + name: (TARGET, {**base, **change}) for name, change in (
        ("fixed", dict(fit="fixed")), ("separate", dict(erRankPolicy="separate")),
        ("appearance", dict(appearance={"paddingPt": 12})),
        ("required-padding", dict(theme={"schemaVersion": 1, "id": "staggered-protected", "version": "1",
            "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]})),
        ("floor-12-limit", dict(minFontSizePt=12)), ("scale-075", dict(plannedScale=.75)),
        ("scale-125", dict(plannedScale=1.25)),
    )})
    result["long-word-default"] = (TARGET, {key: value for key, value in base.items() if key != "erRankPolicy"})
    result.update({name + "-A5": (path, deepcopy(base)) for name, path in (
        ("mirrored", "fixtures/rc32-er-cases/branch-rl.mmd"),
        ("continuation", "fixtures/rc33-er-cases/four-table-unbroken-control.mmd"),
        ("comments", "fixtures/rc33-er-cases/four-table-comments.mmd"),
        ("authored-break", "fixtures/rc33-er-cases/four-table-authored-break-control.mmd"),
        ("extreme-chain", "fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd"),
    )})
    return result


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _numbers(value, count, require):
    require(isinstance(value, str) and re.fullmatch(
        NUMBER + r"(?:[\s,]+" + NUMBER + r")*", value.strip()) is not None,
        "Staggered ER coordinates are malformed")
    result = [float(item) for item in re.split(r"[\s,]+", value.strip())]
    require(len(result) == count and all(math.isfinite(item) for item in result),
            "Staggered ER coordinates are incomplete or nonfinite")
    return result


def _matrix(element, parents, require):
    ancestry = []
    while element is not None:
        ancestry.append(element)
        element = parents.get(element)
    scale, x, y = 1, 0, 0
    for item in reversed(ancestry):
        value, end = item.get("transform", ""), 0
        for match in re.finditer(r"(translate|scale)\(([^)]*)\)", value):
            require(not value[end:match.start()].strip(),
                    "Staggered ER has an unmeasured transform")
            count = len(re.split(r"[\s,]+", match[2].strip()))
            require(count in (1, 2), "Staggered ER transform arity differs")
            numbers = _numbers(match[2], count, require)
            if match[1] == "translate":
                x += scale * numbers[0]
                y += scale * (numbers[1] if len(numbers) == 2 else 0)
            else:
                require(numbers[0] > 0 and (len(numbers) == 1 or numbers[0] == numbers[1]),
                        "Staggered ER has a nonuniform or reversed transform")
                scale *= numbers[0]
            end = match.end()
        require(not value[end:].strip(), "Staggered ER transform is incomplete")
    return scale, x, y


def _inherited(element, name, parents, default=None):
    while element is not None:
        if name in element.attrib:
            return element.get(name)
        element = parents.get(element)
    return default


def _stroke(element, parents, require):
    if _inherited(element, "stroke", parents, "none") == "none":
        return 0
    raw = _inherited(element, "stroke-width", parents, "1")
    require(re.fullmatch(NUMBER + r"(?:px)?", raw) is not None,
            "Staggered ER stroke has an unmeasured unit")
    value = float(raw.removesuffix("px")) * _matrix(element, parents, require)[0]
    require(finite(value) and value >= 0, "Staggered ER stroke is nonfinite")
    return value


def _rectangle(path, parents, require):
    match = re.fullmatch(r"M(" + NUMBER + r")[,\s]+(" + NUMBER + r")\s*H(" + NUMBER +
                        r")\s*V(" + NUMBER + r")\s*H(" + NUMBER + r")\s*Z", path.get("d", ""))
    require(match is not None, "Staggered ER table is not a complete saved rectangle")
    left, top, right, bottom, closing = map(float, match.groups())
    require(all(map(math.isfinite, (left, top, right, bottom, closing))) and closing == left
            and left < right and top < bottom, "Staggered ER saved rectangle is malformed")
    scale, dx, dy = _matrix(path, parents, require)
    return dict(left=left * scale + dx, top=top * scale + dy,
                right=right * scale + dx, bottom=bottom * scale + dy)


def _points(path, parents, require):
    value = path.get("d", "")
    matches = list(re.finditer(r"([ML])\s*(" + NUMBER + r")[,\s]+(" + NUMBER + r")", value))
    require(len(matches) == 6 and [match[1] for match in matches] == ["M", "L", "L", "L", "L", "L"],
            "Staggered ER relationship is not the bounded five-segment route")
    end = 0
    for match in matches:
        require(not value[end:match.start()].strip(), "Staggered ER relationship has unmeasured commands")
        end = match.end()
    require(not value[end:].strip(), "Staggered ER relationship commands are incomplete")
    scale, dx, dy = _matrix(path, parents, require)
    points = [dict(x=float(match[2]) * scale + dx, y=float(match[3]) * scale + dy) for match in matches]
    require(all(finite(value) for point in points for value in point.values()),
            "Staggered ER relationship contains nonfinite points")
    return points


def _segment_hits(a, b, box, pad=0):
    first, last = 0, 1
    for axis, low, high in (("x", box["left"] - pad, box["right"] + pad),
                           ("y", box["top"] - pad, box["bottom"] + pad)):
        delta = b[axis] - a[axis]
        if abs(delta) < 1e-9:
            if a[axis] < low or a[axis] > high:
                return False
            continue
        entry, exit = sorted(((low - a[axis]) / delta, (high - a[axis]) / delta))
        first, last = max(first, entry), min(last, exit)
        if first > last:
            return False
    return True


def validate_saved_staggered_geometry(root, row, pair, require):
    """Reconstruct table boxes and route ports from the delivered SVG itself."""
    validate_saved_plain_branch_geometry(root, row, require)
    audit = row.get("staggeredGeometry")
    require(isinstance(audit, dict) and same_geometry(audit, row.get("reopenedStaggeredGeometry")),
            "Staggered ER reopened geometry differs")
    require(audit.get("traversals") == [] and audit.get("tableContacts") == [],
            "Staggered ER independent geometry contains ink contacts")
    elements = list(root.iter())
    parents = {child: parent for parent in elements for child in parent}
    source_tables, edges, direction = source_records(pair["source"], require)
    require(direction == "LR" and set(source_tables) == {"OPERATOR", "AUDIT_EVENT", "DOCUMENT"},
            "Staggered ER target source differs")
    nodes = [element for element in elements if "node" in classes(element)]
    observed_nodes = audit.get("nodes")
    require(isinstance(observed_nodes, list) and len(observed_nodes) == len(nodes) == 3
            and {item.get("name") for item in observed_nodes} == set(source_tables),
            "Staggered ER measured table inventory differs")
    boxes, strokes = {}, {}
    for node in nodes:
        names = [child for child in node if {"label", "name"} <= classes(child)]
        require(len(names) == 1, "Staggered ER table name is not source-owned")
        name = "".join(names[0].itertext())
        outer = [child for child in node if "outer-path" in classes(child)]
        require(len(outer) == 1 and len(outer[0]) == 2 and all(tag(child) == "path" for child in outer[0]),
                "Staggered ER table boundary inventory differs")
        bounds = [_rectangle(path, parents, require) for path in outer[0]]
        require(same_geometry(bounds[0], bounds[1]), "Staggered ER fill and outline rectangles differ")
        boxes[name] = bounds[0]
        strokes[name] = max(_stroke(path, parents, require) for path in outer[0])
        measured = next(item for item in observed_nodes if item["name"] == name)
        require(measured.get("id") == node.get("id")
                and all(finite(measured.get(key)) and abs(measured[key] - value) <= .0001 for key, value in boxes[name].items())
                and finite(measured.get("stroke")) and abs(measured["stroke"] - strokes[name]) <= .0001,
                "Staggered ER table measurements differ from saved rectangles")
    paths = [element for element in elements if tag(element) == "path" and "relationshipLine" in classes(element)]
    observed_paths = audit.get("paths")
    expected_ids = {f"id_entity-{a}-{list(source_tables).index(a)}_entity-{b}-{list(source_tables).index(b)}_{index}": (a, b)
                    for index, (a, b, *_rest) in enumerate(edges)}
    require(isinstance(observed_paths, list) and len(observed_paths) == len(paths) == 2
            and {item.get("id") for item in observed_paths} == set(expected_ids),
            "Staggered ER route measurement inventory differs")
    segments, endpoint_owners = [], []
    for path in paths:
        identity = path.get("data-id")
        require(identity in expected_ids, "Staggered ER relationship is not source-owned")
        start_name, end_name = expected_ids[identity]
        require(start_name == "OPERATOR", "Staggered ER relationship does not leave the hub")
        points, stroke = _points(path, parents, require), _stroke(path, parents, require)
        measured = next(item for item in observed_paths if item["id"] == identity)
        require(same_geometry(points, measured.get("points")) and finite(measured.get("stroke"))
                and abs(stroke - measured["stroke"]) <= .0001,
                "Staggered ER route measurement differs from its saved path")
        p, start, end = points, boxes[start_name], boxes[end_name]
        near = lambda a, b: abs(a - b) <= .0001
        require(near(p[0]["y"], p[1]["y"]) and near(p[1]["x"], p[2]["x"])
                and near(p[2]["y"], p[3]["y"]) and near(p[3]["x"], p[4]["x"])
                and near(p[4]["y"], p[5]["y"]) and p[1]["x"] > p[0]["x"]
                and p[3]["x"] < p[2]["x"] and p[5]["x"] > p[4]["x"],
                "Staggered ER side ports or outside route changed")
        require(start["right"] - .02 <= p[0]["x"] <= start["right"] + 24
                and end["left"] - 24 <= p[-1]["x"] <= end["left"] + .02
                and start["top"] < p[0]["y"] < start["bottom"]
                and end["top"] < p[-1]["y"] < end["bottom"],
                "Staggered ER endpoint moved away from its source-owned side")
        require((end["bottom"] < p[2]["y"] < start["top"]) if end_name == "AUDIT_EVENT"
                else (start["bottom"] < p[2]["y"] < end["top"]),
                "Staggered ER detour does not use the gap between its owned table bands")
        owners = []
        for point, owner in ((p[0], start_name), (p[-1], end_name)):
            nearest = sorted((math.hypot(max(box["left"] - point["x"], 0, point["x"] - box["right"]),
                max(box["top"] - point["y"], 0, point["y"] - box["bottom"])), name) for name, box in boxes.items())
            require(nearest[0][1] == owner and nearest[1][0] > nearest[0][0] + .5,
                    "Staggered ER endpoint ownership is ambiguous")
            owners.append(dict(owner=owner, distance=nearest[0][0], secondDistance=nearest[1][0]))
        endpoint_owners.append(dict(id=identity, owners=owners))
        for index, (a, b) in enumerate(zip(points, points[1:])):
            for name, box in boxes.items():
                if (index == 0 and name == start_name) or (index == 4 and name == end_name):
                    continue
                require(not _segment_hits(a, b, box, (strokes[name] + stroke) / 2 - .0001),
                        "Saved staggered ER route crosses a table")
            segments.append((identity, a, b, stroke))
    for index, (identity, a, b, stroke) in enumerate(segments):
        for other, c, d, other_stroke in segments[index + 1:]:
            if other == identity:
                continue
            box = dict(left=min(c["x"], d["x"]), right=max(c["x"], d["x"]),
                       top=min(c["y"], d["y"]), bottom=max(c["y"], d["y"]))
            require(not _segment_hits(a, b, box, (stroke + other_stroke) / 2),
                    "Saved staggered ER relationships cross")
    viewport = _numbers(root.get("viewBox"), 4, require)
    require(same_geometry(dict(zip(("x", "y", "width", "height"), viewport)), audit.get("viewBox")),
            "Staggered ER measured viewport differs from saved SVG")
    require(same_geometry(endpoint_owners, audit.get("endpointOwners")),
            "Staggered ER observed endpoint ownership differs from saved routes")
    ink = [{key: value + (strokes[name] / 2 if key in ("right", "bottom") else -strokes[name] / 2)
            for key, value in box.items()} for name, box in boxes.items()]
    ink.extend(dict(left=min(a["x"], b["x"]) - stroke / 2, right=max(a["x"], b["x"]) + stroke / 2,
                    top=min(a["y"], b["y"]) - stroke / 2, bottom=max(a["y"], b["y"]) + stroke / 2)
               for _identity, a, b, stroke in segments)
    for box in [item.get("box") for item in row.get("captions", [])] + [
            part.get("box") for marker in row.get("visibility", {}).get("markers", []) for part in marker.get("parts", [])]:
        require(isinstance(box, dict) and set(box) == {"x", "y", "width", "height"}
                and all(finite(value) for value in box.values()) and box["width"] > 0 and box["height"] > 0,
                "Staggered ER painted bounds are incomplete")
        ink.append(dict(left=box["x"], right=box["x"] + box["width"], top=box["y"], bottom=box["y"] + box["height"]))
    factor = .75 * pair["request"].get("plannedScale", 1)
    require(finite(factor) and factor > 0 and all(min(box["left"] - viewport[0], box["top"] - viewport[1],
                viewport[0] + viewport[2] - box["right"], viewport[1] + viewport[3] - box["bottom"]) * factor >= 1.98
            for box in ink), "Staggered ER visible ink lost its physical outside clearance")


def validate_staggered_paint(row, require):
    """Require exhaustive marker ink observations, including the reopened SVG."""
    audit = row.get("paintAudit")
    require(isinstance(audit, dict) and same_geometry(audit, row.get("reopenedPaintAudit"))
            and audit.get("samplingStep") == .5, "Staggered ER marker paint was not independently reopened")
    for field in ("visibleTextContacts", "visibleOtherRouteContacts", "visibleOtherMarkerContacts", "outsideViewBox"):
        require(type(audit.get(field)) is int and audit[field] == 0, "Staggered ER visible marker interference: " + field)
    markers = row.get("visibility", {}).get("markers")
    parts = audit.get("parts")
    require(isinstance(markers, list) and len(markers) == 4 and isinstance(parts, list) and parts,
            "Staggered ER painted marker inventory is incomplete")
    expected = {(marker["edgeId"], marker["side"], index)
                for marker in markers for index in range(len(marker.get("parts", [])))}
    require(len(parts) == len(expected) and {(part.get("edge"), part.get("side"), part.get("part")) for part in parts} == expected,
            "Staggered ER painted marker parts omit or duplicate source ink")
    for part in parts:
        require(type(part.get("samples")) is int and part["samples"] > 0
                and type(part.get("visible")) is int and 0 < part["visible"] <= part["samples"],
                "Staggered ER marker has no observed visible ink")
        require(part.get("visibleTextContacts") == {} and part.get("visibleOtherRouteContacts") == {}
                and part.get("visibleOtherMarkerContacts") == {} and part.get("outsideViewBox") == 0
                and part.get("occludedByOtherShape") == 0, "Staggered ER painted marker has unreported interference")
        owner = "OPERATOR" if part["side"] == "start" else (
            "AUDIT_EVENT" if "_entity-AUDIT_EVENT-" in part["edge"] else "DOCUMENT")
        occluded = part.get("occludedByNode")
        require(isinstance(occluded, dict) and set(occluded) <= {owner}
                and all(type(value) is int and value >= 0 for value in occluded.values())
                and sum(occluded.values()) + part["visible"] == part["samples"],
                "Staggered ER marker was hidden by an unrelated table or lost samples")


def validate_staggered_geometry(before, after, request, require):
    require(after.get("fits") is True and type(after.get("staggeredBranchCount")) is int and after["staggeredBranchCount"] == 3
            and not any(item.get("code") == "paper.overflow" for item in after.get("diagnostics", [])),
            "Staggered ER target did not complete a fitting three-table layout")
    paper = request.get("paper")
    require(paper in ("A4", "A5"), "Staggered ER target paper is unknown")
    budgets = (180, 267) if paper == "A4" else (118, 180)
    for field, mm in zip(("widthPt", "heightPt"), budgets):
        value = after.get("dimensions", {}).get(field)
        require(finite(value) and 0 < value <= mm * 72 / 25.4 + .01,
                "Staggered ER physical output exceeds its paper: " + field)
    native = after.get("native", {})
    require(native.get("erRankPolicy") == "staggered" and native.get("erStaggeredApplied") is True and native.get("sourceDirection") == "LR"
            and native.get("selectedDirection") == "LR", "Staggered ER policy or source direction differs")
    tables = after.get("tables")
    require(isinstance(tables, list) and len(tables) == 3 and all(table.get("layout") == "stacked" for table in tables)
            and {table.get("name") for table in tables} == {"OPERATOR", "AUDIT_EVENT", "DOCUMENT"},
            "Staggered ER source-owned stacked records are incomplete")
    by_name = {table["name"]: table for table in tables}
    boxes = {name: table.get("box") for name, table in by_name.items()}
    require(all(isinstance(box, dict) and set(box) == {"x", "y", "width", "height"}
                and all(finite(value) for value in box.values()) and box["width"] > 0 and box["height"] > 0
                for box in boxes.values()), "Staggered ER table measurements are incomplete")
    hub, upper, lower = (boxes[name] for name in ("OPERATOR", "AUDIT_EVENT", "DOCUMENT"))
    require(hub["x"] + hub["width"] / 2 < min(box["x"] + box["width"] / 2 for box in (upper, lower))
            and upper["y"] + upper["height"] < hub["y"] and hub["y"] + hub["height"] < lower["y"],
            "Staggered ER center LR order or disjoint table bands changed")
    values = [cell.get("fontPt") for table in tables for record in table.get("rows", [])
              for cell in record.get("cells", []) if cell.get("text", "").strip()]
    floor = request.get("minFontSizePt")
    require(finite(floor) and values and all(finite(value) and value >= floor - .01 for value in values)
            and finite(after.get("actualSmallestTextPt")) and abs(after["actualSmallestTextPt"] - min(values)) <= .01,
            "Staggered ER body type fell below its request or differs from its summary")
    require(before.get("fits") is False or (finite(before.get("actualSmallestTextPt"))
            and before["actualSmallestTextPt"] < after["actualSmallestTextPt"] - .01),
            "Staggered ER target did not reproduce overflow or loss of physical type")
    rows = by_name["OPERATOR"].get("rows")
    require(isinstance(rows, list) and len(rows) == 2 and len(rows[1].get("cells", [])) == 4,
            "Staggered ER hub record inventory differs")
    identifier = rows[1]["cells"][1]
    require(identifier.get("kind") == "attribute-name"
            and identifier.get("text") == "UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS"
            and identifier.get("lines") == [identifier["text"]],
            "Staggered ER whole identifier was split or moved")
    padding = after.get("padding")
    require(isinstance(padding, dict) and padding.get("complete") is True
            and same_geometry(padding, after.get("reopenedPadding")), "Staggered ER physical gutters were not reopened")
    for field in ("minimumClearancePt", "minimumTitleClearancePt"):
        values = padding.get(field)
        require(isinstance(values, dict) and set(values) == {"left", "right", "top", "bottom"}
                and all(finite(value) and value >= 1.98 for value in values.values()),
                "Staggered ER physical glyph or title gutter is incomplete or too small")
    visibility = after.get("visibility", {})
    require(visibility.get("unknown") == [] and visibility.get("idsUnique") is True
            and visibility.get("labelsMapped") is True and visibility.get("captionConflicts") == []
            and visibility.get("markerInkTextContacts") == 0 and visibility.get("opaqueOccludedInkSamples") == 0,
            "Staggered ER marker or caption visibility is unproved")
    branch, routes = after.get("branchRoutes", {}), after.get("routes", {})
    require(branch.get("crossings") == [] and branch.get("horizontalTangents") is True
            and routes.get("crossingPairs") == [] and routes.get("nodeTraversals") == []
            and same_geometry(branch, after.get("reopenedBranchRoutes")),
            "Staggered ER relationship routes contain contacts or changed on reopening")
    validate_staggered_paint(after, require)


def _native_without_policy(row):
    native = deepcopy(row)
    if isinstance(native, dict):
        native.pop("erRankPolicy", None)
        native.pop("erStaggeredApplied", None)
    return native


def validate_staggered_protected(control, after, require):
    applied = after.get("native", {}).get("erStaggeredApplied")
    require(after.get("staggeredBranchCount") == 0 and (applied is None or applied is False),
            "Protected request used the staggered policy")
    for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics", "textFloors",
                  "identifierBounds", "visibility", "text", "edges", "actualSmallestTextPt"):
        require(field in control and field in after and same_geometry(control[field], after[field]),
                "Protected staggered request changed current separate output: " + field)
    require(same_geometry(_native_without_policy(control.get("native")), _native_without_policy(after.get("native"))),
            "Protected staggered request changed existing native metadata")


def _control_source(source, name):
    edits = {
        "source-type": ("string operatorIdentifier", "int operatorIdentifier"),
        "source-name": ("operatorIdentifier", "otherIdentifier"),
        "source-key": ("operatorIdentifier PK", "operatorIdentifier FK"),
        "source-comment": ("operatorIdentifier PK", 'operatorIdentifier PK "Changed comment"'),
        "source-relation": ("OPERATOR ||--o{ AUDIT_EVENT", "DOCUMENT ||--o{ AUDIT_EVENT"),
        "source-cardinality": ("OPERATOR ||--o{", "OPERATOR |o--o{"),
        "source-caption": (": executes", ": different"),
        "source-direction": ("direction LR", "direction TB"),
    }
    if name == "source-empty":
        return ""
    if name == "duplicate-entity":
        return source + "\nOPERATOR {\n string duplicate\n}\n"
    return source.replace(*edits[name]) if name in edits else source


def validate_staggered_direct_positive(root, row, pair, floor, require):
    """Inspect the direct adapter's delivered SVG without a public fit flag."""
    request = dict(paper="A5", fit="auto", orientation="preserve", minFontSizePt=floor,
                   plannedScale=row["scale"], erRankPolicy="staggered")
    dimensions = {}
    for attribute, field in (("width", "widthPt"), ("height", "heightPt")):
        match = re.fullmatch("(" + NUMBER + ")pt", root.get(attribute, ""))
        require(match is not None, "Direct staggered ER drawing lacks physical dimensions")
        dimensions[field] = float(match[1])
    control = pair["candidateControl"]
    # The adapter returns a boolean rather than public metadata. Derive its
    # physical fit from saved dimensions; use the source-owned input inventory
    # only for immutable text, relationship and direction fields.
    measured = {**control, **row, **dimensions, "dimensions": dimensions, "request": request,
                "fits": dimensions["widthPt"] <= 118 * 72 / 25.4 + .01
                        and dimensions["heightPt"] <= 180 * 72 / 25.4 + .01,
                "diagnostics": [], "native": {**control["native"], "erRankPolicy": "staggered", "erStaggeredApplied": True}}
    projected = {**pair, "request": request}
    validate_saved_staggered_geometry(root, measured, projected, require)
    # The direct wrapper has not passed through the public SVG serializer.
    # Its sole automatic whitespace declaration does not change font paint;
    # validate the original geometry first, then remove only that exact style
    # from a copy for the shared saved-font/source checker.
    font_root = deepcopy(root)
    for element in font_root.iter():
        if element.get("style"):
            require(tag(element) == "text" and re.fullmatch(r"\s*white-space\s*:\s*pre\s*!important\s*;?\s*", element.get("style")) is not None,
                    "Direct staggered ER drawing has unmeasured inline paint")
            del element.attrib["style"]
    validate_saved_er_phase(font_root, measured, projected, require)
    validate_staggered_geometry(control, measured, request, require)
    require(row.get("reopenedStaggeredBranchCount") == 3
            and same_geometry(row.get("tables"), row.get("reopenedTables", {}).get("tables"))
            and same_geometry(row.get("identifierBounds"), row.get("reopenedIdentifiers")),
            "Direct staggered ER delivered measurements were not reopened")
    before = row.get("tablesBefore")
    require(isinstance(before, dict), "Direct staggered ER original table measurements are missing")
    previous = {**control, **before, "visibility": row.get("visibilityBefore")}
    records_equal(previous, measured, require)
    old_paint = row.get("paintAuditBefore")
    current = row["paintAudit"]
    require(isinstance(old_paint, dict) and isinstance(old_paint.get("parts"), list)
            and len(old_paint["parts"]) == len(current["parts"]),
            "Direct staggered ER original marker paint inventory is incomplete")
    for old, new in zip(old_paint["parts"], current["parts"]):
        require(all(field in old and field in new and same_json(old[field], new[field])
                    for field in ("edge", "side", "part", "samples", "visible", "occludedByNode", "occludedByOtherShape")),
                "Direct staggered ER changed its exact source-owned marker clipping")


def validate_staggered_branch_controls(data, require, read):
    controls, bindings = data.get("directControls"), data.get("directControlInputs")
    require(isinstance(controls, dict) and set(controls) == CONTROL_NAMES
            and isinstance(bindings, dict) and set(bindings) == CONTROL_NAMES,
            "Staggered ER direct source, paint and fault matrix is incomplete")
    probe_identity = None
    for name in sorted(CONTROL_NAMES):
        row, binding = controls[name], bindings[name]
        positive = name.startswith("positive-")
        floor = int(name.rsplit("-", 1)[1]) if positive else 9
        key = "long-word-fixed" if floor == 9 else f"long-word-A5-auto-{floor}"
        pair = data.get("cases", {}).get(key)
        require(isinstance(pair, dict) and isinstance(pair.get("candidateControl"), dict),
                "Staggered ER direct control input is missing from current separate output")
        input_row = pair["candidateControl"]
        require(isinstance(binding, dict) and binding.get("inputSVGFile") == input_row.get("svgFile")
                and binding.get("inputSVGSHA256") == input_row.get("svgSHA256")
                and binding.get("source") == _control_source(pair["source"], name)
                and sha256(binding["source"].encode()).hexdigest() == binding.get("sourceSHA256"),
                "Staggered ER direct input or intended source mutation differs")
        identity = (binding.get("probeFile"), binding.get("probeSHA256"))
        if probe_identity is None:
            read(*identity, svg=False)
            probe_identity = identity
        require(identity == probe_identity, "Staggered ER direct controls used different compiled adapters")
        require(isinstance(row, dict) and row.get("accepted") is positive and row.get("unchanged") is (not positive)
                and all(type(row.get(field)) is int and row[field] >= 0 for field in ("trips", "routeWrites"))
                and isinstance(row.get("errors"), list) and all(isinstance(error, str) for error in row["errors"])
                and finite(row.get("scale")) and row["scale"] > 0,
                "Staggered ER direct transaction measurements are incomplete")
        original = read(row.get("beforeSVGFile"), row.get("beforeSVGSHA256"))
        after = read(row.get("afterSVGFile"), row.get("afterSVGSHA256"))
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Staggered ER direct rollback differs from its saved bytes")
        if name == "namespace-rollback":
            require(original.get("{urn:zugumi:retained}state") == "original"
                    and after.get("{urn:zugumi:retained}state") == "original",
                    "Staggered ER namespace rollback did not preserve the namespaced source attribute")
        if positive:
            require(row.get("secondAccepted") is False and row.get("secondUnchanged") is True
                    and row["trips"] == 0 and row["routeWrites"] == 2 and row["errors"] == [],
                    "Staggered ER positive control did not prove complete routes and idempotence")
            require(len([element for element in after.iter() if element.get("data-zg-er-staggered-branch") == "true"]) == 3
                    and not any("data-zg-er-staggered-branch" in element.attrib for element in original.iter()),
                    "Staggered ER positive marks are not bound to a complete saved layout")
            delivered = read(row.get("deliveredSVGFile"), row.get("deliveredSVGSHA256"))
            validate_staggered_direct_positive(delivered, row, pair, floor, require)
        else:
            require(row.get("attributesRestored") is True, "Staggered ER root namespace attributes were not restored")
            if name in FAULT_CONTROLS:
                require(row["trips"] == 1,
                        "Staggered ER declared late fault did not reach its intended mutation")
                if name in {"late-route-throw", "late-measurement-throw", "namespace-rollback"}:
                    require(row["errors"], "Staggered ER injected exception was not observed")
            else:
                require(row["trips"] == 0 and row["routeWrites"] == 0,
                        "Staggered ER unsupported input reached a route rewrite")


def validate_staggered_branch_data(data, identities, require, read, *, expected_version="0.1.0-rc.40"):
    require(data.get("kind") == "er-staggered-branch-comparison" and data.get("passed") is True
            and data.get("version") == expected_version and data.get("strictEnvironment") is True
            and data.get("targetOnly") is False and data.get("failures") == []
            and data.get("pageErrors") == [] and data.get("externalRequests") == [],
            "Staggered ER execution did not complete")
    require(data.get("baselineVersion") == "0.1.0-rc.39"
            and data.get("baselineCoreSHA256") == BASELINE_CORE == identities.get("baseline-previous/zugumi.js")
            and data.get("baselineModuleSHA256") == BASELINE_MODULE == identities.get("baseline-previous/index.js"),
            "Staggered ER accepted baseline differs")
    require(data.get("coreSHA256") == identities.get("dist/zugumi.js")
            and data.get("moduleSHA256") == identities.get("dist/index.js"),
            "Staggered ER candidate bundle differs")
    expected = staggered_branch_conditions()
    hashes = data.get("inputSHA256")
    required = {name for name in identities if name.startswith("src/") and name.endswith(".ts")}
    required.update(path for path, _request in expected.values())
    required.update({"package.json", "bun.lock", "scripts/browser_env.py", "scripts/browser-lock.json",
        "tests/inspect_er_staggered_branch.py", "tests/er_staggered_branch_cases.py",
        "tests/er_staggered_branch_controls.py", "tests/browser_er_staggered_branch.ts",
        "tests/browser_er_staggered_geometry.js", "tests/browser_er_staggered_paint.js",
        "scripts/er_staggered_branch_receipts.py", "tests/inspect_er_four_table_fit.py",
        "tests/inspect_er_cell_padding.py", "tests/inspect_er_paper_fit.py", "tests/inspect_er_visibility.py",
        "tests/browser_er_visibility.js", "tests/er_evidence_inputs.py", "comparison/vendor/mermaid-12.2.0.min.js"})
    require(isinstance(hashes, dict) and required <= set(hashes)
            and all(name in identities and value == identities[name] for name, value in hashes.items()),
            "Staggered ER source or measurement inventory differs")
    cases = data.get("cases")
    require(isinstance(cases, dict) and set(cases) == set(expected)
            and type(data.get("conditions")) is int and data["conditions"] == len(expected),
            "Staggered ER request matrix is incomplete")
    roots = {}
    for name, (source_file, request) in expected.items():
        pair = cases[name]
        require(isinstance(pair, dict) and pair.get("sourceFile") == source_file and source_file in identities
                and isinstance(pair.get("source"), str) and same_json(pair.get("request"), request)
                and sha256(pair["source"].encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Staggered ER source or named request differs")
        roots[name] = {}
        for phase in ("before", "candidateControl", "after"):
            row = pair.get(phase)
            actual_request = {key: value for key, value in request.items() if key != "erRankPolicy"} if phase == "before" else (
                {**request, "erRankPolicy": "separate"} if phase == "candidateControl" else request)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True and type(row.get("fits")) is bool
                    and all(finite(row.get(key)) and row[key] > 0 for key in ("widthPt", "heightPt")),
                    "Staggered ER rendering measurements are incomplete")
            root = read(row.get("svgFile"), row.get("svgSHA256"))
            roots[name][phase] = root
            saved_dimensions(root, row, require)
            projected = {**pair, "request": actual_request}
            validate_saved_er_phase(root, row, projected, require)
            validate_saved_plain_branch_geometry(root, row, require)
            require(same_geometry(row.get("tables"), row.get("reopenedTables", {}).get("tables"))
                    and same_geometry(row.get("identifierBounds"), row.get("reopenedIdentifiers")),
                    "Staggered ER saved table or identifier geometry differs")
            marked = [element for element in root.iter() if "data-zg-er-staggered-branch" in element.attrib]
            require(type(row.get("staggeredBranchCount")) is int and row["staggeredBranchCount"] == len(marked)
                    and row.get("reopenedStaggeredBranchCount") == len(marked)
                    and len(marked) in (0, 3) and all(element.get("data-zg-er-staggered-branch") == "true"
                    and element.get("data-zg-er-row-layout") == "stacked" for element in marked),
                    "Staggered ER layout claim differs from saved SVG")
            native = row.get("native", {})
            if actual_request.get("erRankPolicy") == "staggered":
                require(native.get("erRankPolicy") == "staggered"
                        and native.get("erStaggeredApplied") is bool(marked),
                        "Staggered ER native policy summary differs from saved marks")
            else:
                require("erRankPolicy" not in native and "erStaggeredApplied" not in native and not marked,
                        "Separate/default ER output acquired opt-in metadata or marks")
        before, control, after = (pair[phase] for phase in ("before", "candidateControl", "after"))
        records_equal(before, after, require)
        records_equal(control, after, require)
        require(not before["fits"] or after["fits"], "Staggered ER lost a historical accepted fit")
        require(not control["fits"] or after["fits"], "Staggered ER lost a current separate accepted fit")
        if name in TARGETS or (name in DYNAMIC_TARGETS and after["staggeredBranchCount"] == 3):
            validate_staggered_geometry(before, after, request, require)
            validate_saved_staggered_geometry(roots[name]["after"], after, pair, require)
        else:
            validate_staggered_protected(control, after, require)
    validate_staggered_branch_controls(data, require, read)
    return cases, roots


def validate_staggered_branch_stage(stage, output, identities, *, expected_version="0.1.0-rc.40"):
    path = output / stage.artifact

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    require(stage.baseline == "previous", "Staggered ER stage has no accepted baseline role")
    data = json.loads(path.read_text())
    return validate_staggered_branch_data(data, identities, require, file_reader(path.parent, require),
                                         expected_version=expected_version)

