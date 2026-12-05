"""Time paired public API calls in one browser document, alternating the first renderer of each pair."""

import argparse
from contextlib import ExitStack, nullcontext
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlparse

from benchmark import chain, summarize
from browser_env import (
    DIFFERENCES,
    FIELD,
    ROOT,
    browser_session,
    clean_consumer,
    write_json,
)
from corpus import EXTERNAL
from rc3_performance import retry_chain
from review_print_geometry import (
    RC4_ZIP_SHA256,
    RC5_ZIP_SHA256,
    RC6_ZIP_SHA256,
    baseline_dist,
    digest,
)

PAIRS = """async ({source, size, n, e, theme, allowed, reverse, versions, proof, replay, capture}) => {
  const engines = [globalThis.previousZugumi, globalThis.Zugumi];
  const parsers = [globalThis.previousMermaid, globalThis.mermaid];
  if (parsers[0] === parsers[1]) throw Error('Shared layout registry');
  if (engines.some((api, i) => api.version !== versions[i]))
    throw Error('Unexpected renderer identity');
  if (typeof theme === 'string' &&
      JSON.stringify(engines[0].builtinThemes[theme]) !== JSON.stringify(engines[1].builtinThemes[theme]))
    throw Error('Different theme settings');
  const rows = [];
  const samples = [];
  let measured, extent;
  for (let pair = 0; pair < 9; pair++) {
    const times = [0,0];
    for (const index of ((pair + reverse) % 2 ? [1,0] : [0,1])) {
      const api = engines[index];
      const resolvedTheme = typeof theme === 'string' ? api.builtinThemes[theme] : theme;
      const options = {source, paper:api.paperPreset(size), theme:resolvedTheme, engine:'print',
        mode:proof?'proof':'view', allowOverflow:!proof, mermaid:parsers[index], allowThemeDifferences:allowed};
      const start = performance.now();
      const result = await api.renderDiagram(options);
      times[index] = performance.now() - start;
      if (!result.ok || (proof && !result.fits)) throw Error(JSON.stringify(result.diagnostics));
      if (replay && !pair && !index) {
        // Capture RC5's measured input only, after the timed call. Both
        // placement functions receive these exact dimensions in the CPU test.
        const layout = result.layout;
        extent = [layout.width, layout.height];
        measured = {
          direction: layout.direction,
          nodes: layout.nodes.map(({x,y,...node})=>node),
          groups: layout.groups.map(({x,y,width,height,headingBox,...group})=>group),
          edges: layout.edges.map(({points,labelBox,...edge})=>edge),
        };
      }
      const doc = new DOMParser().parseFromString(result.svg,'image/svg+xml');
      if (doc.querySelectorAll('[data-node]').length !== n ||
          doc.querySelectorAll('[data-edge]').length !== e) throw Error('Graph size changed');
      if (capture && pair === 8) samples[index] = result.svg;
    }
    if (pair > 0) rows.push(times);
  }
  return {rows, measured, extent, samples};
}"""


def route_examples():
    from collect_paper_examples import selections

    manuscripts = selections()
    return {
        "routing": (*manuscripts["routing"], 5, 6),
        "framed": (*manuscripts["framed"], 6, 6),
    }


def route_geometry(samples, versions):
    from collect_paper_examples import stats, unchanged_meaning

    assert len(samples) == 2 and unchanged_meaning(samples[0]) == unchanged_meaning(
        samples[1]
    )
    geometry = {}
    for version, svg in zip(versions, samples, strict=True):
        measured = stats(
            {
                "svg": svg,
                "layout": {},
                "fits": True,
                "diagnostics": [],
                "placement": {"totalScale": 1},
            }
        )
        geometry[version] = {
            key: measured[key]
            for key in (
                "nodes",
                "edges",
                "groups",
                "crossings",
                "bends",
                "widthMm",
                "heightMm",
                "nodeTextLines",
            )
        }
    return geometry


