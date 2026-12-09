"""Independently bind joint tab/condition repairs to their saved SVG pair.

The permitted mutation is a whole first-condition y translation within its own
source frame, including the condition's existing paper patches. Tab geometry
has its separate measured-glyph contract. Every other saved member remains exact.
"""

from copy import deepcopy
from hashlib import sha256
import math
import re

from sequence_keyword_geometry import signature, validate_keyword_geometry, inherited, scalar as geometry_scalar
from sequence_tab_contract import NUMBER, frame_bounds, identity, tab_bounds
from verify_rc24 import canonical_svg_signature
import xml.etree.ElementTree as ET

SVG = "{http://www.w3.org/2000/svg}"
JOINT_HEADER_OWNERS = {"nested-triple-control": "i7", "critical-narrow-control": "i8", "nested-caption-control": "i6"}
JOINT_HEADER_CONTROLS = {
    "available", "idempotent", "source-message", "source-condition", "source-alias",
    "frame-identity", "header-transform", "header-child", "unknown-tab-shape", "occupied-header-band",
    "measurement-failure", "late-measurement-failure", "late-write-failure", "late-noop-write",
    "late-condition-text", "late-condition-paint", "late-condition-owner", "late-unrelated-caption",
    "late-paper-patch", "late-paper-patch-removal", "late-frame-line", "late-message-time",
    "late-marker-paint", "late-tab-shape", "late-root-namespace",
}

INITIAL_CONTACT_CONTROLS = {"initial-other-keyword", "initial-other-caption", "initial-message-contact", "initial-frame-contact", "initial-side-clearance", "initial-header-space", "initial-foreign-paint", "initial-wrong-owner"}

def classes(element):
    return set(element.get("class", "").split())


def scalar(value, require):
    require(isinstance(value, str) and re.fullmatch(NUMBER, value, re.I) is not None,
            "Header translation has no scalar saved y coordinate")
    number = float(value)
    require(math.isfinite(number), "Header translation has a nonfinite saved y coordinate")
    return number


def header_measurements(root, measured, require):
    require(isinstance(measured, dict) and measured.get("rootAttributes") == dict(root.attrib),
            "Header geometry differs from its saved root")
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    expected = [(index, element) for index, element in enumerate(nodes)
                if (element.tag == SVG + "text" and classes(element) & {"loopText", "sectionTitle"})
                or "data-zg-sequence-caption-background" in element.attrib]
    records = measured.get("members")
    require(isinstance(records, list) and len(records) == len(expected) and len(records) <= 256,
            "Header measurement inventory is incomplete")
    result = {}
    for (index, element), record in zip(expected, records):
        lineage, parent, owner = [], parents.get(element), None
        while parent is not root:
            require(parent is not None, "Header measurement escaped its saved SVG")
            lineage.append([parent.tag.removeprefix(SVG), dict(parent.attrib)])
            if owner is None and parent.get("data-et") == "control-structure":
                owner = parent.get("data-id")
            parent = parents.get(parent)
        require(owner is not None and isinstance(record, dict) and record.get("index") == index
                and record.get("owner") == owner and record.get("signature") == signature(element)
                and record.get("ancestors") == lineage,
                "Header measurement has stale geometry, paint or frame ownership")
        box, ink = record.get("glyphBounds"), record.get("inkBounds")
        require(isinstance(box, list) and len(box) == 4 and all(type(value) in (int, float)
                and math.isfinite(value) for value in box) and box[2] > 0 and box[3] > 0,
                "Header glyph measurement is incomplete")
        require(isinstance(ink, dict) and set(ink) == {"left", "right", "top", "bottom"}
                and all(type(value) in (int, float) and math.isfinite(value) for value in ink.values())
                and ink["right"] > ink["left"] and ink["bottom"] > ink["top"]
                and isinstance(record.get("paint"), str) and record["paint"],
                "Header ink or paint measurement is incomplete")
        result[index] = record
    return result


