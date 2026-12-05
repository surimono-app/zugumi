"""Print each manuscript at its measured body dimensions and verify the resulting PDFs."""

import json
from hashlib import sha256
import subprocess

import fitz
from browser_env import browser_session, write_json
from make_systems_atlas import digest
from make_systems_fonts import FIXTURES, OUT, glyph_woff
from print_layout_specimens import PAPER, physical_page


def compact(text):
    return "".join(text.split())


def book(ctx, size, docs, measurements):
    output = OUT / ("development-" + size.lower() + ".pdf")
    page = ctx.new_page()
    entries, bookmarks = [], []
    with fitz.open() as book:
        for index, row in enumerate(docs):
            options = measurements[row["id"]]["papers"][size]
            engine = "print" if "print" in options else "standard"
            sample = options[engine]
            svg_bytes = (OUT / sample["figure"]).read_bytes()
            svg_digest = sha256(svg_bytes).hexdigest()
            assert svg_digest == sample["svgSHA256"], (row["id"], size, "SVG changed after measurement")
            svg = svg_bytes.decode()
            title = f"{index + 1:02}　{row['title']}"
            mode = "図組" if engine == "print" else "Mermaid"
            footer = f"{mode}　配置 {sample['scale'] * 100:.1f}%　最小文字 {sample['minTextPt']:.1f} pt"
            folio_chars = "".join(
                sorted(
                    {c for c in title + size + footer + "原寸 100%" if c.isprintable()}
                )
            )
            folio = glyph_woff(folio_chars)
            style = f'<style>@font-face{{font-family:ZugumiFolio;src:url(data:font/woff;base64,{folio}) format("woff")}}header,footer{{font-family:ZugumiFolio !important}}</style>'
            start = svg.index(">") + 1
            svg = svg[:start] + style + svg[start:]
            raw, margins = physical_page(page, svg, size, title, footer)
            with fitz.open(stream=raw, filetype="pdf") as one:
                assert len(one) == 1, row["id"]
                sheet = one[0]
                actual = [v * 25.4 / 72 for v in sheet.rect[2:]]
                assert all(abs(a - b) < 0.5 for a, b in zip(actual, PAPER[size]))
                found = compact(sheet.get_text())
                for phrase in [row["title"], *row["anchors"]]:
                    assert compact(phrase) in found, (row["id"], phrase, found)
                # Only the drawing occupies the 15 mm body. Exclude running titles and folios.
                art_rect = fitz.Rect(
                    0,
                    13 * 72 / 25.4,
                    sheet.rect.width,
                    sheet.rect.height - 13 * 72 / 25.4,
                )
                spans = [
                    span
                    for block in sheet.get_text("dict", clip=art_rect)["blocks"]
                    if "lines" in block
                    for line in block["lines"]
                    for span in line["spans"]
                    if span["text"].strip()
                ]
                actual_min = min(span["size"] for span in spans)
                assert abs(actual_min - sample["minTextPt"]) < 0.12, (
                    row["id"],
                    actual_min,
                    sample["minTextPt"],
                )
                assert len(sheet.get_drawings()) > 3
                entries.append(
                    {
                        "page": index + 1,
                        "id": row["id"],
                        "renderer": engine,
                        "source": sample["figure"],
                        "svgSHA256": svg_digest,
                        "marginsMm": [round(v, 3) for v in margins],
                        "minTextPt": sample["minTextPt"],
                        "pdfTextPt": round(actual_min, 3),
                        "sizeMm": [round(v, 3) for v in actual],
                        "anchorsInPdf": row["anchors"],
                    }
                )
                book.insert_pdf(one)
                bookmarks.append([1, title, index + 1])
        book.set_toc(bookmarks)
        book.set_metadata(
            {
                "title": f"システム開発の図例　{size} 原寸見本",
                "subject": "アーキテクチャ・UML・ER・プルリクエスト・運用の実例",
            }
        )
        book.save(output, garbage=4, deflate=True, no_new_id=True)
    page.close()
    with fitz.open(output) as saved:
        assert len(saved) == len(saved.get_toc()) == len(docs)
    fonts = subprocess.check_output(["pdffonts", str(output)], text=True).splitlines()[
        2:
    ]
    names = set()
    for line in fonts:
        fields = line.split()
        assert fields[-5] == fields[-3] == "yes", line
        names.add(fields[0].split("+")[-1])
    assert names <= {"NotoSansCJKjp-Regular", "NotoSansCJKjp-Bold"}, names
    return {"sha256": digest(output), "pages": entries, "embeddedFonts": sorted(names)}


def main():
    docs = json.loads((FIXTURES / "manifest.json").read_text())["cases"]
    data = json.loads((OUT / "measurements-chromium.json").read_text())
    rows = {r["id"]: r for r in data["cases"]}
    with browser_session(engine="chromium") as (ctx, env, requests):
        records = {size: book(ctx, size, docs, rows) for size in PAPER}
        assert not requests, requests
    write_json(
        OUT / "printed.json",
        {
            "browser": env["chromium"],
            "zugumiVersion": data["zugumiVersion"],
            "zugumiSHA256": data["zugumiSHA256"],
            "measurementsSHA256": digest(OUT / "measurements-chromium.json"),
            "paper": records,
            "externalRequests": requests,
        },
    )


if __name__ == "__main__":
    main()
