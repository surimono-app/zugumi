"""Compare text in the workbench and the downloaded SVG in a fresh document."""

import argparse
import base64
import json
import shutil
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, comparison_hashes, write_json
from inspect_workbench import download, open_page, settled

SOURCE = "flowchart LR\nA[WWWiii] -->|校正| B[記録]"
FAMILIES = ("851手書き", "編集.2", "Blueprint 9", "sans-serif", "出版社明朝")
SHAPE = """el => ({label: el.textContent, length: el.getComputedTextLength(),
                    family: getComputedStyle(el).fontFamily})"""
REOPEN = """async ([family, b64]) => {
  if (b64) {
    const bytes = Uint8Array.from(atob(b64), x => x.charCodeAt(0));
    document.fonts.add(await new FontFace(family, bytes).load());
  }
  await document.fonts.load('12px ' + JSON.stringify(family), 'WWWiii校正記録');
  await document.fonts.ready;
}"""


def signature(page, selector):
    return [node.evaluate(SHAPE) for node in page.locator(selector).all()]


def measure_export(context, path, font, family, embedded):
    reader = context.new_page()
    try:
        reader.goto(path.as_uri())
        reader.locator("svg text").first.wait_for()
        # For a local-reference SVG, simulate a recipient that has the same file.
        data = None if embedded else base64.b64encode(font).decode()
        reader.evaluate(REOPEN, [family, data])
        return signature(reader, "svg text[data-zg-role]")
    finally:
        reader.close()


def compare(page, folder, font, family, embedded, observe, example_svg=None):
    before = signature(page, '[data-size="A4"] .drawing svg text[data-zg-role]')
    saved = download(page, ".save", folder)
    assert ("data:font/" in saved.read_text()) is embedded
    if example_svg:
        shutil.copyfile(saved, example_svg)
    after = measure_export(page.context, saved, font, family, embedded)
    assert [n["label"] for n in before] == [n["label"] for n in after]
    assert {n["label"] for n in before} == {"WWWiii", "校正", "記録"}
    max_delta = max(abs(a["length"] - b["length"]) for a, b in zip(before, after))
    matched = all(node["family"].strip('"') == family for node in after)
    widths = [
        round(next(n["length"] for n in rows if n["label"] == "WWWiii"), 4)
        for rows in (before, after)
    ]
    row = {
        "family": family,
        "embedded": embedded,
        "liveAndReopenedWidthPx": widths,
        "maxWidthDeltaPx": round(max_delta, 4),
        "inspectedFamilyMatches": matched,
    }
    # WebKit may round SVG font geometry differently at different CSS scales.
    if not observe:
        assert matched and max_delta < 0.05, (row, before, after)
    return row


def select_file(page, upload, family):
    page.locator("#font-family").fill(family)
    page.locator("#font-file").set_input_files(upload)
    expect(page.locator("#font-status")).to_have_text("読み込み済み　" + family)
    expect(page.locator(".drawing svg")).to_have_count(2)
    settled(page)


def available_output(page):
    return {
        "drawings": page.locator(".drawing svg").count(),
        "downloads": page.locator(".save:visible").count(),
        "canSaveRecipe": page.locator("#download-recipe").is_enabled(),
        "embeddingChecked": page.locator("#font-embed").is_checked(),
    }


def check(engine, project, observe, example_svg=None):
    font = (project / "evidence/rc8/fonts/surimono-font-demo.woff2").read_bytes()
    upload = {"name": "publisher.woff2", "mimeType": "font/woff2", "buffer": font}
    cases = []
    renderer_checks = {}
    with (
        tempfile.TemporaryDirectory() as temp,
        browser_session(engine=engine) as (ctx, env, network),
    ):
        folder = Path(temp)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        open_page(page, project, "manuscript=decision&engine=print&mode=proof")
        page.locator("#open-editor").click()
        page.locator("#draft").fill(SOURCE)
        page.locator("#apply-draft").click()
        settled(page)
        page.locator("#font-choice").select_option("file")
        for family in FAMILIES:
            select_file(page, upload, family)
            for embedded in (False, True):
                page.locator("#font-embed").set_checked(embedded)
                settled(page)
                case_svg = example_svg if family == FAMILIES[0] and embedded else None
                cases.append(compare(page, folder, font, family, embedded, observe, case_svg))

        # Use the same external font on all three export paths.
        family = "編集.2"
        select_file(page, upload, family)
        page.locator("#font-embed").check()
        page.locator("#mode").select_option("view")
        for renderer in ("print", "mermaid", "beautiful"):
            page.locator("#engine").select_option(renderer)
            settled(page)
            renderer_checks[renderer] = compare(page, folder, font, family, True, observe)
        # Hold the selected file read open so the intermediate state is tested
        # independently of the browser's disk speed.
        page.evaluate("""() => {
          const read = File.prototype.arrayBuffer;
          File.prototype.arrayBuffer = async function () {
            if (this.name === "damaged.woff2")
              await new Promise(resolve => { window.finishFileRead = resolve; });
            return read.call(this);
          };
        }""")
        page.locator("#font-file").set_input_files({
            "name": "damaged.woff2", "mimeType": "font/woff2", "buffer": b"invalid typeface",
        })
        expect(page.locator("#font-status")).to_contain_text("読み込んでいます")
        during_read = available_output(page)
        page.evaluate("() => window.finishFileRead()")
        expect(page.locator("#font-status")).to_contain_text("読み込めませんでした")
        blocked = available_output(page)
        if not observe:
            assert blocked == during_read == {
                "drawings": 0, "downloads": 0, "canSaveRecipe": False, "embeddingChecked": False,
            }, (blocked, during_read)
            expect(page.locator("#font-embed")).to_be_disabled()
            select_file(page, upload, family)
            expect(page.locator("#font-embed")).not_to_be_checked()
            expect(page.locator("#download-recipe")).to_be_enabled()
        assert not errors and not network, (errors, network)

    return {
        "browser": engine,
        "version": env[engine],
        "inputSHA256": {
            "dist/zugumi.js": sha256((project / "dist/zugumi.js").read_bytes()).hexdigest(),
            **comparison_hashes(project),
        },
        "checks": cases,
        "renderers": renderer_checks,
        "whileReplacementLoading": during_read,
        "afterUnreadableReplacement": blocked,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--observe", action="store_true", help="Record a previous release's behavior")
    parser.add_argument("--example-svg", type=Path, help="Keep the first embedded SVG for visual comparison")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = check(args.browser, args.project.resolve(), args.observe, args.example_svg)
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
