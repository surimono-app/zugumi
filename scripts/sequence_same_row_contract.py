"""Independently bind wrapped participant headings to source and saved geometry.

The normal actorRows equality remains required: this candidate changes only
tspan wrapping inside each complete text.actor. This additional contract reads
the actual saved SVG rather than trusting the renderer's applied marker.
"""
import math
import re
import xml.etree.ElementTree as ET

SVG = "{http://www.w3.org/2000/svg}"
MARKER = "data-zg-sequence-same-row-headings"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?"
GUTTERS = {"left", "right", "top", "bottom"}


def require(condition, message):
    if not condition:
        raise ValueError("Same-row heading contract: " + message)


def number(element, name):
    try:
        value = float(element.get(name, ""))
    except (ValueError, TypeError) as error:
        raise ValueError("Same-row heading contract: invalid " + name) from error
    require(math.isfinite(value), "nonfinite " + name)
    return value


def classes(element):
    return element.get("class", "").split()


def content(element):
    return "".join(element.itertext())


def saved_viewport(root, observed):
    """Bind the saved physical size to the measured receipt, without a browser.

    Public SVGs carry point dimensions. A zero viewport, a CSS/root transform,
    or numbers left over from another SVG cannot prove visible heading space.
    """
    require(root.get("transform") is None and not root.get("style"), "unknown root transformation or CSS viewport")
    physical = []
    for dimension in ("width", "height"):
        match = re.fullmatch("(" + NUMBER + ")pt", root.get(dimension, ""), flags=re.I)
        require(match is not None, "saved " + dimension + " is not a point dimension")
        value = float(match[1])
        reported = observed.get(dimension + "Pt")
        require(math.isfinite(value) and value > 0 and type(reported) in (int, float)
                and math.isfinite(reported) and reported > 0 and abs(value - reported) <= .001,
                "saved " + dimension + " differs from its physical receipt")
        physical.append(value)
    tokens = re.split(r"[\s,]+", root.get("viewBox", "").strip())
    require(len(tokens) == 4 and all(re.fullmatch(NUMBER, token, flags=re.I) for token in tokens),
            "unknown saved viewport")
    view = tuple(map(float, tokens))
    require(all(math.isfinite(value) for value in view) and view[2] > 0 and view[3] > 0,
            "saved viewport dimensions must be finite and positive")
    return view, tuple(physical)


def ancestry_scale(element, root, parents):
    """Recognize only the renderer's positive, uniform outer scale wrapper.

    Heading ancestors otherwise have identity transforms. A marker definition
    is never consulted here, so marker-local path scales do not affect this
    proof. Inline CSS and stylesheets cannot provide unmeasured geometry.
    """
    scale = 1.0
    current = element
    while current is not root:
        require(current is not None and not current.get("style"), "unknown heading ancestor or CSS transform")
        transform = current.get("transform")
        if transform is not None:
            match = re.fullmatch(r"scale\((" + NUMBER + r")\)", transform, flags=re.I)
            require(current.tag == SVG + "g" and parents.get(current) is root and match is not None,
                    "unknown heading ancestor transform")
            value = float(match[1])
            require(math.isfinite(value) and value > 0, "native outer scale must be finite and positive")
            scale *= value
        current = parents.get(current)
    return scale


def heading_nodes(root, aliases):
    parents = {child: parent for parent in root.iter() for child in parent}
    require(not any(element.tag == SVG + "style" for element in root.iter()), "unresolved SVG stylesheet")
    rows = {}
    scales = {}
    for group in root.iter():
        if group.get("data-et") != "participant":
            continue
        identity = group.get("data-id")
        require(identity in aliases and identity not in rows and group.get("data-type") == "participant",
                "participant ownership is missing or duplicated")
        rectangles = [e for e in group.iter() if "actor-top" in classes(e)]
        texts = [e for e in group.iter() if e.tag == SVG + "text" and "actor" in classes(e)]
        require(len(rectangles) == len(texts) == 1, "expected one heading box and one complete actor text")
        text = texts[0]
        require(content(text) == aliases[identity], "heading differs from its complete source alias")
        require(all(e.tag == SVG + "tspan" and not list(e) for e in text), "unknown heading text descendants")
        require(not group.get("transform") and not rectangles[0].get("transform")
                and not text.get("transform") and all(not e.get("transform") for e in text),
                "unknown heading transformation")
        rectangle = rectangles[0]
        require(rectangle.tag == SVG + "rect" and all(math.isfinite(number(rectangle, name)) for name in ("x", "y"))
                and number(rectangle, "width") > 0 and number(rectangle, "height") > 0,
                "heading box dimensions must be finite and positive")
        scale = ancestry_scale(group, root, parents)
        require(all(ancestry_scale(element, root, parents) == scale for element in (rectangle, text, *text)),
                "heading descendants have different native scales")
        rows[identity] = (rectangles[0], text)
        scales[identity] = scale
    require(set(rows) == set(aliases), "missing participant heading")
    require(len(set(scales.values())) == 1, "participant headings have different native scales")
    return rows, scales


