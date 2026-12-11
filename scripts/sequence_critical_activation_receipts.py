"""Verify the source-owned critical-frame extension from saved SVGs."""

from copy import deepcopy
from hashlib import sha256
import json
import math
import re
import struct
import xml.etree.ElementTree as ET

from rc37_receipts import same_json
from rc40_receipt_common import bind_pairs, compare_contacts, file_reader, sequence_invariants
from sequence_keyword_geometry import inherited, signature, scalar, validate_keyword_geometry
from sequence_tab_contract import NUMBER, frame_bounds, tab_bounds, validate_saved_keyword_tabs
from verify_rc24 import canonical_svg_signature, compare_sequence_semantics

TARGET = "fixtures/sequence-caption-cases/seq-caption-critical-six.mmd"
TARGET_ALIAS = "fixtures/sequence-identifier-cases/seq-identifier-left-active.mmd"
BASELINE_CORE = "0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df"
BASELINE_SOURCE = "4b1ca871fca5d8a34eb637a7e1d45376a435ac37"
SVG = "{http://www.w3.org/2000/svg}"
PRODUCER = "tests/inspect_sequence_critical_activation_clearance.py"
CONTROL_NAMES = {
    "available", "idempotent", "source-message", "source-condition", "source-alias", "source-kind",
    "activation-owner", "frame-id", "nested-frame", "unknown-marker", "tab-shape", "root-transform",
    "line-transform", "unknown-shape", "insufficient-left-gap", "occupied-gap", "paper-width", "paper-height",
    "planned-scale", "small-keyword", "measurement-failure", "early-measurement-mutation", "late-measurement-failure",
    "late-write-failure", "late-noop-write", "late-condition-time", "late-event-time", "late-activation-height",
    "late-frame-paint", "late-marker-paint", "late-source-owner", "late-root-namespace", "namespace-write-failure",
    "late-final-audit",
}
COMPACT_CONTROL_NAMES = CONTROL_NAMES | {"insufficient-bevel", "late-bevel-collapse", "late-keyword-x"}
MEASUREMENT_INPUTS = {
    TARGET_ALIAS,
    PRODUCER, "tests/sequence_critical_activation_measurement.py", "tests/sequence_critical_activation_controls.py",
    "tests/browser_sequence_critical_activation.ts", "tests/browser_native_readability.ts",
    "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_tab_padding.py",
    "tests/sequence_keyword_measurement.py", "tests/inspect_sequence_lanes.py", "tests/inspect_native_refinements.py",
    "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py", "tests/inspect_sequence_caption_replies.py",
    "tests/inspect_sequence_self_label_clearance.py", "tests/inspect_sequence_columns.py", "tests/inspect_sequence_density.py",
    "scripts/sequence_critical_activation_receipts.py", "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py",
    "scripts/browser_env.py", "scripts/browser-lock.json", "scripts/verify_rc24.py", "scripts/rc40_receipt_common.py",
    "package.json", "bun.lock", "comparison/vendor/mermaid-12.2.0.min.js",
}


def critical_activation_inputs(root):
    return sorted(MEASUREMENT_INPUTS | {path.relative_to(root).as_posix() for path in (root / "src").rglob("*.ts")}
                  | {path for path, _ in critical_activation_conditions().values()})


def critical_activation_conditions():
    """Keep the production request matrix independent of the browser runner."""
    def request(paper="A4", fit="auto", **extra):
        return dict(mode="view", paper=paper, plannedScale=1, paperFit=fit,
                    theme="sumikei", appearance=None, **extra)
    result = {f"critical-narrow-{paper}-{fit}": (TARGET, request(paper, fit))
              for paper in ("A4", "A5") for fit in ("auto", "fixed")}
    for paper in ("A4", "A5"):
        req = request(paper)
        req["appearance"] = {"paddingPt": 8}
        result[f"critical-narrow-{paper}-padding"] = (TARGET, req)
    for paper in ("A4", "A5"):
        req = request(paper)
        req["appearance"] = {"rulePt": 1.5}
        result[f"critical-narrow-{paper}-rule"] = (TARGET, req)
        result[f"critical-narrow-{paper}-font-floor"] = (TARGET, request(paper, minFontSizePt=10))
        req = request(paper)
        req["theme"] = {"schemaVersion": 1, "id": "critical-frame-protected", "version": "1",
                        "sizes": {"groupPt": 9 if paper == "A5" else 12}, "requiredProperties": ["sizes.groupPt"]}
        result[f"critical-narrow-{paper}-required-type"] = (TARGET, req)
        for scale in (.75, 1.25):
            req = request(paper)
            req["plannedScale"] = scale
            result[f"critical-narrow-{paper}-scale-{scale}"] = (TARGET, req)
    others = {
        "nested-triple": "fixtures/rc40-sequence-tab-cases/nested-triple.mmd",
        "nested-caption": "fixtures/sequence-caption-cases/seq-caption-nested-six.mmd",
        "critical-wide": "fixtures/rc40-sequence-tab-cases/critical-wide.mmd",
        "opt-six": "fixtures/rc40-sequence-tab-cases/opt-six.mmd",
        "sibling": "fixtures/rc40-sequence-tab-cases/sibling.mmd",
        "authored-active": "fixtures/sequence-clearance-cases/seq-clearance-authored-active-six.mmd",
        "inline-critical": "fixtures/sequence-clearance-cases/seq-clearance-critical-left-six.mmd",
        "long-critical": "fixtures/sequence-clearance-cases/seq-clearance-critical-long-six.mmd",
    }
    result.update({name + "-A4-auto": (path, request()) for name, path in others.items()})
    return result


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def close(a, b, tolerance=.04):
    return finite(a) and finite(b) and abs(a - b) <= tolerance


def touches(a, b):
    return (a["left"] < b["right"] - .01 and a["right"] > b["left"] + .01
            and a["top"] < b["bottom"] - .01 and a["bottom"] > b["top"] + .01)


def ink_box(box, require):
    require(isinstance(box, dict) and set(box) == {"left", "right", "top", "bottom"}
            and all(finite(value) for value in box.values()) and box["right"] >= box["left"]
            and box["bottom"] >= box["top"], "Critical-frame ink box is incomplete")
    return box


