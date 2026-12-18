"""Recompute the two block manuscript comparisons from their saved evidence."""
import base64
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageFilter
from block_connector_pixels import (
    DPR, Silhouette, area, difference, dot, exposed, marker_pose, overlap, pixels, unit,
)

ROOT = Path(__file__).resolve().parents[1]
FAMILY = "block-connector-clearance"
BASELINE_VERSION = "0.1.0-rc.41"
VERSION = "0.1.0-rc.42"
CANDIDATE_VERSIONS = (VERSION, "1.0.0")
# Replay the accepted RC41 core and the omitted and reversed shafts observed independently in each engine.
BASELINE_CORE = "06d91b3c83ec520b7f83be7b7005380bf525257a6ee728ca48a1a71f8237825e"


# Both independent engine observations returned the same per-edge reasons.
_OBSERVED = {
    "queue-blocks/A4": {
        "api-q": [
            "shaftAtLeast6CssPx"
        ],
        "q-run": [
            "shaftAtLeast6CssPx"
        ],
        "run-store": [
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "targetGeometricAttachment",
            "targetInkAttachment"
        ]
    },
    "queue-blocks/A5": {
        "api-q": [
            "shaftAtLeast6CssPx"
        ],
        "q-run": [
            "shaftAtLeast6CssPx"
        ],
        "run-store": [
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "targetGeometricAttachment",
            "targetInkAttachment"
        ]
    },
    "block-batch-fanout/A4": {
        "intake-queue": [
            "shaftAtLeast6CssPx"
        ],
        "queue-workerA": [
            "forwardMarkerInk",
            "inkAgreesWithTangent",
            "shaftAtLeast6CssPx",
            "targetInkAttachment"
        ],
        "queue-workerB": [
            "shaftAtLeast6CssPx"
        ],
        "workerA-store": [
            "endNodesDisjoint",
            "forwardDisplacement",
            "forwardMarkerInk",
            "forwardTangent",
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "straightMonotone"
        ],
        "workerB-store": [
            "endNodesDisjoint",
            "forwardDisplacement",
            "forwardMarkerInk",
            "forwardTangent",
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "straightMonotone"
        ]
    },
    "block-batch-fanout/A5": {
        "intake-queue": [
            "shaftAtLeast6CssPx"
        ],
        "queue-workerA": [
            "forwardMarkerInk",
            "inkAgreesWithTangent",
            "shaftAtLeast6CssPx",
            "targetInkAttachment"
        ],
        "queue-workerB": [
            "shaftAtLeast6CssPx"
        ],
        "workerA-store": [
            "endNodesDisjoint",
            "forwardDisplacement",
            "forwardMarkerInk",
            "forwardTangent",
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "straightMonotone"
        ],
        "workerB-store": [
            "endNodesDisjoint",
            "forwardDisplacement",
            "forwardMarkerInk",
            "forwardTangent",
            "noDeepInk",
            "routingEndpoints",
            "routingMidpoint",
            "shaftAtLeast6CssPx",
            "sourceAttachment",
            "straightMonotone"
        ]
    }
}
BASELINE_FAILURES = {engine: _OBSERVED for engine in ("chromium", "webkit")}
CASES = {
    "queue-blocks": ("fixtures/development-formats/queue-blocks.mmd",
                     "b07407f0b626fac04e87ee14d63240a7c9f69cbf5db6c0cd429b440dfe6735f2",
                     dict(api="API", q="キュー", run="ワーカー", batch="バッチ", store="保存先"),
                     [("api","q"), ("batch","q"), ("q","run"), ("run","store")]),
    "block-batch-fanout": ("fixtures/quality-cases/block-batch-fanout.mmd",
                          "01ee27e997c1cbc540a86a88ebcd12fba0f5c33923e06e19c17fb49785ff79cd",
                          dict(intake="受付", queue="キュー", workerA="変換", workerB="照合", store="保管先"),
                          [("intake","queue"), ("queue","workerA"), ("queue","workerB"),
                           ("workerA","store"), ("workerB","store")]),
}
PAPERS = {"A4": (180, 267), "A5": (118, 180)}
LAYERS = ("original", "without", "shaft", "marker", "start", "end", "third", "background")
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
TOKEN = re.compile(r"[MLC]|" + NUMBER)
ID = r"zg-[a-z0-9]+-\d+-\d+"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_slots(record, **fields):
    for key, value in fields.items():
        check(record.get(key) == value, f"Incorrect {key} for {fields}")


