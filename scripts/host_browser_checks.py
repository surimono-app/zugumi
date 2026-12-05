"""Public host contracts that require a live font engine, including interruption."""

from browser_env import render


def check_host_details(page, check):
    def glyph_policy():
        original = "flowchart TD\nA[校正用の日本語] -->|送り| B[本文]"
        regular = "Noto Sans CJK JP"
        latin = "Liberation Sans"
        theme = {
            "schemaVersion": 1,
            "id": "japanese-proof",
            "version": "1",
            "fonts": {"node": [latin, regular]},
            "requiredProperties": ["fonts.node"],
        }
        result = render(
            page,
            original,
            theme=theme,
            availableFonts=[latin, regular],
            allowFontFallback=True,
        )
        assert (
            not result["ok"] and result["source"] == original and "svg" not in result
        ), result.get("diagnostics")
        assert any(
            d["code"] == "font.glyph-missing" and d["expected"] == latin
            for d in result["diagnostics"]
        ), result["diagnostics"]
        view = render(
            page,
            original,
            theme=theme,
            availableFonts=[latin, regular],
            mode="view",
            allowFontFallback=True,
        )
        assert (
            view["ok"]
            and view["source"] == original
            and view["fonts"]["node"] == regular
        ), view.get("diagnostics")
        assert any(
            d["code"] == "font.glyph-substitution" and d["actual"] == regular
            for d in view["diagnostics"]
        ), view["diagnostics"]
        for face in view["appearance"]["text"]:
            if face["role"] == "node":
                assert regular in face["family"], face
        return {"unavailableGlyphFace": latin, "actualViewFace": regular}

    check("ローカルに存在する欧文書体の和文字形欠損と再配置", glyph_policy)

    def explicit_font():
        source = (
            "flowchart TD\nA[受理] --> B[再校]\nstyle A font-family:Liberation Sans"
        )
        for engine in ["print", "mermaid", "beautiful"]:
            view = render(
                page,
                source,
                engine,
                availableFonts=["Liberation Sans", "Noto Sans CJK JP"],
                mode="view",
                allowFontFallback=True,
            )
            assert view["ok"] and view["source"] == source, view.get("diagnostics")
            changed = [
                d for d in view["diagnostics"] if d["code"] == "font.glyph-substitution"
            ]
            assert (
                changed
                and changed[0]["path"] == "nodes.A.font-family"
                and changed[0]["actual"] == "Noto Sans CJK JP"
            ), changed
            assert all(
                "Liberation" not in rec["family"] for rec in view["appearance"]["text"]
            ), view["appearance"]

    check("3方式で原文の特定ノードの字形欠損を解決し再描画", explicit_font)

    def physical_brand():
        observed = page.evaluate("""async ()=>Zugumi.renderDiagram({
          source:'flowchart TD\\nA[受理] --> B[完了]\\nstyle A stroke-width:0.8pt',
          theme:{schemaVersion:1,id:'rules',version:'1',sizes:{rulePt:.8},requiredProperties:['sizes.rulePt']},
          paper:Zugumi.paperPreset('A5',15,.8),mermaid
        })""")
        assert not observed["ok"] and "svg" not in observed, observed.get("diagnostics")
        detail = next(
            d for d in observed["diagnostics"] if d["code"] == "theme.source-conflict"
        )
        assert abs(detail["effectivePt"] - 0.64) < 1e-9 and detail["expected"] == 0.8, (
            detail
        )

    check("原文の必須罫幅も予定倍率0.8適用後の0.64ptで比較", physical_brand)

    def cancel_pending():
        detail = page.evaluate("""async ()=>{
          const ctl=new AbortController();
          let announce, release;
          const started=new Promise(r=>announce=r);
          const pending=new Promise(r=>release=r);
          const drawing=Zugumi.renderDiagram({source:'flowchart TD\\nA[日本語] --> B[本]',mermaid,
                signal:ctl.signal,checkGlyphs(){announce();return pending;}});
          await started;ctl.abort();
          const observed=await Promise.race([drawing,new Promise(r=>setTimeout(()=>r(null),350))]);
          release(true);await drawing;return observed;
        }""")
        assert (
            detail
            and not detail["ok"]
            and any(d["code"] == "aborted" for d in detail["diagnostics"])
        ), detail

    check("待機中のホスト字形検査を中断して結果を返す", cancel_pending)
