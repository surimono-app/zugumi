"""Verify the four embedded rasters and use the offline proof with no Japanese OS fonts."""

import argparse
import base64
import json
import re
import subprocess
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont
from inspect_portable_preview import local_font_fixture
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, write_json

EVIDENCE = ROOT / "evidence/rc4"


def verify_images(source, temp, pdf):
    data = json.loads(
        re.search(
            r'<script id="proof-data" type="application/json">(.*?)</script>',
            source,
            re.DOTALL,
        )[1]
    )
    assert data["pdfSHA256"] == sha256(pdf.read_bytes()).hexdigest()
    pages = []
    for index, (size, edition) in enumerate(
        [("A5", "after"), ("A5", "before"), ("A4", "after"), ("A4", "before")], start=1
    ):
        image = data["papers"][size][edition]
        assert image["page"] == index
        prefix = temp / f"independent-{index}"
        subprocess.run(
            [
                "pdftoppm",
                "-r",
                str(data["dpi"]),
                "-f",
                str(index),
                "-l",
                str(index),
                "-singlefile",
                "-png",
                str(pdf),
                str(prefix),
            ],
            check=True,
        )
        embedded = base64.b64decode(
            image["src"].removeprefix("data:image/png;base64,"), validate=True
        )
        with (
            Image.open(BytesIO(embedded)) as html_image,
            Image.open(prefix.with_suffix(".png")) as pdf_image,
        ):
            assert html_image.mode == pdf_image.mode == "RGB"
            assert (
                list(html_image.size)
                == data["papers"][size]["pixels"]
                == list(pdf_image.size)
            )
            assert ImageChops.difference(html_image, pdf_image).getbbox() is None
        pages.append(
            {
                "page": index,
                "size": size,
                "edition": edition,
                "pixels": list(pdf_image.size),
                "pngSHA256": sha256(embedded).hexdigest(),
            }
        )
    font = base64.b64decode(
        re.search(r"data:font/woff;base64,([A-Za-z0-9+/=]+)", source)[1], validate=True
    )
    cmap = TTFont(BytesIO(font)).getBestCmap()
    return data, pages, cmap


def verify_ui(path, engine, screenshot, cmap):
    with (
        TemporaryDirectory() as folder,
        local_font_fixture(Path(folder)),
        browser_session(engine=engine, viewport={"width": 1180, "height": 980}) as (
            ctx,
            metadata,
            network,
        ),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(path.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        for size in ("A5", "A4"):
            page.get_by_role("radio", name=size, exact=True).check()
            page.evaluate(
                "Promise.all([...document.querySelectorAll('#sheet img')].map(i => i.decode()))"
            )
            assert page.locator("#body-size").inner_text() == (
                "118 × 180 mm" if size == "A5" else "180 × 267 mm"
            )
            assert page.evaluate("""() => {
                const imgs = [...document.querySelectorAll('#sheet img')];
                const box = item => JSON.stringify(item.getBoundingClientRect().toJSON());
                return imgs.length === 2 && box(imgs[0]) === box(imgs[1]) && imgs[0].naturalWidth === imgs[1].naturalWidth
                    && imgs[0].naturalHeight === imgs[1].naturalHeight && imgs[0].naturalWidth > 1000
                    && Math.abs(imgs[0].clientWidth / imgs[0].clientHeight - imgs[0].naturalWidth / imgs[0].naturalHeight) < .002;
            }""")
            for title, mode in [
                ("修正前", "before"),
                ("修正後", "after"),
                ("重ねる", "wipe"),
            ]:
                page.get_by_role("radio", name=title, exact=True).check()
                assert page.locator("#sheet").get_attribute("data-mode") == mode
                assert page.get_by_role("slider").is_enabled() == (mode == "wipe")
                shown = page.locator("#before").evaluate(
                    "i => getComputedStyle(i).clipPath"
                )
                assert {
                    "before": "inset(0px)",
                    "after": "inset(0px 100% 0px 0px)",
                    "wipe": "inset(0px 50% 0px 0px)",
                }[mode] == shown, (mode, shown)
            slider = page.get_by_role("slider")
            slider.focus()
            for key, value in (
                ("Home", "0"),
                ("ArrowRight", "1"),
                ("End", "100"),
                ("ArrowLeft", "99"),
            ):
                slider.press(key)
                assert slider.input_value() == value
                assert page.locator("#position").text_content() == f"{value}%"
            # Drag on the actual sheet and verify the percentage follows the local paper box.
            box = page.locator("#sheet").bounding_box()
            page.mouse.move(box["x"] + box["width"] * 0.40, box["y"] + 30)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] * 0.50, box["y"] + 30)
            page.mouse.up()
            assert slider.input_value() == "50"
        page.get_by_role("radio", name="A5", exact=True).check()
        page.locator("#after").evaluate("img => img.decode()")
        if screenshot:
            page.screenshot(path=screenshot)
        page.set_viewport_size({"width": 360, "height": 740})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.get_by_role("slider").is_visible()
        page.get_by_role("radio", name="A4", exact=True).check()
        slider.focus()
        slider.press("ArrowRight")
        assert slider.input_value() == "51"
        assert page.evaluate(
            "document.fonts.check('16px ProofUI') && [...document.fonts].some(f => f.family === 'ProofUI' && f.status === 'loaded')"
        )
        chars = page.evaluate("""() => document.querySelector('main').innerText +
            [...document.querySelectorAll('label, legend, [aria-label]')].map(e => e.getAttribute('aria-label') || e.textContent).join('')""")
        missing = {c for c in chars if not c.isspace() and ord(c) not in cmap}
        assert not missing, missing
        assert not network and not errors, (network, errors)
        return {
            "version": metadata[engine],
            "japaneseSystemFonts": 0,
            "testedWidths": [1180, 360],
            "keyboardEndpoints": [0, 100],
            "draggedTo": 50,
            "externalRequests": network,
            "pageErrors": errors,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images-only", action="store_true")
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    html = evidence / "field-notes-overlay.html"
    pdf = evidence / "specimens/field-notes-proof.pdf"
    source = html.read_text()
    with TemporaryDirectory() as folder:
        data, pages, cmap = verify_images(source, Path(folder), pdf)
    if args.images_only:
        print(
            "All four full-page rasters match independently rasterized PDF pages pixel for pixel."
        )
        return
    engines = {
        engine: verify_ui(
            html,
            engine,
            evidence / "field-notes-overlay.png" if engine == "chromium" else None,
            cmap,
        )
        for engine in ("chromium", "webkit")
    }
    write_json(
        evidence / "proof-overlay.json",
        {
            "pdfSHA256": data["pdfSHA256"],
            "htmlSHA256": sha256(html.read_bytes()).hexdigest(),
            "scriptSHA256": sha256(
                (ROOT / "scripts/make_proof_overlay.py").read_bytes()
            ).hexdigest(),
            "inspectionSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "fullPages": pages,
            "dpi": data["dpi"],
            "engines": engines,
            "screenshotSHA256": sha256(
                (evidence / "field-notes-overlay.png").read_bytes()
            ).hexdigest(),
        },
    )
    print(
        "Four pixel-identical pages, both browsers, keyboard, drag, 360px and zero outside requests."
    )


if __name__ == "__main__":
    main()
