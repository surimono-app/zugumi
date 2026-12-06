"""Check class reflow with exact authored heading rows against an immutable build."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer
from inspect_class_reflow import MEASURE, MULTIPLICITY, STYLE, flatten_styles


# Keep the established final-SVG, relationship and section measurements. The
# optional appearance input exercises the host's explicit padding control.
assert MEASURE.count("async ({source,paper,fixed})=>{") == 1
assert MEASURE.count("availableFonts:['Noto Sans CJK JP']") == 1
assert MEASURE.count("if(!r.ok)throw Error(JSON.stringify(r.diagnostics));") == 1
MEASURE_WITH_PADDING = MEASURE.replace(
    "async ({source,paper,fixed})=>{", "async ({source,paper,fixed,paddingPt})=>{"
).replace(
    "availableFonts:['Noto Sans CJK JP']",
    "availableFonts:['Noto Sans CJK JP'],...(paddingPt === undefined ? {} : {appearance:{paddingPt}})",
).replace(
    "if(!r.ok)throw Error(JSON.stringify(r.diagnostics));",
    "if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics};",
)
CHECK = "async input => { const row = await (" + MEASURE_WITH_PADDING + r""")(input);
  if (row.ok === false) return row;
  row.ok = true;
  const svg = document.querySelector('svg');
  row.sections = [...svg.querySelectorAll('g.node')].map(node=>({
    title:node.querySelector('.label-group text')?.textContent,
    annotations:[...node.querySelectorAll('.annotation-group text')].map(text=>text.textContent),
    members:[...node.querySelectorAll('.members-group text')].map(text=>text.textContent),
    methods:[...node.querySelectorAll('.methods-group text')].map(text=>text.textContent),
  })).sort((a,b)=>a.title.localeCompare(b.title));
  const attributes = element => [...element.attributes].map(a=>[a.name,a.value]).sort((a,b)=>a[0].localeCompare(b[0]));
  row.authoredHeaders = [...svg.querySelectorAll('g.node .label-group text')]
    .filter(text=>input.rows.some(rows=>rows.join('') === text.textContent))
    .map(text=>({
      text:text.textContent,
      attributes:attributes(text),
      rows:[...text.children].map(span=>({
        text:span.textContent, attributes:attributes(span),
        bounds:{x:span.getBBox().x,y:span.getBBox().y,width:span.getBBox().width,height:span.getBBox().height},
        leaves:[...span.querySelectorAll('tspan:not(:has(tspan))')].map(leaf=>{
          const style=getComputedStyle(leaf);
          return {text:leaf.textContent,attributes:attributes(leaf),font:style.fontFamily,size:style.fontSize,
            weight:style.fontWeight,italic:style.fontStyle,decoration:style.textDecorationLine,fill:style.fill,stroke:style.stroke};
        }),
      })),
    })).sort((a,b)=>a.text.localeCompare(b.text));
  return row;
}"""

DIRECT = r"""async ({source,svg:originalSvg}) => {
  const paper = Zugumi.paperPreset('A4');
  const cases=[], failures=[];
  function run(name, {input=source, edit, accepted=false, lateFailure=false}={}) {
    document.body.innerHTML=originalSvg;
    const svg=document.querySelector('svg');
    const heading=()=>[...svg.querySelectorAll('.label-group text')].find(text=>text.textContent==='AccessRequest');
    if (!heading() || heading().children.length !== 2) throw Error('The direct fixture has no authored two-row heading');
    if (edit) edit(svg,heading());
    const before=svg.outerHTML, title=heading().outerHTML;
    const texts=[...svg.querySelectorAll('text')].map(text=>text.textContent).sort();
    const originalBBox=SVGGraphicsElement.prototype.getBBox;
    let fired=false, changed=false, thrown=null;
    if (lateFailure) SVGGraphicsElement.prototype.getBBox=function(...args) {
      if (svg.querySelector('[data-zg-class-reflow]')) {
        fired=true;
        throw Error('Injected measurement failure after the first class was changed');
      }
      return originalBBox.apply(this,args);
    };
    try {
      changed=ClassAuthoredTitleProbe.reflowClassChain(svg,paper,input === null ? undefined : input);
    } catch (error) { thrown=String(error); }
    finally { SVGGraphicsElement.prototype.getBBox=originalBBox; }
    const unchanged=svg.outerHTML===before;
    const titlePreserved=heading()?.outerHTML===title;
    const textPreserved=JSON.stringify([...svg.querySelectorAll('text')].map(text=>text.textContent).sort())===JSON.stringify(texts);
    const pass=thrown===null && changed===accepted && (accepted ? titlePreserved && textPreserved : unchanged) && (!lateFailure || fired);
    if (!pass) failures.push(name);
    cases.push({name,passed:pass,changed,unchanged,titlePreserved,textPreserved,injectedFailure:fired,thrown});
  }
  run('known-authored-heading',{accepted:true});
  run('painted-authored-heading',{accepted:true,edit(_svg,title){
    for (const leaf of title.querySelectorAll('tspan:not(:has(tspan))')) {
      leaf.style.fontStyle='italic';leaf.style.textDecorationLine='underline';leaf.style.fill='#123456';
    }
  }});
  run('missing-source',{input:null});
  run('mismatched-source',{input:source.replace('Access<br/>Request','Different<br/>Heading')});
  run('wrong-class-alias',{input:source.replace('class AccessRequest[','class PolicyDecision[')});
  run('blank-source-row',{input:source.replace('Access<br/>Request','Access<br/><br/>Request')});
  run('duplicate-source-title',{input:source+'\nclass PermissionPolicy["Access<br/>Request"]\n'});
  run('oversized-source',{input:source+'\n%% '+'.'.repeat(8192)});
  run('nested-svg-row',{edit(_svg,title){
    const leaf=title.querySelector('tspan > tspan'), child=leaf.cloneNode(true);
    leaf.replaceChildren(child);
  }});
  run('late-measurement-rollback',{lateFailure:true});
  return {passed:failures.length===0,cases,failures};
}"""


def cases(target_only=False):
    directory = ROOT / "fixtures/rc30-class-cases"
    source = (directory / "authored-chain.mmd").read_text()
    result = {
        "authored-lr": {"source": source, "rows": [["Access", "Request"]], "improve": True},
    }
    if target_only:
        return result
    result.update({
        "authored-rl": {"source": source.replace("direction LR", "direction RL"), "rows": [["Access", "Request"]], "improve": True},
        "authored-japanese": {"source": (directory / "japanese-chain.mmd").read_text(), "rows": [["利用者", "要求"]], "improve": True},
        "authored-long-members": {"source": (directory / "long-authored-chain.mmd").read_text(), "rows": [["Order", "Application"]]},
        "authored-modifiers": {"source": STYLE + '\nclass OrderRepository["Order<br/>Repository"]\n', "rows": [["Order", "Repository"]]},
        "authored-cardinality": {"source": MULTIPLICITY + '\nclass PurchaseDocument["Purchase<br/>Document"]\n', "rows": [["Purchase", "Document"]]},
        "plain-control": {"source": (directory / "plain-chain.mmd").read_text(), "rows": [], "unchanged": True},
        "fixed-control": {"source": source, "rows": [["Access", "Request"]], "fixed": True, "unchanged": True},
        "padding-control": {"source": source, "rows": [["Access", "Request"]], "paddingPt": 10, "unchanged": True},
        "blank-row-control": {
            "source": source.replace("Access<br/>Request", "Access<br/><br/>Request"),
            "rows": [], "unchanged": True,
            "upstreamRenderError": "svg element not in render tree",
        },
        "markup-control": {"source": source.replace("Access<br/>Request", "**Access**<br/>Request"), "rows": [], "unchanged": True},
        "duplicate-title-control": {"source": source + '\nclass PermissionPolicy["Access<br/>Request"]\n', "rows": [], "unchanged": True},
        "branch-control": {"source": source + '\nAccessRequest --> PolicyDecision : bypass\n', "rows": [["Access", "Request"]], "unchanged": True},
    })
    return result


def validate(name, paper, spec, before, after):
    failures = []

    def require(value, message):
        if not value:
            failures.append(f"{name}-{paper}: {message}")

    require(before["sourcePreserved"] and after["sourcePreserved"], "the input manuscript changed")
    if not before["ok"] or not after["ok"]:
        require(before["ok"] == after["ok"], "a preserved rejection changed its result")
        require(not spec.get("improve"), "the target fixture was rejected")
        # Linux WebKit cannot draw the pinned Mermaid's blank heading row.
        # RC30 correctly identifies that unchanged runtime failure as an engine
        # error; only this exact, observed transition is permitted here.
        message = spec.get("upstreamRenderError")
        if message and before["diagnostics"] == [{"code": "syntax-error", "path": "source", "message": message, "engine": "print"}]:
            require(after["diagnostics"] == [{"code": "engine-error", "path": "engine", "message": message, "engine": "print"}], "the known renderer failure was not correctly classified")
        else:
            require(before["diagnostics"] == after["diagnostics"], "a preserved rejection changed diagnostics")
        return failures
    require(after["text"] == before["text"], "semantic labels changed")
    require(after["rawText"] == before["rawText"], "exact displayed characters changed")
    require(after["edges"] == before["edges"], "relationship endpoints, directions or markers changed")
    require(after["cardinality"] == before["cardinality"], "cardinality endpoint changed")
    require(
        sorted((node["name"], node["members"], node["methods"]) for node in after["nodes"])
        == sorted((node["name"], node["members"], node["methods"]) for node in before["nodes"]),
        "class members or methods changed sections",
    )
    require(after["declaredModifiers"] == before["declaredModifiers"], "authored modifiers changed")
    require(after["sections"] == before["sections"], "class text changed its annotation, attribute or method section")
    require(flatten_styles(after) == flatten_styles(before, True), "painted member or method styles changed")
    def heading_signature(value):
        if isinstance(value, list):
            return [heading_signature(item) for item in value]
        if isinstance(value, dict):
            # The accepted diagram may no longer need RC29's whole-SVG shrink.
            # Keep every authored baseline attribute and painted span; omit
            # only that reported scale and scale-dependent raster bounds.
            return {
                key: ([pair for pair in item if pair[0] != "data-zg-native-scale"] if key == "attributes" else heading_signature(item))
                for key, item in value.items() if key != "bounds"
            }
        return value

    require(heading_signature(after["authoredHeaders"]) == heading_signature(before["authoredHeaders"]), "authored heading rows, baselines or paint changed")
    for rows in spec["rows"]:
        found = [heading for heading in after["authoredHeaders"] if heading["text"] == "".join(rows)]
        require(len(found) == 1 and [row["text"] for row in found[0]["rows"]] == rows, "authored rows were not retained exactly")
    require(not after["nodeOverlaps"], "class boxes overlap")
    require(not any(node["intrusion"] for node in after["nodes"]), "class text crosses a section or box")
    require(after["native"]["overlappingLabels"] == 0, "class labels overlap")
    require(after["native"]["outsideLabels"] == 0, "class labels extend outside the diagram")
    require(not before["fits"] or after["fits"], "a fitting control regressed")
    require(after["native"]["smallestTextPt"] >= before["native"]["smallestTextPt"] - 0.001, "the minimum physical font size decreased")
    if spec.get("improve"):
        require(after["fits"], "authored heading still prevents page fit")
        require(after["native"]["smallestTextPt"] >= 9 - 0.001, "authored heading still forces sub-theme text")
        require(all(node["modified"] for node in after["nodes"]), "the authored-heading reflow was not exercised")
        require(after["dimensions"]["widthPt"] < before["dimensions"]["widthPt"] - 1, "the class chain width did not improve")
    if spec.get("unchanged"):
        for key in ["dimensions", "nodes", "native", "authoredHeaders"]:
            require(after[key] == before[key], f"the preserved control changed {key}")
    return failures


def run(args):
    if args.output.exists():
        raise ValueError("Use a new output directory to retain previous evidence")
    args.output.mkdir(parents=True)
    selected = cases(args.target_only)
    records = {}
    versions = {}
    failures = []
    page_errors = []
    direct = None
    builds = [("before", args.previous_dist), ("after", args.dist)]
    hashes = {name: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for name, dist in builds}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for version, dist in builds:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.set_viewport_size({"width": 1200, "height": 700})
                versions[version] = page.evaluate("Zugumi.version")
                for name, spec in selected.items():
                    for paper in ["A4", "A5"]:
                        row = page.evaluate(CHECK, {"paper": paper, "fixed": False, **spec})
                        svg = row.pop("svg", None)
                        row.pop("originalSvg", None)
                        if svg is not None:
                            file = f"{name}-{paper}-{version}-{args.browser}.svg"
                            (args.output / file).write_text(svg)
                            row.update(svg=file, svgSHA256=sha256(svg.encode()).hexdigest())
                        records.setdefault(f"{name}-{paper}", {"source": spec["source"], "sourceSHA256": sha256(spec["source"].encode()).hexdigest()})[version] = row
                        if version == "after":
                            failures.extend(validate(name, paper, spec, records[f"{name}-{paper}"]["before"], row))
                            if spec.get("improve") and svg is not None:
                                page.locator("svg").screenshot(path=str(args.output / f"{name}-{paper}-{args.browser}.png"))
                if version == "after" and not args.target_only:
                    with tempfile.TemporaryDirectory(prefix="zugumi-class-title-probe-") as temporary:
                        bundle = Path(temporary) / "class-titles.js"
                        subprocess.run(["bun", "build", str(ROOT / "tests/browser_class_authored_titles.ts"), "--target=browser", "--format=iife", "--outfile", str(bundle)], check=True, capture_output=True, text=True, cwd=ROOT)
                        page.add_script_tag(url=bundle.as_uri())
                        direct_source = selected["authored-lr"]["source"]
                        original = page.evaluate(MEASURE, {"source": direct_source, "paper": "A4", "fixed": True})["originalSvg"]
                        direct = page.evaluate(DIRECT, {"source": direct_source, "svg": original})
                        direct_file = f"direct-provider-{args.browser}.svg"
                        (args.output / direct_file).write_text(original)
                        direct["source"] = direct_source
                        direct["sourceSHA256"] = sha256(direct_source.encode()).hexdigest()
                        direct["svg"] = direct_file
                        direct["svgSHA256"] = sha256(original.encode()).hexdigest()
                        direct["probeSHA256"] = sha256(bundle.read_bytes()).hexdigest()
                        direct["probeSourceSHA256"] = sha256((ROOT / "tests/browser_class_authored_titles.ts").read_bytes()).hexdigest()
                        failures.extend(f"direct: {name}" for name in direct["failures"])
        if network:
            failures.append("Unexpected external browser requests")
        if page_errors:
            failures.append("Unexpected browser page errors")
    for name, dist in builds:
        if hashes[name] != sha256((dist / "zugumi.js").read_bytes()).hexdigest():
            failures.append(f"The {name} bundle changed during inspection")
    inherited = []
    for name, spec in selected.items():
        message = spec.get("upstreamRenderError")
        if not message:
            continue
        for paper in ["A4", "A5"]:
            case = records[f"{name}-{paper}"]
            before, after = case["before"], case["after"]
            if not before["ok"] and not after["ok"] and all(
                len(row["diagnostics"]) == 1 and row["diagnostics"][0]["message"] == message
                for row in [before, after]
            ):
                inherited.append({
                    "case": f"{name}-{paper}", "sourceSHA256": case["sourceSHA256"],
                    "status": "inherited-upstream-refusal", "fixed": False,
                    "note": "The pinned Mermaid renderer still refuses this source in this browser; only the diagnostic classification is corrected.",
                    "sourcePreserved": before["sourcePreserved"] and after["sourcePreserved"],
                    "beforeDiagnostic": before["diagnostics"][0], "afterDiagnostic": after["diagnostics"][0],
                })
    receipt = {
        "kind": "class-authored-titles", "passed": not failures,
        "versions": versions,
        "coreSHA256": hashes["after"], "previousSHA256": hashes["before"],
        "environment": environment, "cases": records, "failures": failures,
        "direct": direct,
        "inheritedUpstreamRefusals": inherited,
        "pageErrors": page_errors, "externalRequests": network,
    }
    (args.output / f"class-authored-titles-{args.browser}.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"browser": args.browser, "cases": len(records), "passed": not failures, "failures": failures}))
    if failures:
        raise SystemExit(1)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-only", action="store_true")
    run(parser.parse_args())
