"""Exercise Surimono's actual page slicing and whole-diagram index with Zugumi output."""

import hashlib
import itertools
import json
import re
import textwrap
from collections import Counter

from browser_env import DIFFERENCES, ROOT, render

LONG = (ROOT / "fixtures/corpus/long-chain.mmd").read_text()
SHORT = "flowchart TD\nA[原稿を受け取る] -->|初校| B[校了する]"


def check_pending_proof(page):
    options = {"mode": "proof", "allowVerticalPagination": True}
    strict = render(page, LONG)
    assert not strict["ok"] and "svg" not in strict
    assert any(
        d["code"] == "paper.overflow" and d["path"] == "paper.heightPt"
        for d in strict["diagnostics"]
    )
    pending = render(page, LONG, **options)
    assert pending["ok"] and not pending["fits"], pending["diagnostics"]
    assert any(
        d["code"] == "paper.overflow" and d["path"] == "paper.heightPt"
        for d in pending["diagnostics"]
    )
    assert pending["source"] == LONG
    for invalid in [None, "yes", 1]:
        observed = render(page, SHORT, allowVerticalPagination=invalid)
        assert (
            not observed["ok"]
            and observed["diagnostics"][0]["path"] == "allowVerticalPagination"
        )
    bad_font = render(
        page,
        LONG,
        theme={
            "schemaVersion": 1,
            "id": "exact",
            "version": "1",
            "fonts": {"node": ["Missing Print Face"]},
            "requiredProperties": ["fonts.node"],
        },
        **options,
    )
    assert not bad_font["ok"] and "svg" not in bad_font


UPSTREAM = ROOT / "integration/surimono/upstream"
UPSTREAM_SHA = "0cddd0c8be6eb8341fee6afac1696686b8a63d37"
UPSTREAM_FILES = {
    "common.css": "7cf098ae70b79b7cf5d594d446732eeedfda749d0df0d764cbda54232ff06f96",
    "paper.css": "16851e30569bf34cdd373a94cc5bdf5201efab5524d48b8f0a06d4fd97f040d6",
    "DiagramGeometry.swift": "a66f3b07357ee50c9608a6278ad98874713666e8a030e72a02eea76b40c1736f",
    "diagram-pages.js": "ea9344a3fc91a497f02ecf12ef94f81315cb080050fd7183967abeca7bcf779a",
    "LICENSE": "760f55d74b1af19674ff1fbe467badf2c44a54eb7be8db8a55b4e00f40ada306",
}
PAPER = {
    size: tuple((measure - 30) * 72 / 25.4 * 1.25 for measure in mm)
    for size, mm in {"A5": (148, 210), "A4": (210, 297)}.items()
}


def read_upstream():
    for name, pin in UPSTREAM_FILES.items():
        assert hashlib.sha256((UPSTREAM / name).read_bytes()).hexdigest() == pin, name
    source = (UPSTREAM / "DiagramGeometry.swift").read_text()
    # Use the actual Swift literals. Substitutions are precisely those made by
    # the host for a numeric width and a UUID-like, test-owned token.
    place, anchors = [
        textwrap.dedent(part)
        for part in re.findall('"""\n(.*?)\n[ ]*"""', source, re.DOTALL)
    ]
    index_js = (
        anchors.replace(r"\(placeAnchors)", place)
        .replace(r"\(printWidth)", "printWidth")
        .replace(r"\(token)", "proof-token")
    )
    assert r"\(" not in index_js
    return (UPSTREAM / "diagram-pages.js").read_text(), index_js


def reset_page(page, width, include_collect=True, root_zoom=1):
    page.evaluate(
        """({width,collect,zoom})=>{
      document.documentElement.style.cssText='';
      document.documentElement.style.width=width+'px';
      document.documentElement.style.zoom=zoom;
      document.documentElement.style.fontFamily='"Noto Sans CJK JP",sans-serif';
      document.body.className="surimono format-markdown";
      document.body.style.cssText='margin:0;padding:0';
      document.body.replaceChildren();
      globalThis.surimonoCheckedDiagrams=new Set();
      if(collect) globalThis.surimonoRenderedDiagrams=new Set();
      else delete globalThis.surimonoRenderedDiagrams;
      globalThis.attempts=[];
    }""",
        {"width": width, "collect": include_collect, "zoom": root_zoom},
    )


