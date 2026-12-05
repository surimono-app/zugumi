"""Keep a host-supplied Japanese face registered through actual Surimono page slicing and PDF output."""

import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from hashlib import sha256
from io import BytesIO
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
from pathlib import Path

import fitz

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from browser_env import ROOT,browser_session,bundle_hashes,clean_consumer,write_json
from host_roundtrip_driver import PAPER,UPSTREAM,UPSTREAM_SHA,chain,one_case,read_upstream,reset_page,mount
from inspect_mobile_font_choices import bundled_face,sparse_local
from inspect_portable_preview import without_japanese_fonts

HOST="Surimono 本文明朝"
PS_NAME="NotoSerifCJKjp-Regular"


def register(page, data):
    page.evaluate("""async input=>{
      const bytes = Uint8Array.from(atob(input.b64), c=>c.charCodeAt(0));
      globalThis.hostDiagramTypeface = await Zugumi.registerDiagramFont({family:input.family,data:bytes});
    }""",{"family":HOST,"b64":base64.b64encode(data).decode()})




def source_curves(font, gid):
    pen = RecordingPen()
    font.getGlyphSet()[font.getGlyphName(gid)].draw(pen)
    ops = []
    start = last = None
    for kind,points in pen.value:
        args = tuple((round(x,3),round(-y,3)) for x,y in points)
        if kind == "moveTo": start = args[0]
        if kind == "closePath" and last != start: ops.append(("l",(start,)))
        ops.append(({"moveTo":"m","lineTo":"l","curveTo":"c","closePath":"h"}[kind],args))
        if args: last=args[-1]
    return ops


def pdf_curves(stream):
    ops = []
    start = last = None
    for row in stream.decode("ascii").splitlines():
        words=row.split()
        if not words or words[-1] in {"d1","f"}: continue
        kind=words[-1]
        coords=[float(x) for x in words[:-1]]
        args=tuple(zip(coords[::2],coords[1::2]))
        if kind=="m": start=args[0]
        if kind=="y": kind="c";args=(*args,args[-1])
        if kind=="v": kind="c";args=(last,*args)
        if kind=="h" and last != start: ops.append(("l",(start,)))
        ops.append((kind,args))
        if args: last=args[-1]
    return ops


def pdf_evidence(directory,page,_saved,_paper,_case,expected):
    strips=page.locator(".mermaid-block > svg").evaluate_all("(ss)=>ss.map(s=>[...s.querySelectorAll('text')].map(t=>t.textContent))")
    # Preserve the same Document/FontFaceSet from layout to print. Map the real,
    # already accepted 1.25 px/pt Surimono strips to 96 CSS px/in for Chromium PDF.
    page.evaluate("""() => {
      const strips=[...document.querySelectorAll('.mermaid-block > svg')];
      document.querySelectorAll('style,link[rel="stylesheet"]').forEach(n=>n.remove());
      document.documentElement.removeAttribute('style');
      document.body.removeAttribute('style');document.body.removeAttribute('class');
      const style=document.createElement('style');
      style.textContent='@page{size:148mm 210mm;margin:0}html,body{margin:0;padding:0}.leaf{width:148mm;height:210mm;box-sizing:border-box;padding:15mm;break-after:page;display:flex;justify-content:center;align-items:flex-start}.leaf:last-child{break-after:auto}.strip{transform:scale(1.0666666666666667);transform-origin:top center;flex:none}';
      document.head.append(style);document.body.replaceChildren();
      for(const svg of strips) {
        const leaf=document.createElement('section'); leaf.className='leaf';
        const holder=document.createElement('div');holder.className='strip';
        holder.append(svg);leaf.append(holder);document.body.append(leaf);
      }
    }""")
    path=directory/"surimono-font-a5.pdf"
    page.pdf(path=path,prefer_css_page_size=True,print_background=True)
    compact=lambda s: re.sub(r"\s+","",s)
    report={"pages":len(strips),"sourceLabels":len(expected),"glyphs":set(),"fontResources":set()}
    resource_rows=subprocess.check_output(["pdffonts",str(path)],text=True).splitlines()[2:]
    assert resource_rows and all(re.match(r"^[A-Z]{6}\+"+PS_NAME+r"\s+Type 3\s+Custom\s+yes\s+yes\s+yes",r) for r in resource_rows),resource_rows
    matched=set()
    with fitz.open(path) as pdf, TTFont(BytesIO(bundled_face(ROOT))) as original:
        assert len(pdf)==len(strips)>1,(len(pdf),len(strips))
        for side,(leaf,labels) in enumerate(zip(pdf,strips),start=1):
            exact=compact(leaf.get_text())
            assert all(exact.count(compact(t))==1 for t in labels),(side,labels,exact)
            assert all(compact(t) not in exact for t in expected if t not in labels)
            assert abs(leaf.rect.width-148/25.4*72)<1 and abs(leaf.rect.height-210/25.4*72)<1
            for f in leaf.get_fonts():
                xref=f[0]
                if xref in report["fontResources"]: continue
                report["fontResources"].add(xref)
                # Chromium writes uploaded CFF outlines as Type3 paths. Compare
                # every used path to the original WOFF, including all cubic
                # control points, rather than trusting just its reported name.
                for name,stream in re.findall(r"/g([0-9A-F]+) (\d+) 0 R",pdf.xref_get_key(xref,"CharProcs")[1]):
                    glyph=int(name,16)
                    if not glyph: continue
                    assert source_curves(original,glyph)==pdf_curves(pdf.xref_stream(int(stream))), (name,side)
                    matched.add(glyph)
            for span in leaf.get_texttrace():
                for code,gid,*_ in span["chars"]:
                    assert gid>0 and code not in (0,0xfffd,0x25a1), (side,code,gid)
                    report["glyphs"].add(code)
        drawn={original.getGlyphID(original.getBestCmap()[c]) for c in report["glyphs"]}
        assert drawn==matched,(drawn,matched)
        report["exactOutlineMatches"]=len(matched)
        image=pdf[0].get_pixmap(matrix=fitz.Matrix(1.65,1.65),alpha=False)
        image.save(directory/"surimono-font-a5.png")
    report["glyphs"]=len(report["glyphs"])
    report["fontResources"]=sorted(report["fontResources"])
    report["pdfSHA256"]=sha256(path.read_bytes()).hexdigest()
    report["fontTable"]=resource_rows
    return report