def require_pins(engine, core, failures):
    check(isinstance(core, str) and re.fullmatch("[0-9a-f]{64}", core), "Missing accepted RC41 core")
    expected = {f"{case}/{paper}" for case in CASES for paper in PAPERS}
    check(set(failures) == {"chromium", "webkit"} and engine in failures, "Missing engine defect inventory")
    for inventory in failures.values():
        check(set(inventory) == expected, "Missing baseline conditions")
        for key, errors in inventory.items():
            edges = {"-".join(edge) for edge in CASES[key.split("/")[0]][3]}
            check(isinstance(errors, dict) and errors and set(errors) <= edges and
                  all(isinstance(v, list) and v and v == sorted(set(v)) for v in errors.values()),
                  "Each baseline needs its exact defective arrows and sorted reasons")


def normalized(svg):
    """Renumber only generated id attributes, their references and Mermaid data-id prefixes."""
    mapping = {}
    def change(m):
        name = m[2]
        return m[1] + mapping.setdefault(name, f"@generated-{len(mapping)}") + m[3]
    return re.sub(r'((?:\bid="|\bdata-id="|url\(#|\bhref="#))(' + ID + r')(["\-)])', change, svg)


def coords(data):
    return [float(v) for v in re.findall(NUMBER, data)]


def samples(d):
    tokens = TOKEN.findall(d)
    check(not re.sub(r"[\s,]+", "", TOKEN.sub("", d)) and tokens[:1] == ["M"], "Unsupported edge path")
    index = 0
    poly = []
    while index < len(tokens):
        cmd = tokens[index]
        count = {"M": 1, "L": 1, "C": 3}.get(cmd)
        check(count and (cmd != "M" or not poly) and index + 2 * count < len(tokens), "Malformed edge path")
        pts = [(float(tokens[i]), float(tokens[i+1])) for i in range(index+1, index+2*count+1, 2)]
        if cmd == "C":
            p0, p1, p2, p3 = poly[-1], *pts
            for step in range(1, 33):
                t = step/32
                poly.append(tuple((1-t)**3*a + 3*(1-t)**2*t*b + 3*(1-t)*t*t*c + t**3*e
                                  for a,b,c,e in zip(p0,p1,p2,p3)))
        else:
            poly.append(pts[0])
        index += 1 + 2*count
    check(len(poly) >= 2, "Empty shaft")
    lengths = [math.dist(p,q) for p,q in zip(poly, poly[1:])]
    length = sum(lengths)
    check(0 < length < 2000, "Invalid shaft length")
    count = max(2, math.ceil(length * 8))
    dense, j, prefix = [], 0, 0.
    for i in range(count+1):
        dist = min(length, length*i/count)
        while j < len(lengths)-1 and (not lengths[j] or prefix+lengths[j] < dist):
            prefix += lengths[j]
            j += 1
        f = min(1,max(0,(dist-prefix)/lengths[j])) if lengths[j] else 1.
        dense.append([a+(b-a)*f for a,b in zip(poly[j],poly[j+1])])
    return dense, length


def edge_paths(root, expected):
    paths = [el for el in root.iter() if el.get("data-edge") == "true"]
    check(len(paths) == len(expected), "Edge count changed")
    result = []
    for path, (a,b) in zip(paths, expected):
        check(path.tag.split("}")[-1] == "path" and
              re.fullmatch(ID + "-" + re.escape(a+"-"+b), path.get("data-id","")), "Edge owner or order changed")
        points, length = samples(path.get("d", ""))
        encoded = json.loads(base64.b64decode(path.get("data-points", ""), validate=True))
        check(isinstance(encoded, list) and len(encoded) == 3 and
              all(set(p) == {"x","y"} and all(math.isfinite(v) for v in p.values()) for p in encoded),
              "Expected the authored three routing points")
        result.append((path, points, length, [[p["x"],p["y"]] for p in encoded]))
    return result


