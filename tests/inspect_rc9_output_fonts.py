"""Audit the font programs, licensing notices and actual text in the RC9 print samples."""

import argparse
import json
import re
import subprocess
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import fitz
from fontTools.ttLib import TTFont

from inspect_output_fonts import FAMILIES, FontInventory, svg_group
from inspect_pdf_fonts import ROOT, inspect_pdf
from inspect_surimono_font import pdf_curves, source_curves

OUT = ROOT / "evidence/rc9"
LIB_NOTICE = ROOT / "licenses/pdf-liberation-OFL.txt"
JP_NOTICE = ROOT / "licenses/preview-fonts-OFL.txt"
LIB_NAMES = {"LiberationSans", "LiberationSerif"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def available_notice():
    record = LIB_NOTICE.read_text()
    sources = {}
    for name in sorted(LIB_NAMES):
        path = Path(subprocess.check_output(["fc-match", "-f", "%{file}", name.replace("Liberation", "Liberation ")], text=True))
        copyright_file = Path("/usr/share/doc/fonts-liberation/copyright")
        font_notice = copyright_file.read_text().split("\nFiles: debian/*", 1)[0].strip()
        assert "Files: *" in font_notice and font_notice in record
        with TTFont(path) as font:
            meta = font["name"]
            assert meta.getDebugName(6) == name and meta.getDebugName(5) == "Version 2.1.5"
            assert "SIL Open Font License, Version 1.1" in meta.getDebugName(13)
            assert all(line.strip() in record for line in meta.getDebugName(0).splitlines())
            assert font["OS/2"].fsType == 0
            sources[name] = {
                "file": path.name, "sha256": digest(path), "version": meta.getDebugName(5),
                "copyright": meta.getDebugName(0).splitlines(), "license": meta.getDebugName(13),
                "OS2fsType": 0, "packageCopyrightSHA256": digest(copyright_file),
                "completeFontCopyrightAndOFLInShippedNotice": True,
            }
    return sources


def jp_outlines(document, inventory):
    # Chromium may renumber each figure's subset. Compare the outlines under
    # its declared family, independent of subset IDs or the PDF's font name.
    chars = {c[0] for p in document for span in p.get_texttrace()
             if span["font"] == "Unnamed-T3" for c in span["chars"]}
    by_name = {}
    for family, (font, _) in inventory.originals.items():
        cmap = font.getBestCmap()
        shapes = {tuple(source_curves(font, font.getGlyphID(cmap[c]))) for c in chars if c in cmap}
        by_name[font["name"].getDebugName(6)] = font, shapes
    fonts = set()
    counts = Counter()
    for page in document:
        for ref, _, kind, *_ in page.get_fonts():
            if ref in fonts or kind != "Type3":
                continue
            fonts.add(ref)
            desc = int(document.xref_get_key(ref, "FontDescriptor")[1].split()[0])
            name = document.xref_get_key(desc, "FontName")[1].split("+")[-1].lstrip("/")
            source, shapes = by_name[name]
            programs = re.findall(r"/g([0-9A-F]+) (\d+) 0 R", document.xref_get_key(ref, "CharProcs")[1])
            assert programs, ref
            for gid, stream in programs:
                if gid == "0":
                    continue
                actual = tuple(pdf_curves(document.xref_stream(int(stream))))
                assert actual in shapes or actual == tuple(source_curves(source, int(gid, 16))), (name, gid)
                counts[name] += 1
    return dict(counts)


def pdf(path, inventory, page_count):
    fonts = inspect_pdf(path, Path("/usr/share/fonts"))
    with fitz.open(path) as document:
        assert len(document) == page_count
        rows = []
        counts = Counter()
        for i, page in enumerate(document, 1):
            locations = defaultdict(list)
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        name = span["font"]
                        if name not in LIB_NAMES:
                            continue
                        x, y, _, _ = span["bbox"]
                        if y < page.rect.height * 0.12:
                            role = "header"
                        elif y > page.rect.height * 0.9:
                            role = "folio" if x > page.rect.width * 0.8 else "footer"
                        else:
                            role = "figureCaption"
                        locations[role].append({"font": name, "text": span["text"], "xPt": round(x, 2), "yPt": round(y, 2)})
                        counts[name] += len(span["text"])
            if page_count == 11:
                assert locations["figureCaption"] and locations["footer"] and locations["folio"]
                if i in (1,2):
                    assert [span["text"] for span in locations["header"] if span["font"]=="LiberationSerif"] == ["3"]
                else:
                    assert not locations.get("header")
            else:
                assert not locations
            rows.append({"page": i, "liberationTextRuns": dict(locations)})
        checked = jp_outlines(document, inventory)
    return {
        **fonts, "fileSHA256": digest(path), "pagesInspected": rows,
        "liberationCharactersDrawnIncludingSpaces": dict(counts),
        "japaneseGlyphProgramsMatchedToOriginalOutlines": checked,
    }


def run():
    sources = available_notice()
    inventory = FontInventory(JP_NOTICE.read_text())
    try:
        pdfs = {
            "reading": pdf(OUT/"patterns/a5-reading.pdf", inventory, 11),
            "host": pdf(OUT/"host-font/surimono-font-a5.pdf", inventory, 5),
        }
        files = sorted((OUT / "patterns/svg").glob("*.svg"))
        svg = svg_group((path.read_bytes() for path in files), inventory)
        assert svg["files"] == 200
        # Bind all 200 inputs, including their order and filenames.
        svg["manifestSHA256"] = sha256("".join(f"{digest(path)}  {path.name}\n" for path in files).encode()).hexdigest()
        svg["uniqueFontSubsets"] = len(inventory.summary)
        svg["glyphOutlinesInUniqueSubsets"] = sum(row[2] for row in inventory.summary.values())
        svg["sourceSHA256"] = {name: inventory.pinned[name] for name in FAMILIES}
    finally:
        inventory.close()
    return {
        "pdfs": pdfs, "atlasSVGs": svg, "sourceLiberationFonts": sources,
        "notices": {str(p.relative_to(ROOT)): digest(p) for p in (LIB_NOTICE, JP_NOTICE)},
        "sources": ["https://github.com/liberationfonts/liberation-fonts/blob/main/LICENSE", "https://openfontlicense.org/ofl-faq/"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT / "output-fonts.json")
    args = parser.parse_args()
    results = run()
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print("Matched two print samples and", results["atlasSVGs"]["files"], "standalone figures")