def same_critical_frame_measurement(live, reopened):
    """Ignore only the host file URL in an otherwise identical marker paint."""
    def normalized(value):
        result = deepcopy(value)
        if isinstance(result, dict):
            for row in result.get("members", []):
                if isinstance(row.get("paint"), str):
                    row["paint"] = re.sub(r'''url\(["']?[^#)]*#([^"')]+)["']?\)''', r"url(#\1)", row["paint"])
        return result
    return same_json(normalized(live), normalized(reopened))


def critical_frame_measurements(root, measured, require):
    """Bind every visible member, native matrix and stroke envelope to its SVG.

    Text glyph bounds come from the pinned browser. Rectangles, polygons and
    straight rules are independently reconstructed from saved coordinates.
    The inventory cannot omit a visible obstacle or substitute a stale shape.
    """
    require(isinstance(measured, dict) and measured.get("rootAttributes") == dict(root.attrib),
            "Critical-frame measurement differs from its saved root")
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    require(not any(node.tag == SVG + "style" for node in root.iter()),
            "Critical-frame measurement has an unresolved stylesheet")

    def excluded(node):
        current = node
        while current is not None:
            if current.tag in {SVG + name for name in ("defs", "marker", "clipPath", "mask", "pattern")}:
                return True
            current = parents.get(current)
        return (node.get("data-zg-role") == "paper"
                or inherited(node, "display", parents, "inline") == "none"
                or inherited(node, "visibility", parents, "visible") == "hidden"
                or inherited(node, "opacity", parents, "1") == "0"
                or (inherited(node, "fill", parents, "black") == "none"
                    and inherited(node, "stroke", parents, "none") == "none"))

    expected = [(index, node) for index, node in enumerate(nodes)
                if node.tag in {SVG + name for name in ("text", "rect", "line", "path", "polygon", "polyline", "circle", "ellipse")}
                and not excluded(node)]
    records = measured.get("members")
    require(isinstance(records, list) and 1 <= len(records) == len(expected) <= 2048,
            "Critical-frame measurement omits visible ink")
    result = {}
    for (index, node), record in zip(expected, records):
        lineage, current, dy = [], node, 0
        while current is not root:
            require(current is not None and not current.get("style"), "Critical frame has unsupported inherited geometry")
            transform = current.get("transform")
            if transform:
                match = re.fullmatch(r"translate\(\s*(" + NUMBER + r")[,\s]+(" + NUMBER + r")\s*\)", transform, re.I)
                require(match is not None and float(match[1]) == 0 and float(match[2]) <= 0
                        and root.get("data-zg-sequence-height") == "empty-bands", "Critical frame has an unknown time transform")
                dy += float(match[2])
            current = parents.get(current)
            if current is not root:
                lineage.append([current.tag.removeprefix(SVG), dict(current.attrib)])
        require(isinstance(record, dict) and record.get("index") == index
                and record.get("signature") == signature(node) and record.get("ancestors") == lineage,
                "Critical-frame member has stale coordinates, content, paint or ancestry")
        matrix = record.get("matrix")
        require(isinstance(matrix, list) and len(matrix) == 6
                and all(close(a, b, .0001 if index == 5 else .000001)
                        for index, (a, b) in enumerate(zip(matrix, (1, 0, 0, 1, 0, dy)))),
                "Critical-frame native matrix differs from its saved transform")
        bounds = record.get("glyphBounds")
        require(isinstance(bounds, list) and len(bounds) == 4 and all(finite(value) for value in bounds)
                and bounds[2] >= 0 and bounds[3] >= 0 and isinstance(record.get("paint"), str) and record["paint"],
                "Critical-frame glyph or paint measurement is incomplete")
        kind = node.tag.removeprefix(SVG)
        number = lambda name: scalar(node.get(name), require, name)
        known = None
        if kind == "rect":
            known = [number("x"), number("y"), number("width"), number("height")]
        elif kind == "line":
            x1, y1, x2, y2 = [number(name) for name in ("x1", "y1", "x2", "y2")]
            require(close(x1, x2) or close(y1, y2), "Critical-frame drawing has a diagonal line")
            known = [min(x1, x2), min(y1, y2), abs(x2-x1), abs(y2-y1)]
        elif kind == "polygon":
            points = [float(value) for value in re.split(r"[\s,]+", node.get("points", "").strip())]
            require(len(points) >= 6 and len(points) % 2 == 0 and all(math.isfinite(value) for value in points),
                    "Critical-frame polygon is malformed")
            xs, ys = points[::2], points[1::2]
            known = [min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)]
        if known is not None:
            require(all(close(a, b) for a, b in zip(bounds, known)), "Critical-frame native bounds differ from saved shape coordinates")
        stroke = 0 if inherited(node, "stroke", parents, "none") == "none" else scalar(inherited(node, "stroke-width", parents, "1px"), require, "stroke width")
        join = inherited(node, "stroke-linejoin", parents, "miter")
        miter = scalar(inherited(node, "stroke-miterlimit", parents, "4"), require, "miter limit")
        cap = inherited(node, "stroke-linecap", parents, "butt")
        require(join in ("miter", "round", "bevel") and cap in ("butt", "round", "square")
                and stroke >= 0 and miter >= 1, "Critical-frame stroke envelope is unsupported")
        factor = miter if kind in ("path", "polygon", "polyline", "text") and join == "miter" else 1
        if kind in ("path", "polyline", "text") and cap == "square":
            factor = max(factor, math.sqrt(2))
        spread = stroke * factor / 2
        x, y, width, height = bounds
        expected_ink = dict(left=x-spread, right=x+width+spread, top=y+dy-spread, bottom=y+dy+height+spread)
        box = ink_box(record.get("inkBounds"), require)
        require(all(close(box[key], expected_ink[key]) for key in box), "Critical-frame measured ink differs from saved stroke geometry")
        result[index] = record
    markers = measured.get("markers")
    expected_markers = [(index, end) for index, node in expected for end in ("marker-start", "marker-end")
                        if node.get(end) and node.get(end) != "none"]
    require(isinstance(markers, list) and [(record.get("index"), record.get("end")) for record in markers] == expected_markers,
            "Critical-frame marker inventory differs")
    for record in markers:
        ink_box(record.get("inkBounds"), require)
    return result


