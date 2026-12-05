"""Compare saved SVG geometry, paper controls and narrow-screen layout in the Sites reader."""

import argparse
import hashlib
import http.server
import os
import sys
import threading
from functools import partial
from pathlib import Path
from xml.etree import ElementTree as ET

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, write_json
from check_crossing_changes import intersect
from review_print_geometry import NS, route


def run(args):
    engine = args.browser
    if not (args.site / "dist/zugumi.js").is_file():
        raise ValueError("--site must be a built reader directory")
    assert (args.site / "dist/zugumi.js").read_bytes() == (
        ROOT / "dist/zugumi.js"
    ).read_bytes()

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=str(args.site.resolve()))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"

    with sync_playwright() as p:
        b = getattr(p, engine).launch(
            executable_path=os.environ.get("ZUGUMI_" + engine.upper()),
            args=[
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--font-render-hinting=none",
            ]
            if engine == "chromium"
            else [],
        )
        page = b.new_page(viewport={"width": 1280, "height": 850}, locale="ja-JP")
        page.set_default_timeout(15000)
        errors = []
        bad = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "response",
            lambda r: bad.append([r.status, r.url]) if r.status >= 400 else None,
        )
        page.goto(base + "paper-box.html?sample=residual-chohyo&padding=5")

        def ready():
            page.locator("#box-status").get_by_text(
                "2 枚のSVGを生成", exact=False
            ).wait_for()

        ready()

        def summaries():
            return page.locator(".sheet-info").all_inner_texts()

        base_stats = summaries()
        drawn = page.locator(".sheet-info a").first
        with page.expect_download() as info:
            drawn.click()
        standalone = Path(info.value.path()).read_text()
        assert (
            "@font-face" in standalone and "SIL OPEN FONT LICENSE" in standalone.upper()
        )
        fixed = ET.fromstring(standalone)
        turns = sum(
            len(route(edge.find(NS + "path"))[1]) - 1
            for edge in fixed.findall(f".//{NS}g[@data-edge]")
        )
        actual_cross = len(intersect(standalone))
        assert actual_cross in (1, 3) and turns in (12, 14)
        assert all(
            f"交差 {actual_cross} か所" in s and f"折れ {turns} 回" in s and "58" in s
            for s in base_stats
        ), base_stats
        page.locator("#box-probe").click()
        page.locator("#box-probe-results tbody tr").last.wait_for()
        trials = page.locator("#box-probe-results tbody tr").all_inner_texts()
        assert len(trials) == 6 and "6 pt\t収容\t0\t14" in trials[4], trials
        page.locator("#box-probe-results tbody tr").nth(4).get_by_role("button").click()
        ready()
        page.wait_for_function('new URL(location).searchParams.get("padding")==="6"')
        after = summaries()
        assert all(
            "交差 0 か所" in s and "折れ 14 回" in s and "65.4" in s for s in after
        ), after
        page.reload()
        ready()
        assert page.locator("#box-padding").input_value() == "6"
        page.select_option("#box-source", "examples-branch")
        page.select_option("#box-padding", "")
        page.locator("#box-form button[type=submit]").click()
        ready()
        branch = summaries()
        assert "2列" in branch[1] and "93.4 × 146.8" in branch[1], branch
        page.locator("#box-probe").click()
        page.fill("#box-width", "84")
        page.fill("#box-height", "232")
        page.select_option("#box-scale", "0.8")
        page.select_option("#box-theme", "wakaba")
        page.locator("#box-form button[type=submit]").click()
        ready()
        assert page.locator("#box-probe-results tr").count() == 0
        custom = summaries()
        assert page.locator("#box-theme option").count() == 9
        assert "theme=wakaba" in page.url
        page.set_viewport_size({"width": 390, "height": 760})
        assert page.evaluate(
            "document.documentElement.scrollWidth<=window.innerWidth"
        ), page.evaluate("document.documentElement.scrollWidth")
        page.goto(base + "paper-box.html?sample=residual-chohyo&padding=6")
        ready()
        page.locator("#box-probe").click()
        page.locator("#box-probe-results tbody tr").last.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        if args.screenshot:
            page.set_viewport_size({"width": 1100, "height": 900})
            page.locator(".box-probe").screenshot(path=args.screenshot)
        assert not errors and not bad, (errors, bad)
        write_json(
            args.output,
            dict(
                engine=engine,
                version=b.version,
                bundleSHA256=hashlib.sha256(
                    (args.site / "dist/zugumi.js").read_bytes()
                ).hexdigest(),
                readerSHA256={
                    name: hashlib.sha256((args.site / name).read_bytes()).hexdigest()
                    for name in (
                        "paper-box.html",
                        "paper-box.js",
                        "paper-engine.html",
                        "padding-example.js",
                        "style.css",
                    )
                },
                downloadedSVG={
                    "crossings": actual_cross,
                    "bends": turns,
                    "embeddedFontAndOFL": True,
                },
                mobileWidth=390,
                before=base_stats,
                after=after,
                trials=trials,
                branch=branch,
                custom=custom,
                errors=errors,
                failedResponses=bad,
            ),
        )
        print(engine, "passed", trials, flush=True)
        b.close()
    server.shutdown()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    cli.add_argument(
        "--site", type=Path, required=True, help="Unpacked Sites dist directory"
    )
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--screenshot", type=Path)
    run(cli.parse_args())
