"""Open each delivered specimen without installed Japanese fonts and inspect its A5 page."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from xml.etree import ElementTree as ET

import fitz
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from inspect_portable_preview import without_japanese_fonts

GALLERY = ROOT / "evidence/rc3/gallery"
NS = "{http://www.w3.org/2000/svg}"
FONTS = re.compile(r'@font-face\s*\{font-family:"([^"]+)";src:url\(data:font/woff;base64,([\w+/=]+)\)')


def inspect_fonts(path):
    svg = ET.parse(path).getroot()
    assert svg.findtext(NS + "metadata") == (ROOT / "licenses/preview-fonts-OFL.txt").read_text(), path
    labels = {}
    for text in svg.iter(NS + "text"):
        family = text.attrib["font-family"].strip('"')
        chars = labels.setdefault(family, set())
        chars.update(ord(c) for c in "".join(text.itertext()) if not c.isspace())
    faces = {}
    for family, encoded in FONTS.findall(svg.findtext(NS + "style") or ""):
        data = base64.b64decode(encoded, validate=True)
        with TTFont(io.BytesIO(data)) as face:
            assert face["name"].getDebugName(1) == family
            assert labels[family] <= set(face.getBestCmap()), (path.name, family)
        faces[family] = {"sha256": hashlib.sha256(data).hexdigest(), "uniqueTextCharacters": len(labels[family])}
    assert set(faces) == set(labels) and faces, path
    return faces


RASTER = """async () => {
  await document.fonts.ready;
  const groups = new Map();
  for (const t of document.querySelectorAll('text')) {
    const family = t.getAttribute('font-family').replaceAll('"','');
    if (!groups.has(family)) groups.set(family,new Set());
    for (const ch of t.textContent) if (/[\u3400-\u9fff]/u.test(ch)) groups.get(family).add(ch);
  }
  return [...groups].map(([family,chars])=>{
    const canvas=document.createElementNS('http://www.w3.org/1999/xhtml','canvas');
    canvas.width=canvas.height=48;
    const ctx=canvas.getContext('2d');
    ctx.font='32px "'+family+'"';const patterns=new Set();
    for (const ch of chars) {
      ctx.clearRect(0,0,48,48);ctx.fillText(ch,3,36);
      if (!ctx.getImageData(0,0,48,48).data.some((v,i)=>i%4===3&&v)) throw Error('空の字形 '+ch);
      patterns.add(canvas.toDataURL());
    }
    return {family,sampled:chars.size,distinct:patterns.size,loaded:[...document.fonts].some(f=>f.family.replaceAll('"','')===family&&f.status==='loaded')};
  });
}"""


def inspect_catalogue(page, screenshot):
    page.goto((GALLERY / "index.html").as_uri())
    result = page.evaluate("""async () => {
      await globalThis.ZugumiReaderFontsReady;
      await document.fonts.ready;
      const known = new Set(ZugumiPreviewFontData.codepoints);
      const groups = new Map();
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node; (node=walk.nextNode());) {
        const parent=node.parentElement;
        if (!parent.getClientRects().length) continue;
        const family=getComputedStyle(parent).fontFamily.split(',')[0].replace(/["']/g,'').trim();
        if (!groups.has(family)) groups.set(family,new Set());
        for (const ch of node.textContent) if (ch.trim()) groups.get(family).add(ch);
      }
      return [...groups].filter(([,chars])=>chars.size).map(([family,chars])=>{
        const canvas=document.createElement('canvas');canvas.width=canvas.height=48;
        const ctx=canvas.getContext('2d');ctx.font='32px "'+family+'"';
        const samples=[...chars].filter(ch=>/[\u3400-\u9fff]/u.test(ch));
        const signatures=new Set();
        for (const ch of samples) {
          ctx.clearRect(0,0,48,48);ctx.fillText(ch,4,35);
          if (!ctx.getImageData(0,0,48,48).data.some((v,i)=>i%4===3&&v)) throw Error('空の字形 '+ch);
          signatures.add(canvas.toDataURL());
        }
        return {family, visibleCharacters:chars.size, sampled:samples.length,
          distinct:signatures.size, missing:[...chars].filter(ch=>!known.has(ch.codePointAt(0))),
          loaded:[...document.fonts].some(f=>f.family.replaceAll('"','')===family && f.status==='loaded')};
      });
    }""")
    assert {r["family"] for r in result} == {"Zugumi Reader Sans", "Zugumi Reader Serif"}, result
    assert all(not r["missing"] and r["loaded"] and r["sampled"] == r["distinct"] >= 2 for r in result), result
    page.screenshot(path=screenshot, scale="css", timeout=90_000)
    return result


def text_margins(printed):
    spans = [
        span
        for block in printed.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
        if span["text"].strip()
    ]
    measured = (
        min(s["bbox"][0] for s in spans),
        min(s["bbox"][1] for s in spans),
        printed.rect.width - max(s["bbox"][2] for s in spans),
        printed.rect.height - max(s["bbox"][3] for s in spans),
    )
    return [round(v * 25.4 / 72, 3) for v in measured]


def run(engine="chromium"):
    suffix = "" if engine == "chromium" else f"-{engine}"
    catalogue_png = GALLERY / f"portable-catalogue{suffix}.png"
    specimen_png = GALLERY / f"portable-shiokaze{suffix}.png"
    manifest = json.loads((GALLERY / "manifest.json").read_text())
    pages = manifest["pages"]
    assert len(pages) == 10
    records = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=engine, dpr=2) as (context, meta, requests),
        fitz.open(GALLERY / "themes-a5.pdf") as book,
    ):
        page = context.new_page()
        catalogue = inspect_catalogue(page, catalogue_png)
        shipped_faces = page.evaluate(
            "Object.fromEntries(ZugumiPreviewFontData.faces.map(f=>[f.family,f.sha256]))"
        )
        for record, printed in zip(pages, book, strict=True):
            path = GALLERY / (record["id"] + ".svg")
            faces = inspect_fonts(path)
            assert all(shipped_faces[name] == face["sha256"] for name, face in faces.items()), path
            page.goto(path.as_uri())
            raster = page.evaluate(RASTER)
            assert {a["family"] for a in raster} == set(faces)
            assert all(
                a["sampled"] >= 2 and a["sampled"] == a["distinct"] and a["loaded"]
                for a in raster
            ), (path, raster)
            if record["id"] == "shiokaze":
                page.locator("svg").screenshot(path=specimen_png, timeout=90_000)
            margins = text_margins(printed)
            # PDF page-box and font metrics round independently of CSS millimetres.
            assert min(margins) >= 14.7, (path, margins)
            records.append({
                "page": record["page"],
                "id": record["id"],
                "svgSHA256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "faces": faces,
                "raster": raster,
                "textMarginsMm": margins,
            })
        assert not requests, requests
    write_json(GALLERY / f"portable-check{suffix}.json", {
        "engine": engine,
        "browser": meta[engine],
        "systemJapaneseFonts": 0,
        "externalRequests": requests,
        "catalogue": catalogue,
        "assetsSHA256": {
            str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (
                GALLERY / "index.html",
                ROOT / "comparison/font-data.js",
                ROOT / "distribution/reader-fonts.js",
            )
        },
        "pngSHA256": hashlib.sha256(specimen_png.read_bytes()).hexdigest(),
        "cataloguePngSHA256": hashlib.sha256(catalogue_png.read_bytes()).hexdigest(),
        "pdfSHA256": manifest["pdfSHA256"],
        "pages": records,
    })
    print("HTML catalogue and 10 standalone SVGs displayed Japanese glyphs; all 10 A5 pages kept their margins.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("chromium","webkit"), default="chromium")
    run(parser.parse_args().engine)
