"""Collect complete eight-pair blocks in fresh browsers, retaining completed blocks on disk."""

import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlparse

from benchmark import chain, summarize
from benchmark_fold_modes import JS
from benchmark_fold_modes import scenarios as fold_scenarios
from browser_env import DIFFERENCES, FIELD, ROOT, browser_session, clean_consumer
from corpus import EXTERNAL
from playwright.sync_api import Error as BrowserError
from profile_paired_render import PAIRS, route_examples, route_geometry
from rc3_performance import retry_chain
from review_print_geometry import RC6_ZIP_SHA256, baseline_dist, digest


def criteria(prefix):
    if prefix == "mode-cost":
        return {
            k: (s, p, t, n, e, mode, when, False)
            for k, s, p, t, n, e, mode, when in fold_scenarios()
        }
    if prefix == "routing-cost":
        return {
            k: (s, "A5", t, n, e, None, None, True)
            for k, (s, t, n, e) in route_examples().items()
        }
    return {
        "retry-48": (retry_chain(48), "A5", EXTERNAL, 48, 57, None, None, False),
        "chain-120": (chain(120), "A4", EXTERNAL, 120, 119, None, None, False),
        "field-notes-A5": (FIELD, "A5", EXTERNAL, 14, 14, None, None, True),
        "field-notes-A4": (FIELD, "A4", EXTERNAL, 14, 14, None, None, True),
        "chain-4": (chain(4), "A5", EXTERNAL, 4, 3, None, None, True),
        "museum-seal-review-A5": (
            (ROOT / "fixtures/coverage/museum-seal-review.mmd").read_text(),
            "A5",
            "senmei",
            4,
            4,
            None,
            None,
            True,
        ),
    }


def atomic_json(path, value):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(value, ensure_ascii=False) + "\n")
    os.replace(staged, path)


def sample(prefix, browser, spec, block, dist, candidate):
    source, paper, theme, nodes, edges, fold, when, proof = spec
    with browser_session(engine=browser, strict=True) as (context, env, external):
        with clean_consumer(context, dist=dist, with_beautiful=False) as page:
            if prefix == "mode-cost":
                raw = page.evaluate(
                    JS,
                    {
                        "source": source,
                        "paper": paper,
                        "control": {"paperFold": "off"},
                        "candidate": {"paperFold": fold, "paperFoldWhen": when},
                        "nodes": nodes,
                        "edges": edges,
                        "flip": block % 2,
                        "theme": theme,
                    },
                )
                selected = raw[0]["folds"][1]
                assert all(r["folds"] == [None, selected] for r in raw)
                result = {"pairs": [r["times"] for r in raw], "selected": selected}
            else:
                page.evaluate(
                    "() => { globalThis.previousZugumi = Zugumi; globalThis.previousMermaid = mermaid }"
                )
                host = Path(unquote(urlparse(page.url).path)).parent
                copyfile(candidate, host / "candidate.js")
                page.add_script_tag(url=(host / "mermaid.js").as_uri())
                page.add_script_tag(url=(host / "candidate.js").as_uri())
                capture = prefix == "routing-cost"
                raw = page.evaluate(
                    PAIRS,
                    {
                        "source": source,
                        "size": paper,
                        "n": nodes,
                        "e": edges,
                        "theme": theme,
                        "allowed": DIFFERENCES,
                        "reverse": block % 2,
                        "versions": ["0.1.0-rc.6", "0.1.0-rc.7"],
                        "proof": proof,
                        "replay": False,
                        "capture": capture,
                    },
                )
                result = {"pairs": raw["rows"]}
                if capture:
                    result["svgGeometry"] = route_geometry(
                        raw["samples"], ("rc6", "rc7")
                    )
            assert len(result["pairs"]) == 8 and not external
    return {**result, "environment": env}