def validate_initial_owned_keyword_contact(root, measured, keyword_measured, expected_owner, require):
    """Bind the reproduced first-condition/own-keyword contact to saved ink."""
    headers = header_measurements(root, measured, require)
    validate_keyword_geometry(root, keyword_measured, require)
    nodes = list(root.iter())[1:]
    completed, eligible, contacts = set(), set(), []
    for index, row in headers.items():
        element, owner = nodes[index], row["owner"]
        if element.tag == SVG + "text" and "loopText" in classes(element) and owner not in completed:
            eligible.add(index)
            if index - 1 in headers and "data-zg-sequence-caption-background" in nodes[index - 1].attrib:
                eligible.add(index - 1)
            if "".join(element.itertext()).strip().endswith("]"):
                completed.add(owner)
    for index, header in headers.items():
        a = header["inkBounds"]
        for word in keyword_measured["frames"]:
            x, y, width, height = word["glyphBounds"]
            stroke = word["textHalfStrokePx"]
            if (a["left"] < x + width + stroke - .01 and a["right"] > x - stroke + .01
                    and a["top"] < y + height + stroke - .01 and a["bottom"] > y - stroke + .01):
                require(index in eligible and header["owner"] == word["id"] == expected_owner,
                        "Initial caption contact belongs to a different source condition or keyword")
                contacts.append(index)
    require(contacts, "Initial owned keyword contact was not reproduced in the saved glyphs")
    return contacts


def retained_header_interval(root, frame_id, members, measurements, require):
    """Keep translated glyphs before the first event, divider or nested frame.

    This check derives the interval from saved borders and event coordinates.
    Glyph ink remains a browser measurement bound to those exact saved members;
    it cannot authorize a downward translation through an unchanged event.
    """
    nodes = list(root.iter())[1:]
    parents = {child: parent for parent in root.iter() for child in parent}
    frames = [element for element in nodes if element.get("data-et") == "control-structure"]

    def time_shift(element):
        transform = element.get("transform")
        if transform is None:
            identity(element, root, parents, require)
            return 0
        match = re.fullmatch(r"translate\(\s*(" + NUMBER + r")[,\s]+(" + NUMBER + r")\s*\)", transform, re.I)
        require(root.get("data-zg-sequence-height") == "empty-bands" and not element.get("style")
                and match is not None, "Joint header has an unknown saved time transform")
        x, y = scalar(match[1], require), scalar(match[2], require)
        require(x == 0 and y <= 0, "Joint header has an unsupported saved time transform")
        identity(parents.get(element), root, parents, require)
        return y

    def owned(element, frame):
        while element is not None and element is not root:
            if element.get("data-et") == "control-structure":
                return element is frame
            element = parents.get(element)
        return False

    selected = [frame for frame in frames if frame.get("data-id") == frame_id]
    require(len(selected) == 1, "Joint header has an ambiguous saved source owner")
    frame = selected[0]
    borders = [element for element in nodes if "loopLine" in classes(element) and owned(element, frame)]
    left, top, right, bottom = frame_bounds(borders, root, parents, require)
    limits = [bottom]
    for border in borders:
        y1, y2 = scalar(border.get("y1"), require), scalar(border.get("y2"), require)
        shift = time_shift(border)
        y1, y2 = y1 + shift, y2 + shift
        if abs(y1 - y2) < .04 and y1 > top + 10:
            limits.append(y1)
    for other in frames:
        if other is frame:
            continue
        lines = [element for element in nodes if "loopLine" in classes(element) and owned(element, other)]
        bounds = frame_bounds(lines, root, parents, require)
        if bounds[1] > top and bounds[3] < bottom and bounds[0] >= left and bounds[2] <= right:
            limits.append(bounds[1])
    for event in (element for element in nodes if element.get("data-et") == "message"):
        shift = time_shift(event)
        if event.tag == SVG + "line":
            times = [scalar(event.get(name), require) for name in ("y1", "y2")]
        else:
            path = event.get("d", "")
            grammar = re.sub(NUMBER + r"|[\s,]", "", path, flags=re.I)
            values = [float(value) for value in re.findall(NUMBER, path, re.I)]
            require(event.tag == SVG + "path" and grammar == "MC" and len(values) == 8
                    and all(math.isfinite(value) for value in values), "Joint header has unmeasured saved event geometry")
            times = values[1::2]
        if top < min(times) + shift < bottom:
            limits.append(min(times) + shift)
    boxes = [measurements[index]["inkBounds"] for index in members]
    caption = dict(left=min(box["left"] for box in boxes), right=max(box["right"] for box in boxes),
                   top=min(box["top"] for box in boxes), bottom=max(box["bottom"] for box in boxes))
    tabs = [element for element in nodes if "labelBox" in classes(element) and owned(element, frame)]
    require(len(tabs) == 1, "Joint header has no single saved keyword tab")
    tab = tab_bounds(tabs[0], require)
    def half_stroke(element):
        return (0 if inherited(element, "stroke", parents, "none") == "none" else
                geometry_scalar(inherited(element, "stroke-width", parents, "1px"), require, "header border stroke") / 2)
    border_stroke = max(half_stroke(border) for border in borders)
    require(caption["left"] >= left + border_stroke + 2 - .01
            and caption["right"] <= right - border_stroke - 2 + .01
            and caption["top"] >= tab[3] + half_stroke(tabs[0]) + 2 - .01
            and caption["bottom"] <= min(limits) - 2,
            "Joint header moved outside its retained header interval")