def compare_nodes(before, after):
    check(before.keys() == after.keys(), "Different node or edge inventory")
    for key,(attributes,measurements) in before.items():
        other,measured = after[key]
        check(attributes == other, "SVG attributes or label changed: "+key)
        check(near(measurements,measured), "Text dimensions or local position changed: "+key)


def verify_crop(full, box, image):
    check(len(box) == 4 and all(type(i) is int for i in box) and
          0 <= box[0] < box[2] <= full.width and 0 <= box[1] < box[3] <= full.height, "Invalid device crop")
    check(image.size == (box[2]-box[0], box[3]-box[1]) and
          not ImageChops.difference(full.crop(box), image).getbbox(), "Original crop differs from full image")


def conditions():
    source = (ROOT / CASES["queue-blocks"][0]).read_text()
    spaced = 'block-beta\n  columns 3\n  a["Alpha"] space b["Beta"]\n  a --> b\n'
    return {
        "space": (spaced, {}),
        "narrow": (source, {"widthPt": 201}),
        "fixed": (source, {"paperFit": "fixed"}),
        "explicit-padding": (source, {"appearance": {"paddingPt": 8}}),
        "reduced-scale": (source, {"plannedScale": .75}),
        "labeled-edge": (source.replace("api --> q", 'api -- "投入" --> q'), {}),
    }


def build_stage(distributions, output, engine, *, candidate_version=VERSION):
    from reproduce_rc34 import Stage
    check(candidate_version in CANDIDATE_VERSIONS, "Unsupported block comparison candidate")
    args = () if candidate_version == VERSION else ("--candidate-version", candidate_version)
    name = FAMILY + "-" + engine
    return Stage(name, (sys.executable, ROOT/"tests/inspect_block_connector.py", "--browser", engine,
                        "--previous-dist", distributions["previous"], "--dist", ROOT/"dist",
                        "--output", output/name, *args), f"{name}/{name}.json", "previous")


def translated(el):
    value = el.get("transform")
    if value is None:
        return (0, 0)
    check(re.fullmatch(r"translate\(\s*" + NUMBER + r"[\s,]+" + NUMBER + r"\s*\)", value),
          "Unsupported node transform")
    return tuple(coords(value))


def outline_box(shape):
    if shape.tag.endswith("}rect"):
        return [float(shape.attrib[k]) for k in ("x", "y", "width", "height")]
    check(shape.tag.endswith("}path"), "Unsupported block outline")
    # Mermaid's cylinder consists of its top ellipse, walls and lower arc.
    chunks = re.fullmatch(r"M([^MaAlL]+) a([^MaAlL]+) a([^MaAlL]+) l([^MaAlL]+) a([^MaAlL]+) l([^MaAlL]+)",
                          shape.attrib["d"])
    check(chunks, "Unknown cylinder outline")
    start, top, back, wall, bottom, close = map(coords, chunks.groups())
    rx, ry, rot, large, sweep, width, dy = top
    check(start == [0,ry] and width == 2*rx and [rot,large,sweep,dy] == [0]*4 and
          back == [rx,ry,0,0,0,-width,0] and bottom == top and wall[0] == close[0] == 0
          and wall[1] == -close[1] and min(rx,ry,wall[1]) > 0, "Unknown cylinder dimensions")
    return [0,0,width,wall[1]+2*ry]


def near(actual, expected, tolerance=.025):
    return len(actual) == len(expected) and all(abs(a-b) <= tolerance for a,b in zip(actual, expected))