def gather(prefix, browser, batches, cache, archive=None, current_dist=None):
    if batches < 1:
        raise ValueError("計測バッチ数は1以上で指定してください。")
    modules = (
        Path(__file__),
        ROOT / "scripts/benchmark_fold_modes.py",
        ROOT / "scripts/profile_paired_render.py",
    )
    harness = [digest(p) for p in modules]
    current_dist = current_dist or ROOT / "dist"
    candidate = current_dist / "zugumi.js"
    core = digest(candidate)
    cases = criteria(prefix)
    recordings = {k: [] for k in cases}
    folder = cache.resolve() / f"{prefix}-{browser}"
    folder.mkdir(parents=True, exist_ok=True)
    failed = []
    with TemporaryDirectory() as tmp:
        dist = current_dist
        if prefix != "mode-cost":
            dist = Path(tmp)
            baseline_dist(archive, dist, RC6_ZIP_SHA256)
        for b in range(batches):
            keys = list(cases)
            keys = keys[b % len(keys) :] + keys[: b % len(keys)]
            if b % 2:
                keys.reverse()
            for name in keys:
                spec = cases[name]
                identity = hashlib.sha256(
                    json.dumps(
                        [prefix, browser, b, name, spec, core, harness],
                        sort_keys=True,
                        ensure_ascii=False,
                    ).encode()
                ).hexdigest()
                path = folder / f"{b + 1:02d}-{name}.json"
                saved = json.loads(path.read_text()) if path.is_file() else {}
                if saved.get("identity") != identity:
                    for attempt in range(1, 4):
                        print(
                            f"{browser} {prefix} {b + 1}/{batches} {name} (attempt {attempt})",
                            flush=True,
                        )
                        try:
                            value = sample(prefix, browser, spec, b, dist, candidate)
                        except BrowserError as exc:
                            failure = {
                                "batch": b + 1,
                                "case": name,
                                "attempt": attempt,
                                "error": str(exc).splitlines()[0],
                            }
                            failed.append(failure)
                            atomic_json(
                                folder / f"{b + 1:02d}-{name}-failed-{attempt}.json",
                                failure,
                            )
                            if attempt == 3:
                                raise
                            continue
                        saved = {"identity": identity, **value}
                        atomic_json(path, saved)
                        break
                recordings[name].append(saved)
    report = {
        "browser": browser,
        "batches": batches,
        "warmPairsPerBatch": 8,
        "browserProcessPerBatch": True,
        "browserProcessScope": "per-case-per-batch",
        "externalRequests": [],
        "results": {},
    }
    if prefix == "mode-cost":
        report["coreSHA256"] = core
    else:
        report.update(previousArchiveSHA256=RC6_ZIP_SHA256, packageCoreSHA256=core)
    envs = {
        json.dumps(v["environment"], sort_keys=True)
        for rows in recordings.values()
        for v in rows
    }
    assert len(envs) == 1
    report["environment"] = json.loads(envs.pop())
    report["failedBlocksDuringRun"] = failed
    for name, blocks in recordings.items():
        source, paper, theme, n, e, fold, when, proof = cases[name]
        pairs = [z for block in blocks for z in block["pairs"]]
        before, after = zip(*pairs)
        differences = [b - a for a, b in pairs]
        row = {
            "samples": len(pairs),
            "sourceSHA256": hashlib.sha256(source.encode()).hexdigest(),
            "paper": paper,
            "nodes": n,
            "edges": e,
            "theme": theme if isinstance(theme, str) else theme["id"],
            "pairsMs": pairs,
            "mode": "proof" if proof else "view",
        }
        if prefix == "mode-cost":
            row.update(
                off=summarize(before),
                enabled=summarize(after),
                pairedDelta=summarize(differences),
                paperFold=fold,
                paperFoldWhen=when,
                selected=blocks[0]["selected"],
            )
            assert all(v["selected"] == row["selected"] for v in blocks)
        else:
            row.update(
                rc6=summarize(before),
                rc7=summarize(after),
                pairedDeltaMs=summarize(differences),
                batchPairedMedianMs=[
                    summarize(differences[i : i + 8])["medianMs"]
                    for i in range(0, len(pairs), 8)
                ],
            )
        if prefix == "routing-cost":
            row["svgGeometry"] = blocks[0]["svgGeometry"]
            assert all(v["svgGeometry"] == row["svgGeometry"] for v in blocks)
        report["results"][name] = row
    return report
