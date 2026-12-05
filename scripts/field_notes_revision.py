"""Render the annotated field-notes manuscript through the shipping API and measure the two marked regions."""

import argparse
import io
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import fitz
from PIL import Image, ImageDraw, ImageFont

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from print_layout_specimens import physical_page
from review_print_geometry import NS, box, digest, inspect, number, route, stroke
from theme_gallery import standalone_svg

OUT = ROOT / "evidence/rc5"
OLD = ROOT / "evidence/rc4/specimens"
VERSIONS = ("rc5", "rc4")
MM = 25.4 / 72


def geometry(svg):
    root = ET.fromstring(svg)
    height = number(root, "height")
    to_mm = height / float(root.get("viewBox").split()[3]) * MM

    def member(attribute, value, tag):
        return root.find(f".//{NS}g[@{attribute}='{value}']/{NS}{tag}")

    def frame(group):
        return member("data-group", group, "rect[@data-zg-rule='group']")

    def rect_bottom(element):
        _, top, _, h = box(element)
        return top + h

    def edge(source):
        line = member("data-edge", f"L_{source}_outline_0", "path")
        return route(line)[0]

    upper, lower = frame("gather"), frame("publish")
    terminal = member("data-node", "record", "rect")
    bottom = rect_bottom(lower) - rect_bottom(terminal)
    upper_end, lower_start = rect_bottom(upper), number(lower, "y")
    label = box(member("data-edge-label", "L_excerpt_outline_0", "rect"))
    left, right = edge("coast"), edge("excerpt")
    center = edge("woods")
    assert len(left) == len(right) == 4 and len(center) == 2
    assert center[0][0] == center[1][0]
    assert left[1][1] == left[2][1] and right[1][1] == right[2][1]

    def line_clearance(points):
        x1, x2 = sorted((points[1][0], points[2][0]))
        x, y, w, h = label
        dx = max(x1 - (x + w), x - x2, 0)
        dy = max(points[1][1] - (y + h), y - points[1][1], 0)
        return (dx**2 + dy**2) ** 0.5

    return {
        "heightMm": round(height * MM, 3),
        "railDeltaMm": round(abs(left[1][1] - right[1][1]) * to_mm, 4),
        "railFromUpperFrameMm": [
            round((pts[1][1] - upper_end) * to_mm, 3) for pts in (left, right)
        ],
        "railToLowerFrameMm": [
            round((lower_start - pts[1][1]) * to_mm, 3) for pts in (left, right)
        ],
        "terminalRuleGapMm": round(bottom * to_mm, 4),
        "terminalWhiteGapMm": round(
            (bottom - (stroke(lower) + stroke(terminal)) / 2) * to_mm, 4
        ),
        "labelToLateralLinesMm": round(
            min(map(line_clearance, (left, right))) * to_mm, 4
        ),
        "mergeTipSpacingMm": [
            round((b[-1][0] - a[-1][0]) * to_mm, 3)
            for a, b in [(left, center), (center, right)]
        ],
    }


def accept(previous, current, case):
    assert previous["railDeltaMm"] > 2
    assert current["railDeltaMm"] < 0.02, current
    assert min(current["railFromUpperFrameMm"] + current["railToLowerFrameMm"]) > 1, (
        current
    )
    assert current["labelToLateralLinesMm"] >= 0.5, current
    assert current["terminalWhiteGapMm"] >= 3.5, current
    assert current["terminalWhiteGapMm"] - previous["terminalWhiteGapMm"] >= 1.5
    assert abs(current["mergeTipSpacingMm"][0] - current["mergeTipSpacingMm"][1]) < 0.02
    assert case["fits"] and case["scale"] == 1 and case["totalBends"] == 4
    assert case["minimumEdgeLabelPt"] >= 7.49 and case["minimumRulePt"] >= 0.499
    assert (
        min(
            case["edges"][key]["entryMm"]
            for key in ("coast-outline", "excerpt-outline")
        )
        >= 4
    )


