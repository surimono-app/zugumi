"""Compare labels and relationship endpoints in independent Mermaid and printed SVGs."""

import argparse
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import documents

INSPECT = r"""async ({source, id, type}) => {
  const key = 'raw' + id.replace(/[^A-Za-z0-9]/g,'');
  mermaid.initialize(Zugumi.standardDiagramConfig('Noto Serif CJK JP'));
  const official = await mermaid.render(key,source);
  const r = await Zugumi.renderDiagram({source,engine:'print',mode:'view',paper:Zugumi.paperPreset('A5'),
    theme:Zugumi.builtinThemes.sumikei,mermaid,allowOverflow:true,allowFontFallback:true,
    allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt']});
  if (!r.ok) return {ok:false,diagnostics:r.diagnostics};
  const compare = (markup, raw) => {
    const tray=document.createElement('div');document.body.append(tray);
    tray.append(document.importNode(new DOMParser().parseFromString(markup,'image/svg+xml').documentElement,true));
    try {
      const svg=tray.firstElementChild;
      const clean=t=>t.replace(/\s+/gu,'');
      const labels=[...svg.querySelectorAll('text')].filter(el=>!el.closest('defs,marker,.tick') &&
        getComputedStyle(el).display!=='none' && getComputedStyle(el).visibility!=='hidden')
        .map(n=>clean(n.textContent)).filter(Boolean).sort();
      // Gantt ticks are regenerated for the chosen paper width, independently of data.
      const stripTick=text=>type!=='gantt'||!/^\d\d\/\d\d$/.test(text);
      const marker=(el,dir)=>{
        const value=el.getAttribute('marker-'+dir)||getComputedStyle(el).getPropertyValue('marker-'+dir);
        if(!value||value==='none')return '';
        const ref=value.match(/#([^)'"]+)/)?.[1];
        const target=ref&&[...svg.querySelectorAll('marker')].find(x=>x.id===ref);
        if(!target)throw Error('Unresolved '+dir+' marker in '+id);
        return [...target.querySelectorAll('path,circle,ellipse,rect,polygon,polyline,line')].map(x=>{
          const attrs=['d','points','x','y','r','rx','ry','x1','y1','x2','y2','cx','cy','width','height'];
          return [x.localName,...attrs.map(k=>x.getAttribute(k)||'')].join(',');
        }).join('/');
      };
      const paths=[...svg.querySelectorAll('path,line,polyline,polygon')].filter(el=>!el.closest('defs,marker,symbol,clipPath'));
      const links=paths.flatMap(el=>{
        const start=marker(el,'start'), end=marker(el,'end');
        if(!start&&!end&&!el.hasAttribute('data-edge')&&!el.matches('.messageLine0,.messageLine1'))return [];
        const dash=getComputedStyle(el).strokeDasharray;
        const signature=[el.getAttribute('data-from')||'',el.getAttribute('data-to')||'',
          start,end,!!dash&&dash!=='none'&&parseFloat(dash)>0];
        return [JSON.stringify(signature)];
      }).sort();
      // Timeline guides depend on orientation. The authors' relationship is
      // the ordered assignment of events to periods, rather than the number
      // of segments used to draw the horizontal or vertical guide.
      const periods=[];
      if(type==='timeline'){
        for(const g of svg.querySelectorAll('g.taskWrapper,g.eventWrapper')){
          const text=clean([...g.querySelectorAll('text')].map(el=>el.textContent).join(''));
          if(g.classList.contains('taskWrapper'))periods.push([text]);
          else if(periods.length)periods.at(-1).push(text);
        }
      }
      return {labels:labels.filter(stripTick),links,periods};
    } finally {tray.remove();}
  };
  const a=compare(official.svg,true), b=compare(r.svg,false);
  function difference(first,second){
    const pool=[...second],result=[];for(const item of first){const i=pool.indexOf(item);if(i>=0)pool.splice(i,1);else result.push(item)}
    return result;
  }
  const timeline=type==='timeline';
  if(timeline && (a.periods.length===0 || JSON.stringify(a.periods)!==JSON.stringify(b.periods))) throw Error('Changed timeline event association: '+id+' '+JSON.stringify([a.periods,b.periods]));
  return {ok:true,labels:a.labels.length,links:timeline?0:a.links.length,
    ...(timeline?{periods:b.periods,guideArrows:{standard:a.links.length,print:b.links.length}}:{}),
    missingText:difference(a.labels,b.labels),extraText:difference(b.labels,a.labels),
    missingLinks:timeline?[]:difference(a.links,b.links),extraLinks:timeline?[]:difference(b.links,a.links)};
}"""


def run(engine, dist, out, ids):
    selected = [
        d
        for d in documents()
        if d["type"] != "flowchart" and (not ids or d["id"] in ids)
    ]
    rows = []
    for offset in range(0, len(selected), 6):
        with (
            browser_session(engine=engine, strict=True) as (ctx, env, net),
            clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
        ):
            for d in selected[offset : offset + 6]:
                row = page.evaluate(
                    INSPECT,
                    dict(
                        source=(ROOT / d["path"]).read_text(),
                        id=d["id"],
                        type=d["type"],
                    ),
                )
                rows.append({"id": d["id"], "type": d["type"], **row})
            assert not net, net
    write_json(
        out,
        {
            "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "browser": env,
            "cases": rows,
        },
    )
    for r in rows:
        problems = {
            k: len(r.get(k, []))
            for k in ("missingText", "extraText", "missingLinks", "extraLinks")
            if r.get(k)
        }
        if not r["ok"] or problems:
            print(r["id"], r.get("diagnostics", problems))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", default="chromium", choices=("chromium", "webkit"))
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", action="append")
    a = p.parse_args()
    run(a.browser, a.dist, a.out, a.only)
