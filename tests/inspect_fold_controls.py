"""Use a real workbench session to fold drawings, export settings and reopen older files."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import download, edit, open_page, settled


def long_source(direction, branching=False):
    source = [f"flowchart {direction}"]
    for i in range(1, 25 if branching else 16):
        if branching and i == 6:
            source.extend(
                ["N5 -->|a| Left", "N5 -.->|b| Right", "Left --> N6", "Right --> N6"]
            )
        else:
            source.append(f"N{i - 1} --> N{i}")
    return "\n".join(source)


def verify(engine, project, screenshot=None):
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        with (
            without_japanese_fonts(base),
            browser_session(engine=engine) as (context, env, network),
        ):
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            open_page(
                page,
                project,
                "manuscript=decision&theme=sumikei&engine=print&mode=proof&paperFold=linear",
            )
            picker = page.get_by_role("combobox", name="紙面の折り返し", exact=True)
            assert picker.count() == 1 and picker.input_value() == "linear"
            elongated = page.get_by_role(
                "checkbox", name="細長く偏る図も対象にする", exact=True
            )
            assert elongated.count() == 1 and not elongated.is_checked()
            page.locator("#open-editor").click()
            source = long_source("LR")
            edit(page, source)
            a5 = page.locator('[data-size="A5"]')
            report = a5.locator(".dimensions")
            assert "行に折り返し" in report.inner_text(), (
                report.inner_text(),
                a5.locator(".proof-reason").inner_text(),
            )
            assert "-fold-linear-A5.svg" in a5.locator(".save").get_attribute(
                "download"
            )
            assert a5.locator(".drawing svg g.node").count() == 16
            assert (
                "A5" in page.locator("#status").inner_text()
                and "行" in page.locator("#status").inner_text()
            )
            first = download(page, "#download-recipe", base)
            recipe = json.loads(first.read_text())
            assert recipe["paperFold"] == "linear" and recipe["version"] == 3
            assert recipe["source"] == source and recipe["heightMm"] == {}

            def import_settings(obj):
                page.locator("#import-file").set_input_files(
                    {
                        "name": "test.zugumi.json",
                        "mimeType": "application/json",
                        "buffer": json.dumps(obj).encode(),
                    }
                )

            # Strict validation runs before modifying the currently visible drawing.
            import_settings({**recipe, "paperFold": "force"})
            page.wait_for_function(
                "() => document.getElementById('draft-state').textContent.includes('paperFold')"
            )
            assert (
                picker.input_value() == "linear"
                and "行に折り返し" in report.inner_text()
            )
            legacy = {
                k: v for k, v in recipe.items() if k not in {"heightMm", "paperFold"}
            }
            for version in (1, 2):
                item = {
                    **legacy,
                    "version": version,
                    **({"heightMm": {}} if version == 2 else {}),
                }
                import_settings(item)
                page.wait_for_function(
                    "() => document.getElementById('paper-fold').value === 'off'"
                )
                settled(page)
                assert not a5.locator(".save").is_visible()
                page.locator("#undo-import").click()
                settled(page)
                assert (
                    picker.input_value() == "linear"
                    and "行に折り返し" in report.inner_text()
                )
            second_source = long_source("TB", branching=True)
            edit(page, second_source)
            assert not a5.locator(".save").is_visible()
            assert "この折り返し条件" in a5.locator(".proof-reason").inner_text()
            picker.select_option("branches")
            settled(page)
            assert (
                "列に折り返し" in report.inner_text()
                and "分岐 1" in report.inner_text()
            ), report.inner_text()
            assert a5.locator(".drawing svg g.node").count() == 27
            assert a5.locator(".drawing svg g.edgeLabel").count() >= 2
            page.locator("#engine").select_option("beautiful")
            settled(page)
            assert picker.is_disabled() and "折り返し" not in report.inner_text()
            page.locator("#engine").select_option("print")
            settled(page)
            assert not picker.is_disabled() and picker.input_value() == "branches"
            page.locator("#open-height").click()
            page.locator("#height-a5").fill("155")
            page.locator("#apply-height").click()
            settled(page)
            page.locator("#open-editor").click()
            custom = json.loads(download(page, "#download-recipe", base).read_text())
            assert custom["paperFold"] == "branches" and custom["heightMm"] == {
                "A5": 155
            }
            import_settings(recipe)
            page.wait_for_function(
                "() => document.getElementById('paper-fold').value === 'linear'"
            )
            settled(page)
            assert (
                page.locator("#source").text_content() == source
                and "行に折り返し" in report.inner_text()
            ), (
                page.locator("#source").text_content(),
                source,
                report.inner_text(),
                page.locator("#draft-state").text_content(),
            )
            # On A4 a long figure can fit at its natural size and still occupy a very narrow column.
            a4 = page.locator('[data-size="A4"] .dimensions')
            elongated_source = (
                ROOT / "fixtures/folding/edition-branch-tb.mmd"
            ).read_text()
            edit(page, elongated_source)
            picker.select_option("branches")
            settled(page)
            assert "折り返しなし" in a4.inner_text(), a4.inner_text()
            elongated.check()
            settled(page)
            assert "列に折り返し" in a4.inner_text(), a4.inner_text()
            changed = json.loads(download(page, "#download-recipe", base).read_text())
            assert changed["paperFoldWhen"] == "elongated"
            import_settings({**changed, "paperFoldWhen": "force"})
            page.wait_for_function(
                "() => document.getElementById('draft-state').textContent.includes('paperFoldWhen')"
            )
            assert elongated.is_checked() and "列に折り返し" in a4.inner_text()
            import_settings(recipe)
            page.wait_for_function(
                "() => !document.getElementById('fold-elongated').checked"
            )
            settled(page)
            page.locator("#undo-import").click()
            settled(page)
            assert elongated.is_checked() and "列に折り返し" in a4.inner_text()
            picker.select_option("off")
            settled(page)
            assert not elongated.is_visible() and "折り返し" not in a4.inner_text()
            picker.select_option("branches")
            settled(page)
            assert elongated.is_checked() and "列に折り返し" in a4.inner_text()
            open_page(
                page,
                project,
                "manuscript=decision&engine=print&mode=proof&paperFold=branches&paperFoldWhen=elongated",
            )
            assert elongated.is_checked()
            for width in (344, 390, 768, 1280):
                page.set_viewport_size({"width": width, "height": 844})
                bounds = picker.bounding_box()
                assert (
                    bounds
                    and bounds["x"] >= 0
                    and bounds["x"] + bounds["width"] <= width
                )
                assert page.evaluate("document.documentElement.scrollWidth") <= width
            if screenshot:
                open_page(
                    page,
                    project,
                    "manuscript=fold-branch&theme=shiokaze&engine=print&mode=proof&paperFold=branches&paperFoldWhen=elongated",
                )
                assert page.locator(".drawing svg").count() == 2
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.set_viewport_size({"width": 1380, "height": 990})
                page.screenshot(path=screenshot, animations="disabled")
            page.emulate_media(media="print")
            assert (
                not page.locator("#fold-help").is_visible() and not picker.is_visible()
            )
            assert page.locator(".drawing svg:visible").count() == 2
            assert not network and not errors, (network, errors)
            return {
                "browser": env[engine],
                "directions": ["LR", "TB"],
                "acceptedRecipeVersions": [1, 2, 3],
                "checkedViewportWidths": [344, 390, 768, 1280],
                "printHidesControls": True,
                "invalidRecipePreservedDrawing": True,
                "foldConditions": ["overflow", "elongated"],
                "elongatedFitsA4BeforeAndAfterFolding": True,
                "disabledModeRetainsPreference": True,
                "bundleSHA256": bundle_hashes(project),
                "comparisonSHA256": comparison_hashes(project),
                "externalRequests": network,
                "pageErrors": errors,
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    result = verify(args.browser, args.project.resolve(), args.screenshot)
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
