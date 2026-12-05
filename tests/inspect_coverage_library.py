"""Open a corpus manuscript from the packaged gallery and restore its recipe in the ordinary workbench."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from inspect_workbench import ROOT, download, open_page, settled
from inspect_portable_preview import without_japanese_fonts
from browser_env import browser_session, bundle_hashes, comparison_hashes, write_json
from review_print_geometry import digest


def check(browser, project):
    source_dir = project / "fixtures/coverage"
    manifest = json.loads((source_dir / "manifest.json").read_text())["cases"]
    directory = project / "evidence/rc6"
    gallery = directory / "gallery.html"
    expected = {c["id"] for c in manifest}
    with (
        TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=browser) as (ctx, env, net),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        # A specimen is addressable by ID even before the static gallery is consulted.
        sample = next(c for c in manifest if c["id"] == "archive-handoff")
        choice = "case-" + sample["id"]
        open_page(
            page,
            project,
            "manuscript=" + choice + "&engine=print&mode=proof&theme=shiokaze",
        )
        assert page.locator("#manuscript").input_value() == choice, (
            "検証原稿の直接リンクが別原稿を表示した"
        )
        assert page.locator(".drawing svg").count() == 2
        assert (
            page.locator("#source").text_content()
            == (source_dir / (sample["id"] + ".mmd")).read_text()
        )
        page.locator("#open-editor").click()
        recipe = download(page, "#download-recipe", Path(tmp))
        assert json.loads(recipe.read_text())["manuscript"] == choice
        open_page(page, project)
        assert page.locator("#manuscript option").count() == 10
        page.locator("#open-editor").click()
        page.locator("#import-file").set_input_files(recipe)
        page.wait_for_function(
            "() => document.querySelector('#manuscript').value.startsWith('case-')"
        )
        settled(page)
        assert page.locator("#manuscript").input_value() == choice
        assert page.locator(".drawing svg").count() == 2
        page.goto(gallery.as_uri())
        live = page.locator("a[data-case]")
        assert {a.get_attribute("data-case") for a in live.all()} == expected
        search = page.locator("#query")
        search.fill("archive-handoff")
        assert page.locator("article:visible").count() == 1
        search.fill("該当する原稿なし123456")
        assert page.locator("#empty").is_visible()
        search.fill("")
        for status in ("diagnostic", "ok"):
            page.locator("#status").select_option(status)
            observed = {
                a.get_attribute("data-case")
                for a in page.locator("article:visible a[data-case]").all()
            }

            def belongs(c):
                diagnoses = [
                    c.get("expectDiagnosticByPaper", {}).get(
                        p, c.get("expectDiagnostic")
                    )
                    for p in ("A4", "A5")
                ]
                return any(diagnoses) if status == "diagnostic" else not all(diagnoses)

            assert observed == {c["id"] for c in manifest if belongs(c)}
            assert "traveling-exhibition" in observed
        page.locator("#status").select_option("")
        page.evaluate("ZugumiReaderFontsReady")
        assert all(
            page.evaluate(
                "() => [...document.fonts].some(f=>f.family=== '"
                + font
                + "' && f.status==='loaded')"
            )
            for font in ("Zugumi Reader Sans", "Zugumi Reader Serif")
        )
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        for link in page.locator("a[download]").all():
            assert Path(unquote(urlsplit(link.evaluate("a=>a.href")).path)).is_file()
        page.locator('a[data-case="archive-handoff"]').click()
        settled(page)
        assert page.locator("#manuscript").input_value() == choice
        # Gallery records are from the public renderer with Japanese system fonts.
        # Compare them with the rendered sheets of a recipient with only the bundled fonts.
        pages = json.loads((directory / "book.json").read_text())["pages"]
        results = {}
        for case in pages:
            manuscript = "case-" + case["id"]
            page.locator("#manuscript").select_option(manuscript)
            settled(page)
            assert (
                page.locator("#source").text_content()
                == (source_dir / (case["id"] + ".mmd")).read_text()
            )
            statuses = {}
            for size, expected_result in case["papers"].items():
                column = page.locator(f'section.column[data-size="{size}"]')
                svg = column.locator(".drawing svg")
                assert bool(svg.count()) == (expected_result == "ok"), (
                    case["id"],
                    size,
                    expected_result,
                )
                if expected_result == "ok":
                    assert column.locator("a.save").is_visible()
                    assert svg.locator('[data-zg-role="node"]').count() > 0
                    assert svg.locator("text").evaluate_all(
                        "els=>els.every(el=>!el.textContent.trim()||el.getBBox().width>0)"
                    )
                else:
                    failed = column.locator(".failure")
                    reason_code = failed.get_attribute("data-code")
                    assert reason_code in expected_result, (
                        case["id"],
                        size,
                        reason_code,
                        expected_result,
                    )
                    codes = column.locator(".diagnostics li").evaluate_all(
                        "els=>els.map(el=>el.dataset.code)"
                    )
                    assert all(code in codes for code in expected_result)
                    if reason_code == "paper.overflow":
                        dim = failed.get_attribute("data-dimension")
                        available = {
                            "A4": {"paper.widthPt": 180, "paper.heightPt": 267},
                            "A5": {"paper.widthPt": 118, "paper.heightPt": 180},
                        }[size][dim]
                        assert (
                            float(failed.get_attribute("data-required-pt")) * 25.4 / 72
                            > available
                        )
                    reason = column.locator(".proof-reason")
                    assert reason.is_visible() and reason.inner_text().strip(), (
                        case["id"],
                        size,
                        column.inner_text(),
                    )
                    assert not column.locator("a.save").is_visible()
                statuses[size] = "ok" if svg.count() else reason_code
            results[case["id"]] = statuses
        assert not errors and not net
        return {
            "browser": env[browser],
            "withoutJapaneseSystemFonts": True,
            "linkedManuscripts": len(expected),
            "mobileWidth": 390,
            "checkedSheets": sum(map(len, results.values())),
            "sheets": results,
            "checkedRecipe": choice,
            "gallerySHA256": digest(gallery),
            "externalRequests": net,
            "pageErrors": errors,
            "bundleSHA256": bundle_hashes(project),
            "comparisonSHA256": comparison_hashes(project),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--project", type=Path, default=ROOT)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    report = check(args.browser, args.project.resolve())
    if args.output:
        write_json(args.output, report)
    else:
        print(json.dumps(report, ensure_ascii=False))
