"""Export live host strips through Chromium and draw a one-sheet reading guide."""

import re
import subprocess
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont


def compact(value):
    return re.sub(r"\s+", "", value)


def print_a5_strips(context, markup, print_path):
    # Each section is one already-selected Surimono strip. Ordinary browser PDF
    # CSS uses 96/72 px/pt; the host DOM uses 1.25. A 16/15 transform maps the
    # live object's physical size onto an ordinary Chromium A5 page.
    preview = context.new_page()
    try:
        preview.set_content(
            """<!doctype html><html lang="ja"><meta charset="utf-8"><style>
        @page { size:148mm 210mm;margin:0; }
        html,body { margin:0;padding:0; }
        .paper { width:148mm;height:210mm;box-sizing:border-box;padding:15mm;
                page-break-after:always;break-after:page; }
        .paper:last-child { page-break-after:auto;break-after:auto; }
        .column { width:100%;height:100%;display:flex;align-items:flex-start;justify-content:center; }
        .strip { transform:scale(1.0666666666666667);transform-origin:top center;flex:none; }
        </style><body></body></html>"""
        )
        preview.evaluate(
            """(strips)=>{for(const markup of strips){
              const paper=document.createElement('section');paper.className='paper';
              const column=document.createElement('div');column.className='column';
              const holder=document.createElement('div');holder.className='strip';
              const root=new DOMParser().parseFromString(markup,'image/svg+xml').documentElement;
              holder.append(document.importNode(root,true));column.append(holder);paper.append(column);
              document.body.append(paper);
            }}""",
            markup,
        )
        preview.pdf(path=print_path, prefer_css_page_size=True, print_background=True)
    finally:
        preview.close()


def capture(directory, source_page, saved_svg, paper, name, expected_labels):
    directory.mkdir(parents=True, exist_ok=True)
    save_path = directory / "48-steps-original.svg"
    press = name == "long-48-a5-press"
    print_path = directory / ("48-steps-a5-press.pdf" if press else "48-steps-a5.pdf")
    if not press:
        save_path.write_text(saved_svg)
    markup = source_page.locator(".mermaid-block > svg").evaluate_all(
        "(parts)=>parts.map(part=>part.outerHTML)"
    )
    labels = source_page.locator(".mermaid-block > svg").evaluate_all(
        "(parts)=>parts.map(part=>[...part.querySelectorAll('text')].map(text=>text.textContent))"
    )
    assert paper == "A5" and name in {"long-48-a5", "long-48-a5-press"}
    print_a5_strips(source_page.context, markup, print_path)
    with fitz.open(print_path) as report:
        assert len(report) == len(labels), (len(report), len(labels))
        for index, page in enumerate(report):
            actual = compact(page.get_text())
            assert all(actual.count(compact(label)) == 1 for label in labels[index]), (
                index,
                actual,
                labels[index],
            )
            assert all(
                compact(label) not in actual
                for label in expected_labels
                if label not in labels[index]
            ), index
        all_text = compact("".join(p.get_text() for p in report))
        assert all(all_text.count(compact(label)) == 1 for label in expected_labels)
        sizes = {tuple(round(v, 2) for v in page.rect[2:]) for page in report}
        assert len(sizes) == 1 and all(
            abs(a - b) < 1
            for a, b in zip(sizes.pop(), (148 / 25.4 * 72, 210 / 25.4 * 72))
        )
        if not press:
            draw_overview(report, directory / "48-steps-a5.png", labels)
        page_sizes = []
        for page in report:
            labels_pt = [
                span["size"]
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
                for span in line["spans"]
                if span["text"].startswith("校正")
            ]
            strokes = [
                drawing["width"]
                for drawing in page.get_drawings()
                if drawing.get("width") and "s" in drawing["type"]
            ]
            page_sizes.append(
                {
                    "number": page.number + 1,
                    "edgeLabelMinPt": min(labels_pt),
                    "ruleMinPt": min(strokes),
                }
            )
        within = all(
            page["edgeLabelMinPt"] >= 7.5 and page["ruleMinPt"] >= 0.5
            for page in page_sizes
        )
        if press:
            assert within, page_sizes
    return {
        "pages": len(labels),
        "labelsExtractedOnce": len(expected_labels),
        "minimaMetOnEveryPage": within,
        "measuredPages": page_sizes,
    }


