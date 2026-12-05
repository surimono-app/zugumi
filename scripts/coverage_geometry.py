"""Physical point, stroke, label and box checks for the published print SVG."""

import re
from collections import Counter
from itertools import pairwise
from math import hypot, isfinite, sqrt
from xml.etree import ElementTree as ET

MEASURE_TEXT = r"""({ svg, headings, theme, fontSizes }) => {
  const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
  document.body.appendChild(root);
  try {
    const pen = document.createElement("canvas").getContext("2d");
    const namedHeadings = new Map(headings.map(g => [g.id, g.headingBox]));
    const issues = [];
    const resolved = Zugumi.resolveTheme(typeof theme === "string" ? Zugumi.builtinThemes[theme] : theme).value;
    for (const rule of root.querySelectorAll("[data-zg-rule]")) {
      pen.fillStyle = getComputedStyle(rule).stroke;
      if (pen.fillStyle !== resolved.colors.rule) {
        issues.push({role:rule.dataset.zgRule, stroke:pen.fillStyle, expected:resolved.colors.rule});
      }
    }
    for (const heading of root.querySelectorAll("[data-zg-heading]")) {
      if (heading.dataset.zgHeading !== resolved.groupHeader) {
        issues.push({role:"group", heading:heading.dataset.zgHeading, expected:resolved.groupHeader});
      }
    }
    let lines = 0;
    let minimum = null;
    let diamondClearanceEm = null;
    const epsilon = 0.2;
    for (const text of root.querySelectorAll("text[data-zg-role]")) {
      const role = text.dataset.zgRole;
      const parent = text.parentElement;
      const style = getComputedStyle(text);
      const id = parent.dataset.node || parent.dataset.group || parent.dataset.edgeLabel;
      pen.fillStyle = style.fill;
      if (pen.fillStyle !== resolved.colors.ink) issues.push({id,role,ink:pen.fillStyle});
      const expectedSize = (role === "node" && fontSizes[id]) || resolved.sizes[role+"Pt"]*96/72;
      const size = parseFloat(style.fontSize);
      if (Math.abs(size - expectedSize) > 0.002) issues.push({id,role,size,expectedSize});
      if (!resolved.fonts[role].includes(style.fontFamily.replace(/["']/g,""))) {
        issues.push({id,role,family:style.fontFamily,permitted:resolved.fonts[role]});
      }
      const shape = role === "node" ? parent.querySelector("[data-zg-rule=node]") : null;
      const box = role === "group" ? namedHeadings.get(id) :
        (shape || parent.querySelector("rect")).getBBox();
      pen.font = style.fontWeight + " " + style.fontSize + " " + style.fontFamily;
      for (const span of text.querySelectorAll("tspan")) {
        if (!span.textContent) continue;
        lines++;
        const metrics = pen.measureText(span.textContent);
        const start = span.getStartPositionOfChar(0);
        const left = start.x - metrics.actualBoundingBoxLeft;
        const right = start.x + metrics.actualBoundingBoxRight;
        const top = start.y - metrics.actualBoundingBoxAscent;
        const bottom = start.y + metrics.actualBoundingBoxDescent;
        const room = Math.min(left - box.x, top-box.y,
                              box.x + box.width - right, box.y + box.height - bottom);
        if (!Number.isFinite(room)) throw Error("文字インクの座標を取得できません");
        if (room < -epsilon) issues.push({id,role,line:span.textContent,room});
        if (shape?.localName === "polygon") {
          // Signed shortest distance from each corner of the actual printed
          // text ink rectangle to the sloping inner edge of the diamond.
          const dx = Math.max(Math.abs(left - box.x - box.width / 2),
                              Math.abs(right - box.x - box.width / 2));
          const dy = Math.max(Math.abs(top - box.y - box.height / 2),
                              Math.abs(bottom - box.y - box.height / 2));
          const perpendicular = (1 - 2 * dx / box.width - 2 * dy / box.height)
                              / Math.hypot(2 / box.width, 2 / box.height);
          const clear = (perpendicular - parseFloat(getComputedStyle(shape).strokeWidth) / 2) / size;
          diamondClearanceEm = diamondClearanceEm === null ? clear : Math.min(diamondClearanceEm, clear);
        }
        if (shape && (shape.tagName !== "rect" || shape.rx.baseVal.value > 0)) {
          for (const x of [left+epsilon,right-epsilon]) {
            for (const y of [top+epsilon,bottom-epsilon]) {
              if (!shape.isPointInFill(new DOMPoint(x, y))) {
                issues.push({id,role,line:span.textContent,corner:[x,y]});
              }
            }
          }
        }
        minimum = minimum === null ? room : Math.min(minimum, room);
      }
    }
    return {lines,minimum,diamondClearanceEm,issues};
  } finally {
    root.remove();
  }
}"""

