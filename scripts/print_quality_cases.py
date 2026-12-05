"""Print the checked RC13 SVGs at their declared physical size, then inspect every PDF page."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

from browser_env import ROOT, browser_session, write_json
import make_development_reader as reader


def build(record, output):
    measured = json.loads(record.read_text())
    core = sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest()
    assert measured["coreSHA256"] == core
    manifest = json.loads((ROOT / "fixtures/quality-cases/manifest.json").read_text())["cases"]
    wanted = {case["id"] for case in manifest}
    docs = {case["id"]: case for case in measured["cases"] if case["id"] in wanted}
    assert set(docs) == wanted
    reader.PICKS = [case["id"] for case in manifest]
    with browser_session(engine="chromium", strict=True) as (ctx, env, network):
        books = {size: reader.check_pdf(ctx, output, size, docs) for size in ("A4", "A5")}
        assert not network
    previews = output / "printed"
    previews.mkdir(exist_ok=True)
    for size, book in books.items():
        old = output / f"development-{size}.pdf"
        new = output / f"quality-{size}.pdf"
        old.replace(new)
        book["path"] = new.relative_to(ROOT).as_posix()
        with fitz.open(new) as pdf:
            pdf.set_metadata({"title": f"図組 RC13 複雑な原稿の実寸見本 {size}", "author": "Zugumi"})
            pdf.saveIncr()
        book["sha256"] = sha256(new.read_bytes()).hexdigest()
        with fitz.open(new) as pdf:
            assert len(pdf) == len(book["pages"])
            selected = ["authorization-join", "nested-order-handoff", "class-version-history", "c4-search-containers",
                        "c4-zone-deployment", "git-two-release-fixes", "timeline-three-phase-incident", "journey-oncall-handoff",
                        "sequence-long-checkout", "gantt-long-migration", "c4-long-description", "timeline-multiple-events"]
            cards = []
            for item in book["pages"]:
                if item["id"] not in selected:
                    continue
                sheet = pdf[item["page"] - 1]
                pix = sheet.get_pixmap(matrix=fitz.Matrix(1.3, 1.3), alpha=False)
                file = previews / f"{item['id']}-{size}.png"
                pix.save(file)
                thumb = Image.open(file).convert("RGB")
                thumb.thumbnail((330, 465))
                card = Image.new("RGB", (354, 500), "#eef2ed")
                card.paste(thumb, ((354 - thumb.width) // 2, 5))
                draw = ImageDraw.Draw(card)
                draw.text((12, 476), f"{item['page']:02}  {item['id']}", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12), fill="#24312d")
                cards.append(card)
            contact = Image.new("RGB", (354 * 4, 500 * ((len(cards) + 3) // 4)), "#eef2ed")
            for i, card in enumerate(cards):
                contact.paste(card, ((i % 4) * 354, (i // 4) * 500))
            contact.save(previews / f"contact-{size}.png")
    result = {"environment": env, "coreSHA256": core, "books": books, "externalRequests": [],
              "omitted": [case["id"] for case in manifest if all(not docs[case["id"]]["papers"][size]["ok"] for size in ("A4", "A5"))],
              "physicalPrinterChecked": False}
    write_json(output / "printed.json", result)
    print({size: len(book["pages"]) for size, book in books.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=ROOT / "evidence/rc13/cases/current-chromium.json")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc13")
    args = parser.parse_args()
    build(args.record, args.output)
