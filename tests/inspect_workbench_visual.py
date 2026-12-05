"""Inspect real desktop and touch layouts, the enlarged SVG, and the print path."""

import argparse
import json
import tempfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

import fitz
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    download,
    open_page,
    settled,
    write_json,
)
from PIL import Image, ImageChops


def shot(page_or_element, folder, name):
    if folder:
        folder.mkdir(exist_ok=True, parents=True)
        page_or_element.screenshot(path=folder / name)
        return name
    return None


def pixels_with_embedded_face(page, downloaded_svg):
    """Compare the real loupe to an otherwise identical SVG with its embedded WOFF removed."""
    root = ET.parse(downloaded_svg).getroot()
    rules = [
        el
        for el in root
        if el.tag.endswith("}style") and "@font-face" in (el.text or "")
    ]
    assert rules, "This run needs a system without a Japanese face."
    for el in rules:
        root.remove(el)
    img = page.locator("#loupe-image")
    img.evaluate("im => im.decode()")
    original = Image.open(BytesIO(img.screenshot())).convert("RGB")
    page.evaluate(
        """async svg=>{
      const im=document.querySelector('#loupe-image');
      im.dataset.original=im.src;
      im.src=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
      await im.decode();
    }""",
        ET.tostring(root, encoding="unicode"),
    )
    stripped = Image.open(BytesIO(img.screenshot())).convert("RGB")
    page.evaluate("""async ()=>{
      const im=document.querySelector('#loupe-image');
      const test=im.src; im.src=im.dataset.original; delete im.dataset.original;
      await im.decode(); URL.revokeObjectURL(test);
    }""")
    assert original.size == stripped.size, (original.size, stripped.size)
    difference = ImageChops.difference(original, stripped).convert("L")
    count = sum(difference.histogram()[8:])
    assert count > 100, {"changedPixels": count, "imageSize": original.size}
    return {"changedPixelsOver7": count, "imageSize": original.size}


def print_pages(page):
    data = page.pdf(prefer_css_page_size=True, print_background=True)
    with fitz.open(stream=data, filetype="pdf") as pdf:
        dimensions = [(round(p.rect.width, 2), round(p.rect.height, 2)) for p in pdf]
        assert len(pdf) == 2, (len(pdf), dimensions)
        for sheet, (w, h) in zip(pdf, [(210, 297), (148, 210)]):
            assert (
                abs(sheet.rect.width * 25.4 / 72 - w) < 0.6
                and abs(sheet.rect.height * 25.4 / 72 - h) < 0.6
            )
        labels = ["".join(p.get_text().split()) for p in pdf]
        assert all("校正" in x and "確認" in x for x in labels), labels
    return data, labels, dimensions


