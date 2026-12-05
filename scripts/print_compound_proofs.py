"""Print six A5 examples through Chromium and verify that their Japanese labels survive."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import fitz
from browser_env import ROOT, browser_session, write_json
from print_layout_specimens import physical_page


def print_proofs(folder):
    data = json.loads((folder / "chromium.json").read_text())
    rows = [
        r
        for r in data["cases"]
        if r["paper"] == "A5" and r["id"] != "parallel-review-LR-28"
    ]
    output = folder / "compound-proofs-A5.pdf"
    details = []
    with browser_session(engine="chromium") as (ctx, env, network), fitz.open() as book:
        page = ctx.new_page()
        for row in rows:
            svg = (folder / (row["id"] + "-A5-after.svg")).read_text()
            title = row["title"]
            subtitle = "図組　本文118 × 180 mm　各行の先頭に戻る"
            pdf, margins = physical_page(page, svg, "A5", title, subtitle)
            with fitz.open(stream=pdf, filetype="pdf") as one:
                assert len(one) == 1
                paper = one[0]
                assert (
                    abs(paper.rect.width * 25.4 / 72 - 148) < 0.35
                    and abs(paper.rect.height * 25.4 / 72 - 210) < 0.35
                )
                svg_text = Counter(
                    ch
                    for e in ET.fromstring(svg).iter(
                        "{http://www.w3.org/2000/svg}tspan"
                    )
                    for ch in (e.text or "")
                    if not ch.isspace()
                )
                printed = Counter(
                    ch
                    for c in paper.get_text("rawdict")["blocks"]
                    if c["type"] == 0
                    for line in c["lines"]
                    for span in line["spans"]
                    for char in span["chars"]
                    for ch in char["c"]
                    if not ch.isspace()
                )
                if svg_text - printed:
                    raise AssertionError((row["id"], svg_text - printed))
                book.insert_pdf(one)
                details.append(
                    {
                        "page": len(book),
                        "source": row["id"],
                        "marginMm": [round(x, 3) for x in margins],
                        "visibleLabelCharacters": sum(svg_text.values()),
                    }
                )
        book.set_metadata(
            {"title": "図組のA5原寸校正　入れ子と長距離接続", "author": "Zugumi"}
        )
        book.save(output, garbage=4, deflate=True)
        assert not network
    write_json(
        folder / "print.json",
        {
            "browser": env["chromium"],
            "paper": "A5",
            "plannedScale": 1,
            "bundleSHA256": data["bundles"]["candidate"],
            "pdfSHA256": sha256(output.read_bytes()).hexdigest(),
            "pages": details,
        },
    )
    print(output, len(details))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT / "evidence/rc11/compound")
    print_proofs(p.parse_args().folder)