def inspect_svg(xml, labels, raw):
    root = ET.fromstring(xml)
    for el in root.iter():
        if "data-zg-native-scale" in el.attrib:
            check(abs(float(el.attrib["data-zg-native-scale"])-1) <= 1e-6, "Non-unit native scale")
            el.set("data-zg-native-scale","1")
    view = list(map(float, root.attrib["viewBox"].split()))
    check(len(view) == 4 and all(math.isfinite(v) for v in view) and min(view[2:]) > 0, "Invalid viewBox")
    pts = [float(root.attrib[k].removesuffix("pt")) for k in ("width","height")]
    check(all(root.attrib[k].endswith("pt") for k in ("width","height")) and
          near(pts, [v*.75 for v in view[2:]]), "SVG scale differs from 1")
    check(set(raw) == set(labels), "Missing node measurements")
    groups = [g for g in root.iter() if "node" in g.get("class","").split()]
    check(len(groups) == len(labels), "Wrong number of block nodes")
    nodes, centers, sizes = {}, {}, []
    parents = {child: parent for parent in root.iter() for child in parent}
    for el in [*groups, *[e for e in root.iter() if e.get("data-edge") == "true"]]:
        parent = parents[el]
        while parent is not root:
            check(parent.get("transform") is None, "Unexpected ancestor transform")
            parent = parents[parent]
    for g in groups:
        texts = g.findall(".//{*}text")
        check(len(texts) == 1, "Expected one block label")
        label = "".join(texts[0].itertext()).strip()
        keys = [k for k,v in labels.items() if v == label]
        check(len(keys) == 1 and keys[0] not in nodes, "Duplicate or changed label")
        key = keys[0]
        shapes = [el for el in g if "basic" in el.get("class","").split()]
        check(len(shapes) == 1, "Unexpected block outline count")
        shape = shapes[0]
        x,y,w,h = outline_box(shape)
        sx,sy = translated(shape)
        gx,gy = translated(g)
        x,y = x+gx+sx-view[0], y+gy+sy-view[1]
        check(near(raw[key]["shape"], [x,y,w,h], .08), "Saved box measurements disagree with SVG")
        lx,ly,lw,lh = raw[key]["text"]
        check(all(math.isfinite(v) for v in (lx,ly,lw,lh)) and min(w,h,lw,lh)>0 and
              x-.6 <= lx and y-.6 <= ly and lx+lw <= x+w+.6 and ly+lh <= y+h+.6,
              "Text escapes its block")
        check(x >= -.05 and y >= -.05 and x+w <= view[2]+.05 and y+h <= view[3]+.05, "Cropped node")
        font = texts[0].get("font-size",root.attrib["font-size"])
        check(font.endswith("px") and float(font[:-2]) > 0, "Unknown font size")
        sizes.append(float(font[:-2])*.75)
        centers[key] = [x+w/2,y+h/2]
        nodes[key] = ((ET.tostring(shape,encoding="unicode"), ET.tostring(texts[0],encoding="unicode")),
                      (lw,lh,lx-x,ly-y))
    boxes = [value["shape"] for value in raw.values()]
    margins = [min(b[i] for b in boxes) for i in (0,1)] + [
        view[i+2]-max(b[i]+b[i+2] for b in boxes) for i in (0,1)]
    check(near(margins,[5]*4,.65), "Outer margins changed")
    return root, view, pts, nodes, centers, min(sizes)


def marker(root, path):
    match = re.fullmatch(r"url\(#([^()]+)\)", path.get("marker-end",""))
    matches = [] if not match else [el for el in root.iter() if el.get("id") == match[1]]
    check(len(matches) == 1, "Missing marker definition")
    m = matches[0]
    check(m.tag.endswith("}marker") and m.get("orient") == "auto" and m.get("markerUnits") == "userSpaceOnUse" and
          m.get("viewBox") == "0 0 10 10" and m.get("markerWidth") == m.get("markerHeight") == "8" and
          m.get("refX") == m.get("refY") == "5" and len(m) == 1 and
          re.sub(r"[\s,]", "", m[0].get("d","")).upper() == "M00L105L010Z", "Marker shape changed")
    return [float(m.get("refX")),float(m.get("refY"))], float(m.get("markerWidth"))/10


