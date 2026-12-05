"""Exercise font choices on a phone-sized browser with a partial local Japanese face."""

import argparse
import base64
import json
import struct
import subprocess
import sys
import tempfile
from hashlib import file_digest, sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from fontTools import subset
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import download, open_page, settled

NS = "{http://www.w3.org/2000/svg}"
FAMILY = "Noto Serif CJK JP"
QUERY = "manuscript=fold-branch&engine=print&theme=shoseki&mode=proof&paperFold=branches"
PREVIOUS = "ba42382b506857a1153604e26df81a5e41457a2fa88799e91cddf4a91568e0f5"


def archive_ui(path, target):
    with path.open("rb") as binary:
        digest = file_digest(binary, "sha256").hexdigest()
    assert digest == PREVIOUS, "The pre-fix comparison must be the released RC7 archive"
    with ZipFile(path) as archive:
        for entry in archive.namelist():
            if entry.startswith(("zugumi/comparison/","zugumi/dist/")) and not entry.endswith("/"):
                archive.extract(entry,target)
    return target / "zugumi"


def bundled_face(project):
    data = json.loads((project/"comparison/font-data.js").read_text().split(" = ",1)[1].rstrip(";\n"))
    return base64.b64decode(next(f["woff"] for f in data["faces"] if f["family"] == FAMILY))


def sparse_local(binary,path):
    """Use a real Japanese family name with Latin-only character coverage."""
    with TTFont(BytesIO(binary),recalcTimestamp=False) as face:
        subsetter = subset.Subsetter()
        subsetter.populate(unicodes=range(32,127))
        subsetter.subset(face)
        face.flavor = None
        face.save(path)


def svg_fonts(path):
    root = ET.fromstring(path.read_bytes())
    return {
        "families": sorted({node.get("font-family","").strip('"') for node in root.iter(NS+"text")}),
        "rules": "\n".join(s.text or "" for s in root.iter(NS+"style")),
    }


def rare_font_fixture(project):
    """Subset the pinned full Japanese source to an authored, out-of-sample label."""
    path = Path(subprocess.check_output(["fc-match", "-f", "%{file}", FAMILY], text=True))
    pinned = json.loads((project / "scripts/browser-lock.json").read_text())["fonts"][FAMILY]
    assert sha256(path.read_bytes()).hexdigest() == pinned
    with TTFont(path, fontNumber=0, recalcTimestamp=False) as face:
        options = subset.Options()
        options.name_IDs = ["*"]
        subsetter = subset.Subsetter(options=options)
        subsetter.populate(text="𠮷野の記録春号を校正")
        subsetter.subset(face)
        font = BytesIO()
        face.save(font)
        return font.getvalue()


def check_rare_character(page, font):
    page.locator("#font-choice").select_option("theme")
    settled(page)
    source = "flowchart LR\nA[𠮷野の記録] --> B[春号を校正]"
    page.locator("#draft").fill(source)
    page.locator("#apply-draft").click()
    settled(page)
    assert page.locator(".drawing svg").count() == 0
    assert page.locator('.diagnostics [data-code="font.glyph-missing"]').count() == 2
    page.locator("#font-choice").select_option("file")
    page.locator("#font-family").fill("")
    page.locator("#font-file").set_input_files(
        {"name": "personal-typeface.otf", "mimeType": "font/otf", "buffer": font}
    )
    page.wait_for_function("""()=>document.querySelector('#font-status').textContent.includes('読み込み済み　Noto Serif CJK JP')
        && document.querySelectorAll('.drawing svg').length===2""")
    settled(page)
    assert all("𠮷野の記録" in text for text in page.locator(".drawing svg").all_text_contents())
    return {"character": "U+20BB7", "withoutFile": 0, "withLicensedOTF": 2}


def wait_for_uploaded_diagrams(page):
    try:
        page.wait_for_function("""() => {
          const fontStatus = document.querySelector('#font-status').textContent;
          const hasFont = fontStatus.includes('読み込み済み');
          const failures = document.querySelectorAll('.drawing .failure');
          return fontStatus.includes('読み込めませんでした') ||
            (hasFont && (document.querySelectorAll('.drawing svg').length===2 ||
               (failures.length && document.querySelector('#papers').getAttribute('aria-busy')==='false')));
        }""", timeout=35000)
    finally:
        status = page.evaluate("""() => ({
          font: document.querySelector('#font-status').textContent,
          paper: document.querySelector('#status').textContent,
          loaded: ZugumiPreviewFonts.fileFamily,
          activeFaces: [...document.fonts].map(x=>[x.family,x.status]),
          reasons: [...document.querySelectorAll('.drawing .failure')].map(x=>x.textContent),
          svg:document.querySelectorAll('.drawing svg').length,
          busy:document.querySelector('#papers').getAttribute('aria-busy')
        })""")
        assert status["svg"] == 2 and "読み込み済み" in status["font"], status


