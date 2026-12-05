"""Check mixed-size printing from the UI and measurements in the rendered PDFs."""

from collections import Counter
from pathlib import Path
import argparse
import hashlib

import fitz

from browser_env import comparison_hashes
from browser_env import bundle_hashes, ROOT, browser_session, write_json

PAGES = {"A4": (210, 297), "A5": (148, 210)}
EDGE_LABELS = ("海辺", "林", "比較できる過去記事がある場合")
REQUIRED = (
    *EDGE_LABELS,
    "特集の構成を決める",
    "配布部数を記録する",
    "取材と資料集め",
    "編集と配布",
)
PT_PER_MM = 72 / 25.4


def inspect_page(page, size):
    expected = [value * PT_PER_MM for value in PAGES[size]]
    actual = [page.rect.width, page.rect.height]
    # CSS @page is quantized by Chromium's print backend. Record its real size.
    assert all(abs(a - b) < 0.8 for a, b in zip(actual, expected)), (actual, expected)
    txt = "".join(page.get_text().split())
    assert all(label in txt for label in REQUIRED), txt
    spans = [
        span
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
    ]
    edge_sizes = [
        span["size"] for span in spans if span["text"].strip() in ("海辺", "林")
    ]
    assert len(edge_sizes) == 2, edge_sizes
    strokes = [
        d["width"]
        for d in page.get_drawings()
        if d["type"] in ("s", "fs") and d["width"] and d["width"] > 0
    ]
    assert len(strokes) >= 14, strokes
    # Keep the strict physical verdict as data. The software's SVG contract
    # and the quantized PDF are separate acceptance points.
    text_min = min(edge_sizes)
    rule_min = min(strokes)
    return {
        "paper": size,
        "mediaBoxPt": actual,
        "textSearchVerified": list(REQUIRED),
        "edgeSamplesPt": edge_sizes,
        "normalRulePt": min(strokes),
        "strokeDistribution": {
            str(k): v for k, v in sorted(Counter(round(w, 6) for w in strokes).items())
        },
        "strictPdfMinimum": {
            "edgeAtLeast7_5": text_min >= 7.5,
            "ruleAtLeast0_5": rule_min >= 0.5,
        },
        "fonts": sorted({f"{f[2]} {f[3]}".strip() for f in page.get_fonts()}),
    }


def inspect(evidence, strict):
    mixed = evidence / "comparison-print.pdf"
    with browser_session(strict=strict) as (ctx, meta, network):
        page = ctx.new_page()
        page.goto((ROOT / "comparison/index.html").as_uri())
        page.wait_for_function(
            "document.querySelectorAll('.drawing svg').length===2 && document.querySelector('#papers').getAttribute('aria-busy')==='false'"
        )
        page.pdf(path=mixed, print_background=True, prefer_css_page_size=True)
        assert not network, network
    reports = {}
    with fitz.open(mixed) as doc:
        assert len(doc) == 2, (
            f"The comparison must print exactly two pages, found {len(doc)}"
        )
        reports[mixed.name] = [
            inspect_page(page, size) for page, size in zip(doc, PAGES)
        ]
    for theme in ("sumikei", "shoseki"):
        for size in PAGES:
            path = evidence / "specimens" / f"print-{theme}-{size.lower()}.pdf"
            with fitz.open(path) as doc:
                assert len(doc) == 1, path
                reports[str(path.relative_to(evidence))] = [inspect_page(doc[0], size)]
    report = {
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
        "environment": meta,
        "pdfInspector": f"PyMuPDF {fitz.VersionBind}",
        "files": reports,
        "pdfSHA256": {
            name: hashlib.sha256((evidence / name).read_bytes()).hexdigest()
            for name in reports
        },
        "networkRequests": network,
    }
    write_json(evidence / "pdf-inspection.json", report)
    print(
        f"Verified {len(reports)} PDF files, {sum(map(len, reports.values()))} pages and both physical page sizes."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    inspect(args.evidence, args.strict_environment)