def appearance(element):
    return {key: value for key, value in element.attrib.items()
            if key not in ("x", "y", "dx", "dy", "width", "height", "id")}


def event_times(root):
    """Read native event and lifeline times independently of receipt arrays."""
    result = []
    parents = {child: parent for parent in root.iter() for child in parent}
    for element in root.iter():
        tag = element.tag.removeprefix(SVG)
        is_event = element.get("data-et") == "message"
        is_lifeline = "actor-line" in classes(element)
        is_activation = element.get("class", "").startswith("activation")
        if not (is_event or is_lifeline or is_activation):
            continue
        if tag == "line":
            values = [number(element, "y1"), number(element, "y2")]
        elif tag == "rect":
            values = [number(element, "y"), number(element, "height")]
        elif tag == "path":
            path = element.get("d", "")
            grammar = re.sub(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?|[\s,]", "", path, flags=re.I)
            require(grammar == "MC", "unknown self curve")
            values = [float(value) for value in re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", path, re.I)]
            require(len(values) == 8 and all(math.isfinite(value) for value in values), "unmeasured self curve")
            values = [values[1], values[7]]
        else:
            raise ValueError("Same-row heading contract: unknown event type")
        result.append([tag, element.get("data-id"), element.get("name"), values, element.get("transform"),
                       ancestry_scale(parents.get(element), root, parents)])
    require(result, "no event times")
    return result


def validate_same_row_pair(before_svg, after_svg, source, request, before, after):
    """Return true for a proven applied candidate, false for unchanged headings.

    If the new marker is absent, no row relaxation is introduced. An applied
    candidate must keep ordinary actorRows equal and satisfy the stronger
    saved-byte and physical-layout proof below.
    """
    old, new = ET.fromstring(before_svg), ET.fromstring(after_svg)
    require(old.tag == new.tag == SVG + "svg", "not an SVG pair")
    old_view, old_physical = saved_viewport(old, before)
    new_view, new_physical = saved_viewport(new, after)
    require(before.get("actorRows") == after.get("actorRows"), "complete actor row identity changed")
    if new.get(MARKER) is None:
        require(not after.get("headings", {}).get("applied"), "reported repair is absent from saved SVG")
        return False
    require(new.get(MARKER) == "wrapped" and old.get(MARKER) is None, "unknown or reused repair marker")
    require(request.get("plannedScale") == .75 and request.get("paperFit") == "auto"
            and request.get("appearance") is None, "explicit or out-of-scope request")
    require(not re.search(r"<br\b|%%\{|^\s*---|^\s*(?:actor|create|destroy|box|style|classDef)\b", source, re.I | re.M),
            "authored heading configuration cannot be rewrapped")
    aliases = dict(re.findall(r"^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$", source, re.M))
    require(4 <= len(aliases) <= 12 and all(4 <= len(name) <= 24 and not re.search(r"[\s\x00-\x7f]", name)
                                         for name in aliases.values()), "unbound automatic Japanese aliases")
    previous, old_scales = heading_nodes(old, aliases)
    current, new_scales = heading_nodes(new, aliases)
    require(old_scales == new_scales, "native outer heading scale changed")
    expected_scale = .75 * request["plannedScale"]
    require(all(abs(physical[index] / view[index + 2] - expected_scale) <= 1e-6
                for view, physical in ((old_view, old_physical), (new_view, new_physical)) for index in (0, 1)),
            "saved viewport changes the requested physical placement scale")
    tops, heights = [], []
    for identity in aliases:
        old_rect, old_text = previous[identity]
        rect, text = current[identity]
        old_rows, rows = list(old_text), list(text)
        require(len(old_rows) == 1 and len(rows) == 2 and all(content(row) for row in rows), "expected one-to-two automatic rows")
        require(content(rows[0]) + content(rows[1]) == aliases[identity], "characters were split, omitted or repeated")
        require(appearance(old_text) == appearance(text)
                and all(appearance(old_rows[0]) == appearance(row) for row in rows), "heading text appearance changed")
        require(appearance(old_rect) == appearance(rect), "heading box appearance changed")
        top, height = number(rect, "y"), number(rect, "height")
        require(height > 0 and abs(top + height - number(old_rect, "y") - number(old_rect, "height")) <= .001,
                "heading bottom or lifeline start moved")
        require(number(rows[0], "y") < number(rows[1], "y"), "heading rows are reordered or overlaid")
        for box, view, scale in ((old_rect, old_view, old_scales[identity]), (rect, new_view, new_scales[identity])):
            left, upper = number(box, "x") * scale, number(box, "y") * scale
            right, bottom = left + number(box, "width") * scale, upper + number(box, "height") * scale
            require(left >= view[0] - .04 and upper >= view[1] - .04
                    and right <= view[0] + view[2] + .04 and bottom <= view[1] + view[3] + .04,
                    "saved heading box lies outside its viewport")
        tops.append(top)
        heights.append(height)
    require(max(tops) - min(tops) <= .001 and max(heights) - min(heights) <= .001,
            "headings are staggered instead of sharing one aligned row")
    require(not any(element.get("data-zg-sequence-header-extension") is not None for element in new.iter()),
            "a lifeline extension was added")
    require(event_times(old) == event_times(new), "native event, activation or lifeline times changed")
    old_labels = [element for element in old.iter() if "messageText" in classes(element)]
    new_labels = [element for element in new.iter() if "messageText" in classes(element)]
    require(len(old_labels) == len(new_labels) > 0 and all(
        content(left) == content(right) and left.get("y") == right.get("y")
        and left.get("transform") == right.get("transform")
        and appearance(left) == appearance(right) for left, right in zip(old_labels, new_labels)),
        "whole message labels or their event row changed")
    require(abs(before["widthPt"] - after["widthPt"]) <= .05, "outer width changed")
    require(0 < after["heightPt"] <= after["paperBounds"]["heightPt"] + .01, "height exceeds the paper budget")
    require(after["minPaintPt"] >= max(8, before["minPaintPt"] - .01), "physical type became smaller")
    require(after.get("messageInkContacts") == [], "self-message contacts remain")
    boxes = after.get("participantBoxes")
    require(isinstance(boxes, list) and len(boxes) == len(aliases) and all(
        isinstance(box, dict) and isinstance(box.get("padding"), dict) and set(box["padding"]) == GUTTERS
        and all(type(value) in (int, float) and math.isfinite(value)
        and value * .75 >= 1.5 for value in box["padding"].values()) for box in boxes),
        "measured heading glyph gutters are incomplete or too small")
    require(after.get("headings") == after.get("reopenedHeadings") and after.get("headings", {}).get("applied") is True,
            "reopened heading measurements differ")
    observed = after["headings"].get("rows")
    require(isinstance(observed, list) and len(observed) == len(aliases)
            and {row.get("id") for row in observed} == set(aliases), "observed heading ownership differs")
    for row in observed:
        rect, text = current[row["id"]]
        require(row.get("text") == aliases[row["id"]] and row.get("lines") == [content(span) for span in text]
                and isinstance(row.get("y"), (int, float)) and math.isfinite(row["y"])
                and isinstance(row.get("height"), (int, float)) and math.isfinite(row["height"])
                and abs(row["y"] - number(rect, "y")) <= .001
                and abs(row["height"] - number(rect, "height")) <= .001,
                "reported heading geometry differs from the saved SVG")
    require({box.get("id") for box in boxes} == set(aliases) and all(
        box.get("text") == aliases[box["id"]] and box.get("lines") == [content(span) for span in current[box["id"]][1]]
        for box in boxes), "measured glyph gutters belong to another heading")
    for box in boxes:
        rectangle = current[box["id"]][0]
        scale_px = new_scales[box["id"]] * new_physical[0] / new_view[2] / .75
        padding = box["padding"]
        require(padding["left"] + padding["right"] < number(rectangle, "width") * scale_px
                and padding["top"] + padding["bottom"] < number(rectangle, "height") * scale_px,
                "measured gutters exceed their saved heading box")
    return True
