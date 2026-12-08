"""Bind the bounded RC40 ER manuscripts to their saved records and relations."""

import math
import re
import xml.etree.ElementTree as ET

ROLES = ("attribute-type", "attribute-name", "attribute-keys", "attribute-comment")
NAME = r"[A-Za-z_][A-Za-z_0-9]*"


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def classes(element):
    return set(element.get("class", "").split())


def clean(value):
    return "".join(value.split())


def source_records(source, require):
    """Parse only the complete plain records used by the focused ER matrices."""
    tables, edges, current, direction = {}, [], None, None
    require(isinstance(source, str) and source.splitlines() and source.splitlines()[0].strip() == "erDiagram", "ER source header differs")
    for raw in source.splitlines()[1:]:
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        if current is not None:
            if line == "}":
                current = None
                continue
            field = re.fullmatch(r"(\S+)\s+(" + NAME + r")(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+\"([^\"]*)\")?", line)
            require(field is not None, "ER source contains an unbound record")
            comment = re.sub(r"<br\s*/?>", "", field[4] or "", flags=re.I)
            require("<" not in comment and ">" not in comment, "ER source contains unsupported rich text")
            tables[current].append((field[1], field[2], clean(field[3] or ""), comment))
            continue
        if line.startswith("direction "):
            require(direction is None and line[10:] in ("LR", "RL", "TB", "BT"), "ER source direction is ambiguous")
            direction = line[10:]
            continue
        table = re.fullmatch(r"(" + NAME + r")\s*\{", line)
        edge = re.fullmatch(r"(" + NAME + r")\s+([|o}{]{2})(--|\.\.)([|o}{]{2})\s+(" + NAME + r")\s*:\s*([^<>]+)", line)
        if table:
            require(table[1] not in tables, "ER source duplicates a table")
            current = table[1]
            tables[current] = []
        else:
            require(edge is not None, "ER source contains an unbound relationship")
            edges.append((edge[1], edge[5], edge[2], edge[4], edge[3], edge[6]))
    require(current is None and direction is not None and tables and edges
            and all(tables.values()) and all(a in tables and b in tables for a, b, *_ in edges),
            "ER source is incomplete")
    return tables, edges, direction


def fingerprint(element):
    return (tag(element), sorted((key, value) for key, value in element.attrib.items() if key != "id"),
            (element.text or "").strip(), [fingerprint(child) for child in element])


def definition(value, require):
    require(isinstance(value, str), "ER marker definition is missing")
    try:
        return [fingerprint(child) for child in ET.fromstring("<g>" + value + "</g>")]
    except ET.ParseError as error:
        raise ValueError("ER marker definition is malformed") from error


def saved_relationships(root, row, tables, edges, caption_groups, require):
    nodes = list(root.iter())
    ids = {element.get("id"): element for element in nodes if element.get("id")}
    require(len(ids) == sum(bool(element.get("id")) for element in nodes), "Saved ER IDs are duplicated")
    routes = [element for element in nodes if tag(element) == "path" and "relationshipLine" in classes(element)]
    expected_ids = [f"id_entity-{a}-{list(tables).index(a)}_entity-{b}-{list(tables).index(b)}_{index}"
                    for index, (a, b, *_rest) in enumerate(edges)]
    records = row.get("edges")
    require(isinstance(records, list) and len(records) == len(routes) == len(edges)
            and {element.get("data-id") for element in routes} == set(expected_ids)
            and {record.get("id") for record in records} == set(expected_ids), "Saved ER route inventory differs from its source")
    observed = row.get("visibility", {})
    labels, markers = observed.get("labels"), observed.get("markers")
    require(isinstance(labels, list) and isinstance(markers, list)
            and len(labels) == len(caption_groups) == len(edges) and len(markers) == 2 * len(edges),
            "ER caption or marker measurement inventory is incomplete")
    require({group.get("data-id") for group in caption_groups} == set(expected_ids)
            and {label.get("edgeId") for label in labels} == set(expected_ids)
            and {(marker.get("edgeId"), marker.get("side")) for marker in markers}
            == {(identity, side) for identity in expected_ids for side in ("start", "end")},
            "ER caption or marker ownership is incomplete")
    marker_classes = {"||": "onlyOne", "|o": "zeroOrOne", "o|": "zeroOrOne",
                      "}o": "zeroOrMore", "o{": "zeroOrMore", "}|": "oneOrMore", "|{": "oneOrMore"}
    for identity, (start, end, start_card, end_card, line, caption) in zip(expected_ids, edges):
        route = next(element for element in routes if element.get("data-id") == identity)
        record = next(value for value in records if value["id"] == identity)
        label = next(value for value in labels if value["edgeId"] == identity)
        group = next(value for value in caption_groups if value.get("data-id") == identity)
        require(clean("".join(group.itertext())) == clean(caption) == clean(label.get("text", "")),
                "Saved ER caption differs from its source relationship")
        require(sorted(classes(route)) == record.get("classes")
                and route.get("stroke-dasharray", "none") == record.get("dash")
                and ((record["dash"] in ("none", "0", "0px")) is (line == "--")), "Saved ER line meaning differs")
        for side, cardinality in (("start", start_card), ("end", end_card)):
            reference = re.fullmatch(r"url\([\"']?#([^\"')]+)[\"']?\)", route.get("marker-" + side, ""))
            require(reference is not None and reference[1] in ids and tag(ids[reference[1]]) == "marker",
                    "Saved ER cardinality reference is missing")
            marker = ids[reference[1]]
            observed_marker = next(value for value in markers if value["edgeId"] == identity and value["side"] == side)
            require(cardinality in marker_classes and classes(marker) == {"marker", "er", marker_classes[cardinality]}
                    and marker.get("class") == observed_marker.get("markerClass"), "Saved ER cardinality differs from its source")
            actual = [fingerprint(child) for child in marker]
            require(actual == definition(record.get(side), require) == definition(observed_marker.get("definition"), require),
                    "Saved ER marker definition differs from its measurements")
            require(marker.get("markerUnits", "strokeWidth") == observed_marker.get("units")
                    and all(type(observed_marker.get(axis)) in (int, float) and math.isfinite(observed_marker[axis])
                            and float(marker.get(axis, "0")) == observed_marker[axis] for axis in ("refX", "refY")),
                    "Saved ER marker reference geometry differs")
