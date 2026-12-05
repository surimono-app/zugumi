"""Open each developer flowchart in the paper comparison with no installed Japanese fonts."""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from inspect_portable_preview import without_japanese_fonts


def check(engine, destination):
    folder = ROOT / "fixtures/system-design"
    docs = json.loads((folder / "manifest.json").read_text())["cases"]
    flows = [doc for doc in docs if doc["type"] == "flowchart"]
    outputs = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=engine, viewport={"width": 393, "height": 852}, touch=True) as (ctx, env, network),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        for doc in flows:
            key = "dev-" + doc["id"]
            query = urlencode(dict(manuscript=key, engine="print", mode="proof", focusPaper="A5"))
            page.goto((ROOT / "comparison/index.html").as_uri() + "?" + query)
            expect(page.locator("#papers")).to_have_attribute("aria-busy", "false", timeout=30_000)
            assert page.locator("#manuscript").input_value() == key
            assert page.locator("#source").text_content() == (folder / f"{doc['id']}.mmd").read_text()
            for paper in ("A4", "A5"):
                panel = page.locator(f'.column[data-size="{paper}"]')
                graphic = panel.locator(".drawing svg")
                assert graphic.count() == 1, (key, paper, panel.inner_text())
                assert panel.locator(".save").is_visible(), (key, paper)
                labels = graphic.locator("text").all_text_contents()
                compact = "".join("".join(labels).split())
                assert all("".join(a.split()) in compact for a in doc["anchors"]), (key, paper, labels)
                diagnostics = panel.locator(".diagnostics li").all_text_contents()
                assert not diagnostics, (key, paper, diagnostics)
                outputs.append({
                    "sample": doc["id"], "paper": paper,
                    "nodes": graphic.locator("[data-node]").count(),
                    "edges": graphic.locator("[data-edge]").count(),
                    "dimensions": panel.locator(".dimensions").inner_text(),
                })
        assert not errors and not network, (errors, network)
        write_json(destination, {
            "browser": env[engine], "zugumiVersion": page.evaluate("Zugumi.version"),
            "bundleSHA256": hashlib.sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest(),
            "localJapaneseFonts": 0, "pageErrors": errors, "externalRequests": network, "outputs": outputs,
        })


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    check(args.browser, args.output)