def raster_reasons(layers, points, length, center_axis, ref, scale):
    bg = layers["background"]
    check(bg.getextrema() == ((255,255),)*3, "Background changed")
    shaft, head, third = [difference(layers[k], bg) for k in ("shaft","marker","third")]
    check(area(shaft) and area(head), "Missing arrow shaft or marker layer")
    shapes = [Silhouette(difference(layers[k], bg, 128)) for k in ("start","end")]
    ink = ImageChops.lighter(shaft, head)
    visible = difference(layers["original"], layers["without"])
    # All visible change must come from this arrow. Conversely, the unoccluded
    # painted shaft and arrowhead must be present in the original image.
    check(area(ImageChops.subtract(visible, ink)) <= max(4, .04*area(visible)),
          "Arrow removal affects unrelated pixels")
    node_mask = ImageChops.lighter(third, ImageChops.lighter(*(s.mask for s in shapes)))
    pose = marker_pose(head, points[-1], ref, scale)
    direction = unit(next(p for p in reversed(points[:-1]) if math.dist(p,points[-1]) >= .1), points[-1])
    delta = [b-a for a,b in zip(points[0],pose["inkTip"])]
    geom_tip = [c+u*(10-ref[0])*scale for c,u in zip(points[-1],direction)]
    checks = {
        "sourceAttachment": abs(shapes[0].signed(points[0])) <= 1,
        "targetInkAttachment": abs(shapes[1].signed(pose["inkTip"])) <= 1,
        "targetGeometricAttachment": abs(shapes[1].signed(geom_tip)) <= 1,
        "forwardDisplacement": dot(delta, center_axis) > 0,
        "forwardTangent": dot(direction, center_axis) > 0,
        "forwardMarkerInk": dot(pose["direction"], center_axis) > 0,
        "inkAgreesWithTangent": dot(direction,pose["direction"]) >= .94,
        "markerVisible": overlap(visible,head) >= .65*area(head),
        "shaftAtLeast6CssPx": exposed(points,length,visible,shaft,head,node_mask) >= 6,
        "noDeepInk": True,
        "noThirdNodeContact": overlap(ink,third) == 0,
        "endNodesDisjoint": overlap(shapes[0].mask,shapes[1].mask) == 0,
    }
    for shape in shapes:
        inside = ImageChops.multiply(ink,shape.mask)
        if inside.getbbox():
            checks["noDeepInk"] &= all(shape.signed([(x+.5)/DPR,(y+.5)/DPR]) >= -1 for x,y in pixels(inside))
    return {name for name, passed in checks.items() if not passed}, ink, geom_tip


def binding(row, layer, box, edge):
    return {key: row[key] for key in ("id","paper","side","engine","coreSHA256","svgSHA256","dpr")} | {
        "layer": layer, "cropDevicePx": list(box), "edge": edge,
    }


def read_png(path, expected):
    with Image.open(path) as image:
        check(image.format == "PNG" and image.mode == "RGB", "Expected an RGB PNG layer")
        check(json.loads(image.info.get("blockWitness","null")) == expected, "PNG condition, layer or SVG differs")
        return image.copy()


class Files:
    """Accept only the exact paths derived by the reader inside this stage."""
    def __init__(self, directory, manifest):
        self.directory = directory
        self.manifest = manifest
        self.used = set()

    def get(self, name):
        path = self.directory / name
        check(path.resolve() == path and path.is_file() and digest(path) == self.manifest.get(name),
              "Invalid stage asset: " + name)
        self.used.add(name)
        return path

    def finish(self, artifact):
        observed = {p.relative_to(self.directory).as_posix() for p in self.directory.rglob("*") if p.is_file()}
        check(self.used == set(self.manifest) == observed-{artifact}, "Asset inventory differs")
        check(not any(p.is_symlink() for p in self.directory.rglob("*")), "Linked stage output")


def checked_side(files, prefix, row, source, settings, slot):
    verify_slots(row, **slot, source=source, settings=settings,
                 svg=f"{files.directory.name}/{prefix}/diagram.svg")
    svg = files.get(prefix+"/diagram.svg")
    verify_slots(row, svgSHA256=digest(svg))
    return svg.read_text()


