"""Require complete ER measurements bound to source, saved SVG and paper size.

This checks the known plain-record RC40 evidence scope. Glyph boxes still come
from the browser probe; its inventories and physical text scale cannot be
replaced by an incomplete receipt or a differently scaled saved drawing.
"""

from collections import Counter
import math
import re

from rc37_receipts import same_json
from rc39_receipts import same_geometry
from rc40_er_source import ROLES, classes, clean, saved_relationships, source_records, tag

NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
PAINT = ("fill", "font-family", "font-weight", "font-style", "text-decoration")


def scalar(value, require, *, unit=""):
    suffix = {"": "", "pt": "pt", "px": "(?:px)?"}[unit]
    match = re.fullmatch("(" + NUMBER + ")" + suffix, value or "")
    require(match is not None and math.isfinite(float(match[1])), "Saved ER numeric attribute is invalid")
    return float(match[1])


def coordinates(value, require, count):
    separator = r"(?:\s*,\s*|\s+)"
    require(isinstance(value, str) and re.fullmatch(NUMBER + (separator + NUMBER) * (count - 1), value.strip()) is not None,
            "Saved ER coordinate list is malformed")
    return [scalar(item, require) for item in re.split(r"[,\s]+", value.strip())]


def transform_scale(value, require):
    scale, end = 1, 0
    for match in re.finditer(r"(translate|scale)\(([^)]*)\)", value):
        require(not value[end:match.start()].strip(), "Saved ER transform is unmeasured")
        count = len(re.split(r"[,\s]+", match[2].strip()))
        require(count in (1, 2), "Saved ER transform has unknown arity")
        numbers = coordinates(match[2], require, count)
        if match[1] == "scale":
            require(numbers[0] > 0 and (len(numbers) == 1 or abs(numbers[0] - numbers[1]) < .00001),
                    "Saved ER text scale is not positive and uniform")
            scale *= numbers[0]
        end = match.end()
    require(not value[end:].strip() and math.isfinite(scale), "Saved ER transform is unmeasured")
    return scale


def bounds(value, require, *, empty=False):
    require(isinstance(value, dict) and set(value) == {"x", "y", "width", "height"}
            and all(type(number) in (int, float) and math.isfinite(number) for number in value.values())
            and all(value[key] >= 0 if empty else value[key] > 0 for key in ("width", "height")),
            "ER bounds are missing, nonfinite or nonpositive")


