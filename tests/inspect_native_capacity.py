"""Measure large native diagrams and recovery in one offline Chromium session."""

import argparse
import hashlib
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

DEADLINE_MS = 20_000
PROBE = "sequenceDiagram\nparticipant U as 利用者\nparticipant R as 受付\nU->>R: 申請する\nR-->>U: 受理済み"


def sequence(n):
    participants = [f"窓口{i:02}" for i in range(1, n + 1)]
    lines = ["sequenceDiagram", "  autonumber"]
    lines += [f"  participant P{i} as {name}" for i, name in enumerate(participants)]
    lines += [f"  P{i}->>P{i + 1}: 引継{i + 1:02}" for i in range(n - 1)]
    lines += [f"  P{i + 1}-->>P{i}: 完了{i + 1:02}" for i in reversed(range(n - 1))]
    return "\n".join(lines) + "\n", participants + [f"完了{n - 1:02}"]


def classes(n):
    names = [f"Module{i:02}" for i in range(1, n + 1)]
    lines = ["classDiagram", "  direction TB"]
    for name in names:
        lines.extend([f"  class {name} {{", "    +String key", "    +update()", "  }"])
    for i in range(1, n):
        lines.append(f'  {names[(i - 1) // 3]} "1" --> "*" {names[i]} : uses')
    return "\n".join(lines) + "\n", names


def er(n):
    names = [f"STORE{i:02}" for i in range(1, n + 1)]
    lines = ["erDiagram"]
    for name in names:
        lines.extend([f"  {name} {{", "    int id PK", "    string name", "  }"])
    for i in range(1, n):
        lines.append(f"  {names[(i - 1) // 3]} ||--o{{ {names[i]} : stores")
    return "\n".join(lines) + "\n", names


def states(n):
    labels = [f"処理{i:03}" for i in range(1, n + 1)]
    lines = ["stateDiagram-v2"]
    lines += [f'  state "{name}" as S{i}' for i, name in enumerate(labels)]
    lines.append("  [*] --> S0")
    for i in range(1, n):
        lines.append(f"  S{i - 1} --> S{i}: 次へ")
        if i >= 4 and i % 10 == 0:
            lines.append(f"  S{i} --> S{i - 3}: 差戻し")
    lines.append(f"  S{n - 1} --> [*]")
    return "\n".join(lines) + "\n", labels


def build_inputs(directory):
    directory.mkdir(parents=True, exist_ok=True)
    result = []
    for build, sizes in [
        (sequence, (6, 12)),
        (classes, (20, 60)),
        (er, (20, 60)),
        (states, (50, 100)),
    ]:
        for n in sizes:
            label = f"{build.__name__}-{n}"
            source, anchors = build(n)
            (directory / f"{label}.mmd").write_text(source)
            result.append((label, build.__name__, n, source, anchors))
    source = PROBE + "\n%% " + "x" * (16_385 - len(PROBE) - 4)
    assert len(source) == 16_385
    (directory / "length-limit.mmd").write_text(source)
    (directory / "recovery-probe.mmd").write_text(PROBE)
    return result + [("length-limit", "limit", 16385, source, [])]


SETUP = """() => {
  const real = window.mermaid;
  window.nativeCalls = 0;
  window.adapter = {
    initialize: config => real.initialize(config), parse: source => real.parse(source),
    mermaidAPI: real.mermaidAPI,
    render: (...args) => { nativeCalls++; return real.render(...args) },
  };
  window.hostRender = (source, view, signal) => Zugumi.renderDiagram({
    source, mermaid: adapter, engine:'print', mode:view?'view':'proof',
    paper:Zugumi.paperPreset('A5'), paperFit:view?'fixed':'auto',
    allowOverflow:view, availableFonts:['Noto Sans CJK JP'], signal,
  });
  window.probeSignature = async source => {
    const r = await hostRender(source, false);
    if (!r.ok) throw Error(JSON.stringify(r.diagnostics));
    const svg = new DOMParser().parseFromString(r.svg, 'image/svg+xml').documentElement;
    // Generated identifiers differ on each call. Compare the geometry, visible labels,
    // typography, marker presence and print dimensions of the actual standalone output.
    const marks = [...svg.querySelectorAll('text,tspan,rect,path,line,polyline,polygon,circle,ellipse,g')].map(el =>
      [el.localName,
       ...['transform','x','y','x1','y1','x2','y2','cx','cy','r','width','height','d','points',
           'stroke','fill','stroke-width','font-family','font-size','stroke-dasharray'].map(k=>el.getAttribute(k)),
       el.hasAttribute('marker-start'),el.hasAttribute('marker-end'),
       ['text','tspan'].includes(el.localName)?el.textContent:null]);
    return JSON.stringify([marks,r.viewBox,r.placement.after,r.nativeLayout.smallestTextPt,r.diagnostics.map(d=>d.code)]);
  };
}"""

