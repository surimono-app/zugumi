"""Pair the same A5 renders in both orders. Timing covers the complete public renderDiagram call."""

import argparse
import json
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_page_fit import ARCHIVE, CATALOG, MEASURE, theme_input


def specs():
    rows = {v["id"]: v for v in json.loads(CATALOG.read_text())}
    with ZipFile(ARCHIVE) as archive:
        for key in [
            "fold-short-TB",
            "examples-field",
            "long-framed-sections-RL-28",
            "long-parallel-review-LR-28",
            "long-review-loops-TB-20",
        ]:
            row = rows[key]
            source = archive.read(row["file"].removeprefix("manuscripts/")).decode()
            if key == "long-framed-sections-RL-28":
                source = source.replace("\n", "\n%% zugumi: lanes=4 style=return\n", 1)
            yield key, source, theme_input(row["theme"])
    for key in ["service-responsibilities", "service-identifiers"]:
        yield key, (ROOT / f"fixtures/page-fit/{key}.mmd").read_text(), "sumikei"
    for count in [96, 192]:
        nodes = [f'n{i}["手続き {i + 1}"]' for i in range(count)]
        links = [f"n{i} --> n{i + 1}" for i in range(count - 1)]
        extras = [f"n{i} -.-> n{i + 6}" for i in range(0, count - 6, 12)]
        yield (
            f"long-{count}",
            "\n".join(["flowchart LR", *nodes, *links, *extras]),
            "sumikei",
        )


def stats(points):
    ordered = sorted(points)
    return {
        "medianMs": round(median(ordered), 2),
        "p95Ms": round(ordered[ceil(0.95 * len(ordered)) - 1], 2),
        "samples": ordered,
    }


def measure_case(args, index, key, source, theme):
    # Start a fresh browser for each manuscript. Host assets and opening a
    # browser are outside the clock; both SDKs receive their own warmup.
    request = {
        "theme": theme,
        "mode": "auto",
        "fit": "auto",
        "source": source,
        "paper": "A5",
    }
    record = {
        "rc10": [],
        "rc11": [],
        "pairedDeltaMs": [],
        "sourceSHA256": sha256(source.encode()).hexdigest(),
    }
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, env, network),
        clean_consumer(ctx, dist=args.previous_dist, with_beautiful=False) as old,
        clean_consumer(ctx, dist=args.dist, with_beautiful=False) as new,
    ):
        for round_index in range(1 + args.rounds):
            order = [("rc10", old), ("rc11", new)]
            if (index + round_index) % 2:
                order.reverse()
            pair = {}
            for tag, page in order:
                result = page.evaluate(MEASURE, request)
                assert result["ok"], (key, result)
                pair[tag] = result["elapsedMs"]
                q = result["quality"]
                counts = {
                    "fits": result["fits"],
                    "themeId": result["themeId"],
                    "bodyPt": q["bodyPt"],
                    "candidates": q["candidates"],
                    "crossings": q["crossings"],
                    "lanes": (result.get("fold") or {}).get("lanes"),
                }
                assert record.setdefault(tag + "Result", counts) == counts
            if round_index:
                for tag, ms in pair.items():
                    record[tag].append(ms)
                record["pairedDeltaMs"].append(round(pair["rc11"] - pair["rc10"], 2))
        assert not network
    for series in ("rc10", "rc11", "pairedDeltaMs"):
        record[series] = stats(record[series])
    return record, env


def run(args):
    data = {}
    env = None
    for idx, (key, source, theme) in enumerate(specs()):
        data[key], current = measure_case(args, idx, key, source, theme)
        assert env is None or env == current
        env = current
        print(
            args.browser,
            key,
            data[key]["rc10"]["medianMs"],
            data[key]["rc11"]["medianMs"],
            flush=True,
        )
    write_json(
        args.output,
        {
            "browser": env,
            "rounds": args.rounds,
            "warmups": 1,
            "paper": "A5",
            "networkRequests": [],
            "sampling": "A fresh offline browser per manuscript, one warm-up per SDK, alternating SDK order for each pair.",
            "sourceBundles": {
                "rc10": sha256(
                    (args.previous_dist / "zugumi.js").read_bytes()
                ).hexdigest(),
                "rc11": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            },
            "cases": data,
        },
    )
    standalone = {
        k: {tag: v[tag]["medianMs"] for tag in ("rc10", "rc11", "pairedDeltaMs")}
        for k, v in data.items()
    }
    args.output.with_suffix(".js").write_text(
        "globalThis.ZugumiFitTiming ??= {}; globalThis.ZugumiFitTiming["
        + json.dumps(args.browser)
        + "]="
        + json.dumps(standalone, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--previous-dist", type=Path, required=True)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, required=True)
    run(p.parse_args())
