"""Distinguish proper crossings from shared endpoints and recheck the reviewed manuscript."""

import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter
from itertools import combinations, pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from check_terminal_pixels import snapshot
from field_notes_revision import geometry
from generate_route_manuscripts import cases
from PIL import Image, ImageDraw, ImageFont
from review_print_geometry import NS, inspect, route


def intersect(svg):
    root = ET.fromstring(svg)
    lanes = []
    for edge in root.findall(f".//{NS}g[@data-edge]"):
        points = route(edge.find(f"{NS}path"))[0]
        for i, (a, b) in enumerate(pairwise(points)):
            lanes.append(
                (
                    edge.get("data-edge"),
                    {edge.get("data-start"), edge.get("data-end")},
                    i,
                    a,
                    b,
                    points,
                )
            )
    found = []
    for first, second in combinations(lanes, 2):
        if first[0] == second[0]:
            continue
        ha = first[3][1] == first[4][1]
        hb = second[3][1] == second[4][1]
        if ha == hb:
            continue
        h, v = (first, second) if ha else (second, first)
        x, y = v[3][0], h[3][1]
        ends = [
            x - min(h[3][0], h[4][0]),
            max(h[3][0], h[4][0]) - x,
            y - min(v[3][1], v[4][1]),
            max(v[3][1], v[4][1]) - y,
        ]
        if min(ends) <= 0.001:
            continue
        endpoint = min(
            math.dist((x, y), point)
            for path in (h, v)
            for point in (path[5][0], path[5][-1])
        )
        found.append(
            {
                "point": [x, y],
                "edges": [h[0], v[0]],
                "segmentIndices": [h[2], v[2]],
                "sharedGraphNode": sorted(h[1] & v[1]),
                "nearestEdgeEndpointPx": round(endpoint, 3),
                "nearestBendOrPortPx": round(min(ends), 3),
            }
        )
    return found


def distribution(rows, metric):
    diffs = [(r["rc6"][metric] - r["rc5"][metric], r) for r in rows]
    hist = Counter(d for d, _ in diffs)
    return {
        "increased": sum(n for d, n in hist.items() if d > 0),
        "unchanged": hist[0],
        "decreased": sum(n for d, n in hist.items() if d < 0),
        "totalRc5": sum(r["rc5"][metric] for _, r in diffs),
        "totalRc6": sum(r["rc6"][metric] for _, r in diffs),
        "maxIncrease": max(hist),
        "maxDecrease": min(hist),
        "histogram": dict(sorted(hist.items())),
        "largestIncrease": [
            {"case": r["case"], "rc5": r["rc5"][metric], "rc6": r["rc6"][metric]}
            for d, r in diffs
            if d == max(hist)
        ],
    }


def inspect_extreme(page, result):
    actual = intersect(result["svg"])
    page.set_content("<style>body{margin:0}svg{display:block}</style>" + result["svg"])
    for crossing in actual:
        crossing.update(
            page.evaluate(
                """r=>{
          const [x,y]=r.point, p=new DOMPoint(x,y);
          const lines=r.edges.map(e=>document.querySelector('[data-edge="'+e+'"] path'));
          const inked=lines.map(line=>line.isPointInStroke(p));
          const nodes=Array.from(document.querySelectorAll('[data-zg-rule="node"]')).filter(n=>n.isPointInFill(p)||n.isPointInStroke(p)).length;
          const captions=Array.from(document.querySelectorAll('[data-edge-label] rect')).filter(n=>n.isPointInFill(p)).length;
          return {bothStrokesPainted:inked.every(Boolean),strokeTests:inked,insideAnyNode:nodes>0,insideAnyCaption:captions>0};
        }""",
                crossing,
            )
        )
    return actual, snapshot(page)


def diagram_panel(out, records, images):
    scale = 2
    w = max(im.width for im in images.values()) + 48
    h = max(im.height for im in images.values()) + 28
    canvas = Image.new("RGB", (w * 2 + 80, h + 220), "#f6f4ee")
    draw = ImageDraw.Draw(canvas)
    face = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )

    def font(n):
        return ImageFont.truetype(face, n, index=0)

    draw.text((34, 16), "交差が最も増えた原稿", font=font(31), fill="#243832")
    draw.text(
        (34, 67),
        "丸は接続線の中心同士が直交する位置。ノードへの合流点と折れ点は除いています。",
        font=font(19),
        fill="#435951",
    )
    for i, (version, im) in enumerate(images.items()):
        x = 30 + i * (w + 20)
        y = 155
        ox = x + (w - im.width) // 2
        draw.rectangle((x, 108, x + w, y + h), fill="white", outline="#cbd6cc", width=2)
        draw.text(
            (x + 15, 114),
            f"{version.upper()}　{len(records[version])}交差",
            font=font(22),
            fill="#264d3d",
        )
        canvas.paste(im, (ox, y + 8))
        for item in records[version]:
            cx = ox + item["point"][0] * scale
            cy = y + 8 + item["point"][1] * scale
            draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), outline="#176eb8", width=2)
    canvas.save(out / "crossing-largest-change.png")