def validate_joint_header_pair(before, after, before_measured, after_measured, require):
    """Return the source frame IDs whose complete first condition moved down."""
    old, new = deepcopy(before), deepcopy(after)
    old_nodes, new_nodes = list(old.iter())[1:], list(new.iter())[1:]
    require(len(old_nodes) == len(new_nodes), "Joint header repair changed SVG membership")
    old_measurements = header_measurements(before, before_measured, require)
    new_measurements = header_measurements(after, after_measured, require)
    require(set(old_measurements) == set(new_measurements), "Joint header measurement membership changed")
    old_parents = {child: parent for parent in old.iter() for child in parent}
    new_parents = {child: parent for parent in new.iter() for child in parent}

    def owner(element, parents):
        while element is not None:
            if element.get("data-et") == "control-structure":
                return element.get("data-id")
            element = parents.get(element)
        return None

    groups, completed = {}, set()
    for index, element in enumerate(old_nodes):
        if element.tag == SVG + "text" and "loopText" in classes(element):
            frame = owner(element, old_parents)
            if frame in completed:
                continue
            require(frame and not len(element) and element.get("transform") is None,
                    "Joint header has an unsupported source row")
            text = re.sub(r"[\s\u200b]", "", "".join(element.itertext()))
            require((text.startswith("[")) is (frame not in groups), "Joint header has an ambiguous first condition")
            groups.setdefault(frame, []).append(index)
            if text.endswith("]"):
                completed.add(frame)
            parent = old_parents[element]
            siblings = list(parent)
            previous_index = siblings.index(element) - 1
            patch = siblings[previous_index] if previous_index >= 0 else None
            if patch is not None and "data-zg-sequence-caption-background" in patch.attrib:
                require(patch.tag == SVG + "rect" and patch.get("data-zg-sequence-caption-background") == "paper",
                        "Joint header has an unsupported paper patch")
                groups[frame].append(old_nodes.index(patch))
    require(set(groups) == completed, "Joint header has an incomplete first condition")
    changed = {}
    permitted = {}
    for frame, indices in groups.items():
        deltas = [scalar(new_nodes[index].get("y"), require) - scalar(old_nodes[index].get("y"), require)
                  for index in indices]
        require(all(owner(new_nodes[index], new_parents) == frame for index in indices),
                "Joint header moved a caption to another source owner")
        if any(abs(delta) > .00001 for delta in deltas):
            require(min(deltas) > 0 and max(deltas) - min(deltas) < .00001,
                    "Joint header split its row/patch translation or moved upward")
            changed[frame] = deltas[0]
            permitted.update({index: deltas[0] for index in indices})
    require(changed, "Joint header did not translate a complete source condition")
    for index, old_record in old_measurements.items():
        new_record = new_measurements[index]
        delta = permitted.get(index, 0)
        require(old_record["paint"] == new_record["paint"], "Joint header changed measured glyph/patch paint")
        old_box, new_box = old_record["glyphBounds"], new_record["glyphBounds"]
        require(all(abs(new_box[axis] - old_box[axis] - (delta if axis == 1 else 0)) < .04
                    for axis in range(4)), "Joint header glyph bounds do not match its y translation")
        require(all(abs(new_record["inkBounds"][axis] - old_record["inkBounds"][axis]
                        - (delta if axis in ("top", "bottom") else 0)) < .04
                    for axis in ("left", "right", "top", "bottom")),
                "Joint header ink bounds do not match its y translation")
    for frame in changed:
        retained_header_interval(after, frame, groups[frame], new_measurements, require)
    for index in permitted:
        new_nodes[index].set("y", old_nodes[index].get("y"))
    for root in (old, new):
        for element in root.iter():
            if element.tag == SVG + "polygon" and "labelBox" in classes(element):
                element.attrib.pop("points", None)
            if element.tag == SVG + "text" and "labelText" in classes(element):
                for member in element.iter():
                    member.attrib.pop("x", None)
                    member.attrib.pop("y", None)
    require(canonical_svg_signature(ET.tostring(old, encoding="unicode")) ==
            canonical_svg_signature(ET.tostring(new, encoding="unicode")),
            "Joint header changed saved content outside its owned y translation and tab geometry")
    return changed