def collect(engine, make_book):
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    results, drawings = {}, {}
    with (
        browser_session(engine=engine, strict=True) as (ctx, environment, network),
        clean_consumer(ctx) as page,
    ):
        data = (ROOT / "comparison/font-data.js").read_text()
        assets = json.loads(data.split(" = ", 1)[1].rstrip(";\n"))
        assert page.evaluate("Zugumi.version") == "0.1.0-rc.5"
        for size in ("A5", "A4"):
            old_file = OLD / f"field-notes-{size.lower()}.svg"
            assert (
                digest(old_file)
                == json.loads((OLD / "specimens.json").read_text())["files"][
                    old_file.name
                ]
            )
            old = old_file.read_text()
            result = render(page, theme=theme, paper=size, mode="proof")
            assert result["ok"] and result["source"] == FIELD, result.get("diagnostics")
            complete = inspect(result)
            current = geometry(result["svg"])
            baseline = geometry(old)
            accept(baseline, current, complete)
            results[size] = {
                "old": baseline,
                "new": current,
                "printedLayout": complete,
                "oldSVG_SHA256": digest(old_file),
            }
            drawings["rc4", size] = old
            drawings["rc5", size], _ = standalone_svg(result["svg"], assets)
        assert not network
        if make_book:
            specimens = OUT / "specimens"
            specimens.mkdir(parents=True, exist_ok=True)
            for size in results:
                (specimens / f"field-notes-{size.lower()}.svg").write_text(
                    drawings["rc5", size]
                )
            book_path = specimens / "field-notes-proof.pdf"
            with fitz.open() as book:
                toc = []
                for size in ("A5", "A4"):
                    for version in VERSIONS:
                        edition = "修正後" if version == "rc5" else "修正前"
                        title = f"自然観察通信の編集工程　{edition} {version.upper()}"
                        pdf, margins = physical_page(
                            page,
                            drawings[version, size],
                            size,
                            title,
                            "潮風出版　印刷向け・校正",
                        )
                        with fitz.open(stream=pdf, filetype="pdf") as rendered:
                            assert len(rendered) == 1
                            page_text = "".join(rendered[0].get_text().split())
                            assert all(
                                k in page_text
                                for k in (
                                    edition,
                                    "取材と資料集め",
                                    "特集の構成を決める",
                                    "配布部数を記録する",
                                    "比較できる過去記事がある場合",
                                )
                            )
                            book.insert_pdf(rendered)
                        toc.append(
                            [1, f"{size}　{edition} {version.upper()}", len(book)]
                        )
                        results[size][version + "MarginMm"] = [
                            round(v, 2) for v in margins
                        ]
                book.set_toc(toc)
                book.set_metadata(
                    {
                        "title": "自然観察通信の編集工程　原寸校正　RC5・RC4",
                        "author": "Zugumi",
                    }
                )
                book.save(book_path, garbage=4, deflate=True)
            make_detail(book_path, results, specimens / "routing-detail.png")
    write_json(
        OUT / f"proof-{engine}.json",
        {
            "environment": environment,
            "sourceSHA256": digest(ROOT / "fixtures/field-notes.mmd"),
            "bundleSHA256": digest(ROOT / "dist/zugumi.js"),
            "externalRequests": network,
            "paper": results,
        },
    )


def make_detail(pdf, rows, output):
    # Crops use PDF page coordinates and the same raster scale in both columns.
    # Locate the two regions by searchable labels so revisions may shift vertically.
    def crop(page, start, end, top, bottom, zoom):
        first, last = page.search_for(start)[-1], page.search_for(end)[-1]
        clip = fitz.Rect(35, first.y0 + top, page.rect.width - 35, last.y1 + bottom)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
        return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")

    def font(size, serif=False):
        name = "Serif" if serif else "Sans"
        return ImageFont.truetype(
            f"/usr/share/fonts/opentype/noto/Noto{name}CJK-Regular.ttc", size, index=0
        )

    with fitz.open(pdf) as book:
        panels = []
        for i in (1, 0):
            p = book[i]
            panels.append(
                [
                    crop(p, "海辺の記録を選ぶ", "決める", -7, 10, 1.65),
                    crop(p, "観察会で配る", "配布部数を記録する", -5, 21, 1.65),
                ]
            )
    widths = [max(im.width for im in pair) for pair in panels]
    h1, h2 = [max(pair[i].height for pair in panels) for i in range(2)]
    pad, gap = 24, 16
    canvas = Image.new(
        "RGB", (sum(widths) + 2 * pad + gap, 173 + h1 + h2 + 44), "#f2f3ed"
    )
    d = ImageDraw.Draw(canvas)
    d.text((pad, 10), "自然観察通信の編集工程", font=font(32, True), fill="#203a37")
    d.text((pad, 58), "A5 ／ 合流線と下枠の余白", font=font(18), fill="#465c55")
    d.line((pad, 95, canvas.width - pad, 95), fill="#658079", width=2)
    for col, (versions, photos) in enumerate(
        zip([("修正前　RC4", "old"), ("修正後　RC5", "new")], panels, strict=True)
    ):
        edition, key = versions
        data = rows["A5"][key]
        x = pad + col * (widths[0] + gap)
        d.text((x, 103), edition, font=font(22, True), fill="#23483f")
        d.text(
            (x, 141),
            f"左右の横線の高低差　{data['railDeltaMm']:.2f} mm",
            font=font(16),
            fill="#23483f",
        )
        canvas.paste(photos[0], (x, 170))
        y = 170 + h1 + 9
        d.text(
            (x, y),
            f"最終工程と下枠の間の白地　{data['terminalWhiteGapMm']:.2f} mm",
            font=font(16),
            fill="#23483f",
        )
        canvas.paste(photos[1], (x, y + 29))
    canvas.save(output, optimize=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    cli.add_argument(
        "--book",
        action="store_true",
        help="Print the full-size four-page Chromium proof",
    )
    args = cli.parse_args()
    if args.book and args.browser != "chromium":
        sys.exit("Chromium is required for PDF output")
    collect(args.browser, args.book)