def _critical_frame_parts(root, require):
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    frames = [node for node in nodes if node.get("data-et") == "control-structure"]
    require(len(frames) == 1 and frames[0].get("data-id"), "Critical extension requires one source-owned frame")
    frame = frames[0]
    lines = [node for node in frame.iter() if "loopLine" in node.get("class", "").split()]
    tabs = [node for node in frame.iter() if "labelBox" in node.get("class", "").split()]
    words = [node for node in frame.iter() if "labelText" in node.get("class", "").split()]
    activations = [node for node in nodes if node.tag == SVG + "rect" and node.get("class", "").startswith("activation")]
    lifelines = [node for node in nodes if "actor-line" in node.get("class", "").split()]
    require(len(lines) == 5 and len(tabs) == len(words) == len(activations) == 1 and len(lifelines) == 6
            and "".join(words[0].itertext()) == "critical" and not len(words[0]), "Critical extension has a different source topology")
    bounds = frame_bounds(lines, root, parents, require)
    tab = tab_bounds(tabs[0], require)
    require(close(tab[0], bounds[0]) and close(tab[1], bounds[1]), "Critical tab is detached from its frame")
    return nodes, parents, frame, lines, tabs[0], words[0], activations[0], lifelines, bounds


def normalize_critical_frame_extension(before, after, after_geometry, require):
    """Audit and undo only the permitted frame x extension in a copied SVG.

    This entry also composes with the older RC39 joint-header proof: validate
    final saved geometry here, then pass the returned copy to the existing
    condition-y reader. No arbitrary border or tab movement is ignored.
    """
    return _normalize_critical_frame_change(before, after, after_geometry, require, bevel=False)


def normalize_critical_frame_bevel_extension(before, after, after_geometry, require):
    """Audit the compact tab's right bevel without changing its text rectangle.

    The ordinary A4 transaction remains translation-only. The compact branch
    requires the 12 px keyword, maximal available left displacement, and only
    the minimum right-edge trim needed for the original activation clearance.
    The complete header moves down just enough to clear the incoming arrow;
    conditions, their paper patches and event coordinates remain unchanged.
    """
    return _normalize_critical_frame_change(before, after, after_geometry, require, bevel=True)


