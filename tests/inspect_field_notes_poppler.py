"""Measure the printed rails and terminal whitespace directly in Poppler rasters."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import write_json
from inspect_proof_grayscale import grayscale_pixels
from review_print_geometry import digest

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/rc5"
PDF = EVIDENCE / "specimens/field-notes-proof.pdf"


def bands(mask):
    """Return half-open intervals of consecutive selected raster rows."""
    changes = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return list(zip(changes[::2].tolist(), changes[1::2].tolist()))


def measure(image, labels, dpi, threshold):
    def px(pt):
        return round(pt * dpi / 72)

    def word(name):
        node = next(w for w in labels if w.text == name)
        return [
            (float(node.get("xMin")) + float(node.get("xMax"))) / 2,
            float(node.get("yMin")),
            float(node.get("yMax")),
        ]

    coast, _, source_bottom = word("海辺の記録を選ぶ")
    excerpt, _, _ = word("季節の比較記事を探す")
    target, target_top, _ = word("特集の構成を")
    # Select strips inside each rail, away from corners and the dashed-edge label.
    # The text boxes only locate the search area. Neither SVG nor PDF paths supply Y.
    top, bottom = px(source_bottom), px(target_top)

    def coverage(left, right):
        return np.mean(image[top:bottom, px(left) : px(right)] < threshold, axis=1)

    left_span, right_span = target - coast, excerpt - target
    solid = coverage(coast + 0.19 * left_span, coast + 0.52 * left_span)
    beyond_solid = coverage(target - 0.14 * left_span, target - 0.10 * left_span)
    dashed = coverage(target + 0.31 * right_span, target + 0.46 * right_span)
    axes = []
    for mask in [
        (solid > 0.90) & (beyond_solid < 0.10),
        (dashed > 0.29) & (dashed < 0.69),
    ]:
        candidates = [(a, b) for a, b in bands(mask) if 1 <= b - a <= px(1.35)]
        assert len(candidates) == 1, (dpi, threshold, candidates)
        a, b = candidates[0]
        axes.append(top + (a + b) / 2)

    center, ymin, ymax = word("配布部数を記録する")
    start = px((ymin + ymax) / 2)
    # A wide strip avoids lettering and the rounded terminal corners.
    end = start + px(31)
    terminal = image[start:end, px(center - 18) : px(center + 18)]
    strokes = bands(np.all(terminal < threshold, axis=1))
    assert len(strokes) == 2, (dpi, threshold, strokes)
    gap = terminal[strokes[0][1] : strokes[1][0]]
    white_rows = np.all(gap >= threshold, axis=1)
    assert white_rows.all(), (dpi, threshold, white_rows.sum(), len(gap))
    mm = 25.4 / dpi
    return {
        "grayThreshold": threshold,
        "railCentersPx": axes,
        "terminalWhiteRows": len(gap),
        "railPageYmm": [round(y * mm, 4) for y in axes],
        "railDeltaMm": round(abs(axes[0] - axes[1]) * mm, 4),
        "terminalWhiteGapMm": round(len(gap) * mm, 4),
    }


def main():
    reference_path = EVIDENCE / "printed-ink-chromium.json"
    reference = json.loads(reference_path.read_text())
    assert reference["pdfSHA256"] == digest(PDF)
    text = subprocess.check_output(["pdftotext", "-bbox", str(PDF), "-"])
    pages = ElementTree.fromstring(text).findall(".//{*}page")
    assert len(pages) == len(reference["pages"]) == 4
    records = []
    with TemporaryDirectory() as temp:
        for number, (page, previous) in enumerate(zip(pages, reference["pages"]), 1):
            labels = page.findall(".//{*}word")
            captions = {word.text for word in labels}
            assert {previous["version"].upper(), previous["paper"]} <= captions
            assert number == previous["page"]
            for dpi in (300, 600):
                pixels = grayscale_pixels(PDF, number, dpi, Path(temp))
                measurements = []
                for threshold in (128, 192, 248, 255):
                    actual = measure(pixels, labels, dpi, threshold)
                    # Include subpixel coverage at the two ink boundaries and reference rounding.
                    tolerance = 25.4 / dpi + 0.5 * 25.4 / 600
                    for key in ("railDeltaMm", "terminalWhiteGapMm"):
                        assert abs(actual[key] - previous[key]) <= tolerance, (
                            dpi,
                            key,
                            actual,
                            previous,
                        )
                    for a, b in zip(actual["railPageYmm"], previous["railPageYmm"]):
                        assert abs(a - b) <= tolerance, (dpi, a, b)
                    measurements.append(actual)
                records.append(
                    {
                        "page": previous["page"],
                        "paper": previous["paper"],
                        "version": previous["version"],
                        "dpi": dpi,
                        "measurements": measurements,
                    }
                )
    renderer = subprocess.run(
        ["pdftoppm", "-v"], capture_output=True, text=True, check=True
    )
    write_json(
        EVIDENCE / "printed-raster-poppler.json",
        {
            "pdfSHA256": digest(PDF),
            "comparisonSHA256": digest(reference_path),
            "renderer": renderer.stderr.splitlines()[0],
            "method": "Popplerの文字位置を目印に、左右の水平区間のインク中心と、最終ノード下辺からグループ下枠まで連続する白い画素行を計数した。閾値未満はインク、以上は白とする。",
            "comparisonTolerance": "対象の解像度で1画素と参照用600 dpi画像の半画素",
            "records": records,
        },
    )


if __name__ == "__main__":
    main()
