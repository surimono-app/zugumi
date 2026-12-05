"""Check the complete fixed-seed routing corpus through the public auto-fold API."""

import argparse
import hashlib
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import median

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeoutError

from browser_env import ROOT, browser_session, clean_consumer, write_json
from generate_route_manuscripts import SEED, cases


def rendered_documents(browser, dist, documents, inspect_output):
    """Restart the browser process between batches to release native SVG/font memory."""
    code = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    cursor = 0
    stalled_at = -1
    failures = 0
    while cursor < len(documents):
        stop = min(cursor + 60, len(documents))
        try:
            with (
                browser_session(engine=browser) as (ctx, env, requests),
                clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
            ):
                version = page.evaluate("Zugumi.version")
                while cursor < stop:
                    case = documents[cursor]
                    data = page.evaluate(
                        code,
                        {
                            **asdict(case),
                            "paperFold": "auto",
                            "paperFoldStyle": "auto",
                            "inspectOutput": inspect_output is not None,
                        },
                    )
                    if requests:
                        raise AssertionError(
                            f"Unexpected external requests: {requests}"
                        )
                    # Progress advances only after the complete browser result.
                    cursor += 1
                    yield case, data, version, env[browser]
            if requests:
                raise AssertionError(f"Unexpected external requests: {requests}")
        except BrowserError as exc:
            message = str(exc).lower()
            if not isinstance(exc, BrowserTimeoutError) and not any(
                word in message for word in ("crash", "closed", "out of memory")
            ):
                raise
            if cursor == len(documents):
                raise
            if cursor != stalled_at:
                stalled_at, failures = cursor, 0
            failures += 1
            if failures > 2:
                raise
            print(
                f"{browser}: retrying {documents[cursor].key} in a fresh process",
                flush=True,
            )


def inspect(browser, dist, limit=None, *, inspect_output=None):
    documents = list(cases())
    if limit:
        documents = documents[:limit]
    totals = Counter()
    examples = []
    findings = []
    durations = []
    by_kind = {}
    signature = hashlib.sha256()
    core_version = browser_version = None
    records = rendered_documents(browser, dist, documents, inspect_output)
    for idx, (case, data, core_version, browser_version) in enumerate(records):
        signature.update((case.key + "\n" + case.source + "\n").encode())
        if inspect_output is not None:
            inspect_output(case, data)
        durations.append(data["elapsedMs"])
        entry = by_kind.setdefault(case.motif, Counter())
        for agg in [totals, entry]:
            agg["documents"] += 1
            agg["generated"] += int(data["ok"])
            agg["fit"] += int(data.get("fits", False))
            agg["checkedTerminals"] += data.get("checkedTerminals", 0)
            agg["crossings"] += data.get("crossings", 0)
            agg["folded"] += int(bool(data.get("actualFold")))
            agg["frameArrangements"] += int(bool(data.get("frameArrangement")))
        if not data["ok"] or data["issues"]:
            findings.append(
                {
                    "id": case.key,
                    "issues": data.get("issues", []),
                    "diagnostics": data["diagnostics"],
                }
            )
        if (
            data.get("actualFold")
            or data.get("frameArrangement")
            or not data.get("fits")
        ):
            examples.append(
                {
                    "id": case.key,
                    "paper": case.paper,
                    "theme": case.theme,
                    "fits": data.get("fits"),
                    "fold": data.get("actualFold"),
                    "frameArrangement": data.get("frameArrangement"),
                }
            )
        if (idx + 1) % 120 == 0:
            print(
                idx + 1,
                "/",
                len(documents),
                dict(totals),
                len(findings),
                flush=True,
            )
    return {
        "version": core_version,
        "coreSHA256": hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "browser": browser_version,
        "seed": SEED,
        "sourceSHA256": signature.hexdigest(),
        "totals": totals,
        "byMotif": by_kind,
        "findings": findings,
        "routingExamples": examples,
        "apiMedianMsUnderTestLoad": round(median(durations), 2),
        "externalRequests": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    result = inspect(args.browser, args.dist, args.limit)
    write_json(args.output, result)
    print(result["totals"], result["findings"][:4], flush=True)
    raise SystemExit(1 if result["findings"] else 0)
