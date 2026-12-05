"""Exercise per-paper height, saved conditions and proof-mode limits through the offline page."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET

import fitz

from inspect_workbench import (
    ROOT,
    browser_session,
    download,
    open_page,
    settled,
    write_json,
)
from browser_env import bundle_hashes, comparison_hashes, render
from review_print_geometry import NS, inspect as inspect_print


def printed_svg(xml):
    """Collect actual print geometry and text, excluding optional embedded font files."""
    root = ET.fromstring(xml)
    diagram = root.find(f".//{NS}g[@data-zugumi-print]")
    assert diagram is not None
    # Mermaid assigns fresh local marker IDs on each render. Preserve their
    # definitions and references while making an unchanged drawing comparable.
    markers = {}
    for index, marker in enumerate(diagram.iter(NS + "marker")):
        old = marker.attrib["id"]
        marker.set("id", f"marker-{index}")
        markers[f"url(#{old})"] = f"url(#marker-{index})"
    assert markers
    edges = diagram.findall(f".//{NS}g[@data-edge]/{NS}path")
    assert len(edges) == 14
    for path in edges:
        path.set("marker-end", markers[path.attrib["marker-end"]])
    assert len(diagram.findall(f".//{NS}g[@data-node]")) == 14
    labels = ["".join(e.itertext()) for e in diagram.iter(NS + "text")]
    assert {
        "比較できる過去記事がある場合",
        "特集の構成を決める",
        "配布部数を記録する",
    } <= set(labels)
    drawing = ET.canonicalize(ET.tostring(diagram, encoding="unicode")).encode()
    return {
        "sizePt": [
            float(root.attrib[k].removesuffix("pt")) for k in ("width", "height")
        ],
        "viewBox": [float(v) for v in root.attrib["viewBox"].split()],
        "drawingSha256": sha256(drawing).hexdigest(),
    }


def save_sheet(page, folder, size, limit, theme="shiokaze"):
    column = f'.column[data-size="{size}"]'
    live = page.locator(f"{column} .drawing svg").evaluate(
        "svg => new XMLSerializer().serializeToString(svg)"
    )
    visible = printed_svg(live)
    saved = download(page, f"{column} a.save", folder)
    suffix = f"-{size}h{limit:g}mm" if limit is not None else ""
    assert saved.name == f"field-notes-print-{theme}{suffix}-{size}.svg", saved.name
    exported = printed_svg(saved.read_bytes())
    assert exported == visible, (saved.name, exported, visible)
    height_mm = exported["sizePt"][1] * 25.4 / 72
    if limit is not None:
        assert abs(height_mm - limit) < 0.025, (saved.name, height_mm, limit)
    return {
        "filename": saved.name,
        "exportedHeightMm": round(height_mm, 4),
        **exported,
    }


def compare_other_renderer(page, folder, size, limit):
    # Beautiful keeps its native layout; the preview fits that SVG to the available
    # height. Saving it must preserve its original sizes as well as its text and paths.
    sheet = f'.column[data-size="{size}"]'
    live = page.locator(f"{sheet} .drawing svg").evaluate(
        "svg => new XMLSerializer().serializeToString(svg)"
    )
    saved = download(page, f"{sheet} a.save", folder)
    assert saved.name == f"field-notes-beautiful-shoseki-{size}h{limit:g}mm-{size}.svg"

    def artwork(xml):
        root = ET.fromstring(xml)
        for child in list(root):
            # The portable file may embed font CSS and its attribution ahead of the drawing.
            if child.tag == NS + "metadata" or (
                child.tag == NS + "style" and "@font-face" in (child.text or "")
            ):
                root.remove(child)
        return ET.canonicalize(ET.tostring(root, encoding="unicode"))

    exported = saved.read_bytes()
    assert artwork(exported) == artwork(live), saved.name
    root = ET.fromstring(exported)
    width, height = (
        float(root.attrib[key].removesuffix("pt")) * 25.4 / 72
        for key in ("width", "height")
    )
    max_width = 180 if size == "A4" else 118
    scale = page.locator(f"{sheet} .drawing").evaluate(
        "e => new DOMMatrixReadOnly(getComputedStyle(e).transform).a"
    )
    assert abs(scale - min(1, max_width / width, limit / height)) < 0.00001
    assert height > limit and 0 < scale < 1, (size, height, scale)
    return {
        "filename": saved.name,
        "nativeHeightMm": round(height, 4),
        "previewScale": round(scale, 6),
        "onPageHeightMm": round(height * scale, 4),
    }


def switch_with_height(page, folder, limits, original):
    def select(control, value):
        page.locator("#" + control).select_option(value)
        settled(page)
        for size, limit in limits.items():
            assert page.locator("#height-" + size.lower()).input_value() == f"{limit:g}"
            cap = page.locator(f'.column[data-size="{size}"] .area-spec').inner_text()
            assert f"図の上限 {limit:g} mm" in cap, cap

    select("theme", "shoseki")
    changed = {
        size: save_sheet(page, folder, size, limit, "shoseki")
        for size, limit in limits.items()
    }
    assert all(
        changed[size]["drawingSha256"] != original[size]["drawingSha256"]
        for size in limits
    )
    select("engine", "beautiful")
    assert page.locator(".drawing svg").count() == 0
    assert page.locator("a.save[href]").count() == 0
    # Use the actual on-screen action for a failed proof. The two sheets then
    # share a theme but use different scale factors from their two height limits.
    page.locator(".show-view").first.click()
    settled(page)
    assert page.locator("#mode").input_value() == "view"
    view = {
        size: compare_other_renderer(page, folder, size, limit)
        for size, limit in limits.items()
    }
    select("engine", "print")
    select("theme", "shiokaze")
    select("mode", "proof")
    restored = {
        size: save_sheet(page, folder, size, limit) for size, limit in limits.items()
    }
    assert restored == original
    return {
        "bookTheme": changed,
        "beautifulRejectedInProof": True,
        "beautifulInView": view,
        "restoredOriginalFiles": True,
    }


def one_printed_sheet(page, browser, size):
    page.emulate_media(media="print")
    try:
        assert page.locator(".column:visible").count() == 1
        assert page.locator(".column:visible").get_attribute("data-size") == size
        if browser != "chromium":
            return {"paper": size, "printCss": True}
        with fitz.open(
            stream=page.pdf(prefer_css_page_size=True), filetype="pdf"
        ) as pdf:
            assert len(pdf) == 1
            p = pdf[0]
            actual = [p.rect.width * 25.4 / 72, p.rect.height * 25.4 / 72]
            expected = [210, 297] if size == "A4" else [148, 210]
            assert all(
                abs(a - b) < 0.5 for a, b in zip(actual, expected, strict=True)
            ), actual
            text = "".join(p.get_text().split())
            assert (
                "配布部数を記録する" in text
                and "未生成" not in text
                and not p.get_images()
            )
            return {
                "paper": size,
                "printCss": True,
                "pdfPages": 1,
                "pageMm": [round(v, 2) for v in actual],
            }
    finally:
        page.emulate_media(media="screen")


def check(engine, project):
    with (
        tempfile.TemporaryDirectory() as temp,
        browser_session(engine=engine) as (ctx, env, network),
    ):
        page = ctx.new_page()
        open_page(
            page,
            project,
            "manuscript=field-notes&engine=print&theme=shiokaze&mode=proof",
        )
        assert page.locator("#open-height").count() == 1, "図の高さを指定する操作がない"
        page.locator("#open-height").click()
        a4, a5 = (page.locator("#height-" + size) for size in ("a4", "a5"))

        def heights():
            return page.locator(".column").evaluate_all(
                """cols => Object.fromEntries(cols.map(c => [
                  c.querySelector('h2').textContent,
                  c.querySelector('.drawing svg')?.getAttribute('height') ?? null]))"""
            )

        folder = Path(temp)
        downloads = {}
        initial = heights()
        assert all(initial.values())
        a4.fill("220")
        page.locator("#apply-height").click()
        settled(page)
        long_height = float(heights()["A4"].removesuffix("pt")) * 25.4 / 72
        assert 219 <= long_height <= 220.02, ("A4", long_height)
        assert heights()["A5"] == initial["A5"]
        downloads["manualA4"] = save_sheet(page, folder, "A4", 220)
        downloads["automaticA5"] = save_sheet(page, folder, "A5", None)
        a4.fill("")
        # Both browser engines accept a tiny decimal tolerance on step="0.1".
        a5.fill("172.000000001")
        page.locator("#apply-height").click()
        settled(page)
        assert a5.input_value() == "172", a5.input_value()
        constrained = heights()
        assert constrained["A4"] == initial["A4"]
        assert constrained["A5"] and constrained["A5"] != initial["A5"]
        assert "172 mm" in page.locator(".area-spec").last.inner_text()
        downloads["automaticA4"] = save_sheet(page, folder, "A4", None)
        downloads["manualA5"] = save_sheet(page, folder, "A5", 172)
        assert (
            downloads["manualA4"]["drawingSha256"]
            != downloads["automaticA4"]["drawingSha256"]
        )
        assert (
            downloads["manualA5"]["drawingSha256"]
            != downloads["automaticA5"]["drawingSha256"]
        )
        page.locator("#open-editor").click()
        file = download(page, "#download-recipe", folder)
        recipe = json.loads(file.read_text())
        assert recipe["version"] == 2 and recipe["heightMm"] == {"A5": 172}

        def restore(obj):
            page.locator("#import-file").set_input_files(
                {
                    "name": "height.zugumi.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(obj).encode(),
                }
            )
            page.wait_for_function(
                "() => /読み込みました|適用できません/.test(document.getElementById('draft-state').textContent)"
            )
            settled(page)

        restore({**recipe, "heightMm": {"A5": 181}})
        assert "適用できません" in page.locator("#draft-state").inner_text()
        assert heights() == constrained
        old = {k: v for k, v in recipe.items() if k != "heightMm"}
        old["version"] = 1
        page.locator("#open-height").click()
        a5.fill("170")
        assert "高さ" in page.locator("#pending").inner_text()
        assert page.locator("#download-recipe").is_disabled()
        assert heights() == constrained
        page.locator("#open-editor").click()
        restore(old)
        assert heights() == initial and a5.input_value() == ""
        page.locator("#undo-import").click()
        settled(page)
        assert heights() == constrained and a5.input_value() == "170"
        assert page.locator("#download-recipe").is_disabled()
        page.locator("#open-height").click()
        a4.fill("268")
        page.locator("#apply-height").click()
        assert a4.evaluate("e=>e.validity.rangeOverflow") and heights() == constrained
        a4.fill("")
        a5.fill("50")
        page.locator("#apply-height").click()
        settled(page)
        assert heights()["A5"] is None and heights()["A4"] == initial["A4"]
        assert (
            "mm" in page.locator(".column").last.locator(".proof-reason").inner_text()
        )
        assert page.locator(".column").last.locator(".reference-slot img").count() == 0
        failed_link = page.locator('.column[data-size="A5"] a.save')
        assert (
            not failed_link.is_visible() and failed_link.get_attribute("href") is None
        )
        assert failed_link.get_attribute("download") is None
        downloads["unaffectedA4"] = save_sheet(page, folder, "A4", None)
        assert downloads["unaffectedA4"] == downloads["automaticA4"]
        printed = {"rejectedA5": one_printed_sheet(page, engine, "A4")}
        # Recover from the failed A5 with two different fractional limits. Each
        # downloaded file must describe its own sheet, never the other sheet or the old integer limit.
        a4.fill("220.3")
        a5.fill("171.5")
        page.locator("#apply-height").click()
        settled(page)
        downloads["recoveredA4"] = save_sheet(page, folder, "A4", 220.3)
        downloads["recoveredA5"] = save_sheet(page, folder, "A5", 171.5)
        assert (
            downloads["recoveredA4"]["drawingSha256"]
            != downloads["manualA4"]["drawingSha256"]
        )
        assert (
            downloads["recoveredA5"]["drawingSha256"]
            != downloads["manualA5"]["drawingSha256"]
        )
        switched = switch_with_height(
            page,
            folder,
            {"A4": 220.3, "A5": 171.5},
            {"A4": downloads["recoveredA4"], "A5": downloads["recoveredA5"]},
        )
        # Reject only A4 for its physical height, using the actual field instead of a mocked font refusal.
        a4.fill("120")
        page.locator("#apply-height").click()
        settled(page)
        assert heights()["A4"] is None
        assert (
            float(heights()["A5"].removesuffix("pt"))
            == downloads["recoveredA5"]["sizePt"][1]
        )
        assert (
            "120 mm"
            in page.locator('.column[data-size="A4"] .proof-reason').inner_text()
        )
        assert not page.locator('.column[data-size="A4"] a.save').is_visible()
        printed["rejectedA4"] = one_printed_sheet(page, engine, "A5")
        page.locator("#reset-height").click()
        settled(page)
        assert heights() == initial and a5.input_value() == ""
        downloads["resetA5"] = save_sheet(page, folder, "A5", None)
        assert downloads["resetA5"] == downloads["automaticA5"]
        page.locator("#open-editor").click()
        restore(recipe)
        assert heights() == constrained and a5.input_value() == "172"
        downloads["restoredA5"] = save_sheet(page, folder, "A5", 172)
        assert downloads["restoredA5"] == downloads["manualA5"]
        # A host may have its own pt-to-pixel convention. Keep the requested
        # physical height and readable ink sizes after applying its scale.
        host_scales = []
        theme = json.loads((project / "fixtures/themes/shiokaze.json").read_text())
        for scale in (0.67, 0.8, 1.0, 1.25, 1.5):
            result = render(
                page,
                theme=theme,
                mode="proof",
                fillPaperHeight=True,
                paper={
                    "widthPt": 180 * 72 / 25.4,
                    "heightPt": 220 * 72 / 25.4,
                    "plannedScale": scale,
                },
            )
            assert result["ok"], result.get("diagnostics")
            layout = inspect_print(result)
            assert layout["fits"] and abs(layout["heightMm"] - 220) < 0.025
            assert layout["totalBends"] == 4 and layout["minimumEdgeLabelPt"] >= 7.499
            assert abs(layout["minimumRulePt"] - 0.65) < 0.001
            host_scales.append(
                {
                    "plannedScale": scale,
                    "heightMm": layout["heightMm"],
                    "conditionTextPt": layout["minimumEdgeLabelPt"],
                    "rulePt": layout["minimumRulePt"],
                }
            )
        assert not network
        return {
            "bundleSHA256": bundle_hashes(project),
            "comparisonSHA256": comparison_hashes(project),
            "environment": env,
            "defaultHeight": initial,
            "limitedHeight": constrained,
            "stretchedA4Mm": round(long_height, 3),
            "hostScales": host_scales,
            "svgDownloads": downloads,
            "heightAfterSelectionChanges": switched,
            "partiallyRejectedSheets": printed,
            "roundTrip": True,
            "oldRecipe": True,
            "invalidRecipe": True,
            "proofOverflow": True,
            "partiallyRejectedPrintChecked": engine == "chromium",
            "externalRequests": network,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    cli.add_argument("--project", type=Path, default=ROOT)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    result = check(args.browser, args.project)
    if args.output:
        write_json(args.output, result)
    else:
        print(json.dumps(result, ensure_ascii=False))