def positive(files, row, case, paper, side, engine, core, source, candidate_version):
    labels, expected = CASES[case][2:]
    prefix = f"{case}/{paper}/{side}"
    svg = checked_side(files,prefix,row,source,{},dict(id=case,paper=paper,side=side,engine=engine,
                         coreSHA256=core,version=BASELINE_VERSION if side=="before" else candidate_version))
    root, view, dims, nodes, centers, floor = inspect_svg(svg,labels,row["raw"])
    check(near(dims,[row["widthPt"],row["heightPt"]]) and near([floor],[row["minPt"]]) and
          all(v <= mm*72/25.4+.01 for v,mm in zip(dims,PAPERS[paper])) and row["fits"] is True and
          row["plannedScale"] == row["totalScale"] == 1 and row["dpr"] == DPR and
          near(row["paperPt"],[mm*72/25.4 for mm in PAPERS[paper]]), "Physical paper or type mismatch")
    full_box = [0,0,*(math.ceil(v)*DPR for v in view[2:])]
    full = read_png(files.get(prefix+"/original-4x.png"), binding(row,"full",full_box,None))
    check(full.size == tuple(math.ceil(v)*DPR for v in view[2:]), "Wrong full-image scale")
    routes = edge_paths(root,expected)
    check(len(row["edges"]) == len(expected), "Wrong number of edge witnesses")
    errors, inks, masks, thirds = {}, [], {}, []
    for raw,(a,b),(path,pts,length,encoded) in zip(row["edges"],expected,routes):
        box = raw["cropDevicePx"]
        verify_slots(raw, start=a,end=b,svgSHA256=row["svgSHA256"],dpr=DPR)
        layers = {k:read_png(files.get(f"{prefix}/{a}-{b}/{k}.png"), binding(row,k,box,[a,b])) for k in LAYERS}
        verify_crop(full,box,layers["original"])
        check(all(img.size == layers["original"].size for img in layers.values()), "Layer dimensions differ")
        check(raw["sizeDevicePx"] == list(layers["original"].size), "Wrong crop dimensions")
        ref, scale = marker(root,path)
        style = {key:value for key,value in path.attrib.items()
                 if key not in ("d","data-points","data-id","id","marker-end")}
        marker_id = path.attrib["marker-end"][5:-1]
        definition, = (el for el in root.iter() if el.get("id") == marker_id)
        nodes["edge:"+a+"-"+b] = ((style, normalized(ET.tostring(definition,encoding="unicode"))), ())
        check(path.get("transform") is None, "Unexpected edge transform")
        offset = [v+i/DPR for v,i in zip(view,box[:2])]
        local = [[x-offset[0],y-offset[1]] for x,y in pts]
        for k,end in (("start",a),("end",b)):
            # Require both entire endpoint silhouettes, including their outer edges.
            x,y,w,h = row["raw"][end]["shape"]
            bounds = difference(layers[k],layers["background"],128).getbbox()
            expected_box = [x*DPR-box[0],y*DPR-box[1],(x+w)*DPR-box[0],(y+h)*DPR-box[1]]
            check(bounds and near(bounds,expected_box,2), "Saved endpoint does not match SVG bounds")
            mask = Image.new("L",full.size)
            mask.paste(difference(layers[k], layers["background"],128),tuple(box[:2]))
            check(end not in masks or not ImageChops.difference(mask,masks[end]).getbbox(),
                  "Endpoint masks for one node disagree")
            masks[end] = mask
        thirds.append((a,b,box,difference(layers["third"],layers["background"])))
        axis = unit(centers[a],centers[b])
        reasons, ink, tip = raster_reasons(layers,local,length,axis,ref,scale)
        check(all(0 < x*DPR < ink.width and 0 < y*DPR < ink.height for x,y in local),
              "Shaft extends beyond layer crop")
        if not near(encoded[0],pts[0],.1) or not near(encoded[-1],[c+s for c,s in zip(tip,offset)],.65):
            reasons.add("routingEndpoints")
        advances = [dot([v-u for u,v in zip(p,q)],axis) for p,q in zip(pts,pts[1:])]
        chord = unit(pts[0],pts[-1])
        if min(advances) < -.001 or any(abs((x-pts[0][0])*chord[1]-(y-pts[0][1])*chord[0]) > .1 for x,y in pts):
            reasons.add("straightMonotone")
        mid = [(x+y)/2 for x,y in zip(encoded[0],encoded[-1])]
        if not near(mid,encoded[1],.1):
            reasons.add("routingMidpoint")
        placed = Image.new("L",full.size)
        placed.paste(ink,tuple(box[:2]))
        inks.append((a+"-"+b,placed))
        if reasons:
            errors[a+"-"+b] = sorted(reasons)
    for a,b,box,third in thirds:
        expected_third = Image.new("L", full.size)
        for key, mask in masks.items():
            if key not in (a,b):
                expected_third = ImageChops.lighter(expected_third,mask)
        inner = expected_third.crop(box)
        outer = expected_third.filter(ImageFilter.MaxFilter(7)).crop(box)
        check(not ImageChops.subtract(inner,third).getbbox() and
              not ImageChops.subtract(third,outer).getbbox(), "Third-node paint differs from SVG silhouettes")
    for i,(key,ink) in enumerate(inks):
        if any(overlap(ink,other) for j,(_,other) in enumerate(inks) if i != j):
            errors[key] = sorted(set(errors.get(key,[])) | {"edgeContact"})
    return nodes, errors, normalized(svg), dims


