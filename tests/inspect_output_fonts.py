"""Audit the actual RC7 PDFs, standalone SVG downloads and reader fonts without a browser."""

import argparse
import base64
import json
import re
import subprocess
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unicodedata import normalize
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont
from inspect_pdf_fonts import ROOT, inspect_pdf

NS = "{http://www.w3.org/2000/svg}"
FAMILIES = ("Noto Sans CJK JP", "Noto Serif CJK JP")
FONT_DATA = re.compile(
    r'font-family:"([^"]+)";src:url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)'
)
EXPECTED = {s.replace(" ", "").replace("JP", "jp") + "-Regular" for s in FAMILIES}


def digest(data):
    return sha256(data).hexdigest()


def outline(glyph):
    pen = RecordingPen()
    glyph.draw(pen)
    return pen.value


class FontInventory:
    def __init__(self, license_text):
        self.license_text = license_text
        self.pinned = json.loads((ROOT / "scripts/browser-lock.json").read_text())[
            "fonts"
        ]
        self.originals = {}
        self.reference_outlines = {}
        self.checked = {}
        self.summary = {}
        for family in FAMILIES:
            path = Path(
                subprocess.check_output(
                    ["fc-match", "-f", "%{file}", family], text=True
                )
            )
            assert digest(path.read_bytes()) == self.pinned[family]
            face = TTFont(path, fontNumber=0)
            assert face["name"].getDebugName(1) == family
            self.originals[family] = (face, face.getGlyphSet())

    def check_woff(self, data):
        key = digest(data)
        if key in self.checked:
            return self.checked[key]
        with TTFont(BytesIO(data)) as font:
            assert font.flavor == "woff"
            names = font["name"]
            family = names.getDebugName(1)
            original, source_glyphs = self.originals[family]
            for field in (0, 1, 4, 5, 6, 13, 14):
                assert names.getDebugName(field) == original["name"].getDebugName(field)
            copyright_text = names.getDebugName(0)
            assert copyright_text in self.license_text.replace("–", "-")
            assert "SIL Open Font License, Version 1.1" in names.getDebugName(13)
            assert names.getDebugName(6) in EXPECTED
            assert font["OS/2"].fsType == original["OS/2"].fsType == 0
            cmap = font.getBestCmap()
            original_cmap = original.getBestCmap()
            assert all(original_cmap[char] == glyph for char, glyph in cmap.items())
            target = font.getGlyphSet()
            outlines = 0
            for name in font.getGlyphOrder():
                assert name in source_glyphs
                saved = outline(target[name])
                # A second SVG-specific subset may drop the unused .notdef outline.
                if name == ".notdef" and not saved:
                    continue
                outline_key = (family, name)
                if outline_key not in self.reference_outlines:
                    self.reference_outlines[outline_key] = outline(source_glyphs[name])
                assert saved == self.reference_outlines[outline_key], (family, name)
                assert font["hmtx"][name][0] == original["hmtx"][name][0]
                outlines += 1
            self.checked[key] = (family, set(cmap))
            self.summary[key] = (family, len(cmap), outlines)
        return self.checked[key]

    def check_svg(self, raw):
        root = ET.fromstring(raw)
        assert root.tag == NS + "svg"
        assert root.findtext(NS + "metadata", "").strip() == self.license_text.strip()
        styles = "".join(style.text or "" for style in root.iter(NS + "style"))
        embedded = {}
        for declared, encoded in FONT_DATA.findall(styles):
            family, chars = self.check_woff(base64.b64decode(encoded, validate=True))
            assert declared == family and family not in embedded
            embedded[family] = chars
        assert len(embedded) == styles.count("@font-face") and embedded
        used = set()
        for text in root.iter(NS + "text"):
            content = "".join(text.itertext()).strip()
            if not content:
                continue
            family = text.attrib["font-family"].strip('"')
            assert family in embedded
            assert set(map(ord, content)).issubset(embedded[family]), (family, content)
            used.add(family)
        assert set(embedded) == used
        return sorted(used)

    def close(self):
        for face, _ in self.originals.values():
            face.close()