def run(engine, project, captures):
    pictures = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with (
            without_japanese_fonts(tmp),
            browser_session(engine=engine) as (ctx, meta, network),
        ):
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            query = "manuscript=proof-loop&engine=print&theme=aizuri&mode=proof"
            open_page(page, project, query)
            assert page.locator(".drawing svg").count() == 2, page.locator(
                ".failure"
            ).all_text_contents()
            assert page.locator("#theme option").count() == 8
            page.locator("#open-appearance").focus()
            page.keyboard.press("Enter")
            assert (
                page.locator("#open-appearance").get_attribute("aria-expanded")
                == "true"
            )
            page.locator("#rule-pt").select_option("0.8")
            page.locator("#edge-finish").select_option("round")
            settled(page)
            assert page.locator(".drawing svg").count() == 2
            pictures.append(shot(page, captures, engine + "-desktop.png"))
            svg = download(page, '[data-size="A5"] .save', tmp)
            page.locator('[data-size="A5"] .inspect-svg').click()
            assert page.locator("#loupe").is_visible()
            page.locator("#zoom-level").select_option("150")
            pictures.append(
                shot(page.locator("#loupe"), captures, engine + "-loupe.png")
            )
            loupe = pixels_with_embedded_face(page, svg)
            page.emulate_media(media="print")
            assert page.locator("#loupe").is_visible() is False
            assert page.locator("#papers .column:visible").count() == 2
            assert not page.locator(".tool-row:visible,.tool-panel:visible").count()
            printed = None
            if engine == "chromium":
                data, labels, dimensions = print_pages(page)
                printed = {
                    "pages": 2,
                    "sizesPt": dimensions,
                    "renderedFrom": "comparison with loupe open",
                }
                if captures:
                    (captures / "proof-loop-preview.pdf").write_bytes(data)
            page.emulate_media(media="screen")
            page.keyboard.press("Escape")
            assert page.locator("#loupe").is_visible() is False
            page.locator("#open-editor").click()
            draft = page.locator("#draft")
            draft.fill(draft.input_value() + "\n%% pending change")
            assert (
                page.locator("#pending").is_visible()
                and not page.locator(".save:visible").count()
            )
            page.emulate_media(media="print")
            note = page.locator(".running span").first.evaluate(
                "el=>getComputedStyle(el,'::after').content"
            )
            assert "未反映" in note, note
            if engine == "chromium":
                _, labels, _ = print_pages(page)
                assert all("未反映" in line for line in labels), labels
            page.emulate_media(media="screen")
            assert not errors and not network, (errors, network)
        with browser_session(
            engine=engine, touch=True, viewport={"width": 390, "height": 844}
        ) as (ctx, _, network):
            page = ctx.new_page()
            page.on("pageerror", lambda err: errors.append(str(err)))
            open_page(page, project, query)
            bounds = []
            for width in (320, 390, 690, 844):
                page.set_viewport_size({"width": width, "height": 844})
                page.evaluate(
                    "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
                )
                measured = page.evaluate("""()=>{
                    const cols=[...document.querySelectorAll('.column')].map(c=>c.getBoundingClientRect());
                    return {viewport:innerWidth, actual:document.documentElement.scrollWidth,
                      firstTop:cols[0].top,secondTop:cols[1].top, panel:document.querySelector('#open-editor').getBoundingClientRect().height};
                }""")
                assert measured["viewport"] == width and measured["actual"] <= width, (
                    width,
                    measured,
                )
                if width <= 690:
                    assert page.locator("#theme").bounding_box()["height"] >= 44
                    assert (
                        measured["secondTop"] > measured["firstTop"] + 100
                        and measured["panel"] >= 44
                    )
                bounds.append(measured)
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#open-appearance").tap()
            assert page.locator("#appearance-panel").is_visible()
            page.locator("#node-fill").select_option("#e5efed")
            settled(page)
            first = page.locator('[data-size="A4"] .inspect-svg')
            first.tap()
            page.locator("#zoom-level").select_option("300")
            stage = page.locator("#loupe-stage")
            assert stage.evaluate("e => e.scrollWidth>e.clientWidth")
            stage.focus()
            page.keyboard.press("ArrowRight")
            page.wait_for_function(
                "() => document.querySelector('#loupe-stage').scrollLeft>0"
            )
            page.locator("#zoom-level").select_option("fit")
            page.wait_for_function(
                "() => {const s=document.querySelector('#loupe-stage'); return s.scrollWidth<=s.clientWidth+1 && s.scrollHeight<=s.clientHeight+1}"
            )
            # Let the pointer tap highlight fade before recording the settled dialog.
            page.wait_for_timeout(550)
            pictures.append(shot(page, captures, engine + "-phone.png"))
            page.locator("#close-loupe").tap()
            assert not page.locator("#loupe").is_visible()
            assert not errors and not network, (errors, network)
    return {
        "browser": engine,
        "version": meta[engine],
        "screenshots": list(filter(None, pictures)),
        "touchWidths": bounds,
        "enlargedSvgWOFF": loupe,
        "print": printed,
        "dirtyPrintMarker": note,
        "externalRequests": [],
        "pageErrors": [],
        "comparisonSHA256": comparison_hashes(project),
        "bundleSHA256": bundle_hashes(project),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--captures", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.browser, args.project.resolve(), args.captures)
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