def run(directory,engine):
    directory.mkdir(parents=True,exist_ok=True)
    binary=bundled_face(ROOT)
    request={"additionalFonts":[HOST]}
    theme={"schemaVersion":1,"id":"host-mincho","version":"1.0","fonts":{role:[HOST] for role in ["node","edge","group"]},
           "sizes":{"edgePt":8.25,"rulePt":0.65},"requiredProperties":["fonts.node","fonts.edge","fonts.group"]}
    source=(ROOT/"fixtures/folding/edition-branch-tb.mmd").read_text()
    width,height=PAPER["A5"]
    scripts=read_upstream()
    with tempfile.TemporaryDirectory(prefix="surimono-font-") as tmp:
        tmp=Path(tmp)
        sparse_local(binary,tmp/"incomplete.otf")
        with without_japanese_fonts(tmp),browser_session(engine=engine) as (ctx,env,network),clean_consumer(ctx) as page:
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.emulate_media(media="print")
            page.add_style_tag(content=(UPSTREAM/"common.css").read_text()+"\n"+(UPSTREAM/"paper.css").read_text())
            page.evaluate((ROOT/"dist/surimono-bridge.js").read_text())
            reset_page(page,width)
            missing=mount(page,source,width,height,theme=theme)
            assert not missing["ok"] and missing["isPre"] and missing["source"]==source and all(d["code"]=="font.unavailable" for d in missing["diagnostics"]),missing
            register(page,(tmp/"incomplete.otf").read_bytes())
            reset_page(page,width)
            partial=mount(page,source,width,height,theme=theme,request=request)
            assert not partial["ok"] and partial["isPre"] and partial["source"]==source and any(d["code"]=="font.glyph-missing" for d in partial["diagnostics"]),partial
            page.evaluate("hostDiagramTypeface.dispose()")
            register(page,binary)
            visual=(lambda *args:pdf_evidence(directory,*args)) if engine=="chromium" else None
            report=one_case(page,scripts,"host-japanese-font-48",chain(48),theme=theme,request=request,expect="split",visual=visual)
            assert not errors and not network,(errors,network)
            page.evaluate("hostDiagramTypeface.dispose()")
    return {"browser":engine,"version":env[engine],"upstreamCommit":UPSTREAM_SHA,"projectSHA256":bundle_hashes(),
        "bridgeSHA256":sha256((ROOT/"dist/surimono-bridge.js").read_bytes()).hexdigest(),"fontFileSHA256":sha256(binary).hexdigest(),
        "registeredCSSFamily":HOST,"originalFace":PS_NAME,"missingFontRejected":True,"missingGlyphRejected":True,
        "japaneseFontsInstalled":0,"externalRequests":network,"errors":errors,"placement":report,
        "environment":"Linux retained browser document, frozen Surimono pagination and bridge. Chromium produced the PDF."}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",choices=("chromium","webkit"),required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=run(args.output.parent,args.browser)
    write_json(args.output,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