def measure(
    archive, revision="rc5", browser="chromium", batches=3, routing_examples=False
):
    if batches < 1:
        raise ValueError("計測バッチ数は1以上で指定してください。")
    previous = {"rc5": "rc4", "rc6": "rc5", "rc7": "rc6"}[revision]
    archive_sha = {"rc5": RC4_ZIP_SHA256, "rc6": RC5_ZIP_SHA256, "rc7": RC6_ZIP_SHA256}[
        revision
    ]
    scenarios = {
        "retry-48": (retry_chain(48), "A5", 48, 57, False),
        "chain-120": (chain(120), "A4", 120, 119, False),
    }
    if revision in ("rc6", "rc7"):
        scenarios.update(
            {
                "field-notes-A5": (FIELD, "A5", 14, 14, True),
                "field-notes-A4": (FIELD, "A4", 14, 14, True),
                "chain-4": (chain(4), "A5", 4, 3, True),
                "museum-seal-review-A5": (
                    (ROOT / "fixtures/coverage/museum-seal-review.mmd").read_text(),
                    "A5",
                    4,
                    4,
                    True,
                ),
            }
        )
    themes = {
        name: "senmei" if name == "museum-seal-review-A5" else EXTERNAL
        for name in scenarios
    }
    if routing_examples:
        if revision != "rc7":
            raise ValueError("経路の見本と比較できる版はRC7です。")
        examples = route_examples()
        scenarios = {k: (s, "A5", n, e, True) for k, (s, _, n, e) in examples.items()}
        themes = {k: theme for k, (_, theme, _, _) in examples.items()}
    measurements = {name: [] for name in scenarios}
    replay_inputs = {}
    with TemporaryDirectory() as temp, ExitStack() as run:
        shared = (
            None
            if revision == "rc7"
            else run.enter_context(browser_session(engine=browser, strict=True))
        )
        old = Path(temp)
        baseline_dist(archive, old, archive_sha)
        candidate = old / "candidate.js"
        candidate.write_bytes((ROOT / "dist/zugumi.js").read_bytes())
        candidate_sha = digest(candidate)
        for batch in range(batches):
            session = (
                browser_session(engine=browser, strict=True)
                if shared is None
                else nullcontext(shared)
            )
            with session as (ctx, env, network), clean_consumer(ctx, dist=old) as page:
                # Each Mermaid registry binds one print layout plug-in under the same name.
                page.evaluate(
                    "() => { globalThis.previousZugumi = Zugumi; globalThis.previousMermaid = mermaid }"
                )
                # The offline fixture permits only same-directory scripts on WebKit.
                host = Path(unquote(urlparse(page.url).path)).parent
                copyfile(candidate, host / "candidate.js")
                page.add_script_tag(url=(host / "mermaid.js").as_uri())
                page.add_script_tag(url=(host / "candidate.js").as_uri())
                cases = list(scenarios)
                start = batch % len(cases)
                cases = cases[start:] + cases[:start]
                if batch % 2:
                    cases.reverse()
                for name in cases:
                    print(f"{browser} {batch + 1}/{batches} {name}", flush=True)
                    source, size, n, e, proof = scenarios[name]
                    museum = name == "museum-seal-review-A5"
                    result = page.evaluate(
                        PAIRS,
                        {
                            "source": source,
                            "size": size,
                            "n": n,
                            "e": e,
                            "theme": themes[name],
                            "allowed": DIFFERENCES,
                            "reverse": batch % 2,
                            "proof": proof,
                            "replay": browser == "chromium"
                            and museum
                            and revision == "rc6",
                            "capture": routing_examples,
                            "versions": [
                                f"0.1.0-rc.{v[2:]}" for v in (previous, revision)
                            ],
                        },
                    )
                    measurements[name].extend(result["rows"])
                    if routing_examples:
                        record = {
                            "svgGeometry": route_geometry(
                                result["samples"], (previous, revision)
                            )
                        }
                        assert replay_inputs.setdefault(name, record) == record
                    if result.get("measured"):
                        record = {
                            "rc5MeasuredGraph": result["measured"],
                            "rc5ExtentPx": result["extent"],
                        }
                        assert replay_inputs.setdefault(name, record) == record
                assert not network
    results = {}
    for name, pairs in measurements.items():
        source, size, n, e, proof = scenarios[name]
        results[name] = {
            "samples": len(pairs),
            "sourceSHA256": sha256(source.encode()).hexdigest(),
            "paper": size,
            "nodes": n,
            "edges": e,
            "mode": "proof" if proof else "view",
            "theme": themes[name]
            if isinstance(themes[name], str)
            else themes[name]["id"],
            previous: summarize([r[0] for r in pairs]),
            revision: summarize([r[1] for r in pairs]),
            "pairedDeltaMs": summarize([r[1] - r[0] for r in pairs]),
            "batchPairedMedianMs": [
                summarize([b - a for a, b in pairs[i : i + 8]])["medianMs"]
                for i in range(0, len(pairs), 8)
            ],
            "pairsMs": pairs,
            **replay_inputs.get(name, {}),
        }
    return {
        "method": "同一文書で固定版Mermaidのインスタンスを各版に1つ用意し、同じテーマを使い、先に呼ぶ版をペアごとに交替する。各バッチで初回を除く8ペアを採る。renderDiagram呼出しからPromise解決までをミリ秒で計時し、全ノード数と辺数を照合する。校正モードは用紙への収まりも検査する。",
        "environment": env,
        "browser": browser,
        "browserProcessPerBatch": revision == "rc7",
        "batches": batches,
        "warmPairsPerBatch": 8,
        "warmupsPerVersionPerCasePerBatch": 1,
        "previousArchiveSHA256": archive_sha,
        "packageCoreSHA256": candidate_sha,
        "results": results,
        "externalRequests": network,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_zip", type=Path)
    parser.add_argument("--revision", choices=["rc5", "rc6", "rc7"], default="rc5")
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--batches", type=int)
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        help="RC7の各原稿・バッチを別々に起動し、完了済み8組を保存・再利用するディレクトリ",
    )
    parser.add_argument(
        "--routing-examples",
        action="store_true",
        help="A5の申込図と枠付きの取材図を各原稿の掲載テーマで測定",
    )
    options = parser.parse_args()
    output = options.output or (
        ROOT
        / "evidence"
        / options.revision
        / f"{'routing-cost' if options.routing_examples else 'timing-paired'}-{options.browser}.json"
    )
    default_batches = 8 if options.revision in ("rc6", "rc7") else 3
    batches = options.batches if options.batches is not None else default_batches
    if options.checkpoint_dir:
        from benchmark_paper_blocks import gather

        if options.revision != "rc7":
            parser.error("--checkpoint-dir はRC7の計測に指定してください。")
        prefix = "routing-cost" if options.routing_examples else "timing-paired"
        write_json(
            output,
            gather(
                prefix,
                options.browser,
                batches,
                options.checkpoint_dir,
                archive=options.previous_zip,
            ),
        )
        raise SystemExit(0)
    write_json(
        output,
        measure(
            options.previous_zip,
            options.revision,
            options.browser,
            batches,
            options.routing_examples,
        ),
    )
