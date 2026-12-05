"""Compare fixed-seed Mermaid source documents through both releases' public APIs."""

import argparse
import hashlib
import re
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from statistics import median

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from generate_route_manuscripts import SEED, cases


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_paper_proofs(page, case):
    result = {}
    for size in ("A5", "A4"):
        proof = render(
            page, source=case.source, theme=case.theme, paper=size, mode="proof"
        )
        result[size] = {
            "ok": proof["ok"],
            "diagnostics": [d["code"] for d in proof["diagnostics"]],
            "svgReturned": bool(proof.get("svg")),
            "fits": proof.get("fits"),
        }
    return result


def run(args):
    documents = list(cases())
    if args.case:
        documents = [c for c in documents if c.key == args.case]
        if not documents:
            raise ValueError(args.case)
        if args.emit:
            args.emit.write_bytes(documents[0].source.encode("utf-8"))
            return
    if args.limit:
        documents = documents[: args.limit]
    probe = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    source_sha = hashlib.sha256()
    paired_fit = Counter()
    examples = defaultdict(list)
    timings = defaultdict(list)
    rows = []
    with (
        browser_session(strict=True, engine=args.browser) as (ctx, env, network),
        ExitStack() as pages,
    ):
        def open_releases():
            # Close both recipients to release each engine's accumulated SVG
            # and font resources before measuring the next group of documents.
            pages.close()
            return tuple(
                pages.enter_context(clean_consumer(ctx, dist=dist))
                for dist in (args.baseline_dist, args.candidate_dist)
            )

        old, new = open_releases()
        actual = [page.evaluate("Zugumi.version") for page in (old, new)]
        keys = []
        for version, default in zip(actual, ("baseline", "candidate")):
            tag = re.search(r"-rc\.(\d+)$", version)
            keys.append("rc" + tag[1] if tag else default)
        base, candidate = keys if keys[0] != keys[1] else ("baseline", "candidate")
        summaries = {v: Counter() for v in (base, candidate)}
        diagnostics = {v: Counter() for v in summaries}
        issues = {v: Counter() for v in summaries}
        for i, c in enumerate(documents):
            if i and i % 40 == 0:
                old, new = open_releases()
            source_sha.update(
                c.source.encode()
                + b"\0"
                + c.paper.encode()
                + b"\0"
                + c.theme.encode()
                + b"\n"
            )
            sides = [(base, old), (candidate, new)]
            if i % 2:
                sides.reverse()
            pair = {}
            for v, page in sides:
                data = page.evaluate(probe, asdict(c))
                timings[v].append(data.pop("elapsedMs"))
                pair[v] = data
                total = summaries[v]
                total["documents"] += 1
                if data["ok"]:
                    total["drawn"] += 1
                    total["fit"] += data["fits"]
                    total["bends"] += data["bends"]
                    total["unrelatedOrthogonalCrossings"] += data["crossings"]
                    total["checkedTerminals"] += data["checkedTerminals"]
                    total["localStrokeTerminals"] += data["thickTerminals"]
                    total["documentsWithFindings"] += bool(data["issues"])
                    for issue in data["issues"]:
                        issues[v][issue["kind"]] += 1
                        key = v + ":" + issue["kind"]
                        if len(examples[key]) < 6:
                            examples[key].append([c.key, issue["id"]])
                else:
                    total["diagnosticOnly"] += 1
                diagnostics[v].update(data["diagnostics"])
            ok0 = pair[base].get("fits", False)
            ok1 = pair[candidate].get("fits", False)
            paired_fit[
                "both"
                if ok0 and ok1
                else base + "Only"
                if ok0
                else candidate + "Only"
                if ok1
                else "neither"
            ] += 1
            if pair[candidate]["ok"] and not ok1:
                pair[candidate]["proofsAtPresetSizes"] = compare_paper_proofs(new, c)
            rows.append(
                dict(
                    case=c.key,
                    sourceSHA256=hashlib.sha256(c.source.encode("utf-8")).hexdigest(),
                    paper=c.paper,
                    theme=c.theme,
                    **pair,
                )
            )
            if (i + 1) % 40 == 0:
                print(f"{i + 1}/{len(documents)} {dict(paired_fit)}", flush=True)
        assert not network
    report = {
        "seed": SEED,
        "actualMermaidSources": len(documents),
        "documentsPerRecipientPage": 40,
        "sourceConfigurationSHA256": source_sha.hexdigest(),
        "environment": env,
        "method": "各入力を独立した固定版Mermaid 12.2.0と新旧の公開APIで原寸表示した。公開SVGの塗りとストロークはブラウザーで判定し、紙面収容は公開結果のfitsを採用した。描画失敗、紙面超過、図形の異常は別々に数えた。",
        "runtimeVersions": dict(zip((base, candidate), actual)),
        "versions": {
            v: {
                "summary": summaries[v],
                "diagnostics": diagnostics[v],
                "findings": issues[v],
                "bundleSHA256": digest(p / "zugumi.js"),
                "renderMedianMs": round(median(timings[v]), 3),
            }
            for v, p in [(base, args.baseline_dist), (candidate, args.candidate_dist)]
        },
        "pairedFit": paired_fit,
        "overflowAlternatives": [
            {
                "case": r["case"],
                "preset": r["paper"],
                "completeSvgAtRequestedSizeInViewMode": r[candidate]["ok"],
                "proofs": r[candidate]["proofsAtPresetSizes"],
            }
            for r in rows
            if "proofsAtPresetSizes" in r[candidate]
        ],
        "examples": examples,
        "rows": rows,
    }
    write_json(args.output, report)
    print(
        base,
        summaries[base],
        issues[base],
        candidate,
        summaries[candidate],
        issues[candidate],
        flush=True,
    )
    return int(
        bool(
            issues[candidate]
            or paired_fit[base + "Only"]
            or summaries[candidate]["drawn"] != len(documents)
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_dist", type=Path)
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    p.add_argument("--candidate-dist", type=Path, default=ROOT / "dist")
    p.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc6/seeded-manuscripts.json"
    )
    p.add_argument("--case", help="個別原稿を抽出して再現する")
    p.add_argument("--emit", type=Path, help="--caseで指定したMermaid文書を保存する")
    p.add_argument("--limit", type=int)
    raise SystemExit(run(p.parse_args()))
