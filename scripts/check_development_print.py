"""Measure the printed public API output for every development manuscript, including saved SVG geometry."""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from browser_env import ROOT, browser_session, clean_consumer, write_json


def apply_release_overrides(rows, *, root=None, version=None):
    """Update current expectations without changing historical manifests or sources."""
    root = ROOT if root is None else Path(root)
    version = version or json.loads((root / "package.json").read_text())["version"]
    match = re.fullmatch(r"\d+\.\d+\.\d+-rc\.(\d+)", version)
    path = root / "fixtures/release-overrides" / ("rc" + match[1] + ".json") if match else None
    result = deepcopy(rows)
    if path is None or not path.exists():
        return result
    overlay = json.loads(path.read_text())
    if overlay.get("schemaVersion") != 1 or overlay.get("version") != version or not isinstance(overlay.get("cases"), dict):
        raise ValueError("Release metadata must identify the current package version")
    by_id = {row["id"]: row for row in result}
    for identifier, values in overlay["cases"].items():
        if identifier not in by_id or not isinstance(values, dict) or set(values) - {"caption", "expectedWarnings", "expectedDiagnostics", "allowPaperOverflow"}:
            raise ValueError("Release metadata may change only known manuscript expectations: " + identifier)
        if "caption" in values and not isinstance(values["caption"], str):
            raise ValueError("Release captions must be strings")
        if "allowPaperOverflow" in values and (not isinstance(values["allowPaperOverflow"], list) or any(paper not in ("A4", "A5") for paper in values["allowPaperOverflow"])):
            raise ValueError("Release overflow expectations must name A4 or A5")
        for field in ("expectedWarnings", "expectedDiagnostics"):
            diagnostics = values.get(field, {})
            if not isinstance(diagnostics, dict) or any(paper not in ("A4", "A5") or not isinstance(codes, list) or any(not isinstance(code, str) for code in codes) for paper, codes in diagnostics.items()):
                raise ValueError("Release diagnostic expectations must contain paper-specific code lists")
        by_id[identifier].update(deepcopy(values))
    return result


def documents():
    result = []
    for folder in ("system-design", "development-formats", "architecture-levels", "quality-cases", "paper-cases", "readability-cases", "chart-cases", "routing-readability-cases", "japanese-wrap-cases", "self-loop-cases", "native-refinement-cases", "state-refinement-cases", "er-refinement-cases", "sequence-refinement-cases", "c4-refinement-cases", "state-typography-cases", "sequence-typography-cases", "state-identifier-fit-cases", "sequence-caption-cases", "state-marker-clearance-cases", "er-paper-fit-cases", "sequence-clearance-cases", "er-visibility-cases", "er-spacing-cases", "sequence-identifier-cases", "sequence-lane-cases", "sequence-height-cases", "sequence-recovery-cases", "sequence-message-cases", "sequence-self-cases"):
        directory = ROOT / "fixtures" / folder
        manifest = directory / "manifest.json"
        if folder == "chart-cases" and not manifest.exists():
            continue
        for row in json.loads(manifest.read_text())["cases"]:
            result.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "type": row["type"],
                    "caption": row.get("purpose", row.get("caption")),
                    "anchors": row.get("anchors", row.get("labels")),
                    "expectedDiagnostics": row.get("expectedDiagnostics", {}),
                    "allowPaperOverflow": row.get("allowPaperOverflow", []),
                    "expectedWarnings": row.get("expectedWarnings", {}),
                    "path": (directory / (row["id"] + ".mmd"))
                    .relative_to(ROOT)
                    .as_posix(),
                }
            )
    return apply_release_overrides(result)


