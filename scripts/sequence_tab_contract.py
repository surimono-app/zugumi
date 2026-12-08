"""Check repaired keyword coordinates directly in each saved sequence SVG.

The comparison already binds source meaning and all surrounding content. This
additional proof covers the polygon and keyword coordinates that are allowed
to change. Browser glyph measurements remain necessary for the final gutters;
reported measurements cannot authorize a missing, nonfinite or detached tab.
"""

import math
import re

SVG = "{http://www.w3.org/2000/svg}"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?"
EPSILON = .04
KEYWORDS = {"loop", "alt", "opt", "par", "critical", "break"}


def classes(element):
    return set(element.get("class", "").split())


def number(value, require, label):
    require(isinstance(value, str) and re.fullmatch(NUMBER, value, re.I) is not None,
            "Saved keyword geometry has no scalar coordinate: " + label)
    result = float(value)
    require(math.isfinite(result), "Saved keyword geometry is nonfinite: " + label)
    return result


def identity(element, root, parents, require):
    current = element
    while current is not None:
        require(current.get("transform") is None and not current.get("style"),
                "Saved keyword geometry has an unmeasured transform or CSS override")
        if current is root:
            return
        current = parents.get(current)
    require(False, "Saved keyword geometry escaped the SVG")


def frame_bounds(lines, root, parents, require):
    horizontal, vertical = [], []
    require(4 <= len(lines) <= 132, "Saved keyword frame has an incomplete border inventory")
    for line in lines:
        require(line.tag == SVG + "line", "Saved keyword frame has an unknown border shape")
        shift = 0
        transform = line.get("transform")
        if transform is None:
            identity(line, root, parents, require)
        else:
            # Empty-band compaction retains the original row coordinates and
            # adds a negative time-only shift to lower borders and dividers.
            match = re.fullmatch(r"translate\(\s*(" + NUMBER + r")[,\s]+(" + NUMBER + r")\s*\)", transform, re.I)
            require(root.get("data-zg-sequence-height") == "empty-bands" and not line.get("style")
                    and match is not None, "Saved frame has an unknown time transform")
            horizontal_shift = number(match[1], require, "frame time transform x")
            shift = number(match[2], require, "frame time transform y")
            require(horizontal_shift == 0 and shift <= 0, "Saved frame time transform changes its horizontal lane")
            identity(parents.get(line), root, parents, require)
        x1, y1, x2, y2 = [number(line.get(name), require, name) for name in ("x1", "y1", "x2", "y2")]
        y1 += shift
        y2 += shift
        if abs(y1 - y2) <= EPSILON and abs(x1 - x2) > EPSILON:
            horizontal.append((min(x1, x2), max(x1, x2), (y1 + y2) / 2))
        elif abs(x1 - x2) <= EPSILON and abs(y1 - y2) > EPSILON:
            vertical.append(((x1 + x2) / 2, min(y1, y2), max(y1, y2)))
        else:
            require(False, "Saved keyword frame has a diagonal or empty border")
    require(len(horizontal) >= 2 and len(vertical) == 2, "Saved keyword frame is not rectangular")
    horizontal.sort(key=lambda line: line[2])
    left, right = min(line[0] for line in horizontal), max(line[1] for line in horizontal)
    top, bottom = horizontal[0][2], horizontal[-1][2]
    require(right > left and bottom > top and all(
        abs(a - left) <= EPSILON and abs(b - right) <= EPSILON for a, b, _ in horizontal),
        "Saved keyword frame borders do not share one positive rectangle")
    require(all(horizontal[index][2] > horizontal[index - 1][2] + EPSILON for index in range(1, len(horizontal)))
            and all(abs(a - top) <= EPSILON and abs(b - bottom) <= EPSILON for _, a, b in vertical)
            and any(abs(x - left) <= EPSILON for x, _, _ in vertical)
            and any(abs(x - right) <= EPSILON for x, _, _ in vertical),
            "Saved keyword frame has inconsistent sides or branch dividers")
    return left, top, right, bottom


