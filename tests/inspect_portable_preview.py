"""Open the shipped UI and its downloaded SVG with zero Japanese system faces."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from paper_samples import label_printed_samples
import fitz


@contextmanager
def local_font_fixture(folder, selected=()):
    """Expose Latin faces and only the selected pinned CJK collections to a child browser."""
    config = folder / "fonts.conf"
    fontdir = Path("/usr/share/fonts/truetype/dejavu")
    if not fontdir.is_dir():
        raise RuntimeError(f"Expected test-only Latin font fixture at {fontdir}")
    fixed_fonts = folder / "japanese"
    fixed_fonts.mkdir()
    for path in selected:
        (fixed_fonts / path.name).symlink_to(path)
    config.write_text(
        '<?xml version="1.0"?><fontconfig>'
        + f"<dir>{escape(str(fontdir))}</dir><dir>{escape(str(fixed_fonts))}</dir>"
        + f"<cachedir>{escape(str(folder / 'cache'))}</cachedir></fontconfig>"
    )
    prev = os.environ.get("FONTCONFIG_FILE")
    os.environ["FONTCONFIG_FILE"] = str(config)
    try:
        actual = subprocess.check_output(
            ["fc-list", "-f", "%{file}\n", ":lang=ja"], text=True
        )
        resolved = {Path(file).resolve() for file in actual.splitlines()}
        if resolved != set(selected):
            raise ValueError(
                f"Unexpected Japanese collections in Fontconfig: {resolved}"
            )
        yield
    finally:
        if prev is None:
            os.environ.pop("FONTCONFIG_FILE", None)
        else:
            os.environ["FONTCONFIG_FILE"] = prev


def without_japanese_fonts(folder):
    return local_font_fixture(folder)


def inspect(engine, directory, compare_rc1=None):
    with tempfile.TemporaryDirectory(prefix="zugumi-no-local-ja-") as tmp:
        tmp = Path(tmp)
        with (
            without_japanese_fonts(tmp),
            browser_session(
                engine=engine, viewport={"width": 1440, "height": 1050}
            ) as (ctx, meta, network),
        ):
            page = ctx.new_page()

            def open_ui(folder, diagram="beautiful", mode="proof"):
                page.goto(
                    (folder / "comparison/index.html").as_uri()
                    + f"?manuscript=field-notes&engine={diagram}&theme=shoseki&mode={mode}",
                    wait_until="domcontentloaded",
                )
                page.wait_for_selector('#papers[aria-busy="false"]')

            baseline = None
            if compare_rc1:
                open_ui(compare_rc1)
                baseline = {
                    "svgCount": page.locator(".drawing svg").count(),
                    "diagnostic": page.locator(".failure").all_text_contents(),
                }
                assert baseline["svgCount"] == 0 and all(
                    "Noto Serif CJK JP" in s for s in baseline["diagnostic"]
                )
            open_ui(ROOT)
            locals_ = page.evaluate(
                'Zugumi.localFontNames(["Noto Sans CJK JP", "Noto Serif CJK JP"])'
            )
            # Registered web faces can coexist with local(): Fontconfig is the
            # independent source for the system inventory, captured above.
            faces = page.evaluate(
                'Array.from(document.fonts,f=>({family:f.family,status:f.status})).filter(f=>f.family.startsWith("Noto"))'
            )
            assert {f["family"] for f in faces if f["status"] == "loaded"} == {
                "Noto Sans CJK JP",
                "Noto Serif CJK JP",
            }, faces
            refusals = page.locator(".proof-reason").all_text_contents()
            assert len(refusals) == 2 and all(
                "配置には" in reason and "本文の" in reason for reason in refusals
            ), refusals
            assert page.locator(".drawing svg").count() == 0
            refs = page.locator(".reference-slot img")
            assert refs.count() == 2
            page.wait_for_function(
                'Array.from(document.querySelectorAll(".reference-slot img")).every(i=>i.naturalWidth>0)'
            )
            assert page.locator(".save:visible").count() == 0
            # Exercise the proposed recovery on the same UI, including its handlers.
            page.locator(".proof-help button:visible").first.click()
            page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
            assert page.locator("#mode").input_value() == "view"
            assert (
                page.locator(".drawing svg").count()
                == page.locator(".save:visible").count()
                == 2
            )
            assert all(
                "Noto Serif CJK JP" in s
                for s in page.locator(".font-info").all_text_contents()
            )
            missing_ui = page.evaluate(r"""() => {
                const set = new Set(ZugumiPreviewFontData.codepoints);
                return [...new Set(Array.from(document.body.innerText)
                  .filter(c => c.codePointAt(0) > 127 && !/\s/u.test(c) && !set.has(c.codePointAt(0))))];
            }""")
            assert missing_ui == [], missing_ui
            if engine == "chromium":
                page.screenshot(
                    path=directory / "beautiful-book-view.png", full_page=False
                )
                label_printed_samples(page)
                page.pdf(
                    path=directory / "beautiful-book-a4-a5.pdf",
                    print_background=True,
                    prefer_css_page_size=True,
                )
                with fitz.open(directory / "beautiful-book-a4-a5.pdf") as pdf:
                    assert len(pdf) == 2
                    for sheet, dims in zip(pdf, [(210, 297), (148, 210)]):
                        assert (
                            max(
                                abs(x * 25.4 / 72 - y)
                                for x, y in zip(sheet.rect[2:], dims)
                            )
                            < 0.7
                        )
                        assert "配布部数を記録する" in "".join(
                            sheet.get_text().split()
                        ), sheet.get_text()
            geometry = """svg => Array.from(svg.querySelectorAll('text'),t => {
                const b=t.getBBox();
                return {text:t.textContent, font:getComputedStyle(t).fontFamily,
                    box:[b.x,b.y,b.width,b.height]};
            })"""
            source_svg = page.locator('[data-size="A5"] .drawing svg')
            screen_text = source_svg.evaluate(geometry)
            # The UI scales a paper into the viewport. In WebKit, that scale
            # also changes getBBox rounding. Compare the original and saved
            # text metrics at the SVG's actual, intrinsic CSS size.
            source_svg.evaluate("""svg => {
                const original=svg.cloneNode(true);
                original.dataset.naturalComparison='true';
                original.style.position='absolute';
                original.style.left='-10000px';
                original.style.top='0';
                document.body.append(original);
            }""")
            live_text = page.locator("svg[data-natural-comparison]").evaluate(geometry)
            page.locator("svg[data-natural-comparison]").evaluate(
                "element => element.remove()"
            )
            assert [r["text"] for r in live_text] == [r["text"] for r in screen_text]
            assert len(live_text) >= 16
            with page.expect_download() as observed:
                page.locator('[data-size="A5"] .save').click()
            svgpath = tmp / "isolated-diagram.svg"
            observed.value.save_as(svgpath)
            svgdata = svgpath.read_bytes()
            svg = ET.fromstring(svgdata)
            ns = "{http://www.w3.org/2000/svg}"
            assert (
                svg.find(ns + "metadata") is not None
                and "SIL OPEN FONT LICENSE" in svg.find(ns + "metadata").text
            )
            style = svg.find(ns + "style")
            assert style is not None and style.text.count("data:font/woff;base64,") == 2
            # Reopen from a fresh page outside the project's font bootstrap.
            solo = ctx.new_page()
            solo.goto(svgpath.as_uri())
            solo.evaluate("document.fonts.ready")
            portable = solo.evaluate("""() => {
              const labels=[...document.querySelectorAll("text")].filter(e=>e.textContent.includes("配布部数"));
              return {endLabel:labels.length,fonts:[...document.fonts].map(f=>[f.family,f.status]),
                labelWidth:labels[0]?.getBBox().width || 0};
            }""")
            assert portable["endLabel"] == 1 and portable["labelWidth"] > 0, portable
            assert len([x for x in portable["fonts"] if x[1] == "loaded"]) == 2, (
                portable
            )
            saved_text = solo.locator("svg").first.evaluate(geometry)
            assert [(r["text"], r["font"]) for r in saved_text] == [
                (r["text"], r["font"]) for r in live_text
            ]
            max_delta = max(
                abs(a - b)
                for left, right in zip(live_text, saved_text)
                for a, b in zip(left["box"], right["box"])
            )
            # Some engines snap getBBox to a layout grid at the UI preview's
            # transform. Compare intrinsic units with a subpixel tolerance.
            assert max_delta <= 0.5, (max_delta, live_text[0], saved_text[0])
            portable["matchingTextElements"] = len(saved_text)
            portable["maximumTextBoxDifferenceSvgUnits"] = max_delta
            open_ui(ROOT, "print", "proof")
            assert page.locator(".drawing svg").count() == 2
            assert not network, network
            return {
                "engine": engine,
                "version": meta[engine],
                "systemJapaneseFonts": 0,
                "localDetectionAfterLoad": locals_,
                "rc1": baseline,
                "loadedPreviewFonts": faces,
                "beautifulBookProofDiagnostics": refusals,
                "proofReferenceSheets": 2,
                "viewSVGs": 2,
                "printBookProofSVGs": 2,
                "exportedSVGBytes": len(svgdata),
                "reopenedSVG": portable,
                "externalRequests": network,
            }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    p.add_argument("--compare-rc1", type=Path)
    p.add_argument("--output", type=Path, default=ROOT / "evidence/portable-preview")
    a = p.parse_args()
    a.output.mkdir(exist_ok=True, parents=True)
    result = inspect(
        a.browser, a.output, a.compare_rc1.resolve() if a.compare_rc1 else None
    )
    record = {
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
        **result,
    }
    write_json(a.output / (a.browser + ".json"), record)
    print(json.dumps(result, ensure_ascii=False))
