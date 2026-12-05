"""Test dynamic local discovery alongside a bundled WOFF, using a synthetic family."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from inspect_portable_preview import local_font_fixture
from inspect_workbench import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    download,
    edit,
    open_page,
    write_json,
)


def build_alias(path):
    """Original rectangle glyph, assigned a macOS candidate name in this test only."""
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "wide", "space"])
    chars = {ord("𠮷")} | set(range(32, 127)) | set(range(0x3000, 0x3100))
    chars |= set(range(0x4E00, 0xA000)) | set(range(0xFF00, 0xFFF0))
    fb.setupCharacterMap({c: "space" if c == 32 else "wide" for c in chars})
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((160, 0))
    pen.lineTo((160, 600))
    pen.lineTo((0, 600))
    pen.closePath()
    fb.setupGlyf(
        {
            ".notdef": TTGlyphPen(None).glyph(),
            "space": TTGlyphPen(None).glyph(),
            "wide": pen.glyph(),
        }
    )
    fb.setupHorizontalMetrics({g: (990, 0) for g in fb.font.getGlyphOrder()})
    fb.setupHorizontalHeader(ascent=850, descent=-150)
    fb.setupNameTable(
        {
            "familyName": "Hiragino Sans",
            "styleName": "Regular",
            "psName": "ZugumiSyntheticCandidate",
            "uniqueFontIdentifier": "ZugumiSyntheticCandidate",
            "fullName": "Hiragino Sans",
            "copyright": "Original rectangle for functional testing only.",
        }
    )
    fb.setupOS2(
        sTypoAscender=850, sTypoDescender=-150, usWinAscent=850, usWinDescent=150
    )
    fb.setupPost()
    fb.setupMaxp()
    fb.save(path)


def inspect(engine, project):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        alias = tmp / "synthetic-font.ttf"
        build_alias(alias)
        real = Path(
            subprocess.check_output(
                ["fc-match", "-f", "%{file}", "Noto Serif CJK JP"], text=True
            )
        ).resolve()
        with (
            local_font_fixture(tmp, [alias, real]),
            browser_session(engine=engine) as (ctx, metadata, network),
        ):
            page = ctx.new_page()
            open_page(
                page,
                project,
                "manuscript=decision&theme=sumikei&engine=print&mode=proof",
            )
            local = page.evaluate(
                "() => Zugumi.localFontNames(['Noto Sans CJK JP', 'Hiragino Sans', 'Noto Serif CJK JP'])"
            )
            assert set(local) == {"Hiragino Sans", "Noto Serif CJK JP"}, local
            added = page.evaluate(
                """() => Array.from(document.fonts).filter(f => f.status === 'loaded' && f.family.startsWith('Noto')).map(f=>f.family)"""
            )
            assert added == ["Noto Sans CJK JP"], added
            page.locator("#open-editor").click()
            edit(page, "flowchart TD\nA[𠮷] --> B[観察]")
            assert page.locator(".drawing svg").count() == 2, page.locator(
                ".failure"
            ).all_text_contents()
            assert all(
                "本文 Hiragino Sans" in r
                for r in page.locator(".font-info").all_text_contents()
            )
            assert any(
                "置換" in r for r in page.locator(".diagnostics li").all_text_contents()
            )
            fallback = download(page, ".save", tmp)
            root = ET.parse(fallback).getroot()
            ns = "{http://www.w3.org/2000/svg}"
            assert all(
                "@font-face" not in (rule.text or "")
                for rule in root.iter(ns + "style")
            )
            source = (
                "flowchart TD\nA[𠮷] --> B[観察]\nstyle A font-family:Hiragino Sans"
            )
            edit(page, source)
            assert page.locator(".drawing svg").count() == 2, page.locator(
                ".failure"
            ).all_text_contents()
            filename = download(page, ".save", tmp)
            root = ET.parse(filename).getroot()
            rules = "".join(rule.text or "" for rule in root.iter(ns + "style"))
            assert (
                '@font-face{font-family:"Noto Sans CJK JP"' in rules
                and "Hiragino" not in rules
            )
            assert {
                e.get("font-family", "").strip('"') for e in root.iter(ns + "text")
            } == {"Noto Sans CJK JP", "Hiragino Sans"}
            assert all(
                "SVGに埋込　Noto Sans CJK JP" in r
                and "開く端末に必要　Hiragino Sans" in r
                for r in page.locator(".font-info").all_text_contents()
            )
            assert not network, network
            return {
                "browser": engine,
                "version": metadata[engine],
                "local": local,
                "webFaces": added,
                "externalRequests": network,
                "coverageFallback": "Hiragino Sans",
                "authorFont": "Hiragino Sans",
                "embedded": "Noto Sans CJK JP",
                "unusedWebFaceExcluded": True,
                "environment": "Linux. Hiragino Sans names an original synthetic functional fixture, not an Apple font or a macOS run.",
                "bundleSHA256": bundle_hashes(project),
                "comparisonSHA256": comparison_hashes(project),
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.browser, args.project.resolve())
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