def _normalize_critical_frame_change(before, after, after_geometry, require, *, bevel):
    old_nodes, old_parents, old_frame, old_lines, old_tab, old_word, _, _, old_bounds = _critical_frame_parts(before, require)
    nodes, parents, frame, lines, tab, word, activation, lifelines, bounds = _critical_frame_parts(after, require)
    validate_saved_keyword_tabs(after, require)
    measured = critical_frame_measurements(after, after_geometry, require)
    require(len(old_nodes) == len(nodes) and old_frame.get("data-id") == frame.get("data-id")
            and all(close(a, b, .00001) for a, b in zip(old_bounds[2 if bevel else 1:], bounds[2 if bevel else 1:])),
            "Critical extension changed its frame owner, right boundary or event times")
    shift = bounds[0] - old_bounds[0]
    require(math.isfinite(shift) and shift < -.04, "Critical frame did not extend left")
    header_shift = bounds[1] - old_bounds[1] if bevel else 0
    trim = 0
    if bevel:
        require(math.isfinite(header_shift) and header_shift > .04,
                "Compact critical header did not clear the incoming arrow vertically")
        old_points = [float(value) for value in re.split(r"[\s,]+", old_tab.get("points", "").strip())]
        points = [float(value) for value in re.split(r"[\s,]+", tab.get("points", "").strip())]
        old_shape, shape = tab_bounds(old_tab, require), tab_bounds(tab, require)
        trim = old_shape[2] + shift - shape[2]
        font_px = scalar(inherited(word, "font-size", parents, "16px"), require, "font size")
        old_font_px = scalar(inherited(old_word, "font-size", old_parents, "16px"), require, "font size")
        require(close(font_px, 12, .001) and close(old_font_px, 12, .001),
                "Compact critical bevel requires the original 12 px keyword")
        require(trim > .04 and shape[2] - shape[4] >= font_px * .2 - .0001,
                "Compact critical bevel lost its minimum visible width")
        require(len(old_points) == len(points) == 10 and all(close(current-old,
                    shift - (trim if index in (2, 4) else 0) if index % 2 == 0 else header_shift, .00002)
                    for index, (old, current) in enumerate(zip(old_points, points)))
                and close(float(word.get("x"))-float(old_word.get("x")), shift, .00002)
                and close(float(word.get("y"))-float(old_word.get("y")), header_shift, .00002),
                "Compact critical bevel moved its text rectangle or keyword inset")
    changed = {}
    vertical_changed = {}
    for old_line, line in zip(old_lines, lines):
        require(old_nodes.index(old_line) == nodes.index(line), "Critical extension reordered frame rules")
        for key in ("x1", "x2"):
            old = float(old_line.get(key))
            expected = old + shift if close(old, old_bounds[0], .00001) else old
            require(close(float(line.get(key)), expected, .00001), "Critical extension moved an unrelated border endpoint")
        if bevel:
            for key in ("y1", "y2"):
                old_y = float(old_line.get(key))
                expected = old_y + header_shift if close(old_y, old_bounds[1], .00001) else old_y
                require(close(float(line.get(key)), expected, .00001),
                        "Compact critical header changed an unrelated frame time")
            require(line.get("transform") == old_line.get("transform"), "Compact critical header changed its time transform")
            if any(close(float(old_line.get(key)), old_bounds[1], .00001) for key in ("y1", "y2")):
                horizontal = close(float(old_line.get("y1")), float(old_line.get("y2")), .00001)
                vertical_changed[nodes.index(line)] = (header_shift, header_shift if horizontal else 0)
        else:
            require(all(line.get(key) == old_line.get(key) for key in ("y1", "y2", "transform")),
                    "Critical extension changed a frame time or transform")
        if close(float(old_line.get("x1")), old_bounds[0]) or close(float(old_line.get("x2")), old_bounds[0]):
            changed[nodes.index(line)] = (close(float(line.get("x1")), float(line.get("x2"))))
    require(len(changed) == 4, "Critical extension changed an incomplete border")
    changed[nodes.index(tab)] = changed[nodes.index(word)] = True
    if bevel:
        require(len(vertical_changed) == 3, "Compact critical header changed an incomplete upper frame")
        vertical_changed[nodes.index(tab)] = vertical_changed[nodes.index(word)] = (header_shift, header_shift)
    affected = set(changed) | set(vertical_changed)
    activation_box = measured[nodes.index(activation)]["inkBounds"]
    tab_box, word_box = [measured[nodes.index(node)]["inkBounds"] for node in (tab, word)]
    require(all(box["right"] <= activation_box["left"] - 2.25 + .04 for box in (tab_box, word_box)),
            "Critical keyword still covers activation ink or lost its required clearance")
    old_tab_boxes = [{**box, "left": box["left"]-shift, "right": box["right"]-shift} for box in (tab_box, word_box)]
    old_tab_boxes[0]["right"] += trim
    for box in old_tab_boxes:
        box["top"] -= header_shift
        box["bottom"] -= header_shift
    require(all(touches(box, activation_box) for box in old_tab_boxes), "Critical extension did not reproduce both owned activation contacts")
    old_members = {line.get("data-id") or line.get("name") for line in lifelines if old_bounds[0] < float(line.get("x1")) < old_bounds[2]}
    members = {line.get("data-id") or line.get("name") for line in lifelines if bounds[0] < float(line.get("x1")) < bounds[2]}
    require(old_members == members and len(members) == 2, "Critical extension acquired an excluded participant")
    preceding = [line for line in lifelines if float(line.get("x1")) < old_bounds[0]]
    require(len(preceding) == 1, "Critical extension has an ambiguous preceding participant")
    left_rule = next(line for line in lines if close(float(line.get("x1")), bounds[0]) and close(float(line.get("x2")), bounds[0]))
    require(measured[nodes.index(left_rule)]["inkBounds"]["left"] >= measured[nodes.index(preceding[0])]["inkBounds"]["right"] + 4 - .04,
            "Critical extension lost the preceding lifeline gutter")
    view = [float(value) for value in re.split(r"[\s,]+", after.get("viewBox", "").strip())]
    require(len(view) == 4 and all(math.isfinite(value) for value in view),
            "Critical extension has an invalid viewport")
    if bevel:
        old_left_ink = measured[nodes.index(left_rule)]["inkBounds"]["left"] - shift
        preceding_right = measured[nodes.index(preceding[0])]["inkBounds"]["right"]
        available_shift = max(preceding_right + 4 - old_left_ink,
                              view[0] + 2 - old_left_ink, view[0] + 2 - old_tab_boxes[0]["left"])
        clearance_limit = activation_box["left"] - 2.25
        ordinary_shift = clearance_limit - max(box["right"] for box in old_tab_boxes)
        require(close(shift, available_shift, .0001) and ordinary_shift < available_shift - .04
                and close(trim, old_tab_boxes[0]["right"] + shift - clearance_limit, .0001),
                "Compact critical bevel is not the minimum trim at the available left boundary")
        _validate_compact_header_interval(nodes, parents, frame, lines, tab, word, old_bounds,
                                         measured, after_geometry["markers"], header_shift, require)
    virtual = {index: dict(row["inkBounds"]) for index, row in measured.items()}
    for index, move_right in changed.items():
        virtual[index]["left"] -= shift
        if move_right:
            virtual[index]["right"] -= shift
        if index == nodes.index(tab):
            virtual[index]["right"] += trim
    for index, (top_shift, bottom_shift) in vertical_changed.items():
        virtual[index]["top"] -= top_shift
        virtual[index]["bottom"] -= bottom_shift
    markers = after_geometry["markers"]
    for index in affected:
        for other in measured:
            if index != other:
                require(not touches(measured[index]["inkBounds"], measured[other]["inkBounds"])
                        or touches(virtual[index], virtual[other]), "Critical extension introduced a new graphic contact")
        for marker in markers:
            require(not touches(measured[index]["inkBounds"], marker["inkBounds"])
                    or touches(virtual[index], marker["inkBounds"]), "Critical extension introduced a marker contact")
    require(len(view) == 4 and all(math.isfinite(value) for value in view)
            and all(measured[index]["inkBounds"]["left"] >= view[0] + 2 - .04 for index in affected),
            "Critical extension escaped its existing viewport")
    normalized = deepcopy(after)
    copy_nodes = list(normalized.iter())[1:]
    for old_line, line in zip(old_lines, lines):
        copy = copy_nodes[nodes.index(line)]
        for key in ("x1", "x2"):
            copy.set(key, old_line.get(key))
        if bevel:
            for key in ("y1", "y2"):
                copy.set(key, old_line.get(key))
    points = [float(value) for value in re.split(r"[\s,]+", tab.get("points").strip())]
    copy_nodes[nodes.index(tab)].set("points", " ".join(str(value-shift + (trim if index in (2, 4) else 0)
        if index % 2 == 0 else value-header_shift) for index, value in enumerate(points)))
    copy_nodes[nodes.index(word)].set("x", str(float(word.get("x"))-shift))
    if bevel:
        copy_nodes[nodes.index(word)].set("y", str(float(word.get("y"))-header_shift))
    summary = dict(frame=frame.get("data-id"), shiftPx=shift, clearedActivationContacts=2,
                   activationClearancePx=activation_box["left"]-max(tab_box["right"], word_box["right"]))
    if bevel:
        retained = [marker for marker in markers if any(touches(box, marker["inkBounds"]) for box in (tab_box, word_box))]
        require(retained == [], "Compact critical header still covers marker ink")
        summary.update(bevelTrimPx=trim, remainingBevelPx=tab_bounds(tab, require)[2]-tab_bounds(tab, require)[4],
                       retainedMarkerContacts=0, headerShiftPx=header_shift)
    return normalized, summary


