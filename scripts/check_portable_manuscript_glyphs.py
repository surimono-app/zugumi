"""Inspect both embedded Japanese cmaps and open every generated .mmd file in the workbench."""

import argparse
import base64
import hashlib
import io
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT, browser_session, comparison_hashes, write_json
from check_crossing_options import EXAMPLES, measure, open_recipe, watch_workbench
from fontTools.ttLib import TTFont
from generate_route_manuscripts import cases, write_sources
from review_print_geometry import NS

sys.path.insert(0, str(ROOT / "tests"))
from inspect_portable_preview import without_japanese_fonts

# The formal font evidence records the source and SHA-256 of each reference.
# The 12 candidates come from a byte-level difference of font inventories and
# are checked against the actual pre-expansion WOFF files when available.
ADDED = "塩役払承支水注温積臨試駅"
OLD = "塩声契影役払承掲支格水注温積納臨荷著訂試貸載造音駅"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(path, docs):
    raw = path.read_bytes()
    data = json.loads(raw.decode().split(" = ", 1)[1].rstrip().removesuffix(";"))
    characters = {ord(c) for doc in docs for c in doc.source if ord(c) >= 32}
    faces = []
    for item in data["faces"]:
        woff = base64.b64decode(item["woff"], validate=True)
        assert sha(woff) == item["sha256"]
        with TTFont(io.BytesIO(woff)) as face:
            cmap = face.getBestCmap()
            real = {p for p, name in cmap.items() if face.getGlyphID(name) > 0}
            assert real == set(data["codepoints"])
        missing = "".join(map(chr, sorted(characters - real)))
        affected = sum(bool(set(missing).intersection(doc.source)) for doc in docs)
        faces.append(
            {
                "family": item["family"],
                "woffSHA256": sha(woff),
                "cmapCodepoints": len(real),
                "missingInManuscripts": missing,
                "affectedManuscripts": affected,
            }
        )
    return {
        "fontDataSHA256": sha(raw),
        "usedCodepoints": len(characters),
        "faces": faces,
    }


def inspect_source_results(page, case):
    data = page.locator("section.column").evaluate_all("""sheets => sheets.map(s=>{
      const svg=s.querySelector('.drawing svg');
      const nodes = svg?Object.fromEntries(Array.from(svg.querySelectorAll('[data-node]'),n=>[n.dataset.node,n.querySelector('text').textContent])):{};
      const edges = svg?Array.from(svg.querySelectorAll('[data-edge]'),e=>[e.dataset.start,e.dataset.end]):[];
      const conditions = svg?Array.from(svg.querySelectorAll('[data-edge-label] text'),n=>n.textContent):[];
      const failure=s.querySelector(".failure")?.dataset;
      return {paper:s.dataset.size, ok:!!svg,nodes,edges,conditions, dimensions:s.querySelector('.dimensions').textContent,
              failedDimension:failure?.dimension, requiredPt:failure?Number(failure.requiredPt):undefined,
              diagnostics:[...new Set(Array.from(s.querySelectorAll('.diagnostics [data-code]'),n=>n.dataset.code))]};
    })""")
    out = {}
    for sheet in data:
        size = sheet["paper"]
        if sheet["ok"]:
            assert sheet["nodes"] == case.labels, case.key
            assert sheet["edges"] == [e[:2] for e in case.edges], case.key
            assert sorted(sheet["conditions"]) == sorted(
                e[4] for e in case.edges if e[4]
            ), case.key
            assert "追加縮小なし" in sheet["dimensions"]
        else:
            assert sheet["diagnostics"] == ["paper.overflow"], (
                case.key,
                size,
                sheet["diagnostics"],
            )
        out[size] = {"ok": sheet["ok"], "diagnostics": sheet["diagnostics"]}
        if not sheet["ok"]:
            assert sheet["failedDimension"] in {"paper.widthPt", "paper.heightPt"}
            out[size]["failedDimension"] = sheet["failedDimension"]
            out[size]["requiredMm"] = round(sheet["requiredPt"] * 25.4 / 72, 3)
    return out


