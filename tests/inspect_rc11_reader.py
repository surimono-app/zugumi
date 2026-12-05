"""Follow the physical sheet comparison into the live editor, including the narrow-screen layout."""

import argparse
import sys
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, write_json


def inspect(engine):
    with browser_session(
        engine=engine, strict=True, viewport={"width": 390, "height": 844}
    ) as (ctx, env, requests):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((ROOT / "evidence/rc11/index.html").as_uri(), wait_until="commit")
        new = page.locator("#A5 .current")
        old = page.locator("#A5 .previous")
        expect(new).to_be_visible()
        assert new.bounding_box()["y"] < old.bounding_box()["y"]
        assert new.locator("img").evaluate("(el)=>el.complete && el.naturalWidth > 10")
        expect(new).to_contain_text("9.25 pt")
        expect(old).to_contain_text("1.24 pt")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("radio", name="A4").check()
        expect(page.locator("#A4 .current")).to_be_visible()
        expect(page.locator("#A5")).to_be_hidden()
        expect(page.locator("#A4 .previous")).to_contain_text("1.89 pt")
        page.locator("a.action").click()
        expect(page.locator("#status")).to_contain_text("A4 4行、A5 4行", timeout=60000)
        expect(page.locator("#fold-style")).to_have_value("return")
        for drawing in page.locator(".drawing svg").all():
            assert drawing.locator("[data-node]").count() == 28
            assert drawing.locator("[data-edge]").count() == 30
        assert page.locator(".drawing svg").count() == 2
        assert not requests and not errors
        return {
            "browser": env[engine],
            "bundleSHA256": bundle_hashes(),
            "width": 390,
            "fourRows": ["A4", "A5"],
            "nodes": 28,
            "edges": 30,
            "externalRequests": requests,
            "errors": errors,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write_json(args.out, inspect(args.browser))