def inspect(project, baseline, engine, directory):
    initial_bundle = bundle_hashes(project)
    initial_ui = comparison_hashes(project)
    result = {}
    with tempfile.TemporaryDirectory(prefix="zg-mobile-fonts-") as scratch:
        tmp = Path(scratch)
        previous = archive_ui(baseline,tmp) if baseline else None
        binary = bundled_face(project)
        rare_font = rare_font_fixture(project)
        with without_japanese_fonts(tmp):
            sparse_local(binary,tmp/"japanese/sparse.otf")
            # Fontconfig confirms the installed family name, without Japanese coverage.
            assert FAMILY in subprocess.check_output(["fc-list", "-f","%{family}\n"],text=True)
            assert subprocess.check_output(["fc-list",":lang=ja"],text=True) == ""
            with browser_session(engine=engine, viewport={"width":393,"height":852},touch=True,dpr=2) as (ctx,meta,network):
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e:errors.append(str(e)))
                if previous:
                    open_page(page,previous,QUERY)
                    old = page.evaluate("""()=>({count:document.querySelectorAll('.drawing svg').length,
                       failures:[...document.querySelectorAll('[data-size]')].map(p=>[...p.querySelectorAll('.diagnostics li[data-code="font.glyph-missing"]')].map(x=>x.textContent))})""")
                    assert not old["count"] and all(any("春号の企画" in x for x in fs) for fs in old["failures"]),old
                    if directory:
                        old_diagnostics = page.locator('[data-size="A5"] .diagnostics details')
                        old_diagnostics.evaluate("(e)=>{e.open=true;e.scrollIntoView({block:'start'})}")
                        page.screenshot(path=directory/f"mobile-before-{engine}.png")
                    result["before"] = {"generated":0, "glyphErrors":[len(x) for x in old["failures"]], "first":old["failures"][0][0], "archiveSHA256":PREVIOUS}
                open_page(page,project,QUERY)
                found = page.evaluate("() => Zugumi.localFontNames(['Noto Serif CJK JP'])")
                assert found == [FAMILY],found
                rows = page.locator(".drawing svg")
                assert rows.count() == 2, page.locator(".failure").all_text_contents()
                assert page.locator('[data-code^="font."]').count() == 0
                assert page.evaluate("()=>Array.from(document.fonts).some(f=>f.family==='Noto Serif CJK JP' && f.status==='loaded')")
                assert awaitable_codepoints(page)
                result["after"] = {"generated":2, "glyphErrors":0, "localNameDiscovered":found,
                    "offlineReplacement":FAMILY, "proofs":["A4","A5"], "widthCSSPx":393}
                if directory:
                    page.locator('[data-size="A5"]').scroll_into_view_if_needed()
                    page.locator('[data-size="A5"] .sheet-heading').evaluate("e=>e.scrollIntoView({block:'start'})")
                    page.screenshot(path=directory/f"mobile-proof-{engine}.png")
                for choice,family in (("serif",FAMILY),("sans","Noto Sans CJK JP")):
                    page.locator("#font-choice").select_option(choice)
                    settled(page)
                    assert rows.count() == 2 and all(f"本文 {family}" in x for x in page.locator(".font-info").all_text_contents())
                page.locator("#font-choice").select_option("file")
                page.locator("#font-file").set_input_files({"name":"different-from-actual-name.woff","mimeType":"font/woff","buffer":binary})
                wait_for_uploaded_diagrams(page)
                settled(page)
                assert page.evaluate("ZugumiPreviewFonts.fileFamily") == FAMILY
                private = download(page,".save",tmp)
                saved = svg_fonts(private)
                assert saved["families"] == [FAMILY] and "data:font/" not in saved["rules"],saved["families"]
                page.locator(".inspect-svg").first.click()
                # Fetch the blob locally from the browser through the DOM's image
                # load path. Unlike saved SVG, the loupe has a private preview.
                assert page.locator("#loupe-image").get_attribute("src") != page.locator("#loupe-save").get_attribute("href")
                page.wait_for_function("document.querySelector('#loupe-image').naturalWidth>0")
                page.locator("#close-loupe").click()
                page.locator("#font-embed").check()
                settled(page)
                exported = download(page,".save",tmp)
                embedded = svg_fonts(exported)
                encoded = base64.b64encode(binary).decode()
                assert encoded in embedded["rules"] and embedded["families"] == [FAMILY]
                page.locator("#open-editor").click()
                recipe = download(page,"#download-recipe",tmp)
                record = json.loads(recipe.read_text())
                assert record["version"]==4 and record["fontChoice"]=="file" and record["fontFamily"]==FAMILY
                assert record["fontHash"]==sha256(binary).hexdigest()
                assert encoded not in recipe.read_text() and "font-embed" not in recipe.read_text()
                page.close()
                fresh = ctx.new_page()
                fresh.on("pageerror", lambda exc: errors.append(str(exc)))
                open_page(fresh,project,QUERY)
                fresh.locator("#open-editor").click()
                fresh.locator("#import-file").set_input_files(recipe)
                fresh.wait_for_function("()=>document.querySelector('#font-choice').value==='file' && document.querySelector('#font-status').textContent.includes('ファイルを選んで')")
                assert fresh.locator(".drawing svg").count()==0
                fresh.locator("#font-file").set_input_files({"name":"proof.woff","mimeType":"font/woff","buffer":binary})
                fresh.wait_for_function("()=>document.querySelector('#font-status').textContent.includes('読み込み済み') && document.querySelectorAll('.drawing svg').length===2")
                assert not fresh.locator("#font-embed").is_checked()
                assert awaitable_codepoints(fresh)
                result["file"]={"format":"WOFF","familyFromNameTable":FAMILY,"previewWithFile":True,"defaultExportEmbedded":False,"optInExportExactBytes":True,
                    "recipeRestoresWithoutTransfer":True,"explicitPermissionAfterReopen":False}
                # The filename deliberately differs from its internal family.
                # A browser unable to unpack a name table must require an explicit
                # family and must never silently use the misleading filename.
                woff2 = (project / "evidence/rc8/fonts/surimono-font-demo.woff2").read_bytes()
                # Preserve the working font and add an optional WOFF2 private
                # block, yielding a second valid file absent from the known sample.
                unfamiliar=bytearray(woff2)
                start=(len(unfamiliar)+3) & ~3
                unfamiliar.extend(bytes(start-len(unfamiliar)))
                note=b"private test metadata"
                unfamiliar.extend(note)
                struct.pack_into(">I",unfamiliar,8,len(unfamiliar))
                struct.pack_into(">II",unfamiliar,40,start,len(note))
                fresh.locator("#font-family").fill("")
                fresh.locator("#font-file").set_input_files({"name":"renamed-demo.woff2","mimeType":"font/woff2","buffer":woff2})
                fresh.wait_for_function("()=>document.querySelector('#font-status').textContent.includes('読み込み済み　Noto Sans Mono CJK JP') && document.querySelectorAll('.drawing svg').length===2")
                fresh.locator("#font-embed").check()
                settled(fresh)
                demo_saved=download(fresh,".save",tmp)
                assert b"SIL OPEN FONT LICENSE" in demo_saved.read_bytes() and b"Noto Sans Mono CJK JP" in demo_saved.read_bytes()
                fresh.locator("#font-file").set_input_files({"name":"arbitrary-external.woff2","mimeType":"font/woff2","buffer":bytes(unfamiliar)})
                fresh.wait_for_function("()=>!document.querySelector('#font-retry').hidden || document.querySelector('#font-status').textContent.includes('読み込み済み　Noto Sans Mono CJK JP')")
                if fresh.locator("#font-retry").is_visible():
                    fresh.locator("#font-family").fill("Noto Sans Mono CJK JP")
                    fresh.locator("#font-retry").click()
                    fresh.wait_for_function("()=>document.querySelector('#font-status').textContent.includes('読み込み済み　Noto Sans Mono CJK JP') && document.querySelectorAll('.drawing svg').length===2")
                format_result = fresh.evaluate("""async b64=>{
                    const bytes = Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
                    const f=new File([bytes],"unrelated-name.woff2");
                    let first, reason;
                    try { first=await ZugumiPreviewFonts.openFile(f); } catch(err) {reason=err.message;}
                    const supplied=await ZugumiPreviewFonts.openFile(f,"Noto Sans Mono CJK JP");
                    const options=await ZugumiPreviewFonts.options(Zugumi.builtinThemes.shoseki,"file");
                    const name=options.theme.fonts.node[0];
                    return {detected:first?.family||null,confirmation:reason||null,supplied:supplied.family,
                        glyphs:await options.checkGlyphs(name,"春号の企画")};
                }""",base64.b64encode(unfamiliar).decode())
                assert format_result["detected"]=="Noto Sans Mono CJK JP" or "書体名" in (format_result["confirmation"] or ""),format_result
                assert format_result["supplied"]=="Noto Sans Mono CJK JP" and format_result["glyphs"],format_result
                result["renamedWoff2"]={**format_result,"identifiedShippedFileByBytes":True,"sampleSvgIncludesOFL":True}
                result["rareCharacter"] = check_rare_character(fresh, rare_font)
                assert not errors and not network,(errors,network)
                assert initial_bundle == bundle_hashes(project) and initial_ui == comparison_hashes(project), "Assets changed during the browser run"
                result.update(browser=engine,version=meta[engine],externalRequests=network,unhandledErrors=errors,
                              environment="Linux browser, phone viewport/touch, actual local font with Latin-only coverage; no physical Android/iOS handset.",
                              bundleSHA256=bundle_hashes(project),comparisonSHA256=comparison_hashes(project))
    return result


def awaitable_codepoints(page):
    return page.evaluate("""async()=>await ZugumiPreviewFonts.checkGlyphs('Noto Serif CJK JP','春号の企画') &&
       !(await ZugumiPreviewFonts.checkGlyphs('Noto Serif CJK JP','𠮷'))""")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",choices=("chromium","webkit"),required=True)
    parser.add_argument("--project",type=Path,default=ROOT)
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    out=args.output.parent if args.output else None
    if out: out.mkdir(exist_ok=True,parents=True)
    record=inspect(args.project.resolve(),args.previous,args.browser,out)
    if args.output: write_json(args.output,record)
    print(json.dumps(record,ensure_ascii=False,indent=2))
