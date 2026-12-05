"""Render the printed A5 join at one physical scale in all eight RC5 themes."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from field_notes_revision import geometry
from print_layout_specimens import physical_page
from review_print_geometry import digest
from theme_gallery import THEMES, standalone_svg

DPI = 192
MM_TO_PT = 72 / 25.4
THEME_NAMES = [(key, name) for key, name, _ in THEMES if key != "shiokaze"]
THEME_NAMES.append(("shiokaze", "潮風出版"))
SUBJECTS = {
    '[data-node="coast"]': "海辺の記録を選ぶ",
    '[data-node="woods"]': "林の記録を選ぶ",
    '[data-node="excerpt"]': "季節の比較記事を探す",
    '[data-edge-label="L_excerpt_outline_0"]': "比較できる過去記事がある場合",
    '[data-node="outline"]': "特集の構成を決める",
}
# Page coordinates are physical CSS pixels before printing, not arbitrary SVG units.
LOCATE = """selectors => {
  const svg = document.querySelector(".art svg");
  const {left, top} = svg.closest("article").getBoundingClientRect();
  const bounds = s => {
    const target = svg.querySelector(s), rect = target.getBoundingClientRect();
    return [rect.left-left, rect.top-top, rect.right-left, rect.bottom-top].map(c => c*0.75);
  };
  const marker = Math.max(...Array.from(svg.querySelectorAll("marker"),
    m => Number(m.getAttribute("markerHeight"))));
  return {boxes: selectors.map(bounds), markerPt: marker*svg.getScreenCTM().d*0.75};
}"""


def one_crop(pdf_bytes, location):
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        assert len(pdf) == 1
        page = pdf[0]
        targets = [fitz.Rect(*coords) for coords in location["boxes"]]
        for rect, label in zip(targets, SUBJECTS.values(), strict=True):
            actual = "".join(page.get_textbox(rect + (-0.9, -0.9, 0.9, 0.9)).split())
            assert label in actual, (label, actual)
        # Leave enough space for all three incoming arrowheads above the source
        # boxes, including the heavier themes. Use the entire 118 mm type area.
        clip = fitz.Rect(
            14 * MM_TO_PT,
            min(r.y0 for r in targets[:3]) - location["markerPt"] - 2,
            134 * MM_TO_PT,
            targets[-1].y1 + 4,
        )
        # The nearby branch names are optional in this detail. If a crop edge
        # reaches their ink, include the whole line instead of showing half a glyph.
        spans = [
            fitz.Rect(span["bbox"])
            for block in page.get_text("dict")["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
            if span["text"].strip()
        ]
        for _ in range(len(spans) + 1):
            old = tuple(clip)
            for text in spans:
                if text.x0 >= clip.x1 or text.x1 <= clip.x0:
                    continue
                if text.y0 - 0.8 < clip.y0 < text.y1 + 0.8:
                    clip.y0 = text.y0 - 1.2
                if text.y0 - 0.8 < clip.y1 < text.y1 + 0.8:
                    clip.y1 = text.y1 + 1.2
            if old == tuple(clip):
                break
        assert all(clip.contains(rect) for rect in targets)
        assert page.rect.contains(clip)
        for text in spans:
            if clip.intersects(text):
                assert clip.contains(text), (clip, text)
        pixels = page.get_pixmap(dpi=DPI, clip=clip, alpha=False)
        image = Image.open(io.BytesIO(pixels.tobytes("png"))).convert("RGB")
        return image, [round(v, 3) for v in clip]


def typeface(size, serif=False):
    family = "Serif" if serif else "Sans"
    path = Path(f"/usr/share/fonts/opentype/noto/Noto{family}CJK-Regular.ttc")
    return ImageFont.truetype(str(path), size, index=0)


def compose(tiles, out):
    outer, gap, card_pad, heading = 32, 22, 15, 57
    column = max(image.width for image, _ in tiles) + 2 * card_pad
    row_sizes = [
        max(tiles[i][0].height, tiles[i + 1][0].height) + heading + card_pad
        for i in range(0, len(tiles), 2)
    ]
    page = Image.new(
        "RGB",
        (2 * column + 2 * outer + gap, 142 + sum(row_sizes) + 3 * gap + outer),
        "#f3f2ed",
    )
    draw = ImageDraw.Draw(page)
    ink, muted = "#1f3532", "#465951"
    draw.text((outer, 9), "合流部のテーマ比較", font=typeface(44, True), fill=ink)
    draw.text(
        (outer, 84),
        "自然観察通信の編集工程　｜　A5・全8テーマを同じ縮尺で表示",
        font=typeface(23),
        fill=muted,
    )
    scale_right = page.width - outer - 4
    scale_left = scale_right - round(10 * DPI / 25.4)
    draw.text(
        ((scale_left + scale_right) / 2, 81),
        "10 mm",
        anchor="ms",
        font=typeface(20),
        fill=muted,
    )
    draw.line((scale_left, 95, scale_right, 95), fill=muted, width=3)
    for x in (scale_left, scale_right):
        draw.line((x, 91, x, 100), fill=muted, width=3)
    top = 142
    for row, height in enumerate(row_sizes):
        for col in range(2):
            image, meta = tiles[2 * row + col]
            left = outer + col * (column + gap)
            draw.rectangle(
                (left, top, left + column - 1, top + height - 1), fill="#ffffff"
            )
            draw.line((left, top, left + column - 1, top), fill="#83978d", width=2)
            draw.text(
                (left + card_pad, top + 5),
                meta["title"],
                font=typeface(30, True),
                fill=ink,
            )
            data = f"本文 {meta['nodePt']:g} pt　罫 {meta['rulePt']:g} pt"
            draw.text(
                (left + column - card_pad, top + 37),
                data,
                anchor="rs",
                font=typeface(19),
                fill=muted,
            )
            page.paste(image, (left + (column - image.width) // 2, top + heading))
        top += height + gap
    page.save(out, optimize=True, dpi=(DPI, DPI))
    return list(page.size)


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    tiles = []
    external = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    font_js = (ROOT / "comparison/font-data.js").read_text()
    assets = json.loads(font_js.split(" = ", 1)[1].rstrip(";\n"))
    with (
        browser_session(engine="chromium", strict=True) as (ctx, environment, network),
        clean_consumer(ctx) as consumer,
    ):
        assert consumer.evaluate("Zugumi.version") == "0.1.0-rc.5"
        proof = ctx.new_page()
        for key, name in THEME_NAMES:
            result = render(
                consumer,
                theme=external if key == "shiokaze" else key,
                paper="A5",
                mode="proof",
            )
            assert result["ok"] and result["source"] == FIELD and result["fits"]
            assert result["placement"]["totalScale"] == 1
            measures = geometry(result["svg"])
            assert measures["railDeltaMm"] == 0
            standalone, faces = standalone_svg(result["svg"], assets)
            printed, _ = physical_page(proof, standalone, "A5", name, "")
            where = proof.evaluate(LOCATE, list(SUBJECTS))
            image, bounds = one_crop(printed, where)
            node = proof.locator('[data-node="outline"] text')
            line = proof.locator('[data-edge="L_excerpt_outline_0"] path')
            meta = {
                "theme": key,
                "title": name,
                "cropPdfPt": bounds,
                "pixels": list(image.size),
                "nodePt": round(
                    float(node.get_attribute("font-size").removesuffix("px")) * 0.75, 3
                ),
                "rulePt": round(
                    float(line.get_attribute("stroke-width").removesuffix("px")) * 0.75,
                    3,
                ),
                "embeddedFaces": faces,
                "railDeltaMm": measures["railDeltaMm"],
            }
            tiles.append((image, meta))
        proof.close()
        assert not network
    sheet = out / "merge-themes-a5.png"
    size = compose(tiles, sheet)
    write_json(
        out / "merge-themes-a5.json",
        {
            "generator": "../../scripts/make_merge_theme_sheet.py",
            "commandFromProjectRoot": "python scripts/make_merge_theme_sheet.py",
            "bundleSha256": digest(ROOT / "dist/zugumi.js"),
            "sourceSha256": hashlib.sha256(FIELD.encode()).hexdigest(),
            "environment": environment,
            "paper": "A5",
            "mode": "proof",
            "scale": 1,
            "rasterDpi": DPI,
            "panelResizing": False,
            "pngSha256": digest(sheet),
            "dimensionsPx": size,
            "checkedLabels": list(SUBJECTS.values()),
            "externalRequests": network,
            "themes": [meta for _, meta in tiles],
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "evidence/rc5")
    generate(cli.parse_args().output)
