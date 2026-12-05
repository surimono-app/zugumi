"""Check the actual saved cylinder rims, subprocess rails, text and arrow tips including return folds."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_coverage_manuscripts import inspect_result
from proof_branch_alignment import font_assets
from theme_gallery import standalone_svg


def manuscript(direction, fold):
    if not fold:
        return f"""flowchart {direction}
  desk["窓口"] --> ledger[("受注台帳の照会<br/>版ごとの明細")]
  web["受付API"] --> ledger
  ledger --> close[["帳票を確定"]]
  ledger --> orders["予約一覧"]
"""
    lines = [f"flowchart {direction}"]
    for i in range(12):
        symbol = (
            f'[("保存台帳 {i + 1}<br/>取引明細")]'
            if i % 2
            else f'[["日次処理 {i + 1}"]]'
        )
        lines.append(f"N{i}{symbol}")
        if i:
            lines.append(f"N{i - 1} --> N{i}")
    return "\n".join(lines)


INSPECT = """({svg,expected})=>{
  const host=document.createElement('section');host.innerHTML=svg;document.body.append(host);
  try{
    const root=host.querySelector('svg'),nodes=new Map(),result={cylinders:0,subroutines:0,verifiedTips:0,verifiedLines:0};
    const physical=root.getBoundingClientRect();
    if(Math.abs(physical.width*.75-expected.widthPt)>.04||Math.abs(physical.height*.75-expected.heightPt)>.04)
      throw Error('Saved physical extent differs');
    for(const el of root.querySelectorAll('[data-node]')){
      const shape=el.querySelector('[data-zg-rule=node]'),detail=el.querySelector('[data-zg-detail]');
      nodes.set(el.dataset.node,shape);
      if(!detail)continue;
      const contours=shape.getBBox(),inner=detail.getBBox(),cyl=detail.dataset.zgDetail==='cylinder';
      if(cyl){
        result.cylinders++;
        if(shape.tagName!=='path'||!shape.getAttribute('d').includes(' A ')||inner.height<1||Math.abs(inner.width-contours.width)>.002)
          throw Error('Missing cylinder cap');
      }else{
        result.subroutines++;
        if(shape.tagName!=='rect'||Math.abs(inner.height-contours.height)>.002||inner.width>=contours.width)
          throw Error('Missing subprocess rails '+JSON.stringify(Object.fromEntries(['width','height'].map(k=>[k,[inner[k],contours[k]]]))));
      }
      for(const line of el.querySelectorAll('tspan')){
        const b=line.getBBox();
        if (cyl ? b.y<inner.y+inner.height-0.15 || b.y+b.height>contours.y+contours.height-inner.height+0.15 :
                   b.x<inner.x-0.15 || b.x+b.width>inner.x+inner.width+0.15)
          throw Error('Internal rule overlaps label '+line.textContent);
        result.verifiedLines++;
      }
    }
    for(const edge of root.querySelectorAll('[data-start][data-end]')){
      const line=edge.querySelector('path[data-zg-rule=edge]');
      for(const [id,l] of [[edge.dataset.start,0],[edge.dataset.end,line.getTotalLength()]]){
        const node=nodes.get(id),p=line.getPointAtLength(l);
        if(!node.isPointInStroke(p))throw Error('Disconnected tip '+id+' '+p.x+','+p.y);
        result.verifiedTips++;
      }
    }
    if(!result.cylinders||!result.subroutines||!result.verifiedTips)throw Error('Missing symbols or connections');
    return result;
  }finally{host.remove()}
}"""


def collect(args):
    manifest = json.loads((ROOT / "fixtures/coverage/manifest.json").read_text())
    original = next(c for c in manifest["cases"] if c["id"] == "cylinder-store")
    fixture = (ROOT / "fixtures/coverage/cylinder-store.mmd").read_text()
    rows = []
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, env, network),
        clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page,
    ):
        for size in ("A4", "A5"):
            result = render(page, fixture, paper=size, mode="proof")
            spec, _ = inspect_result(
                page, original, result, fixture, "sumikei", False, None, paper=size
            )
            assert spec["status"] == "fit"
            for direction in ("TB", "BT", "LR", "RL"):
                for fold in (False, True):
                    source = manuscript(direction, fold)
                    opts = (
                        {
                            "paperFold": "branches",
                            "paperFoldStyle": "return",
                            "paperFoldLanes": 3,
                        }
                        if fold
                        else {"paperFold": "off"}
                    )
                    r = render(page, source, paper=size, mode="proof", **opts)
                    assert (
                        r["ok"]
                        and r["fits"]
                        and r["source"] == source
                        and not r["diagnostics"]
                    ), (direction, size, r["diagnostics"])
                    chart = r["layout"]
                    if fold:
                        assert (
                            chart["fold"]["lanes"] == 3
                            and chart["fold"]["style"] == "return"
                        )
                    record = page.evaluate(
                        INSPECT, {"svg": r["svg"], "expected": r["placement"]["after"]}
                    )
                    assert record["verifiedTips"] == 2 * len(chart["edges"])
                    rows.append(
                        {
                            "direction": direction,
                            "paper": size,
                            "fold": chart.get("fold"),
                            **record,
                        }
                    )
                    if (
                        direction == "TB"
                        and size == "A5"
                        and not fold
                        and args.browser == "chromium"
                    ):
                        (args.output / "ledger-process.mmd").write_text(source)
                        (args.output / "ledger-process-A5.svg").write_text(
                            standalone_svg(r["svg"], font_assets(r["svg"]))[0]
                        )
        assert not network
    write_json(
        args.output / (args.browser + ".json"),
        {
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "browser": env[args.browser],
            "manuscripts": rows,
            "externalRequests": network,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=["chromium", "webkit"])
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc12/symbols")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    collect(args)
