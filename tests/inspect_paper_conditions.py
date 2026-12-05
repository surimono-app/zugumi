"""Exercise authored conditional layout, mobile proofs and SVG placement from the actual workbench."""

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
from inspect_workbench import download, edit, open_page, settled

SOURCE = """flowchart LR
%% zugumi: fold=off fit=fixed
%% zugumi: [width<=125mm] lanes=3 fit=auto
%% zugumi: [height<=60mm] fold=off
A --> B --> C --> D --> E --> F --> G --> H --> I"""


def run(engine, out):
    with (
        tempfile.TemporaryDirectory() as temp,
        browser_session(
            engine=engine, strict=True, viewport={"width": 390, "height": 844}
        ) as (ctx, env, requests),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_page(
            page,
            ROOT,
            "manuscript=by-paper-budget&paperFold=off&theme=benigara&engine=print&mode=view",
        )
        page.locator("#open-editor").click()
        edit(page, SOURCE)
        expect(page.locator("#status")).to_contain_text("A4 通常配置、A5 3行")
        expect(page.locator("#source")).to_have_text(SOURCE)
        expect(page.locator("#manuscript-option-summary")).to_contain_text("125 mm")
        a5 = page.locator('[data-size="A5"]')
        expect(a5.locator(".dimensions")).to_contain_text("先頭へ戻る")
        details = a5.locator(".layout-trials")
        details.locator("summary").click()
        assert len(details.get_by_role("row", name="採用", exact=False).all()) == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (
            "horizontal document overflow"
        )
        recipe = json.loads(download(page, "#download-recipe", Path(temp)).read_text())
        assert (
            recipe["version"] == 5
            and recipe["source"] == SOURCE
            and recipe["useManuscriptOptions"]
        )
        page.locator("#manuscript-options").uncheck()
        settled(page)
        expect(a5.locator(".dimensions")).not_to_contain_text("3行")
        from_js = page.evaluate(
            """async (source)=>{
          const z=Zugumi, fonts=await ZugumiPreviewFonts.ready;
          const results=[];
          for (const dims of [[120,180],[126,180],[120,60],[120,61]]) {
            const paper={widthPt:z.mmToPt(dims[0]),heightPt:z.mmToPt(dims[1]),plannedScale:1};
            const run=await z.renderDiagram({source,mermaid,paper,mode:'view',allowOverflow:true,additionalFonts:fonts,allowFontFallback:true});
            if(!run.ok)throw Error(JSON.stringify(run.diagnostics));
            results.push({dims,lanes:run.layout.fold?.lanes||0,sourcePreserved:run.source===source,bodyPt:run.layout.printFit.bodyPt});
          }
          const raw=await mermaid.parse(source);
          return {results,ordinaryMermaid:!!raw};
        }""",
            SOURCE,
        )
        assert [r["lanes"] for r in from_js["results"]] == [3, 0, 0, 3], from_js
        assert from_js["ordinaryMermaid"] and all(
            r["sourcePreserved"] for r in from_js["results"]
        )
        assert not errors and not requests, (errors, requests)
        write_json(
            out,
            {
                "browser": env[engine],
                "bundleSHA256": bundle_hashes(),
                "comparisonSHA256": comparison_hashes(),
                "recipeVersion": recipe["version"],
                "phoneWidth": 390,
                "externalRequests": requests,
                **from_js,
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--browser", required=True)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    run(a.browser, a.output)
