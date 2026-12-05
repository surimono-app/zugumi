"""Check on-demand alternatives, document options and real paper dimensions in both readers."""

import argparse
import hashlib
import http.server
import json
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from inspect_manuscript_options import SOURCE
from inspect_workbench import edit, settled

IMPOSSIBLE = "flowchart LR\n%% zugumi: lanes=8 style=return fit=fixed\nA --> B --> C"
AUTHORED = SOURCE.replace("lanes=3", "minFontPt=8 fit=fixed lanes=3")


@contextmanager
def serve(site):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(site), **kwargs)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def compare_alternatives(panel, screenshot):
    action = panel.get_by_role("button", name="別の段数・用紙で収まるか確認")
    expect(action).to_be_visible()
    status = panel.locator(".fold-advice [role=status]")
    assert not status.inner_text()
    action.click()
    expect(status).to_contain_text("条件を校正", timeout=120000)
    rows = panel.locator(".fold-advice li").all_inner_texts()
    assert any("3段" in line and "3行" in line for line in rows), rows
    assert all("mm" in line for line in rows)
    if screenshot:
        panel.screenshot(path=screenshot)
    return {"summary": status.inner_text(), "proved": rows}


def inspect(site, engine, out, shots):
    assert (site / "dist/zugumi.js").read_bytes() == (
        ROOT / "dist/zugumi.js"
    ).read_bytes(), "The site must contain the tested SDK"
    assert (site / "comparison/paper-diagnostics.js").read_bytes() == (
        ROOT / "comparison/paper-diagnostics.js"
    ).read_bytes()
    with serve(site) as base, sync_playwright() as runtime:
        browser = getattr(runtime, engine).launch(
            executable_path=os.getenv("ZUGUMI_" + engine.upper()),
            args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]
            if engine == "chromium"
            else [],
        )
        page = browser.new_page(viewport={"width": 430, "height": 870})
        page.set_default_navigation_timeout(120000)
        errors = []
        external = []

        def local(route):
            if route.request.url.startswith(
                ("http://", "https://")
            ) and not route.request.url.startswith(base + "/"):
                external.append(route.request.url)
                route.abort()
            else:
                route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(base + "/comparison/index.html?engine=print&mode=view&paperFold=auto")
        settled(page)
        page.locator("#open-editor").click()
        edit(page, IMPOSSIBLE)
        report = page.locator('[data-size="A5"]')
        expect(report.locator(".dimensions")).to_contain_text("指定8段は不成立")
        expect(page.locator("#paper-fit")).to_be_disabled()
        assert "fit=fixed" in page.locator("#manuscript-option-summary").inner_text()
        href = report.locator(".save").get_attribute("href")
        verdict = compare_alternatives(
            report.locator(".sheet-info"),
            shots / "alternatives-comparison.png" if shots else None,
        )
        assert report.locator(".save").get_attribute("href") == href
        page.locator("#manuscript-options").uncheck()
        settled(page)
        expect(page.locator("#paper-fit")).to_be_enabled()
        page.locator("#paper-fit").select_option("fixed")
        settled(page)
        with page.expect_download() as d:
            page.locator("#download-recipe").click()
        assert json.loads(Path(d.value.path()).read_text())["paperFit"] == "fixed"
        page.reload(wait_until="domcontentloaded")
        settled(page)
        assert page.locator("#paper-fit").input_value() == "fixed"
        page.goto(
            base + "/paper-box.html?width=118&height=180&fold=off&theme=aizuri&fit=auto"
        )

        def ready():
            expect(page.locator("#box-status")).to_contain_text(
                "2 枚のSVG", timeout=90000
            )

        ready()

        def apply(source=None):
            if source is not None:
                if not page.locator("#box-text").is_visible():
                    page.get_by_text("Mermaid原稿を編集", exact=True).click()
                page.locator("#box-text").fill(source)
            page.locator("#box-form button[type=submit]").click()
            ready()

        apply(AUTHORED)
        new = page.locator("#box-pair .new")
        expect(new.locator(".sheet-info strong")).to_contain_text("3行")
        assert "fit=fixed" in page.locator("#box-hint-summary").inner_text()
        expect(page.locator("#box-theme-authored")).to_contain_text("弁柄")
        expect(page.locator("#box-fit-authored")).to_contain_text("指定寸法")
        with page.expect_download() as d:
            new.locator("a[download]").click()
        baseline = Path(d.value.path()).read_text()
        page.locator("#box-use-hints").uncheck()
        apply()
        expect(new.locator(".sheet-info strong")).to_contain_text("通常配置")
        with page.expect_download() as d:
            new.locator("a[download]").click()
        explicit = Path(d.value.path()).read_text()
        assert baseline != explicit and "hints=off" in page.url
        page.reload(wait_until="domcontentloaded")
        ready()
        expect(page.locator("#box-use-hints")).not_to_be_checked()
        page.locator("#box-use-hints").check()
        apply(IMPOSSIBLE)
        expect(new).to_contain_text("全3工程")
        native_verdict = compare_alternatives(
            new.locator(".sheet-info"),
            shots / "alternatives-paper-box.png" if shots else None,
        )
        # A host width wider than A4 cannot be expanded into the A4 specimen.
        # With only 2 mm of height none of the same-sheet trials can pass proof.
        page.locator("#box-width").fill("200")
        page.locator("#box-height").fill("2")
        apply()
        new.locator(".fold-advice button").click()
        expect(new.locator(".fold-advice [role=status]")).to_contain_text(
            "代案は見つかりません", timeout=120000
        )
        near_miss = new.locator(".fold-advice li").all_inner_texts()
        assert (
            len(near_miss) == 1 and "高さ" in near_miss[0] and "mm" in near_miss[0]
        ), near_miss
        assert not errors and not external, (errors, external)
        result = {
            "browser": engine,
            "version": browser.version,
            "sourceSHA256": hashlib.sha256(IMPOSSIBLE.encode()).hexdigest(),
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "siteSHA256": {
                name: hashlib.sha256((site / name).read_bytes()).hexdigest()
                for name in [
                    "dist/zugumi.js",
                    "comparison/index.html",
                    "comparison/app.js",
                    "comparison/editor.js",
                    "comparison/paper-diagnostics.js",
                    "paper-box.html",
                    "paper-box.js",
                ]
            },
            "requestedLanes": 8,
            "actualNodes": 3,
            "comparison": verdict,
            "paperBox": native_verdict,
            "customPaperNearMiss": near_miss,
            "sourcePolicy": True,
            "savedFit": True,
            "unchangedExport": True,
            "pageErrors": errors,
            "externalRequests": external,
        }
        browser.close()
        write_json(out, result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engine", choices=("chromium", "webkit"), required=True)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--screenshots", type=Path)
    args = cli.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    inspect(args.site.resolve(), args.engine, args.out, args.screenshots)