def _validate_compact_header_interval(nodes, parents, frame, lines, tab, word, old_bounds,
                                      measured, markers, header_shift, require):
    """Reconstruct the incoming arrow and first branch from the saved scene."""
    events = [node for node in nodes if node.get("data-et") == "message"]
    require(events and all(node.tag == SVG + "line" for node in events),
            "Compact critical header has an unknown event inventory")
    incoming = [marker for marker in markers if marker["index"] == nodes.index(events[0]) and marker["end"] == "marker-end"]
    require(len(incoming) == 1, "Compact critical header has no single incoming arrow marker")
    tab_box = measured[nodes.index(tab)]["inkBounds"]
    horizontal_before = {**tab_box, "top": tab_box["top"]-header_shift, "bottom": tab_box["bottom"]-header_shift}
    require(touches(horizontal_before, incoming[0]["inkBounds"])
            and close(header_shift, incoming[0]["inkBounds"]["bottom"] + 2.25 - horizontal_before["top"], .0001),
            "Compact critical header did not use the minimum incoming-arrow clearance")
    horizontal = [node for node in lines if close(float(node.get("y1")), float(node.get("y2")), .00001)]
    require(len(horizontal) == 3, "Compact critical header has an unknown branch divider")
    top_rule, divider, bottom_rule = sorted(horizontal, key=lambda node: float(node.get("y1")))
    branch_end = float(divider.get("y1"))
    owned = [node for node in events if old_bounds[1] < float(node.get("y1")) < branch_end]
    require(owned and float(events[0].get("y1")) < old_bounds[1],
            "Compact critical header did not retain its preceding arrow and first branch")
    limits = [measured[nodes.index(node)]["inkBounds"]["top"] for node in (divider, bottom_rule)]
    for event in owned:
        index = nodes.index(event)
        limits.append(measured[index]["inkBounds"]["top"])
        siblings = list(parents[event])
        position = siblings.index(event) - 1
        labels = []
        while position >= 0 and "messageText" in siblings[position].get("class", "").split():
            labels.append(siblings[position])
            position -= 1
        require(labels, "Compact critical header lost a first-branch event label")
        limits.extend(measured[nodes.index(node)]["inkBounds"]["top"] for node in labels)
        limits.extend(marker["inkBounds"]["top"] for marker in markers if marker["index"] == index)
    captions = [node for node in frame.iter() if set(node.get("class", "").split()) & {"loopText", "sectionTitle"}]
    require(captions, "Compact critical header has no source conditions")
    caption_members = list(captions)
    for condition in captions:
        siblings = list(parents[condition])
        position = siblings.index(condition)
        patch = siblings[position-1] if position else None
        if patch is not None and patch.get("data-zg-sequence-caption-background") is not None:
            require(patch.tag == SVG + "rect" and patch.get("data-zg-sequence-caption-background") == "paper"
                    and parents[patch] is frame, "Compact critical header has an unknown condition paper patch")
            caption_members.append(patch)
    condition_top = min(measured[nodes.index(node)]["inkBounds"]["top"] for node in caption_members)
    require(tab_box["bottom"] <= min(limits) - 2.25 + .04
            and measured[nodes.index(top_rule)]["inkBounds"]["bottom"] <= condition_top - 2.25 + .04,
            "Compact critical header crossed its unchanged first branch or condition interval")


def validate_critical_frame_pair(before, after, before_geometry, after_geometry, require):
    return _validate_critical_frame_pair(before, after, before_geometry, after_geometry, require, bevel=False)


def validate_critical_frame_bevel_pair(before, after, before_geometry, after_geometry, require):
    """Bind the compact bevel change to every original glyph and saved member."""
    return _validate_critical_frame_pair(before, after, before_geometry, after_geometry, require, bevel=True)


def _validate_critical_frame_pair(before, after, before_geometry, after_geometry, require, *, bevel):
    old = critical_frame_measurements(before, before_geometry, require)
    normalizer = normalize_critical_frame_bevel_extension if bevel else normalize_critical_frame_extension
    normalized, summary = normalizer(before, after, after_geometry, require)
    old_nodes, _, _, old_lines, old_tab, old_word, _, _, old_bounds = _critical_frame_parts(before, require)
    nodes, _, _, lines, tab, word, _, _, _ = _critical_frame_parts(after, require)
    copy_nodes = list(normalized.iter())[1:]
    old_points = [float(value) for value in re.split(r"[\s,]+", old_tab.get("points").strip())]
    points = [float(value) for value in re.split(r"[\s,]+", tab.get("points").strip())]
    trim = summary.get("bevelTrimPx", 0)
    header_shift = summary.get("headerShiftPx", 0)
    require(len(points) == len(old_points) and all(close(current-old,
            summary["shiftPx"] - (trim if index in (2, 4) else 0) if index % 2 == 0 else header_shift, .00002)
            for index, (old, current) in enumerate(zip(old_points, points)))
            and close(float(word.get("x"))-float(old_word.get("x")), summary["shiftPx"], .00002),
            "Critical extension resized its tab or displaced the keyword independently")
    copy_nodes[nodes.index(tab)].set("points", old_tab.get("points"))
    copy_nodes[nodes.index(word)].set("x", old_word.get("x"))
    if bevel:
        copy_nodes[nodes.index(word)].set("y", old_word.get("y"))
    require(canonical_svg_signature(ET.tostring(before, encoding="unicode")) ==
            canonical_svg_signature(ET.tostring(normalized, encoding="unicode")),
            "Critical extension changed saved content outside its declared x transaction")
    current = critical_frame_measurements(after, after_geometry, require)
    require(set(old) == set(current) and same_json(before_geometry["markers"], after_geometry["markers"]),
            "Critical extension changed its complete ink or marker inventory")
    for index, record in old.items():
        # Generated URL IDs differ between independent public renders. Their
        # actual definitions and references are bound by the canonical SVG pair.
        paint = lambda value: re.sub(r"url\([^)]*\)", "url(bound-marker)", value)
        require(paint(record["paint"]) == paint(current[index]["paint"]), "Critical extension changed measured paint")
        expected_box = dict(record["inkBounds"])
        node = old_nodes[index]
        if node in (old_tab, old_word):
            expected_box["left"] += summary["shiftPx"]
            expected_box["right"] += summary["shiftPx"]
            if node is old_tab:
                expected_box["right"] -= trim
            expected_box["top"] += header_shift
            expected_box["bottom"] += header_shift
        elif node in old_lines and (close(float(node.get("x1")), old_bounds[0]) or close(float(node.get("x2")), old_bounds[0])):
            expected_box["left"] += summary["shiftPx"]
            if close(float(node.get("x1")), float(node.get("x2"))):
                expected_box["right"] += summary["shiftPx"]
        if bevel and node in old_lines and any(close(float(node.get(key)), old_bounds[1], .00001) for key in ("y1", "y2")):
            expected_box["top"] += header_shift
            if close(float(node.get("y1")), float(node.get("y2")), .00001):
                expected_box["bottom"] += header_shift
        require(all(close(current[index]["inkBounds"][key], value) for key, value in expected_box.items()),
                "Critical extension changed unrelated measured glyph, event or frame geometry")
    return summary


