"""Prove that cyclic print layouts survive the public API and standalone SVG."""
import argparse
import hashlib
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, bundle_hashes, clean_consumer, render, write_json

NS = "{http://www.w3.org/2000/svg}"
OUTPUT = ROOT / "evidence/rc3"

# These edges describe the author's source, independently of the layout output.
CASES = [
    ("proof-loop", (ROOT / "fixtures/corpus/proof-loop.mmd").read_text(),
     [("a", "b", ""), ("b", "a", "差し戻す"), ("b", "c", "確認済み"),
      ("c", "c", "再読"), ("c", "d", "校了")], {"a":"desk","b":"desk"}),
    ("grid-cross", """flowchart TB
    n1[原稿]
    n2[原稿]
    n6[原稿]
    n3 ==> n4
    n4 --> n3
    n4 --> n4""", [("n3","n4",""),("n4","n3",""),("n4","n4","")], {}),
    ("parallel", """flowchart TB
    a[受付] --> b{判定}
    b -->|再審| a
    b -.->|再採取| a
    b --> c(完了)""",
     [("a", "b", ""), ("b", "a", "再審"), ("b", "a", "再採取"), ("b", "c", "")], {}),
    ("self", """flowchart LR
    a([原稿]) o--o|確認| a
    a x--x|再読| a""",
     [("a", "a", "確認"), ("a", "a", "再読")], {}),
    ("dense", """flowchart TB
    a[起案] --> b[編集]
    b --> c[照合]
    c --> d{校正}
    c -.->|再照合| a
    d -.->|差し戻す| a
    d -->|保留| c
    d -->|再読| d""",
     [("a","b",""),("b","c",""),("c","d",""),("c","a","再照合"),
      ("d","a","差し戻す"),("d","c","保留"),("d","d","再読")], {}),
    ("long", """flowchart LR
    a[原案] --> b[推敲]
    b --> c[納品]
    a -->|著者に原稿をもう一度確認する| a
    b -.->|編集者が用語と表記を照合する| b""",
     [("a","b",""),("b","c",""),("a","a","著者に原稿をもう一度確認する"),
      ("b","b","編集者が用語と表記を照合する")], {}),
    ("groups", """flowchart LR
    subgraph draft[編集部]
    direction TB
    a[執筆] --> b[推敲]
    b -.->|修正| a
    end
    subgraph proof[校閲部]
    direction BT
    c[組版] --> d[校閲]
    d -.->|訂正| c
    end
    b --> c
    d -.->|再入稿| a""",
     [("a", "b", ""), ("b", "a", "修正"), ("c", "d", ""), ("d", "c", "訂正"),
      ("b", "c", ""), ("d", "a", "再入稿")],
     {"a": "draft", "b": "draft", "c": "proof", "d": "proof"}),
]
CYCLE = (ROOT / "fixtures/corpus/cycle.mmd").read_text()
for direction in ("TB", "BT", "LR", "RL"):
    CASES.append((f"cycle-{direction}", CYCLE.replace("flowchart TD", f"flowchart {direction}"),
                  [("a", "b", ""), ("b", "a", "差し戻す"), ("b", "c", "確定")], {}))


DOTTED = {
    "proof-loop": {1}, "parallel": {2}, "groups": {1,3,5}, "long": {3}, "dense": {3,4},
}


