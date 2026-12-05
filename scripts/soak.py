"""Check repeated renders, cancellations and document cleanup in one host session."""

import argparse
import time
from pathlib import Path

from browser_env import (
    bundle_hashes,
    DIFFERENCES,
    FIELD,
    ROOT,
    browser_session,
    clean_consumer,
    write_json,
)

BATCH = """async ({start,count,field,allow})=>{
  const kinds=['print','mermaid','beautiful'];
  for (let i=start;i<start+count;i++) {
    const theme=Zugumi.builtinThemes[['sumikei','shoseki','chohyo'][Math.floor(i/3)%3]];
    const paper=Zugumi.paperPreset(i%2?'A4':'A5');
    const common={source:field,engine:kinds[i%3],mermaid,paper,theme,
      availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP'],
      mode:'view',allowOverflow:true,allowThemeDifferences:allow};
    if (i%5===0) {
      const ctl=new AbortController();
      const pending=Zugumi.renderDiagram({...common,signal:ctl.signal});ctl.abort();
      const cancelled=await pending;
      if(cancelled.ok||!cancelled.diagnostics.some(d=>d.code==='aborted')) throw new Error('missed cancellation');
    }
    const r=await Zugumi.renderDiagram(common);
    if (!r.ok||r.engine!==common.engine||r.source!==field||!r.svg.includes('配布部数を記録する')) throw new Error(JSON.stringify(r.diagnostics));
  }
  return {elements:document.body.querySelectorAll('*').length,fonts:document.fonts.size};
}"""


def inspect(rounds, step, target, strict, browser):
    samples = []
    with (
        browser_session(strict=strict, engine=browser) as (ctx, meta, net),
        clean_consumer(ctx) as page,
    ):
        cdp = ctx.new_cdp_session(page) if browser == "chromium" else None

        def snapshot():
            if cdp is None:
                return {}
            cdp.send("HeapProfiler.collectGarbage")
            dom = cdp.send("Memory.getDOMCounters")
            heap = cdp.send("Runtime.getHeapUsage")
            return {
                "DOMNodes": dom["nodes"],
                "documents": dom["documents"],
                "listeners": dom["jsEventListeners"],
                "usedHeapBytes": heap["usedSize"],
            }

        def batch(start, n):
            return page.evaluate(
                BATCH,
                {"start": start, "count": n, "field": FIELD, "allow": DIFFERENCES},
            )

        baseline = batch(0, 12)
        samples.append({"renders": 0, **baseline, **snapshot()})
        start_time = time.monotonic()
        for i in range(0, rounds, step):
            n = min(step, rounds - i)
            state = batch(12 + i, n)
            assert state == baseline, (i, state, baseline)
            current = {"renders": i + n, **state, **snapshot()}
            samples.append(current)
            print(current, flush=True)
        assert not net, net
    write_json(
        target,
        {
            "bundleSHA256": bundle_hashes(),
            "environment": meta,
            "warmup": 12,
            "completedRenders": rounds,
            "additionalCancelled": sum(i % 5 == 0 for i in range(12, 12 + rounds)),
            "seconds": round(time.monotonic() - start_time, 2),
            "method": "One local browser page, all three engines, all builtin themes and both paper sizes. All renders checked for original source, selected engine and final label. Visible document and FontFaceSet counts checked against warmup. On Chromium the CDP heap and DOM counts after forced GC are observational.",
            "samples": samples,
            "networkRequests": net,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--rounds", type=int, default=300)
    parser.add_argument("--step", type=int, default=50)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    if args.rounds < 1 or args.step < 1:
        parser.error("positive counts required")
    out = args.out or ROOT / (
        "evidence/host-soak.json"
        if args.browser == "chromium"
        else "evidence/webkit-soak.json"
    )
    inspect(args.rounds, args.step, out, args.strict_environment, args.browser)