RENDER = """async a => {
  const req = {source:a.source, engine:'print', theme:Zugumi.builtinThemes[a.theme],
    paper:Zugumi.paperPreset(a.paper), paperFit:'auto', mode:a.mode, mermaid,
    allowFontFallback:true, allowOverflow:a.mode==='view',
    allowThemeDifferences:['groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt']};
  const start = performance.now();
  const r = await Zugumi.renderDiagram(req);
  const timeMs = Math.round(performance.now() - start);
  const diagnostics = r.diagnostics.map(d=>({code:d.code,path:d.path,message:d.message}));
  if(!r.ok) return {ok:false,timeMs,diagnostics,sourcePreserved:r.source===a.source};
  const xml = new DOMParser().parseFromString(r.svg,'image/svg+xml');
  if(xml.querySelector('parsererror,foreignObject,script')) throw Error('Expected a static vector graphic');
  const root=document.importNode(xml.documentElement,true);
  const tray=document.createElement('div');
  tray.style.cssText='position:absolute;left:0;top:0;width:max-content;line-height:1';
  document.body.append(tray);tray.append(root);
  try {
    await document.fonts.ready;
    const frame=root.getBoundingClientRect();
    const nodes=[...root.querySelectorAll('text,tspan')].filter(n=>
      [...n.childNodes].some(c=>c.nodeType===3&&c.data.trim()) && n.getBBox().width>0
      && getComputedStyle(n).visibility!=='hidden' && getComputedStyle(n).display!=='none');
    const labels=[...root.querySelectorAll('text')].filter(n=>!n.closest('defs') && n.getBBox().width>0
      && getComputedStyle(n).visibility!=='hidden' && getComputedStyle(n).display!=='none')
      .map(n=>n.textContent.trim()).filter(Boolean);
    const pt=n=>{const m=n.getScreenCTM();return parseFloat(getComputedStyle(n).fontSize)*Math.hypot(m.c,m.d)*.75};
    const outside=nodes.filter(n=>{const b=n.getBoundingClientRect();return Math.max(frame.left-b.left,b.right-frame.right,frame.top-b.top,b.bottom-frame.bottom)>1.0}).map(n=>n.textContent.trim());
    const shapeCount=root.querySelectorAll('path,rect,polygon,polyline,line,circle,ellipse').length;
    const clean=s=>s.replace(/\\s+/gu,'');
    const visible=clean(labels.join(''));
    const missing=a.anchors.filter(x=>!visible.includes(clean(x)));
    const ids=new Set([...root.querySelectorAll('[id]')].map(n=>n.id));ids.add(root.id);
    const broken=[];
    for(const el of root.querySelectorAll('*')) for(const attr of el.attributes) {
      for(const match of attr.value.matchAll(/url\\(\\s*['"]?#([^)'"]+)['"]?\\s*\\)/g)) if(!ids.has(match[1]))broken.push(match[1]);
    }
    const min=nodes.length?Math.min(...nodes.map(pt)):0;
    return {ok:true,timeMs,diagnostics,sourcePreserved:r.source===a.source,engine:r.engine,fits:r.fits,
      minPt:Math.round(min*1000)/1000,widthPt:frame.width*.75,heightPt:frame.height*.75,
      reportedWidthPt:r.placement.after.widthPt,reportedHeightPt:r.placement.after.heightPt,
      labels:labels.length,shapes:shapeCount,missing,outside,broken:[...new Set(broken)],
      profile:r.nativeLayout??null,fold:r.layout?.fold??null,svg:a.artwork?r.svg:undefined};
  } finally {tray.remove();}
}"""


def run(browser, output, dist, artwork=None, ids=(), mode="proof", theme="sumikei", strict_environment=False):
    rows = documents()
    selected = [d for d in rows if not ids or d["id"] in ids]
    if ids and set(ids) != {d["id"] for d in selected}:
        raise ValueError("Unknown manuscript")
    if artwork:
        artwork.mkdir(parents=True, exist_ok=True)
    results, network, errors = [], [], []
    for offset in range(0, len(selected), 7):
        with (
            browser_session(engine=browser, strict=strict_environment) as (ctx, env, requests),
            clean_consumer(ctx, dist=dist, with_beautiful=False) as page,
        ):
            runtime_version = page.evaluate("Zugumi.version")
            page.on("pageerror", lambda e: errors.append(str(e)))
            for doc in selected[offset : offset + 7]:
                source = (ROOT / doc["path"]).read_text()
                papers = {}
                for size in ("A4", "A5"):
                    item = page.evaluate(
                        RENDER,
                        dict(
                            source=source,
                            paper=size,
                            anchors=doc["anchors"],
                            artwork=bool(artwork),
                            mode=mode,
                            theme=theme,
                        ),
                    )
                    svg = item.pop("svg", None)
                    if svg is not None:
                        filename = doc["id"] + "-" + size + ".svg"
                        (artwork / filename).write_text(svg)
                        item["svgFile"] = filename
                        item["svgSHA256"] = sha256(svg.encode()).hexdigest()
                    if mode == "proof" and not item["ok"] and {d["code"] for d in item["diagnostics"]} == {"paper.overflow"}:
                        item["overflowInspection"] = page.evaluate(
                            RENDER,
                            dict(source=source, paper=size, anchors=doc["anchors"],
                                 artwork=False, mode="view", theme=theme),
                        )
                    papers[size] = item
                results.append(
                    {
                        **doc,
                        "sourceSHA256": sha256(source.encode()).hexdigest(),
                        "papers": papers,
                    }
                )
            network.extend(requests)
        print(browser, mode, len(results), "/", len(selected), flush=True)
    record = {
        "version": runtime_version,
        "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "browser": env,
        "strictEnvironment": strict_environment,
        "mode": mode,
        "theme": theme,
        "externalRequests": network,
        "pageErrors": errors,
        "cases": results,
    }
    write_json(output, record)
    states = Counter(
        ("ok" if r["ok"] and not r["diagnostics"] else ("warning: " if r["ok"] else "") + ", ".join(d["code"] for d in r["diagnostics"]))
        for doc in results
        for r in doc["papers"].values()
    )
    print(states, flush=True)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--theme", choices=("sumikei","shoseki","chohyo","aizuri","wakaba","benigara","senmei"), default="sumikei")
    parser.add_argument("--mode", choices=("view", "proof"), default="proof")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--artwork", type=Path)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--strict-environment", action="store_true", help="Require the archived browser, library and font versions")
    args = parser.parse_args()
    run(args.browser, args.output, args.dist, args.artwork, args.only, args.mode, args.theme, args.strict_environment)