def import_document(page, path, case):
    page.locator("#import-file").set_input_files(path)
    page.wait_for_function(
        "source=>document.querySelector('#draft').value===source", arg=case.source
    )
    before = page.evaluate("window.completedProofs")
    page.locator("#apply-draft").click()
    page.wait_for_function("before=>window.completedProofs>before", arg=before)
    assert page.locator("#source").text_content() == case.source
    return inspect_source_results(page, case)


def inspect_added_glyphs(page, faces):
    result = page.evaluate(
        """async ({chars,faces}) => {
      const canvas=document.createElement("canvas"); canvas.width=80; canvas.height=80;
      const g=canvas.getContext("2d",{willReadFrequently:true});
      const sheet=document.createElement("canvas"); sheet.width=900; sheet.height=280;
      const p=sheet.getContext("2d");
      p.fillStyle="#f5f5ef"; p.fillRect(0,0,900,280);
      const samples={};
      for (const [i, {name}] of faces.entries()) {
        const font='42px "'+name+'"';
        await document.fonts.load(font,chars);
        g.font=font; p.fillStyle="#223d36"; p.font='19px "'+name+'"';
        p.fillText(name,28,37+130*i);
        p.font=font; const glyphs=[];
        for (const [n,c] of Array.from(chars+String.fromCodePoint(0x10ffff)).entries()) {
          g.clearRect(0,0,80,80);g.fillStyle="#192821";g.fillText(c,12,58);
          const pixels=g.getImageData(0,0,80,80).data;
          let count=0,h=2166136261;
          for(let k=3;k<pixels.length;k+=4){if(pixels[k]>15)count++;h=Math.imul(h^pixels[k],16777619);}
          glyphs.push({char:c,inkPixels:count,alphaHash:(h>>>0).toString(16).padStart(8,'0')});
          if(n<chars.length)p.fillText(c,28+n*71,100+130*i);
        }
        const control=glyphs.pop(); samples[name]={glyphs,missingGlyphControl:control.alphaHash};
      }
      return {samples,png:sheet.toDataURL("image/png").split(",")[1]};
    }""",
        {"chars": ADDED, "faces": faces},
    )
    for sample in result["samples"].values():
        glyphs = sample["glyphs"]
        assert len({g["alphaHash"] for g in glyphs}) == len(ADDED)
        assert all(
            g["inkPixels"] > 0 and g["alphaHash"] != sample["missingGlyphControl"]
            for g in glyphs
        )
    return result["samples"], base64.b64decode(result["png"], validate=True)


def verify_saved_svg(page, size, folder, persist_to=None):
    with page.expect_download() as result:
        page.locator(f"section[data-size={size}] a.save").click()
    file = folder / "saved.svg"
    result.value.save_as(file)
    root = ET.fromstring(file.read_bytes())
    assert any(
        "SIL OPEN FONT LICENSE" in "".join(el.itertext())
        for el in root.iter(NS + "metadata")
    )
    css = "".join(el.text or "" for el in root.iter(NS + "style"))
    assert "@font-face" in css and "font/woff" in css
    assert {
        "".join(n.itertext()) for n in root.findall(f".//{NS}g[@data-node]/{NS}text")
    } == {"申込", "要件確認", "見積り", "契約", "受付を閉じる"}
    embedded = {
        sha(base64.b64decode(data, validate=True))
        for data in re.findall(r"data:font/woff;base64,([A-Za-z0-9+/=]+)", css)
    }
    expected = {
        item["sha256"]
        for item in page.evaluate(
            "ZugumiPreviewFontData.faces.map(f=>({sha256:f.sha256}))"
        )
    }
    assert embedded and embedded.issubset(expected)
    glyph_widths = "nodes=>Object.fromEntries(nodes.map(e=>[e.dataset.node,e.querySelector('text').getBBox().width]))"
    original = page.locator(
        f"section[data-size={size}] .drawing [data-node]"
    ).evaluate_all(glyph_widths)
    unscaled = page.locator(f"section[data-size={size}] .drawing svg").evaluate("""original => {
       const clone=original.cloneNode(true);
       clone.style.position='fixed';clone.style.top='-3000px';clone.style.left='0';
       document.body.appendChild(clone);
       try {
         return Object.fromEntries(Array.from(clone.querySelectorAll('[data-node]'), n=>[n.dataset.node,n.querySelector('text').getBBox().width]));
       } finally { clone.remove(); }
    }""")
    standalone = page.context.new_page()
    try:
        standalone.goto(file.as_uri())
        standalone.evaluate("async()=>{await document.fonts.ready}")
        loaded = standalone.evaluate(
            "Array.from(document.fonts,f=>({name:f.family,status:f.status}))"
        )
        assert loaded and all(f["status"] == "loaded" for f in loaded), loaded
        reopened = standalone.locator("[data-node]").evaluate_all(glyph_widths)
        assert set(reopened) == set(original)
        screen_max = max(abs(original[key] - reopened[key]) for key in original)
        maximum = max(abs(unscaled[key] - reopened[key]) for key in unscaled)
        assert maximum < 0.025, (maximum, original, unscaled, reopened)
    finally:
        standalone.close()
    if persist_to:
        persist_to.write_bytes(file.read_bytes())
    return {
        "embeddedWOFF": sorted(embedded),
        "standaloneFaces": loaded,
        "largestAtNaturalScalePx": round(maximum, 5),
        "largestInScaledUIComparedToStandalonePx": round(screen_max, 5),
    }


