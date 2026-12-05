"""Pair RC18/RC19 A5 native fits, keeping first-document and warm timings separate.

Run after functional browser captures have finished. Each SDK renders a manuscript
at most four times: its first call in a fresh document, then up to three warm calls.
Host startup, asset loading, result inspection, Python IPC and file writes are not
timed. This small sample describes the observed run, not a service latency SLO.
"""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import math
import os
from pathlib import Path
from statistics import median

from browser_env import ROOT, browser_session, clean_consumer, write_json


# Every pair uses identical source bytes and the same public request. These cases
# include state identifiers, short/dense sequence captions and authored C4 offsets.
CASES = (
    ("state", "state-typography-cases", "state-identifier-description"),
    ("state", "state-typography-cases", "state-identifier-implicit"),
    ("sequence", "sequence-refinement-cases", "seq-self-six"),
    ("sequence", "sequence-typography-cases", "seq-opt-two-short"),
    ("sequence", "native-refinement-cases", "native-twelve-fragments"),
    ("sequence", "sequence-refinement-cases", "seq-notes-ten"),
    ("er", "paper-cases", "er-audit-lr-preserve"),
    ("c4", "paper-cases", "c4-author-position"),
)

# Orientation is preserved and font fallback is disabled. Optional layout
# comparisons add one candidate only to eligible state/sequence manuscripts.
CANDIDATE_CAPS = {
    "before": {"state": 4, "sequence": 4, "er": 4, "c4": 3},
    "after": {"state": 4, "sequence": 4, "er": 4, "c4": 3},
}

MEASURE = r"""async source => {
 const api=globalThis.Zugumi, underlying=globalThis.mermaid;
 let calls=0;
 // Delegate every optional Mermaid capability too; instrumentation must not
 // change layout loader availability or the receiver of its public methods.
 const counted=new Proxy(underlying,{get(target,key){
   if(key==='render')return (...args)=>{calls++;return target.render(...args)};
   const value=Reflect.get(target,key,target);
   return typeof value==='function'?value.bind(target):value;
 }});
 const options={source,engine:'print',mermaid:counted,mode:'view',allowOverflow:true,
   paperFit:'auto',nativeOrientation:'preserve',allowFontFallback:false,
   theme:api.builtinThemes.sumikei,paper:api.paperPreset('A5'),
   availableFonts:['Noto Sans CJK JP']};
 let last=performance.now(),maxGap=0,ticks=0;
 const started=last;
 const timer=setInterval(()=>{
   const now=performance.now();maxGap=Math.max(maxGap,now-last);last=now;ticks++;
 },16);
 let result,finished;
 try{
   result=await api.renderDiagram(options);
   finished=performance.now();
   // Include the final partial interval, which also catches a synchronous
   // render that completes before a blocked timer gets a chance to run.
   maxGap=Math.max(maxGap,finished-last);
 }finally{clearInterval(timer)}
 const common={ok:result.ok,version:api.version,elapsedMs:finished-started,
   maxTimerGapMs:maxGap,maxTimerLagMs:Math.max(0,maxGap-16),timerTicks:ticks,
   renderCalls:calls,sourcePreserved:result.source===source,
   diagnostics:result.diagnostics.map(d=>({code:d.code,path:d.path}))};
 if(!result.ok)return common;
 // Outside the timed region: a wrapping-independent character inventory is a
 // coarse content guard. Dedicated acceptance tests check text rows/endpoints.
 const doc=new DOMParser().parseFromString(result.svg,'image/svg+xml');
 const text=[...doc.querySelectorAll('text')].filter(n=>!n.closest('defs'))
   .map(n=>n.textContent||'').join('').replace(/\s+/gu,'');
 const native=result.nativeLayout;
 return {...common,fits:result.fits,dimensions:result.placement.after,
   svgBytes:new TextEncoder().encode(result.svg).length,
   textInventory:[...text].sort().join(''),considered:native?.considered,
   smallestTextPt:native?.smallestTextPt,layoutScale:native?.layoutScale,
   profile:native?.profile,stateLayout:native?.stateLayout,
   sourceDirection:native?.sourceDirection,selectedDirection:native?.selectedDirection,
   trials:native?.trials};
}"""


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def manuscripts(root, case_specs=CASES):
    rows = []
    for family, folder, name in case_specs:
        relative = Path("fixtures") / folder / (name + ".mmd")
        raw = (root / relative).read_bytes()
        rows.append({
            "id": name,
            "family": family,
            "sourcePath": relative.as_posix(),
            "sourceSHA256": sha256(raw).hexdigest(),
            "source": raw.decode("utf-8"),
        })
    return rows


