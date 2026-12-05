"""Operate the printed workbench using its public folding controls and saved recipes."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import download, open_page, settled


def verify(engine):
    with tempfile.TemporaryDirectory() as name:
        base = Path(name)
        with (
            without_japanese_fonts(base),
            browser_session(
                engine=engine, viewport={"width": 390, "height": 844}, touch=True
            ) as (ctx, meta, requests),
        ):
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            open_page(
                page, ROOT, "manuscript=proof-lr&theme=shoseki&mode=proof&engine=print&view=paper"
            )
            settled(page)
            a5 = page.locator('[data-size="A5"]')

            def dimensions():
                return a5.locator(".dimensions").inner_text()

            # This fitted horizontal manuscript is still too elongated at A5. UI auto
            # must preserve the SDK's default eligibility even without a checkbox.
            assert page.locator("#paper-fold").input_value() == "auto"
            assert "行に折り返し" in dimensions(), dimensions()
            auto = dimensions()
            paper_scale = lambda size: page.locator(
                f'[data-size="{size}"] .paper'
            ).evaluate("el=>Number(el.style.getPropertyValue('--preview-scale'))")
            fitted_scale = paper_scale("A5")
            assert fitted_scale > paper_scale("A4") * 1.35
            page.locator("#same-scale").check()
            assert (
                abs(paper_scale("A5") - paper_scale("A4")) < 0.0001
                and dimensions() == auto
            )
            page.locator("#same-scale").uncheck()
            assert abs(paper_scale("A5") - fitted_scale) < 0.0001
            page.locator("#paper-fold").select_option("manual")
            page.locator("#fold-lanes").select_option("3")
            page.locator("#fold-style").select_option("return")
            settled(page)
            assert "3行に折り返し（先頭へ戻る）" in dimensions(), dimensions()
            page.locator("#open-editor").click()
            record = json.loads(download(page, "#download-recipe", base).read_bytes())
            assert (
                record["version"],
                record["paperFold"],
                record["paperFoldLanes"],
                record["paperFoldStyle"],
            ) == (4, "manual", 3, "return")

            def restore(recipe):
                page.locator("#import-file").set_input_files(
                    {
                        "name": "paper.zugumi.json",
                        "mimeType": "application/json",
                        "buffer": json.dumps(recipe).encode(),
                    }
                )

            page.locator("#fold-style").select_option("snake")
            settled(page)
            assert "3行に折り返し（蛇行）" in dimensions(), dimensions()
            restore(record)
            expect(page.locator("#fold-style")).to_have_value("return", timeout=120000)
            settled(page)
            assert "3行に折り返し（先頭へ戻る）" in dimensions()
            restore({**record, "paperFoldLanes": 0})
            expect(page.locator("#draft-state")).to_contain_text("paperFoldLanes", timeout=120000)
            assert (
                page.locator("#fold-lanes").input_value() == "3"
                and "3行" in dimensions()
            )
            # Select an infeasible count and ensure the displayed proof explains the result.
            page.locator("#manuscript").select_option("pocket-decisions")
            page.locator("#fold-lanes").select_option("8")
            settled(page)
            assert a5.locator('[data-code="paper-fold-unavailable"]').count() == 1, (
                dimensions()
            )
            page.locator("#paper-fold").select_option("off")
            settled(page)
            assert (
                page.locator("#fold-lanes-field").is_hidden()
                and page.locator("#fold-style-field").is_hidden()
            )
            assert (
                "折り返し" not in dimensions()
                and a5.locator(".drawing svg").count() == 1
            )
            page.locator("#manuscript").select_option("proof-tb")
            page.locator("#paper-fold").select_option("manual")
            page.locator("#fold-lanes").select_option("3")
            settled(page)
            assert "3列に折り返し" in dimensions(), dimensions()
            # Legacy version 3 means snake when there is no new style property.
            legacy = {
                k: v
                for k, v in record.items()
                if k not in ("paperFoldStyle", "paperFoldLanes")
            }
            legacy.update(version=3, paperFold="branches")
            restore(legacy)
            expect(page.locator("#paper-fold")).to_have_value("branches", timeout=120000)
            settled(page)
            assert page.locator("#fold-style").input_value() == "snake"
            assert not errors and not requests, (errors, requests)
            return {
                "browser": meta[engine],
                "version": page.evaluate("Zugumi.version"),
                "bundleSHA256": bundle_hashes(),
                "comparisonSHA256": comparison_hashes(),
                "auto": auto,
                "manualModes": ["3行・蛇行", "3行・先頭へ戻る", "3列・先頭へ戻る"],
                "invalidCountRejected": True,
                "unavailableCountDiagnosed": True,
                "savedRecipeVersion": record["version"],
                "legacyRecipeStyle": "snake",
                "viewport": [390, 844],
                "mobileA5ScaleGain": fitted_scale / paper_scale("A4"),
                "pageErrors": errors,
                "externalRequests": len(requests),
            }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    write_json(args.output, verify(args.browser))
