"""Check live paper comparison, editable manuscripts and diagram-only mobile views."""
import argparse
import json
import os
import hashlib
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

import fitz
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_portable_preview import without_japanese_fonts

KIT = Path(os.environ.get("ZUGUMI_UI_KIT", ROOT))
CASES = json.loads((ROOT / "fixtures/system-design/manifest.json").read_text())["cases"]
FORMATS = [
    {**item, "anchors": item["labels"], "folder": folder}
    for folder in ["development-formats", "architecture-levels"]
    for item in json.loads((ROOT / "fixtures" / folder / "manifest.json").read_text())["cases"]
]
CASES += FORMATS
BASE = (KIT / "comparison/index.html").as_uri()
EDITOR = (KIT / "engineering/index.html").as_uri()
READER = (KIT / "evidence/rc10/systems/index.html").as_uri()


def ready(page):
    expect(page.locator("#papers")).to_have_attribute("aria-busy", "false", timeout=45_000)


def compare(page, item):
    key = "dev-" + item["id"]
    if page.locator("#manuscript").input_value() != key:
        page.locator("#manuscript").select_option(key)
    ready(page)
    assert page.locator("#source").text_content() == (ROOT / "fixtures" / item.get("folder", "system-design") / (item["id"] + ".mmd")).read_text()
    if item["type"] != "flowchart":
        assert page.locator("#paper-fold").is_disabled()
    results = {}
    for size in ["A4", "A5"]:
        panel = page.locator(f'[data-size="{size}"]')
        assert panel.locator(".save").is_visible(), (key, size, panel.inner_text())
        svg = panel.locator(".drawing svg")
        labels = "".join("".join(svg.locator("text").all_text_contents()).split())
        assert all("".join(a.split()) in labels for a in item["anchors"]), (key, size, item["anchors"], labels)
        if item["type"] != "flowchart":
            assert item["type"] in panel.locator(".dimensions").inner_text()
            assert "最小" in panel.locator(".font-info").inner_text()
        results[size] = {
            "placement": panel.locator(".dimensions").inner_text(),
            "type": panel.locator(".font-info").inner_text().split("\n")[0],
            "diagnostics": panel.locator(".diagnostics [data-code]").evaluate_all("(els) => els.map(el => el.dataset.code)")
        }
    return results


def print_pages(page):
    data = page.pdf(prefer_css_page_size=True, print_background=True)
    with fitz.open(stream=data, filetype="pdf") as pdf:
        assert len(pdf) == 2, [sheet.rect for sheet in pdf]
        pages = []
        for sheet, (width, height) in zip(pdf, [(210, 297), (148, 210)]):
            size = [round(sheet.rect.width * 25.4 / 72, 2), round(sheet.rect.height * 25.4 / 72, 2)]
            assert abs(size[0] - width) < 0.75 and abs(size[1] - height) < 0.75, size
            assert "注文サービス" in sheet.get_text(), sheet.get_text()
            glyphs = [
                (span["text"], round(span["size"], 3), [round(v, 2) for v in span["bbox"]])
                for block in sheet.get_text("dict")["blocks"] if "lines" in block
                for line in block["lines"] for span in line["spans"]
            ]
            pages.append({"pageMm": size, "textAndGeometrySHA256": hashlib.sha256(json.dumps(glyphs, ensure_ascii=False).encode()).hexdigest()})
        return pages


def export_editor(page, item, directory):
    key = item["id"]
    if page.locator("#sample").input_value() != key:
        page.locator("#sample").select_option(key)
    try:
        expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
    except AssertionError as err:
        raise AssertionError((key, page.locator("#status").inner_text())) from err
    status = page.locator("#status").inner_text()
    assert item["type"] in status and "見本書体にない文字" not in status, (key, status)
    source = (ROOT / "fixtures" / item.get("folder", "system-design") / f"{key}.mmd").read_text()
    assert source == page.locator("#source").input_value()
    with page.expect_download() as pending:
        page.locator("#svg").click()
    file = directory / "editor.svg"
    download = pending.value
    download.save_as(file)
    download.delete()
    text = file.read_text()
    root = ET.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    width, height = [float(root.attrib[k].removesuffix("mm")) for k in ("width", "height")]
    assert 0 < width <= 118.001 and 0 < height <= 180.001, (key, width, height)
    assert "data:font/woff;base64," in text and "SIL OPEN FONT LICENSE" in text, key
    labels = "".join("".join(e.itertext()) for e in root.iter(ns + "text"))
    compact = "".join(labels.split())
    assert all("".join(a.split()) in compact for a in item["anchors"]), (key, labels)
    expect(page.locator("#measures")).to_contain_text("紙面の最小文字")
    return {
        "sourceSHA256": hashlib.sha256(source.encode()).hexdigest(),
        "svgMm": [round(width, 3), round(height, 3)],
        "measurements": page.locator("#measures").inner_text(),
        "status": status,
    }


