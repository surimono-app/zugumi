"""Check C4 deployment containment and the endpoint/order of each live relation on both paper sizes."""

import argparse
import base64
import json
import sys
from hashlib import sha256
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import RENDER

# C4 boundaries and their contents are siblings in the SVG. Check the physical
# boxes in display coordinates, including the nested deployment node.
CONTENTS = {
    "C4Container": {"受注システム": ["注文受付", "注文台帳"]},
    "C4Component": {"注文API": ["受付処理", "金額計算", "注文保存"]},
    "C4Dynamic": {},
    "C4Deployment": {
        "店舗内": ["店頭端末"],
        "店頭端末": ["精算画面"],
        "本部": ["売上集計"],
    },
}
EDGES = {
    "C4Container": [
        ["店舗画面", "注文受付", "注文を送信"],
        ["注文受付", "注文台帳", "受注を記録"],
    ],
    "C4Component": [
        ["受付処理", "金額計算", "合計を依頼"],
        ["金額計算", "注文保存", "金額を渡す"],
    ],
    "C4Dynamic": [
        ["店舗画面", "請求API", "1: 請求を照会"],
        ["請求API", "請求台帳", "2: 残高を取得"],
    ],
    "C4Deployment": [["精算画面", "売上集計", "売上を送信"]],
}
INSPECT = """({svg, expected, relations})=>{
  const host=document.createElement('section');document.body.append(host);host.innerHTML=svg;
  try{
    const root=host.querySelector("svg"), boxes=new Map(), edges=[];
    for(const el of root.querySelectorAll(".c4-shape")) boxes.set(el.querySelector(".c4-name").textContent.trim(),el.querySelector(".label-container").getBoundingClientRect());
    const leaves = Object.keys(expected);
    const headingBands=[];
    for(const name of leaves) {
      const label=[...root.querySelectorAll('text')].find(e=>e.textContent.trim()===name);
      const rect=label?.parentNode.querySelector(':scope>rect');
      if(!rect) throw Error('Missing boundary '+name);
      boxes.set(name,rect.getBoundingClientRect());
      headingBands.push({parent:name,labels:[...rect.parentNode.querySelectorAll(':scope > text')]});
    }
    function contains(outer,child){return child.left>=outer.left-1 && child.right<=outer.right+1 && child.top>=outer.top-1 && child.bottom<=outer.bottom+1}
    for(const [parent,items] of Object.entries(expected)) for(const id of items)
        if(!boxes.has(id)||!contains(boxes.get(parent),boxes.get(id)))throw Error(parent+' does not contain '+id);
    const ink=[...root.querySelectorAll("line[marker-end],path[marker-end]")].filter(p=>!p.closest("defs")&&p.getAttribute("marker-end")!=="none");
    if(ink.length!==relations.length)throw Error('Wrong number of directed relations '+ink.length);
    const point=(p,f)=>{let q=p.getPointAtLength(f*p.getTotalLength());return q.matrixTransform(p.getScreenCTM())};
    const distance=(pt,b)=>Math.hypot(Math.max(b.left-pt.x,pt.x-b.right,0),Math.max(b.top-pt.y,pt.y-b.bottom,0));
    const nodes=[...boxes.keys()].filter(n=>!leaves.includes(n));
    for (const [i,line] of ink.entries()) {
      const [a,b,label]=relations[i], origin=point(line,0), target=point(line,1);
      const nearest=p=>[...nodes].sort((u,v)=>distance(p,boxes.get(u))-distance(p,boxes.get(v)))[0];
      if (nearest(origin)!==a||nearest(target)!==b)throw Error('Directed ends of '+label+' do not match');
      const title=line.nextElementSibling;
      if(title?.textContent?.trim()!==label)throw Error('Edge label mismatch: '+label+' / '+title?.textContent);
      edges.push([a,b,label]);
    }
    const shaftSamples=ink.flatMap(line=>{
      const length=line.getTotalLength(),count=Math.ceil(length);
      return Array.from({length:count+1},(_,i)=>point(line,i/count));
    });
    const checkedHeadings=headingBands.flatMap(({parent,labels})=>labels.map(el=>{
      const b=el.getBoundingClientRect();
      const clearance=Math.min(...expected[parent].map(id=>boxes.get(id).top-b.bottom));
      const crossing=shaftSamples.some(p=>p.x>b.left-.5 && p.x<b.right+.5 && p.y>b.top-.5 && p.y<b.bottom+.5);
      if(clearance<1 || crossing)throw Error(parent+' boundary label collides: '+el.textContent);
      return {label:el.textContent,childClearancePx:Math.round(clearance*100)/100};
    }));
    return {boundaries:expected,relations:edges,checkedHeadings};
  }finally{host.remove()}
}"""


