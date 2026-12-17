"""Read back the RC41 stock timeline portability proof without rewriting exports.

Leg A reconstructs one counterfactual for the unchanged RC30 comparison.
Leg B measures the exact shipped SVG and its reconstruction in the pinned
browser. The SVG, glyph trace and PNG witnesses remain separately bound.
"""

from hashlib import sha256
import json
import math
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops


PORTABLE_FLAG = "--prove-portable-offset"
PROTOCOL = "rc41-timeline-parent-dy-proof-v1"
SVG = "{http://www.w3.org/2000/svg}"
FAMILIES = ("multiple-events", "english-title", "no-title", "fixed-vertical", "explicit-padding")
CASES = {f"{family}-{paper}" for family in FAMILIES for paper in ("A4", "A5")}
TARGETS = {key for key in CASES if key.startswith(("multiple-events-", "english-title-"))}
POSITION = {"x", "y", "dx", "transform", "textLength", "lengthAdjust", "rotate", "style"}
DEFAULT_SHIFT = {"", "0", "0px", "baseline", "normal"}

GLYPHS = r"""() => [...document.querySelectorAll('svg text')].map(e => {
 const box = e.getBBox(), m = e.getCTM();
 return [e.textContent, [box.x,box.y,box.width,box.height], [m.a,m.b,m.c,m.d,m.e,m.f],
    [...Array(e.getNumberOfChars())].map((_,i)=>{
       const a=e.getStartPositionOfChar(i), b=e.getEndPositionOfChar(i);
       return [a.x,a.y,b.x,b.y,e.getRotationOfChar(i)];
    })];
})"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def root_of(raw):
    root = ET.fromstring(raw)
    require(root.tag == SVG + "svg", "Expected a standalone SVG")
    return root


def axis_of(root):
    def rising(line):
        try:
            a = float(line.get("x1", "")), float(line.get("y1", ""))
            b = float(line.get("x2", "")), float(line.get("y2", ""))
        except ValueError:
            return False
        return (all(map(math.isfinite, (*a, *b))) and a[0] == b[0] and b[1] > a[1])
    axes = [line for group in root.iter(SVG + "g")
            if "lineWrapper" in group.get("class", "").split()
            for line in group if line.tag == SVG + "line" and rising(line)]
    require(len(axes) == 1, "Expected one vertical timeline axis")
    return axes[0]


def legacy_body_signature(before, projection, *, target):
    from verify_rc24 import canonical_svg_signature
    a, b = root_of(before), root_of(projection)
    if target:
        first, last = axis_of(a), axis_of(b)
        require(float(last.get("y1")) > float(first.get("y1")), "The upper axis endpoint was not shortened")
        for line in (first, last):
            line.attrib.pop("y1")
    return canonical_svg_signature(ET.tostring(a), inherited_language="ja") == canonical_svg_signature(
        ET.tostring(b), inherited_language="ja")


def plain_stock_card(node, parents, *, outer_dy):
    group = parents.get(node)
    owner = parents.get(group)
    if not (node.tag == SVG + "text" and group is not None and group.tag == SVG + "g"
            and owner is not None and owner.tag == SVG + "g"
            and "timeline-node" in owner.get("class", "").split()
            and node.get("data-zg-role") == "node" and node.get("text-anchor") == "middle"
            and node.get("alignment-baseline") == node.get("dominant-baseline") == "middle"
            and node.get("dy") == outer_dy and not POSITION.intersection(node.attrib)
            and node.get("baseline-shift", "") in DEFAULT_SHIFT and not node.text and len(node) == 1):
        return False
    child = node[0]
    text = child.text or ""
    return (child.tag == SVG + "tspan" and len(child) == 0 and not child.tail
            and child.get("x") == "0" and child.get("dy") == "1em"
            and not (POSITION - {"x"}).intersection(child.attrib)
            and child.get("baseline-shift", "") in DEFAULT_SHIFT
            and child.get("font-size", node.get("font-size")) == node.get("font-size")
            and 0 < len(text) <= 64 and bool(text.strip())
            and not any(separator in text for separator in "\r\n\u0085\u2028\u2029"))


def project_for_legacy(before, after, *, target):
    """Reinsert only the genuinely removed parent dy of the known stock text."""
    a, b = root_of(before), root_of(after)
    aa, bb = list(a.iter()), list(b.iter())
    parents_a = {child: node for node in aa for child in node}
    parents_b = {child: node for node in bb for child in node}
    require(len(aa) == len(bb), "Timeline element count changed")
    changed = []
    for i, (original, shipped) in enumerate(zip(aa, bb)):
        require(original.tag == shipped.tag, "Timeline element identity changed")
        if original.get("dy") == shipped.get("dy"):
            continue
        require(plain_stock_card(original, parents_a, outer_dy="1em")
                and plain_stock_card(shipped, parents_b, outer_dy=None)
                and original[0].text == shipped[0].text,
                "A non-portable or authored timeline displacement changed")
        shipped.set("dy", "1em")
        changed.append(i)
    require(0 < len(changed) <= 48, "No stock portable label change recorded")
    projection = ET.tostring(b, encoding="utf-8")
    require(legacy_body_signature(before, projection, target=target),
            "Legacy RC30 comparison changed beyond the allowed axis endpoint")
    return projection, changed


def pixel_mask(first, second):
    require(first.size == second.size, "Timeline PNG dimensions changed")
    channels = ImageChops.difference(first.convert("RGBA"), second.convert("RGBA")).split()
    union = channels[0]
    for channel in channels[1:]:
        union = ImageChops.lighter(union, channel)
    return union.point(lambda level: 255 if level else 0)


def outside_axis_pixels(folder, key, *, target):
    def open_image(suffix):
        with Image.open(folder / f"{key}-{suffix}.png") as image:
            return image.convert("RGBA")
    full = pixel_mask(open_image("before"), open_image("after"))
    if not target:
        return full.histogram()[255]
    axis = pixel_mask(open_image("before-axis"), open_image("after-axis"))
    return ImageChops.multiply(full, ImageChops.invert(axis)).histogram()[255]


def valid_glyph_trace(trace, raw):
    texts = ["".join(node.itertext()) for node in root_of(raw).iter(SVG + "text")]
    if not isinstance(trace, list) or len(trace) != len(texts) or not texts:
        return False
    def numbers(row, size):
        return (isinstance(row, list) and len(row) == size
                and all(type(value) in (float, int) and math.isfinite(value) for value in row))
    for entry, text in zip(trace, texts):
        if not (isinstance(entry, list) and len(entry) == 4 and entry[0] == text
                and numbers(entry[1], 4) and numbers(entry[2], 6) and isinstance(entry[3], list)):
            return False
        if not entry[3] and text.strip():
            return False
        if not all(numbers(glyph, 5) for glyph in entry[3]):
            return False
    return True


def validate_portable_stage(stage, output, identities):
    from frozen_acceptance_resume import plain_path
    file = plain_path(output / stage.artifact, exists=True)
    folder = file.parent
    record = json.loads(file.read_bytes())
    proof = record.get("portableOffsetProof")
    require(stage.command.count(PORTABLE_FLAG) == 1 and stage.baseline == "rc30",
            "The RC41 timeline stage is missing its frozen two-leg comparison")
    require(record.get("generatorSHA256") == identities["tests/inspect_timeline_title_clearance.py"],
            "Timeline producer differs from frozen RC41 inputs")
    require(isinstance(proof, dict) and proof.get("kind") == PROTOCOL
            and proof.get("liveGlyphMeasureSHA256") == digest(GLYPHS.encode())
            and set(proof.get("cases", ())) == set(record.get("cases", ())) == CASES,
            "Timeline proof must bind the ten complete A4/A5 conditions")
    direct = record.get("direct", {})
    require(direct.get("passed") is True and direct.get("failures") == []
            and isinstance(direct.get("cases"), list) and len(direct["cases"]) == 12
            and len({row.get("name") for row in direct["cases"]}) == 12
            and all(row.get("passed") is True for row in direct["cases"]),
            "Timeline proof is missing the twelve direct controls")
    for key, witness in proof["cases"].items():
        def media(suffix):
            return plain_path(folder / f"{key}-{suffix}", exists=True)
        target = key in TARGETS
        pair = record["cases"][key]
        before, after = [media(side + ".svg").read_bytes() for side in ("before", "after")]
        require(isinstance(pair.get("source"), str)
                and pair.get("sourceSHA256") == digest(pair["source"].encode()),
                f"{key}: timeline manuscript differs from its recorded bytes")
        first, last = pair["before"], pair["after"]
        require(all(first.get(field) == last.get(field) and field in first and field in last
                    for field in ("text", "dimensions", "fits", "diagnostics", "native")),
                f"{key}: retained timeline text, geometry, fit, or diagnostics changed")
        for side, bits in (("before", before), ("after", after)):
            require(pair[side].get("sourcePreserved") is True and pair[side].get("ok") is True
                    and pair[side].get("svg") == f"{key}-{side}.svg"
                    and pair[side].get("svgSHA256") == digest(bits),
                    f"{key}: retained raw SVG differs from receipt")
        derived, changes = project_for_legacy(before, after, target=target)
        require(media("legacy-projection.svg").read_bytes() == derived
                and witness.get("projectionSHA256") == digest(derived)
                and witness.get("restoredParentDyOrdinals") == changes,
                f"{key}: legacy projection differs from independently reconstructed bytes")
        require(witness.get("shippedGlyphTrace") == witness.get("projectionGlyphTrace")
                and valid_glyph_trace(witness.get("shippedGlyphTrace"), after),
                f"{key}: portable baseline glyph placement proof differs or is empty")
        png_names = ["before.png", "after.png", "legacy-projection.png"]
        if target:
            png_names += [f"{side}-{mask}.png" for side in ("before", "after") for mask in ("axis", "title")]
        require(witness.get("pngSHA256") == {name: digest(media(name).read_bytes()) for name in png_names},
                f"{key}: measured PNG differs from timeline witness")
        if target:
            require(last.get("hasTitle") is True and last.get("hasAxis") is True
                    and type(last.get("clearancePt")) in (float, int)
                    and math.isfinite(last["clearancePt"]) and last["clearancePt"] >= 1.8
                    and math.isclose(last["clearancePt"], last["axisStart"]["y"] -
                                     last["titleBox"]["y"] - last["titleBox"]["height"], abs_tol=1e-7),
                    f"{key}: the final upper axis clearance is missing or inconsistent")
            for side in ("before", "after"):
                with Image.open(media(side + "-axis.png")) as axis, Image.open(media(side + "-title.png")) as title:
                    def dark(image):
                        return image.convert("L").point(lambda value: 255 if value < 128 else 0)
                    contact = ImageChops.multiply(dark(axis), dark(title))
                count = contact.histogram()[255]
                box = contact.getbbox()
                require(pair[side].get("rasterContact") == {
                    "darkPixelIntersectionCount": count, "intersectionBoxPx": list(box) if box else None},
                    f"{key}: raster title or axis masks do not match their measured contact")
                require(count == 0 if side == "after" else count > 0 or not key.startswith("multiple-events-"),
                        f"{key}: title-axis defect or repair missing from the respective mask")
        with Image.open(media("after.png")) as shipped, Image.open(media("legacy-projection.png")) as projection:
            require(pixel_mask(shipped, projection).getbbox() is None,
                    f"{key}: portable projection changed final browser pixels")
        require(outside_axis_pixels(folder, key, target=target) == 0,
                f"{key}: retained browser image changed outside the removed rule endpoint")
