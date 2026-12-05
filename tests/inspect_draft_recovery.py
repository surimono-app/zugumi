"""Verify that tab-local manuscript recovery never changes a freshly opened sample."""

import argparse
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, comparison_hashes, write_json
from inspect_workbench import download, settled

APPLIED = 'flowchart LR\nA["取材"] --> B["記事"]\n'
DRAFT = 'flowchart LR\nA["取材"] --> B["記事を再編集"]\n'


def check_settings(ctx, base_url):
    page = ctx.new_page()
    page.add_init_script("""const old = Storage.prototype.setItem;
        globalThis.settingsWrites = 0;
        Storage.prototype.setItem = function(key, value) {
          if (key.endsWith(".settings")) globalThis.settingsWrites++;
          return old.call(this, key, value);
        };""")
    url = base_url + "&theme=shoseki&paperFold=off&fontChoice=serif"
    page.goto(url, wait_until="domcontentloaded")
    settled(page)
    assert page.evaluate("settingsWrites") == 0
    page.select_option("#manuscript", "field-notes")
    page.select_option("#theme", "senmei")
    page.select_option("#mode", "proof")
    page.select_option("#paper-fold", "branches")
    page.locator("#fold-elongated").check()
    page.select_option("#paper-fold", "manual")
    page.select_option("#fold-lanes", "3")
    page.select_option("#fold-style", "return")
    page.select_option("#font-choice", "sans")
    page.locator("#open-appearance").click()
    for field, value in {
        "rule-pt": "1.1",
        "padding-pt": "5",
        "node-fill": "#e5efed",
        "edge-finish": "round",
    }.items():
        page.select_option("#" + field, value)
    page.locator("#open-height").click()
    page.locator("#height-a4").fill("190")
    page.locator("#height-a5").fill("135.5")
    page.locator("#apply-height").click()
    page.locator("#open-editor").click()
    source = "flowchart LR\n" + " --> ".join(f'P{i}["記事{i}"]' for i in range(9))
    draft = page.locator("#draft")
    draft.fill(source)
    page.locator("#apply-draft").click()
    settled(page)
    expect(page.locator(".drawing svg")).to_have_count(2)
    before = page.locator("[data-size=A5] .drawing svg").get_attribute("viewBox")
    writes = page.evaluate("settingsWrites")
    for suffix in ("x", "xx", "xxx"):
        draft.fill(source + suffix)
    assert page.evaluate("settingsWrites") == writes
    page.locator("#open-height").click()
    page.locator("#height-a5").fill("51")
    page.reload(wait_until="domcontentloaded")
    settled(page)
    expected = {
        "manuscript": "field-notes",
        "engine": "print",
        "mode": "proof",
        "theme": "senmei",
        "paper-fold": "manual",
        "fold-style": "return",
        "fold-lanes": "3",
        "font-choice": "sans",
        "rule-pt": "1.1",
        "padding-pt": "5",
        "node-fill": "#e5efed",
        "edge-finish": "round",
        "height-a4": "190",
        "height-a5": "135.5",
    }
    for field, value in expected.items():
        expect(page.locator("#" + field)).to_have_value(value)
    expect(page.locator("#fold-elongated")).to_be_checked()
    assert draft.input_value() == source + "xxx"
    expect(page.locator(".drawing svg")).to_have_count(2)
    assert (
        page.locator("[data-size=A5] .drawing svg").get_attribute("viewBox") == before
    )
    assert page.url == url
    # A distinct address in the same tab has its own history entry. Back restores the first.
    linked = base_url + "&theme=benigara&paperFold=linear&fontChoice=theme"
    page.goto(linked, wait_until="domcontentloaded")
    settled(page)
    expect(page.locator("#theme")).to_have_value("benigara")
    expect(page.locator("#paper-fold")).to_have_value("linear")
    expect(page.locator("#manuscript")).to_have_value("decision")
    assert draft.input_value() != source + "xxx"
    page.go_back(wait_until="domcontentloaded")
    settled(page)
    expect(page.locator("#theme")).to_have_value("senmei")
    expect(draft).to_have_value(source + "xxx")
    # Engine selection can change independently of the folding controls.
    page.select_option("#engine", "beautiful")
    page.reload(wait_until="domcontentloaded")
    settled(page)
    expect(page.locator("#engine")).to_have_value("beautiful")
    expect(page.locator("#paper-fold")).to_be_disabled()
    page.select_option("#engine", "print")
    if not page.locator("#rule-pt").is_visible():
        page.locator("#open-appearance").click()
    page.locator("#reset-appearance").click()
    page.locator("#open-height").click()
    page.locator("#reset-height").click()
    page.reload(wait_until="domcontentloaded")
    settled(page)
    for field in (
        "height-a4",
        "height-a5",
        "rule-pt",
        "padding-pt",
        "edge-finish",
        "node-fill",
    ):
        expect(page.locator("#" + field)).to_have_value("")
    # An external face can be reselected from the original file. No bytes or embedding permission persist.
    page.select_option("#font-choice", "file")
    upload = ROOT / "evidence/rc8/fonts/surimono-font-demo.woff2"
    page.locator("#font-family").fill("851.外部")
    page.locator("#font-file").set_input_files(upload)
    expect(page.locator("#font-status")).to_contain_text("読み込み済み")
    page.locator("#font-embed").check()
    page.reload(wait_until="domcontentloaded")
    settled(page)
    expect(page.locator("#font-choice")).to_have_value("file")
    expect(page.locator("#font-status")).to_contain_text("851.外部")
    expect(page.locator("#font-embed")).not_to_be_checked()
    expect(page.locator(".drawing svg")).to_have_count(0)
    assert page.url == url
    assert page.evaluate(
        """Object.values(sessionStorage).every(value => !value.includes("data:font/"))"""
    )
    page.locator("#font-file").set_input_files(upload)
    expect(page.locator("#font-status")).to_contain_text("読み込み済み")
    settled(page)
    expect(page.locator(".drawing svg")).to_have_count(2)
    page.close()
    return {
        "recovered": expected,
        "freshLinkOwnSettings": True,
        "historyBackRestores": True,
        "pendingHeightDiscarded": True,
        "settingsWritesDuringTyping": 0,
        "appearanceAndHeightReset": True,
        "fileNeedsReselection": True,
        "noFontDataOrPermissionStored": True,
    }


