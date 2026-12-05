"""Compare measured white space in shipped RC5 and current SVGs at the same physical scale."""

import argparse
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import pymupdf as fitz
from PIL import Image

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL
from field_notes_revision import geometry
from print_layout_specimens import PAPER, physical_page
from review_print_geometry import (
    RC5_ZIP_SHA256,
    NS,
    baseline_dist,
    box,
    digest,
    number,
    stroke,
)

OUT = ROOT / "evidence/rc6"
DIRECTIONS = {"TB": "下枠", "BT": "上部の見出し帯", "LR": "右枠", "RL": "左枠"}


def measure(svg, group, node, direction):
    root = ET.fromstring(svg)
    g = root.find(f".//*[@data-group='{group}']")
    frame = g.find("*[@data-zg-rule='group']")
    n = root.find(f".//*[@data-node='{node}']/*[@data-zg-rule='node']")
    gx, gy, gw, gh = box(frame)
    x, y, w, h = box(n)
    if direction == "BT":
        band = g.find("*[@data-zg-heading='band']")
        _, by, _, bh = box(band)
        gap = y - stroke(n) / 2 - (by + bh + stroke(band) / 2)
    else:
        center_gap = {"TB": gy + gh - y - h, "LR": gx + gw - x - w, "RL": x - gx}[
            direction
        ]
        gap = center_gap - (stroke(n) + stroke(frame)) / 2
    mm_per_unit = (
        number(root, "width") / float(root.get("viewBox").split()[2]) * 25.4 / 72
    )
    return round(gap * mm_per_unit, 4)


def detail(svg, group, node, direction):
    root = ET.fromstring(svg)
    frame = root.find(f".//*[@data-group='{group}']/*[@data-zg-rule='group']")
    shape = root.find(f".//*[@data-node='{node}']/*[@data-zg-rule='node']")
    fx, fy, fw, fh = box(frame)
    x, y, w, h = box(shape)
    # Every before/after pair has the same viewport and display scale.
    if direction == "TB":
        vw, vh = 164, 62
        left, top = x + w / 2 - vw / 2, y - 8
    elif direction == "RL":
        vw, vh = 154, 60
        left, top = fx - 13, y + h / 2 - vh / 2
    else:
        raise ValueError(direction)
    # Preserve original namespaces, styles and marker references via browser parsing.
    return svg, f"{left:g} {top:g} {vw:g} {vh:g}", vw, vh


def field_spread(pdf, target):
    """Show the two A5 pages at equal magnification, with RC5 on the left."""
    with fitz.open(pdf) as book:
        images = []
        for index in (1, 0):
            px = book[index].get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False)
            images.append(Image.frombytes("RGB", (px.width, px.height), px.samples))
    spread = Image.new(
        "RGB", (sum(i.width for i in images) + 36, images[0].height + 24), "#e6e8df"
    )
    left = 12
    for img in images:
        spread.paste(img, (left, 12))
        left += img.width + 12
    spread.save(target, optimize=True)


def field_proofs(page, pairs, rows, out):
    """Publish both versions as full-size pages so the margins can be compared on paper."""
    pdf = out / "field-notes-a4-a5.pdf"
    toc = []
    with fitz.open() as book:
        for size in ("A5", "A4"):
            key = "field-notes-" + size
            for version, state in (("rc6", "修正後"), ("rc5", "修正前")):
                gap = rows[key][version]
                title = f"自然観察通信の編集工程　{state} {version.upper()}"
                note = f"取材枠の下側 {gap['firstMm']:.2f} mm　編集枠の下側 {gap['lastMm']:.2f} mm"
                data, _ = physical_page(page, pairs[key][version], size, title, note)
                with fitz.open(stream=data, filetype="pdf") as single:
                    assert len(single) == 1
                    page_numbers = single[0].rect
                    assert (
                        max(
                            abs(n * 25.4 / 72 - expected)
                            for n, expected in zip(page_numbers[2:], PAPER[size])
                        )
                        < 0.7
                    )
                    content = "".join(single[0].get_text().split())
                    assert all(
                        label in content
                        for label in (
                            "観察記録を募る",
                            "特集の構成を決める",
                            "配布部数を記録する",
                        )
                    )
                    book.insert_pdf(single)
                toc.append([1, f"{size}　{state}　{version.upper()}", len(book)])
        book.set_toc(toc)
        book.set_metadata(
            {"title": "自然観察通信の編集工程　A5・A4の原寸比較", "creator": "Zugumi"}
        )
        book.save(pdf, garbage=4, deflate=True, no_new_id=True)
    field_spread(pdf, out / "field-notes-a5.png")
    return digest(pdf)