START = """({source,view,anchors,deadline})=>{
  window.largeResult = undefined;
  document.body.dataset.capacityDone="false";
  const start = performance.now(), calls = nativeCalls, controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(), deadline - 1000);
  hostRender(source,view,controller.signal).then(r=>{
    const ms = Math.round((performance.now()-start)*10)/10;
    let missing = [], widthPt, heightPt, measured, minimumTextPt;
    if(r.ok) {
      const xml = new DOMParser().parseFromString(r.svg,'image/svg+xml');
      const labels = new Set([...xml.querySelectorAll('text')].map(e=>e.textContent.trim()));
      missing = anchors.filter(a=>!labels.has(a));
      ({widthPt,heightPt} = r.placement.after);
      minimumTextPt = r.nativeLayout.smallestTextPt;
      measured = r.placement.samples.every(mark=> mark.effectivePt + 1e-5 >=
        (mark.kind==='rule'?r.minimums.rulePt:r.minimums.edgePt)) && minimumTextPt >=7.5-1e-5;
    }
    window.largeResult = {ms,mermaidRenderCalls:nativeCalls-calls,ok:r.ok,sourcePreserved:r.source===source,
       fits:r.ok?r.fits:null, widthPt,heightPt,minimumTextPt,measured,missing,
       issues:r.diagnostics.map(d=>({code:d.code,path:d.path,actual:d.actual,expected:d.expected}))};
  },err=>{window.largeResult = {exception:String(err)}}).finally(()=>{ clearTimeout(timer); document.body.dataset.capacityDone="true"; });
}"""


def run_case(page, baseline, manuscript, view):
    label, _, _, source, anchors = manuscript
    start = time.monotonic()
    page.evaluate(
        START,
        {"source": source, "view": view, "anchors": anchors, "deadline": DEADLINE_MS},
    )
    remaining = max(1, int(DEADLINE_MS - (time.monotonic() - start) * 1000))
    try:
        page.locator('body[data-capacity-done="true"]').wait_for(
            state="attached", timeout=remaining
        )
    except PlaywrightTimeoutError:
        return {
            "deadlineExceeded": True,
            "elapsedMs": DEADLINE_MS,
            "recovery": "unverified",
        }
    row = page.evaluate("window.largeResult")
    assert "exception" not in row and row["sourcePreserved"], (label, row)
    if row["ok"]:
        assert row["measured"] and not row["missing"], (label, row)
        if not view:
            assert (
                row["fits"] and row["widthPt"] <= 334.489 and row["heightPt"] <= 510.237
            ), (label, row)
    else:
        assert row["issues"] and all(
            issue["code"]
            in ("paper.overflow", "paper.below-minimum", "source-length", "aborted")
            for issue in row["issues"]
        ), (label, row)
    assert page.evaluate("src=>probeSignature(src)", PROBE) == baseline, (
        label,
        "recovery",
    )
    return {**row, "recovery": "same-page-match"}


def inspect(directory, output):
    inputs = build_inputs(directory)
    rows = []
    with (
        browser_session(engine="chromium", strict=True) as (ctx, env, network),
        clean_consumer(ctx) as page,
    ):
        page.evaluate(SETUP)
        baseline = page.evaluate("source=>probeSignature(source)", PROBE)
        assert page.evaluate("source=>probeSignature(source)", PROBE) == baseline
        for case in inputs:
            label, family, size, source, anchors = case
            modes = ["proof"]
            if size in (12, 60, 100):
                modes.append("view-fixed-overflow")
            for mode in modes:
                attempts = []
                for _ in range(1 if mode != "proof" or family == "limit" else 3):
                    row = run_case(page, baseline, case, mode != "proof")
                    attempts.append(row)
                    if row.get("deadlineExceeded") or row["ms"] > 10_000:
                        break
                times = [a["ms"] for a in attempts if "ms" in a]
                rows.append(
                    {
                        "manuscript": label,
                        "family": family,
                        "size": size,
                        "mode": mode,
                        "sourceCharacters": len(source),
                        "anchorCount": len(anchors),
                        "medianMs": statistics.median(times) if times else None,
                        "attempts": attempts,
                    }
                )
                print(label, mode, times, "ok", attempts[-1].get("ok"), flush=True)
                if row.get("deadlineExceeded"):
                    break
            if row.get("deadlineExceeded"):
                break
        result = {
            "browser": env["chromium"],
            "coreSHA256": hashlib.sha256(
                (ROOT / "dist/zugumi.js").read_bytes()
            ).hexdigest(),
            "deadlineMs": DEADLINE_MS,
            "paper": "A5 portrait, 15 mm margins",
            "theme": "sumikei",
            "recoverySHA256": hashlib.sha256(baseline.encode()).hexdigest(),
            "networkRequests": network,
            "cases": rows,
        }
    assert not network
    write_json(output, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--corpus", type=Path, default=ROOT / "evidence/rc12/native/large-inputs"
    )
    p.add_argument(
        "--out", type=Path, default=ROOT / "evidence/rc12/native/capacity-chromium.json"
    )
    args = p.parse_args()
    inspect(args.corpus, args.out)