def inspect(engine):
    with (
        tempfile.TemporaryDirectory() as name,
        browser_session(engine=engine) as (ctx, env, requests),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        url = (
            ROOT / "comparison/index.html"
        ).as_uri() + "?manuscript=decision&engine=print&mode=view"
        page.goto(url)
        settled(page)
        page.locator("#open-editor").click()
        selector = page.locator("#manuscript")
        # Use a different sample from the URL. Reload must restore this selection.
        selector.select_option("field-notes")
        settled(page)
        draft = page.locator("#draft")
        original = draft.input_value()
        draft.fill(APPLIED)
        page.locator("#apply-draft").click()
        settled(page)
        expect(page.locator("[data-size=A5] .drawing svg")).to_have_count(1)
        draft.fill(DRAFT)
        selector.select_option("decision")
        settled(page)
        assert draft.input_value() != DRAFT
        selector.select_option("field-notes")
        settled(page)
        assert draft.input_value() == DRAFT
        page.reload()
        settled(page)
        expect(selector).to_have_value("field-notes")
        if not draft.is_visible():
            page.locator("#open-editor").click()
        expect(draft).to_have_value(DRAFT)
        expect(page.locator("#pending")).to_be_visible()
        assert download(page, "#download-draft", Path(name)).read_text() == DRAFT
        page.locator("#revert-draft").click()
        expect(draft).to_have_value(APPLIED)
        draft.fill("")
        page.reload()
        settled(page)
        expect(draft).to_have_value("")
        assert "取材" not in page.url and "%E5%8F%96" not in page.url
        if not draft.is_visible():
            page.locator("#open-editor").click()
        # Over-limit input is editable and recoverable, but cannot replace the applied graph.
        oversized = "取" * 16385
        draft.fill(oversized)
        page.locator("#apply-draft").click()
        expect(draft).to_have_attribute("aria-invalid", "true")
        page.reload()
        settled(page)
        expect(draft).to_have_value(oversized)
        if not draft.is_visible():
            page.locator("#open-editor").click()
        assert download(page, "#download-draft", Path(name)).read_text() == oversized
        page.locator("#restore-sample").click()
        page.locator("#apply-draft").click()
        settled(page)
        page.reload()
        settled(page)
        expect(draft).to_have_value(original)

        # A separate history entry using the same URL must have the original manuscript.
        if not draft.is_visible():
            page.locator("#open-editor").click()
        draft.fill(DRAFT)
        separate = ctx.new_page()
        separate.goto(page.url)
        settled(separate)
        expect(separate.locator("#manuscript")).to_have_value("decision")
        assert separate.locator("#draft").input_value() != DRAFT
        separate.close()

        # If session storage cannot retain input, keep typing and .mmd export usable.
        denied = ctx.new_page()
        denied.add_init_script(
            """Storage.prototype.setItem = function () { throw new DOMException("unavailable", "QuotaExceededError"); };"""
        )
        denied.goto(url)
        settled(denied)
        denied.locator("#open-editor").click()
        denied.locator("#draft").fill(DRAFT)
        expect(denied.locator("#draft-storage")).to_be_visible()
        assert download(denied, "#download-draft", Path(name)).read_text() == DRAFT
        settings = check_settings(ctx, url)
        assert not errors and not requests, (errors, requests)
        return {
            "browser": env["engine"],
            "comparisonSHA256": comparison_hashes(),
            "appliedTextRetained": True,
            "emptyPendingRestored": True,
            "oversizedPendingRestored": True,
            "freshTabHasCleanSample": True,
            "switchAndReload": True,
            "renderSettings": settings,
            "sourceFileMatchesPending": True,
            "savedSampleAfterReset": True,
            "storageFailureAllowsExport": True,
            "externalRequests": requests,
            "pageErrors": errors,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write_json(args.out, inspect(args.browser))
