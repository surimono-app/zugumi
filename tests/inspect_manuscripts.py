"""Exercise six authored diagrams through the offline public API and inspect their saved SVG."""

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
from itertools import combinations, pairwise
from pathlib import Path
from xml.etree import ElementTree as ET
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json

NS = "{http://www.w3.org/2000/svg}"
VECTORS = {"TB": (0, 1), "BT": (0, -1), "LR": (1, 0), "RL": (-1, 0)}
POINT = re.compile(r"[ML]([-+\d.]+) ([-+\d.]+)")


@dataclass(frozen=True)
class Edge:
    start: str
    end: str
    label: str = ""
    dotted: bool = False
    returning: bool = False
    direction: str = ""


@dataclass(frozen=True)
class Manuscript:
    title: str
    direction: str
    nodes: dict
    edges: list
    # Each group's entry contains its title, local direction, parent, and direct nodes.
    groups: dict = field(default_factory=dict)
    diamonds: tuple = ()


CASES = {
    "book-repair": Manuscript(
        "図書館の補修受付",
        "TB",
        {
            "accept": "返却を受ける",
            "inspect": "傷みの程度は？",
            "patch": "補修テープを貼る",
            "bind": "製本所へ依頼する",
            "record": "補修日を記す",
            "shelf": "棚に戻す",
        },
        [
            Edge("accept", "inspect"),
            Edge("inspect", "patch", "軽い"),
            Edge("inspect", "bind", "大きい"),
            Edge("record", "shelf"),
            Edge("patch", "record"),
            Edge("bind", "record"),
        ],
        {
            "desk": ("返却窓口", "TB", None, ["accept", "inspect", "patch", "bind"]),
            "stock": ("書架の管理", "TB", None, ["shelf"]),
            "register": ("台帳", "TB", "stock", ["record"]),
        },
        ("inspect",),
    ),
    "class-enrolment": Manuscript(
        "市民講座の申込み",
        "LR",
        {
            "apply": "受講申込",
            "age": "受講区分は？",
            "adult": "本人確認",
            "child": "保護者確認",
            "seat": "席を確保",
            "mail": "連絡",
        },
        [
            Edge("apply", "age"),
            Edge("age", "adult", "一般"),
            Edge("age", "child", "子ども"),
            Edge("adult", "seat"),
            Edge("child", "seat"),
            Edge("seat", "mail"),
        ],
        diamonds=("age",),
    ),
    "parcel-dispatch": Manuscript(
        "地域別の配送",
        "BT",
        {
            "label": "宛名を読む",
            "zone": "配達地域を選ぶ",
            "local": "自転車便",
            "van": "集配車",
            "rail": "鉄道便",
            "count": "個数を記す",
        },
        [
            Edge("label", "zone"),
            Edge("zone", "local", "市内"),
            Edge("zone", "van", "近郊"),
            Edge("zone", "rail", "遠方"),
            Edge("local", "count"),
            Edge("van", "count"),
            Edge("rail", "count"),
        ],
        diamonds=("zone",),
    ),
    "van-check": Manuscript(
        "出庫前の点検",
        "RL",
        {
            "start": "出庫前点検",
            "test": "警告灯は？",
            "adjust": "整備",
            "release": "出庫",
        },
        [
            Edge("start", "test"),
            Edge("test", "adjust", "点灯"),
            Edge("adjust", "test", "再点検", dotted=True, returning=True),
            Edge("test", "release", "消灯"),
        ],
        diamonds=("test",),
    ),
    "tide-report": Manuscript(
        "港の潮位観測",
        "TB",
        {
            "gauge": "潮位を測る",
            "photo": "目盛りを撮る",
            "stamp": "時刻を記す",
            "tide": "潮汐表を照合",
            "file": "日報に記す",
        },
        [
            Edge("gauge", "photo"),
            Edge("photo", "stamp"),
            Edge("tide", "file"),
            Edge(
                "stamp",
                "tide",
                "現地の計測時刻と予報の満潮時刻が異なる場合",
                dotted=True,
            ),
        ],
        {
            "shore": ("現地の観測", "TB", None, ["gauge", "photo", "stamp"]),
            "review": ("港の記録", "TB", None, ["tide", "file"]),
        },
    ),
    "seed-order": Manuscript(
        "苗の発送受付",
        "TB",
        {
            "pick": "品種を選ぶ",
            "lot": "ロットを\n読む",
            "bill": "数量を照合",
            "post": "発送",
        },
        [
            Edge("pick", "lot", direction="LR"),
            Edge("bill", "post"),
            Edge("bill", "bill", "在庫を再確認", dotted=True, returning=True),
            Edge("lot", "bill"),
        ],
        {
            "grower": ("育苗室", "LR", None, ["pick", "lot"]),
            "office": ("受付", "TB", None, ["bill", "post"]),
        },
    ),
}


