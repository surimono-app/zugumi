"""Inventory embedded fonts in the shipped PDF examples and their non-Noto glyphs."""

import argparse
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

import fitz
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
FONT_ROW = re.compile(
    r"^(\S+)\s+(.+?)\s+(\S+)\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+(\d+)\s+\d+\s*$"
)
NOTICES = {
    "DejaVuMathTeXGyre-Regular": "licenses/pdf-dejavu-Bitstream-Vera.txt",
    "LiberationSerif": "licenses/pdf-liberation-OFL.txt",
    "LiberationSans": "licenses/pdf-liberation-OFL.txt",
    "NotoSansCJKjp-Regular": "licenses/noto-cjk-debian-copyright.txt",
    "NotoSansCJKjp-Bold": "licenses/noto-cjk-debian-copyright.txt",
    "NotoSerifCJKjp-Regular": "licenses/noto-cjk-debian-copyright.txt",
    "NotoSerifCJKjp-Bold": "licenses/noto-cjk-debian-copyright.txt",
}


PRINT_MARK_FONTS = {
    "DejaVuMathTeXGyre-Regular": "DejaVuMathTeXGyre.ttf",
    "LiberationSerif": "LiberationSerif-Regular.ttf",
    "LiberationSans": "LiberationSans-Regular.ttf",
}


def outline(font: TTFont, glyph: str) -> tuple:
    glyf = font["glyf"]
    xy, ends, flags = glyf[glyph].getCoordinates(glyf)
    return (list(xy), list(ends), [flag & 1 for flag in flags])


def verify_print_marks(
    document,
    name: str,
    glyphs: set[tuple[int, int]],
    object_id: int,
    directory: Path,
) -> dict:
    original = next(directory.rglob(PRINT_MARK_FONTS[name]))
    embedded = document.extract_font(object_id)[3]
    with TTFont(io.BytesIO(embedded)) as subset, TTFont(original) as source:
        if source["name"].getDebugName(6) != name:
            raise ValueError(f"Unexpected source PostScript name: {original}")
        for char, gid in glyphs:
            if outline(subset, subset.getGlyphName(gid)) != outline(
                source, source.getBestCmap()[char]
            ):
                raise ValueError(f"Outline differs for {name} U+{char:04X}")
        return {
            "object": object_id,
            "sourceFile": original.name,
            "sourceVersion": source["name"].getDebugName(5),
            "sourceSHA256": hashlib.sha256(original.read_bytes()).hexdigest(),
            "matchedGlyphs": len(glyphs),
        }


def inspect_pdf(path: Path, source_fonts: Path | None) -> dict:
    table = subprocess.check_output(["pdffonts", path], text=True)
    resources: dict[str, dict] = {}
    for line in table.splitlines()[2:]:
        match = FONT_ROW.fullmatch(line)
        if not match:
            raise ValueError(f"Unexpected pdffonts row in {path}: {line}")
        name, kind, encoding, embedded, subset, unicode_map, _ = match.groups()
        name = re.sub(r"^[A-Z]{6}\+", "", name)
        if name not in NOTICES or embedded != "yes" or subset != "yes":
            raise ValueError(f"Check license or embedding in {path}: {line}")
        entry = resources.setdefault(
            name, {"postScriptName": name, "resourceGroups": []}
        )
        groups = entry["resourceGroups"]
        properties = {
            "type": kind,
            "encoding": encoding,
            "embedded": True,
            "subset": True,
            "unicodeMap": unicode_map == "yes",
        }
        group = next((g for g in groups if g["properties"] == properties), None)
        if group is None:
            group = {"properties": properties, "count": 0}
            groups.append(group)
        group["count"] += 1

    # MuPDF truncates a long PostScript name in the text trace. Resolve it
    # against the font resources in this PDF before associating code points.
    extra_glyphs = {name: set() for name in resources if name in PRINT_MARK_FONTS}
    object_glyphs: dict[tuple[str, int], set[tuple[int, int]]] = {}
    with fitz.open(path) as document:
        for page in document:
            if not extra_glyphs:
                break
            page_fonts = page.get_fonts(full=True)
            for span in page.get_texttrace():
                matches = [n for n in extra_glyphs if n.startswith(span["font"])]
                if not matches:
                    continue
                if len(matches) != 1:
                    raise ValueError(f"Ambiguous font in {path}: {span['font']}")
                name = matches[0]
                extra_glyphs[name].update(char[0] for char in span["chars"])
                if source_fonts is not None:
                    ids = {
                        xref
                        for xref, _, _, base, *_ in page_fonts
                        if base.split("+")[-1] == name
                    }
                    if len(ids) != 1:
                        raise ValueError(
                            f"Ambiguous {name} resource on page {page.number + 1} of {path}"
                        )
                    used = object_glyphs.setdefault((name, ids.pop()), set())
                    used.update((char[0], char[1]) for char in span["chars"])
        for (name, object_id), glyphs in sorted(object_glyphs.items()):
            checked = verify_print_marks(
                document, name, glyphs, object_id, source_fonts
            )
            resources[name].setdefault("outlineComparisons", []).append(checked)
        page_count = len(document)
    for name, points in extra_glyphs.items():
        if not points:
            raise ValueError(f"No trace for embedded {name} in {path}")
        resources[name]["usedCodepoints"] = [f"U+{cp:04X}" for cp in sorted(points)]
        resources[name]["usedCharacters"] = "".join(map(chr, sorted(points)))
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "pages": page_count,
        "fonts": [resources[name] for name in sorted(resources)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evidence" / "rc3" / "pdf-fonts.json"
    )
    parser.add_argument(
        "--source-fonts",
        type=Path,
        help="Also compare the embedded print-mark contours to these installed font files",
    )
    args = parser.parse_args()
    pdfs = [
        inspect_pdf(p, args.source_fonts)
        for p in sorted((ROOT / "evidence").rglob("*.pdf"))
    ]
    names = sorted({face["postScriptName"] for pdf in pdfs for face in pdf["fonts"]})
    result = {"pdfCount": len(pdfs), "notices": {}, "pdfs": pdfs}
    for name in names:
        notice = NOTICES[name]
        data = (ROOT / notice).read_bytes()
        result["notices"][name] = {
            "path": notice,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(pdfs)} PDFs, {len(names)} embedded font faces: {args.output}")


if __name__ == "__main__":
    main()
