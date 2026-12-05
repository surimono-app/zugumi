"""Boundary and lifecycle checks against the host's actual DOM and index."""

import host_roundtrip_driver as driver
from browser_env import FIELD


def run_boundaries(page):
    w, h = driver.PAPER["A5"]
    fit_js, index_js = driver.read_upstream()
    checks = []

    def begin(**kwargs):
        driver.reset_page(page, w, **kwargs)

    def checked_mount(source=driver.SHORT, **kwargs):
        made = driver.mount(page, source, w, h, **kwargs)
        assert made["ok"], made
        return made

    def assert_source_and_sets(source):
        assert page.locator(".mermaid-source").all_text_contents() == [source]
        assert (
            page.evaluate(
                "()=>surimonoCheckedDiagrams.size+(globalThis.surimonoRenderedDiagrams?.size??0)"
            )
            == 0
        )

    # The page placer subtracts margin, borders, padding and a two-pixel
    # rounding allowance before deciding whether to shrink a full-height SVG.
    begin()
    style = page.add_style_tag(
        content="""
        .mermaid-block {margin-top: 7px !important; margin-bottom: 13px !important;
          padding-block: 3px 5px !important; border-block: 2px solid black !important;}
    """
    )
    try:
        made = checked_mount(FIELD)
        available = (h - (7 + 13 + 3 + 5 + 2 + 2 + 2)) / 1.25
        measured = page.evaluate("() => attempts[0].result.paper.heightPt")
        assert abs(measured - available) < 0.01, (measured, available)
        assert made["after"]["heightPt"] <= measured + 0.001
        driver.fit(page, fit_js, w, h)
        checked = driver.finish(page)[0]
        assert checked["ok"] and abs(checked["additionalScale"] - 1) < 0.002, checked
        checks.append(
            {
                "case": "full-height-layout-inside-box-model",
                "paperHeightPt": measured,
                "printedAdditionalScale": checked["additionalScale"],
            }
        )
    finally:
        style.evaluate("node=>node.remove()")

    # Compare natural extent before allowing height overflow. Bad widths and
    # small actual stroke sizes remain fatal in either mode.
    strict_inputs = page.evaluate(
        """async ({source})=>{
       const api=globalThis.Zugumi, options={source,mermaid,allowVerticalPagination:true,engine:'mermaid'};
       const narrow=await api.renderDiagram({...options,paper:{widthPt:20,heightPt:20,plannedScale:1}});
       const thin=await api.renderDiagram({...options,source:source+'\\nstyle A stroke-width:0.1pt'});
       return [narrow,thin].map(r=>({ok:r.ok,svg:!!r.svg,diagnostics:r.diagnostics.map(d=>[d.code,d.path])}));
    }""",
        {"source": driver.SHORT},
    )
    assert not any(r["ok"] or r["svg"] for r in strict_inputs), strict_inputs
    assert ["paper.overflow", "paper.widthPt"] in strict_inputs[0]["diagnostics"], (
        strict_inputs
    )
    assert any(
        code == "paper.below-minimum" for code, path in strict_inputs[1]["diagnostics"]
    ), strict_inputs
    checks.append(
        {
            "case": "vertical-opt-in-keeps-width-and-rule-limits",
            "results": strict_inputs,
        }
    )

    # A width-only heuristic would accept this box unchanged while its diagram
    # is shrunk below the minimum by the SVG's preserveAspectRatio behavior.
    for name, css, mode, expected in [
        ("height-only-CSS", "height:20px!important", "proof", "paper.below-minimum"),
        (
            "anisotropic-transform",
            "transform:scale(.5,1.1);transform-origin:top center",
            "proof",
            "paper.below-minimum",
        ),
        ("invisible-view", "display:none!important", "view", "host.unmeasurable"),
        (
            "off-paper-translation",
            "transform:translateX(500px)",
            "proof",
            "host.strip-width",
        ),
    ]:
        begin()
        checked_mount(mode=mode)
        driver.fit(page, fit_js, w, h)
        page.evaluate("css=>attempts[0].svg.style.cssText+=';'+css", css)
        report = driver.finish(page)[0]
        codes = sorted({d["code"] for d in report["diagnostics"]})
        assert not report["ok"] and expected in codes, (name, report)
        assert_source_and_sets(driver.SHORT)
        checks.append(
            {
                "case": name,
                "maximumWidthPx": max(report["widthsPx"]),
                "scale": report["additionalScale"],
                "diagnostics": codes,
            }
        )

    for zoom in [0.8, 1.25]:
        begin(root_zoom=zoom)
        checked_mount()
        driver.fit(page, fit_js, w, h)
        result = driver.finish(page)[0]
        assert abs(result["additionalScale"] - zoom) < 0.005, (zoom, result)
        assert result["ok"] == (zoom > 1), result
        if zoom < 1:
            assert_source_and_sets(driver.SHORT)
        checks.append(
            {
                "case": "theme-root-zoom",
                "rootZoom": zoom,
                "additionalScale": result["additionalScale"],
                "accepted": result["ok"],
            }
        )

    begin(include_collect=False)
    checked_mount()
    driver.fit(page, fit_js, w, h)
    report = driver.finish(page)[0]
    assert report["ok"] and driver.source_index(page, index_js, w) == []
    checks.append({"case": "host-does-not-collect-export", "indexEntries": 0})

    # Unchecked author markup is left as-is by both the host paginator and the
    # paper index. Two legitimate identical manuscripts still have two entries.
    begin()
    original_markup = page.evaluate("""()=>{
      const div=document.createElement('div');div.className='mermaid-block';
      div.innerHTML='<svg width="200" height="2000" viewBox="0 0 200 2000"><text x="0" y="1680">手書き原図</text></svg>';
      document.body.append(div);return div.innerHTML;
    }""")
    checked_mount()
    checked_mount()
    driver.fit(page, fit_js, w, h)
    assert all(r["ok"] for r in driver.finish(page))
    sources = driver.source_index(page, index_js, w)
    assert len(sources) == 2 and "手書き原図" not in str(sources)
    assert page.locator(".mermaid-block").first.inner_html() == original_markup
    assert page.locator("a.surimono-diagram-anchor").evaluate_all(
        "(a)=>a.map(x=>x.getAttribute('href'))"
    ) == ["surimono-diagram:proof-token/0", "surimono-diagram:proof-token/1"]
    checks.append(
        {
            "case": "unchecked-SVG-and-identical-documents",
            "uncheckedUnchanged": True,
            "indexEntries": len(sources),
        }
    )

    # Ask the actual paginator how many DOM copies are required, then exercise
    # the exact limit and the document-wide budget shared between drawings.
    long = driver.chain(48)
    begin()
    checked_mount(long)
    elements = page.evaluate("()=>attempts[0].svg.getElementsByTagName('*').length")
    pieces = driver.fit(page, fit_js, w, h)
    required = pieces[0] * elements
    for name, budget, documents, expected in [
        ("exact-copy-budget", required, 1, [True]),
        ("one-copy-element-short", required - 1, 1, [False]),
        ("shared-document-budget", required, 2, [True, False]),
    ]:
        begin()
        for _ in range(documents):
            checked_mount(long)
        driver.fit(page, fit_js, w, h, budget=budget)
        reports = driver.finish(page)
        observed = [r["ok"] for r in reports]
        assert observed == expected, (
            name,
            budget,
            [(r["ok"], r["strips"]) for r in reports],
        )
        assert len(driver.source_index(page, index_js, w)) == sum(expected)
        checks.append(
            {
                "case": name,
                "copyBudget": budget,
                "elementsPerDrawing": elements,
                "accepted": observed,
            }
        )

    begin()
    short_height = 40
    a = driver.mount(page, long, w, short_height)
    assert a["ok"] and a["after"]["heightPt"] * 1.25 / short_height > 40, a
    assert driver.fit(page, fit_js, w, short_height) == []
    report = driver.finish(page)[0]
    assert not report["ok"], report
    assert_source_and_sets(long)
    checks.append(
        {
            "case": "theoretical-strip-count-over-40",
            "minimumStrips": int(a["after"]["heightPt"] * 1.25 / short_height) + 1,
            "originalSourceRestored": True,
        }
    )
    # A larger original edge label and line can safely tolerate some shrinking.
    # Use the same CSS pressure as before and check its actual physical result.
    begin()
    room = {
        "schemaVersion": 1,
        "id": "press-margin",
        "version": "1",
        "sizes": {"edgePt": 10, "rulePt": 0.9},
    }
    checked_mount(theme=room)
    driver.fit(page, fit_js, w, h)
    page.evaluate(
        "()=>{const el=attempts[0].svg;el.style.width=el.width.baseVal.value*.8+'px'}"
    )
    allowed = driver.finish(page)[0]
    assert allowed["ok"] and 0.795 < allowed["additionalScale"] < 0.805, allowed
    samples = page.evaluate("()=>attempts[0].result.placement.samples")
    physical = {
        kind: min(s["effectivePt"] for s in samples if s["kind"] == kind)
        * allowed["additionalScale"]
        for kind in ["edge", "rule"]
    }
    assert physical["edge"] >= 7.5 and physical["rule"] >= 0.5, physical
    checks.append(
        {
            "case": "proof-may-shrink-with-real-headroom",
            "scale": allowed["additionalScale"],
            "smallestPhysicalPt": physical,
        }
    )

    for operation, mode in [("remove", "proof"), ("reorder", "view")]:
        begin()
        checked_mount(long, mode=mode)
        parts = driver.fit(page, fit_js, w, h)
        assert parts[0] >= 3
        page.evaluate(
            """operation=>{
          const strips=document.querySelectorAll('.mermaid-block > svg');
          if(operation==='remove') strips[1].remove();else strips[3].after(strips[1]);
        }""",
            operation,
        )
        result = driver.finish(page)[0]
        assert not result["ok"] and any(
            d["code"] == "host.incomplete-strips" for d in result["diagnostics"]
        ), result
        assert_source_and_sets(long)
        checks.append(
            {
                "case": "incomplete-or-reordered-strips",
                "operation": operation,
                "mode": mode,
                "indexed": len(driver.source_index(page, index_js, w)),
            }
        )
    begin()
    checked_mount()
    page.evaluate("()=>attempts[0].svg.parentElement.remove()")
    stale = driver.finish(page)[0]
    assert (
        not stale["ok"] and stale["additionalScale"] is None and stale["strips"] == 0
    ), stale
    assert (
        page.evaluate("()=>surimonoCheckedDiagrams.size+surimonoRenderedDiagrams.size")
        == 0
    )
    checks.append(
        {
            "case": "detached-after-mount",
            "diagnostics": [item["code"] for item in stale["diagnostics"]],
            "registeredNodesRemaining": 0,
        }
    )

    begin()
    race = page.evaluate(
        """async ({widthPx,heightPx,source})=>{
      const b=document.createElement('div');b.className='mermaid-block';
      const p=document.createElement('pre');p.className='mermaid-source';p.textContent=source;b.append(p);document.body.append(b);
      let entered,release;const started=new Promise(r=>entered=r), hold=new Promise(r=>release=r);
      const options={widthPx,heightPx,request:{mermaid,checkGlyphs:()=>{entered();return hold;}}};
      const first=ZugumiSurimono.renderBlock(p,options);await started;
      const second=ZugumiSurimono.renderBlock(p,{widthPx,heightPx,request:{mermaid}});
      release(true); const [older,newer]=await Promise.all([first,second]);
      return {older:older.ok,olderCode:older.diagnostics?.[0]?.code,newer:newer.ok,
        checked:surimonoCheckedDiagrams.size,rendered:surimonoRenderedDiagrams.size,
        mounted:b.querySelectorAll('svg').length};
    }""",
        {"widthPx": w, "heightPx": h, "source": driver.SHORT},
    )
    assert race == {
        "older": False,
        "olderCode": "host.source-changed",
        "newer": True,
        "checked": 1,
        "rendered": 1,
        "mounted": 1,
    }, race
    checks.append({"case": "two-overlapping-requests", **race})

    begin()
    changed = page.evaluate(
        """async ({widthPx,heightPx,source})=>{
      const b=document.createElement('div');b.className='mermaid-block';
      const p=document.createElement('pre');p.className='mermaid-source';p.textContent=source;b.append(p);document.body.append(b);
      let entered,release;const started=new Promise(r=>entered=r), hold=new Promise(r=>release=r);
      const run=ZugumiSurimono.renderBlock(p,{widthPx,heightPx,request:{mermaid,checkGlyphs:()=>{entered();return hold;}}});
      await started;p.textContent='flowchart TD\\nC[更新後]';release(true);
      const finished=await run;
      return {ok:finished.ok,code:finished.diagnostics[0].code,modified:p.textContent.endsWith('更新後]'),
        registered:surimonoCheckedDiagrams.size};
    }""",
        {"widthPx": w, "heightPx": h, "source": driver.SHORT},
    )
    assert changed == {
        "ok": False,
        "code": "host.source-changed",
        "modified": True,
        "registered": 0,
    }, changed
    checks.append({"case": "source-edited-while-fonts-measured", **changed})
    begin()
    original = (
        'flowchart TD\nA["'
        + "編集・校正・出版の計画をまとめ、予算と日程を確認する。" * 3
        + '"] -->|初校| B[確認]'
    )
    column = page.evaluate(
        """async ({w,h,source})=>{
      const quote=document.createElement('blockquote');quote.style.margin='0';
      const block=document.createElement('div');block.className='mermaid-block';
      block.style.cssText='width:180px;box-sizing:content-box;padding-inline:6px';
      const pre=document.createElement('pre');pre.className='mermaid-source';pre.textContent=source;
      block.append(pre);quote.append(block);document.body.append(quote);
      const attempt=await ZugumiSurimono.renderBlock(pre,{widthPx:w,heightPx:h,request:{mermaid}});
      attempts.push(attempt);
      return {ok:attempt.ok,widthPt:attempt.result?.paper.widthPt,lines:attempt.svg?.querySelectorAll('g.node text tspan').length};
    }""",
        {"w": w, "h": h, "source": original},
    )
    assert column["ok"] and column["widthPt"] == 144 and column["lines"] >= 7, column
    driver.fit(page, fit_js, w, h)
    final = driver.finish(page)[0]
    assert final["ok"] and final["additionalScale"] == 1, final
    checks.append(
        {
            "case": "reflow-within-quoted-180px-column",
            "pageWidthPx": w,
            "columnWidthPx": 180,
            "lines": column["lines"],
            "additionalScale": final["additionalScale"],
        }
    )
    begin()
    checked_mount(long)
    driver.fit(page, fit_js, w, h)
    page.locator(".mermaid-block > svg").first.evaluate("svg=>svg.remove()")
    report = driver.finish(page)[0]
    assert (
        not report["ok"] and report["diagnostics"][0]["code"] == "host.stale-placement"
    ), report
    assert_source_and_sets(long)
    assert not page.locator(".mermaid-block > svg").count()
    checks.append(
        {
            "case": "first-strip-detached-after-pagination",
            "sourceRestored": True,
            "registeredNodesRemaining": 0,
        }
    )
    return checks
