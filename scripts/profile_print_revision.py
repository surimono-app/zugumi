"""Time a published renderer and the current build using identical documents, fonts and paper sizes."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

from benchmark import chain, summarize
from browser_env import (
    DIFFERENCES,
    FIELD,
    ROOT,
    browser_session,
    clean_consumer,
    write_json,
)
from rc3_performance import retry_chain
from review_print_geometry import EVIDENCE, RC3_ZIP_SHA256, baseline_dist, digest

CALL = """async ({source,paper,theme,expected,repeats,allowed,proof,heightMm})=>{
  const page = Zugumi.paperPreset(paper);
  const args={source,paper:heightMm === undefined ? page : {...page,heightPt:Zugumi.mmToPt(heightMm)},
    ...(heightMm === undefined ? {} : {fillPaperHeight:true}),theme,engine:'print',mermaid:globalThis.mermaid,
    allowOverflow:!proof,mode:proof?'proof':'view',allowThemeDifferences:allowed};
  const timings=[];
  let renderedHeightMm, scale;
  for(let i=0;i<=repeats;i++){
    const t=performance.now();
    const result=await Zugumi.renderDiagram(args);
    const elapsed=performance.now()-t;
    if(!result.ok || (proof && !result.fits)) throw Error(JSON.stringify(result.diagnostics));
    const svg=new DOMParser().parseFromString(result.svg,'image/svg+xml');
    const counts=['[data-node]','[data-edge]'].map(s=>svg.querySelectorAll(s).length);
    if(counts.some((n,j)=>n!==expected[j])) throw Error('Graph size changed: '+counts);
    renderedHeightMm = result.placement.after.heightPt * 25.4 / 72;
    scale = result.placement.totalScale;
    timings.push(elapsed);
  }
  return {first:timings.shift(),rest:timings,renderedHeightMm,scale};
}"""


def measure(
    archive,
    engine,
    rounds,
    repeats,
    *,
    expected_sha=RC3_ZIP_SHA256,
    versions=("rc3", "rc4"),
):
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    scenarios = [
        ("field-notes-A5", FIELD, "A5", [14, 14], True),
        ("field-notes-A4", FIELD, "A4", [14, 14], True),
        ("retry-48", retry_chain(48), "A5", [48, 57], False),
        ("chain-120", chain(120), "A4", [120, 119], False),
    ]
    rows = {}
    with (
        TemporaryDirectory() as tmp,
        browser_session(engine=engine, strict=True) as (ctx, meta, network),
    ):
        old = Path(tmp)
        baseline_dist(archive, old, expected_sha)
        for index in range(rounds):
            # Each version gets a fresh document and sees the same rotated scenario order.
            with ExitStack() as pages:
                batches = list(zip(versions, (old, ROOT / "dist"), strict=True))
                if index % 2:
                    batches.reverse()
                sessions = [
                    (name, pages.enter_context(clean_consumer(ctx, dist=dist)))
                    for name, dist in batches
                ]
                for name, source, size, expected, proof in (
                    scenarios[index % len(scenarios) :]
                    + scenarios[: index % len(scenarios)]
                ):
                    for version, page in sessions:
                        result = page.evaluate(
                            CALL,
                            dict(
                                source=source,
                                paper=size,
                                theme=theme,
                                expected=expected,
                                repeats=repeats,
                                allowed=DIFFERENCES,
                                proof=proof,
                            ),
                        )
                        row = rows.setdefault(
                            (name, version),
                            dict(
                                scenario=name,
                                paper=size,
                                version=version,
                                sourceSHA256=sha256(source.encode()).hexdigest(),
                                nodes=expected[0],
                                edges=expected[1],
                                mode="proof" if proof else "view",
                                firstInBatchMs=[],
                                warmMs=[],
                            ),
                        )
                        row["firstInBatchMs"].append(result["first"])
                        row["warmMs"].extend(result["rest"])
        assert not network
    for row in rows.values():
        row["summary"] = summarize(row["warmMs"])
    return dict(
        browser=engine,
        environment=meta,
        architecture=platform.machine(),
        coreSHA256=digest(ROOT / "dist/zugumi.js"),
        previousArchiveSHA256=expected_sha,
        rounds=rounds,
        warmSamplesPerCase=rounds * repeats,
        externalRequests=network,
        measurement="renderDiagram開始からPromise解決まで。各バッチの初回を除外し、計測後に全ノード・辺数を照合。",
        rows=list(rows.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=6)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if min(args.rounds, args.repeats) < 1:
        parser.error("rounds and repeats must be positive")
    write_json(
        args.report or EVIDENCE / f"timing-{args.browser}.json",
        measure(args.previous, args.browser, args.rounds, args.repeats),
    )