def mount(
    page,
    source,
    width,
    height,
    *,
    engine="print",
    scale=1,
    mode="proof",
    theme="sumikei",
    heading=False,
    request=None,
):
    return page.evaluate(
        """async p=>{
      const block=document.createElement('div');block.className='mermaid-block';
      if(p.heading){
        const lead=document.createElement('h2');lead.textContent='工程の続き';document.body.append(lead);
        const intro=document.createElement('p');intro.textContent='次の図を確認する。';document.body.append(intro);
      }
      const pre=document.createElement('pre');pre.className='mermaid-source';pre.textContent=p.source;
      block.append(pre);document.body.append(block);
      const theme=typeof p.theme==='string'?Zugumi.builtinThemes[p.theme]:p.theme;
      const attempt=await ZugumiSurimono.renderBlock(pre,{widthPx:p.width,heightPx:p.height,plannedScale:p.scale,request:{
        engine:p.engine,theme,mode:p.mode,mermaid:globalThis.mermaid,
        allowThemeDifferences:p.differences,...p.request}});
      globalThis.attempts.push(attempt);
      if(!attempt.ok) return {ok:false,diagnostics:attempt.diagnostics,source:pre.textContent,isPre:pre.isConnected};
      const {result,svg}=attempt;
      const box=svg.viewBox.baseVal, frame=svg.getBoundingClientRect();
      const toUnits=y=>box.y+(y-frame.top)*box.height/frame.height;
      const spans=[...svg.querySelectorAll('text,g.node')].map(n=>{
        const r=n.getBoundingClientRect();return {kind:n.tagName,top:toUnits(r.top),bottom:toUnits(r.bottom)};
      }).filter(span=>span.bottom>span.top);
      const nodeRects=[...svg.querySelectorAll('g.node')].map(node=>node.getBoundingClientRect());
      const titleGroups=[...svg.querySelectorAll('g.cluster')].flatMap(group=>{
        const title=group.querySelector('text')?.getBoundingClientRect();
        const border=group.querySelector('polygon,path,rect')?.getBoundingClientRect();
        if(!title||!border)return [];
        const first=nodeRects.filter(rect=>rect.left>=border.left-.05 && rect.right<=border.right+.05 &&
          rect.top>=title.bottom-.05 && rect.bottom<=border.bottom+.05).sort((a,b)=>a.top-b.top)[0];
        return first?[{titleEnd:toUnits(title.bottom),firstEnd:toUnits(first.bottom)}]:[];
      });
      return {ok:true, titleGroups, fits:result.fits, source:result.source, after:result.placement.after,
        viewBox:result.viewBox, naturalWidth:svg.width.baseVal.value,
        expectedTexts:[...svg.querySelectorAll('text')].map(n=>n.textContent),
        originalNodes:svg.querySelectorAll('g.node').length,spans,
        diagnosticCodes:result.diagnostics.map(d=>d.code)};
    }""",
        {
            "source": source,
            "width": width,
            "height": height,
            "scale": scale,
            "engine": engine,
            "mode": mode,
            "theme": theme,
            "heading": heading,
            "differences": DIFFERENCES,
            "request": request or {},
        },
    )


def fit(page, js, width, height, *, slices=True, budget=150_000, leads=False):
    return json.loads(
        page.evaluate(
            "({pageHeight,printWidth,slices,keepsLeads,copyBudget})=>{\n" + js + "\n}",
            {
                "printWidth": width,
                "pageHeight": height,
                "slices": slices,
                "keepsLeads": leads,
                "copyBudget": budget,
            },
        )
    )


def finish(page):
    return page.evaluate(
        """()=>attempts.map(a=>a.ok ? ZugumiSurimono.finishPlacement(a) : a)"""
    )


def read_strips(page):
    return page.evaluate("""()=>[...document.querySelectorAll('.mermaid-block')].map(block=>
      [...block.querySelectorAll(':scope > svg')].map(svg=>{
        const b=svg.viewBox.baseVal;
        return {top:b.y,bottom:b.y+b.height,labels:[...svg.querySelectorAll('text')].map(n=>n.textContent),
          nodes:svg.querySelectorAll('g.node').length,checked:surimonoCheckedDiagrams.has(svg),
          indexed:globalThis.surimonoRenderedDiagrams?.has(svg)??false,
          width:svg.getBoundingClientRect().width,height:svg.getBoundingClientRect().height};
      }))""")


def source_index(page, js, width):
    return json.loads(page.evaluate("printWidth=>{\n" + js + "\n}", width))