def verify(case, source, result, expected, parents):
    assert result["ok"] and result["fits"] and result["engine"] == "print", result.get("diagnostics")
    assert result["source"] == source
    chart = result["layout"]
    svg = ET.fromstring(result["svg"])
    drawn = {g.attrib["data-edge"]: g for g in svg.iter(NS + "g") if "data-edge" in g.attrib}
    captions = {g.attrib["data-edge-label"]: "".join(g.itertext()).strip()
                for g in svg.iter(NS + "g") if "data-edge-label" in g.attrib}
    expected_nodes = {node for start, end, _ in expected for node in (start, end)}
    if case == "grid-cross":
        expected_nodes.update(("n1", "n2", "n6"))
    assert {n["id"] for n in chart["nodes"]} == expected_nodes
    assert {g.get("data-node") for g in svg.iter(NS + "g") if g.get("data-node")} == expected_nodes
    actual_parents = {n["id"]: n["parent"] for n in chart["nodes"] if n.get("parent")}
    assert actual_parents == parents, (actual_parents, parents, source)
    assert len(drawn) == len(chart["edges"]) == len(expected)
    markers = {m.get("id"): m for m in svg.iter(NS + "marker")}
    actual = []
    dotted = {1} if case.startswith("cycle-") else DOTTED.get(case, set())
    for index, edge in enumerate(chart["edges"]):
        element = drawn[edge["id"]]
        assert [element.get("data-start"), element.get("data-end")] == [edge["start"], edge["end"]]
        label = "".join(edge.get("label", {}).get("lines", []))
        assert captions.get(edge["id"], "") == label
        path = element.find(NS + "path")
        assert path is not None
        # Inspect the saved ink path as well as the named model endpoints.
        # Nonadjacent closed orthogonal segments must not meet in one route.
        actual_points = [(float(x), float(y)) for x,y in re.findall(r"[ML]([-\d.]+) ([-\d.]+)", path.get("d", ""))]
        assert len(actual_points) == len(edge["points"])
        for (x,y), expected_point in zip(actual_points, edge["points"], strict=True):
            assert abs(x-expected_point["x"]) <= .00051 and abs(y-expected_point["y"]) <= .00051
        lines = list(zip(actual_points, actual_points[1:]))
        for i, start_line in enumerate(lines):
            for end_line in lines[i+2:]:
                separate = any(max(p[axis] for p in start_line)<min(p[axis] for p in end_line) or
                               max(p[axis] for p in end_line)<min(p[axis] for p in start_line) for axis in (0,1))
                assert separate, (case, edge["id"], start_line, end_line)
        for side, key in (("start", "arrowStart"), ("end", "arrowEnd")):
            url = path.get("marker-" + side)
            if edge[key] != "none":
                assert url and url.startswith("url(#") and url.endswith(")")
                marker = markers[url[5:-1]]
                shape = next(iter(marker))
                kind = ("arrow_circle" if shape.tag == NS + "circle" else
                        "arrow_point" if shape.get("d", "").endswith("Z") else "arrow_cross")
                assert kind == edge[key], (kind, edge)
            else:
                assert url in (None, "none")
        dash = path.get("stroke-dasharray")
        assert bool(dash and dash != "none") == (edge["stroke"] == "dotted") == (index in dotted)
        if case == "self":
            expected_marker = ("arrow_circle", "arrow_cross")[index]
            assert edge["arrowStart"] == edge["arrowEnd"] == expected_marker
        else:
            assert edge["arrowStart"] == "none" and edge["arrowEnd"] == "arrow_point"
        if edge["start"] == edge["end"]:
            assert len(edge["points"]) >= 4 and edge["points"][0] != edge["points"][-1]
        actual.append((edge["start"], edge["end"], label))
    assert actual == expected, (actual, expected)
    return {
        "widthPx": round(chart["width"], 3), "heightPx": round(chart["height"], 3),
        "nodes": len(chart["nodes"]), "groups": len(chart["groups"]), "edges": len(actual),
        "selfLoops": sum(a == b for a, b, _ in actual),
        "sourceSha256": hashlib.sha256(source.encode()).hexdigest(),
    }


def capture(page, drawings, path):
    page.evaluate("""items => {
      document.body.replaceChildren();
      const style = document.createElement('style');
      style.textContent = `body { margin:0; color:#18352d; background:#f3f3ed; font-family:'Noto Sans CJK JP',sans-serif; }
        main { padding:32px; width:850px; } h1 { font:600 26px 'Noto Serif CJK JP',serif; margin:0 0 20px; }
        section {background:white;border-top:2px solid #275649;padding:18px 20px;}
        h2 {font-size:16px; margin:0 0 12px;} p {font-size:12px; margin:12px 0 0; color:#42584c;}
        article {display:grid;grid-template-columns:1fr 1fr;gap:18px;} .diagram {min-height:295px;display:grid;place-items:center;} `;
      document.head.append(style);
      const main = document.createElement('main');
      const h1 = document.createElement('h1'); h1.textContent='印刷向けフローチャートの循環';
      const row = document.createElement('article'); main.append(h1,row);document.body.append(main);
      for(const item of items) {
        const section=document.createElement('section'), title=document.createElement('h2'), host=document.createElement('div'), detail=document.createElement('p');
        title.textContent=item.title;detail.textContent=item.caption;host.className='diagram';
        const root=host.attachShadow({mode:'open'});root.innerHTML=item.svg;
        const svg=root.querySelector('svg');const box=svg.viewBox.baseVal;
        const scale=Math.min(1.6,350/box.width,290/box.height);
        svg.style.cssText='max-width:none; width:'+box.width*scale+'px; height:'+box.height*scale+'px';
        section.append(title,host,detail);row.append(section);
      }
    }""", drawings)
    page.evaluate("document.fonts.ready")
    page.locator("main").screenshot(path=path, timeout=90_000)


