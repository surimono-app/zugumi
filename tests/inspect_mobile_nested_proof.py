"""Reopen the A5 10pt nested proof on a phone-size browser without a Japanese system font."""

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import download, open_page

QUERY = "manuscript=nested-exit-RL-11&engine=print&theme=senmei&mode=proof&paperFold=auto&paperFoldStyle=auto"
METRICS = """async svg => {
  const labels = [...svg.querySelectorAll('text[data-zg-role]')];
  await Promise.all(labels.map(el => {
    const st = getComputedStyle(el);
    return document.fonts.load(st.fontSize + ' ' + st.fontFamily, el.textContent);
  }));
  await document.fonts.ready;
  return {
    viewBox: svg.getAttribute("viewBox"),
    nodes: [...svg.querySelectorAll("[data-node]")].map(n=>n.dataset.node),
    edges: svg.querySelectorAll('[data-zg-rule="edge"]').length,
    groups: [...svg.querySelectorAll("[data-group]")].map(g=>g.dataset.group),
    labels: labels.map(el => ({
      role:el.dataset.zgRole, text:el.textContent, width:el.getComputedTextLength(),
      family:getComputedStyle(el).fontFamily.replace(/^"|"$/g, ""),
      sizePt:parseFloat(getComputedStyle(el).fontSize)*0.75,
    })),
  };
}"""


def inspect(browser, output):
    with tempfile.TemporaryDirectory(prefix="zugumi-rc9-mobile-proof-") as folder:
        tmp = Path(folder)
        with (
            without_japanese_fonts(tmp),
            browser_session(engine=browser, viewport={"width": 393, "height": 852}, touch=True, dpr=2)
            as (ctx, env, requests),
        ):
            assert not subprocess.check_output(["fc-list", ":lang=ja"])
            page = ctx.new_page()
            open_page(page, ROOT, QUERY)
            assert page.locator(".drawing svg").count() == 2
            assert page.locator('[data-code^="font."]').count() == 0
            a5 = page.locator('[data-size="A5"]')
            dimensions = a5.locator(".dimensions").inner_text()
            assert "本文領域内・追加縮小なし" in dimensions and "2行に折り返し" in dimensions, dimensions
            before = a5.locator(".drawing svg").evaluate(METRICS)
            a5.locator(".sheet-heading").evaluate("el=>el.scrollIntoView({block:'start'})")
            page.screenshot(path=output.parent / f"nested-A5-{browser}.png")
            saved = download(page, '[data-size="A5"] .save', tmp)
            binary = saved.read_bytes()
            assert b"SIL OPEN FONT LICENSE" in binary
            fonts = re.findall(rb'font-family:"([^"]+)";src:url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', binary)
            font_info = {}
            for family, encoded in fonts:
                data = base64.b64decode(encoded, validate=True)
                with TTFont(BytesIO(data)) as face:
                    name = family.decode()
                    text = "".join(row["text"] for row in before["labels"] if row["family"] == name)
                    assert text and all(ord(ch) in face.getBestCmap() for ch in text)
                    font_info[name] = sha256(data).hexdigest()
            assert font_info and set(font_info) == {row["family"] for row in before["labels"]}, font_info
            page.close()
            fresh = ctx.new_page()
            fresh.goto(saved.as_uri())
            after = fresh.locator("svg").evaluate(METRICS)
            scale_delta = max(abs(a["width"]-b["width"]) for a,b in zip(before["labels"], after["labels"], strict=True))
            assert scale_delta < 0.05, scale_delta
            for row in [before, after]:
                assert set(row["nodes"]) == {f"N{i}" for i in range(6)}
                assert row["edges"] == 6 and set(row["groups"]) == {"D", "P", "F"}
                assert all(abs(label["sizePt"]-10) < 0.001 for label in row["labels"] if label["role"] == "node")
            expected = lambda row: [(s["role"], s["text"], s["family"]) for s in row["labels"]]
            assert expected(before) == expected(after) and before["viewBox"] == after["viewBox"]
            assert not requests
            path = output.parent / f"nested-A5-{browser}.svg"
            shutil.copyfile(saved, path)
    return {
        "browser": browser, "version": env[browser], "viewportCSSPx": [393,852], "dpr": 2,
        "japaneseSystemFonts": 0, "query": QUERY, "generated": 2, "fontDiagnostics": 0,
        "dimensions": dimensions, "verifiedNodePt": 10, "nodes": 6, "edges": 6, "groups": 3,
        "embeddedFaceSHA256": font_info, "reopenedWithoutLocalFonts": True,
        "maxReopenedLabelWidthDeltaPx": round(scale_delta, 4), "externalRequests": requests,
        "standaloneSVG": path.name, "svgSHA256": sha256(binary).hexdigest(),
        "bundleSHA256": bundle_hashes(ROOT), "comparisonSHA256": comparison_hashes(ROOT),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium","webkit"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    result = inspect(args.browser, args.output)
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