def edit_reload(page, directory):
    key = "payment-idempotency"
    page.goto(EDITOR + "?engine=print&paper=A5&sample=" + key)
    expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
    original = page.locator("#source").input_value()
    edited = original.replace("購入画面", "確認画面")
    assert original != edited
    page.locator("#source").fill(edited)
    expect(page.locator("#drawing")).to_be_hidden()
    expect(page.locator("#print")).to_be_disabled()
    page.reload()
    expect(page.locator("#source")).to_have_value(edited)
    page.locator("#apply").click()
    expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
    with page.expect_download() as pending:
        page.locator("#save-source").click()
    file = directory / "edited.mmd"
    pending.value.save_as(file)
    assert file.read_text() == edited
    page.locator("#zoom").select_option("drawing")
    assert page.locator("#drawing").bounding_box()["width"] >= page.locator(".scroller").bounding_box()["width"] - 5
    page.emulate_media(media="print")
    assert abs(page.locator("#sheet").bounding_box()["width"] - 118 * 96 / 25.4) < 1
    page.emulate_media(media="screen")


def check_navigation(page, engine, out):
    sequence = next(item for item in CASES if item["type"] == "sequenceDiagram")
    compare(page, sequence)
    page.locator("#engine").select_option("mermaid")
    ready(page)
    assert page.locator(".save:visible").count() == 2
    assert page.locator('#engine option[value="beautiful"]').evaluate("(option) => option.disabled")
    flow = next(item for item in CASES if item["id"] == "ports-adapters")
    page.locator("#engine").select_option("print")
    compare(page, flow)
    section = page.locator('[data-size="A4"]')
    figure_toggle = page.locator('input[name="art-view"][value="figure"]')
    paper_toggle = page.locator('input[name="art-view"][value="paper"]')
    expect(figure_toggle).to_be_checked()
    section.locator(".figure-stage img").evaluate("(img) => img.decode()")
    inline = section.locator(".figure-stage img").bounding_box()["width"]
    expect(section.locator(".stage")).to_be_hidden()
    section.evaluate('(panel) => panel.scrollIntoView({block:"start"})')
    page.screenshot(path=out.parent / f"inline-{engine}.png")
    paper_toggle.check()
    assert urlsplit(page.url).query.endswith("view=paper")
    printed = print_pages(page) if engine == "chromium" else []
    paper_width = section.locator(".drawing svg").bounding_box()["width"]
    assert inline > paper_width * 1.7, (inline, paper_width)
    page.go_back()
    expect(figure_toggle).to_be_checked()
    if printed:
        assert print_pages(page) == printed, "diagram-only view changed the printed text or coordinates"
    page.emulate_media(media="print")
    expect(section.locator(".figure-stage")).to_be_hidden()
    expect(section.locator(".stage")).to_be_visible()
    page.emulate_media(media="screen")
    section.locator(".inspect-svg").click()
    expect(page.locator("#zoom-level")).to_have_value("width")
    page.locator("#loupe-image").evaluate("(img) => img.decode()")
    art = page.locator("#loupe-image").bounding_box()
    stage = page.locator("#loupe-stage").bounding_box()
    assert art["width"] > paper_width * 1.7 and stage["width"] - 45 <= art["width"] <= stage["width"], (art, stage, paper_width)
    page.screenshot(path=out.parent / f"diagram-{engine}.png")
    page.locator("#close-loupe").click()
    page.goto(BASE + "?sample=ports-adapters&view=paper")
    ready(page)
    assert not page.locator(".figure-stage img[src]").count(), "hidden figures were decoded on paper-only entry"
    saved = page.locator(".column .save").first.get_attribute("href")
    figure_toggle.check()
    expect(page.locator(".figure-stage img").first).to_have_attribute("src", saved)
    assert page.locator(".column .save").first.get_attribute("href") == saved
    # Coverage options are lazy-loaded beside the developer optgroups. A
    # historical "unsupported shape" link must still open the actual input.
    page.goto(BASE + "?manuscript=case-cylinder-store&mode=view&view=figure")
    ready(page)
    expect(page.locator("#manuscript")).to_have_value("case-cylinder-store")
    assert page.locator("#manuscript optgroup[data-coverage]").count() == 1
    for panel in page.locator(".column").all():
        assert panel.locator(".save").is_visible(), panel.inner_text()
        assert "台帳" in "".join(panel.locator(".drawing svg text").all_text_contents())
        assert panel.locator('[data-zg-detail="cylinder"]').count() == 1
    page.locator("#open-editor").click()
    page.locator("#draft").fill("flowchart LR\n  run[[処理]] --> db[(台帳)]")
    page.locator("#apply-draft").click()
    ready(page)
    for panel in page.locator(".column").all():
        for shape in ["cylinder", "subroutine"]:
            assert panel.locator(f'[data-zg-detail="{shape}"]').count() == 1, panel.inner_text()
    page.select_option("#manuscript", "dev-" + sequence["id"])
    ready(page)
    assert page.locator(".save:visible").count() == 2
    assert parse_qs(urlsplit(page.url).query)["sample"] == [sequence["id"]]
    page.goto(READER + "?sample=" + sequence["id"] + "&paper=A5")
    link = page.locator("#workbench")
    expect(link).to_be_visible()
    assert parse_qs(urlsplit(link.get_attribute("href")).query)["manuscript"] == ["dev-" + sequence["id"]]
    page.goto(EDITOR + "?engine=print&paper=A5&sample=" + sequence["id"])
    expect(page.locator("#drawing")).to_be_visible(timeout=45_000)
    assert page.locator("#engine").input_value() == "print"
    expect(page.locator("#zoom")).to_have_value("drawing")
    assert sequence["type"] in page.locator("#status").inner_text()
    assert "最小" in page.locator("#measures").inner_text()
    return {
        "pdf": printed,
        "mobileZoomPx": {"sheet": round(paper_width, 2), "inline": round(inline, 2), "enlarged": round(art["width"], 2)},
        "coverageShapes": ["cylinder", "subroutine"],
    }


