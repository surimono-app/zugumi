"""Measure supported workbench choices for the original bypass-LR-01 document."""

import argparse
import hashlib
import json
import math
import subprocess
from itertools import product
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, write_json
from check_crossing_changes import intersect
from check_terminal_pixels import snapshot
from generate_route_manuscripts import DIRECTIONS, THEMES, cases
from PIL import Image, ImageDraw, ImageFont
from review_print_geometry import NS, number, route

ALL_THEMES = (*THEMES, "shiokaze")
HEIGHT_LIMIT = 90
EXAMPLES = {
    ("wakaba", "LR", "A5"): ("original", "A5・若葉・左から右"),
    ("wakaba", "LR", "A4"): ("wider-paper", "A4・若葉・左から右"),
    ("aizuri", "LR", "A5"): ("aizuri", "A5・藍摺・左から右"),
    ("wakaba", "TB", "A5"): ("top-down", "A5・若葉・上から下"),
}


def recipe(case, direction, theme, height):
    header, body = case.source.split("\n", 1)
    assert header == "flowchart LR"
    record = {
        "format": "zugumi-comparison",
        "version": 2 if height else 1,
        "manuscript": "decision",
        "engine": "print",
        "theme": theme,
        "mode": "proof",
        "appearance": {},
        "source": f"flowchart {direction}\n{body}",
    }
    if height:
        record["heightMm"] = {"A4": height, "A5": height}
    return record


def measure(svg, case):
    root = ET.fromstring(svg)
    nodes = {n.get("data-node"): n for n in root.findall(f".//{NS}g[@data-node]")}
    labels = {
        key: "".join(node.find(NS + "text").itertext()) for key, node in nodes.items()
    }
    assert labels == case.labels
    shapes = {key: node.find("*[@data-zg-rule='node']") for key, node in nodes.items()}
    assert [shapes[f"N{i}"].tag for i in range(5)] == [
        NS + tag for tag in ("polygon", "rect", "rect", "rect", "circle")
    ]
    assert number(shapes["N1"], "rx") == 0 < number(shapes["N2"], "rx")
    assert abs(number(shapes["N3"], "rx") - number(shapes["N3"], "height") / 2) < 0.001
    for key, width in case.heavy.items():
        assert (
            shapes[key].get("stroke") == "rgb(155, 53, 44)"
            and number(shapes[key], "stroke-width") == width
        )
    captions = {
        group.get("data-edge-label"): "".join(group.find(NS + "text").itertext())
        for group in root.findall(f".//{NS}g[@data-edge-label]")
    }
    edges = root.findall(f".//{NS}g[@data-edge]")
    assert len(edges) == len(case.edges)
    bends = 0
    widths = []
    distance = {}
    for i, (group, expected) in enumerate(zip(edges, case.edges, strict=True)):
        start, end, am, bm, caption = expected
        assert (group.get("data-start"), group.get("data-end")) == (start, end)
        assert captions.get(group.get("data-edge"), "") == caption
        path = group.find(f"{NS}path")
        assert ("url(" in path.get("marker-start", "")) == (am == "arrow_point")
        assert ("url(" in path.get("marker-end", "")) == (bm == "arrow_point")
        assert (path.get("stroke-dasharray", "none") != "none") == (i in (0, 1))
        widths.append(number(path, "stroke-width"))
        points, runs = route(path)
        bends += len(runs) - 1
        distance[group.get("data-edge")] = round(sum(runs) * 25.4 / 96, 3)
    assert math.isclose(widths[-1], 2 * widths[0], rel_tol=1e-5)
    points = intersect(svg)
    width_mm = number(root, "width") * 25.4 / 72
    height_mm = number(root, "height") * 25.4 / 72
    return {
        "properCrossings": len(points),
        "bends": bends,
        "widthMm": round(width_mm, 3),
        "heightMm": round(height_mm, 3),
        "thickEdgeLengthMm": distance["L_N3_N4_0"],
        "fullScale": True,
    }


def open_recipe(page, record):
    before = page.evaluate("window.completedProofs")
    page.locator("#import-file").set_input_files(
        {
            "name": "bypass.zugumi.json",
            "mimeType": "application/json",
            "buffer": json.dumps(record, ensure_ascii=False).encode(),
        }
    )
    page.wait_for_function("n => window.completedProofs > n", arg=before)
    assert page.locator("#source").text_content() == record["source"]
    assert page.locator("#mode").input_value() == "proof"
    assert page.locator("#theme").input_value() == record["theme"]
    assert page.locator("#height-a5").input_value() == (
        str(HEIGHT_LIMIT) if record.get("heightMm") else ""
    )
    for key, menu in (("paddingPt", "#padding-pt"), ("rulePt", "#rule-pt")):
        assert page.locator(menu).input_value() == str(
            record["appearance"].get(key, "")
        )
    return page.locator("section.column").evaluate_all("""sections => sections.map(section => ({
        size: section.dataset.size,
        dimensions: section.querySelector('.dimensions').textContent,
        svg: section.querySelector('.drawing svg')?.outerHTML,
        diagnostics: [...new Set(Array.from(section.querySelectorAll('.diagnostics [data-code]'), item=>item.dataset.code))],
    }))""")


