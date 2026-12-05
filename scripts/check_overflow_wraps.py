"""Measure label-wrap alternatives for the three A5 exceptions and retain their A4 proofs."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from generate_route_manuscripts import cases

ANALYZE = """async ({source,theme})=>{
    const api=globalThis.Zugumi, real=globalThis.mermaid;
    let graph;
    const instance={...real, registerLayoutLoaders(loaders) {
      return real.registerLayoutLoaders(loaders.map(loader=>({...loader,loader:async()=>{
        const plugin=await loader.loader();
        return {...plugin, async render(data,...args){graph=data;return plugin.render(data,...args)}};
      }})));
    }};
    const result = await api.renderDiagram({source,theme:api.builtinThemes[theme],paper:api.paperPreset("A5"),
      engine:"print",mode:"view",allowOverflow:true,mermaid:instance});
    if(!result.ok || result.fits || !graph)throw Error("Expected the complete overflowing proof graph.");
    return inspectOverflowWraps(graph,api.builtinThemes[theme],result.fonts);
}"""


def run(args):
    corpus = json.loads(args.corpus.read_text())
    entries = {r["case"] for r in corpus["overflowAlternatives"]}
    bundles = corpus["versions"]["rc6"]["bundleSHA256"]
    assert hashlib.sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest() == bundles
    results = []
    previews = args.output.parent / "a4-proofs"
    previews.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory() as tmp,
        browser_session(strict=True) as (ctx, env, network),
        clean_consumer(ctx) as page,
    ):
        probe = Path(tmp) / "wraps.js"
        subprocess.run(
            [
                "bun",
                "build",
                str(ROOT / "scripts/inspect-overflow-wraps.ts"),
                "--target",
                "browser",
                "--outfile",
                str(probe),
            ],
            check=True,
            capture_output=True,
        )
        page.add_script_tag(url=probe.as_uri())
        for case in cases():
            if case.key not in entries:
                continue
            result = page.evaluate(
                ANALYZE, {"source": case.source, "theme": case.theme}
            )
            a4 = render(
                page, source=case.source, theme=case.theme, paper="A4", mode="proof"
            )
            assert a4["ok"] and a4["fits"] and not a4["diagnostics"]
            name = case.key + ".svg"
            svg = a4["svg"].encode("utf-8")
            (previews / name).write_bytes(svg)
            results.append(
                dict(
                    case=case.key,
                    **result,
                    a4Proof="a4-proofs/" + name,
                    a4ProofSHA256=hashlib.sha256(svg).hexdigest(),
                    a4WidthPx=a4["layout"]["width"],
                    a4HeightPx=a4["layout"]["height"],
                )
            )
        assert not network
    assert len(results) == len(entries)
    write_json(
        args.output,
        {
            "bundleSHA256": bundles,
            "environment": env,
            "method": "実際のMermaidパーサーから得た各原稿で、幅を0.25 CSS px刻みで変え、異なるノード・条件ラベル寸法を集めた。全組合せを2種類の整列で計算し、段間・枠の追加余白を最小にした時の、ノードと枠の実インクの左右端を比較した。線と条件ラベルが部分的に図形から外に出る分はこの横幅に含めない。原稿に指定された方向・グループ順・文字サイズを固定した組版の検証である。",
            "results": results,
        },
    )
    print([(r["case"], r["combinations"], r["smallestShapeSpanPx"]) for r in results])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--corpus", type=Path, default=ROOT / "evidence/rc6/generated-chromium.json"
    )
    p.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc6/overflow-wraps.json"
    )
    run(p.parse_args())