def edge_load(page):
    # Sample one complete host request per condition. A timer, independent of
    # the render promise, also records how long the main thread cannot run it.
    records = []
    for count, mode in [(80,"proof"),(80,"view"),(500,"view"),(501,"view"),(600,"proof"),(600,"view")]:
        source = "flowchart TB\n a[照合]\n" + "\n".join(" a -->|閉路内で再確認する| a" for _ in range(count))
        record = page.evaluate("""async ({source, mode}) => {
          let peak=0, last=performance.now();
          const timer = setInterval(()=>{ const now=performance.now(); peak=Math.max(peak,now-last); last=now; },16);
          try {
            const start=performance.now();
            const result=await Zugumi.renderDiagram({source, mode, engine:'print', mermaid,
              allowOverflow:mode==='view', fallbacks:['mermaid'],theme:Zugumi.builtinThemes.sumikei,paper:Zugumi.paperPreset('A5')});
            const elapsed=performance.now()-start;
            await new Promise(resolve=>setTimeout(resolve,20));
            const svg=result.svg ? new DOMParser().parseFromString(result.svg,'image/svg+xml') : null;
            return {elapsedMs:+elapsed.toFixed(1),maxTimerGapMs:+peak.toFixed(1),ok:result.ok,
              diagnostics:result.diagnostics.map(d=>({code:d.code,path:d.path,message:d.message,engine:d.engine})),
              sourcePreserved:result.source===source,layoutEdges:result.layout?.edges.length??0,
              svgEdges:svg?.querySelectorAll('[data-edge]').length??0,svgPresent:Boolean(svg)};
          } finally { clearInterval(timer); }
        }""", {"source":source,"mode":mode})
        codes={d["code"] for d in record["diagnostics"]}
        assert record["sourcePreserved"], record
        if count>500:
            assert codes == {"source-edge-limit"} and not record["ok"] and not record["svgPresent"], record
            assert all("500本" in d["message"] and d["engine"]=="print" for d in record["diagnostics"]), record
        elif mode=="proof":
            assert codes == {"paper.overflow"} and not record["ok"] and not record["svgPresent"], record
        else:
            assert codes == {"paper.overflow"} and record["ok"] and record["layoutEdges"]==record["svgEdges"]==count, record
        records.append({"sourceEdges":count,"mode":mode,**record})
    return records


EDGE_INK_SOURCE = """flowchart RL
subgraph G0[編集部0]
direction BT
n0[原稿]
n2[原稿]
n3[原稿原稿]
n5[原稿原稿原稿]
end
subgraph G1[編集部1]
direction LR
n1[原稿原稿原稿]
end
n4[原稿原稿原稿]
n0 -.->|再読再読再読| n1
n1 -.-> n2
n2 -.-> n3
n3 -.-> n4
n4 ==>|再読再読| n5
n5 -.-> n3"""