def verify_baseline(actual, expected):
    check(bool(actual) and actual == expected, "Accepted baseline defect identities or reasons differ")


def expected_rows(rows, keys):
    check(len(rows) == len(keys), "Case or control count differs")
    check([key for key,_ in rows] == keys, "Unexpected, duplicate or misordered cases")
    return [row for _,row in rows]


def control_routes(svg, key):
    root = ET.fromstring(svg)
    edges = CASES["queue-blocks"][3]
    labels = list(CASES["queue-blocks"][2].values())
    if key == "space":
        edges,labels = [("a","b")], ["Alpha","Beta"]
    routes = edge_paths(root,edges)
    groups = [g for g in root.iter() if "node" in g.get("class","").split()]
    check(sorted("".join(g.itertext()).strip() for g in groups) == sorted(labels),
          "Control SVG nodes differ from its source")
    exposed_bounds = []
    for path,_,length,_ in routes:
        ref,scale = marker(root,path)
        exposed_bounds.append(length-ref[0]*scale)
    if key in ("fixed","explicit-padding","reduced-scale"):
        check(min(exposed_bounds) < 6, "Excluded condition has no short arrow: "+key)
    if key == "labeled-edge":
        visible = ["".join(el.itertext()).strip() for el in root.findall(".//{*}text")]
        check(visible.count("投入") == 1, "Missing authored edge label")
    return root,routes,groups


