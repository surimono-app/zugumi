"""Capture paired public requests and reopen each returned SVG as its own document."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import paper_export_receipts as receipts
from paper_export_receipts import check, digest


SEED = """(() => {
  let n = 184463;
  Math.random = () => {
    n ^= n << 13; n ^= n >>> 17; n ^= n << 5;
    return (n >>> 0) / 4294967296;
  };
})()"""

RENDER = """async ({source, options, paper, scale, differences}) => {
  const api=globalThis.Zugumi;
  const provider=globalThis.mermaid;
  const calls=[];
  const mermaid={...provider, async render(id, input, ...args) {
    const call={input};
    calls.push(call);
    const output=await provider.render(id, input, ...args);
    call.svg=output.svg;
    return output;
  }};
  const sheet=api.paperPreset(paper, 15, scale);
  const result=await api.renderDiagram({...options, source, paper:sheet, mermaid,
    theme:api.builtinThemes[options.theme], allowThemeDifferences:differences});
  return {version:api.version, calls, result, paper:sheet, options,
    clock:new Date().toISOString(), offsetMinutes:new Date().getTimezoneOffset()};
}"""

REOPEN = """async () => {
  await document.fonts.ready;
  const svg=document.documentElement;
  if (document.contentType!=="image/svg+xml" || svg.localName!=="svg" || svg.querySelector("parsererror"))
    throw Error("Not a standalone SVG");
  const inverted=svg.getScreenCTM().inverse();
  const markers=[...svg.querySelectorAll("rect.milestone")].map(node=>{
    const m=inverted.multiply(node.getScreenCTM());
    const {x,y,width,height}=node.getBBox();
    const center=new DOMPoint(x+width/2, y+height/2).matrixTransform(m);
    const s=getComputedStyle(node);
    return {id:node.id, center:[center.x,center.y], stroke:s.stroke, fill:s.fill,
            matrix:[m.a,m.b,m.c,m.d,m.e,m.f]};
  });
  return {markers, text:[...svg.querySelectorAll("text")].map(el=>el.textContent)};
}"""


def observe(context, dist, core, folder, case, errors):
    from browser_env import clean_consumer, DIFFERENCES

    folder.mkdir(parents=True)
    with clean_consumer(context, dist=dist, with_beautiful=False) as page:
        page.on("pageerror", lambda error: errors.append(str(error)))
        row = page.evaluate(RENDER, {**case, "differences": DIFFERENCES})
    call, = row.pop("calls")
    row["providerSource"] = call["input"]
    row["coreSHA256"] = core
    row["files"] = {}

    def save(name, raw):
        (folder / name).write_bytes(raw)
        row["files"][name] = digest(raw)

    save("provider.svg", call["svg"].encode())
    save("diagram.svg", row["result"].pop("svg").encode())
    with context.new_page() as page:
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((folder / "diagram.svg").as_uri())
        row["reopened"] = page.evaluate(REOPEN)
        save("reopened.png", page.locator("svg").first.screenshot())
    return row


def run(module, args):
    from browser_env import browser_session

    engine = args.browser
    output = args.output.absolute()
    stage = module.build_stage({"previous": args.previous_dist}, output.parent, engine)
    check(output.name == stage.name and not output.is_relative_to(ROOT), "Wrong output location")
    check(args.dist.resolve() == ROOT / "dist", "Expected current build")
    output.mkdir(parents=True, exist_ok=True)
    check(not any(output.iterdir()), "Expected empty output directory")
    ids = {"baseline-previous/zugumi.js": digest((args.previous_dist / "zugumi.js").read_bytes()),
           "dist/zugumi.js": digest((args.dist / "zugumi.js").read_bytes()),
           "dist/index.js": digest((args.dist / "index.js").read_bytes()),
           receipts.PROVIDER: digest((ROOT / receipts.PROVIDER).read_bytes())}
    check(ids["baseline-previous/zugumi.js"] == receipts.PREVIOUS_CORE, "Wrong RC42 core")
    data = dict(family=module.FAMILY, strictEnvironment=True, failures=[], pageErrors=[],
                baselineVersion=receipts.PREVIOUS, baselineCoreSHA256=receipts.PREVIOUS_CORE,
                version=receipts.VERSION, coreSHA256=ids["dist/zugumi.js"], moduleSHA256=ids["dist/index.js"],
                providerSHA256=ids[receipts.PROVIDER], cases={}, passed=False)
    os.environ["TZ"] = "UTC"
    path = output.parent / stage.artifact

    def save():
        path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")

    try:
        with browser_session(engine=engine, strict=True) as (context, metadata, network):
            data.update(environment=metadata, externalRequests=network)
            context.clock.set_fixed_time(datetime(2026, 12, 18, tzinfo=timezone.utc))
            context.add_init_script(SEED)
            for key, case in module.cases().items():
                pair = data["cases"][key] = {}
                for side, dist, ident in (("before", args.previous_dist, "baseline-previous/zugumi.js"),
                                          ("after", args.dist, "dist/zugumi.js")):
                    pair[side] = observe(context, dist, ids[ident], output / key / side, case, data["pageErrors"])
        data["passed"] = True
        save()
        module.read_stage(stage, output.parent, ids, dict(role="previous-release", version=receipts.PREVIOUS,
                          coreSHA256=receipts.PREVIOUS_CORE), receipts.VERSION, {})
    except Exception as exc:
        data["passed"] = False
        data["failures"].append(str(exc))
        save()
        raise


def main(module):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    for arg in ("previous-dist", "dist", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    run(module, parser.parse_args())
