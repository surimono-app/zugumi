"""Check the RC25 compact-label reader, preserved RC24 comparisons and narrow screens."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from make_sequence_recovery_reader import BASELINE_CORE, BASELINE_CASES, manuscripts

SELECT_LABELS = r'''() => [...document.querySelectorAll('select')].map(select => {
    const style = getComputedStyle(select), canvas = document.createElement('canvas').getContext('2d');
    canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const text = select.selectedOptions[0]?.textContent ?? '';
    const available = select.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    const measured = canvas.measureText(text).width;
    return {id: select.id, text, available, measured, fits: measured <= available + 1};
})'''


def check(browser, source, output, strict):
    manifest = manuscripts()
    output.parent.mkdir(parents=True, exist_ok=True)
    expected = [case["id"] for case in manifest]
    kinds = list(dict.fromkeys(case["type"] for case in manifest))
    rows, comparisons, diagnosed_comparisons = [], [], []
    with browser_session(engine=browser, strict=strict) as (ctx, env, network):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(source.resolve().as_uri())
        data = json.loads(page.locator("#records").text_content())
        page.wait_for_function("""[...document.fonts].some(f =>
            f.family.replace(/^["']|["']$/g, '') === 'Zugumi Engineering Sans' && f.status === 'loaded')""")
        assert list(data) == expected
        assert json.loads((ROOT / "package.json").read_text())["version"] in page.locator(".release").inner_text()
        assert page.locator("article").evaluate_all("cards => cards.map(card => card.id)") == expected
        assert {id_ for id_, record in data.items() if record["baselineFigures"]} == set(BASELINE_CASES)

        def loaded_image(image, expected_source):
            # A paper change can cancel WebKit's previous lazy-image decode.
            # Wait for the requested resource, rather than the prior image's
            # in-flight decoder, before checking the displayed SVG.
            expect(image).to_have_attribute("src", expected_source)
            image.scroll_into_view_if_needed()
            handle = image.element_handle()
            try:
                ready = page.wait_for_function(
                    "image => image.complete && image.naturalWidth > 0 && "
                    "image.currentSrc === new URL(image.getAttribute('src'), document.baseURI).href",
                    arg=handle,
                )
                ready.dispose()
                image.evaluate("img => img.decode()")
            finally:
                handle.dispose()

        for case in manifest:
            record = data[case["id"]]
            assert record["type"] == case["type"]
            wide = case["id"] in BASELINE_CASES and case["type"] in ("stateDiagram-v2", "erDiagram")
            assert page.locator("#" + case["id"]).evaluate("card => card.classList.contains('wide')") == wide
            for paper, old in record["baselineFigures"].items():
                assert old["coreSHA256"] == BASELINE_CORE and paper in ("A4", "A5")
                assert old["sourceSHA256"] == sha256(case["sourcePath"].read_bytes()).hexdigest()
                assert old["svgSHA256"] == sha256((source.parent / old["image"]).read_bytes()).hexdigest()
        for width, font_size in [(1440, 16), (390, 16), (320, 32)]:
            page.set_viewport_size({"width": width, "height": 900})
            page.evaluate("size => document.documentElement.style.fontSize = size + 'px'", font_size)
            for paper in ("A4", "A5"):
                page.locator("#paper").select_option(paper)
                selection_labels = page.evaluate(SELECT_LABELS)
                assert all(item['fits'] for item in selection_labels), (width, font_size, paper, 'selection text clipped', selection_labels)
                expect(page.locator("#count")).to_contain_text(str(len(data)) + " 原稿を表示")
                for id_, record in data.items():
                    card = page.locator("#" + id_)
                    result = record["papers"][paper]
                    if id_ in BASELINE_CASES and record["type"] in ("stateDiagram-v2", "erDiagram"):
                        art_height = card.locator(".art").evaluate("el => el.getBoundingClientRect().height")
                        assert 11 * font_size - .1 <= art_height <= 20 * font_size + .1, (id_, width, art_height)
                    expect(card.locator(".measure")).to_contain_text(result["state"])
                    image = card.locator(".art img")
                    if result["image"]:
                        loaded_image(image, result["image"])
                        assert image.evaluate("img => img.naturalWidth > 0")
                        assert image.get_attribute("src") == result["image"]
                        expect(card.locator(".art p")).to_be_hidden()
                    else:
                        expect(image).to_be_hidden()
                        expect(card.locator(".art p")).to_be_visible()
                        expect(card.locator(".save")).to_be_hidden()
                        if id_ in BASELINE_CASES and record["type"] in ("stateDiagram-v2", "erDiagram"):
                            inside = card.locator(".art").evaluate("""el => {
                                const frame = el.getBoundingClientRect(), text = el.querySelector('p').getBoundingClientRect();
                                return text.left >= frame.left - .1 && text.right <= frame.right + .1 &&
                                  text.top >= frame.top - .1 && text.bottom <= frame.bottom + .1;
                            }""")
                            assert inside, (id_, width, font_size, "diagnostic text clipped")
                    assert "focusPaper=" + paper in card.locator(".compare").get_attribute("href")
                overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                for id_ in BASELINE_CASES:
                    card = page.locator("#" + id_)
                    old = data[id_]["baselineFigures"][paper]
                    card.locator(".baseline summary").click()
                    image = card.locator(".baseline-art img")
                    loaded_image(image, old["image"])
                    assert image.get_attribute("src") == old["image"]
                    assert image.evaluate("img => img.naturalWidth > 0")
                    if data[id_]["papers"][paper]["image"]:
                        areas = card.evaluate("""card => {
                            const current = card.querySelector('.art img').getBoundingClientRect();
                            const before = card.querySelector('.baseline-art img').getBoundingClientRect();
                            return {current: [current.width, current.height], before: [before.width, before.height]};
                        }""")
                        assert all(abs(a - b) < .1 for a, b in zip(areas['current'], areas['before'])), (id_, width, areas)
                        comparisons.append({"id": id_, "paper": paper, "width": width, "image": old["image"], "displayAreas": areas})
                    else:
                        expect(card.locator(".art img")).to_be_hidden()
                        expect(card.locator(".art p")).to_be_visible()
                        size = image.evaluate("image => { const r=image.getBoundingClientRect(); return [r.width,r.height]; }")
                        assert all(value > 0 for value in size), (id_, width, size)
                        diagnosed_comparisons.append({"id": id_, "paper": paper, "width": width, "image": old["image"], "baselineSize": size, "diagnosticVisible": True})
                    expect(card.locator(".baseline-measure")).to_contain_text(paper + " ・ " + old["size"])
                    overflow = max(overflow, page.evaluate("document.documentElement.scrollWidth - innerWidth"))
                    card.locator(".baseline summary").click()
                missing = page.evaluate("""() => {
                    const available = new Set(ZugumiEngineeringFont.codepoints);
                    return [...new Set(document.body.innerText)].filter(c => c.trim() && !available.has(c.codePointAt(0)));
                }""")
                assert not missing, (paper, missing)
                assert overflow <= 1, (width, font_size, paper, overflow)
                rows.append({"width": width, "fontPx": font_size, "paper": paper, "horizontalOverflow": overflow, "missingGlyphs": missing, "selectionLabels": selection_labels})
        for kind in kinds:
            page.locator("#type").select_option(kind)
            assert all(item['fits'] for item in page.evaluate(SELECT_LABELS)), (kind, 'selection text clipped')
            count = sum(record["type"] == kind for record in data.values())
            expect(page.locator("article:visible")).to_have_count(count)
            assert "type=" + kind in page.url
        page.locator("#type").select_option("sequenceDiagram")
        selected = next(record for record in data.values() if record["type"] == "sequenceDiagram")
        page.locator("#search").fill(selected["title"])
        expect(page.locator("article:visible")).to_have_count(sum(record["type"] == "sequenceDiagram" and selected["title"] in record["search"] for record in data.values()))
        assert page.locator("article:visible").count() > 0
        page.locator("#search").fill("該当しない原稿XYZ")
        expect(page.locator("#empty")).to_be_visible()
        expect(page.locator("article:visible")).to_have_count(0)
        page.locator("#search").fill("")
        page.locator("#type").select_option("")
        expect(page.locator("#empty")).to_be_hidden()
        page.set_viewport_size({"width": 1440, "height": 1050})
        page.evaluate("document.documentElement.style.fontSize = '16px'; scrollTo(0, 0)")
        page.screenshot(path=output.with_suffix(".png"))
        assert not errors and not network, (errors, network)
        write_json(output, {
            "browser": env, "strictEnvironment": strict, "cases": len(data),
            "generatorSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "layout": rows, "search": True, "typeFilter": kinds,
            "baselineComparisons": comparisons, "pageErrors": errors, "externalRequests": network,
            "diagnosedBaselineComparisons": diagnosed_comparisons,
            "pageSHA256": sha256(source.read_bytes()).hexdigest(),
            "fontSHA256": sha256((ROOT / "evidence/rc10/systems/editor-font.js").read_bytes()).hexdigest(),
            "measurementsSHA256": sha256((source.parent / "cases/current-chromium.json").read_bytes()).hexdigest(),
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default="chromium", choices=["chromium", "webkit"])
    parser.add_argument("--page", type=Path, default=ROOT / "evidence/rc25/index.html")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    check(args.browser, args.page, args.output, args.strict_environment)