def picture(page, pairs, rows, out):
    panels = []
    for key, title, group, node, direction in (
        ("archive-handoff-A5", "「受付」の最後の箱と下枠", "desk", "stamp", "TB"),
        ("RL-A4", "右から左に読む「受付」の最後の箱と左枠", "desk", "stamp", "RL"),
        (
            "field-notes-A5",
            "自然観察通信の「取材と資料集め」と下枠",
            "gather",
            "coast",
            "TB",
        ),
    ):
        cells = []
        for ver in ("rc5", "rc6"):
            svg, view, w, h = detail(pairs[key][ver], group, node, direction)
            crop = page.evaluate(
                """([s,v,w,h])=>{const r=new DOMParser().parseFromString(s,'image/svg+xml').documentElement;r.setAttribute('viewBox',v);r.setAttribute('width',String(w*1.55));r.setAttribute('height',String(h*1.55));return new XMLSerializer().serializeToString(r)}""",
                [svg, view, w, h],
            )
            cells.append(f"<div>{crop}<b>{rows[key][ver]['firstMm']:.2f} mm</b></div>")
        panels.append(
            "<section><h2>" + escape(title) + "</h2>" + "".join(cells) + "</section>"
        )
    page.set_content(
        """<!doctype html><html lang="ja"><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{margin:0;color:#203e36;font:16px 'Noto Sans CJK JP',sans-serif}main{width:940px;padding:26px 32px;background:#f4f4ed}
    h1{font:32px 'Noto Serif CJK JP',serif;margin:0}p{margin:4px 0 17px;color:#475e53}header,section{display:grid;grid-template-columns:224px 1fr 1fr;gap:14px;align-items:center}header{border-top:2px solid #254e40;padding:12px 0 7px}header strong{text-align:center;font-size:17px}section{padding:7px 0;border-top:1px solid #c6cec4}
    h2{font-size:17px;line-height:1.7;font-weight:500}section div{background:white;padding:7px;text-align:center;display:grid;justify-items:center}section b{font-size:15px}svg{display:block}</style><main><h1>最後の工程と枠の白地</h1><p>同じ原稿を同じ倍率で拡大。距離は箱の罫の外端から枠の罫の内端まで。</p><header><span></span><strong>修正前　RC5</strong><strong>修正後　RC6</strong></header>"""
        + "".join(panels)
        + "</main>"
    )
    page.evaluate("document.fonts.ready")
    page.locator("main").screenshot(path=out / "frame-margins.png")


def run(archive, browser, out):
    src = (ROOT / "fixtures/coverage/archive-handoff.mmd").read_text()
    cases = [
        (
            d + "-A4",
            src.replace("flowchart TD", "flowchart " + d).replace(
                "direction TB", "direction " + d
            ),
            "A4",
            d,
            "desk",
            "stamp",
            "vault",
            "store",
        )
        for d in DIRECTIONS
    ]
    cases.append(
        ("archive-handoff-A5", src, "A5", "TB", "desk", "stamp", "vault", "store")
    )
    cases.extend(
        ("field-notes-" + p, FIELD, p, "TB", "gather", "coast", "publish", "record")
        for p in ("A4", "A5")
    )
    rows = {key: {} for key, *_ in cases}
    pairs = {key: {} for key, *_ in cases}
    out.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory() as tmp,
        browser_session(engine=browser, strict=True, dpr=1.5) as (ctx, env, net),
    ):
        baseline_dist(archive, Path(tmp), RC5_ZIP_SHA256)
        for version, dist in (("rc5", Path(tmp)), ("rc6", ROOT / "dist")):
            with clean_consumer(ctx, dist=dist) as page:
                for key, source, p, d, g1, n1, g2, n2 in cases:
                    result = render(page, source, "print", EXTERNAL, p, mode="proof")
                    assert result["ok"], (version, key, result["diagnostics"])
                    svg = result["svg"]
                    r = rows[key][version] = {
                        "firstMm": measure(svg, g1, n1, d),
                        "lastMm": measure(svg, g2, n2, d),
                    }
                    if key.startswith("field"):
                        r.update(geometry(svg))
                    pairs[key][version] = svg
        for key, r in rows.items():
            assert r["rc6"]["firstMm"] > r["rc5"]["firstMm"] + 1.8, (key, r)
            assert min(r["rc6"]["firstMm"], r["rc6"]["lastMm"]) >= 3.85, (key, r)
            assert abs(r["rc6"]["lastMm"] - r["rc5"]["lastMm"]) < 0.10, (key, r)
            if key.startswith("field"):
                assert r["rc6"]["railDeltaMm"] < 0.02 and r["rc6"]["heightMm"] <= (
                    180.01 if key.endswith("A5") else 267.01
                ), (key, r)
                if key.endswith("A5"):
                    assert abs(r["rc6"]["heightMm"] - r["rc5"]["heightMm"]) < 0.10, (
                        key,
                        r,
                    )
        attachments = {}
        if browser == "chromium":
            page = ctx.new_page()
            attachments["fieldProofPdfSHA256"] = field_proofs(page, pairs, rows, out)
            picture(page, pairs, rows, out)
        assert not net
        write_json(
            out / ("frame-" + browser + ".json"),
            {
                "browser": env[browser],
                "coreSHA256": digest(ROOT / "dist/zugumi.js"),
                "previousArchiveSHA256": RC5_ZIP_SHA256,
                "cases": rows,
                **attachments,
                "externalRequests": net,
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.previous, args.browser, args.output)