def check(engine, out, full, established):
    chosen = CASES if full else list({item["type"]: item for item in CASES}.values())
    if established:
        chosen = [item for item in chosen if "folder" not in item]
    measured, editor_outputs, navigation = {}, {}, {}
    hashes = bundle_hashes(KIT)
    interface = comparison_hashes(KIT)
    for key in ["engineering/index.html", "engineering/editor.js", "engineering/editor.css", "evidence/rc10/systems/editor-font.js"]:
        interface[key] = hashlib.sha256((KIT / key).read_bytes()).hexdigest()
    # Release Mermaid's browser caches between groups, while exercising both
    # cold starts and ordinary menu changes in a running editor.
    with tempfile.TemporaryDirectory() as temp, without_japanese_fonts(Path(temp)):
        for start in range(0, len(chosen), 8):
            batch = chosen[start:start + 8]
            with browser_session(engine=engine, viewport={"width": 390, "height": 844}, touch=True) as (ctx, env, network):
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(BASE + "?engine=print&mode=view&sample=" + batch[0]["id"])
                ready(page)
                ids = page.locator('#manuscript option[value^="dev-"]').evaluate_all("(els) => els.map(el => el.value.slice(4))")
                assert sorted(ids) == sorted(item["id"] for item in CASES), (len(ids), len(CASES))
                for item in batch:
                    measured[item["id"]] = compare(page, item)
                if start == 0:
                    navigation = check_navigation(page, engine, out)
                    edit_reload(page, Path(temp))
                page.goto(EDITOR + "?engine=print&paper=A5&sample=" + batch[0]["id"])
                for item in batch:
                    editor_outputs[item["id"]] = export_editor(page, item, Path(temp))
                assert not errors and not network, (errors, network)
                version = page.evaluate("Zugumi.version")
                print(engine, start + len(batch), "/", len(chosen), flush=True)
        assert bundle_hashes(KIT) == hashes, "rendering bundle changed during the run"
        for key, digest in interface.items():
            assert hashlib.sha256((KIT / key).read_bytes()).hexdigest() == digest, key
        write_json(out, {
            "browser": env[engine], "bundles": hashes, "interface": interface, "version": version,
            "catalogue": len(ids), "diagrams": measured, "editorDownloads": editor_outputs,
            "editedSourceRoundTrip": True, "offline": True, "localJapaneseFonts": 0, **navigation,
        })

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", default="chromium", choices=("chromium", "webkit"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--full", action="store_true")
    p.add_argument("--established", action="store_true", help="Exercise the 55 existing development manuscripts only.")
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    check(args.engine, args.output, args.full, args.established)