def run(args):
    reports = {
        s: json.loads((args.output / f"generated-{s}.json").read_text())
        for s in ("chromium", "webkit")
    }
    diffs = {
        s: {
            metric: distribution(r["rows"], metric) for metric in ("crossings", "bends")
        }
        for s, r in reports.items()
    }
    sources = {c.key: c for c in cases()}
    name = diffs["chromium"]["crossings"]["largestIncrease"][0]["case"]
    case = sources[name]
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    records, field, images = {}, {}, {}
    for browser in reports:
        extremes = {}
        fields = {}
        with browser_session(strict=True, engine=browser, dpr=2) as (ctx, _, network):
            page = ctx.new_page()
            for v, dist in (("rc5", args.baseline_dist), ("rc6", ROOT / "dist")):
                assert (
                    hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest()
                    == reports[browser]["versions"][v]["bundleSHA256"]
                )
                with clean_consumer(ctx, dist=dist) as host:
                    graph = render(
                        host,
                        source=case.source,
                        paper=case.paper,
                        theme=case.theme,
                        mode="view",
                        allowOverflow=True,
                    )
                    assert graph["ok"]
                    items, im = inspect_extreme(page, graph)
                    assert (
                        len(items)
                        == next(
                            r for r in reports[browser]["rows"] if r["case"] == name
                        )[v]["crossings"]
                    )
                    assert len({tuple(r["point"]) for r in items}) == len(items)
                    assert not any(
                        r["insideAnyNode"] or r["insideAnyCaption"] for r in items
                    )
                    extremes[v] = items
                    if browser == "chromium":
                        images[v] = im
                    fields[v] = {}
                    for size in ("A5", "A4"):
                        result = render(
                            host, source=FIELD, paper=size, theme=theme, mode="proof"
                        )
                        assert result["ok"] and result["fits"]
                        actual = inspect(result)
                        merge = geometry(result["svg"])
                        fields[v][size] = {
                            "totalBends": actual["totalBends"],
                            "properCrossings": len(intersect(result["svg"])),
                            "woodsOutlineBends": actual["edges"]["woods-outline"][
                                "bends"
                            ],
                            "branchWoodsBends": actual["edges"]["subject-woods"][
                                "bends"
                            ],
                            "mergeRailDeltaMm": merge["railDeltaMm"],
                            "mergeTipSpacingMm": merge["mergeTipSpacingMm"],
                            "mergeMiddleTipErrorMm": actual["mergeMiddleTipErrorMm"],
                            "groupGapMm": actual["groupGapMm"],
                            "terminalWhiteGapMm": merge["terminalWhiteGapMm"],
                            "captionClearanceMm": merge["labelToLateralLinesMm"],
                            "leftEntryMm": actual["edges"]["coast-outline"]["entryMm"],
                            "rightEntryMm": actual["edges"]["excerpt-outline"][
                                "entryMm"
                            ],
                            "originalScale": actual["scale"],
                            "fits": actual["fits"],
                        }
            page.close()
            assert not network
        records[browser] = extremes
        field[browser] = fields
    diagram_panel(args.output, records["chromium"], images)
    write_json(
        args.output / "crossing-changes.json",
        {
            "bundleSHA256": {
                v: reports["chromium"]["versions"][v]["bundleSHA256"]
                for v in ("rc5", "rc6")
            },
            "definition": "印刷SVGの直交線分について、2本の異なる辺の双方の線分で端から0.001 CSS pxより内側にある交点のみを数える。接続ノードを共有する2辺が別の場所で交わる場合、その場所は数える。破線の空白かどうかは幾何学的交差と別に記録した。",
            "distribution": diffs,
            "largestCase": name,
            "largestSource": case.source,
            "largestCaseCrossings": records,
            "fieldNotes": {
                "sourceSHA256": hashlib.sha256(FIELD.encode()).hexdigest(),
                "theme": "shiokaze",
                "browsers": field,
            },
        },
    )
    print(name, [(k, len(v)) for k, v in records["chromium"].items()])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dist", type=Path)
    p.add_argument("--output", type=Path, default=ROOT / "evidence/rc6")
    run(p.parse_args())
