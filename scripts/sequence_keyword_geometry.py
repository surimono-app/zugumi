"""Bind reopened keyword glyph measurements to the exact saved SVG geometry."""

from copy import deepcopy
import math
import re

from sequence_same_row_contract import ancestry_scale
from sequence_tab_contract import NUMBER, tab_bounds, validate_saved_keyword_tabs

SVG = "{http://www.w3.org/2000/svg}"


def signature(element):
    return [[node.tag.removeprefix(SVG), dict(node.attrib), "".join(node.itertext()), len(node)]
            for node in element.iter()]


def inherited(element, name, parents, default):
    while element is not None:
        if name in element.attrib:
            return element.get(name)
        element = parents.get(element)
    return default


def scalar(value, require, label, *, unit="px"):
    match = re.fullmatch("(" + NUMBER + ")(?:(" + unit + "))?", value or "", re.I)
    require(match is not None, "Keyword measurement has an unknown " + label)
    number = float(match[1])
    require(math.isfinite(number), "Keyword measurement has a nonfinite " + label)
    return number


def validate_keyword_geometry(root, measured, require):
    """Return physical gutters after matching anchors, paint and native boxes.

    Browser glyph boxes are evidence, not a font rasterizer. Bind those boxes
    to the saved coordinates and inherited root appearance so stale positive
    insets cannot authorize a modified keyword, polygon or placement scale.
    The recognized final uniform scale remains separate from native geometry.
    """
    require(isinstance(measured, dict) and measured.get("rootAttributes") == dict(root.attrib),
            "Keyword geometry snapshot differs from saved root dimensions or appearance")
    records = measured.get("frames")
    frames = [node for node in root.iter() if node.get("data-et") == "control-structure"]
    ids = [frame.get("data-id") for frame in frames]
    require(isinstance(records, list) and 1 <= len(frames) <= 32 and len(set(ids)) == len(ids)
            and len(records) == len(frames) and all(isinstance(row, dict) for row in records)
            and [row.get("id") for row in records] == ids,
            "Keyword geometry snapshot has different frame ownership")
    parents = {child: parent for parent in root.iter() for child in parent}
    view = [float(value) for value in re.split(r"[\s,]+", root.get("viewBox", "").strip())]
    require(len(view) == 4 and all(math.isfinite(value) for value in view) and view[2] > 0 and view[3] > 0,
            "Keyword geometry snapshot has an invalid saved viewport")
    physical_width = scalar(root.get("width"), require, "physical width", unit="pt|px")
    if not root.get("width", "").endswith("pt"):
        physical_width *= .75
    require(physical_width > 0, "Keyword geometry has a nonpositive physical width")
    native = deepcopy(root)
    for group in native:
        if group.tag == SVG + "g" and group.get("transform") is not None:
            match = re.fullmatch(r"scale\((" + NUMBER + r")\)", group.get("transform"), re.I)
            require(match is not None and math.isfinite(float(match[1])) and float(match[1]) > 0,
                    "Keyword geometry has an unknown outer scale")
            group.attrib.pop("transform")
    validate_saved_keyword_tabs(native, require)
    insets, font_sizes, native_insets = [], [], []

    def owner(element):
        while element is not None:
            if element.get("data-et") == "control-structure":
                return element
            element = parents.get(element)
        return None

    def ancestors(element):
        rows = []
        current = parents.get(element)
        while current is not root:
            require(current is not None, "Keyword geometry escaped its saved root")
            rows.append([current.tag.removeprefix(SVG), dict(current.attrib)])
            current = parents.get(current)
        return rows

    for frame, record in zip(frames, records):
        word = next(node for node in frame.iter() if "labelText" in node.get("class", "").split() and owner(node) is frame)
        polygon = next(node for node in frame.iter() if "labelBox" in node.get("class", "").split() and owner(node) is frame)
        require(record.get("keyword") == signature(word) and record.get("polygon") == signature(polygon),
                "Keyword geometry snapshot differs from saved coordinates or paint")
        require(record.get("keywordAncestors") == ancestors(word)
                and record.get("polygonAncestors") == ancestors(polygon),
                "Keyword geometry snapshot differs from inherited frame or ancestor appearance")
        scale = ancestry_scale(word, root, parents)
        require(scale == ancestry_scale(polygon, root, parents), "Keyword and tab have different native scales")
        bounds = record.get("glyphBounds")
        require(isinstance(bounds, list) and len(bounds) == 4 and all(type(value) in (int, float)
                and math.isfinite(value) for value in bounds) and bounds[2] > 0 and bounds[3] > 0,
                "Keyword geometry has incomplete glyph bounds")
        metrics = [record.get(name) for name in ("nativeToPt", "fontSizePx", "textHalfStrokePx", "tabHalfStrokePx")]
        require(all(type(value) in (int, float) and math.isfinite(value) for value in metrics)
                and metrics[0] > 0 and metrics[1] > 0 and min(metrics[2:]) >= 0,
                "Keyword geometry has incomplete physical or stroke measurements")
        native_to_pt, font_size, text_stroke, tab_stroke = metrics
        require(abs(native_to_pt - physical_width / view[2] * scale) * font_size < .01,
                "Keyword geometry physical scale differs from the saved viewport")
        expected_font = scalar(inherited(word, "font-size", parents, "16px"), require, "font size")
        require(abs(font_size - expected_font) < .001, "Keyword geometry font size differs from the saved text")
        def half_stroke(element):
            return (0 if inherited(element, "stroke", parents, "none") == "none" else
                    scalar(inherited(element, "stroke-width", parents, "1px"), require, "stroke width") / 2)
        require(abs(text_stroke - max(half_stroke(node) for node in word.iter())) < .001
                and abs(tab_stroke - half_stroke(polygon)) < .001,
                "Keyword geometry stroke differs from the saved drawing")
        left, top, _right, bottom, notch_left = tab_bounds(polygon, require)
        x, y, width, height = bounds
        inset = min(x - text_stroke - left - tab_stroke,
                    notch_left - tab_stroke - x - width - text_stroke,
                    y - text_stroke - top - tab_stroke,
                    bottom - tab_stroke - y - height - text_stroke)
        native_insets.append(inset)
        insets.append(inset * native_to_pt)
        font_sizes.append(font_size * native_to_pt)
    return dict(minimumInsetPt=min(insets), minimumFontPt=min(font_sizes), minimumInsetPx=min(native_insets))