def _control_source(source, kind):
    changes = {"source-message": (": reserve", ": changed"), "source-condition": ("ReservationService", "DifferentService"),
               "source-alias": ("受付窓口", "別の窓口"), "source-kind": ("critical ", "alt ")}
    return source.replace(*changes[kind], 1) if kind in changes else source


def validate_critical_control_input(public_before, available_after, control_before, paper, target_paper, kind, require, *, compact=False):
    """Admit only the declared setup mutation of the measured public target."""
    expected = deepcopy(available_after if kind == "idempotent" else public_before)
    expected_paper = {**target_paper, **({"widthPt": 200} if kind == "paper-width" else
        {"heightPt": 200} if kind == "paper-height" else {"plannedScale": .75} if kind == "planned-scale" else {})}
    require(same_json(paper, expected_paper), "Critical-frame direct paper differs from its declared input")
    nodes = list(expected.iter())
    has = lambda node, name: name in node.get("class", "").split()
    number_text = lambda value: str(int(value)) if value.is_integer() else repr(value)
    frame = next(node for node in nodes if node.get("data-et") == "control-structure")
    if kind == "activation-owner":
        activation = next(node for node in nodes if node.tag == SVG + "rect" and node.get("class", "").startswith("activation"))
        activation.set("x", number_text(float(activation.get("x"))+20))
    elif kind == "frame-id":
        frame.set("data-id", "i999")
    elif kind == "nested-frame":
        child = deepcopy(frame)
        child.set("data-id", "i999")
        frame.append(child)
    elif kind == "unknown-marker":
        next(node for node in nodes if node.get("data-et") == "message").set("marker-end", "url(#unknown)")
    elif kind == "tab-shape":
        next(node for node in nodes if has(node, "labelBox")).set("points", "115 106 180 106 150 130")
    elif kind == "root-transform":
        expected.set("transform", "translate(1 0)")
    elif kind == "line-transform":
        next(node for node in nodes if has(node, "loopLine")).set("transform", "translate(1 0)")
    elif kind == "unknown-shape":
        ET.SubElement(expected, SVG + "foreignObject")
    elif kind == "insufficient-left-gap":
        line = next(node for node in nodes if has(node, "actor-line") and (node.get("data-id") or node.get("name")) == "P0")
        for key in ("x1", "x2"):
            line.set(key, number_text(float(line.get(key))+15))
    elif kind == "occupied-gap":
        tab = next(node for node in nodes if has(node, "labelBox"))
        top = tab_bounds(tab, require)[1]
        ET.SubElement(expected, SVG + "rect", dict(x="24" if compact else "60", y=number_text(top+10 if compact else top-2), width="20", height="5", fill="#000"))
    elif kind == "small-keyword":
        next(node for node in nodes if has(node, "labelText")).set("font-size", "16px" if compact else "12px")
    elif kind == "insufficient-bevel":
        require(compact, "The translation-only critical control has no bevel mutation")
        tab = next(node for node in nodes if has(node, "labelBox"))
        points = [float(value) for value in re.split(r"[\s,]+", tab.get("points", "").strip())]
        require(len(points) == 10, "Compact critical control has an unknown tab")
        # SVGPointList exposes each coordinate as a 32-bit float. The browser
        # control copies every point before changing the two bevel vertices;
        # reconstruct that exact conversion instead of relaxing SVG equality.
        points = [struct.unpack("!f", struct.pack("!f", value))[0] for value in points]
        points[2] = points[4] = points[6] + 1
        tab.set("points", " ".join(number_text(value) for value in points))
    elif kind == "namespace-write-failure":
        expected.set("{urn:zugumi-critical-control}state", "retain")
    require(canonical_svg_signature(ET.tostring(expected, encoding="unicode")) ==
            canonical_svg_signature(ET.tostring(control_before, encoding="unicode")),
            "Critical-frame direct original is not its declared public-input mutation")


def validate_critical_activation_controls(data, cases, public_roots, require, read):
    for compact in (False, True):
        _validate_critical_activation_controls(data, cases, public_roots, require, read, compact=compact)


