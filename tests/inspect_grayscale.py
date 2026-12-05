"""Inspect four equal-scale A5 merge crops using their original screenshot pixels."""

from collections import Counter
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

from PIL import Image, ImageColor, ImageDraw, ImageFont, __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
THEMES = [
    ("sumikei", "墨罫", "band", "明るい見出し帯"),
    ("shoseki", "書籍", "outline", "白地の見出しと下罫"),
    ("chohyo", "帳票", "tab", "輪郭を持つ見出しタブ"),
    ("shiokaze", "潮風出版", "band", "明朝の見出しと帯"),
]
# Accepted screen proof for these four supplied fixtures. Monochrome levels
# are regression values for this rasterizer, not a printer density standard.
APPROVED = {
    "sumikei": (34, 228),
    "shoseki": (36, None),
    "chohyo": (25, 219),
    "shiokaze": (52, 229),
}
NS = "{http://www.w3.org/2000/svg}"
DPR = 2
WIDTH, HEIGHT = 776, 308


def sha256(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def painted(element, property, counts):
    rgb = ImageColor.getrgb(element.attrib[property])
    # Count original, fully covered RGB pixels; anti-aliased border pixels
    # cannot establish the source swatch. Grayscale itself uses Pillow RGB→L.
    assert counts[rgb] > 0, (property, rgb)
    gray = Image.new("RGB", (1, 1), rgb).convert("L").getpixel((0, 0))
    return {"rgb": list(rgb), "gray8": gray, "exactRGBPixels": counts[rgb]}


def runs(bits):
    return [(k, len(list(group))) for k, group in groupby(bits)]


def inspect(record, key, header_style):
    base = f"print-{key}-a5"
    paths = {
        k: EVIDENCE / "specimens" / (base + suffix)
        for k, suffix in [("page", ".png"), ("merge", "-merge.png"), ("svg", ".svg")]
    }
    root = ET.parse(paths["svg"]).getroot()
    node = root.find(".//*[@data-node='outline']")
    group = root.find(".//*[@data-group='publish']")
    assert node is not None and group is not None
    box = node.find(NS + "rect")
    assert box is not None
    with Image.open(paths["page"]) as page, Image.open(paths["merge"]) as merge:
        area = record["mergeCropPixels"]
        assert record["fits"] and record["paperPreviewScale"] == 1
        assert (
            0 < area[0] < area[2] < page.width and 0 < area[1] < area[3] < page.height
        )
        assert merge.mode == "RGB" and merge.size == (WIDTH, HEIGHT)
        assert page.crop(area).convert("RGB").tobytes() == merge.tobytes()
        counts = Counter(merge.get_flattened_data())
        gray = merge.convert("L")

    ink = painted(node.find(".//" + NS + "text"), "fill", counts)
    paper = painted(box, "fill", counts)
    rule = painted(box, "stroke", counts)
    decoration = group[1]
    if header_style == "outline":
        assert decoration.tag == NS + "path" and decoration.attrib["fill"] == "none"
        assert painted(decoration, "stroke", counts)["gray8"] == rule["gray8"]
        band = None
    else:
        assert decoration.tag == NS + "rect"
        assert (decoration.attrib["stroke"] != "none") == (header_style == "tab")
        band = painted(decoration, "fill", counts)
        assert ink["gray8"] < band["gray8"] < paper["gray8"]
    assert paper["gray8"] == 255 and rule["gray8"] < paper["gray8"]
    assert (ink["gray8"], band["gray8"] if band else None) == APPROVED[key]

    # Capture centers the crop on the target and starts 96 CSS pixels above
    # the top of its bounding box. Both coordinates are unclamped (checked above).
    cx = float(box.attrib["x"]) + float(box.attrib["width"]) / 2
    top = float(box.attrib["y"])

    def px(x):
        return round(WIDTH / 2 + DPR * (x - cx))

    def py(y):
        return round(DPR * (96 + y - top))

    # At the widest part of the arrow tips the raster must have 3 distinct
    # dark runs, in the same positions as the 3 SVG edges entering this box.
    incoming = {}
    for edge in root.iter(NS + "g"):
        edge_id = edge.get("data-edge", "")
        if re.fullmatch(r"L_(coast|woods|excerpt)_outline_0", edge_id):
            path = edge.find(NS + "path")
            assert path is not None and "url(#" in path.attrib["marker-end"]
            incoming[edge_id.split("_")[1]] = path
    assert set(incoming) == {"coast", "woods", "excerpt"}
    vertices = {}
    for source, edge in incoming.items():
        vertices[source] = [
            (float(x), float(y))
            for x, y in re.findall(r"[ML](-?[\d.]+)\s+(-?[\d.]+)", edge.attrib["d"])
        ]
        assert (edge.attrib["stroke-dasharray"] != "none") == (source == "excerpt")
    tip_centers = sorted(px(v[-1][0]) for v in vertices.values())
    y = py(top) - 5
    bits = [
        gray.getpixel((x, y)) < 175
        for x in range(tip_centers[0] - 14, tip_centers[-1] + 15)
    ]
    dark_runs = [n for dark, n in runs(bits) if dark]
    assert len(dark_runs) == 3 and min(dark_runs) >= 2
    for x in tip_centers:
        assert min(gray.getpixel((x + dx, y)) for dx in (-1, 0, 1)) < 175

    # Read a horizontal segment in the dashed route immediately before the
    # right arrow. Take the darkest adjacent row to absorb subpixel alignment.
    start, end = vertices["excerpt"][-3:-1]
    assert start[1] == end[1]
    left, right = sorted((px(start[0]), px(end[0])))
    y_dash = py(start[1])
    scan = [
        min(gray.getpixel((x, y_dash + dy)) for dy in range(-2, 3)) < 180
        for x in range(left + 14, right - 8)
    ]
    stripes = runs(scan)
    dash_runs = sum(dark and n >= 2 for dark, n in stripes)
    gaps = sum(not dark and n >= 2 for dark, n in stripes)
    assert dash_runs >= 3 and gaps >= 3
    return gray, {
        "files": {str(p.relative_to(ROOT)): sha256(p) for p in paths.values()},
        "cropPixels": area,
        "ink": ink,
        "paper": paper,
        "rule": rule,
        "band": band,
        "paperMinusBandGray8": paper["gray8"] - band["gray8"] if band else None,
        "headerStyle": header_style,
        "incoming": sorted(incoming),
        "arrowScanY": y,
        "arrowCentersX": tip_centers,
        "arrowDarkRunWidths": dark_runs,
        "dashedSource": "excerpt",
        "dashScanX": [left + 14, right - 8],
        "dashScanY": y_dash,
        "dashDarkRuns": dash_runs,
        "dashGaps": gaps,
    }


def main():
    records = {
        x["key"]: x
        for x in json.loads((EVIDENCE / "specimens.json").read_text())["figures"]
    }
    lock = json.loads((ROOT / "scripts/browser-lock.json").read_text())
    assert pillow_version == lock["pillowPython"]
    font_path = Path(
        subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
        )
    )
    assert sha256(font_path) == lock["fonts"]["Noto Sans CJK JP"]
    sizes = {
        n: ImageFont.truetype(
            font_path, n, index=lock["fontFaces"]["Noto Sans CJK JP"]["index"]
        )
        for n in (19, 22, 28, 42)
    }
    sheet = Image.new("L", (1660, 976), 247)
    d = ImageDraw.Draw(sheet)

    def label(x, y, text, size, gray=34):
        d.text((x, y), text, font=sizes[size], fill=gray, anchor="lt")

    label(36, 26, "A5の合流部を白黒で読む", 42)
    label(
        38,
        86,
        "印刷向け方式　｜　各欄は同じ388 × 154 CSS pxの切り出し。元画像を2倍解像度のまま掲載。",
        22,
        73,
    )
    result = {}
    for i, (theme, name, style, heading) in enumerate(THEMES):
        image, row = inspect(records[f"print-{theme}-a5"], theme, style)
        result[theme] = row
        x = 36 + (i % 2) * 812
        y = 144 + (i // 2) * 378
        label(x, y, name, 28)
        label(x + 152, y + 5, heading, 19, 77)
        band = row["band"]["gray8"] if row["band"] else "なし"
        note = f"墨 {row['ink']['gray8']}　帯 {band}　白地 {row['paper']['gray8']}"
        d.text((x + WIDTH, y + 5), note, font=sizes[19], fill=48, anchor="rt")
        sheet.paste(image, (x, y + 46))
        d.rectangle((x - 1, y + 45, x + WIDTH, y + 46 + HEIGHT), outline=189)
    label(
        38,
        911,
        "8ビットの画素値（0＝黒、255＝白）。右からの破線と3つの矢頭を同じ位置で比較できる。",
        19,
        67,
    )
    label(
        38,
        944,
        "画面用RGBの白黒変換による観測。印刷機の網点・インク濃度・用紙での読みやすさは実紙で検収する。",
        19,
        67,
    )
    output = EVIDENCE / "review/gray-merge.png"
    output.parent.mkdir(exist_ok=True)
    sheet.save(output, optimize=True)
    report = {
        "method": "Pillow RGB to L, 0.299 R + 0.587 G + 0.114 B on 8-bit sRGB samples. 0 black, 255 white.",
        "scope": "Screen raster. Optical print density, CMYK separations, halftone reproduction and physical legibility are not measured.",
        "cssCrop": [388, 154],
        "pixels": [WIDTH, HEIGHT],
        "devicePixelRatio": DPR,
        "pillow": pillow_version,
        "reviewImageSHA256": sha256(output),
        "captures": result,
    }
    (EVIDENCE / "grayscale.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        "4 same-scale A5 crops: grayscale swatches, three visible arrow tips and dashed input verified."
    )


if __name__ == "__main__":
    main()
