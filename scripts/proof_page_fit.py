"""Capture A5 sheets before/after with measurements from their published SVGs."""
import argparse
import base64
import json
from html import escape
from pathlib import Path
from zipfile import ZipFile

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from inspect_page_fit import ARCHIVE, CATALOG
from theme_gallery import standalone_svg

CASES = ["long-framed-sections-RL-28", "long-review-loops-TB-20", "long-parallel-review-LR-20", "fold-nested-RL"]
STYLE = """*{box-sizing:border-box}html,body{margin:0;background:#f2f3ee;color:#1d322c;font-family:'Noto Sans CJK JP',sans-serif}main{width:1120px;padding:28px 36px 32px;margin:auto}h1{font:600 29px 'Noto Serif CJK JP';margin:0 0 7px}p{font-size:15px;margin:2px 0 15px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px}.sample{border-top:3px solid #284b3a;padding-top:9px}h2{font-size:20px;margin:0}.measure{font-size:15px;margin:3px 0 10px}.paper{width:100%;aspect-ratio:148/210;background:white;border:1px solid #c1c8c1;position:relative}.body{position:absolute;left:10.135%;top:7.143%;width:79.73%;height:85.714%;border:1px dashed #d3d9d4;text-align:center}.body img{display:block;margin:0 auto}footer{position:absolute;right:10%;bottom:2%;color:#647367;font-size:11px}"""

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--previous-dist",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--dist",type=Path,default=ROOT/"dist");args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    records={}; docs={v["id"]:v for v in json.loads(CATALOG.read_text())}
    with ZipFile(ARCHIVE) as archive, browser_session(dpr=1,viewport={"width":1140,"height":1100}) as (ctx,_,network):
        for name,dist in [("previous",args.previous_dist),("current",args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as consumer:
                consumer.add_script_tag(url=(ROOT/"comparison/font-data.js").as_uri());assets=consumer.evaluate("ZugumiPreviewFontData")
                for key in CASES:
                    doc=docs[key];source=archive.read(doc['file'].removeprefix('manuscripts/')).decode()
                    for paper,width,height in [("A4",180,267),("A5",118,180)]:
                        options={"paperFoldLanes":4} if key==CASES[0] else {}
                        r=render(consumer,source,paper=paper,theme=doc["theme"],paperFold="branches" if key==CASES[0] else "auto",**options,paperFoldStyle="return",mode="view",allowOverflow=True)
                        assert r["ok"],r["diagnostics"]
                        w,h=[r["placement"]["after"][k]*25.4/72 for k in ("widthPt","heightPt")]
                        scale=min(1,width/w,height/h)
                        body=min(t["sizePt"] for t in r["appearance"]["text"] if t["role"]=="node")
                        svg,_=standalone_svg(r["svg"],assets)
                        (args.output/f"{key}-{paper}-{name}.svg").write_text(svg)
                        records.setdefault(key,{}).setdefault(paper,{})[name]=dict(width=w,height=h,scale=scale,bodyPt=body,fold=r["layout"].get("fold"),fit=r["layout"].get("printFit"))
        page=ctx.new_page()
        for key in CASES:
            for paper,sheetw,sheeth,width,height in [("A4",210,297,180,267),("A5",148,210,118,180)]:
                panels=[]
                for name,label in [("previous","RC9"),("current","RC10")]:
                    v=records[key][paper][name]
                    svg=args.output/f"{key}-{paper}-{name}.svg"
                    uri="data:image/svg+xml;base64,"+base64.b64encode(svg.read_bytes()).decode("ascii")
                    pct=v["width"]*v["scale"]*100/width
                    panels.append(f'<section class="sample"><h2>{label}</h2><p class="measure">全体 {100*v["scale"]:.1f}%　本文文字 {v["bodyPt"]*v["scale"]:.2f} pt</p><div class="paper"><div class="body"><img src="{uri}" style="width:{pct:.6f}%"></div><footer>{paper}</footer></div></section>')
                css=STYLE+f".paper{{aspect-ratio:{sheetw}/{sheeth}}}.body{{left:{1500/sheetw:.6f}%;top:{1500/sheeth:.6f}%;width:{100*width/sheetw:.6f}%;height:{100*height/sheeth:.6f}%}}"
                page.set_content(f'<meta charset="utf-8"><style>{css}</style><main><h1>{escape(docs[key]["name"])}</h1><p>{paper}の同じ本文欄に全体を表示。点線は本文{width} × {height} mmの境界です。</p><div class="pair">{"".join(panels)}</div></main>')
                page.evaluate("Promise.all([...document.images].map(i=>i.decode()))")
                page.evaluate("document.fonts.ready")
                page.locator("main").screenshot(path=args.output/f"{key}-{paper}.png")
        assert not network,network
    write_json(args.output/"measurements.json",records)

if __name__=="__main__":
    main()