def tab_bounds(polygon, require):
    tokens = re.split(r"[\s,]+", polygon.get("points", "").strip())
    require(len(tokens) == 10, "Saved keyword tab must have five vertices")
    left, top, right, top2, right2, notch_top, notch_left, bottom, left2, bottom2 = [
        number(token, require, "polygon point") for token in tokens]
    require(abs(left - left2) <= EPSILON and abs(right - right2) <= EPSILON
            and abs(top - top2) <= EPSILON and abs(bottom - bottom2) <= EPSILON
            and left < notch_left < right and top < notch_top < bottom,
            "Saved keyword tab has an unknown or nonpositive notch shape")
    return left, top, right, bottom, notch_left


def validate_saved_keyword_tabs(svg_root, require):
    """Validate only a repaired target's saved tab/frame coordinates.

    Before drawings can contain the reproduced keyword overhang, so callers
    apply this contract to target after drawings. Coordinates remain in the
    shared native space; transformed or stylesheet-controlled tabs are refused.
    """
    require(svg_root.tag == SVG + "svg", "Saved keyword drawing is not an SVG")
    nodes = list(svg_root.iter())
    parents = {child: parent for parent in nodes for child in parent}
    require(not any(element.tag == SVG + "style" for element in nodes),
            "Saved keyword geometry has an unresolved stylesheet")
    frames = [element for element in nodes if element.get("data-et") == "control-structure"]
    ids = [frame.get("data-id") for frame in frames]
    require(1 <= len(frames) <= 32 and all(ids) and len(set(ids)) == len(ids),
            "Saved keyword frame identities are missing, duplicated or unbounded")

    def owner(element):
        while element is not None:
            if element.get("data-et") == "control-structure":
                return element
            element = parents.get(element)
        return None

    tabs = [element for element in nodes if "labelBox" in classes(element)]
    words = [element for element in nodes if "labelText" in classes(element)]
    require(len(tabs) == len(words) == len(frames)
            and all(owner(element) in frames for element in tabs + words),
            "Saved keyword tabs are missing or detached from their own frames")
    for frame in frames:
        owned_tabs = [element for element in tabs if owner(element) is frame]
        owned_words = [element for element in words if owner(element) is frame]
        require(len(owned_tabs) == len(owned_words) == 1, "A saved frame must own exactly one keyword and tab")
        polygon, word = owned_tabs[0], owned_words[0]
        require(polygon.tag == SVG + "polygon" and word.tag == SVG + "text",
                "Saved keyword members have unknown shapes")
        identity(polygon, svg_root, parents, require)
        identity(word, svg_root, parents, require)
        bounds = frame_bounds([element for element in nodes if "loopLine" in classes(element)
                               and owner(element) is frame], svg_root, parents, require)
        left, top, right, bottom, notch_left = tab_bounds(polygon, require)
        require(abs(left - bounds[0]) <= EPSILON and abs(top - bounds[1]) <= EPSILON
                and right <= bounds[2] + EPSILON and bottom <= bounds[3] + EPSILON,
                "Saved keyword tab is not anchored inside its own frame")
        require("".join(word.itertext()).strip() in KEYWORDS
                and all(child.tag == SVG + "tspan" and not list(child) for child in word),
                "Saved keyword text has unsupported descendants or content")
        x = number(word.get("x"), require, "keyword x")
        y = number(word.get("y"), require, "keyword y")
        for index, element in enumerate((word, *word)):
            identity(element, svg_root, parents, require)
            require(element.get("rotate") is None, "Saved keyword text has an unmeasured rotation")
            require(index < 2 or element.get("x") is not None,
                    "Saved keyword spans have an unmeasured advancing anchor")
            horizontal = number(element.get("x"), require, "keyword/span x") if element.get("x") is not None else x
            vertical = number(element.get("y"), require, "keyword/span y") if element.get("y") is not None else y
            for name in ("dx", "dy"):
                if element.get(name) is not None:
                    value = number(element.get(name), require, "keyword/span " + name)
                    if name == "dx": horizontal += value
                    else: vertical += value
            require(left < horizontal < notch_left and top < vertical < bottom,
                    "Saved keyword or span anchor lies outside its own tab")
            if element is word:
                x, y = horizontal, vertical
    return True
