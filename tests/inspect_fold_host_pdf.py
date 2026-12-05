"""Compare two A5 Surimono placements in the printed PDF to their independent whole-SVG index."""

import argparse
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import host_roundtrip_driver as host
from browser_env import ROOT, browser_session, clean_consumer, write_json
from corpus import EXTERNAL
from host_roundtrip_visuals import print_a5_strips
from inspect_coverage_pdf_ink import (
    DPI,
    DPR,
    InkMismatch,
    evaluate_marks,
    pdf_bitmap,
    reference_image,
    remove_vectors,
)


def check(dist, directory):
    directory.mkdir(parents=True, exist_ok=True)
    pdf = directory / "surimono-folded-a5.pdf"
    scripts = host.read_upstream()
    cases = []
    canonical = []
    strips = []
    with (
        browser_session(engine="chromium", strict=True, dpr=DPR) as (ctx, env, network),
        clean_consumer(ctx, dist=dist) as page,
    ):
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.emulate_media(media="print")
        page.add_style_tag(
            content="\n".join(
                (host.UPSTREAM / s).read_text() for s in ("common.css", "paper.css")
            )
        )
        page.evaluate((dist / "surimono-bridge.js").read_text())
        width, height = host.PAPER["A5"]
        for fixture, policy in [
            ("edition-long-lr", "linear"),
            ("edition-branch-tb", "branches"),
        ]:
            source = (ROOT / f"fixtures/folding/{fixture}.mmd").read_text()
            host.reset_page(page, width)
            attempt = host.mount(
                page,
                source,
                width,
                height,
                theme=EXTERNAL,
                request={"paperFold": policy},
            )
            assert attempt["ok"] and attempt["fits"], (fixture, attempt)
            assert host.fit(page, scripts[0], width, height) == []
            [result] = host.finish(page)
            assert (
                result["ok"]
                and result["strips"] == 1
                and result["additionalScale"] >= 0.9999
            )
            fold = page.evaluate("() => attempts[0].result.layout.fold")
            assert fold and fold["lanes"] >= 2
            if policy == "branches":
                branch_paths = page.evaluate(
                    """() => attempts[0].result.layout.edges.filter(e => e.start === "choice").map(e => e.points)"""
                )
                assert len(branch_paths) == 2 and all(
                    len(path) == 2 and abs(path[0]["x"] - path[-1]["x"]) < 0.02
                    for path in branch_paths
                ), branch_paths
            # Read the actual post-fit piece and the independent host export before resetting the page.
            [strip] = page.locator(".mermaid-block > svg").evaluate_all(
                "parts=>parts.map(s=>s.outerHTML)"
            )
            [saved] = host.source_index(page, scripts[1], width)
            strips.append(strip)
            canonical.append(saved["svg"])
            cases.append(
                {
                    "manuscript": fixture,
                    "fold": fold,
                    "turnEdge": page.evaluate("""() => {
                        const {fold, edges} = attempts[0].result.layout;
                        const cross = fold.axis === "rows" ? "y" : "x";
                        const span = e => Math.abs(e.points[0][cross] - e.points.at(-1)[cross]);
                        return [...edges].sort((a,b) => span(b)-span(a))[0].id;
                    }"""),
                    "sourceSHA256": sha256(source.encode()).hexdigest(),
                    "expectedTexts": attempt["expectedTexts"],
                    "nodes": attempt["originalNodes"],
                    "widthPt": attempt["after"]["widthPt"],
                    "heightPt": attempt["after"]["heightPt"],
                }
            )
        print_a5_strips(ctx, strips, pdf)
        ref = ctx.new_page()
        try:
            with fitz.open(pdf) as document:
                assert len(document) == 2
                for proof, svg, case in zip(document, canonical, cases, strict=True):
                    assert (
                        abs(proof.rect.width - 148 * 72 / 25.4) < 1
                        and abs(proof.rect.height - 210 * 72 / 25.4) < 1
                    )
                    expected = Counter("".join(case.pop("expectedTexts")))
                    actual = Counter(re.sub(r"\s+", "", proof.get_text()))
                    assert expected == actual, (
                        case["manuscript"],
                        expected - actual,
                        actual - expected,
                    )
                    tagged, metadata = reference_image(ref, svg, "A5")
                    checks, precision = evaluate_marks(
                        tagged, metadata, pdf_bitmap(proof)
                    )
                    # A missing connection between lanes must fail even with all text still searchable.
                    turn = next(
                        mark
                        for mark in metadata["marks"]
                        if mark["kind"] == "edge" and mark["id"] == case["turnEdge"]
                    )
                    extent = fitz.Rect(*(v * 72 / 96 for v in turn["bounds"]))
                    damaged = remove_vectors(document, proof.number, extent)
                    try:
                        evaluate_marks(tagged, metadata, damaged)
                    except InkMismatch as failure:
                        assert f"edge/{case['turnEdge']}:" in str(failure), (
                            case["manuscript"],
                            failure,
                        )
                        case["missingTurnDetected"] = str(failure)
                    else:
                        raise AssertionError(
                            "折り返しの渡り線の消失を検知できませんでした"
                        )
                    kinds = Counter(row["kind"] for row in checks)
                    assert (
                        kinds["node"] == case["nodes"]
                        and kinds["edge"] == kinds["marker-arrow"] > 0
                    )
                    case.update(
                        {
                            "printedGlyphs": actual.total(),
                            "vectorCounts": dict(kinds),
                            "minimumInkMatch": min(r["match"] for r in checks),
                            "rolePrecision": precision,
                        }
                    )
        finally:
            ref.close()
        assert not network and not errors, (network, errors)
    report = {
        "environment": env["chromium"],
        "surimonoCommit": host.UPSTREAM_SHA,
        "runtimeSHA256": {
            name: sha256((dist / name).read_bytes()).hexdigest()
            for name in ("zugumi.js", "surimono-bridge.js")
        },
        "rasterDPI": DPI,
        "sha256": sha256(pdf.read_bytes()).hexdigest(),
        "cases": cases,
        "pageErrors": errors,
        "externalRequests": network,
    }
    write_json(directory / "surimono-folded-pdf.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evidence/rc7")
    args = parser.parse_args()
    for case in check(args.dist, args.output_dir)["cases"]:
        print(
            case["manuscript"],
            case["fold"],
            case["vectorCounts"],
            case["minimumInkMatch"],
        )
