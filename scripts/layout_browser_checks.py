"""Regression checks on the public print-engine output in an offline consumer."""

from xml.etree import ElementTree as ET

from browser_env import render

NS = "{http://www.w3.org/2000/svg}"


def check_print_details(page, check):
    def drawing(source, **kwargs):
        result = render(page, source, engine="print", **kwargs)
        assert result["ok"], result.get("diagnostics")
        return result, ET.fromstring(result["svg"])

    def entity_lines():
        source = 'flowchart TD\n a["AT&amp;T<br/><br>記事"] -->|#60;| b["#35;1、#quot;引用#quot;"]'
        result, svg = drawing(source)
        nodes = {n.get("data-node"): n for n in svg.iter() if n.get("data-node")}

        def lines(node):
            return [t.text or "" for t in node.iter(NS + "tspan")]

        assert lines(nodes["a"]) == ["AT&T", "", "記事"], lines(nodes["a"])
        assert lines(nodes["b"]) == ['#1、"引用"']
        assert result["layout"]["edges"][0]["label"]["lines"] == ["<"]
        assert "ﬂ°" not in result["svg"]
        return {"first": lines(nodes["a"]), "second": lines(nodes["b"]), "edge": "<"}

    check("公式の文字参照と明示空行を、計測値と最終tspanの双方で保持", entity_lines)

    def parallel():
        result, svg = drawing(
            "flowchart TD\n a[作成] -->|通常| b[着手]\n a -.->|任意| b"
        )
        edges = result["layout"]["edges"]
        assert [e["label"]["lines"] for e in edges] == [["通常"], ["任意"]]
        assert [e["stroke"] for e in edges] == ["normal", "dotted"]
        assert edges[0]["points"][-1] != edges[1]["points"][-1]
        assert (
            sum(1 for p in svg.iter(NS + "path") if p.get("data-zg-rule") == "edge")
            == 2
        )

    check("同じ二つのノードを結ぶ実線と破線で条件・経路・矢頭を分離", parallel)

    def ends():
        theme = {
            "schemaVersion": 1,
            "id": "proof-end",
            "version": "1",
            "colors": {"accent": "#963245"},
            "requiredProperties": ["colors.accent"],
        }
        source = (
            "flowchart LR\n a(受付) o--o b([処理])\n b x--x c((完了))\n c --> d[出稿]"
        )
        result, svg = drawing(source, theme=theme)
        edges = result["layout"]["edges"]
        assert [(e["arrowStart"], e["arrowEnd"]) for e in edges] == [
            ("arrow_circle", "arrow_circle"),
            ("arrow_cross", "arrow_cross"),
            ("none", "arrow_point"),
        ]
        marker_colors = []
        for m in svg.iter(NS + "marker"):
            if "zugumi" not in m.get("id", "") and not any(
                "150, 50, 69" in st for child in list(m) for st in child.attrib.values()
            ):
                continue
            for shape in list(m):
                marker_colors.extend(
                    [v for k, v in shape.attrib.items() if k in ["fill", "stroke"]]
                )
        accent = [v for v in marker_colors if v in ["#963245", "rgb(150, 50, 69)"]]
        assert len(accent) >= 3, marker_colors
        assert next(n for n in result["layout"]["nodes"] if n["id"] == "c")["label"][
            "lines"
        ] == ["完了"]
        return {"accentShapes": len(accent), "endTypes": [e["arrowEnd"] for e in edges]}

    check("丸端・交差端・矢頭を区別し、三種すべてに必須の強調色を適用", ends)

    def nested():
        source = """flowchart TB
subgraph container[記録]
direction LR
subgraph part[入力]
direction BT
g[受領] --> h[検査]
end
i(保管) --> j[照合]
h --> i
end
start([開始]) --> h
j --> finish((完了))"""
        result, _ = drawing(source)
        chart = result["layout"]
        nodes = {n["id"]: n for n in chart["nodes"]}
        groups = {n["id"]: n for n in chart["groups"]}
        assert groups["part"]["parent"] == "container"
        assert nodes["h"]["y"] < nodes["g"]["y"] and nodes["i"]["x"] < nodes["j"]["x"]
        assert nodes["start"]["y"] < nodes["finish"]["y"]

    check("入れ子のグループ、局所的なBTとLR、外部接続の向きを保持", nested)

    def glyphs(source=None, min_rows=15, min_points=100):
        result = render(page, source) if source else render(page)
        assert result["ok"], result.get("diagnostics")
        details = page.evaluate(
            """async markup=>{
          const host=document.createElement('div');document.body.append(host);
          try{
            const shadow=host.attachShadow({mode:'open'});
            shadow.innerHTML=markup;await document.fonts.ready;
            const svg=shadow.querySelector('svg');const faults=[];
            let rows=0;
            for(const n of svg.querySelectorAll('[data-node]')){
              const shape=n.querySelector('[data-zg-rule=node]');
              for(const t of n.querySelectorAll('tspan')){
                if(!t.textContent)continue;rows++;
                const b=t.getBBox();
                for(const x of [b.x,b.x+b.width])for(const y of [b.y,b.y+b.height]){
                   if(!shape.isPointInFill(new DOMPoint(x,y)))faults.push(n.dataset.node);
                }
              }
            }
            const captions=[...svg.querySelectorAll('[data-edge-label]')].map(g=>({id:g.getAttribute('data-edge-label'),box:g.querySelector('text').getBBox()}));
            let samplePoints=0;
            for(const g of svg.querySelectorAll('g[data-edge]')){
              const path=g.querySelector('path');const len=path.getTotalLength();
              for(let d=0;d<=len;d+=.5){
                const pt=path.getPointAtLength(d);samplePoints++;
                for(const {id,box} of captions){
                  if(id===g.getAttribute('data-edge'))continue;
                  if(pt.x>box.x && pt.x<box.x+box.width && pt.y>box.y && pt.y<box.y+box.height)faults.push(id);
                }
              }
            }
            return {rows,samplePoints,faults:[...new Set(faults)]};
          }finally{host.remove();}
        }""",
            result["svg"],
        )
        assert not details["faults"], details
        assert details["samplePoints"] > min_points and details["rows"] >= min_rows, (
            details
        )
        return details

    check("出力SVGの実測文字枠が各形状内に収まり、他の辺ラベルを線が貫かない", glyphs)
    check(
        "5行のスタジアム形で、最初と最後の文字列も円弧の内側に収まる",
        lambda: glyphs(
            'flowchart TD\n A(["処理開始<br/>受付終了<br/>引渡完了<br/>記録完了<br/>保管完了"]) --> B(["受付完了"])',
            6,
            10,
        ),
    )

    def mixed_case_style():
        # Register an installed Japanese face under a literal name that requires CSS quoting.
        page.evaluate("""async()=>{const f=new FontFace('A.B Font','local("Noto Sans CJK JP")');document.fonts.add(await f.load())}""")
        face = "A.B Font"
        theme = {"schemaVersion": 1, "id": "font-style", "version": "1.0.0", "fonts": dict.fromkeys(["node", "edge", "group"], [face])}
        result, svg = drawing(
            "flowchart TD\nA[受付] --> B[送信]\nstyle A FILL:Red,StRoKe:#000", theme=theme, availableFonts=[face]
        )
        paint = next(n for n in result["layout"]["nodes"] if n["id"] == "A")["paint"]
        assert paint["fill"] == "#ff0000" and paint["stroke"] == "#000000", paint
        shape = svg.find(".//*[@data-node='A']/*[@data-zg-rule='node']")
        assert shape is not None
        assert shape.get("fill") in ("red", "#ff0000", "rgb(255, 0, 0)"), shape.attrib
        assert any(t.get("font-family", "").strip("'\"") == face for t in svg.iter() if t.tag in (NS+"text", NS+"tspan"))

    check("大文字混在のCSSプロパティと引用が必要な書体名を実際のSVGに残す", mixed_case_style)
