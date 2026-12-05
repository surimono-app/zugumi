"""Drive the offline comparison workbench through its normal controls."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_portable_preview import without_japanese_fonts


def settled(page):
    page.wait_for_selector('#papers[aria-busy="false"]')


def open_page(page, project, query="manuscript=decision&engine=print&mode=view"):
    page.goto(
        (project / "comparison/index.html").as_uri() + "?" + query,
        wait_until="domcontentloaded",
    )
    settled(page)


def edit(page, text):
    page.locator("#draft").fill(text)
    page.locator("#apply-draft").click()
    settled(page)


def download(page, selector, folder):
    with page.expect_download() as event:
        page.locator(selector).first.click()
    file = folder / event.value.suggested_filename
    event.value.save_as(file)
    return file


def verify(engine, project=ROOT):
    records = []
    errors = []
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        with (
            without_japanese_fonts(folder),
            browser_session(engine=engine) as (context, metadata, network),
        ):
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            open_page(page, project)
            assert page.locator(".drawing svg").count() == 2
            # Fail early on a baseline without the editor.
            assert page.locator("#open-editor").count() == 1
            page.locator("#open-editor").click()
            draft = page.locator("#draft")
            original = draft.input_value()
            text = "flowchart LR\n  A[観察] --> B[記録]"
            draft.fill(text)
            assert page.locator("#source").text_content() == original
            assert "未反映" in page.locator("#draft-state").inner_text()
            assert page.locator(".save:visible").count() == 0
            outgoing = download(page, "#download-draft", folder)
            assert outgoing.read_text() == text and outgoing.suffix == ".mmd"
            draft.press("Control+Enter")
            settled(page)
            assert page.locator("#source").text_content() == text
            assert page.locator(".drawing svg").count() == 2
            saved = download(page, ".save", folder)
            root = ET.parse(saved).getroot()
            assert "観察" in "".join(root.itertext()) and saved.name.startswith(
                "decision-edited-"
            )
            assert (
                page.locator(".running span").first.inner_text().endswith("（編集稿）")
            )
            records.append("明示反映・ショートカット・原稿と編集SVGの実ダウンロード")
            file_input = page.locator("#import-file")
            before = draft.input_value()
            file_input.set_input_files(
                {
                    "name": "wrong.mmd",
                    "mimeType": "text/plain",
                    "buffer": bytes([0xFF, 0xFE, 0x00]),
                }
            )
            page.wait_for_function(
                "() => document.getElementById('draft-state').textContent.includes('UTF-8')"
            )
            assert (
                draft.input_value() == before
                and page.locator("#source").text_content() == before
            )
            file_input.set_input_files(
                {
                    "name": "saved.mmd",
                    "mimeType": "text/plain",
                    "buffer": ("flowchart TD\r\nA --> B").encode("utf-8-sig"),
                }
            )
            page.wait_for_function(
                "() => document.getElementById('draft').value.startsWith('flowchart TD')"
            )
            assert (
                draft.input_value() == "flowchart TD\nA --> B"
                and page.locator("#source").text_content() == before
            )
            page.locator("#undo-import").click()
            assert draft.input_value() == before
            records.append(
                "MMDのUTF-8読込・BOMと改行の正規化・壊れたファイルと取り消し"
            )
            draft.fill(text + "\n%% 未反映")
            page.locator("#manuscript").select_option("newline")
            settled(page)
            page.locator("#manuscript").select_option("decision")
            settled(page)
            assert (
                draft.input_value().endswith("未反映")
                and page.locator("#source").text_content() == text
            )
            page.locator("#revert-draft").click()
            assert draft.input_value() == text
            page.locator("#restore-sample").click()
            assert (
                draft.input_value() == original
                and page.locator("#source").text_content() == text
            )
            page.locator("#apply-draft").click()
            settled(page)
            assert page.locator("#source").text_content() == original
            records.append("原稿を切り替えても下書き保持・反映済みに戻す・見本の復元")
            invalid = "sequenceDiagram\n  A->>B: sample"
            edit(page, invalid)
            assert (
                draft.input_value() == invalid
                and page.locator(".save:visible").count() == 0
            )
            assert page.locator(".drawing svg").count() == 0
            assert all(
                "フローチャート" in message
                for message in page.locator(".failure").all_text_contents()
            )
            assert page.locator(".view-rejected .stage:visible").count() == 0
            assert page.locator(".view-rejected .proof-help:visible").count() == 2
            page.locator(".view-rejected .show-view").first.click()
            assert draft.evaluate("el => el === document.activeElement")
            draft.fill("A" * 16385)
            page.locator("#apply-draft").click()
            assert page.locator("#source").text_content() == invalid
            assert (
                len(draft.input_value()) == 16385
                and draft.get_attribute("aria-invalid") == "true"
            )
            records.append("非対応原文と上限超過の内容保持・静的SVGを誤配布しない")
            page.locator("#manuscript").select_option("field-notes")
            settled(page)
            edit(page, "flowchart TD\n  A[𠮷] --> B[観察]")
            assert page.locator(".drawing svg").count() == 0
            assert "同梱書体" in page.locator(".failure").first.inner_text()
            page.locator("#engine").select_option("beautiful")
            page.locator("#theme").select_option("shoseki")
            edit(
                page,
                "flowchart TD\nA[𠮷] --> B[観察]\nstyle A font-family:Missing local family",
            )
            messages = page.locator(".diagnostics li").all_text_contents()
            assert any("原文の" in m for m in messages), messages
            assert "U+20BB7" in page.locator(".proof-reason").first.inner_text()
            records.append("書体置換の通知より後に起きた字形不足を失敗理由に表示")
            page.locator("#engine").select_option("print")
            page.locator("#theme").select_option("sumikei")
            edit(page, "flowchart TD\n  A[𠮷] --> B[観察]")
            page.locator("#mode").select_option("proof")
            settled(page)
            assert (
                page.locator(".drawing svg").count() == 0
                and page.locator(".proof-help:visible").count() == 2
            )
            assert page.locator(".reference-slot img").count() == 0
            assert all(
                "U+20BB7" in reason
                for reason in page.locator(".proof-reason").all_text_contents()
            )
            page.locator(".show-view").first.click()
            settled(page)
            assert (
                draft.input_value().count("𠮷") == 1
                and page.locator(".drawing svg").count() == 0
            )
            edit(page, text)
            assert page.locator(".drawing svg").count() == 2
            records.append("同梱書体の文字範囲外は校正診断・閲覧に戻しても編集稿を維持")
            case_variant = "flowchart TD\nA[観察] --> B[記録]\nclassDef localface font-family:noto sans cjk jp\nclass A,B localface"
            edit(page, case_variant)
            assert page.locator(".drawing svg").count() == 2, page.locator(
                ".failure"
            ).all_text_contents()
            case_file = download(page, ".save", folder)
            assert '@font-face{font-family:"Noto Sans CJK JP"' in case_file.read_text()
            assert (
                "SVGに埋込　Noto Sans CJK JP"
                in page.locator(".font-info").first.text_content()
            )
            edit(page, text)
            records.append("原文の書体名が小文字のときも単独SVGに和文書体を埋め込む")
            page.locator("#open-editor").click()
            page.locator(".inspect-svg").first.click()
            dialog = page.locator("#loupe")
            assert (
                dialog.is_visible()
                and "A4" in page.locator("#loupe-title").inner_text()
            )
            assert dialog.locator("img").get_attribute("src") == page.locator(
                ".save"
            ).first.get_attribute("href")
            page.locator("#zoom-level").select_option("200")
            assert page.locator("#zoom-level").input_value() == "200"
            page.keyboard.press("Escape")
            assert not dialog.is_visible() and page.locator(
                ".inspect-svg"
            ).first.evaluate("el => el === document.activeElement")
            records.append("A4図を拡大・保存データと同じ図を表示・Escで元の操作に復帰")
            page.locator("#open-appearance").click()
            for key, value in [
                ("rule-pt", "1.1"),
                ("padding-pt", "7"),
                ("node-fill", "#e5efed"),
                ("edge-finish", "bevel"),
            ]:
                page.locator("#" + key).select_option(value)
                settled(page)
                assert page.locator(".drawing svg").count() == 2
            assert "調整 4 項目" in page.locator("#status").inner_text()
            page.locator("#theme").select_option("wakaba")
            settled(page)
            page.locator("#open-editor").click()
            snapshot = download(page, "#download-recipe", folder)
            data = json.loads(snapshot.read_text())
            assert (
                data["source"] == text
                and data["theme"] == "wakaba"
                and data["appearance"]
                == {
                    "rulePt": 1.1,
                    "paddingPt": 7,
                    "nodeFill": "#e5efed",
                    "edgeFinish": "bevel",
                }
            )
            assert snapshot.name.endswith(
                "-rule1.1pt-pad7pt-fille5efed-bevel.zugumi.json"
            )
            assert "-rule1.1pt-pad7pt-fille5efed-bevel-A4.svg" in page.locator(
                ".save"
            ).first.get_attribute("download")
            page.locator("#theme").select_option("sumikei")
            settled(page)
            bad = {**data, "appearance": {**data["appearance"], "rulePt": -1}}
            file_input.set_input_files(
                {
                    "name": "broken.zugumi.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(bad).encode(),
                }
            )
            page.wait_for_function(
                "() => document.getElementById('draft-state').textContent.includes('rulePt')"
            )
            assert (
                page.locator("#theme").input_value() == "sumikei"
                and draft.input_value() == text
            )
            file_input.set_input_files(str(snapshot))
            page.wait_for_function(
                "() => document.getElementById('theme').value === 'wakaba'"
            )
            settled(page)
            assert page.locator("#source").text_content() == text
            assert (
                page.locator("#rule-pt").input_value() == "1.1"
                and page.locator(".drawing svg").count() == 2
            )
            page.locator("#undo-import").click()
            settled(page)
            assert page.locator("#theme").input_value() == "sumikei"
            records.append(
                "編集稿と4項目の意匠を比較条件ファイルで往復・不正入力の全件棄却・読込取消"
            )
            assert not errors and not network, (errors, network)
    return {
        "browser": engine,
        "version": metadata[engine],
        "cases": records,
        "pageErrors": errors,
        "externalRequests": network,
        "comparisonSHA256": comparison_hashes(project),
        "bundleSHA256": bundle_hashes(project),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--project", type=Path, default=ROOT)
    args = parser.parse_args()
    result = verify(args.browser, args.project.resolve())
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
