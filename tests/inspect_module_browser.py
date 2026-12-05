"""Render with the standalone ESM build, without the classic Zugumi global."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session


def inspect(browser, output, strict=False):
    module = ROOT / "dist/index.js"
    with browser_session(engine=browser, strict=strict) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("about:blank")
        page.add_script_tag(path=str(ROOT / "comparison/vendor/mermaid-12.2.0.min.js"))
        imported = page.evaluate(
            """async code => {
              if ('Zugumi' in globalThis) throw Error('Classic SDK unexpectedly loaded');
              const url = URL.createObjectURL(new Blob([code], {type:'text/javascript'}));
              try { globalThis.testSDK = await import(url); }
              finally { URL.revokeObjectURL(url); }
              if ('Zugumi' in globalThis) throw Error('ESM import polluted the classic global');
              return {version:testSDK.version,exports:Object.keys(testSDK).sort()};
            }""",
            module.read_text(),
        )
        render = """async ({source,engine='print'}) => {
          const font = ['Arial','Liberation Sans','Helvetica'];
          const result = await testSDK.renderDiagram({source,engine,mermaid,
            theme:{...testSDK.builtinThemes.aizuri, fonts:{node:font,edge:font,group:font}},
            paper:testSDK.paperPreset('A5'), mode:'proof',allowFontFallback:true,
            allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt']});
          if (!result.ok) return {ok:false,source:result.source,diagnostics:result.diagnostics};
          const xml = new DOMParser().parseFromString(result.svg,'image/svg+xml');
          if (xml.querySelector('parsererror,script,foreignObject')) throw Error('Expected a standalone static SVG');
          return {ok:true,engine:result.engine,source:result.source,fits:result.fits,
            width:result.placement.after.widthPt,height:result.placement.after.heightPt,
            text:[...xml.querySelectorAll('text')].map(el=>el.textContent),
            diagnostics:result.diagnostics,svg:result.svg};
        }"""
        cases = [
            ("flowchart", "print", "flowchart LR\nA[Draft] --> B[Review] --> C[Print]", ["Draft", "Review", "Print"]),
            ("official", "mermaid", "flowchart TD\nA[Draft] --> B[Review]", ["Draft", "Review"]),
            ("class", "print", "classDiagram\nclass Invoice {\n+id: int\n+total(): Money\n}", ["Invoice", "total"]),
            ("sequence", "print", "sequenceDiagram\nparticipant Client\nparticipant Server\nClient->>Server: request\nServer-->>Client: response", ["Client", "Server", "request", "response"]),
            ("er", "print", "erDiagram\nCUSTOMER ||--o{ ORDER : places\nCUSTOMER {\nint id PK\n}\nORDER {\nint id PK\nint customer_id FK\n}", ["CUSTOMER", "ORDER", "places"]),
        ]
        records = []
        output.mkdir(parents=True, exist_ok=True)
        for name, engine, source, labels in cases:
            result = page.evaluate(render, {"source": source, "engine": engine})
            assert result["ok"] and result["fits"], (name, result.get("diagnostics"))
            assert result["source"] == source and result["engine"] == engine
            visible = "".join(result["text"]).replace("\n", "")
            assert all(label in visible for label in labels), (name, visible)
            svg = result.pop("svg")
            path = output / f"module-{name}-{browser}.svg"
            path.write_text(svg)
            records.append({"case": name, **result, "svgSHA256": sha256(svg.encode()).hexdigest()})
        source = cases[0][2]
        missing = page.evaluate(render, {"source": source, "engine": "beautiful"})
        assert not missing["ok"] and missing["source"] == source, "Missing optional provider must retain the source"
        page.add_script_tag(path=str(ROOT / "dist/beautiful-1.1.3.js"))
        optional = page.evaluate(render, {"source": source, "engine": "beautiful"})
        assert optional["ok"] and optional["fits"] and optional["engine"] == "beautiful", optional.get("diagnostics")
        optional.pop("svg")
        records.append({"case": "optional-beautiful", **optional})
        assert page.evaluate("typeof globalThis.Zugumi") == "undefined"
        assert not errors, errors
        assert not network, network
    result = {
        "version": imported["version"], "environment": environment,
        "moduleSHA256": sha256(module.read_bytes()).hexdigest(),
        "exports": imported["exports"], "cases": records,
        "missingOptionalEngine": missing, "pageErrors": errors, "externalRequests": network,
    }
    (output / f"module-{browser}.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"browser": browser, "passed": len(records), "classicGlobalCreated": False, "externalRequests": len(network)}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    inspect(args.browser, args.output, args.strict_environment)
