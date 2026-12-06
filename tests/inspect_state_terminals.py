"""Verify source-bound terminal compaction on final SVGs against RC33."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_state_refinements import STATE_EXTRA

RC33_CORE = "0b99a61b840257b20966d8cbe95cfe7ad238dcd9270113808a56eeaefdfd4598"


def input_identity(args):
    paths = {path.relative_to(ROOT).as_posix(): path for path in (ROOT / "src").rglob("*.ts")}
    for name in [
        "package.json", "bun.lock", "scripts/build.ts", "scripts/browser_env.py", "scripts/browser-lock.json",
        "tests/inspect_state_terminals.py", "tests/browser_state_terminals.ts", "tests/inspect_state_refinements.py",
        "tests/inspect_native_orientation.py", "tests/inspect_native_refinements.py",
        "fixtures/field-notes.mmd", "fixtures/state-identifier-fit-cases/state-fit-unbroken-lr.mmd",
        "comparison/vendor/mermaid-12.2.0.min.js",
    ]:
        paths[name] = ROOT / name
    paths["current/zugumi.js"] = args.dist / "zugumi.js"
    paths["previous/zugumi.js"] = args.previous_dist / "zugumi.js"
    return {name: sha256(path.read_bytes()).hexdigest() for name, path in sorted(paths.items())}


RENDER = r"""async ({source,paper='A5',fit='auto',padding,minFontSizePt,plannedScale=1,mode='view',allowOverflow=true}) => {
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode,allowOverflow,
  nativeOrientation:'preserve',paperFit:fit,minFontSizePt,
  paper:{...Zugumi.paperPreset(paper),plannedScale},availableFonts:['Noto Sans CJK JP'],
  ...(padding===undefined?{}:{appearance:{paddingPt:padding}})});
 if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics};
 document.body.innerHTML=r.svg;const svg=document.querySelector('svg'),root=svg.getScreenCTM().inverse();
 const norm=s=>s.replace(/\s/gu,''),box=e=>{
  const b=e.getBBox(),m=root.multiply(e.getScreenCTM()),a=new DOMPoint(b.x,b.y).matrixTransform(m),
    z=new DOMPoint(b.x+b.width,b.y+b.height).matrixTransform(m);
  return {x:a.x,y:a.y,width:z.x-a.x,height:z.y-a.y};
 };
 const nodes=[...svg.querySelectorAll('g.node')].map(n=>({text:norm(n.textContent||''),
  kind:n.querySelector('circle.state-start')?'initial':n.querySelector('rect.basic.label-container')?'state':'final',
  box:box(n),shapes:[...n.querySelectorAll('path,rect,circle,ellipse,polygon')].map(s=>({tag:s.localName,class:s.getAttribute('class')}))}));
 const owner=p=>{
  const ranked=nodes.map((n,i)=>({i,d:Math.hypot(Math.max(n.box.x-p.x,p.x-n.box.x-n.box.width,0),
   Math.max(n.box.y-p.y,p.y-n.box.y-n.box.height,0))})).sort((a,b)=>a.d-b.d);
  return ranked[0].d<3?nodes[ranked[0].i].text||nodes[ranked[0].i].kind:null;
 };
 const marker=p=>{
  const id=/url\(["']?#([^"')]+)["']?\)/u.exec(p.getAttribute('marker-end')||'')?.[1],m=id&&svg.querySelector(`[id="${CSS.escape(id)}"]`);
  return m?{refX:m.getAttribute('refX'),refY:m.getAttribute('refY'),orient:m.getAttribute('orient'),
   children:[...m.children].map(c=>({tag:c.localName,d:c.getAttribute('d')}))}:null;
 };
 const edges=[...svg.querySelectorAll('path[data-edge="true"]')].map(p=>{
  const m=root.multiply(p.getScreenCTM()),length=p.getTotalLength(),a=p.getPointAtLength(0).matrixTransform(m),b=p.getPointAtLength(length).matrixTransform(m),
   id=p.getAttribute('data-id'),label=[...svg.querySelectorAll('g.edgeLabel')].find(g=>g.querySelector('g.label')?.getAttribute('data-id')===id);
  return {from:owner(a),to:owner(b),caption:norm(label?.textContent||''),marker:marker(p),
   dash:getComputedStyle(p).strokeDasharray};
 }).sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
 const texts=[...svg.querySelectorAll('text')].filter(t=>t.textContent.trim()&&!t.closest('defs'));
 const smallestTextPt=Math.min(...texts.map(t=>{const m=root.multiply(t.getScreenCTM());return parseFloat(getComputedStyle(t).fontSize)*Math.min(Math.abs(m.a),Math.abs(m.d))*.75*plannedScale;}));
 const caption=[...svg.querySelectorAll('g.edgeLabel')].filter(g=>g.textContent.trim()).map(g=>({text:norm(g.textContent),box:box(g)}));
 return {ok:true,sourcePreserved:r.source===source,fits:r.fits,diagnostics:r.diagnostics,dimensions:r.placement.after,
  native:r.nativeLayout,smallestTextPt,nodes,edges,caption,applied:svg.getAttribute('data-zg-state-terminals')==='compact',
  labelRows:texts.map(t=>({text:norm(t.textContent),rows:[...t.querySelectorAll('tspan.row')].map(s=>s.textContent)})),svg:r.svg};
}"""

DIRECT = r"""({svg,source,control}) => {
 document.body.innerHTML=svg;const root=document.querySelector('svg'),first=root.querySelector('path[data-edge="true"]');
 const marker=root.querySelector('marker'),tip=marker.querySelector('path');
 if(control==='reversed-edge'){
  const length=first.getTotalLength(),a=first.getPointAtLength(0),b=first.getPointAtLength(length);
  first.setAttribute('d',`M${b.x},${b.y} L${a.x},${a.y}`);
 }
 if(control==='missing-marker')first.removeAttribute('marker-end');
 if(control==='unknown-marker')tip.setAttribute('d','M0,0 L10,0 L5,10 Z');
 if(control==='scaled-marker')marker.setAttribute('viewBox','0 0 40 28');
 if(control==='marker-transform')tip.setAttribute('transform','scale(2)');
 if(control==='thick-rule')first.style.strokeWidth='8px';
 if(control==='scaled-node')root.querySelector('g.node').setAttribute('transform','scale(2)');
 if(control==='clipped-node')root.querySelector('g.node').style.clipPath='inset(10px)';
 if(control==='ambiguous-source')source+='\nA --> B : repeated';
 if(control==='authored-style')source+='\nclassDef custom fill:#f00';
 if(control==='changed-caption')root.querySelector('g.edgeLabel text').textContent='unmatched';
 if(control==='rollback'){
  const original=root.setAttribute.bind(root);let pending=true;
  root.setAttribute=(name,value)=>{original(name,value);if(name==='viewBox'&&pending){pending=false;first.setAttribute('d','M0,0 L1,1');}};
 }
 const before=root.outerHTML;
 const applied=ZugumiStateTerminalProbe.apply(root,source,Zugumi.paperPreset(control==='wide-paper'?'A4':'A5'));
 const after=root.outerHTML;
 const again=ZugumiStateTerminalProbe.apply(root,source,Zugumi.paperPreset('A5'));
 return {applied,unchanged:before===after,idempotent:after===root.outerHTML,again,before,after};
}"""

REOPEN = r"""({svg,expected})=>{
 document.body.innerHTML=svg;const root=document.querySelector('svg'),norm=s=>s.replace(/\s/gu,'');
 const labels=[...root.querySelectorAll('text')].filter(t=>!t.closest('defs')&&t.textContent.trim()).map(t=>norm(t.textContent)).sort();
 const ids=new Set([...root.querySelectorAll('[id]')].map(e=>e.id));
 const broken=[...svg.matchAll(/url\(["']?#([^"')]+)["']?\)/gu)].map(m=>m[1]).filter(id=>!ids.has(id));
 const view=root.viewBox.baseVal,finite=[view.x,view.y,view.width,view.height].every(Number.isFinite)&&view.width>0&&view.height>0;
 return {textPreserved:JSON.stringify(labels)===JSON.stringify(expected.sort()),brokenReferences:broken,finiteViewport:finite};
}"""


def reopen_svg(page, output, row):
    result = page.evaluate(REOPEN, {"svg": (output / row["svgFile"]).read_text(), "expected": [label["text"] for label in row["labelRows"]]})
    assert result["textPreserved"] and result["finiteViewport"] and not result["brokenReferences"], (row["svgFile"], "saved SVG", result)
    row["reopened"] = result


def manuscripts():
    original = (ROOT / "fixtures/state-identifier-fit-cases/state-fit-unbroken-lr.mmd").read_text()
    return [
        {"id": "unbroken-lr", "source": original, "improved": True},
        {"id": "unbroken-rl", "source": original.replace("direction LR", "direction RL"), "improved": True},
        {"id": "unbroken-no-caption", "source": original.replace(" : accepted", ""), "unchanged": True, "controls": True},
        {"id": "authored-lines", "source": original.replace("AUTHENTICATIONSERVICEREGISTRATION", "AUTHENTICATION<br/>SERVICEREGISTRATION").replace("AUTHORIZATIONVALIDATIONSERVICE", "AUTHORIZATION<br/>VALIDATIONSERVICE"), "unchanged": True},
        {"id": "short-labels", "source": original.replace("AUTHENTICATIONSERVICEREGISTRATION", "Review").replace("AUTHORIZATIONVALIDATIONSERVICE", "Approved"), "unchanged": True},
        {"id": "branch-control", "source": original.replace("B --> [*]", "B --> [*]\nA --> C : rejected\nstate \"Rejected\" as C\nC --> [*]"), "unchanged": True},
        {"id": "style-control", "source": original + "\nclassDef custom fill:#f4f4f4\nclass A custom\n", "unchanged": True},
    ]


def save_svg(row, output, name):
    svg = row.pop("svg")
    path = output / "svg" / (name + ".svg")
    path.write_text(svg)
    row.update(svgFile="svg/" + path.name, svgSHA256=sha256(svg.encode()).hexdigest())
    return svg


def assert_semantics(before, after, key):
    assert after["ok"] and after["sourcePreserved"], (key, "source", after)
    assert after["edges"] == before["edges"], (key, "edge meanings", before["edges"], after["edges"])
    assert [n["text"] for n in after["nodes"]] == [n["text"] for n in before["nodes"]], (key, "state labels")
    assert [n["shapes"] for n in after["nodes"]] == [n["shapes"] for n in before["nodes"]], (key, "state shapes")
    assert after["smallestTextPt"] >= before["smallestTextPt"] - 0.01, (key, "physical type shrank")
    assert after["native"]["selectedDirection"] == before["native"]["selectedDirection"], (key, "authored direction")
    assert not before["fits"] or after["fits"], (key, "lost paper fit")


def run(args):
    if args.output.exists() or args.output.is_symlink():
        raise RuntimeError("Choose a fresh output directory; existing partial evidence is never overwritten.")
    identity = input_identity(args)
    if identity["previous/zugumi.js"] != RC33_CORE:
        raise RuntimeError("This comparison requires the exact final RC33 distribution.")
    args.output.mkdir(parents=True)
    write_json(args.output / "input-identity.json", identity)
    receipt = args.output / ("state-terminals-" + args.browser + ".json")
    (args.output / "svg").mkdir()
    records, fixed, authored_padding, floors, direct, proofs, errors = {}, {}, {}, {}, {}, {}, []
    corpus = manuscripts()
    baseline = None
    with tempfile.TemporaryDirectory(prefix="zugumi-state-terminals-") as tmp:
        probe = Path(tmp) / "probe.js"
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_state_terminals.ts"), "--target", "browser", "--outfile", str(probe)], check=True, capture_output=True)
        with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
            for phase, dist in [("before", args.previous_dist), ("after", args.dist)]:
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for case in corpus:
                        for paper in ("A4", "A5"):
                            key = case["id"] + "-" + paper
                            row = page.evaluate(RENDER, dict(source=case["source"], paper=paper))
                            assert row["ok"], (key, phase, row)
                            row.update(page.evaluate(STATE_EXTRA))
                            row["sourceSHA256"] = sha256(case["source"].encode()).hexdigest()
                            svg = save_svg(row, args.output, key + "-" + phase)
                            reopen_svg(page, args.output, row)
                            records.setdefault(key, {})[phase] = row
                            if case["id"] == "unbroken-lr" and paper == "A4" and phase == "before":
                                baseline = svg
                            if phase == "after":
                                old = records[key]["before"]
                                assert_semantics(old, row, key)
                                if case.get("improved") and paper == "A5":
                                    assert row["fits"] and not row["diagnostics"] and row["applied"], (key, "new A5 fit", row)
                                    assert row["smallestTextPt"] >= 8 - .01, (key, "type floor")
                                    assert row["native"]["readability"]["wordSplits"] == 0, (key, "split words")
                                    states = [n for n in row["nodes"] if n["kind"] == "state"]
                                    direction = row["native"]["selectedDirection"]
                                    assert (states[0]["box"]["x"] < states[1]["box"]["x"]) == (direction == "LR"), (key, "state order")
                                    for cap in row["caption"]:
                                        assert cap["box"]["y"] + cap["box"]["height"] < min(n["box"]["y"] for n in states) - 1, (key, "caption/node clearance")
                                    proof = page.evaluate(RENDER, dict(source=case["source"], paper=paper, mode="proof", allowOverflow=False))
                                    assert proof["ok"] and proof["fits"] and not proof["diagnostics"], (key, "strict proof", proof)
                                    save_svg(proof, args.output, key + "-proof")
                                    reopen_svg(page, args.output, proof)
                                    proofs[key] = proof
                                elif case.get("unchanged") or paper == "A4":
                                    assert old["geometry"] == row["geometry"], (key, "control geometry changed")
                                    assert old["labelRows"] == row["labelRows"], (key, "authored rows changed")
                            if case.get("improved"):
                                page.locator("svg").screenshot(path=args.output / (key + "-" + phase + ".png"))
                        if case.get("improved") or case.get("controls"):
                            for control, collection, settings in [
                                ("fixed", fixed, {"fit": "fixed"}),
                                ("padding", authored_padding, {"padding": 10}),
                            ]:
                                row = page.evaluate(RENDER, dict(source=case["source"], **settings))
                                assert row["ok"], (case["id"], control, phase, row)
                                row.update(page.evaluate(STATE_EXTRA))
                                save_svg(row, args.output, case["id"] + "-" + control + "-" + phase)
                                reopen_svg(page, args.output, row)
                                collection.setdefault(case["id"], {})[phase] = row
                                if phase == "after":
                                    old = collection[case["id"]]["before"]
                                    assert_semantics(old, row, case["id"] + "-" + control)
                                    assert old["geometry"] == row["geometry"] and not row["applied"], (case["id"], control, "changed")
                    if phase == "after":
                        for scale in (0.75, 1, 1.25):
                            for floor in (8, 10):
                                key = f"scale-{scale}-floor-{floor}"
                                row = page.evaluate(RENDER, dict(source=corpus[0]["source"], minFontSizePt=floor, plannedScale=scale))
                                assert row["ok"] and row["sourcePreserved"], (key, row)
                                assert row["smallestTextPt"] >= floor - .01, (key, "custom floor", row["smallestTextPt"])
                                save_svg(row, args.output, key)
                                reopen_svg(page, args.output, row)
                                floors[key] = row
            with clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page:
                page.add_script_tag(url=probe.as_uri())
                page.on("pageerror", lambda error: errors.append(str(error)))
                for control in ["available", "wide-paper", "reversed-edge", "missing-marker", "unknown-marker", "scaled-marker", "marker-transform", "thick-rule", "scaled-node", "clipped-node", "ambiguous-source", "authored-style", "changed-caption", "rollback"]:
                    row = page.evaluate(DIRECT, dict(svg=baseline, source=corpus[0]["source"], control=control))
                    if control == "available":
                        assert row["applied"] and not row["unchanged"] and row["idempotent"], (control, row)
                    else:
                        assert not row["applied"] and row["unchanged"], (control, row)
                    for phase in ("before", "after"):
                        saved = {"svg": row.pop(phase)}
                        save_svg(saved, args.output, "control-" + control + "-" + phase)
                        row[phase] = saved
                    direct[control] = row
            assert not errors and not network, (errors, network)
        if identity != input_identity(args):
            raise RuntimeError("A source, helper, fixture or bundle changed during the comparison; start a fresh run.")
        report = {
            "environment": env,
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "beforeSHA256": sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest(),
            "producerSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "inputSHA256": identity,
            "probeSHA256": sha256(probe.read_bytes()).hexdigest(),
            "moduleSHA256": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in ["src/native-state-terminals.ts", "src/native-state-geometry.ts", "src/standard-diagram.ts"]},
            "cases": records,
            "fixed": fixed,
            "authoredPadding": authored_padding,
            "customFloors": floors,
            "directControls": direct,
            "strictProofs": proofs,
            "externalRequests": network,
            "pageErrors": errors,
            "physicalPrinterChecked": False,
            "macOSWKWebViewChecked": False,
        }
        write_json(receipt, report)
    print(json.dumps({"browser": args.browser, "beforeAfter": len(records), "fixed": len(fixed), "padding": len(authored_padding), "customFloors": len(floors), "directControls": len(direct)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