def overview(path, examples):
    face = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )

    def font(px):
        return ImageFont.truetype(face, px, index=0)

    left = ("original", "padding-3pt", "wider-paper")
    right = "top-down"
    cell = 18
    gap = 18
    header = 109
    label = 74
    left_w = max(examples[k][1].width for k in left) + 2 * cell
    right_w = max(350, examples[right][1].width + 2 * cell)
    width = left_w + right_w + 3 * gap
    height = (
        max(
            sum(examples[k][1].height + label + cell + gap for k in left),
            examples[right][1].height + label + cell + gap,
        )
        + header
        + gap
    )
    canvas = Image.new("RGB", (width, height), "#f6f4ee")
    draw = ImageDraw.Draw(canvas)
    draw.text(
        (gap, 12), "申込から契約・受付終了までの配線", font=font(29), fill="#253c30"
    )
    draw.text(
        (gap, 58),
        "同じ5工程と条件・線種を原寸で校正。太線は「契約」から「受付を閉じる」までの道のり。青丸は線同士の交差です。",
        font=font(19),
        fill="#40584a",
    )

    def tile(k, x, y, w):
        title, pic, result, points = examples[k]
        draw.rectangle(
            [x, y, x + w, y + label + pic.height + cell],
            fill="white",
            outline="#cbd5cd",
            width=2,
        )
        draw.text((x + cell, y + 5), title, font=font(22), fill="#21382c")
        draw.text(
            (x + cell, y + 40),
            f"交差 {result['properCrossings']}　折れ {result['bends']}　太線 {result['thickEdgeLengthMm']:.1f} mm",
            font=font(17),
            fill="#42624b",
        )
        ox, oy = x + (w - pic.width) // 2, y + label
        canvas.paste(pic, (ox, oy))
        for cross in points:
            cx, cy = cross["point"]
            draw.ellipse(
                (ox + 2 * cx - 8, oy + 2 * cy - 8, ox + 2 * cx + 8, oy + 2 * cy + 8),
                outline="#1774af",
                width=2,
            )

    y = header
    for k in left:
        tile(k, gap, y, left_w)
        y += examples[k][1].height + label + cell + gap
    tile(right, 2 * gap + left_w, header, right_w)
    canvas.save(path)


def configurations():
    for theme, direction, height in product(
        ALL_THEMES, DIRECTIONS, (None, HEIGHT_LIMIT)
    ):
        yield "format", theme, direction, height, {}
    for padding, rule in product((None, 3, 5, 7), (None, 0.5, 0.8, 1.1)):
        style = {
            key: v
            for key, v in (("paddingPt", padding), ("rulePt", rule))
            if v is not None
        }
        yield "appearance", "wakaba", "LR", None, style


def watch_workbench(page):
    page.goto((ROOT / "comparison/index.html").as_uri() + "?engine=print&mode=proof")
    page.locator("#papers[aria-busy=false]").wait_for()
    page.evaluate("""() => {
        const papers = document.querySelector('#papers');
        window.completedProofs = 0;
        new MutationObserver(records => {
          if (papers.getAttribute('aria-busy') === 'false' && records.some(r => r.oldValue === 'true')) ++window.completedProofs;
        }).observe(papers, {attributes:true, attributeFilter:['aria-busy'], attributeOldValue:true});
    }""")


def run(output):
    examples = {}
    case = next(c for c in cases() if c.key == "bypass-LR-01")
    versions = {}
    directory = output / "bypass-options"
    directory.mkdir(parents=True, exist_ok=True)
    for browser in ("chromium", "webkit"):
        rows = {"format": [], "appearance": []}
        with browser_session(engine=browser, strict=True, dpr=2) as (ctx, env, net):
            page = ctx.new_page()
            pic = ctx.new_page()
            watch_workbench(page)
            for suite, theme, direction, height, appearance in configurations():
                settings = recipe(case, direction, theme, height)
                settings["appearance"] = appearance
                for sheet in open_recipe(page, settings):
                    size = sheet["size"]
                    svg = sheet.get("svg")
                    result = {
                        "paper": size,
                        "theme": theme,
                        "direction": direction,
                        "heightLimitMm": height,
                        "diagnostics": sheet["diagnostics"],
                        "ok": bool(svg),
                    }
                    if svg:
                        assert "追加縮小なし" in sheet["dimensions"]
                        result.update(measure(svg, case))
                    rows[suite].append(result)
                    if suite == "format":
                        example = (
                            EXAMPLES.get((theme, direction, size))
                            if height is None
                            else None
                        )
                    else:
                        result["appearance"] = appearance
                        example = (
                            (
                                "padding-3pt",
                                "A5・若葉・左から右　箱の内側の余白を3 ptに変更",
                            )
                            if appearance == {"paddingPt": 3} and size == "A5"
                            else None
                        )
                    if example and browser == "chromium":
                        assert svg
                        key, title = example
                        write_json(directory / f"{key}.zugumi.json", settings)
                        pic.set_content(
                            "<style>body{margin:0}svg{display:block}</style>" + svg
                        )
                        examples[key] = title, snapshot(pic), result, intersect(svg)
            assert not net
        versions[browser] = {
            "browserVersion": env[browser],
            "rows": rows["format"],
            "appearanceRows": rows["appearance"],
        }
        print(
            browser,
            {
                key: (len(values), sum(r["ok"] for r in values))
                for key, values in rows.items()
            },
            flush=True,
        )
    overview(output / "bypass-options.png", examples)
    write_json(
        output / "bypass-options.json",
        {
            "bundleSHA256": hashlib.sha256(
                (ROOT / "dist/zugumi.js").read_bytes()
            ).hexdigest(),
            "case": case.key,
            "originalSHA256": hashlib.sha256(case.source.encode()).hexdigest(),
            "method": "オフラインの紙面比較画面に比較設定JSONを読み込み、校正で原寸・追加縮小なしと表示されたSVGを測定。全工程・形状・矢印・条件ラベル・明示された罫色と線幅の一致を確認。自動は各判型の本文高、手動上限は双方90mm。変更した原稿は先頭行の向きだけを差し替えた。追加の書式試験では原文・若葉テーマ・左から右・高さ自動を固定し、箱の内余白と通常罫を画面で選択できる全16通りにした。",
            "browsers": versions,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc6")
    run(parser.parse_args().output)