def vector(a, b):
    """Require a nonzero rectilinear segment and return its unit direction."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    assert (dx == 0) != (dy == 0), (a, b)
    return (int(dx > 0) - int(dx < 0), int(dy > 0) - int(dy < 0))


def touch(a, b, c, d):
    return all(
        max(min(a[i], b[i]), min(c[i], d[i])) <= min(max(a[i], b[i]), max(c[i], d[i]))
        for i in (0, 1)
    )


def text_lines(group):
    return [span.text or "" for span in group.iter(NS + "tspan")]


def on_boundary(rule, tip):
    """The actual path in the saved SVG must touch its own printed shape."""
    x, y = tip
    if rule.tag == NS + "rect":
        left, top, width, height = (
            float(rule.get(k)) for k in ("x", "y", "width", "height")
        )
        assert (
            left - 0.001 <= x <= left + width + 0.001
            and top - 0.001 <= y <= top + height + 0.001
        )
        assert (
            min(
                abs(x - left),
                abs(x - left - width),
                abs(y - top),
                abs(y - top - height),
            )
            <= 0.001
        )
        return
    assert rule.tag == NS + "polygon"
    corners = [tuple(map(float, p.split(","))) for p in rule.get("points").split()]
    top, right, bottom, left = corners
    assert len(corners) == 4 and top[0] == bottom[0] and right[1] == left[1]
    rx, ry = (right[0] - left[0]) / 2, (bottom[1] - top[1]) / 2
    assert abs(abs(x - top[0]) / rx + abs(y - right[1]) / ry - 1) <= 0.001 / min(rx, ry)


def inspect(source, case, result):
    assert (
        result["source"] == source
        and result["requestedEngine"] == result["engine"] == "print"
    )
    assert result["ok"] and result["fits"], result["diagnostics"]
    assert abs(result["placement"]["totalScale"] - 1) < 1e-7
    chart = result["layout"]
    svg = ET.fromstring(result["svg"])

    def elements(attr):
        return {el.get(attr): el for el in svg.iter(NS + "g") if attr in el.attrib}

    nodes, frames = elements("data-node"), elements("data-group")
    drawn, captions = elements("data-edge"), elements("data-edge-label")
    xml_ids = {el.get("id") for el in svg.iter() if el.get("id")}
    assert chart["direction"] == case.direction
    assert set(nodes) == set(case.nodes) == {n["id"] for n in chart["nodes"]}
    assert set(frames) == set(case.groups) == {g["id"] for g in chart["groups"]}
    parents = {
        n: group for group, (_, _, _, children) in case.groups.items() for n in children
    }
    for group in chart["groups"]:
        gid = group["id"]
        name, direction, parent, _ = case.groups[gid]
        assert group.get("parent") == parent and group["direction"] == direction
        assert "".join(text_lines(frames[gid])) == name
    for node in chart["nodes"]:
        nid = node["id"]
        assert node.get("parent") == nodes[nid].get("data-parent") == parents.get(nid)
        assert node["shape"] == ("diamond" if nid in case.diamonds else "rect")
        rule = nodes[nid].find("*[@data-zg-rule='node']")
        assert rule.tag == NS + ("polygon" if nid in case.diamonds else "rect")
        lines = text_lines(nodes[nid])
        assert lines == node["label"]["lines"]
        raw = case.nodes[nid].splitlines()
        assert "".join(raw) == "".join(lines)
        assert {len("".join(raw[:i])) for i in range(1, len(raw))}.issubset(
            {len("".join(lines[:i])) for i in range(1, len(lines))}
        )

    expected = {(e.start, e.end): e for e in case.edges}
    assert len(chart["edges"]) == len(expected)
    assert set(expected) == {(e["start"], e["end"]) for e in chart["edges"]}
    assert set(drawn) == {e["id"] for e in chart["edges"]}
    assert set(captions) == {
        e["id"] for e in chart["edges"] if expected[e["start"], e["end"]].label
    }

    segments, occupied, bends = [], set(), 0
    for actual in chart["edges"]:
        eid, start, end = actual["id"], actual["start"], actual["end"]
        edge = expected[start, end]
        g = drawn[eid]
        assert (g.get("data-start"), g.get("data-end")) == (start, end)
        path = g.find(f"{NS}path[@data-zg-rule='edge']")
        assert (path.get("stroke-dasharray") != "none") == edge.dotted
        assert actual["stroke"] == ("dotted" if edge.dotted else "normal")
        assert actual["arrowStart"] == "none" and actual["arrowEnd"] == "arrow_point"
        assert (
            "marker-start" not in path.attrib
            and path.get("marker-end", "")[5:-1] in xml_ids
        )
        if edge.label:
            assert (
                "".join(text_lines(captions[eid]))
                == "".join(actual["label"]["lines"])
                == edge.label
            )
        points = [(float(x), float(y)) for x, y in POINT.findall(path.attrib["d"])]
        assert len(points) == len(actual["points"]) >= 2
        for (x, y), ref in zip(points, actual["points"], strict=True):
            assert abs(x - ref["x"]) < 0.00051 and abs(y - ref["y"]) < 0.00051
            assert (
                0 <= x <= chart["width"] + 0.001 and 0 <= y <= chart["height"] + 0.001
            )
        steps = [vector(a, b) for a, b in pairwise(points)]
        direction = edge.direction or case.direction
        if edge.returning:
            outward = (0, 1) if direction in ("LR", "RL") else (1, 0)
            assert steps[0] == outward and steps[-1] == tuple(-v for v in outward)
        else:
            assert steps[0] == steps[-1] == VECTORS[direction]
        for node_id, tip in ((start, points[0]), (end, points[-1])):
            terminal = (node_id, tip)
            assert terminal not in occupied, (eid, terminal)
            occupied.add(terminal)
            on_boundary(nodes[node_id].find("*[@data-zg-rule='node']"), tip)
        segments.extend((eid, i, a, b) for i, (a, b) in enumerate(pairwise(points)))
        bends += sum(a != b for a, b in pairwise(steps))
    # All six reference workflows are planar. Check endpoint contacts too.
    for (e, i, a, b), (f, j, c, d) in combinations(segments, 2):
        if e == f and abs(i - j) == 1:
            continue
        assert not touch(a, b, c, d), (e, i, f, j)
    after = result["placement"]["after"]
    return {
        "nodes": len(nodes),
        "edges": len(drawn),
        "groups": len(frames),
        "bends": bends,
        "crossings": 0,
        "selfIntersections": 0,
        "endpointDirectionChecks": 2 * len(drawn),
        "shapeBoundaryChecks": 2 * len(drawn),
        "widthPt": after["widthPt"],
        "heightPt": after["heightPt"],
        "fits": True,
        "shapeLines": {node: text_lines(nodes[node]) for node in case.diamonds},
    }


def gallery(page, pictures, target):
    page.set_viewport_size({"width": 1520, "height": 820})
    page.set_content("""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
      *{box-sizing:border-box}body{margin:0;background:#edede6;color:#233329;font:16px 'Noto Sans CJK JP'}
      main{padding:18px;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}figure{background:white;margin:0;padding:15px 20px}
      figcaption{font-weight:bold;font-size:21px;border-bottom:1px solid #ccc;padding-bottom:6px;margin-bottom:8px}
      img{display:block;width:100%;height:438px;object-fit:contain} figure.wide{grid-column:span 2} figure.wide img{height:165px}
      </style><main></main></html>""")
    samples = []
    for title, svg in pictures:
        _, _, width, height = map(float, ET.fromstring(svg).get("viewBox").split())
        samples.append((title, svg, width > 1.5 * height))
    samples.sort(key=lambda s: s[2])
    page.evaluate(
        """async pictures => { for(const [title,svg,wide] of pictures) {
      const f=document.createElement('figure'), h=document.createElement('figcaption'), i=document.createElement('img');
      if(wide) f.className='wide'; h.textContent=title; i.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
      f.append(h,i);document.querySelector('main').append(f);await i.decode();
    } await document.fonts.ready; }""",
        samples,
    )
    page.locator("main").screenshot(path=str(target))


def run(browser, dist, gallery_path=None):
    results, pictures = [], []
    with (
        browser_session(strict=True, engine=browser) as (ctx, meta, network),
        clean_consumer(ctx, dist=dist) as page,
    ):
        for name, case in CASES.items():
            source = (ROOT / f"fixtures/manuscripts/{name}.mmd").read_text()
            for paper in ("A4", "A5"):
                result = render(
                    page, source, theme="shoseki", paper=paper, mode="proof"
                )
                try:
                    inspected = inspect(source, case, result)
                except AssertionError as err:
                    raise AssertionError(f"{name} {paper}: {err}") from err
                if name == "class-enrolment":
                    assert len(inspected["shapeLines"]["age"]) == (
                        1 if paper == "A4" else 2
                    )
                results.append(
                    {
                        "case": name,
                        "paper": paper,
                        "sourceSHA256": sha256(source.encode()).hexdigest(),
                        **inspected,
                    }
                )
                if paper == "A5":
                    pictures.append((case.title, result["svg"]))
        if gallery_path:
            gallery_path.parent.mkdir(parents=True, exist_ok=True)
            gallery(page, pictures, gallery_path)
        assert not network, network
    return {
        "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "browser": meta,
        "engine": "print",
        "theme": "shoseki",
        "mode": "proof",
        "externalRequests": [],
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--gallery", type=Path)
    args = parser.parse_args()
    data = run(args.browser, args.dist, args.gallery)
    write_json(
        args.output or ROOT / f"evidence/rc4/manuscripts-{args.browser}.json", data
    )
    print(
        f"{args.browser}: {len(data['results'])} independent manuscript and paper combinations passed"
    )