def _validate_critical_activation_controls(data, cases, public_roots, require, read, *, compact):
    field = "directControlsCompact" if compact else "directControls"
    target = "critical-narrow-A5-auto" if compact else "critical-narrow-A4-auto"
    names = COMPACT_CONTROL_NAMES if compact else CONTROL_NAMES
    controls = data.get(field)
    require(isinstance(controls, dict) and set(controls) == names, "Critical-frame direct matrix is incomplete: " + field)
    source = cases[target]["source"]
    available_after = None
    for kind in ["available", *sorted(names - {"available"})]:
        row = controls[kind]
        expected_source = _control_source(source, kind)
        require(isinstance(row, dict) and row.get("kind") == kind and row.get("passed") is True
                and row.get("thrown") is None and row.get("source") == expected_source
                and row.get("sourceSHA256") == sha256(expected_source.encode()).hexdigest(),
                "Critical-frame direct source or completion differs")
        require(row.get("applied") is (kind == "available") and row.get("unchanged") is (kind != "available"),
                "Critical-frame direct control reached a different decision")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("trips", "writes", "lateBoxCalls")),
                "Critical-frame direct fault counters are incomplete")
        if kind.startswith(("early-", "late-")) or "failure" in kind:
            require(row["trips"] == 1, "Critical-frame injected fault was not reached exactly once")
        if kind == "available" or kind.startswith("late-") or kind == "namespace-write-failure":
            require(row["writes"] > 0, "Critical-frame control did not reach the live transaction")
        if kind == "late-final-audit":
            require(row["lastBoxCall"] == controls["available"]["lateBoxCalls"] == row["lateBoxCalls"]
                    and row["lastBoxCall"] > 0, "Critical-frame fault did not reach the final measured member")
        if kind == "idempotent":
            require(row.get("firstApplied") is True and row["writes"] == 0, "Critical-frame idempotence setup differs")
        roots = {phase: read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256")) for phase in ("before", "after")}
        if kind == "available":
            available_after = roots["after"]
        validate_critical_control_input(public_roots[target]["before"], available_after,
            roots["before"], row.get("paper"), cases[target]["before"]["paperBounds"], kind, require, compact=compact)
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Critical-frame saved rollback differs from its reported outcome")
        if kind == "available":
            validator = validate_critical_frame_bevel_pair if compact else validate_critical_frame_pair
            summary = validator(roots["before"], roots["after"], row.get("inputGeometry"), row.get("criticalFrameGeometry"), require)
            keyword = validate_keyword_geometry(roots["after"], row.get("keywordGeometry"), require)
            contacts = row.get("tabs", {}).get("ink", {}).get("contacts")
            require(keyword["minimumInsetPx"] >= 3.18 and isinstance(contacts, list),
                    "Critical-frame direct result lost keyword or contact measurements")
            if compact:
                require(contacts == [] and summary["retainedMarkerContacts"] == 0,
                        "Compact critical direct result retained marker or activation contact")
                original_keyword = validate_keyword_geometry(roots["before"], row.get("inputKeywordGeometry"), require)
                require(close(original_keyword["minimumInsetPx"], keyword["minimumInsetPx"], .001)
                        and close(original_keyword["minimumFontPt"], keyword["minimumFontPt"], .001),
                        "Compact critical control changed the original keyword inset or type")
            else:
                require(contacts == [], "Critical-frame direct result lost activation clearance")
        if kind == "namespace-write-failure":
            require(roots["before"].get("{urn:zugumi-critical-control}state") == "retain"
                    and roots["after"].get("{urn:zugumi-critical-control}state") == "retain",
                    "Critical-frame rollback lost a namespaced original root attribute")


def _saved_source_text(root, source, require):
    """Bind the target's complete aliases, conditions and six event labels."""
    compact = lambda text: re.sub(r"[\s\u200b]+", "", text)
    aliases = dict(re.findall(r"^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$", source, re.M))
    participants = [node for node in root.iter() if node.get("data-et") == "participant"]
    require(len(participants) == len(aliases) == 6 and {node.get("data-id") for node in participants} == set(aliases),
            "Critical-frame saved participant inventory differs from source")
    for participant in participants:
        text = "".join("".join(node.itertext()) for node in participant.iter() if "actor" in node.get("class", "").split())
        require(compact(text) == compact(aliases[participant.get("data-id")]), "Critical-frame saved alias differs from source")
    conditions = re.findall(r"^[ \t]*(?:critical|option)[ \t]+([^\r\n]+)$", source, re.M)
    text = "".join("".join(node.itertext()) for node in root.iter() if set(node.get("class", "").split()) & {"loopText", "sectionTitle"})
    require(len(conditions) == 2 and compact(text) == compact("".join("[" + value + "]" for value in conditions)),
            "Critical-frame saved conditions differ from source")
    messages = re.findall(r"^[ \t]*([A-Za-z_][\w-]*?)(-->>|->>)([A-Za-z_][\w-]*):[ \t]*([^\r\n]+)$", source, re.M)
    saved = [node for node in root.iter() if node.get("data-et") == "message"]
    labels = [node for node in root.iter() if "messageText" in node.get("class", "").split()]
    require(len(messages) == len(saved) == len(labels) == 6, "Critical-frame saved event inventory differs from source")
    for (left, arrow, right, text), event, label in zip(messages, saved, labels):
        require(event.get("data-from") == left and event.get("data-to") == right
                and event.get("class") == ("messageLine1" if arrow.startswith("--") else "messageLine0")
                and compact("".join(label.itertext())) == compact(text), "Critical-frame saved event differs from source")


def validate_critical_activation_data(data, identities, require, read, *, expected_version="0.1.0-rc.40"):
    require(data.get("kind") == "sequence-critical-activation-clearance" and data.get("passed") is True
            and data.get("version") == data.get("runtimeVersion") == expected_version
            and data.get("baselineRuntimeVersion") == "0.1.0-rc.40"
            and data.get("strictEnvironment") is True and data.get("developmentOnly") is False
            and all(data.get(field) == [] for field in ("failures", "pageErrors", "externalRequests")),
            "Critical-frame execution is incomplete, development-only or failed")
    require(data.get("baselineRole") == "unaccepted-checkpoint" and data.get("baselineSourceCommit") == BASELINE_SOURCE
            and data.get("baselineVersion") == "0.1.0-rc.40" and data.get("baselineCoreSHA256") == BASELINE_CORE
            and data.get("baselineCoreSHA256") == identities.get("baseline-rc40-checkpoint/zugumi.js")
            and data.get("baselineModuleSHA256") == identities.get("baseline-rc40-checkpoint/index.js")
            and "baseline-rc40-checkpoint/index.js" in identities, "Critical-frame source checkpoint differs")
    require(data.get("coreSHA256") == identities.get("dist/zugumi.js") and "dist/zugumi.js" in identities
            and data.get("moduleSHA256") == identities.get("dist/index.js") and "dist/index.js" in identities,
            "Critical-frame candidate bundle differs")
    for field, prefix in (("distributionSHA256", "dist/"), ("baselineDistributionSHA256", "baseline-rc40-checkpoint/")):
        hashes = data.get(field)
        require(isinstance(hashes, dict) and set(hashes) == {"zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"}
                and all(prefix + name in identities and identities[prefix + name] == value for name, value in hashes.items()),
                "Critical-frame distribution inventory differs: " + field)
    expected = critical_activation_conditions()
    required = MEASUREMENT_INPUTS | {path for path, _ in expected.values()} | {
        path for path in identities if path.startswith("src/") and path.endswith(".ts")}
    inputs = data.get("inputSHA256")
    require(isinstance(inputs, dict) and set(inputs) == required
            and all(path in identities and value == identities[path] for path, value in inputs.items()),
            "Critical-frame producer, source or measurement inputs differ")
    require(identities.get(TARGET_ALIAS) == identities.get(TARGET) and TARGET in identities,
            "Critical-frame byte-identical source alias changed and needs a separate scope decision")
    require(data.get("producerSHA256") == identities.get(PRODUCER)
            and data.get("probeSHA256") == identities.get("tests/browser_sequence_critical_activation.ts"),
            "Critical-frame compiled producer or probe source differs")
    compiled, files = data.get("compiledProbeSHA256"), data.get("compiledProbeFiles")
    require(isinstance(compiled, dict) and isinstance(files, dict) and set(compiled) == set(files) == {"audit.js", "critical.js"},
            "Critical-frame compiled probe inventory is incomplete")
    for name in compiled:
        read(files[name], compiled[name], svg=False)
    require(data.get("browser") in ("chromium", "webkit")
            and data.get("environment", {}).get("engine") == data["browser"], "Critical-frame engine identity differs")
    cases, roots = bind_pairs(data, expected, identities, require, read)
    for name, pair in cases.items():
        before, after = pair["before"], pair["after"]
        sequence_invariants(before, after, require)
        compare_sequence_semantics(ET.tostring(roots[name]["before"], encoding="unicode"),
                                   ET.tostring(roots[name]["after"], encoding="unicode"), name)
        compare_contacts(before, after, "tabEventContacts", require)
        for phase in ("before", "after"):
            row = pair[phase]
            require(isinstance(row.get("savedAudit"), dict) and row["savedAudit"].get("complete") is True
                    and same_json(row["savedAudit"], row.get("native", {}).get("readability")),
                    "Critical-frame reopened readability differs")
            require(isinstance(row.get("reopenedTabEventContacts"), list)
                    and same_json(row["tabEventContacts"], row["reopenedTabEventContacts"]),
                    "Critical-frame live and saved tab contacts differ")
            require(isinstance(row.get("criticalFrameGeometry"), dict)
                    and same_critical_frame_measurement(row["criticalFrameGeometry"], row.get("reopenedCriticalFrameGeometry")),
                    "Critical-frame live and reopened native geometry differ")
            calls = row.get("providerCalls")
            require(isinstance(calls, dict) and calls.get("parse") == 1 and type(calls.get("render")) is int
                    and calls["render"] == row.get("native", {}).get("considered") and 1 <= calls["render"] <= 5,
                    "Critical-frame provider budget is unproved")
            require(finite(row.get("fragmentTabInsetPt")) and isinstance(row.get("savedBoxAudit"), dict)
                    and close(row["fragmentTabInsetPt"], row["savedBoxAudit"].get("fragmentTabInsetPt"), .01),
                    "Critical-frame reopened keyword inset differs")
            if name in ("critical-narrow-A4-auto", "critical-narrow-A5-auto"):
                read(row.get("pngFile"), row.get("pngSHA256"), svg=False)
        target = name in ("critical-narrow-A4-auto", "critical-narrow-A5-auto")
        require(pair.get("improved") is target and pair.get("changed") is target, "Critical-frame changed its declared target set")
        if not target:
            require(before["canonicalSHA256"] == after["canonicalSHA256"], "Protected critical-frame presentation changed")
            continue
        compact = name == "critical-narrow-A5-auto"
        minimum_font_pt = 9 if compact else 12
        for phase in ("before", "after"):
            _saved_source_text(roots[name][phase], pair["source"], require)
            measured = validate_keyword_geometry(roots[name][phase], pair[phase].get("keywordGeometry"), require)
            require(measured["minimumFontPt"] >= minimum_font_pt - .01 and measured["minimumInsetPx"] >= 3.18
                    and close(measured["minimumInsetPt"], pair[phase]["fragmentTabInsetPt"], .02),
                    "Critical-frame type or keyword gutter changed")
        validator = validate_critical_frame_bevel_pair if compact else validate_critical_frame_pair
        summary = validator(roots[name]["before"], roots[name]["after"],
            before.get("criticalFrameGeometry"), after.get("criticalFrameGeometry"), require)
        require(same_json(summary, pair.get("frameExtension")), "Critical-frame extension summary is stale")
        require(before["tabEventContacts"] == [["i8", 5, "activation", 0], ["i8", 6, "activation", 0]]
                and after["tabEventContacts"] == [] and before["allCaptionContacts"] == after["allCaptionContacts"] == [],
                "Critical-frame activation clearance was not reproduced independently of caption clearance")
        require(before["fits"] is after["fits"] is True and before["native"].get("profile") == after["native"].get("profile") == "compact"
                and same_json(before["providerCalls"], after["providerCalls"]), "Critical-frame changed the selected public candidate or render budget")
        body = dict(widthPt=(118 if compact else 180) * 72 / 25.4,
                    heightPt=(180 if compact else 267) * 72 / 25.4, plannedScale=1)
        for row in (before, after):
            require(same_json(row.get("paperBounds"), body) and row["widthPt"] <= body["widthPt"] + .01
                    and row["heightPt"] <= body["heightPt"] + .01 and row["minPaintPt"] >= minimum_font_pt - .01,
                    "Critical-frame output exceeds its declared paper body or lost physical type")
            if compact:
                selected = [trial.get("strategy") for trial in row["native"].get("trials", []) if trial.get("selected") is True]
                require(selected == ["sequence-tab-padding"], "Compact critical repair replaced its selected public candidate")
        for field in ("widthPt", "heightPt", "minPaintPt", "fragmentTabInsetPt"):
            require(close(before.get(field), after.get(field), .001), "Critical-frame changed physical placement: " + field)
        for field in ("eventGeometry", "frameMembers", "actorRows", "fragmentRows", "blankRows"):
            require(same_json(before.get(field), after.get(field)), "Critical-frame changed protected event or text geometry: " + field)
    require(data.get("improved") == ["critical-narrow-A4-auto", "critical-narrow-A5-auto"], "Critical-frame improvement inventory differs")
    validate_critical_activation_controls(data, cases, roots, require, read)
    return True


def validate_critical_activation_stage(stage, output, identities, *, expected_version="0.1.0-rc.40"):
    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)
    require(stage.baseline == "rc40-checkpoint", "Critical-frame stage uses a different baseline role")
    path = output / stage.artifact
    data = json.loads(path.read_text())
    require(data.get("browser") == stage.name.rsplit("-", 1)[1], "Critical-frame receipt belongs to a different browser")
    return validate_critical_activation_data(data, identities, require, file_reader(path.parent, require),
                                            expected_version=expected_version)