def draw_overview(document, path, labels):
    face = Path(
        subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
        )
    )

    def font(px):
        return ImageFont.truetype(str(face), px, index=0)

    n = len(document)
    column = 202
    gap = 17
    crop_height = round(522 * column / 216)
    sheet = Image.new(
        "RGB", (2 * 32 + column * n + gap * (n - 1), 184 + crop_height + 55), "#f4f3ec"
    )
    pen = ImageDraw.Draw(sheet)
    pen.text(
        (32, 19), "48工程の図を、A5の切れ目から読む", font=font(30), fill="#202e2a"
    )
    pen.text(
        (32, 75),
        "Surimono の改ページ処理で選んだ帯を同じ縮尺で表示。全95ラベルがPDFから1回ずつ抽出できた。",
        font=font(16),
        fill="#3b5047",
    )
    for i, page in enumerate(document):
        x = 32 + i * (column + gap)
        pen.text((x, 119), f"{i + 1} / {n} ページ", font=font(18), fill="#18443a")
        pen.text((x, 150), f"{len(labels[i])} ラベル", font=font(14), fill="#52675d")
        # Crop the common central part of each A5 page. The actual nature and
        # scale of the strips are preserved, including the last short strip.
        center = page.rect.width / 2
        crop = fitz.Rect(center - 108, 36, center + 108, 558)
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=crop, alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        height = round(image.height * column / image.width)
        sheet.paste(image.resize((column, height), Image.Resampling.LANCZOS), (x, 184))
        pen.rectangle((x, 184, x + column - 1, 184 + height - 1), outline="#c7ccc1")
    pen.text(
        (32, sheet.height - 38),
        "各画像はPDF中央部分の切り出し。Linux Chromiumで生成した検査用PDF。",
        font=font(14),
        fill="#53675d",
    )
    sheet.save(path)


def main():
    import argparse
    import hashlib
    from contextlib import ExitStack
    from functools import partial

    import host_roundtrip_driver as driver
    from browser_env import (
        ROOT,
        browser_session,
        bundle_hashes,
        clean_consumer,
        write_json,
    )

    parser = argparse.ArgumentParser(
        description="Print the frozen host's five strips with and without explicit dimensional headroom."
    )
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/host-roundtrip")
    parser.add_argument(
        "--report", type=Path, default=ROOT / "evidence/host-roundtrip-print.json"
    )
    args = parser.parse_args()
    bridge = ROOT / "dist/surimono-bridge.js"
    with ExitStack() as stack:
        context, env, network = stack.enter_context(
            browser_session(strict=args.strict_environment)
        )
        context.set_default_navigation_timeout(90_000)
        page = stack.enter_context(clean_consumer(context))
        page.emulate_media(media="print")
        page.add_style_tag(
            content=(driver.UPSTREAM / "common.css").read_text()
            + "\n"
            + (driver.UPSTREAM / "paper.css").read_text()
        )
        page.evaluate(bridge.read_text())
        outputs = {}
        for name, theme in [
            ("long-48-a5", "sumikei"),
            (
                "long-48-a5-press",
                {
                    "schemaVersion": 1,
                    "id": "proof-margin",
                    "version": "1",
                    "sizes": {"edgePt": 7.55, "rulePt": 0.51},
                },
            ),
        ]:
            result = driver.one_case(
                page,
                driver.read_upstream(),
                name,
                driver.chain(48),
                theme=theme,
                expect="split",
                visual=partial(capture, args.output),
            )
            outputs[name] = result["pdf"]
        assert not network
    write_json(
        args.report,
        {
            "scope": "Surimono script strips were mapped from 1.25 host px/pt to ordinary Chromium print CSS; these PDFs were created on Linux.",
            "upstreamCommit": driver.UPSTREAM_SHA,
            "bundleSHA256": bundle_hashes(),
            "bridgeSHA256": hashlib.sha256(bridge.read_bytes()).hexdigest(),
            "environment": env,
            "requestedPt": {"standard": [7.5, 0.5], "withHeadroom": [7.55, 0.51]},
            "results": outputs,
        },
    )
    print(outputs)


if __name__ == "__main__":
    main()
