"""Capture the height controls at narrow and desktop widths and check their labels offline."""

import argparse
import sys

import fitz
from xml.etree import ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_field_notes_revision import ink_metrics
from review_print_geometry import digest
from inspect_workbench import open_page, settled


def check(out):
    out.mkdir(parents=True, exist_ok=True)
    sizes = {}
    printed = []
    for kind, w, h in (("desktop", 1250, 1000), ("phone", 390, 844)):
        with browser_session(strict=True, viewport={"width": w, "height": h}) as (
            ctx,
            env,
            remote,
        ):
            page = ctx.new_page()
            open_page(
                page,
                ROOT,
                "manuscript=field-notes&engine=print&theme=shiokaze&mode=proof",
            )
            page.get_by_role("button", name="図の高さを調整").click()
            a4 = page.get_by_role("spinbutton", name="A4の上限（mm）")
            a5 = page.get_by_role("spinbutton", name="A5の上限（mm）")
            a4.fill("220")
            a5.fill("172")
            a5.press("Enter")
            settled(page)
            assert page.locator(".drawing svg").count() == 2
            assert page.locator("#open-height").get_attribute("aria-expanded") == "true"
            assert page.locator("#height-panel").is_visible()
            assert not page.locator("#pending").is_visible()
            sections = page.locator(".area-spec").all_inner_texts()
            assert "220 mm" in sections[0] and "172 mm" in sections[1]
            dims = page.evaluate("""() => ({width:innerWidth, scroll:document.documentElement.scrollWidth,
                    controls:[...document.querySelectorAll('#height-panel input,#height-panel button')].map(e=>{
                    const b=e.getBoundingClientRect();return [b.left,b.width,b.right]})})""")
            assert dims["scroll"] <= w and all(
                left >= 0 and right <= w and width >= 32
                for left, width, right in dims["controls"]
            ), (kind, dims)
            page.screenshot(path=out / f"height-{kind}.png")
            if kind == "desktop":
                proof = out / "specimens/field-notes-custom-height.pdf"
                proof.parent.mkdir(parents=True, exist_ok=True)
                charts = page.locator(".drawing svg").evaluate_all(
                    "ss=>ss.map(s=>s.outerHTML)"
                )
                page.pdf(path=proof, prefer_css_page_size=True, print_background=True)
                with fitz.open(proof) as doc:
                    assert len(doc) == 2, len(doc)
                    for sheet, source, size, height_mm, dimensions in zip(
                        doc,
                        charts,
                        ("A4", "A5"),
                        (220, 172),
                        ((210, 297), (148, 210)),
                        strict=True,
                    ):
                        svg = ET.fromstring(source)
                        mm_per_pt = 25.4 / 72
                        assert all(
                            abs(pt * mm_per_pt - mm) < 0.5
                            for pt, mm in zip(sheet.rect[2:], dimensions)
                        )
                        assert (
                            abs(
                                float(svg.get("height").removesuffix("pt")) * mm_per_pt
                                - height_mm
                            )
                            < 0.03
                        )
                        ink = ink_metrics(sheet, svg)
                        assert (
                            ink["railDeltaMm"] < 0.09
                            and ink["terminalWhiteGapMm"] > 3.5
                        )
                        content = "".join(sheet.get_text().split())
                        assert (
                            "比較できる過去記事がある場合" in content
                            and "配布部数を記録する" in content
                        )
                        assert "高さを反映" not in content and "未反映" not in content
                        printed.append({"paper": size, "heightMm": height_mm, **ink})
                proof_sha = digest(proof)

            sizes[kind] = {"viewport": [w, h], "areas": sections, **dims}
            assert not remote
    write_json(
        out / "height-controls.json",
        {
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "cases": sizes,
            "printedPages": printed,
            "pdfSHA256": proof_sha,
            "environment": env,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "evidence/rc5")
    check(cli.parse_args().output)