def engine(engine_name, docs, args):
    base = args.output / "bypass-options"
    reference = json.loads((args.output / "bypass-options.json").read_text())[
        "browsers"
    ][engine_name]
    coverage = json.loads((args.output / f"generated-{engine_name}.json").read_text())
    expected_fit = {r["case"]: (r["paper"], r["rc6"]["fits"]) for r in coverage["rows"]}
    rows, examples = [], {}
    doc = next(c for c in docs if c.key == "bypass-LR-01")
    previous_theme = None
    manuscripts = sorted(docs, key=lambda case: (case.theme, case.key))
    historical_gaps = set(ADDED)
    with tempfile.TemporaryDirectory(prefix="zugumi-portable-source-") as tmp:
        folder = Path(tmp)
        write_sources(folder / "sources")
        with (
            without_japanese_fonts(folder),
            browser_session(engine=engine_name, strict=False) as (ctx, env, network),
        ):
            page = ctx.new_page()
            watch_workbench(page)
            embedded = page.evaluate(
                """() => Array.from(document.fonts,f=>({name:f.family,status:f.status})).filter(f=>f.name.startsWith('Noto'))"""
            )
            assert len(embedded) == 2 and all(f["status"] == "loaded" for f in embedded)
            samples, png = inspect_added_glyphs(page, embedded)
            if engine_name == "chromium":
                (args.output / "portable-generated-glyphs.png").write_bytes(png)
            for (theme, direction, size), (key, _) in {
                **EXAMPLES,
                ("wakaba3", "LR", "A5"): ("padding-3pt", ""),
            }.items():
                settings = json.loads((base / f"{key}.zugumi.json").read_text())
                sheet = next(
                    p for p in open_recipe(page, settings) if p["size"] == size
                )
                assert sheet.get("svg") and not sheet["diagnostics"], key
                actual = measure(sheet["svg"], doc)
                if key == "padding-3pt":
                    ref = next(
                        r
                        for r in reference["appearanceRows"]
                        if r["paper"] == size and r["appearance"] == {"paddingPt": 3}
                    )
                else:
                    ref = next(
                        r
                        for r in reference["rows"]
                        if r["paper"] == size
                        and r["theme"] == theme
                        and r["direction"] == direction
                        and r["heightLimitMm"] is None
                    )
                for metric, val in actual.items():
                    assert abs(ref[metric] - val) < 0.025, (
                        key,
                        metric,
                        ref[metric],
                        val,
                    )
                examples[key] = {
                    "paper": size,
                    "actual": actual,
                    "export": verify_saved_svg(
                        page,
                        size,
                        folder,
                        base / f"{key}.svg" if engine_name == "chromium" else None,
                    ),
                }
            # Start fresh with theme defaults and automatic height for the corpus.
            page.close()
            page = ctx.new_page()
            watch_workbench(page)
            page.locator("#open-editor").click()
            assert (
                page.locator("#engine").input_value() == "print"
                and page.locator("#mode").input_value() == "proof"
            )
            for index, case in enumerate(manuscripts):
                if case.theme != previous_theme:
                    if page.locator("#theme").input_value() != case.theme:
                        before = page.evaluate("window.completedProofs")
                        page.locator("#theme").select_option(case.theme)
                        page.wait_for_function(
                            "before=>window.completedProofs>before", arg=before
                        )
                    previous_theme = case.theme
                path = folder / "sources" / case.motif / (case.key + ".mmd")
                assert path.read_bytes() == case.source.encode()
                result = import_document(page, path, case)
                paper, fit = expected_fit[case.key]
                assert result[paper]["ok"] == fit, (case.key, result, fit)
                rows.append(
                    {
                        "case": case.key,
                        "sourceSHA256": sha(path.read_bytes()),
                        "theme": case.theme,
                        "paperFromManifest": paper,
                        "previouslyMissingCharacters": "".join(
                            sorted(historical_gaps.intersection(case.source))
                        ),
                        "proofs": result,
                    }
                )
                if (index + 1) % 50 == 0:
                    print(engine_name, index + 1, "/", len(manuscripts), flush=True)
            assert not network
    return {
        "engine": engine_name,
        "version": env[engine_name],
        "japaneseLocalFaces": 0,
        "loadedWebFonts": embedded,
        "newGlyphRasterSamples": samples,
        "recipes": examples,
        "importedManuscripts": len(rows),
        "formerlyAffectedManuscripts": sum(
            bool(row["previouslyMissingCharacters"]) for row in rows
        ),
        "formerlyAffectedProofs": dict(
            Counter(
                "ok" if sheet["ok"] else "+".join(sheet["diagnostics"])
                for row in rows
                if row["previouslyMissingCharacters"]
                for sheet in row["proofs"].values()
            )
        ),
        "motifs": dict(Counter(c.motif for c in manuscripts)),
        "directions": dict(Counter(c.direction for c in manuscripts)),
        "themes": dict(Counter(c.theme for c in manuscripts)),
        "proofs": dict(
            Counter(
                "ok" if s["ok"] else "+".join(s["diagnostics"])
                for r in rows
                for s in r["proofs"].values()
            )
        ),
        "rows": rows,
    }


