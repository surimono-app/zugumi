"""Independently re-read an existing WKWebView proof with PyMuPDF.

Optional development tool. Unlike the primary Mac command, this audit needs
the same PDF inspection dependency as the rest of the project's Linux suite.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import fitz
from mac_proof import CASES, LABELS, PAPERS, ROOT, ProofError, digest, require, verify


def measure(path, paper):
    with fitz.open(path) as doc:
        require(
            len(doc) == 1 and not doc.is_encrypted,
            f"{path.name} は非暗号化の1ページPDFが必要です",
        )
        page = doc[0]
        require(page.rotation == 0, f"{path.name} の用紙が回転しています")
        size = [page.rect.width, page.rect.height]
        require(
            all(abs(a - b) <= 0.75 for a, b in zip(size, PAPERS[paper])),
            f"{path.name} の用紙寸法が違います",
        )
        words = "".join(page.get_text().split())
        missing = [label for label in LABELS if label not in words]
        missing += [label for label in ("海辺", "林") if words.count(label) < 2]
        require(not missing, f"{path.name} の日本語に欠落があります。{missing}")
        # The representative graph contains horizontal Japanese labels and
        # uniform scaling. Invisible text and empty text runs cannot count.
        runs = [
            r for r in page.get_texttrace() if r["chars"] and r.get("opacity", 1) > 0
        ]
        type3 = {f[3] or "Unnamed-T3" for f in page.get_fonts() if f[2] == "Type3"}
        # MuPDF draws Type3 CharProcs as filled paths, then emits an
        # "ignore-text" trace for extraction. Verify actual ink in each
        # non-space glyph's box before accepting its nominal em.
        trace3 = [r for r in runs if r["type"] == 3 and r["font"] in type3]
        visible = [r for r in runs if r["type"] in (0, 1)]
        sizes = [float(r["size"]) for r in [*visible, *trace3]]
        strokes = [
            float(d["width"])
            for d in page.get_drawings()
            if d["type"] in ("s", "fs") and d["width"] is not None
        ]
        require(
            len(sizes) >= 7
            and len(strokes) >= 14
            and all(math.isfinite(v) for v in [*sizes, *strokes]),
            f"{path.name} の文字・罫のベクター描画が不足しています",
        )
        require(not page.get_image_info(), f"{path.name} にラスタ画像があります")
        margin = 15 * 72 / 25.4 - 0.75
        body = fitz.Rect(
            margin, margin, page.rect.width - margin, page.rect.height - margin
        )
        glyphs = [
            char
            for block in page.get_text("rawdict")["blocks"]
            for line in block.get("lines", ())
            for span in line["spans"]
            for char in span["chars"]
            if char["c"].strip()
        ]
        require(len(glyphs) >= 50, f"{path.name} は文字枠が不足しています")
        outside = [g["c"] for g in glyphs if not body.contains(fitz.Rect(g["bbox"]))]
        require(
            not outside, f"{path.name} は本文領域外に文字があります。{outside[:10]}"
        )
        factor = 3
        raster = page.get_pixmap(
            matrix=fitz.Matrix(factor, factor), colorspace=fitz.csGRAY, alpha=False
        )
        samples = raster.samples_mv
        inked = 0
        for glyph in glyphs:
            rect = fitz.Rect(glyph["bbox"]) * factor
            x0, y0 = max(0, math.floor(rect.x0)), max(0, math.floor(rect.y0))
            x1, y1 = (
                min(raster.width, math.ceil(rect.x1)),
                min(raster.height, math.ceil(rect.y1)),
            )
            has_ink = x1 > x0 and any(
                min(samples[y * raster.stride + x0 : y * raster.stride + x1]) <= 128
                for y in range(y0, y1)
            )
            require(
                has_ink,
                f"{path.name} の「{glyph['c']}」の文字枠に印刷されたインクがありません",
            )
            inked += 1
        return {
            "pdfSHA256": digest(path),
            "pageSizePt": size,
            "minimumTextPt": min(sizes),
            "minimumStrokePt": min(strokes),
            "measuredTextRuns": len(sizes),
            "type3OutlineRuns": len(trace3),
            "inkedGlyphs": inked,
            "paintedStrokes": len(strokes),
            "glyphsMeasured": len(glyphs),
            "glyphsOutsideMargins": len(outside),
            "strictMinimumsPassed": min(sizes) >= 7.5 and min(strokes) >= 0.5,
        }


def audit(directory):
    native = verify(directory, ROOT)
    output = []
    for case in native["cases"]:
        name = case["id"]
        paper, _ = CASES[name]
        observed = measure(directory / (name + ".pdf"), paper)
        require(
            observed["strictMinimumsPassed"],
            f"{name} の独立測定値が文字・罫の下限を下回ります",
        )
        require(observed["pdfSHA256"] == case["pdfSHA256"], f"{name} のPDFが違います")
        for name_key in ("minimumTextPt", "minimumStrokePt"):
            # Allow a small difference between two readers' reported floating
            # values. Both must independently clear the strict minimum above.
            require(
                abs(observed[name_key] - case[name_key]) <= 0.02,
                f"{name} の{name_key}がQuartzとMuPDFで0.02 ptを超えて異なります",
            )
        output.append({"id": name, **observed})
    return {
        "reader": f"PyMuPDF {fitz.VersionBind}",
        "scope": "Independent reading of supplied native PDFs",
        "cases": output,
        "physicalPaper": "pending",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="保存済み実機PDFを独立したPDF読取実装で再検査します。"
    )
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.directory)
    except (OSError, ValueError, ProofError, RuntimeError) as exc:
        print(f"独立検査に失敗しました。{exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result, indent=2, ensure_ascii=False))
