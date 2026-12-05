"""Exercise the fixed host pagination and export with the shipped classic scripts."""

import argparse
import hashlib
from contextlib import ExitStack
from pathlib import Path

import host_roundtrip_driver as driver
from browser_env import (
    FIELD,
    ROOT,
    browser_session,
    bundle_hashes,
    clean_consumer,
    write_json,
)
from host_roundtrip_boundaries import run_boundaries
from host_roundtrip_ink import capture_ab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--visuals", type=Path)
    parser.add_argument("--bridge", type=Path, default=ROOT / "dist/surimono-bridge.js")
    args = parser.parse_args()
    scripts = driver.read_upstream()
    with ExitStack() as stack:
        context, env, network = stack.enter_context(
            browser_session(engine=args.browser, strict=args.strict_environment)
        )
        context.set_default_navigation_timeout(90_000)
        page = stack.enter_context(clean_consumer(context))
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.emulate_media(media="print")
        page.add_style_tag(
            content=(driver.UPSTREAM / "common.css").read_text()
            + "\n"
            + (driver.UPSTREAM / "paper.css").read_text()
        )
        page.evaluate(args.bridge.read_text())
        driver.check_pending_proof(page)
        results = []
        for n, source, opts in [
            ("short-a5", driver.SHORT, {}),
            ("short-at-80-percent", driver.SHORT, {"scale": 0.8}),
            ("natural-a4", FIELD, {"paper": "A4"}),
            ("natural-a5", FIELD, {}),
            ("long-48-a5", driver.chain(48), {"expect": "split", "reopen": True}),
            ("long-48-a4", driver.chain(48), {"paper": "A4", "expect": "split"}),
            ("long-48-80-percent", driver.chain(48), {"expect": "split", "scale": 0.8}),
            (
                "official-48-a5",
                driver.chain(48),
                {"engine": "mermaid", "expect": "split", "reopen": True},
            ),
            (
                "beautiful-48-a5",
                driver.chain(48),
                {"engine": "beautiful", "expect": "split", "reopen": True},
            ),
            ("grouped-print", driver.grouped(7, 5), {"expect": "split"}),
            (
                "grouped-official",
                driver.grouped(7, 5),
                {"engine": "mermaid", "expect": "split"},
            ),
            ("moderate-overflow", driver.LONG, {"expect": "refused"}),
            ("slicing-off", driver.chain(48), {"expect": "refused", "slices": False}),
            (
                "copy-budget-exhausted",
                driver.chain(48),
                {"expect": "refused", "budget": 0},
            ),
            (
                "view-slicing-off",
                driver.chain(48),
                {"slices": False, "mode": "view", "expect": "whole"},
            ),
        ]:
            if args.visuals and n == "long-48-a5":
                assert args.browser == "chromium", (
                    "Chromium is required for this PDF fixture"
                )
                from functools import partial

                from host_roundtrip_visuals import capture

                opts["visual"] = partial(capture, args.visuals)
            result = driver.one_case(page, scripts, n, source, **opts)
            results.append(result)
            print(n, result.get("strips") or result.get("diagnostics"), flush=True)
        boundaries = run_boundaries(page)
        ink = capture_ab(page, output=args.visuals)
        print(f"Boundaries: {len(boundaries)}, raster controls: {len(ink)}", flush=True)
        assert not errors and not network, (errors, network)
    report = {
        "environment": env,
        "upstreamCommit": driver.UPSTREAM_SHA,
        "upstreamSHA256": driver.UPSTREAM_FILES,
        "bundleSHA256": bundle_hashes(),
        "bridgeSHA256": hashlib.sha256(args.bridge.read_bytes()).hexdigest(),
        "cases": results,
        "boundaries": boundaries,
        "inkComparison": ink,
        "pageErrors": errors,
        "externalRequests": network,
    }
    if args.report:
        write_json(args.report, report)


if __name__ == "__main__":
    main()