def validate_saved_er_phase(root, row, pair, require, *, require_text_floors=True):
    """Bind one public before/after observation without requiring it to fit.

    Historical producers can omit the dedicated role inventory. Their saved
    text still has to match every recorded cell font and caption font, and the
    actual SVG-derived role floors remain mandatory. A present role inventory
    always receives the complete checks, including on a historical row.
    """
    request = pair["request"]
    require(row.get("sourceFile") == pair["sourceFile"] and row.get("sourceSHA256") == pair["sourceSHA256"]
            and same_json(row.get("request"), request), "ER phase identity differs from its condition")
    paper, planned = request["paper"], request.get("plannedScale", 1)
    require(paper in ("A4", "A5") and type(planned) in (int, float) and math.isfinite(planned) and planned > 0,
            "ER paper or planned scale is invalid")
    viewport = coordinates(root.get("viewBox"), require, 4)
    require(len(viewport) == 4 and min(viewport[2:]) > 0, "Saved ER viewport is incomplete")
    physical = [scalar(root.get(axis), require, unit="pt") for axis in ("width", "height")]
    require(all(abs(points / extent - .75 * planned) <= .00001 for points, extent in zip(physical, viewport[2:])),
            "Saved ER physical scale differs from its requested placement")
    width_mm, height_mm = (210, 297) if paper == "A4" else (148, 210)
    budget = [(value - 30) * 72 / 25.4 for value in (width_mm, height_mm)]
    require(row.get("fits") is all(points <= limit + .02 for points, limit in zip(physical, budget)),
            "ER paper fit differs from its saved physical dimensions")
    source_tables, source_edges, direction = source_records(pair["source"], require)
    native = row.get("native", {})
    require(native.get("sourceDirection") == direction, "ER phase source direction differs")
    require(all(type(native.get(field)) is int and native[field] >= 0
                for field in ("outsideLabels", "overlappingLabels", "overfullLabels")), "ER geometry counters are incomplete")
    nodes = list(root.iter())
    parents = {child: parent for parent in nodes for child in parent}
    require(not any(tag(element) in ("style", "script", "foreignObject") for element in nodes),
            "Saved ER has unsupported active or styled content")

    def ancestry(element):
        while element is not None:
            yield element
            element = parents.get(element)

    def inherited(element, attribute, default=None):
        return next((ancestor.get(attribute) for ancestor in ancestry(element) if ancestor.get(attribute) is not None), default)

    def font(element):
        scale = physical[1] / viewport[3]
        for ancestor in ancestry(element):
            require(not ancestor.get("style") and ancestor.get("display") != "none"
                    and ancestor.get("visibility") not in ("hidden", "collapse")
                    and scalar(ancestor.get("opacity", "1"), require) == 1
                    and scalar(ancestor.get("fill-opacity", "1"), require) > 0,
                    "Saved ER text has hidden or unmeasured appearance")
            scale *= transform_scale(ancestor.get("transform", ""), require)
        value = scalar(inherited(element, "font-size"), require, unit="px") * scale
        require(math.isfinite(value) and value > 0, "Saved ER physical text size is invalid")
        return value

    def text(element):
        found = [child for child in element.iter() if tag(child) == "text"]
        require(len(found) == 1, "Saved ER label has an incomplete text inventory")
        return found[0]

    def paint(element):
        result = []
        for leaf in element.iter():
            for character in leaf.text or "":
                if not character.isspace():
                    result.append((character, *(inherited(leaf, key) for key in PAINT)))
        return result

    expected_fonts, identifier_texts = [], []
    tables = row.get("tables")
    actual_tables = [element for element in nodes if tag(element) == "g" and "node" in classes(element)]
    require(isinstance(tables, list) and len(tables) == len(actual_tables) == len(source_tables)
            and {table.get("name") for table in tables} == set(source_tables), "Saved ER table inventory differs from its source")
    owned_texts = set()
    for node, table in zip(actual_tables, tables):
        labels = [element for element in node if tag(element) == "g" and "label" in classes(element)]
        name = table["name"]
        records = table.get("rows")
        require(node.get("id") == table.get("nodeId") and node.get("data-zg-er-row-layout", "columns") == table.get("layout")
                and isinstance(records, list) and len(records) == len(source_tables[name]), "Saved ER table identity or records differ")
        bounds(table.get("box"), require)
        fields = [table.get("title")]
        for index, (record, source_record) in enumerate(zip(records, source_tables[name])):
            cells = record.get("cells")
            require(record.get("index") == index and isinstance(cells, list) and len(cells) == 4
                    and [cell.get("kind") for cell in cells] == list(ROLES)
                    and all(cell.get("rowIndex") == index for cell in cells)
                    and tuple(cell.get("text") for cell in cells) == source_record, "ER record fields differ from their source")
            bounds(record.get("box"), require)
            fields.extend(cells)
        require(len(fields) == len(labels), "Saved ER field inventory is incomplete")
        for index, (group, field) in enumerate(zip(labels, fields)):
            require(isinstance(field, dict), "ER field measurement is missing")
            word = text(group)
            owned_texts.add(word)
            value = "".join(word.itertext())
            bounds(field.get("box"), require, empty=not value.strip())
            require(field.get("kind") in classes(group) and group.get("class") == field.get("elementClass")
                    and value == field.get("text") and (index != 0 or value == name), "Saved ER field text or ownership differs")
            lines = ["".join(child.itertext()) for child in word if "row" in classes(child)]
            require(lines == field.get("lines"), "Saved ER field line breaks differ")
            runs = field.get("paint")
            require(isinstance(runs, list) and all(isinstance(run, list) and len(run) == 6 for run in runs),
                    "ER field paint measurements are incomplete")
            require(paint(word) == [(character, *run[1:]) for run in runs for character in run[0] if not character.isspace()],
                    "Saved ER field paint differs")
            if value.strip():
                size = font(word)
                require(type(field.get("fontPt")) in (int, float) and abs(field["fontPt"] - size) <= .01,
                        "Saved ER field font differs from its measurement")
                expected_fonts.append(("heading" if index == 0 else "body", value, size, word))
            if field["kind"] == "attribute-name":
                identifier_texts.append(value)
    identifiers = row.get("identifierBounds")
    require(isinstance(identifiers, list) and Counter(item.get("text") for item in identifiers) == Counter(identifier_texts),
            "ER identifier measurements omit or duplicate source fields")
    require(all(type(item.get(key)) in (int, float) and math.isfinite(item[key]) and item[key] > 0
                for item in identifiers for key in ("fontPt", "widthPt")), "ER identifier dimensions are incomplete")
    captions = [element for group in nodes if "edgeLabel" in classes(group)
                for element in group if tag(element) == "g" and "label" in classes(element)]
    for group in captions:
        word = text(group)
        owned_texts.add(word)
        if "".join(word.itertext()).strip():
            size = font(word)
            expected_fonts.append(("relationship", "".join(word.itertext()), size, word))
            labels = row.get("visibility", {}).get("labels")
            require(isinstance(labels, list), "ER caption font inventory is missing")
            measured = [label for label in labels if label.get("edgeId") == group.get("data-id")]
            require(len(measured) == 1 and isinstance(measured[0].get("fonts"), list) and len(measured[0]["fonts"]) == 1
                    and type(measured[0]["fonts"][0]) in (int, float) and math.isfinite(measured[0]["fonts"][0])
                    and abs(measured[0]["fonts"][0] - size) <= .01, "Saved ER caption font differs from its measurement")
    all_texts = {element for element in nodes if tag(element) == "text"
                 and not any(tag(ancestor) == "defs" for ancestor in ancestry(element))}
    require(all_texts == owned_texts and sorted(clean("".join(word.itertext())) for word in all_texts if clean("".join(word.itertext())))
            == row.get("text"), "Saved ER complete text differs from its receipt")
    fonts = row.get("textFloors")
    has_fonts = "textFloors" in row or "reopenedTextFloors" in row
    if require_text_floors or has_fonts:
        require(isinstance(fonts, list) and same_geometry(fonts, row.get("reopenedTextFloors"))
                and Counter((item.get("role"), item.get("text")) for item in fonts)
                == Counter((role, value) for role, value, _size, _word in expected_fonts), "ER physical type measurements are incomplete")
    for role, value, size, word in expected_fonts:
        if has_fonts:
            measured = [item.get("fontPt") for item in fonts if item["role"] == role and item["text"] == value]
            require(all(type(item) in (int, float) and math.isfinite(item) and abs(item - size) <= .01 for item in measured),
                    "Saved ER text scale differs from its measured role")
        floor = 7.5 if role == "relationship" else request.get("minFontSizePt", 8)
        require(size >= floor - .01 and all(abs(font(leaf) - size) <= .01 for leaf in word.iter() if (leaf.text or "").strip()),
                "Saved ER role-specific physical type is below its floor or mixed")
    measured_captions = row.get("captions")
    require(isinstance(measured_captions, list) and [value.get("text") for value in measured_captions]
            == ["".join(group.itertext()) for group in captions]
            and same_geometry(measured_captions, row.get("reopenedTables", {}).get("captions")),
            "ER caption measurements are incomplete")
    for caption in measured_captions:
        bounds(caption.get("box"), require)
    require(row.get("coordinateSpace") == "svg-root", "ER measured bounds use an unknown coordinate space")
    visible_boxes = [table["box"] for table in tables] + [caption["box"] for caption in measured_captions]
    left, top, width, height = viewport
    require(all(box["x"] >= left - 1 and box["y"] >= top - 1
                and box["x"] + box["width"] <= left + width + 1
                and box["y"] + box["height"] <= top + height + 1 for box in visible_boxes),
            "Saved ER viewport clips measured tables or captions")
    saved_relationships(root, row, source_tables, source_edges, captions, require)