def main(args):
    docs = list(cases())
    current = inventory(ROOT / "comparison/font-data.js", docs)
    assert (
        len(docs) == 480
        and len(current["faces"]) == 2
        and all(not f["missingInManuscripts"] for f in current["faces"])
    )
    histories = {}
    for name, path, expected in (
        ("rc5", args.rc5_font, OLD),
        ("beforeGeneratedCoverage", args.before_font, ADDED),
    ):
        if path:
            histories[name] = inventory(path, docs)
            assert all(
                f["missingInManuscripts"] == expected for f in histories[name]["faces"]
            )
    details = engine(args.browser, docs, args)
    write_json(
        args.output / f"portable-generated-{args.browser}.json",
        {
            "bundleSHA256": sha((ROOT / "dist/zugumi.js").read_bytes()),
            "comparisonAssets": comparison_hashes(),
            "documentsCheckedAgainstBothCmaps": len(docs),
            "current": current,
            "previousInventories": histories,
            "method": "同梱する各WOFFのcmapと非ゼロのglyph IDを確認。システムの日本語書体が0本の環境で紙面比較の.mmd取込みから全480原稿を校正し、各原稿の全文・辺・条件とA4/A5の診断を照合した。配線の設定5件は公開SVGの寸法・交差・折れ・線長を比較し、通常の保存ボタンで書体が埋め込まれることも確認した。",
            "results": details,
        },
    )
    print(details["engine"], details["proofs"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    p.add_argument("--output", type=Path, default=ROOT / "evidence/rc6")
    p.add_argument("--rc5-font", type=Path)
    p.add_argument("--before-font", type=Path)
    main(p.parse_args())
