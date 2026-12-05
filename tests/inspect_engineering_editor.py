"""Exercise live manuscripts, paper changes, and portable source/SVG downloads."""
import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from inspect_portable_preview import without_japanese_fonts

SVG = "{http://www.w3.org/2000/svg}"
EDITOR = (ROOT / "engineering/index.html").as_uri()


def wait_for_art(page, key):
    try:
        page.locator("#drawing").wait_for(state="visible", timeout=30_000)
    except Exception as exc:
        detail = page.locator("#status").inner_text(timeout=2_000) if not page.is_closed() else "page closed"
        raise AssertionError((key, detail)) from exc


def measured_svg(page, item, directory):
    key = item["id"]
    status = page.locator("#status").inner_text()
    assert item["type"] in status and "見本書体にない文字" not in status, (key, status)
    with page.expect_download() as downloading:
        page.locator("#svg").click()
    path = directory / (key + "-standalone.svg")
    downloading.value.save_as(path)
    xml = ET.parse(path).getroot()
    assert all(xml.get(k).endswith("mm") for k in ("width", "height")), (key, xml.attrib)
    width, height = [float(xml.get(k).removesuffix("mm")) for k in ("width", "height")]
    _, _, vw, vh = map(float, xml.get("viewBox").split())
    factor = min(25.4 / 96, 118 / vw, 180 / vh)
    assert abs(width - vw * factor) < 0.001 and abs(height - vh * factor) < 0.001, (key, width, height)
    labels = "".join("".join(el.itertext()) for el in xml.iter(SVG + "text"))
    assert all(re.sub(r"\s", "", word) in re.sub(r"\s", "", labels) for word in item["anchors"]), (key, labels)
    assert xml.find(".//" + SVG + "foreignObject") is None
    contents = path.read_text()
    assert "data:font/woff;base64," in contents and "SIL OPEN FONT LICENSE" in contents
    metrics = page.locator("#measures").inner_text()
    assert "紙面の最小文字" in metrics, (key, metrics)
    return {"id": key, "type": item["type"], "A5": metrics,
            "svgMm": [round(width, 3), round(height, 3)], "anchors": item["anchors"]}


def check_recovery(page, directory):
    key = "pr-before"
    page.locator("#sample").select_option(key)
    wait_for_art(page, key)
    page.locator("#engine").select_option("print")
    wait_for_art(page, key)
    assert "図組 印刷向け" in page.locator("#status").inner_text()
    with page.expect_download() as download:
        page.locator("#save-source").click()
    path = directory / "saved.mmd"
    download.value.save_as(path)
    original = (ROOT / "fixtures/system-design/pr-before.mmd").read_text()
    assert path.read_text() == original and "%% zugumi:" in original
    broken = "flowchart LR\n a-->"
    page.locator("#source").fill(broken)
    assert page.locator("#drawing").is_hidden()
    assert page.locator("#svg").is_hidden() and page.locator("#print").is_disabled()
    page.locator("#apply").click()
    expect(page.locator("#status")).not_to_contain_text("組んで")
    assert page.locator("#svg").is_hidden()
    page.reload()
    expect(page.locator("#source")).to_have_value(broken)
    page.locator("#source").fill(original)
    page.locator("#apply").click()
    wait_for_art(page, key)
    page.locator("#paper").select_option("A4")
    wait_for_art(page, key)
    assert "A4本文" in page.locator("#measures").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "phone overflow"


def check(engine, output):
    cases = json.loads((ROOT / "fixtures/system-design/manifest.json").read_text())["cases"]
    results, errors, network = [], [], []
    with tempfile.TemporaryDirectory() as tmp, without_japanese_fonts(Path(tmp)):
        # Cover cold deep links and in-page selection. Release Mermaid's browser caches between groups.
        for first in range(0, len(cases), 8):
            with browser_session(engine=engine, viewport={"width": 393, "height": 820}) as (ctx, env, externals):
                page = ctx.new_page()
                page.on("pageerror", lambda err: errors.append(str(err)))
                batch = cases[first:first + 8]
                page.goto(EDITOR + "?engine=standard&paper=A5&sample=" + batch[0]["id"])
                for index, item in enumerate(batch):
                    key = item["id"]
                    print(engine, key, flush=True)
                    if index:
                        page.locator("#sample").select_option(key)
                    wait_for_art(page, key)
                    results.append(measured_svg(page, item, Path(tmp)))
                    source = (ROOT / "fixtures/system-design" / (key + ".mmd")).read_text()
                    assert page.locator("#source").input_value() == source, key
                if first + len(batch) == len(cases):
                    check_recovery(page, Path(tmp))
                network.extend(externals)
        assert not errors and not network, (errors, network)
    write_json(output, {
        "coreSHA256": hashlib.sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest(),
        "browser": engine, "browserVersion": env[engine], "localJapaneseFonts": 0,
        "drawings": results, "draftRecovery": True, "svgDownloads": len(results), "externalRequests": network,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    check(args.browser, args.output)