NS = "{http://www.w3.org/2000/svg}"
MM_PER_PX = 25.4 / 96
EPS = 0.003
POINT = re.compile(r"[ML]([-+\d.]+) ([-+\d.]+)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(element, key):
    value = float(element.attrib[key].removesuffix("px").removesuffix("pt"))
    require(isfinite(value), f"座標・寸法が有限でない {key}={value}")
    return value


def indexed(elements, key):
    items = list(elements)
    output = {el.attrib[key]: el for el in items}
    require(len(items) == len(output), f"識別子の重複 {key}")
    return output


def child(element, attr, value):
    item = element.find(f"*[@{attr}='{value}']")
    require(item is not None, f"SVG要素がない {attr}={value}")
    return item


def check_words(element, authored, layout):
    lines = [t.text or "" for t in element.iter(NS + "tspan")]
    require(
        lines == layout["label"]["lines"], f"SVGと配置の文字列が異なる {authored!r}"
    )
    expected = authored.split("\n")
    require(
        "".join(lines) == "".join(expected), f"本文が変わった {authored!r}: {lines!r}"
    )
    boundaries = {len("".join(lines[:i])) for i in range(1, len(lines))}
    require(
        all(len("".join(expected[:i])) in boundaries for i in range(1, len(expected))),
        f"指定改行が消えた {authored!r}",
    )


def shape_rect(element):
    if element.tag == NS + "circle":
        cx, cy, r = (number(element, k) for k in ("cx", "cy", "r"))
        return cx - r, cy - r, cx + r, cy + r
    if element.tag == NS + "polygon":
        points = [
            tuple(map(float, p.split(","))) for p in element.attrib["points"].split()
        ]
        require(len(points) == 4, "菱形の頂点数")
        xs, ys = zip(*points)
        return min(xs), min(ys), max(xs), max(ys)
    if element.tag == NS + "path":
        parts = element.attrib["d"].split()
        require(
            len(parts) == 23
            and [parts[i] for i in (0, 3, 11, 14, 22)] == ["M", "A", "L", "A", "Z"],
            "円筒の外周",
        )
        left, lip_y, radius_x, cap, right, base_y = (
            float(parts[i]) for i in (1, 2, 4, 5, 9, 13)
        )
        require(
            abs(right - left - 2 * radius_x) < EPS and cap > 0 and base_y > lip_y,
            "円筒の上下",
        )
        return left, lip_y - cap, right, base_y + cap
    require(element.tag == NS + "rect", f"箱の外形 {element.tag}")
    x, y, w, h = (number(element, k) for k in ("x", "y", "width", "height"))
    return x, y, x + w, y + h


def edge_ink_of_box(element):
    x, y, r, b = shape_rect(element)
    radius = number(element, "stroke-width") / 2
    dx = dy = radius
    if element.tag == NS + "polygon":
        # SVG defaults to a miter join, bevelled at the default miter limit of four.
        w, h = r - x, b - y

        def extent(opp):
            ratio = hypot(w, h) / opp
            return radius * (ratio if ratio <= 4 else 1 / ratio)

        dx, dy = extent(h), extent(w)
    return x - dx, y - dy, r + dx, b + dy


def half_section(element, level, swap):
    """Intersection of a horizontal/vertical line with the shape, relative to its centre."""
    x, y, r, b = shape_rect(element)
    a, cross = (r - x) / 2, (b - y) / 2
    cx, cy = (x + r) / 2, (y + b) / 2
    if swap:
        a, cross, cx, cy = cross, a, cy, cx
    offset = abs(level - cy)
    if offset > cross + EPS:
        return None
    offset = min(offset, cross)
    if element.tag == NS + "path":
        cap = float(element.attrib["d"].split()[5])
        if swap:
            width = a - cap + cap * sqrt(max(0, 1 - (offset / cross) ** 2))
        else:
            into_cap = max(0, offset - (cross - cap))
            width = a * sqrt(max(0, 1 - (into_cap / cap) ** 2))
    elif element.tag == NS + "polygon":
        width = a * (1 - offset / cross)
    else:
        corner = (
            a
            if element.tag == NS + "circle"
            else min(a, cross, float(element.get("rx", "0")))
        )
        depth = max(0, offset - (cross - corner))
        width = a - corner + sqrt(max(0, corner * corner - depth * depth))
    return cx - width, cx + width


def touches_outline(element, point, *, outside=False):
    x, y = point
    if outside:
        # All explicit node rules in this authored set belong to rectangles. A
        # thick outline terminates on the outer edge of its ink. The ordinary
        # theme rule uses its centreline as the nominal connection point.
        require(
            element.tag == NS + "rect" and float(element.get("rx", "0")) == 0,
            "太罫の端点検査に未登録の形",
        )
        left, top, right, bottom = edge_ink_of_box(element)
        return (
            left - EPS <= x <= right + EPS and min(abs(y - top), abs(y - bottom)) <= EPS
        ) or (
            top - EPS <= y <= bottom + EPS and min(abs(x - left), abs(x - right)) <= EPS
        )
    for along, level, swap in ((x, y, False), (y, x, True)):
        ends = half_section(element, level, swap)
        if ends and min(abs(along - end) for end in ends) <= EPS:
            return True
    return False


def goes_through(element, a, b):
    # Count only intersections with the interior; a tangent to a curved outline is not a crossing.
    vertical = a[0] == b[0]
    s, t = sorted((a[int(vertical)], b[int(vertical)]))
    level = a[int(not vertical)]
    box = shape_rect(element)
    index = int(not vertical)
    if level <= box[index] + EPS or level >= box[index + 2] - EPS:
        return False
    bounds = half_section(element, level, vertical)
    return bounds and min(bounds[1], t) - max(bounds[0], s) > EPS


def overlap(a, b):
    return (
        min(a[2], b[2]) - max(a[0], b[0]) > EPS
        and min(a[3], b[3]) - max(a[1], b[1]) > EPS
    )


def overlaps_shape(box, shape):
    # The pivot is the horizontal slice at which the convex shape reaches
    # furthest into the label rectangle. This includes the angled and rounded
    # edges without treating empty corners as occupied.
    _, top, _, bottom = shape_rect(shape)
    y = max(top, box[1])
    b = min(bottom, box[3])
    if b - y <= EPS:
        return False
    pivot = max(y, min((top + bottom) / 2, b))
    left, right = half_section(shape, pivot, False)
    return min(right, box[2]) - max(left, box[0]) > EPS


def crosses_box(p, q, box):
    x, y, right, bottom = box
    if p[0] == q[0]:
        return (
            x + EPS < p[0] < right - EPS
            and min(bottom, max(p[1], q[1])) - max(y, min(p[1], q[1])) > EPS
        )
    return (
        y + EPS < p[1] < bottom - EPS
        and min(right, max(p[0], q[0])) - max(x, min(p[0], q[0])) > EPS
    )


def point_pairs_touch(a, b, c, d):
    return all(
        max(min(a[k], b[k]), min(c[k], d[k])) <= min(max(a[k], b[k]), max(c[k], d[k]))
        for k in (0, 1)
    )


def markers_of(path, markers):
    types = []
    for side in ("start", "end"):
        url = path.get("marker-" + side, "none")
        if url == "none":
            types.append("none")
            continue
        ref = re.fullmatch(r"url\(#([^)]+)\)", url)
        require(ref and ref[1] in markers, f"矢頭を参照できない {url}")
        shape = next(iter(markers[ref[1]]))
        kind = (
            "arrow_circle"
            if shape.tag == NS + "circle"
            else ("arrow_point" if shape.attrib["d"].endswith("Z") else "arrow_cross")
        )
        types.append(kind)
    return tuple(types)


def frame_space(
    group, frame, shapes, members, group_boxes, pixel_to_mm, font_px, detailed
):
    rect = child(frame, "data-zg-rule", "group")
    left, top, right, bottom = shape_rect(rect)
    half = number(rect, "stroke-width") / 2
    inset = (left + half, top + half, right - half, bottom - half)
    heading = next(x for x in frame if x.get("data-zg-heading"))
    if heading.tag == NS + "rect":
        head = shape_rect(heading)[3]
    else:
        # Horizontal underline in the printed outline heading.
        head = float(
            re.fullmatch(r"M[-\d.]+ ([-\d.]+)h[-\d.]+", heading.attrib["d"])[1]
        )
    if heading.get("stroke", "none") != "none":
        head += number(heading, "stroke-width") / 2
    direction = group["direction"]

    def gap(element):
        x, y, r, b = edge_ink_of_box(element)
        require(
            min(x - inset[0], y - inset[1], inset[2] - r, inset[3] - b) > -EPS,
            f"親枠 {group['id']} から子がはみ出した",
        )
        return {
            "TB": inset[3] - b,
            "BT": y - head,
            "LR": inset[2] - r,
            "RL": x - inset[0],
        }[direction]

    distances = [(gap(shapes[n]), n) for n in members]
    inner = [gap(g) for g in group_boxes]
    data = {"group": group["id"], "direction": direction}
    if distances:
        distance, nid = min(distances)
        data.update(
            closestNode=nid,
            whiteMm=round(distance * pixel_to_mm, 4),
            whiteEm=round(distance / font_px[nid], 4),
        )
        smallest, member = min((dist / font_px[n], n) for dist, n in distances)
        data.update(minRatioNode=member, minMemberEm=round(smallest, 4))
        if detailed:
            data["members"] = [
                {
                    "node": node,
                    "fontPx": font_px[node],
                    "whiteMm": round(dist * pixel_to_mm, 4),
                    "whiteEm": round(dist / font_px[node], 4),
                }
                for dist, node in distances
            ]
    if inner:
        data["childFrameWhiteMm"] = round(min(inner) * pixel_to_mm, 4)
    return data


def edge_direction(case, start, end):
    """The nearest common group defines the overall travel direction of this edge."""
    nodes = {n["id"]: n["parent"] for n in case["nodes"]}
    groups = {g["id"]: g for g in case["groups"]}

    def ancestry(node):
        out = []
        parent = nodes[node]
        while parent is not None:
            out.append(parent)
            parent = groups[parent]["parent"]
        return out

    shared = next((g for g in ancestry(start) if g in ancestry(end)), None)
    return groups[shared]["direction"] if shared else case["direction"]


def check_direction(case, start, end, points):
    first, last = points[0], points[-1]
    if start == end:
        require(len(points) >= 4 and first != last, f"自己参照の戻り経路 {start}")
        return
    dx, dy = (last[0] - first[0], last[1] - first[1])
    progress = {"LR": dx, "RL": -dx, "TB": dy, "BT": -dy}[
        edge_direction(case, start, end)
    ]
    if [start, end] in case.get("returns", []):
        progress = -progress
    require(progress > EPS, f"工程の配置方向 {start}→{end}")


def examine_svg(case, result, allow_overflow=False, *, baseline=False):
    """Checks actual exported marks and text independently of the renderer's fit flag."""
    chart = result["layout"]
    svg = ET.fromstring(result["svg"])
    require(
        svg.tag == NS + "svg"
        and result["engine"] == result["requestedEngine"] == "print",
        "SVGまたは描画方式",
    )
    require(chart["direction"] == case["direction"], "原稿の全体方向")
    require(result["placement"]["totalScale"] == 1, "原寸率")
    require(result["fits"] == (not allow_overflow), "紙面への収容判定")
    l, t, vw, vh = map(float, svg.attrib["viewBox"].split())
    sw, sh = number(svg, "width"), number(svg, "height")
    require(sw > 0 and sh > 0 and min(vw, vh) > 0, "実寸のないSVG")
    if not allow_overflow:
        require(
            sw <= result["paper"]["widthPt"] + 0.01
            and sh <= result["paper"]["heightPt"] + 0.01,
            "原寸用紙を超えるSVG",
        )
    px_to_mm = sw / vw * 25.4 / 72
    require(
        abs(px_to_mm - MM_PER_PX) < 0.0001 and abs(sh / vh - sw / vw) < 0.0001,
        "縦横の配置倍率",
    )

    def elements(k):
        return indexed((x for x in svg.iter(NS + "g") if k in x.attrib), k)

    nodes, edges, frames, captions = map(
        elements, ("data-node", "data-edge", "data-group", "data-edge-label")
    )
    marks = indexed(svg.iter(NS + "marker"), "id")
    require(len(nodes) == len(chart["nodes"]) == len(case["nodes"]), "工程数")
    require(len(frames) == len(chart["groups"]) == len(case["groups"]), "枠数")
    require(len(edges) == len(chart["edges"]) == len(case["edges"]), "接続数")
    model_nodes = {n["id"]: n for n in chart["nodes"]}
    model_groups = {g["id"]: g for g in chart["groups"]}
    shapes, frame_elements, label_boxes = {}, {}, {}
    paint_issues = []

    def check_ink(name, element):
        a, b, c, d = edge_ink_of_box(element)
        if min(a - l, b - t, l + vw - c, t + vh - d) < -EPS:
            paint_issues.append(
                f"{name}: SVGの外に罫 {round(min(a - l, b - t, l + vw - c, t + vh - d), 3)} px"
            )

    for n in case["nodes"]:
        nid = n["id"]
        actual = model_nodes[nid]
        element = nodes[nid]
        require(
            n["parent"] == actual.get("parent") == element.get("data-parent"),
            f"所属 {nid}",
        )
        require(n["shape"] == actual["shape"], f"工程形状 {nid}")
        shapes[nid] = shape = child(element, "data-zg-rule", "node")
        require(
            shape.tag
            == NS
            + {"diamond": "polygon", "circle": "circle", "cylinder": "path"}.get(
                n["shape"], "rect"
            ),
            f"描画形状 {nid}",
        )
        if n["shape"] in ("rounded", "stadium"):
            require(number(shape, "rx") > 0, f"丸みがない {nid}")
        check_ink(nid, shape)
        check_words(element, n["label"], actual)
    for g in case["groups"]:
        gid = g["id"]
        actual = model_groups[gid]
        require(
            g["direction"] == actual["direction"]
            and g["parent"] == actual.get("parent"),
            f"枠の向き・所属 {gid}",
        )
        frame_elements[gid] = child(frames[gid], "data-zg-rule", "group")
        check_ink(gid, frame_elements[gid])
        check_words(frames[gid], g["label"], actual)
    for name, rule in case.get("rules", {}).items():
        element = (shapes | frame_elements)[name]
        require(abs(number(element, "stroke-width") - rule) < EPS, f"明示罫幅 {name}")
    wanted = Counter(
        (
            e["start"],
            e["end"],
            e["label"],
            e["stroke"],
            e["arrowStart"],
            e["arrowEnd"],
            e.get("minLength", 1),
        )
        for e in case["edges"]
    )
    got = Counter()
    routes = []
    line_widths = {}
    for edge in chart["edges"]:
        eid = edge["id"]
        a = edge["start"]
        b = edge["end"]
        label = "".join(edge.get("label", {}).get("lines", []))
        got[
            (
                a,
                b,
                label,
                edge["stroke"],
                edge["arrowStart"],
                edge["arrowEnd"],
                edge["minLength"],
            )
        ] += 1
        entry = edges[eid]
        path = child(entry, "data-zg-rule", "edge")
        require(
            (entry.get("data-start"), entry.get("data-end")) == (a, b),
            f"描画端点 {eid}",
        )
        require(
            markers_of(path, marks) == (edge["arrowStart"], edge["arrowEnd"]),
            f"端記号 {eid}",
        )
        line_widths.setdefault(edge["stroke"], []).append(number(path, "stroke-width"))
        require(
            (path.get("stroke-dasharray", "none") != "none")
            == (edge["stroke"] == "dotted"),
            f"破線 {eid}",
        )
        require((label != "") == (eid in captions), f"ラベルの有無 {eid}")
        if label:
            check_words(captions[eid], label, edge)
            label_boxes[eid] = shape_rect(captions[eid].find(NS + "rect"))
        points = [(float(x), float(y)) for x, y in POINT.findall(path.attrib["d"])]
        require(len(points) == len(edge["points"]) >= 2, f"経路頂点の数 {eid}")
        for p, q in zip(points, edge["points"], strict=True):
            require(
                max(abs(p[0] - q["x"]), abs(p[1] - q["y"])) < EPS,
                f"SVGの経路一致 {eid}",
            )
            require(
                l - EPS <= p[0] <= l + vw + EPS and t - EPS <= p[1] <= t + vh + EPS,
                f"経路が紙面外 {eid}",
            )
        for name, point in ((a, points[0]), (b, points[-1])):
            thick = not baseline and name in case.get("rules", {})
            require(
                touches_outline(shapes[name], point, outside=thick),
                f"矢先が輪郭から外れた {eid}/{name}",
            )
        # Folded runs can reverse direction or return to the next run's
        # beginning. Their arrows still touch the authored endpoints above.
        if not chart.get("fold"):
            check_direction(case, a, b, points)
        lines = list(pairwise(points))
        for i, (u, v) in enumerate(lines):
            require((u[0] == v[0]) != (u[1] == v[1]), f"直交経路 {eid}")
            require(
                not any(point_pairs_touch(u, v, *other) for other in lines[i + 2 :]),
                f"自己交差 {eid}",
            )
            for owner, shape in shapes.items():
                if (owner == a and i == 0) or (owner == b and i == len(lines) - 1):
                    continue
                require(
                    not goes_through(shape, u, v), f"接続線が工程を横切る {eid}/{owner}"
                )
        routes.append((eid, lines))
    if "thick" in line_widths and "normal" in line_widths:
        require(
            abs(min(line_widths["thick"]) - 2 * max(line_widths["normal"])) < EPS,
            "太線は通常幅の2倍",
        )
    require(got == wanted, f"接続または条件文の不一致 {wanted - got} {got - wanted}")
    require(
        len(captions) == sum(bool(e["label"]) for e in case["edges"]), "余分な条件文"
    )
    for eid, box in label_boxes.items():
        for name, shape in shapes.items():
            require(not overlaps_shape(box, shape), f"条件文が工程を覆う {eid}/{name}")
        for other, other_box in label_boxes.items():
            if eid != other:
                require(not overlap(box, other_box), f"条件文が重なる {eid}/{other}")
        for other, lines in routes:
            if other != eid:
                require(
                    not any(crosses_box(p, q, box) for p, q in lines),
                    f"条件文が別の辺を隠す {eid}/{other}",
                )
    # A route may enter a surrounding frame. Its heading and the other
    # groups sharing that parent must remain distinct.
    sibling_boxes = {}
    for gid, group in model_groups.items():
        box = edge_ink_of_box(frame_elements[gid])
        siblings = sibling_boxes.setdefault(group.get("parent"), [])
        require(
            not any(overlap(box, other) for other in siblings),
            f"兄弟の枠が重なる {gid}",
        )
        siblings.append(box)
        head = group["headingBox"]
        hbox = (
            head["x"],
            head["y"],
            head["x"] + head["width"],
            head["y"] + head["height"],
        )
        require(
            not any(overlap(hbox, box) for box in label_boxes.values()),
            f"条件文が枠見出しを隠す {gid}",
        )
        for eid, lines in routes:
            require(
                not any(crosses_box(p, q, hbox) for p, q in lines),
                f"接続線が枠見出しを横切る {eid}/{gid}",
            )
    frame_ink = []
    font_px = {
        nid: number(child(el, "data-zg-role", "node"), "font-size")
        for nid, el in nodes.items()
    }
    for nid, size in case.get("fontSizes", {}).items():
        require(
            abs(font_px[nid] - size) < EPS,
            f"明示した文字サイズ {nid}: {font_px[nid]} / {size}px",
        )
    for g in case["groups"]:
        gid = g["id"]
        members = [n["id"] for n in case["nodes"] if n["parent"] == gid]
        inner = [frame_elements[i["id"]] for i in case["groups"] if i["parent"] == gid]
        data = frame_space(
            g,
            frames[gid],
            shapes,
            members,
            inner,
            px_to_mm,
            font_px,
            bool(case.get("fontSizes")),
        )
        frame_ink.append(data)
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "groups": len(frames),
        "labelledEdges": len(label_boxes),
        "widthMm": round(sw * 25.4 / 72, 3),
        "heightMm": round(sh * 25.4 / 72, 3),
        "frameEnds": frame_ink,
        "paintIssues": paint_issues,
    }