def summary(values):
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("A finite, nonempty sample is required")
    ordered = sorted(values)
    return {
        "samples": len(values),
        "medianMs": round(median(ordered), 3),
        "p95Ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
        "minMs": round(ordered[0], 3),
        "maxMs": round(ordered[-1], 3),
    }


def phase_summary(samples):
    warm = samples[1:]
    return {
        "version": samples[0]["version"],
        "cold": samples[0],
        "warm": {
            "latency": summary([row["elapsedMs"] for row in warm]),
            "maxTimerGap": summary([row["maxTimerGapMs"] for row in warm]),
            "maxTimerLag": summary([row["maxTimerLagMs"] for row in warm]),
            "renderCalls": [row["renderCalls"] for row in warm],
            "considered": [row["considered"] for row in warm],
        },
        "samples": samples,
    }


def ratio(after, before):
    return round(after / before, 4) if before > 0 else None


def comparisons(before, after):
    return {
        "coldLatencyRatio": ratio(after["cold"]["elapsedMs"], before["cold"]["elapsedMs"]),
        "warmMedianLatencyRatio": ratio(after["warm"]["latency"]["medianMs"], before["warm"]["latency"]["medianMs"]),
        "warmP95LatencyRatio": ratio(after["warm"]["latency"]["p95Ms"], before["warm"]["latency"]["p95Ms"]),
        "warmMaxTimerGapRatio": ratio(after["warm"]["maxTimerGap"]["maxMs"], before["warm"]["maxTimerGap"]["maxMs"]),
        "coldRenderCallDelta": after["cold"]["renderCalls"] - before["cold"]["renderCalls"],
        "warmMedianRenderCallDelta": median(after["warm"]["renderCalls"]) - median(before["warm"]["renderCalls"]),
    }


def validate_sample(row, case, phase):
    key = (case["id"], phase)
    assert row["ok"], (key, row.get("diagnostics"))
    assert row["sourcePreserved"], (key, "source changed")
    for name in ("elapsedMs", "maxTimerGapMs"):
        assert math.isfinite(row[name]) and row[name] > 0, (key, name, row[name])
    cap = CANDIDATE_CAPS[phase][case["family"]]
    assert 1 <= row["renderCalls"] <= cap, (key, "render call budget", row)
    assert row["renderCalls"] == row["considered"], (key, "render counter differs", row)
    if row.get("sourceDirection"):
        assert row["selectedDirection"] == row["sourceDirection"], (key, "direction changed")
    assert row["textInventory"], (key, "no SVG text")
    row["textInventorySHA256"] = sha256(row.pop("textInventory").encode()).hexdigest()


