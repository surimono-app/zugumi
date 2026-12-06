"""Verify native provider failures can use an explicitly allowed view fallback."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer


CHECK = r"""async ({stage, paper, expectFixed}) => {
  const source = 'sequenceDiagram\nparticipant Client\nparticipant Server\nClient->>Server: Original request\nServer-->>Client: Original response';
  const options = {
    source, engine:'print', mode:'view', fallbacks:['mermaid'],
    availableFonts:['Noto Sans CJK JP'], paper:Zugumi.paperPreset(paper),
    allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt'],
  };
  let injected = false, parsed = 0, rendered = 0;
  const provider = {
    ...mermaid,
    initialize(config) {
      if (stage === 'initialize' && !injected) {
        injected = true;
        throw Error('Injected provider initialization failure');
      }
      return mermaid.initialize(config);
    },
    async parse(value) { parsed++; return mermaid.parse(value); },
    async render(...args) {
      if (stage === 'render' && !injected) {
        injected = true;
        throw Error('Injected provider drawing failure');
      }
      const result = await mermaid.render(...args);
      rendered++;
      return result;
    },
  };
  const result = await Zugumi.renderDiagram({...options, mermaid:provider});
  if (result.source !== source || !injected) throw Error('The source or injected failure was lost');
  const codes = result.diagnostics.map(issue=>issue.code);
  if (!expectFixed) {
    if (result.ok || !codes.includes('syntax-error') || rendered !== 0)
      throw Error('The unchanged baseline did not reproduce the native classification defect');
    return {source, sourcePreserved:true, ok:false, diagnostics:result.diagnostics, parsed, rendered};
  }
  if (!result.ok || !result.fits || result.engine !== 'mermaid' || result.requestedEngine !== 'print' ||
      !codes.includes('engine-error') || !codes.includes('engine-substituted') || codes.includes('syntax-error'))
    throw Error('An allowed native fallback failed: '+JSON.stringify(result.diagnostics));
  const control = await Zugumi.renderDiagram({...options, mermaid, engine:'mermaid', fallbacks:[]});
  if (!control.ok) throw Error('The unmodified provider control failed: '+JSON.stringify(control.diagnostics));
  const inspect = value => {
    const doc = new DOMParser().parseFromString(value.svg, 'image/svg+xml');
    if (doc.querySelector('parsererror,script,foreignObject')) throw Error('Invalid static output');
    return {
      text:[...doc.querySelectorAll('text')].map(node=>node.textContent),
      messages:doc.querySelectorAll('.messageLine0,.messageLine1').length,
      actors:doc.querySelectorAll('g.actor').length,
      arrows:doc.querySelectorAll('[marker-end],[marker-start]').length,
    };
  };
  const actual = inspect(result), expected = inspect(control);
  if (JSON.stringify(actual) !== JSON.stringify(expected) || actual.messages !== 2 ||
      !['Original request','Original response'].every(label=>actual.text.includes(label)))
    throw Error('The fallback changed native labels or connections');
  if (JSON.stringify(result.placement.after) !== JSON.stringify(control.placement.after))
    throw Error('The fallback changed physical output from its direct engine control');
  const proof = await Zugumi.renderDiagram({
    ...options, mode:'proof', mermaid:{...mermaid, initialize(){throw Error('Proof provider unavailable');}},
  });
  if (proof.ok || proof.diagnostics.some(issue=>issue.engine !== 'print') ||
      !proof.diagnostics.some(issue=>issue.code === 'engine-error'))
    throw Error('Proof mode unexpectedly substituted the failed provider');
  return {
    source, sourcePreserved:true, ok:true, engine:result.engine, requestedEngine:result.requestedEngine,
    fits:result.fits, diagnostics:result.diagnostics, parsed, rendered,
    semanticControl:actual, physicalControl:result.placement.after, proofRetainedEngine:true, svg:result.svg,
  };
}"""


def inspect(browser, output, dist, previous_dist=None, strict=False):
    if output.exists():
        raise ValueError("Use a new output directory to retain previous receipts")
    output.mkdir(parents=True)
    records = []
    errors = []
    core = dist / "zugumi.js"
    hashes = {"current": sha256(core.read_bytes()).hexdigest()}
    builds = [("current", dist)]
    if previous_dist:
        builds.insert(0, ("previous", previous_dist))
        hashes["previous"] = sha256((previous_dist / "zugumi.js").read_bytes()).hexdigest()
    with browser_session(engine=browser, strict=strict) as (context, environment, network):
        for name, build in builds:
            with clean_consumer(context, dist=build, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                version = page.evaluate("Zugumi.version")
                for stage in ["initialize", "render"]:
                    for paper in ["A4", "A5"]:
                        row = page.evaluate(CHECK, {"stage": stage, "paper": paper, "expectFixed": name == "current"})
                        svg = row.pop("svg", None)
                        if svg is not None:
                            file = f"provider-{stage}-{paper}-{browser}.svg"
                            (output / file).write_text(svg)
                            row.update(svg=file, svgSHA256=sha256(svg.encode()).hexdigest())
                        records.append({"build": name, "version": version, "stage": stage, "paperSize": paper, **row})
        assert not errors, errors
        assert not network, network
    for name, build in builds:
        assert hashes[name] == sha256((build / "zugumi.js").read_bytes()).hexdigest(), "A tested bundle changed"
    receipt = {
        "kind": "native-provider-errors", "passed": True, "coreSHA256": hashes["current"],
        "previousSHA256": hashes.get("previous"), "environment": environment,
        "cases": records, "pageErrors": errors, "externalRequests": network,
    }
    (output / f"native-provider-errors-{browser}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"browser": browser, "passed": True, "cases": len(records), "coreSHA256": hashes["current"]}))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path)
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    inspect(args.browser, args.output, args.dist, args.previous_dist, args.strict_environment)
