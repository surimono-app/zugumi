"""Exercise the local developer catalogue, its ZIP, history, mobile layout and all stored drawings."""

import argparse
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from fontTools.ttLib import TTFont
from PIL import Image
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import browser_session, write_json
from inspect_portable_preview import without_japanese_fonts
from make_systems_fonts import FIXTURES, OUT


def ready(page):
    page.locator("#art").evaluate("img => img.decode()")
    assert page.locator("#art").evaluate(
        "img => img.naturalWidth > 0 && img.naturalHeight > 0"
    )


def case_counts():
    docs = json.loads((FIXTURES / "manifest.json").read_text())["cases"]
    with zipfile.ZipFile(OUT / "manuscripts.zip") as archive:
        assert {p for p in archive.namelist() if p.endswith(".mmd")} == {
            d["id"] + ".mmd" for d in docs
        }
        guide = archive.read("README.md").decode()
        for d in docs:
            assert d["id"] + ".mmd)" in guide and d["check"] in guide
            name = d["id"] + ".mmd"
            assert (
                archive.read(name)
                == (OUT / "sources" / name).read_bytes()
                == (FIXTURES / name).read_bytes()
            )
    return docs


def run(engine, captures=True):
    docs = case_counts()
    versions = []
    with TTFont(OUT / "system-sans.woff") as face:
        codepoints = set(face.getBestCmap())
    with (
        TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=engine) as (ctx, env, externals),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        pane = (OUT / "index.html").as_uri()
        page.goto(pane)
        ready(page)
        assert page.locator("#example option").count() == len(docs)
        assert page.locator("html").get_attribute("lang") == "ja"
        assert page.evaluate(
            "document.fonts.ready.then(()=>document.fonts.check('16px DevelopmentUI','受付担当'))"
        )
        for index, d in enumerate(docs):
            # Isolate six independent chapters so the test covers cold loads and in-page changes.
            if index and docs[index - 1]["category"] != d["category"]:
                page.close()
                page = ctx.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(pane + "?sample=" + d["id"])
            page.select_option("#example", d["id"])
            assert page.locator("#case-title").inner_text() == d["title"]
            labels = page.locator("#code").text_content()
            assert labels == (FIXTURES / (d["id"] + ".mmd")).read_text()
            for paper in ("A4", "A5"):
                radio = page.locator('input[value="' + paper + '"]')
                if not radio.is_checked():
                    radio.locator("..").click()
                    expect(radio).to_be_checked()
                variants = (
                    ["standard", "print"] if d["type"] == "flowchart" else ["standard"]
                )
                for renderer in variants:
                    page.select_option("#renderer", renderer)
                    ready(page)
                    assert (
                        page.locator("#art")
                        .get_attribute("src")
                        .endswith(f"-{renderer}-{paper.lower()}.svg")
                    )
                    assert page.locator("#save-svg").get_attribute(
                        "href"
                    ) == page.locator("#art").get_attribute("src")
                    assert parse_qs(
                        urlsplit(page.locator("#editor").get_attribute("href")).query
                    ) == {"paper": [paper], "sample": [d["id"]], "engine": [renderer]}
                    assert page.locator("#workbench").is_visible()
                    query = parse_qs(urlsplit(page.locator("#workbench").get_attribute("href")).query)
                    assert query == {"manuscript": ["dev-" + d["id"]], "engine": ["print"], "focusPaper": [paper], "view": ["figure"]}
                    assert (
                        page.locator("#pdf")
                        .get_attribute("href")
                        .endswith(".pdf#page=" + str(docs.index(d) + 1))
                    )
                    assert not (
                        {
                            ord(c)
                            for c in page.locator("body").inner_text()
                            if ord(c) > 127 and c.isprintable()
                        }
                        - codepoints
                    )
                    versions.append([d["id"], paper, renderer])
        page.goto((OUT / "sizes.html").as_uri())
        expect(page.locator("tbody tr")).to_have_count(len(docs) + sum(d["type"] == "flowchart" for d in docs))
        page.select_option("#method", "standard")
        page.select_option("#order", "a5")
        expect(page.locator("tbody tr:visible")).to_have_count(len(docs))
        pts = page.locator("tbody tr:visible").evaluate_all(
            "(rows)=>rows.map(r=>Number(r.dataset.a5))"
        )
        assert pts == sorted(pts)
        page.select_option("#order", "loss")
        differences = page.locator("tbody tr:visible").evaluate_all(
            "(rows)=>rows.map(r=>Math.round(1000 * (Number(r.dataset.a4) - Number(r.dataset.a5))))"
        )
        assert differences == sorted(differences, reverse=True)
        assert not (
            {
                ord(c)
                for c in page.locator("body").inner_text()
                if ord(c) > 127 and c.isprintable()
            }
            - codepoints
        )
        page.goto(pane + "?category=review&paper=A5&sample=pr-before")
        expect(page.locator("#case-title")).to_have_text("PRの変更前・同期発送")
        page.locator(".source summary").click()
        page.evaluate(
            """()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async s=>window.prPayload=s}})"""
        )
        page.locator("#copy-pr").click()
        expect(page.locator("#copy-result")).to_contain_text("コピーしました")
        copied = page.evaluate("window.prPayload")
        assert copied.count("```mermaid") == 2
        assert copied.index("PRの変更前") < copied.index("PRの変更後")
        for key in ("pr-before", "pr-after"):
            assert (FIXTURES / (key + ".mmd")).read_text().strip() in copied
        page.evaluate(
            """()=>{navigator.clipboard.writeText=async()=>{throw Error('denied')}; document.execCommand=()=>false}"""
        )
        page.locator("#copy-pr").click()
        expect(page.locator("#markdown")).to_be_visible()
        assert page.locator("#markdown").input_value() == copied
        page.locator("#pair-link").click()
        expect(page.locator("#case-title")).to_have_text("PRの変更後・発送を分離")
        page.go_back()
        expect(page.locator("#case-title")).to_have_text("PRの変更前・同期発送")
        page.select_option("#language", "sequenceDiagram")
        expect(page.locator("#case-title")).to_have_text("同じ文書を同時編集")
        page.select_option("#example", "list-query-after")
        if not page.locator(".source").evaluate("el=>el.open"):
            page.locator(".source summary").click()
        page.evaluate(
            """()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async s=>window.listPairPayload=s}})"""
        )
        page.locator("#copy-pr").click()
        expect(page.locator("#copy-result")).to_contain_text("コピーしました")
        copied = page.evaluate("window.listPairPayload")
        assert copied.count("```mermaid") == 2
        assert copied.index("PRの変更前") < copied.index("PRの変更後")
        for key in ("list-query-before", "list-query-after"):
            assert (FIXTURES / (key + ".mmd")).read_text().strip() in copied
        page.goto(pane + "?sample=payment-idempotency")
        ready(page)
        page.locator("#paper-comparison summary").click()
        # The native details "toggle" event populates the two sheets on its next task.
        mini = page.locator("#physical-pair .mini-sheet")
        expect(mini).to_have_count(2)
        for width in (393, 1280):
            page.set_viewport_size({"width": width, "height": 852})
            dimensions = mini.evaluate_all("""links => links.map(link => {
                const rect=link.getBoundingClientRect(), image=link.querySelector("img");
                return {w:rect.width,h:rect.height,url:link.getAttribute("href"),
                    figure:image.getAttribute("src")};
            })""")
            assert len(dimensions) == 2
            a4, a5 = dimensions
            assert abs(a5["w"] / a4["w"] - 148 / 210) < 0.004
            assert abs(a5["h"] / a4["h"] - 210 / 297) < 0.004
            for size, art in zip(("a4", "a5"), dimensions):
                assert art["url"] == art["figure"] == f"svg/payment-idempotency-standard-{size}.svg"
        page.select_option("#example", "pr-before")
        ready(page)
        assert page.locator("#physical-pair img").first.get_attribute("src") == "svg/pr-before-print-a4.svg"
        page.select_option("#renderer", "standard")
        assert page.locator("#physical-pair img").first.get_attribute("src") == "svg/pr-before-standard-a4.svg"
        page.select_option("#example", "payment-idempotency")
        ready(page)
        page.locator("#paper-comparison summary").click()
        if captures and engine == "chromium":
            (OUT / "screens").mkdir(exist_ok=True)
            page.set_viewport_size({"width": 1390, "height": 1050})
            page.screenshot(path=str(OUT / "screens/sequence-desktop.png"))
        screen_records = []
        for width in (320, 393, 768, 1440):
            page.set_viewport_size({"width": width, "height": 852})
            for text in (100, 200):
                page.evaluate(
                    "(n)=>{document.documentElement.style.fontSize=n+'%'}", text
                )
                bounds = page.evaluate("""()=>({
                  viewport:document.documentElement.clientWidth,
                  document:document.documentElement.scrollWidth,
                  outside:[...document.querySelectorAll('button,select,summary,a')].filter(e=>!e.closest('[hidden]')&&e.getBoundingClientRect().width&&
                      (e.getBoundingClientRect().right>innerWidth+1||e.getBoundingClientRect().left< -1)).map(e=>e.id||e.textContent)
                })""")
                assert (
                    bounds["viewport"] == bounds["document"] and not bounds["outside"]
                ), (width, text, bounds)
                screen_records.append({"width": width, "textPercent": text, **bounds})
            page.evaluate("document.documentElement.style.fontSize='100%'")
            if captures and engine == "chromium" and width == 393:
                page.locator("#view").scroll_into_view_if_needed()
                page.screenshot(path=str(OUT / "screens/sequence-mobile.png"))
        page.set_viewport_size({"width": 1280, "height": 900})
        if captures and engine == "chromium":
            page.select_option("#example", "tenant-membership")
            ready(page)
            page.screenshot(path=str(OUT / "screens/entity-desktop.png"))
        marker = next(d for d in docs if d["id"] == "site-topology")
        page.select_option("#example", marker["id"])
        ready(page)
        if captures and engine == "chromium":
            page.screenshot(path=str(OUT / "screens/architecture-desktop.png"))
        pixels = Image.open(BytesIO(page.locator("#art").screenshot())).convert("RGB")
        assert (
            sum(
                1 for rr, gg, bb in pixels.get_flattened_data() if max(rr, gg, bb) < 150
            )
            > 200
        )
        assert not errors and not externals, (errors, externals)
        write_json(
            OUT / f"reader-{engine}.json",
            {
                "browser": env[engine],
                "localJapaneseFonts": 0,
                "viewed": versions,
                "responsive": screen_records,
                "sameScalePaperRatios": {"width": "148/210", "height": "210/297"},
                "pairedPRHistory": True,
                "pairedMarkdownAndManualCopy": True,
                "sourceZipIdentical": True,
                "externalRequests": externals,
                "pageErrors": errors,
            },
        )
    print(engine, len(versions), len(screen_records))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True, choices=["chromium", "webkit"])
    p.add_argument("--skip-captures", action="store_true")
    args = p.parse_args()
    run(args.engine, not args.skip_captures)