def inspect_saved(page, svg):
    return page.evaluate(
        r"""markup=>{
      const root=new DOMParser().parseFromString(markup,'image/svg+xml').documentElement;
      return {viewBox:root.getAttribute('viewBox').split(/\s+/).map(Number),
        widthPx:root.width.baseVal.value,heightPx:root.height.baseVal.value,
        texts:[...root.querySelectorAll('text')].map(t=>t.textContent),
        nodes:root.querySelectorAll('g.node').length,
        brokenRefs:[...root.querySelectorAll('*')].flatMap(el=>[...el.attributes].flatMap(a=>
          [...a.value.matchAll(/url\(["']?#([^)"']+)/g)].map(m=>m[1]))).filter(id=>!root.getElementById(id)),
        foreign:root.querySelectorAll('foreignObject,script,image').length};
    }""",
        svg,
    )


def chain(n):
    nodes = [f'N{i}["第{i:02}工程の確認"]' for i in range(1, n + 1)]
    return "flowchart TD\n" + "\n".join(
        f"{left} -->|校正{i:02}| {right}"
        for i, (left, right) in enumerate(itertools.pairwise(nodes), 1)
    )


def reopen_saved(
    context, markup, expected, physical, *, tail="第48工程", filename="48工程の原図.svg"
):
    """Open the host's serialized file with no source, bundle or companion asset."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from standalone_checks import DOM_INFO

    with TemporaryDirectory(prefix="zugumi-export-") as temp:
        folder = Path(temp) / "校正 原図"
        folder.mkdir()
        path = folder / filename
        path.write_text(markup)
        opened = context.new_page()
        try:
            opened.goto(path.as_uri())
            data = opened.evaluate(DOM_INFO)
            assert (
                data["root"] == "svg" and data["idsUnique"] and data["markerClosure"]
            ), data
            assert data["labels"] == "".join(expected), (
                len(data["labels"]),
                len(expected),
            )
            assert abs(data["width"] * 0.75 - physical["widthPt"]) < 0.002
            assert abs(data["height"] * 0.75 - physical["heightPt"]) < 0.004
            ink = opened.evaluate(
                """tail=>{
              const labels=[...document.querySelectorAll('text')];
              const end=labels.find(text=>text.textContent.includes(tail));
              if(!end)return {found:false};
              end.scrollIntoView({block:'center'});
              const r=end.getBoundingClientRect();
              return {found:true,tailLabel:end.textContent,tailWidth:r.width,tailHeight:r.height,
                inViewport:r.bottom>0 && r.top<innerHeight && r.right>0 && r.left<innerWidth,
                visibleLabels:labels.filter(text=>{const b=text.getBBox();return b.width>0&&b.height>0}).length};
            }""",
                tail,
            )
            assert (
                ink["found"]
                and ink["tailWidth"] > 0
                and ink["tailHeight"] > 0
                and ink["inViewport"]
                and ink["visibleLabels"] == len(expected)
            ), ink
        finally:
            opened.close()
    return {
        "filename": filename,
        "labels": len(expected),
        "allLabelsHaveInkBounds": True,
        "tailLabel": ink["tailLabel"],
        "tailReachedInViewport": True,
        "localMarkerLinksResolved": data["markerClosure"],
    }


def one_case(
    page,
    scripts,
    name,
    source,
    paper="A5",
    *,
    scale=1,
    engine="print",
    mode="proof",
    slices=True,
    expect=None,
    budget=150_000,
    leads=False,
    request=None,
    visual=None,
    reopen=False,
    theme="sumikei",
):
    width, height = PAPER[paper]
    reset_page(page, width)
    attempt = mount(
        page,
        source,
        width,
        height,
        scale=scale,
        engine=engine,
        mode=mode,
        heading=leads,
        request=request,
        theme=theme,
    )
    assert attempt["ok"] and attempt["source"] == source, (name, attempt)
    assert abs(attempt["naturalWidth"] - attempt["after"]["widthPt"] * 1.25) < 0.002
    pieces = fit(
        page, scripts[0], width, height, slices=slices, budget=budget, leads=leads
    )
    before_finish = read_strips(page)[0]
    result = finish(page)[0]
    strips = read_strips(page)[0]
    sources = source_index(page, scripts[1], width)
    pre_state = page.locator(".mermaid-source").all_text_contents()
    if expect == "refused":
        assert (
            not result["ok"]
            and len(strips) == len(sources) == 0
            and pre_state == [source]
        ), (name, result)
        assert "paper.below-minimum" in [d["code"] for d in result["diagnostics"]], (
            result
        )
        assert (
            page.evaluate(
                "()=>surimonoCheckedDiagrams.size+surimonoRenderedDiagrams.size"
            )
            == 0
        )
        return {
            "case": name,
            "result": "proof-rejected",
            "plannedScale": scale,
            "hostStrips": len(before_finish),
            "additionalScale": result["additionalScale"],
            "diagnostics": sorted({d["code"] for d in result["diagnostics"]}),
            "originalSourceRestored": True,
        }
    assert result["ok"] and not pre_state, (name, result)
    assert len(sources) == 1, (name, len(sources))
    assert len(strips) == result["strips"] and all(
        s["checked"] and s["indexed"] for s in strips
    )
    assert pieces == ([len(strips)] if len(strips) > 1 else [])
    if expect == "split":
        assert len(strips) > 1, (name, result)
    if expect == "whole":
        assert len(strips) == 1, (name, result)
    texts = attempt["expectedTexts"]
    assert Counter(label for strip in strips for label in strip["labels"]) == Counter(
        texts
    ), (name, [s["labels"] for s in strips])
    assert sum(s["nodes"] for s in strips) == attempt["originalNodes"], (name, strips)
    cuts = [s["top"] for s in strips[1:]]
    crossing = [
        (round(cut, 3), span)
        for cut in cuts
        for span in attempt["spans"]
        if span["top"] + 0.05 < cut < span["bottom"] - 0.05
    ]
    assert not crossing, (name, crossing)
    orphaned = sum(
        1
        for group in attempt["titleGroups"]
        for cut in cuts
        if group["titleEnd"] + 0.05 < cut < group["firstEnd"] - 0.05
    )
    assert not orphaned, (name, orphaned, cuts, attempt["titleGroups"])
    vb = attempt["viewBox"]
    assert (
        abs(strips[0]["top"] - vb[1]) < 0.005
        and abs(strips[-1]["bottom"] - (vb[1] + vb[3])) < 0.005
    )
    assert all(
        abs(a["bottom"] - b["top"]) < 0.005 for a, b in itertools.pairwise(strips)
    )
    saved = inspect_saved(page, sources[0]["svg"])
    assert (
        saved["nodes"] == attempt["originalNodes"]
        and saved["texts"] == texts
        and saved["foreign"] == 0
        and not saved["brokenRefs"]
    ), (name, saved)
    assert (
        all(abs(a - b) < 0.002 for a, b in zip(saved["viewBox"], vb))
        and abs(saved["widthPx"] * 0.75 - attempt["after"]["widthPt"]) < 0.002
    )
    assert abs(saved["heightPx"] * 0.75 - attempt["after"]["heightPt"]) < 0.004
    assert abs(sources[0]["heightToWidth"] - vb[3] / vb[2]) < 0.001
    hrefs = page.locator("a.surimono-diagram-anchor").evaluate_all(
        "(anchors)=>anchors.map(a=>a.getAttribute('href'))"
    )
    assert hrefs == ["surimono-diagram:proof-token/0"] * len(strips), (name, hrefs)
    pdf = visual(page, sources[0]["svg"], paper, name, texts) if visual else None
    return {
        "case": name,
        "result": "accepted",
        "paper": paper,
        "engine": engine,
        "mode": mode,
        "plannedScale": scale,
        "scaleAfterFit": result["additionalScale"],
        "fitsOnePageBeforeFit": attempt["fits"],
        "strips": len(strips),
        "cutViewBoxY": cuts,
        "stripHeightsPx": [s["height"] for s in strips],
        "labelsPerStrip": [len(s["labels"]) for s in strips],
        "nodesPerStrip": [s["nodes"] for s in strips],
        "crossedLabelsOrNodes": len(crossing),
        "clusterTitlesChecked": len(attempt["titleGroups"]),
        "orphanedClusterTitles": orphaned,
        "indexEntries": len(sources),
        "linkedStrips": len(hrefs),
        "savedPhysicalSizePt": [saved["widthPx"] * 0.75, saved["heightPx"] * 0.75],
        "pdf": pdf,
        "reopenedFile": reopen_saved(
            page.context, sources[0]["svg"], texts, attempt["after"]
        )
        if reopen
        else None,
        "sourcePreserved": True,
        "missingMarkerReferences": len(saved["brokenRefs"]),
        "diagnostics": sorted({d["code"] for d in result["diagnostics"]}),
    }


def grouped(count, per_group):
    lines = ["flowchart TD"]
    for group in range(count):
        lines.append(f"subgraph G{group}[第{group + 1}部の台帳]")
        for offset in range(per_group):
            index = group * per_group + offset
            lines.append(f'N{index}["{index + 1:02} 工程を確認"]')
            if offset:
                lines.append(f"N{index - 1} --> N{index}")
        lines.append("end")
        if group:
            lines.append(f"N{group * per_group - 1} --> N{group * per_group}")
    return "\n".join(lines)