def read_stage(stage, output, identities, baseline, version, lock):
    engine = stage.name.removeprefix(FAMILY+"-")
    require_pins(engine,BASELINE_CORE,BASELINE_FAILURES)
    name = FAMILY+"-"+engine
    check(stage.name == name and stage.artifact == f"{name}/{name}.json" and stage.baseline == "previous",
          "Wrong block stage")
    if version == "1.0.0":
        command = stage.command
        check(command.count("--candidate-version") == 1, "Missing or duplicate block candidate argument")
        index = command.index("--candidate-version") + 1
        check(index < len(command) and command[index] == version, "Wrong block candidate argument")
    data = json.loads((output/stage.artifact).read_bytes())
    current = identities["dist/zugumi.js"]
    check(baseline["coreSHA256"] == BASELINE_CORE == identities["baseline-previous/zugumi.js"] and
          baseline["version"] == BASELINE_VERSION and version in CANDIDATE_VERSIONS and current != BASELINE_CORE,
          "Wrong comparison identity")
    verify_slots(data, version=version,coreSHA256=current,moduleSHA256=identities["dist/index.js"],baselineVersion=BASELINE_VERSION,baselineCoreSHA256=BASELINE_CORE)
    check(data["browser"]["engine"] == engine, "Wrong browser")
    files = Files((output/name).resolve(),data["files"])
    keys = [(c,p) for c in CASES for p in PAPERS]
    expected_rows([((r["id"],r["paper"]),r) for r in data["cases"]],keys)
    counterparts = {}
    for (case,paper),item in zip(keys,data["cases"]):
        path, checksum = CASES[case][:2]
        verify_slots(item,sourcePath=path,sourceSHA256=checksum)
        check(digest(ROOT/path) == checksum, "Frozen manuscript differs")
        source = (ROOT/path).read_text()
        before, after = [positive(files,item[side],case,paper,side,engine,core,source,version)
                         for side,core in (("before",BASELINE_CORE),("after",current))]
        verify_baseline(before[1],BASELINE_FAILURES[engine][case+"/"+paper])
        check(not after[1], f"{case}/{paper} retains defects: {after[1]}")
        compare_nodes(before[0],after[0])
        geometry = [obs["raw"] for obs in (item["before"],item["after"])]
        for index,a in enumerate(CASES[case][2]):
            for b in list(CASES[case][2])[index+1:]:
                separation = []
                for raw in geometry:
                    p,q = (raw[k]["shape"] for k in (a,b))
                    d = [p[i]+p[i+2]/2-q[i]-q[i+2]/2 for i in (0,1)]
                    separation.append([0 if abs(n)<.1 else 1 if n>0 else -1 for n in d])
                check(separation[0] == separation[1], "Authored grid order changed")
                check(any(p[i]+p[i+2] <= q[i]+.01 or q[i]+q[i+2] <= p[i]+.01 for i in (0,1)),
                      "Output blocks overlap")
        check(item["after"]["diagnostics"] == item["before"]["diagnostics"], "Diagnostics changed")
        counterparts[case,paper] = before,after
    controls = conditions()
    expected_rows([(r["id"],r) for r in data["controls"]],list(controls))
    for row in data["controls"]:
        key = row["id"]
        source, settings = controls[key]
        sides = [checked_side(files,f"controls/{key}/{side}",row[side],source,settings,
                              dict(id=key,paper="A5",side=side,engine=engine,coreSHA256=core,
                                   version=BASELINE_VERSION if side=="before" else version))
                 for side,core in (("before",BASELINE_CORE),("after",current))]
        for side in ("before","after"):
            obs = row[side]
            scale = settings.get("plannedScale",1)
            verify_slots(obs,plannedScale=scale,totalScale=scale,fits=True)
            check(near(obs["paperPt"],[settings.get("widthPt",118*72/25.4),180*72/25.4]),"Control paper changed")
        check(normalized(sides[0]) == normalized(sides[1]), "Protected control changed: "+key)
        before,after = counterparts["queue-blocks","A5"]
        root,routes,groups = control_routes(sides[0],key)
        if key == "space":
            (path,ps,length,points), = routes
            by_label = {"".join(g.itertext()).strip():g for g in groups}
            boxes = []
            for label in ("Alpha","Beta"):
                group = by_label[label]
                shape, = [el for el in group if "basic" in el.get("class","").split()]
                x,y,w,h = outline_box(shape)
                gx,gy = translated(group)
                boxes.append([x+gx,y+gy,w,h])
            left,right = boxes
            check(near(ps[0],[left[0]+left[2],left[1]+left[3]/2],.05) and
                  near(points[-1],[right[0],right[1]+right[3]/2],.05),
                  "Healthy shaft must run between its two boxes")
            ref,scale = marker(root,path)
            check(length-ref[0]*scale >= 6 and near(ps[0],points[0],.01) and
                  near([ps[-1][0]+4,ps[-1][1]],points[-1],.05) and
                  all(abs(y-ps[0][1]) < .05 for x,y in ps) and ps[-1][0]>ps[0][0],
                  "Spaced control needs an exposed horizontal shaft")
        elif key == "narrow":
            check(normalized(sides[1]) == before[2] and before[3][0] <= settings["widthPt"] < after[3][0],
                  "Narrow sheet does not retain the defective layout at its width boundary")
    files.finish(name+".json")