def inspect_pdf_text(path, includes_furniture):
    info = inspect_pdf(path, None)
    assert {f["postScriptName"] for f in info["fonts"]} <= EXPECTED
    # Type 3 fonts have no BaseFont entry. Poppler resolves each text run
    # through its FontDescriptor, including running heads and paper labels.
    doc = ET.fromstring(
        subprocess.check_output(["pdftohtml", "-stdout", "-xml", "-i", path])
    )
    families = {
        f.get("id"): f.attrib["family"].split("+")[-1] + "-Regular"
        for f in doc.iter("fontspec")
    }
    text_faces = set()
    running_faces = set()
    running_pages = 0
    for page in doc.iter("page"):
        height = float(page.attrib["height"])
        head, foot = [], []
        for part in page.findall("text"):
            face = families[part.attrib["font"]]
            assert face in EXPECTED
            y = float(part.attrib["top"]) / height
            if includes_furniture and (y < 0.05 or y > 0.92):
                (head if y < 0.05 else foot).append("".join(part.itertext()))
                running_faces.add(face)
            else:
                text_faces.add(face)
        if includes_furniture:
            assert any("A4" in part or "A5" in part for part in head), head
            footer = "".join(normalize("NFKC", "".join(foot)).split())
            assert "図組RC7印刷向け" in footer and "原寸100%" in footer
            running_pages += 1
    return {
        **info,
        "drawingPostScriptNames": sorted(text_faces),
        "runningHeadAndFooterPostScriptNames": sorted(running_faces),
        "pagesWithRunningHeadsAndFooters": running_pages,
    }


def svg_group(blobs, inventory):
    combinations = Counter(tuple(inventory.check_svg(blob)) for blob in blobs)
    return {
        "files": sum(combinations.values()),
        "fontCombinations": [
            {"families": list(faces), "files": n}
            for faces, n in sorted(combinations.items())
        ],
        "allContainCopyrightAndFullOFL": True,
        "allTextHasEmbeddedGlyphs": True,
    }


def run(site):
    out = ROOT / "evidence/rc7"
    license_path = ROOT / "licenses/preview-fonts-OFL.txt"
    license_text = license_path.read_text()
    assert (site / "fonts-OFL.txt").read_bytes() == license_path.read_bytes()
    html = (site / "index.html").read_text()
    assert 'href="fonts-OFL.txt"' in html
    fonts = FontInventory(license_text)
    try:
        papers = [
            inspect_pdf_text(out / "examples/paper-examples.pdf", True),
            inspect_pdf_text(out / "surimono-folded-a5.pdf", False),
        ]
        drawings = svg_group(
            (p.read_bytes() for p in sorted((site / "svg").glob("*.svg"))), fonts
        )
        residual = svg_group(
            (p.read_bytes() for p in sorted((site / "residual").glob("*.svg"))), fonts
        )
        assert (drawings["files"], residual["files"]) == (52, 2)
        with ZipFile(out / "folded-manuscripts.zip") as z:
            refs = sorted(
                {
                    ref
                    for md in z.namelist()
                    if md.endswith(".md")
                    for ref in re.findall(
                        r"!\[[^\]]*\]\(([^)]+)\)", z.read(md).decode()
                    )
                }
            )
            assert len(refs) == 6 and refs == sorted(
                n for n in z.namelist() if n.endswith(".svg")
            )
            markdown = svg_group((z.read(n) for n in refs), fonts)
        kit_routing = svg_group(
            (p.read_bytes() for p in sorted((out / "routing").rglob("*.svg"))), fonts
        )
        assert kit_routing["files"] == 5
        style = (site / "style.css").read_text()
        readers = {}
        for font_name in ("sans.woff", "serif.woff"):
            assert f'url("{font_name}")' in style
            family, codes = fonts.check_woff((site / font_name).read_bytes())
            readers[font_name] = {
                "family": family,
                "coveredCodepointsAtInspection": len(codes),
            }
        assert {f["family"] for f in readers.values()} == set(FAMILIES)
        return {
            "pdfs": papers,
            "siteShowcaseSVGs": drawings,
            "siteResidualSVGs": residual,
            "kitRoutingSVGs": kit_routing,
            "markdownZip": {
                "sha256": digest((out / "folded-manuscripts.zip").read_bytes()),
                **markdown,
            },
            "readerWOFF": readers,
            "siteLinkedNotice": "fonts-OFL.txt",
            "notice": {
                "path": str(license_path.relative_to(ROOT)),
                "sha256": digest(license_path.read_bytes()),
            },
            "pinnedJapaneseSourceSHA256": fonts.pinned,
            "woffVerification": {
                "distinctBinaries": len(fonts.summary),
                "outlinesComparedToOriginal": sum(
                    row[2] for row in fonts.summary.values()
                ),
                "distinctOriginalOutlines": len(fonts.reference_outlines),
                "method": "OpenType names, copyright, OFL fields, Unicode cmap, CFF outlines and advance widths were compared with the corresponding SHA-256-pinned Japanese face. An empty .notdef in further-subset fonts is permitted.",
            },
            "license": "SIL Open Font License 1.1",
            "sources": [
                "https://openfontlicense.org/open-font-license-official-text/",
                "https://openfontlicense.org/ofl-faq/",
            ],
        }
    finally:
        fonts.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--site",
        type=Path,
        required=True,
        help="Published reader distribution directory",
    )
    cli.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc7/output-fonts.json"
    )
    args = cli.parse_args()
    report = run(args.site)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(report["woffVerification"], flush=True)
