"""Check that rejected proofs remain rejected while exact reference PNGs are visible."""

import argparse
import shutil
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import fitz
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from PIL import Image

# Simulate the host reporting no available fonts. The real engine constructs each
# font.unavailable diagnosis; the comparison UI handles the resulting proof failure.
DENY_FONTS = """() => {
  const original = Zugumi.renderDiagram;
  Object.defineProperty(Zugumi, 'renderDiagram', {configurable:true, value: input => {
    const isA4 = input.paper.widthPt === Zugumi.paperPreset('A4').widthPt;
    const deny = input.mode === 'proof' && (window.denyCount === 'both' || isA4);
    return original(deny ? {...input, availableFonts: []} : input);
  }});
  window.denyCount = 'both';
}"""


def select(page, source, engine, theme, mode):
    page.evaluate(
        """v => {
      for (const [k, val] of Object.entries(v)) document.getElementById(k).value = val;
      document.getElementById('mode').dispatchEvent(new Event('change',{bubbles:true}));
    }""",
        {"manuscript": source, "engine": engine, "theme": theme, "mode": mode},
    )
    page.locator('#papers[aria-busy="false"]').wait_for(state="attached")


def run(project, engine, strict, capture=None, report=None, mixed_pdf=None):
    observations = []
    with browser_session(strict=strict, engine=engine) as (ctx, meta, network):
        errors = []
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((project / "comparison/index.html").resolve().as_uri())
        page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
        assert page.locator("#mode").input_value() == "view"
        page.evaluate("""() => {
          const render = Zugumi.renderDiagram;
          window.actualProofDiagnostics = {};
          Object.defineProperty(Zugumi, 'renderDiagram', {configurable:true, value: async input => {
            const result = await render(input);
            if (input.mode === 'proof') {
              const size = input.paper.widthPt === Zugumi.paperPreset('A4').widthPt ? 'A4' : 'A5';
              window.actualProofDiagnostics[size] = result.diagnostics;
            }
            return result;
          }});
        }""")
        select(page, "field-notes", "beautiful", "shoseki", "proof")
        actual_reasons = {}
        for size, entries in page.evaluate("window.actualProofDiagnostics").items():
            paper_issue = next(
                d
                for d in entries
                if d["code"] in ("paper.overflow", "paper.below-minimum")
            )
            primary = page.locator(
                f'section[data-size="{size}"] .proof-reason'
            ).inner_text()
            assert primary == paper_issue["message"], (size, entries, primary)
            actual_reasons[size] = {
                "primary": primary,
                "primaryCode": paper_issue["code"],
                "allCodes": [d["code"] for d in entries],
            }
        assert set(actual_reasons) == {"A4", "A5"}
        page.evaluate(DENY_FONTS)
        for renderer in ("beautiful", "print", "mermaid"):
            for theme in ("shoseki", "sumikei", "chohyo", "shiokaze"):
                select(page, "field-notes", renderer, theme, "proof")
                assert "0 枚のSVGを生成" in page.locator("#status").text_content()
                for size in ("A4", "A5"):
                    section = page.locator(f'section[data-size="{size}"]')
                    preview = section.locator(".proof-help")
                    assert preview.count() == 1 and preview.is_visible(), (
                        renderer,
                        theme,
                        size,
                        "missing reference panel",
                    )
                    image = preview.locator("img")
                    image.wait_for(state="visible")
                    image.evaluate("im=>im.decode()")
                    key = f"{renderer}-{theme}-{size.lower()}.png"
                    assert image.get_attribute("src") == f"../evidence/specimens/{key}"
                    assert (
                        "参考見本" in preview.text_content()
                        and "校正結果は未生成" in preview.text_content()
                    )
                    assert (
                        section.locator(".save").get_attribute("href") is None
                        and not section.locator(".save").is_visible()
                    )
                    assert section.locator(".paper img, .paper svg").count() == 0
                    path = project / "evidence/specimens" / key
                    actual = image.evaluate("im=>[im.naturalWidth,im.naturalHeight]")
                    with Image.open(path) as reference:
                        assert actual == list(reference.size), (key, actual)
                    observations.append(
                        {
                            "filename": key,
                            "sha256": sha256(path.read_bytes()).hexdigest(),
                            "pixels": actual,
                        }
                    )
                if renderer == "beautiful" and theme == "shoseki" and capture:
                    page.screenshot(path=capture)
        select(page, "field-notes", "beautiful", "shoseki", "proof")
        for reference in page.locator(".proof-help img").all():
            reference.wait_for(state="visible")
            reference.evaluate("im=>im.decode()")
        reference_widths = {}
        for viewport_width in (390, 1440, 1920):
            page.set_viewport_size({"width": viewport_width, "height": 950})
            page.evaluate(
                "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
            )
            widths = page.locator(".proof-help img").evaluate_all(
                "xs=>xs.map(im=>im.getBoundingClientRect().width)"
            )
            assert (
                len(widths) == 2 and abs(widths[1] / widths[0] - 148 / 210) < 0.002
            ), (viewport_width, widths)
            assert widths[0] <= 210 * 96 / 25.4 + 1
            reference_widths[viewport_width] = widths
            if viewport_width == 390 and capture:
                page.screenshot(
                    path=capture.with_stem(capture.stem + "-390"), full_page=True
                )
        page.emulate_media(media="print")
        assert page.locator(".column:visible, .proof-help img:visible").count() == 0
        empty_pdf = None
        if engine == "chromium":
            with fitz.open(
                stream=page.pdf(prefer_css_page_size=True), filetype="pdf"
            ) as pdf:
                assert all(
                    not sheet.get_text().strip() and not sheet.get_images()
                    for sheet in pdf
                )
                empty_pdf = len(pdf)
        page.emulate_media(media="screen")
        sources = page.locator("#manuscript option").evaluate_all(
            "xs=>xs.map(o=>o.value).filter(s=>s!=='field-notes')"
        )
        for source in sources:
            select(page, source, "print", "sumikei", "proof")
            assert page.locator(".proof-help img").count() == 0
            assert page.locator(".proof-help .show-view:visible").count() == 2
        select(page, "decision", "print", "sumikei", "proof")
        page.locator(".show-view").first.click()
        page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
        assert (
            page.locator("#mode").input_value() == "view"
            and page.locator(".drawing svg").count() == 2
        )
        assert (
            page.locator(".proof-help:visible").count() == 0
            and page.locator(".save:visible").count() == 2
        )
        # On a real font refusal for A4, A5 still produces the requested proof.
        page.evaluate("window.denyCount='A4'")
        select(page, "field-notes", "print", "sumikei", "proof")
        assert "1 枚のSVGを生成" in page.locator("#status").text_content()
        assert page.locator('section[data-size="A4"] .proof-help:visible').count() == 1
        assert page.locator('section[data-size="A5"] .drawing svg').count() == 1
        page.emulate_media(media="print")
        assert page.locator(".proof-help:visible").count() == 0
        assert page.locator("section.column:visible").count() == 1
        pdf_pages = None
        if engine == "chromium":
            printed = page.pdf(prefer_css_page_size=True)
            pdf = fitz.open(stream=printed, filetype="pdf")
            assert len(pdf) == 1 and "配布部数を記録する" in pdf[0].get_text().replace(
                "\n", ""
            )
            assert not pdf[0].get_images(), "The reference image was printed"
            pdf_pages = len(pdf)
            pdf.close()
            if mixed_pdf:
                mixed_pdf.write_bytes(printed)
        page.emulate_media(media="screen")
        # A file-only runtime may omit all review PNGs. Missing images do not
        # turn the refused proof into a success, leave a broken icon, or block view.
        with TemporaryDirectory(prefix="zugumi-no-specimens-") as temp:
            isolated = Path(temp) / "切り出した 比較画面"
            isolated.mkdir()
            shutil.copytree(project / "comparison", isolated / "comparison")
            (isolated / "dist").mkdir()
            for name in ("zugumi.js", "beautiful-1.1.3.js"):
                shutil.copy2(project / "dist" / name, isolated / "dist" / name)
            page.goto((isolated / "comparison/index.html").as_uri())
            page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
            page.evaluate(DENY_FONTS)
            supplied = "beautiful-shoseki-a4.png"
            specimens = isolated / "evidence/specimens"
            specimens.mkdir(parents=True)
            shutil.copy2(
                project / "evidence/specimens" / supplied, specimens / supplied
            )
            select(page, "field-notes", "beautiful", "shoseki", "proof")
            only_image = page.locator('section[data-size="A4"] .proof-help img')
            only_image.wait_for(state="visible")
            only_image.evaluate("im=>im.decode()")
            page.wait_for_function(
                """()=>!document.querySelector('section[data-size="A5"] .proof-help img')"""
            )
            assert (
                page.locator(".show-view:visible").count() == 2
                and page.locator(".save:visible").count() == 0
            )
            select(page, "field-notes", "beautiful", "sumikei", "proof")
            page.wait_for_function(
                "()=>document.querySelectorAll('.proof-help img').length===0"
            )
            assert page.locator(".show-view:visible").count() == 2
            assert "0 枚のSVGを生成" in page.locator("#status").text_content()
            page.locator(".show-view").first.click()
            page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
            assert page.locator(".drawing svg").count() == 2
        assert not errors and not network, (errors, network)
    result = {
        "bundleSHA256": bundle_hashes(project),
        "comparisonSHA256": comparison_hashes(project),
        "browser": meta,
        "forcedCondition": "The real renderer receives an empty host font inventory in proof mode.",
        "referenceImages": observations,
        "primaryPaperRefusalReasons": actual_reasons,
        "referenceDisplayWidthsCssPx": reference_widths,
        "missingReferenceStillOffersView": True,
        "onlyA4ReferenceAvailableInJapaneseDirectory": True,
        "renderedOtherManuscriptAfterExplicitView": True,
        "referencesUnavailableForOtherManuscripts": sources,
        "rejectedOnlyPdfBlankPages": empty_pdf,
        "successfulSheetsInPrintMedia": 1,
        "mixedProofPdfPages": pdf_pages,
        "noReferenceInsideActualPaper": True,
        "pageErrors": errors,
        "externalRequests": network,
    }
    if report:
        write_json(report, result)
    print(
        f"{engine}: {len(observations)} exact reference images; view switch, missing files, mixed proof + print verified."
    )


if __name__ == "__main__":
    pa = argparse.ArgumentParser()
    pa.add_argument("--project", type=Path, default=ROOT)
    pa.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    pa.add_argument("--strict-environment", action="store_true")
    pa.add_argument("--capture", type=Path)
    pa.add_argument("--report", type=Path)
    pa.add_argument(
        "--mixed-proof-pdf",
        type=Path,
        help="Save the Chromium PDF for a rejected A4 and an accepted A5.",
    )
    a = pa.parse_args()
    run(
        a.project,
        a.browser,
        a.strict_environment,
        a.capture,
        a.report,
        a.mixed_proof_pdf,
    )