def validate_joint_header_controls(data, cases, require, read):
    """Require all owner, fault-reachability and exact-rollback controls."""
    controls = data.get("jointDirectControls")
    expected = {target + ":" + kind: (target, kind)
                for target in JOINT_HEADER_OWNERS for kind in (JOINT_HEADER_CONTROLS | (INITIAL_CONTACT_CONTROLS if target == "nested-caption-control" else set()))}
    require(isinstance(controls, dict) and set(controls) == set(expected),
            "Joint header transaction control matrix is incomplete")
    for name, (target, kind) in expected.items():
        target_case = target + "-sumikei-A4-auto"
        source = cases[target_case]["source"]
        if kind == "source-message":
            source = re.sub(r": (verify|reserve)", ": differentMessage", source, count=1)
        elif kind == "source-condition":
            source = re.sub(r"(critical|opt) [^\r\n]+", lambda match: match[1] + " changed condition", source, count=1) if target != "nested-triple-control" else re.sub(r"critical [^\r\n]+", "critical changed condition", source, count=1)
        elif kind == "source-alias":
            source = source.replace("受付窓口", "別の窓口", 1)
        row = controls[name]
        require(isinstance(row, dict) and row.get("targetCase") == target_case and row.get("kind") == kind
                and row.get("passed") is True and not row.get("thrown"), "Joint header control did not complete")
        require(row.get("source") == source and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                "Joint header control differs from its source")
        require(row.get("applied") is (kind == "available") and row.get("unchanged") is (kind != "available"),
                "Joint header control did not reach its expected decision")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("trips", "tabWrites", "headerWrites")),
                "Joint header fault counters are incomplete")
        if kind == "idempotent":
            require(row.get("firstApplied") is True, "Joint header idempotence setup did not apply")
        if "failure" in kind or kind.startswith("late-"):
            require(row["trips"] > 0, "Joint header injected fault was not reached")
        if kind.startswith("late-") or kind == "available":
            require(row["tabWrites"] > 0 and row["headerWrites"] > 0,
                    "Joint header control never reached its live row mutation")
        if kind in INITIAL_CONTACT_CONTROLS:
            require(row.get("inputOwnedKeywordContact") is (kind in {"initial-side-clearance", "initial-header-space"})
                    or (kind == "initial-wrong-owner" and row.get("inputOwnedKeywordContact") is None),
                    "Initial-contact control did not reach its ownership or space boundary")
            require(row["headerWrites"] == 0, "An unsafe initial contact changed a live condition")
        roots = {phase: read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
                 for phase in ("before", "after")}
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Joint header rollback differs from the saved bytes")
        if kind == "available":
            require(row.get("inputOwnedKeywordContact") is (target == "nested-caption-control"),
                    "Joint header control has a different initial contact classification")
            if target == "nested-caption-control":
                validate_initial_owned_keyword_contact(roots["before"], row.get("inputHeaders"),
                    row.get("inputKeywordGeometry"), JOINT_HEADER_OWNERS[target], require)
            moved = validate_joint_header_pair(roots["before"], roots["after"], row.get("inputHeaders"),
                                              row.get("headerGeometry"), require)
            require(set(moved) == {JOINT_HEADER_OWNERS[target]}, "Joint header control moved an unrelated condition")
            tabs, original = row.get("tabs"), row.get("inputTabs")
            require(isinstance(tabs, dict) and isinstance(original, dict) and tabs.get("signature") == original.get("signature")
                    and tabs.get("ink", {}).get("signature") == original.get("ink", {}).get("signature")
                    and isinstance(tabs.get("ink", {}).get("contacts"), list)
                    and isinstance(original.get("ink", {}).get("contacts"), list)
                    and set(tabs["ink"]["contacts"]) <= set(original["ink"]["contacts"]),
                    "Joint header control changed an event or introduced tab/event ink")
            require(isinstance(row.get("frameContacts"), list) and isinstance(row.get("inputFrameContacts"), list)
                    and set(row["frameContacts"]) <= set(row["inputFrameContacts"]),
                    "Joint header control introduced tab/frame ink")
            measured = validate_keyword_geometry(roots["after"], row.get("keywordGeometry"), require)
            require(type(tabs.get("minimumInsetPx")) in (int, float) and math.isfinite(tabs["minimumInsetPx"])
                    and tabs["minimumInsetPx"] >= 3.18 and row.get("captionsClear") is True
                    and abs(measured["minimumInsetPx"] - tabs["minimumInsetPx"]) < .02,
                    "Joint header control did not establish saved glyph clearance")