def run(args, *, case_specs=CASES, producer_path=Path(__file__)):
    corpus = manuscripts(args.corpus_root, case_specs)
    inputs = {
        "before": args.previous_dist / "zugumi.js",
        "after": args.dist / "zugumi.js",
        "mermaid": ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
    }
    hashes = {name: file_hash(path) for name, path in inputs.items()}
    records, errors, requests = {}, [], []
    env = None
    load_before = os.getloadavg() if hasattr(os, "getloadavg") else None
    started_at = datetime.now(timezone.utc).isoformat()
    for index, case in enumerate(corpus):
        # A fresh browser for each manuscript keeps one case's Mermaid/layout
        # caches out of the next. Each build has its own fresh document.
        samples = {"before": [], "after": []}
        orders = []
        with browser_session(engine=args.browser, strict=True) as (ctx, current_env, network):
            assert env is None or env == current_env, "Browser/font environment changed"
            env = current_env
            with ExitStack() as stack:
                pages = {
                    phase: stack.enter_context(clean_consumer(ctx, dist=dist, with_beautiful=False))
                    for phase, dist in (("before", args.previous_dist), ("after", args.dist))
                }
                for phase, page in pages.items():
                    page.on("pageerror", lambda error, phase=phase: errors.append({
                        "case": case["id"], "phase": phase, "message": str(error),
                    }))
                for sample_index in range(args.samples):
                    order = ["before", "after"]
                    if (index + sample_index) % 2:
                        order.reverse()
                    orders.append(order)
                    for phase in order:
                        # Keep the timer probe in the foreground document;
                        # background-tab throttling is not rendering latency.
                        pages[phase].bring_to_front()
                        row = pages[phase].evaluate(MEASURE, case["source"])
                        validate_sample(row, case, phase)
                        samples[phase].append(row)
            requests.extend(network)
        all_samples = samples["before"] + samples["after"]
        assert len({row["textInventorySHA256"] for row in all_samples}) == 1, (
            case["id"], "SVG character inventory changed",
        )
        assert {name: file_hash(path) for name, path in inputs.items()} == hashes, "Bundle changed during benchmark"
        record = {key: value for key, value in case.items() if key != "source"}
        record.update(
            before=phase_summary(samples["before"]),
            after=phase_summary(samples["after"]),
            sampleOrder=orders,
            candidateCaps={phase: caps[case["family"]] for phase, caps in CANDIDATE_CAPS.items()},
        )
        record["comparison"] = comparisons(record["before"], record["after"])
        records[case["id"]] = record
        print(args.browser, case["id"],
              f"warm median {record['before']['warm']['latency']['medianMs']:.1f} -> "
              f"{record['after']['warm']['latency']['medianMs']:.1f} ms; "
              f"ratio {record['comparison']['warmMedianLatencyRatio']}", flush=True)
    assert not errors and not requests, (errors, requests)
    receipt = {
        "environment": env,
        "startedAtUTC": started_at,
        "finishedAtUTC": datetime.now(timezone.utc).isoformat(),
        "loadAverageBefore": load_before,
        "loadAverageAfter": os.getloadavg() if hasattr(os, "getloadavg") else None,
        "paper": "A5", "theme": "sumikei", "mode": "view",
        "paperFit": "auto", "nativeOrientation": "preserve", "plannedScale": 1,
        "samplesPerBuildAndCase": args.samples,
        "coldDefinition": "First renderDiagram call in a fresh document; browser launch and assets loaded before timing. OS/filesystem/font caches are not flushed.",
        "warmDefinition": "Subsequent calls in that document, with build order alternating for each paired sample.",
        "timerDefinition": "16 ms interval during renderDiagram; maximum observed interval including final partial interval. Lag is max(0, gap - 16 ms). This is a responsiveness proxy, not total CPU time.",
        "percentileDefinition": "Nearest-rank empirical p95; at most three warm samples, so p95 equals their maximum and is not a production percentile estimate.",
        "timingScope": "Complete public renderDiagram promise; excludes loading, IPC, SVG inspection and file writes. A render-call Proxy delegates every other Mermaid API unchanged.",
        "speedRatioIsGate": False,
        "scriptSHA256": file_hash(Path(producer_path)),
        "bundleSHA256": hashes,
        "cases": records,
        "pageErrors": errors,
        "externalRequests": requests,
    }
    if Path(producer_path).resolve() != Path(__file__).resolve():
        receipt["sharedProducerSHA256"] = file_hash(Path(__file__))
    write_json(args.output, receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--corpus-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, choices=(2, 3, 4), default=4,
                        help="Total calls per build/manuscript: one cold plus warm calls (maximum 4)")
    run(parser.parse_args())
