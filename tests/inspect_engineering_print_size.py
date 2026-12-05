"""Verify that the live editor's downloaded SVG and printed pages use the dimensions shown in the UI."""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

import fitz
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, write_json

NUM = r"([0-9]+(?:\.[0-9]+)?)"


def check(out):
    url = (ROOT / "engineering/index.html").as_uri()
    rows = []
    for sample in ("payment-idempotency", "aggregate-order", "pr-before"):
        for size, width, height in (("A5", 148, 210), ("A4", 210, 297)):
            with (
                tempfile.TemporaryDirectory() as tmp,
                browser_session(strict=True) as (ctx, env, network),
            ):
                page = ctx.new_page()
                page.goto(
                    f"{url}?sample={sample}&paper={size}&engine={'print' if sample == 'pr-before' else 'standard'}",
                    wait_until="commit",
                    timeout=60000,
                )
                expect(page.locator("#drawing")).to_be_visible(timeout=60000)
                metrics = page.locator("#measures").inner_text()
                scale = float(re.search(r"本文で " + NUM + "%", metrics)[1]) / 100
                original = re.search(r"原図 " + NUM + r" × " + NUM + r" mm", metrics)
                with page.expect_download() as got:
                    page.locator("#svg").click()
                target = Path(tmp) / "placed.svg"
                got.value.save_as(target)
                svg = ET.parse(target).getroot()
                w, h = [
                    float(svg.attrib[k].removesuffix("mm")) for k in ("width", "height")
                ]
                assert all(
                    svg.attrib[key].endswith("mm") for key in ("width", "height")
                )
                assert (
                    abs(w - float(original[1]) * scale) < 0.25
                    and abs(h - float(original[2]) * scale) < 0.25
                ), (sample, metrics, w, h)
                assert w <= width - 30 + 0.00002 and h <= height - 30 + 0.00002
                page.emulate_media(media="print")
                dims = page.locator("#drawing").bounding_box()
                assert (
                    abs(dims["width"] * 25.4 / 96 - w) < 0.05
                    and abs(dims["height"] * 25.4 / 96 - h) < 0.05
                ), (sample, size, dims, w, h)
                buf = page.pdf(prefer_css_page_size=True, print_background=True)
                with fitz.open(stream=buf, filetype="pdf") as pdf:
                    assert len(pdf) == 1, (sample, size, len(pdf))
                    p = pdf[0]
                    for actual, nominal in [
                        (p.rect.width, width),
                        (p.rect.height, height),
                    ]:
                        assert abs(25.4 * actual / 72 - nominal) < 0.75
                    pix = p.get_pixmap(
                        matrix=fitz.Matrix(0.55, 0.55),
                        colorspace=fitz.csGRAY,
                        alpha=False,
                    )
                    assert sum(v < 170 for v in pix.samples) > 70, (
                        "Blank diagram on a nonempty PDF page"
                    )
                    text = "".join(p.get_text().split())
                    if not text:
                        raise ValueError(
                            "The engineering PDF contains no searchable diagram labels."
                        )
                    rows.append(
                        {
                            "sample": sample,
                            "paper": size,
                            "svgMm": [w, h],
                            "pages": len(pdf),
                            "searchableCharacters": len(text),
                            "pdfPt": [p.rect.width, p.rect.height],
                        }
                    )
                assert not network, network
                print(sample, size, "ok", flush=True)
    write_json(
        out,
        {"browser": env["chromium"], "bundleSHA256": bundle_hashes(), "pages": rows},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    check(p.parse_args().output)
