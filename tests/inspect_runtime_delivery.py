"""Open the commercial archive in an otherwise empty consumer app folder."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from package_runtime import sha

HOST = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' file:; style-src 'self' 'unsafe-inline'; connect-src 'none'">
<script src="mermaid.js"></script><script src="Zugumi/dist/beautiful-1.1.3.js"></script><script src="Zugumi/dist/zugumi.js"></script>
<script src="Zugumi/dist/surimono-bridge.js"></script><body><main></main></body></html>"""


def inspect(archive, mermaid, engine, strict):
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-商用 配布-") as tmp,
        browser_session(strict=strict, engine=engine) as (ctx, environment, network),
    ):
        tmp = Path(tmp)
        folder = tmp / "Resources/Zugumi"
        with ZipFile(archive) as z:
            if z.testzip():
                raise ValueError("Invalid ZIP CRC")
            if len(set(z.namelist())) != len(z.namelist()):
                raise ValueError("Duplicate archive entry")
            for name in z.namelist():
                if not (folder / name).resolve().is_relative_to(folder):
                    raise ValueError(name)
            z.extractall(folder)
        details = json.loads((folder / "runtime.json").read_text())
        expected = details["mermaid"]["sha256"]
        if sha(mermaid.read_bytes()) != expected:
            raise ValueError("Wrong host Mermaid")
        for path, checksum in details["scripts"].items():
            if sha((folder / path).read_bytes()) != checksum:
                raise ValueError(path)
        shutil.copy2(mermaid, folder.parent / "mermaid.js")
        entry = folder.parent / "index.html"
        entry.write_text(HOST)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(entry.as_uri())
        output = page.evaluate("""async () => {
          const source='flowchart TD\\n A[原稿を開く] --> B[日本語を印刷する]';
          const rows=[];
          for (const engine of ['print','mermaid','beautiful']) {
             const r=await Zugumi.renderDiagram({source,engine,mode:'view',mermaid,allowFontFallback:true,
               allowOverflow:true,allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt']});
             if(!r.ok) throw Error(JSON.stringify(r.diagnostics));
             const svg=new DOMParser().parseFromString(r.svg,'image/svg+xml');
             rows.push({engine:r.engine, sourcePreserved:r.source===source, terminalLabel:svg.documentElement.textContent.includes('日本語を印刷する')});
          }
          return {version: Zugumi.version, bridge: typeof ZugumiSurimono.renderBlock==='function' && typeof ZugumiSurimono.finishPlacement==='function', rows};
        }""")
        manual_height = None
        if details["version"] not in {"0.1.0-rc.1", "0.1.0-rc.2", "0.1.0-rc.3", "0.1.0-rc.4"}:
            # Exercise the ZIP's own bridge with the host's 1.25 px/pt convention.
            # The total height includes two margins, borders, padding and its rounding reserve.
            manual_height = page.evaluate(
                """async ({source,theme}) => {
              document.body.style.margin="0";
              const host=document.querySelector("main");
              const block=document.createElement("div");
              block.className="mermaid-block";
              block.style.cssText="margin:9px 0 7px;padding:4px 0 6px;border-block:1px solid";
              const pre=document.createElement("pre");
              pre.className="mermaid-source";pre.textContent=source;
              block.append(pre);host.append(block);
              const widthPx=Zugumi.mmToPt(180)*1.25;
              const heightPx=Zugumi.mmToPt(220)*1.25+30;
              const mounted=await ZugumiSurimono.renderBlock(pre,{widthPx,heightPx,
                request:{mermaid,engine:"print",mode:"proof",theme,fillPaperHeight:true}});
              if(!mounted.ok) throw Error(JSON.stringify(mounted));
              const r=mounted.result;
              const out={usableMm:Zugumi.ptToMm(r.paper.heightPt),drawnMm:Zugumi.ptToMm(r.placement.after.heightPt),
                  nodes:mounted.svg.querySelectorAll("[data-node]").length,
                  edges:mounted.svg.querySelectorAll("[data-zg-rule=edge]").length,
                  sourcePreserved:r.source===source,scale:r.placement.totalScale};
              block.remove();return out;
            }""",
                {
                    "source": (ROOT / "fixtures/field-notes.mmd").read_text(),
                    "theme": json.loads(
                        (ROOT / "fixtures/themes/shiokaze.json").read_text()
                    ),
                },
            )
            assert abs(manual_height["usableMm"] - 220) < 0.025
            assert abs(manual_height["drawnMm"] - 220) < 0.025
            assert manual_height["nodes"] == manual_height["edges"] == 14
            assert manual_height["sourcePreserved"] and manual_height["scale"] == 1
        cyclic = page.evaluate(
            """async source => {
          const checked=[];
          for(const id of ['aizuri','wakaba','benigara','senmei']) {
            const r=await Zugumi.renderDiagram({source,engine:'print',theme:Zugumi.builtinThemes[id],
              appearance:{rulePt:0.85,paddingPt:5,nodeFill:'#f5f7fa',edgeFinish:'round'},
              paper:Zugumi.paperPreset('A5'),mermaid,mode:'proof'});
            if(!r.ok || !r.fits || r.source!==source) throw Error(JSON.stringify(r.diagnostics));
            const svg=new DOMParser().parseFromString(r.svg,'image/svg+xml');
            const edges=[...svg.querySelectorAll('[data-zg-rule="edge"]')];
            if (edges.length!==5 || !svg.documentElement.textContent.includes('再読') || !svg.documentElement.textContent.includes('差し戻す')) throw Error(id);
            checked.push({theme:id,edges:edges.length,nodes:svg.querySelectorAll('[data-zg-role="node"]').length,fits:r.fits});
          }
          return checked;
        }""",
            (ROOT / "fixtures/corpus/proof-loop.mmd").read_text(),
        )
        assert output["version"] == details["version"] and output["bridge"]
        assert [r["engine"] for r in output["rows"]] == [
            "print",
            "mermaid",
            "beautiful",
        ]
        assert all(r["sourcePreserved"] and r["terminalLabel"] for r in output["rows"])
        page.goto((folder / details["notices"]).as_uri())
        hrefs = page.locator("a").evaluate_all(
            "(els) => els.map(a=>a.getAttribute('href'))"
        )
        from urllib.parse import unquote

        for href in hrefs:
            path = (folder / unquote(href)).resolve()
            assert path.is_relative_to(folder) and path.is_file(), href
        assert not network and not errors, (network, errors)
        return {
            "engine": engine,
            "version": environment[engine],
            "environment": environment,
            "strictEnvironment": strict,
            "pageErrors": errors,
            "scriptSHA256": sha(Path(__file__).read_bytes()),
            "sourceSHA256": {name: sha((ROOT / name).read_bytes()) for name in (
                "fixtures/field-notes.mmd", "fixtures/themes/shiokaze.json", "fixtures/corpus/proof-loop.mmd")},
            "archiveSHA256": sha(archive.read_bytes()),
            "hostMermaidSHA256": expected,
            "runtime": details,
            "cyclicProof": cyclic,
            **({"heightThroughHost": manual_height} if manual_height else {}),
            "outcome": output,
            "localNoticeLinks": len(hrefs),
            "externalRequests": network,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--host-mermaid", type=Path, required=True)
    p.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    p.add_argument("--strict-environment", action="store_true")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    result = inspect(a.archive, a.host_mermaid, a.browser, a.strict_environment)
    if a.output:
        write_json(a.output, result)
    print(json.dumps(result, ensure_ascii=False))
