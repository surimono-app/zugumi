"""Exercise glyph coverage from the same file-only host bundle on both browser engines."""

from pathlib import Path
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render, write_json

SOURCE = "flowchart TD\nA[日本語の印刷] --> B[配布]"
LATIN = "Liberation Sans"
JAPANESE = "Noto Sans CJK JP"
THEME = {
    "schemaVersion": 1,
    "id": "coverage",
    "version": "1",
    "fonts": {"node": [LATIN, JAPANESE]},
    "requiredProperties": ["fonts.node"],
}


def inspect(browser):
    rows = {}
    with (
        browser_session(engine=browser, strict=True) as (context, meta, network),
        clean_consumer(context) as host,
    ):
        for engine in ["print", "mermaid", "beautiful"]:
            proof = render(host, SOURCE, engine, theme=THEME, mode="proof")
            assert not proof["ok"], (
                browser,
                engine,
                "proof should detect missing glyphs",
            )
            missing = [
                d for d in proof["diagnostics"] if d["code"] == "font.glyph-missing"
            ]
            assert any(
                d["path"] == "nodes.A.font-family" and "日本語" in d["message"]
                for d in missing
            ), proof
            view = render(
                host, SOURCE, engine, theme=THEME, mode="view", allowFontFallback=True
            )
            assert view["ok"] and view["fonts"]["node"] == JAPANESE, view
            assert any(
                d["code"] == "font.glyph-substitution" and d["actual"] == JAPANESE
                for d in view["diagnostics"]
            ), view
            assert JAPANESE in view["svg"] and LATIN not in view["svg"], view["svg"][
                :1000
            ]
            simple = render(
                host, "flowchart TD\nA[Paper] --> B[Print]", engine, theme=THEME
            )
            assert simple["ok"] and simple["fonts"]["node"] == LATIN, simple
            rows[engine] = {
                "proof": missing,
                "substituted": view["fonts"]["node"],
                "latinOnly": simple["fonts"]["node"],
            }
        # A provider can supply platform-native glyph checks; it must also be
        # used when finalizing the redrawn graph.
        native = host.evaluate(
            """async a=>{
          const calls=[];
          const result=await Zugumi.renderDiagram({source:a.source,theme:a.theme,mermaid,
            mode:"view",allowFontFallback:true,
            checkGlyphs(family,text){calls.push([family,text]);return family!==a.latin || /^[ -~]+$/.test(text)}});
          return {ok:result.ok,calls};
        }""",
            {"source": SOURCE, "theme": THEME, "latin": LATIN},
        )
        assert native["ok"] and any(
            f == JAPANESE and s == "日本語の印刷" for f, s in native["calls"]
        ), native
        assert not network, network
        return {
            "environment": meta,
            "engines": rows,
            "nativeCoverageCallCount": len(native["calls"]),
            "externalRequests": network,
        }


if __name__ == "__main__":
    result = {
        "bundleSHA256": hashlib.sha256(
            (ROOT / "dist/zugumi.js").read_bytes()
        ).hexdigest()
    }
    for browser in ["chromium", "webkit"]:
        result[browser] = inspect(browser)
        print(
            browser,
            "verified default, substituted, native and Latin-only fonts",
            flush=True,
        )
    write_json(ROOT / "evidence/glyph-coverage.json", result)