def outer_edge_ink(page):
    """Measure visible orthogonal strokes on the saved, scaled SVG."""
    count = 0
    for finish in ("native","round","bevel"):
        result=render(page,EDGE_INK_SOURCE,"print","sumikei","A5",
                      appearance={"rulePt":1.1,"paddingPt":3,"edgeFinish":finish})
        assert result["ok"] and result["fits"], result["diagnostics"]
        root=ET.fromstring(result["svg"])
        left,top,width,height=map(float,root.get("viewBox").split())
        for edge in result["layout"]["edges"]:
            p=root.find(f".//*[@data-edge='{edge['id']}']/{NS}path")
            assert p is not None
            points=[(float(x),float(y)) for x,y in re.findall(r"[ML]([-\d.]+) ([-\d.]+)",p.get("d",""))]
            radius=float(p.get("stroke-width").removesuffix("px"))/2
            for (x,y),(xx,yy) in zip(points,points[1:]):
                if x==xx: assert left<=x-radius+.0001 and x+radius<=left+width+.0001, (edge["id"],x,radius)
                if y==yy: assert top<=y-radius+.0001 and y+radius<=top+height+.0001, (edge["id"],y,radius)
            for point,inside,key in ((points[0],points[1],"arrowStart"),(points[-1],points[-2],"arrowEnd")):
                x,y=point
                if finish=="round":
                    assert left<=x-radius+.0001 and x+radius<=left+width+.0001 and top<=y-radius+.0001 and y+radius<=top+height+.0001
                if edge[key]!="none":
                    size=result["layout"]["markerSize"]
                    dx=(inside[0]>x)-(inside[0]<x); dy=(inside[1]>y)-(inside[1]<y)
                    for u,v in ((0,0),(size,-size/2),(size,size/2)):
                        xx,yy=x+dx*u-dy*v,y+dy*u+dx*v
                        assert left-.0001<=xx<=left+width+.0001 and top-.0001<=yy<=top+height+.0001
            count+=1
    return {"sourceSha256":hashlib.sha256(EDGE_INK_SOURCE.encode()).hexdigest(),"finishedRulePt":1.1,
            "finishedHeavyPt":2.2,"edgeFinishes":["native","round","bevel"],"checkedPaths":count}


def run(engine, output=OUTPUT):
    records = []
    images = {}
    replay = {}
    refusals = []
    with browser_session(engine=engine, dpr=2) as (context, metadata, network), clean_consumer(context) as page:
        ink = outer_edge_ink(page)
        for case, source, expected, parents in CASES:
            for paper in ("A4", "A5"):
                result = render(page, source, paper=paper)
                try:
                    item = verify(case, source, result, expected, parents)
                except AssertionError as exc:
                    raise AssertionError(f"{case} / {paper}: {exc}") from exc
                records.append({"case": case, "paper": paper, **item})
                if paper == "A5" and case in ("dense", "long", "groups"):
                    replay[case] = (source, result["layout"])
                if paper == "A5" and case in ("proof-loop", "groups"):
                    images[case] = result["svg"]
        for case, (source, previous) in replay.items():
            again = render(page, source, paper="A5")
            assert again["ok"] and again["layout"] == previous, (case, again.get("diagnostics"))
        chain = [f" n{i}[工程{i}] --> n{i+1}[工程{i+1}]" for i in range(40)]
        tall = "flowchart TB\n" + "\n".join(chain) + "\n n40 -.->|再試行| n0"
        for case, text, code in [
            ("too-tall", tall, "paper.overflow"),
            ("syntax-error", "flowchart TB\n a[Edge limit exceeded.] -->", "syntax-error"),
            ("group-endpoint", "flowchart TB\n subgraph board[編集部]\n a --> b\n end\n board --> c", "unsupported-edge"),
        ]:
            result = render(page, text, paper="A5")
            codes = [d["code"] for d in result["diagnostics"]]
            assert not result["ok"] and code in codes, (case, codes)
            assert result["source"] == text and not result.get("svg")
            refusals.append({"case":case,"codes":codes})
        load = edge_load(page)
        assert not network, network
        output.mkdir(parents=True, exist_ok=True)
        capture(page, [
            {"title": "校正の差し戻しと再読", "caption": "4ノード・5辺。破線の差し戻しと自己ループを併記。", "svg": images["proof-loop"]},
            {"title": "部門内と部門間の差し戻し", "caption": "2グループ・6辺。各部門の工程と再入稿先を保持。", "svg": images["groups"]},
        ], output / f"cycles-{engine}.png")
    write_json(output / f"cycles-{engine}.json", {
        "environment": metadata, "bundles": bundle_hashes(), "networkRequests": network,
        "edgeLoad": load, "timerSample": "各条件を1回、16ms間隔のタイマーの最大呼び出し間隔を観測。ブラウザーの描画要求と原文解析を含む。",
        "paperMode": "proof", "outerEdgeInk": ink, "pixelRatio": 2, "cases": records, "identicalRepeatLayouts": sorted(replay), "refusals": refusals,
    })
    print(f"{engine}: {len(records)} cyclic print layouts, {len(replay)} deterministic replays, {len(refusals)} expected refusals, {len(load)} edge limits checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    run(args.engine, args.output)