def capture_levels(ctx, figures, destination):
    cards = []
    for title, kind, svg in figures:
        image = base64.b64encode(svg.encode()).decode()
        cards.append(
            f"<article><h2>{escape(title)}</h2><small>{kind}</small>"
            f'<img alt="{escape(title)}" src="data:image/svg+xml;base64,{image}"></article>'
        )
    sheet = ctx.new_page()
    sheet.set_content(
        """<!doctype html><html lang="ja"><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;background:#f2f3ec;color:#283b32;font-family:"Noto Sans CJK JP",sans-serif}
main{width:864px;padding:22px}h1{margin:0 0 14px;font:600 24px "Noto Serif CJK JP"}
section{display:grid;grid-template-columns:1fr 1fr;gap:12px}
article{display:flex;align-items:center;flex-direction:column;background:white;border-top:2px solid #4d6355;padding:15px}
h2{margin:0;font-size:16px;font-weight:600}small{font:12px monospace;color:#516958;line-height:2}
img{display:block;max-width:100%;max-height:566px;width:auto;height:auto;margin:auto}</style>
<main><h1>A5本文で読むC4の4図種</h1><section>"""
        + "".join(cards)
        + "</section></main></html>"
    )
    sheet.evaluate(
        "async()=>{await Promise.all([...document.images].map(i=>i.decode()));await document.fonts.ready}"
    )
    sheet.locator("main").screenshot(path=destination)
    sheet.close()


def collect(args):
    folder = ROOT / "fixtures/architecture-levels"
    output = {}
    figures = []
    with (
        browser_session(strict=True, engine=args.browser) as (ctx, env, network),
        clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page,
    ):
        for entry in json.loads((folder / "manifest.json").read_text())["cases"]:
            source = (folder / (entry["id"] + ".mmd")).read_text()
            records = {}
            for size in ("A4", "A5"):
                r = page.evaluate(
                    RENDER,
                    {
                        "source": source,
                        "paper": size,
                        "anchors": entry["labels"],
                        "artwork": True,
                        "mode": "proof",
                    },
                )
                assert r["ok"] and r["sourcePreserved"] and r["fits"], (
                    entry["id"],
                    size,
                    r.get("diagnostics"),
                )
                assert not (
                    r["missing"] or r["outside"] or r["broken"] or r["diagnostics"]
                ), (entry["id"], size, r)
                assert r["profile"]["overlappingLabels"] == 0 and r["minPt"] >= 7.5
                svg = r.pop("svg")
                if size == "A5" and args.browser == "webkit":
                    figures.append((entry["title"], entry["type"], svg))
                records[size] = {
                    **r,
                    **page.evaluate(
                        INSPECT,
                        {
                            "svg": svg,
                            "expected": CONTENTS[entry["type"]],
                            "relations": EDGES[entry["type"]],
                        },
                    ),
                }
            output[entry["id"]] = records
        if figures:
            args.output.mkdir(exist_ok=True, parents=True)
            capture_levels(ctx, figures, args.output / "c4-levels-A5.png")
        assert not network
    write_json(
        args.output / (args.browser + ".json"),
        {
            "browser": env[args.browser],
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "cases": output,
            "externalRequests": network,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=("chromium", "webkit"))
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc12/c4")
    collect(parser.parse_args())
