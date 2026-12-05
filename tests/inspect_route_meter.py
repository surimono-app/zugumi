"""Check the connection selected in the loupe against the downloaded SVG geometry."""

import argparse
import hashlib
import math
from pathlib import Path
from io import BytesIO
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import fitz
from PIL import Image, ImageChops
from inspect_workbench import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    download,
    edit,
    open_page,
    settled,
    write_json,
)

SVG = "{http://www.w3.org/2000/svg}"
FIELD = "manuscript=field-notes&engine=print&theme=shiokaze&mode=proof"
NUMBER = r"-?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?"


def points(path):
    pairs = re.findall(r"[ML]\s*(" + NUMBER + r")[ ,]+(" + NUMBER + r")", path, re.I)
    return [(float(x), float(y)) for x, y in pairs]


def lengths(vertices):
    runs = []
    prior = None
    for a, b in zip(vertices, vertices[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        assert not (dx and dy)
        if not dx and not dy:
            continue
        direction = (
            int(math.copysign(1, dx)) if dx else 0,
            int(math.copysign(1, dy)) if dy else 0,
        )
        if prior != direction:
            runs.append(0.0)
        runs[-1] += math.hypot(dx, dy)
        prior = direction
    return runs


def verify_selected(page, svg, factor=1):
    select = page.get_by_label("計測する接続線")
    edges = svg.findall(".//*[@data-edge]")
    assert select.locator("option").count() == len(edges) + 1
    assert select.is_visible() and select.input_value() == ""
    mm_per_unit = (
        float(svg.get("width").removesuffix("pt"))
        / float(svg.get("viewBox").split()[2])
        * 25.4
        / 72
        * factor
    )
    rows = []
    for i, edge in enumerate(edges):
        path = edge.find(SVG + "path").get("d")
        expected = points(path)
        runs = lengths(expected)
        select.select_option(str(i))
        highlight = page.locator("#route-highlight").get_attribute("d")
        assert points(highlight) == expected, (edge.get("data-edge"), highlight, path)
        report = page.locator("#route-readout").inner_text()
        match = re.fullmatch(
            r"曲がり (\d+) 回\s+全長 ([\d,.]+) mm\s+(?:(矢先|丸印|交差印)の手前 ([\d,.]+) mm|終点に矢印なし)",
            report,
        )
        assert match, report
        assert int(match[1]) == len(runs) - 1
        total = float(match[2].replace(",", ""))
        assert abs(total - sum(runs) * mm_per_unit) <= 0.00501, (
            total,
            runs,
            mm_per_unit,
        )
        marker = edge.find(SVG + "path").get("marker-end", "none")
        if marker != "none":
            assert (
                match[3]
                and abs(float(match[4].replace(",", "")) - runs[-1] * mm_per_unit)
                <= 0.00501
            )
        else:
            assert match[3] is None and match[4] is None
        rows.append(
            {
                "edgeId": edge.get("data-edge"),
                "selected": select.locator("option:checked").inner_text(),
                "readout": report,
            }
        )
    return rows


def capture(page, folder, name):
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
        page.locator("#loupe").screenshot(path=folder / name)


def inspect_highlight(page, exported, selected_id):
    stage = page.locator("#loupe-stage")
    overlay = page.locator("#route-overlay")
    caption = exported.find(f".//*[@data-edge-label='{selected_id}']/{SVG}rect")
    box = [float(caption.get(k)) for k in ("x", "y", "width", "height")]
    crop = overlay.evaluate(
        """(overlay, box) => {
      const matrix=overlay.getScreenCTM(), origin=document.getElementById("loupe-stage").getBoundingClientRect();
      const [x,y,w,h]=box;
      const a=new DOMPoint(x,y).matrixTransform(matrix), b=new DOMPoint(x+w,y+h).matrixTransform(matrix);
      return [Math.ceil(a.x-origin.left)+1,Math.ceil(a.y-origin.top)+1,Math.floor(b.x-origin.left)-1,Math.floor(b.y-origin.top)-1];
    }""",
        box,
    )
    selected = Image.open(BytesIO(stage.screenshot())).convert("RGB")
    overlay.evaluate("e => e.style.visibility='hidden'")
    normal = Image.open(BytesIO(stage.screenshot())).convert("RGB")
    overlay.evaluate("e => e.style.removeProperty('visibility')")
    difference = ImageChops.difference(selected, normal).convert("L")
    changes = sum(difference.histogram()[7:])
    assert changes > 80 and difference.crop(tuple(crop)).getbbox() is None, (
        changes,
        crop,
    )
    return changes


def run(engine, project, captures):
    errors = []
    checks = []
    with (
        TemporaryDirectory() as tmp,
        browser_session(engine=engine) as (ctx, env, network),
    ):
        root = Path(tmp)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_page(page, project, FIELD)
        handle = page.locator('[data-size="A5"] .inspect-svg')
        svg_file = download(page, '[data-size="A5"] .save', root)
        saved = svg_file.read_bytes()
        exported = ET.fromstring(saved)
        handle.focus()
        page.keyboard.press("Enter")
        rows = verify_selected(page, exported)
        assert len(rows) == 14
        select = page.get_by_label("計測する接続線")
        # Check the two endpoints and the caption that distinguish the marked dashed edge.
        dotted = next(
            i for i, r in enumerate(rows) if r["edgeId"] == "L_excerpt_outline_0"
        )
        select.select_option(str(dotted))
        assert all(
            word in select.locator("option:checked").inner_text()
            for word in (
                "季節の比較記事を探す",
                "特集の構成を決める",
                "比較できる過去記事がある場合",
            )
        )
        readout = page.locator("#route-readout").inner_text()
        for zoom in ("300", "fit", "150"):
            page.locator("#zoom-level").select_option(zoom)
            assert page.locator("#route-readout").inner_text() == readout
            assert page.locator("#route-overlay").is_visible()
            if zoom == "fit":
                changed_pixels = inspect_highlight(
                    page, exported, rows[dotted]["edgeId"]
                )
        capture(page, captures, "route-meter-desktop.png")
        assert download(page, "#loupe-save", root).read_bytes() == saved
        assert (
            not page.locator("#papers #route-highlight").count()
            and b"route-highlight" not in saved
        )
        page.emulate_media(media="print")
        assert not page.locator("#route-overlay").is_visible()
        if engine == "chromium":
            with fitz.open(
                stream=page.pdf(prefer_css_page_size=True, print_background=True),
                filetype="pdf",
            ) as pdf:
                assert len(pdf) == 2
                assert all(
                    "全長" not in p.get_text() and "取材" in p.get_text() for p in pdf
                )
        page.emulate_media(media="screen")
        page.keyboard.press("Escape")
        assert not page.locator("#loupe").is_visible()
        assert handle.evaluate("b => b === document.activeElement")
        page.locator('[data-size="A4"] .inspect-svg').click()
        assert (
            select.input_value() == ""
            and not page.locator("#route-overlay").is_visible()
        )
        select.focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        assert (
            select.input_value() != "" and page.locator("#route-overlay").is_visible()
        )
        page.locator("#close-loupe").click()
        checks.append(
            "14本の座標・曲がり数・全長・末端長を保存SVGと照合、倍率切替・フォーカス復帰・保存・印刷"
        )
        page.locator("#manuscript").select_option("decision")
        page.locator("#mode").select_option("view")
        page.locator("#theme").select_option("sumikei")
        page.locator("#engine").select_option("beautiful")
        settled(page)
        assert page.locator(".inspect-svg:visible").count(), page.locator(
            ".failure"
        ).all_text_contents()
        page.locator(".inspect-svg:visible").first.click()
        assert not page.locator("#route-controls").is_visible()
        page.locator("#close-loupe").click()
        page.locator("#engine").select_option("print")
        page.locator("#theme").select_option("sumikei")
        settled(page)
        page.locator("#open-editor").click()
        edit(
            page,
            "flowchart TD\n  A[原稿] --- B[校正]\n  B --o C[確認]\n  C --x D[配布]\n  D --> D\n  C -.->|再校| A",
        )
        special_file = download(page, '[data-size="A4"] .save', root)
        page.locator('[data-size="A4"] .inspect-svg').click()
        special = verify_selected(page, ET.parse(special_file).getroot())
        assert [r["readout"].split()[-1] for r in special].count("mm") == 4
        assert any(
            r["edgeId"] == "L_C_A_0" and "再校" in r["selected"] for r in special
        )
        assert any("丸印" in r["readout"] for r in special) and any(
            "交差印" in r["readout"] for r in special
        )
        page.locator("#close-loupe").click()
        edit(page, "flowchart TD\n A[原稿] --> B[確認]\n A --> B")
        page.locator('[data-size="A4"] .inspect-svg').click()
        options = select.locator("option").all_text_contents()
        assert len(options) == 3 and options[1] != options[2] and "[1/2]" in options[1]
        select.select_option("1")
        select.select_option("")
        assert (
            not page.locator("#route-overlay").is_visible()
            and not page.locator("#route-readout").inner_text()
        )
        page.locator("#close-loupe").click()
        edit(page, "flowchart TD\n A[原稿]")
        page.locator('[data-size="A4"] .inspect-svg').click()
        assert not page.locator("#route-controls").is_visible()
        page.locator("#close-loupe").click()
        page.locator("#draft").fill("sequenceDiagram\n A->>B: result")
        assert not page.locator(".inspect-svg:visible").count()
        page.locator("#draft").press("Control+Enter")
        settled(page)
        assert (
            page.locator(".failure").count() == 2
            and not page.locator(".inspect-svg:visible").count()
        )
        assert not page.locator("#route-overlay").is_visible()
        checks.append(
            "外部描画・空の辺一覧・循環・同名多重辺・終点の各印・未反映・構文非対応"
        )
        # Large viewing-mode source is fitted by the sheet. The measured millimetres
        # must agree with that physical transform, even at a different preview zoom.
        page.locator("#mode").select_option("view")
        settled(page)
        chain = "flowchart TD\n" + "\n".join(
            f"  n{i}[原稿] --> n{i + 1}[原稿]" for i in range(35)
        )
        edit(page, chain)
        factor = page.locator('[data-size="A5"] .drawing').evaluate(
            "el=>new DOMMatrix(getComputedStyle(el).transform).a"
        )
        assert 0 < factor < 0.95, factor
        oversized = download(page, '[data-size="A5"] .save', root)
        page.locator('[data-size="A5"] .inspect-svg').click()
        assert "紙面の縮小" in page.locator("#loupe-info").inner_text()
        verify_selected(page, ET.parse(oversized).getroot(), factor)
        page.locator("#close-loupe").click()
        assert not network and not errors, (network, errors)
        checks.append("閲覧時に紙面へ追加縮小した35本も実寸換算")
    with browser_session(
        engine=engine, touch=True, viewport={"width": 320, "height": 690}
    ) as (ctx, _, mobile_network):
        page = ctx.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        open_page(page, project, FIELD)
        page.locator('[data-size="A5"] .inspect-svg').tap()
        select = page.get_by_label("計測する接続線")
        select.select_option(str(dotted))
        page.locator("#zoom-level").select_option("300")
        mobile = page.locator(
            "#loupe"
        ).evaluate("""dialog => {
            const sel=document.querySelector("#route-edge").getBoundingClientRect();
            const stage=document.querySelector("#loupe-stage"), s=stage.getBoundingClientRect();
            const path=document.querySelector("#route-highlight").getBoundingClientRect();
            return {width:innerWidth, dialogWidth:dialog.clientWidth, overflow:dialog.scrollWidth-dialog.clientWidth,
                touchHeight:sel.height, highlightVisible:path.bottom>=s.top && path.top<=s.bottom && path.right>=s.left && path.left<=s.right};}""")
        assert (
            mobile["overflow"] <= 1
            and mobile["touchHeight"] >= 44
            and mobile["highlightVisible"]
        ), mobile
        page.locator("#zoom-level").select_option("fit")
        page.wait_for_function(
            "() => {const e=document.querySelector('#loupe-stage');return e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1}"
        )
        capture(page, captures, "route-meter-mobile.png")
        page.locator("#close-loupe").tap()
        assert not mobile_network and not errors, (mobile_network, errors)
    return {
        "browser": engine,
        "version": env[engine],
        "checks": checks,
        "fieldNotes": rows,
        "markers": special,
        "overflowScale": factor,
        "touch": mobile,
        "externalRequests": [],
        "pageErrors": [],
        "downloadSha256": hashlib.sha256(saved).hexdigest(),
        "highlightPixelsOutsideCaption": changed_pixels,
        "comparisonSHA256": comparison_hashes(project),
        "bundleSHA256": bundle_hashes(project),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    cli.add_argument("--project", type=Path, default=ROOT)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--captures", type=Path)
    args = cli.parse_args()
    result = run(args.browser, args.project, args.captures)
    if args.out:
        write_json(args.out, result)
    print(
        f"{args.browser}: verified field-note and overflow edges, keyboard, markers, print isolation and touch"
    )
