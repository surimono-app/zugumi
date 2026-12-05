"""Check immutable request values and live cancellation using accepted browser SVGs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session


CHECK = r"""async ({source, labels, size}) => {
  const initialTheme = {
    ...Zugumi.builtinThemes.sumikei,
    fonts: {node:['Noto Sans CJK JP'], edge:['Noto Sans CJK JP'], group:['Noto Sans CJK JP']},
    colors: {ink:'#202326'},
  };
  const original = new AbortController();
  const next = new AbortController();
  const inventory = ['Noto Sans CJK JP'];
  const request = {
    source, mermaid, engine:'print', mode:'proof',
    theme: structuredClone(initialTheme), availableFonts: inventory,
    appearance: {paddingPt:5}, paper:Zugumi.paperPreset(size),
    signal:original.signal,
  };
  const pending = Zugumi.renderDiagram(request);
  request.source = 'flowchart LR\nX[Changed manuscript]-->Y[Different output]';
  request.engine = 'beautiful';
  request.paper.widthPt = 1;
  request.paper.heightPt = 1;
  request.appearance.paddingPt = 40;
  inventory.splice(0, 1, 'Unavailable changed font');
  request.theme.fonts.node[0] = 'Unavailable changed font';
  request.theme.colors.ink = '#ff0000';
  request.signal = next.signal;
  next.abort();
  const result = await pending;
  if (!result.ok) throw Error(JSON.stringify(result.diagnostics));
  const parsed = new DOMParser().parseFromString(result.svg, 'image/svg+xml');
  if (parsed.querySelector('parsererror,script,foreignObject')) throw Error('Invalid static SVG');
  const visible = [...parsed.querySelectorAll('text')].map(el=>el.textContent).join('');
  if (result.source !== source || !labels.every(label=>visible.includes(label)) || visible.includes('Changed manuscript'))
    throw Error('The rendered labels do not belong to the submitted manuscript');
  const expected = await Zugumi.renderDiagram({
    source, mermaid, engine:'print', mode:'proof', theme:initialTheme,
    availableFonts:['Noto Sans CJK JP'], appearance:{paddingPt:5}, paper:Zugumi.paperPreset(size),
  });
  if (!expected.ok) throw Error('Unchanged control failed: '+JSON.stringify(expected.diagnostics));
  for (const field of ['paper','fonts','engine','requestedEngine','viewBox','appearance','fits'])
    if (JSON.stringify(result[field]) !== JSON.stringify(expected[field])) throw Error('Changed request affected '+field);
  if (JSON.stringify(result.placement.after) !== JSON.stringify(expected.placement.after))
    throw Error('Changed request affected final physical size');
  return {
    sourcePreserved:true, semanticLabels:labels, engine:result.engine, fits:result.fits,
    paper:result.paper, placement:result.placement.after, fonts:result.fonts,
    originalSignalAborted:original.signal.aborted, replacementSignalAborted:next.signal.aborted,
    diagnosticCodes:result.diagnostics.map(issue=>issue.code), svg:result.svg,
  };
}"""

CANCEL = r"""async () => {
  let release;
  let entered;
  const gate = new Promise(resolve=>release=resolve);
  const waiting = new Promise(resolve=>entered=resolve);
  const coverage = await Zugumi.browserGlyphCoverage(document);
  const controller = new AbortController();
  const source = 'flowchart LR\nA[Cancelled draft]-->B[Retained source]';
  const pending = Zugumi.renderDiagram({
    source, mermaid, availableFonts:['Noto Sans CJK JP'], signal:controller.signal,
    checkGlyphs: async (family, text) => {
      entered();
      await gate;
      return coverage(family, text);
    },
  });
  await waiting;
  controller.abort();
  const result = await pending;
  release();
  if (result.ok || result.source !== source || !result.diagnostics.some(issue=>issue.code === 'aborted'))
    throw Error('The original controller did not cancel its request');
  const after = await Zugumi.renderDiagram({
    source:'flowchart LR\nA[Next request]-->B[Ready]', mermaid,
    availableFonts:['Noto Sans CJK JP'],
  });
  if (!after.ok || !after.fits) throw Error('The shared provider did not recover after cancellation');
  return {sourcePreserved:true, aborted:true, nextRequestAccepted:true};
}"""


def inspect(browser, output, strict=False, dist=None):
    core = (dist or ROOT / "dist") / "zugumi.js"
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    with browser_session(engine=browser, strict=strict) as (context, environment, network):
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("about:blank")
        page.add_script_tag(path=str(ROOT / "comparison/vendor/mermaid-12.2.0.min.js"))
        page.add_script_tag(path=str(core))
        cases = [
            ("flowchart", "flowchart LR\nA[Submitted draft] --> B[Original review]", ["Submitted draft", "Original review"]),
            ("sequence", "sequenceDiagram\nparticipant Client\nparticipant Server\nClient->>Server: Original request\nServer-->>Client: Original response", ["Client", "Server", "Original request", "Original response"]),
        ]
        records = []
        for name, source, labels in cases:
            for size in ["A4", "A5"]:
                result = page.evaluate(CHECK, {"source": source, "labels": labels, "size": size})
                assert result["fits"], result
                svg = result.pop("svg")
                target = output / f"request-{name}-{size}-{browser}.svg"
                target.write_text(svg)
                records.append({"case": name, "paperSize": size, **result, "svgSHA256": sha256(svg.encode()).hexdigest()})
        cancellation = page.evaluate(CANCEL)
        assert not errors, errors
        assert not network, network
        version = page.evaluate("Zugumi.version")
    receipt = {
        "kind": "request-isolation", "version": version, "passed": True,
        "coreSHA256": sha256(core.read_bytes()).hexdigest(),
        "environment": environment, "cases": records, "cancellation": cancellation,
        "pageErrors": errors, "externalRequests": network,
    }
    (output / f"request-isolation-{browser}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"browser": browser, "passed": len(records), "cancellation": cancellation, "pageErrors": len(errors)}))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--dist", type=Path, help="Optional separately built distribution directory")
    args = parser.parse_args()
    inspect(args.browser, args.output, args.strict_environment, args.dist)
