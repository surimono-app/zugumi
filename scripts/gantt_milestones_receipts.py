"""Verify the native calendar, shape centers and one stock active outline."""

from copy import deepcopy
import math
import re
from xml.etree import ElementTree as ET

import paper_export_receipts as paper
from paper_export_receipts import SVG, case, check, same

FAMILY = "gantt-milestones"
WHITE = "rgb(255, 255, 255)"
STROKE = "#404b51"
DASH = "4 2.5"
STATUS = """gantt
    title Field station schedule
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    section Intake
    Baseline sampling :baseline, 2040-04-06, 7d
    section Signoff
    Mark m0 :milestone, m0, 2040-04-07, 0d
    Mark m1 :crit, milestone, m1, 2040-04-08, 0d
    Mark m2 :done, milestone, m2, 2040-04-09, 0d
    Mark m3 :active, milestone, m3, 2040-04-10, 0d
    Mark m4 :done, crit, milestone, m4, 2040-04-11, 0d
    Mark m5 :active, crit, milestone, m5, 2040-04-12, 0d
"""
STATES = ("task", "crit", "done", "active", "doneCrit", "activeCrit")


def cases():
    mixed = paper.manuscript("regressions/gantt-mixed-milestones.mmd",
                             "5487aaaf71b4848923da470d50413ecf06b855138324e9cfed415feb3f4c8f4b")
    return {
        **{f"{name}-{sheet}": case(text, sheet)
           for name, text in (("mixed", mixed), ("statuses", STATUS)) for sheet in ("A4", "A5")},
        "fixed-A5": case(STATUS, "A5", False, paperFit="fixed"),
        "explicit-A5": case(STATUS, "A5", False, appearance={}),
    }


def appearance(before, after, active):
    expected = deepcopy(before)
    if active:
        rules = expected["appearance"]["rules"]
        white, = (rule for rule in rules if rule["role"] == "shape" and rule["color"] == WHITE)
        check(white["dash"] == "none" and abs(white["widthPt"] - 1.2) < 1e-6, "Unexpected original paint")
        white.update(color=STROKE, dash=DASH)
    check(same(expected, after), "Unrelated API paint or layout change")


def portable(marker, center):
    x, y, w, h = (float(marker.attrib[name]) for name in ("x", "y", "width", "height"))
    check(w == h > 0 and center == [x+w/2, y+h/2] and marker.get("rx") == marker.get("ry") == "3",
          "Wrong marker center or shape")
    matched = re.fullmatch(r"matrix\(([^()]+)\)", marker.get("transform", ""))
    check(matched and "style" not in marker.attrib and "transform-origin" not in marker.attrib,
          "Center must be encoded in the SVG transform")
    a, b, c, d, e, f = matrix = list(map(float, matched[1].split()))
    k = .8 / math.sqrt(2)
    cx, cy = center
    check(math.dist(matrix[:4], (k, k, -k, k)) < 2e-6
          and math.dist((a*cx+c*cy+e, b*cx+d*cy+f), center) < 1e-5,
          "Marker no longer rotates around the date and row")
    return matrix


def translation(node):
    values = re.fullmatch(r"translate\(([^,]+),\s*([^)]+)\)", node.attrib["transform"])
    check(values, "Unexpected axis transform")
    return [float(number) for number in values.groups()]


def calendar(root, tick, label):
    grid, = (el for el in root if el.get("class") == "grid")
    mark, = (el for el in grid if el.get("class") == "tick" and
             any("".join(t.itertext()).strip() == tick for t in el.findall(SVG+"text")))
    rule, = mark.findall(SVG+"line")
    caption, = (el for el in root.iter(SVG+"text") if "milestoneText" in el.get("class", "").split()
                and "".join(el.itertext()).strip() == label)
    # Mermaid centers ticks on half pixels and offsets captions below the row center.
    return [translation(grid)[0] + translation(mark)[0] + float(rule.get("x1", "0")) - .5,
            float(caption.attrib["y"]) - 4]


def active_ink(image, center, box):
    # The fixed specimens use unscaled viewBox coordinates. Reject out-of-frame
    # crops because Pillow pads the missing pixels with black.
    check(box == [0, 0, *image.size], "Unmapped screenshot pixels")
    cx, cy = map(round, center)
    check(15 <= cx <= image.width - 15 and 12 <= cy <= image.height - 12, "Marker outside screenshot")
    for left, right in ((-15, -3), (3, 15)):
        crop = image.crop((cx + left, cy - 12, cx + right, cy + 12))
        check(sum(max(rgb) < 225 for rgb in crop.getdata()) >= 4, "Missing side of active marker")


def compare(spec, before, after, old, new):
    statuses = spec["source"] == STATUS
    sequence = ([(f"04/{7+i:02}", f"Mark m{i}", state) for i, state in enumerate(STATES)] if statuses else
                [("04/09", "Sensors ready", "task"), ("04/11", "Survey release", "crit")])
    appearance(before["result"], after["result"], statuses)
    _, previous, _ = old
    _, current, image = new

    def markers(root):
        return [n for n in root.iter(SVG+"rect") if "milestone" in n.get("class", "").split()]

    for row, root in ((before, previous), (after, current)):
        check([m["id"] for m in row["reopened"]["markers"]] == [n.get("id") for n in markers(root)],
              "Reopened marker identity differs")
    check(before["reopened"]["text"] == after["reopened"]["text"], "Reopened labels changed")
    for (tick, label, state), left, right, seen, was in zip(
            sequence, markers(previous), markers(current), after["reopened"]["markers"],
            before["reopened"]["markers"], strict=True):
        cls = right.attrib["class"].split()
        check(len(cls) == 3 and cls[:2] == ["task", "milestone"] and re.fullmatch(state+r"\d+", cls[-1]),
              "Marker class or authored status changed")
        center = calendar(current, tick, label)
        matrix = portable(right, center)
        check(math.dist(seen["matrix"], matrix) < .002 and math.dist(seen["center"], center) < .002
              and math.dist(was["center"], center) < .002, "Browser disagrees with the calendar")
        check(left.attrib.pop("style") == "transform: matrix(0.565685, 0.565685, -0.565685, 0.565685, 0, 0);",
              "Expected the RC42 CSS-only rotation")
        pivot = left.attrib.pop("transform-origin").split()
        check([float(v.removesuffix("px")) for v in pivot] == center, "Wrong historical rotation center")
        right.attrib.pop("transform")
        if state == "active":
            check(left.get("stroke") == left.get("fill") == WHITE and was["stroke"] == WHITE
                  and right.attrib.pop("stroke-dasharray") == DASH and right.get("stroke") == STROKE
                  and seen["stroke"] == "rgb(64, 75, 81)" and seen["fill"] == WHITE, "Missing stock outline")
            right.set("stroke", WHITE)
            active_ink(image, center, after["result"]["viewBox"])
        else:
            check((seen["fill"], seen["stroke"]) == (was["fill"], was["stroke"]), "Status paint changed")
    check(ET.tostring(previous) == ET.tostring(current), "Unrelated serialized Gantt change")


def build_stage(distributions, output, engine):
    return paper.family_stage(FAMILY, distributions, output, engine)


def read_stage(stage, output, identities, baseline, version, lock):
    return paper.read_family(FAMILY, cases, compare, stage, output, identities, baseline, version, lock)
