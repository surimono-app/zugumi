"""Focused C4 proof: the monitoring label crossing only, not release acceptance."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render, PIN, write_json
from c4_live_css_witness import EFFECT, check_host_pair

NS = "{http://www.w3.org/2000/svg}"
LABEL = "data-zg-c4-header-clearance"
LEADER = "data-zg-c4-caption-leader"
DRAWING = (ROOT / "fixtures/paper-cases/c4-directional-monitoring.mmd").read_text()
AUTHORED = DRAWING + '\nUpdateRelStyle(config, agent, $offsetX="0", $offsetY="-12")\n'
CASES = [
    ("stock-a5", DRAWING, "A5", {}),
    ("stock-a4", DRAWING, "A4", {}),
    ("fixed-a5", DRAWING, "A5", {"paperFit": "fixed"}),
    ("authored-a5", AUTHORED, "A5", {}),
]
HOST_STYLES = {
    "host-translates-path": 'path[data-zg-c4-header-clearance] { transform: translate(17px, 0) !important; }',
    "host-clips-path": 'path[data-zg-c4-header-clearance] { clip-path: inset(99%) !important; }',
    "host-hides-path": 'path[data-zg-c4-header-clearance] { visibility: hidden !important; }',
    "host-overrides-path": 'path[data-zg-c4-header-clearance] { d: path("M 1 1 L 80 1") !important; }',
    "host-moves-leader": 'svg:has(path[data-zg-c4-header-clearance]) path[data-zg-c4-caption-leader] { transform: translate(9px, 2px) !important; }',
}
FIELDS = ("x1", "y1", "x2", "y2")
POINT = re.compile(r"[ML]([^, ]+),([^, ]+)")


def canonical_svg_signature(raw):
    root = ET.fromstring(raw)
    ids = {e.attrib["id"]: f"canonical-{i}" for i,e in enumerate(root.iter()) if "id" in e.attrib}
    def ref(value):
        for old,new in ids.items():
            value = re.sub(r"(?<![\w-])"+re.escape(old)+r"(?![\w-])",new,value)
        return value
    def walk(e):
        return (
            e.tag,
            sorted((k,ref(v)) for k,v in e.attrib.items()),
            ref(e.text or ""),
            ref(e.tail or ""),
            [walk(c) for c in e],
        )
    return walk(root)


def one(items, label):
    items = list(items)
    if len(items) != 1:
        raise ValueError(f"{label}: expected one element, got {len(items)}")
    return items[0]


def require(condition, why):
    if not condition:
        raise ValueError(why)


def points(element):
    if element.tag == NS + "line":
        values = [element.attrib[key] for key in FIELDS]
        return [tuple(values[:2]), tuple(values[2:])]
    return [item.groups() for item in POINT.finditer(element.attrib["d"])]


def check_delta(before, after):
    old = ET.fromstring(before)
    new = ET.fromstring(after)
    require(not any(e.get(LABEL) for e in old.iter()), "baseline already has a cleared route")
    former = one((e for e in old.iter() if e.tag == NS + "line" and e.get("marker-end")), "old straight arrow")
    current = one((e for e in new.iter() if e.get(LABEL) == "true"), "candidate one cleared arrow")
    require(current.tag == NS + "path", "candidate did not draw a visible segment route")
    a, b, c, d, e, f = points(current)
    require([a, f] == points(former), "original endpoints must be literally identical")
    (ax, ay), (bx, by), (cx, cy), (dx, dy), (ex, ey), (fx, fy) = [
        tuple(map(float, p)) for p in (a, b, c, d, e, f)
    ]
    require(ax == bx == ex == fx and cx == dx and ax != cx and ay > by == cy > dy == ey > fy,
            "direction and orthogonality")
    leader = one((item for item in new.iter() if item.get(LEADER) == "0"), "original caption leader")
    lx, ly = map(float, points(leader)[-1])
    require(lx == ax and ey > ly > fy, "caption's existing dotted leader no longer terminates at its arrow")
    current.tag = former.tag
    del current.attrib[LABEL]
    del current.attrib["d"]
    for key in FIELDS:
        current.set(key, former.attrib[key])
    require(canonical_svg_signature(before) == canonical_svg_signature(ET.tostring(new, encoding="unicode")),
            "an unrelated element, marker, caption, leader, pose, or paint changed")
    return {"beforeEndpoints": [a, f], "afterPoints": [a,b,c,d,e,f], "dottedLeaderEnd": [lx,ly]}


# Independent readback: observe the returned SVG, not private candidate state.
INK = """n => {
  const svg = document.querySelector('svg');
  const relation = [...svg.querySelectorAll('path,line')].find(e=> e.hasAttribute(n) ||
    (e.localName==='line' && e.getAttribute('marker-end')?.startsWith('url(')));
  const group = [...svg.querySelectorAll('text')].find(e=>e.textContent==='監視基盤')?.parentElement;
  if(!relation || !group) throw new Error('no reported arrow or heading');
  const arrowSpace = relation.getScreenCTM().inverse();
  const canvas = document.createElement('canvas').getContext('2d');
  const headings = [...group.querySelectorAll(':scope > text')].map(e=>{
    const style=getComputedStyle(e);
    canvas.font=[style.fontStyle,style.fontWeight,style.fontSize,style.fontFamily].join(" ");
    canvas.textBaseline='alphabetic';
    const glyphs=canvas.measureText(e.textContent);
    const advance=e.getComputedTextLength();
    if(Math.abs(advance-glyphs.width)>.15) throw new Error('measured title uses another font');
    const origin=e.getStartPositionOfChar(0);
    const m=arrowSpace.multiply(e.getScreenCTM());
    const p=new DOMPoint(origin.x-glyphs.actualBoundingBoxLeft,origin.y-glyphs.actualBoundingBoxAscent).matrixTransform(m);
    const q=new DOMPoint(origin.x+glyphs.actualBoundingBoxRight,origin.y+glyphs.actualBoundingBoxDescent).matrixTransform(m);
    return {left:p.x,top:p.y,right:q.x,bottom:q.y};
  });
  const length=relation.getTotalLength();
  const samples=Array.from({length: Math.ceil(length*8)+1}, (_,i)=>
    relation.getPointAtLength(Math.min(length,i/8)));
  const radius=parseFloat(getComputedStyle(relation).strokeWidth)/2;
  const distances=headings.map(b=> Math.min(...samples.map(p=>Math.hypot(
    Math.max(b.left-p.x,p.x-b.right,0),Math.max(b.top-p.y,p.y-b.bottom,0))))-radius);
  return {distances,headings};
}"""


def read(page, cases, version, out, available, allow_fallback):
    rows = {}
    for name, source, paper, overrides in cases:
        result = render(page, source, paper=paper, mode="proof", availableFonts=available,
                        allowFontFallback=allow_fallback, **overrides)
        require(result["source"] == source, f"{version}/{name}: source changed")
        if name == "fixed-a5" and result.get("ok") is False:
            require(not result.get("svg") and any(d.get("code") == "paper.overflow" for d in result["diagnostics"]),
                    f"{version}/{name}: unexpected fixed-fit refusal")
            rows[name] = {"svg": None, "result": result, "ink": {}}
            continue
        require(result.get("ok") is True, f"{version}/{name}: {result.get('diagnostics')}")
        svg = result.pop("svg")
        (out/f"{name}-{version}.svg").write_text(svg)
        info = {}
        if name == "stock-a5":
            page.evaluate("(svg) => { document.body.innerHTML = svg; }", svg)
            page.evaluate("document.fonts.ready")
            info = page.evaluate(INK, LABEL)
            page.locator("svg").screenshot(path=out/f"{name}-{version}.png")
        rows[name] = {"svg": svg, "result": result, "ink": info}
    # Each style targets only the hypothetical replacement, not baseline
    # artwork. A rollback verdict requires real CSS effect and real live
    # restoration; equal output alone would also pass if the CSS were inert.
    for name, stylesheet in HOST_STYLES.items():
        # Native normalization is intentionally in a closed ShadowRoot.
        # Add only these test-only vendor styles to that measurement scope;
        # ordinary host-page styles cannot cross the existing shadow boundary.
        page.evaluate(EFFECT, stylesheet)
        try:
            result = render(
                page, DRAWING, paper="A5", mode="proof", availableFonts=available,
                allowFontFallback=allow_fallback,
            )
        finally:
            witness = page.evaluate("window.zugumiC4Restore()")
        require(result.get("ok") is True and result["source"] == DRAWING, f"{version}/{name}: old drawing lost")
        svg = result.pop("svg")
        (out/f"{name}-{version}.svg").write_text(svg)
        rows[name] = {"svg": svg, "result": result, "ink": {}, "witness": witness}
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--prior-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    dist_roles = {"baseline":args.prior_dist, "candidate":args.dist}
    def distribution_hashes():
        return {role:{name:hashlib.sha256((dist/name).read_bytes()).hexdigest() for name in
                      ("zugumi.js","index.js","beautiful-1.1.3.js","surimono-bridge.js")}
                for role,dist in dist_roles.items()}
    compared = distribution_hashes()
    with browser_session(engine=args.browser, strict=args.strict_environment) as (context, meta, network):
        available = [meta["fonts"][name]["family"] for name in PIN["fonts"]]
        rows = {}
        for version, dist in [("before",args.prior_dist),("after",args.dist)]:
            with clean_consumer(context,dist=dist) as page:
                errors=[]
                page.on("pageerror",lambda error:errors.append(str(error)))
                rows[version]=read(page,CASES,version,args.output,available,not args.strict_environment)
                require(not errors, f"{version}: browser raised {errors}")
        require(not network, "render made external requests")
    require(compared == distribution_hashes(), "a comparison distribution changed during rendering")
    observations={}
    for name, *_ in CASES:
        before,after=rows["before"][name],rows["after"][name]
        require(before["result"] == after["result"], f"{name}: paper, diagnostics or rendering metadata changed")
        if name == "stock-a5":
            require(before["result"]["fits"] and after["result"]["fits"], "visual proof must still fit")
            observations[name]=check_delta(before["svg"],after["svg"])
            prior_ink=before["ink"]["distances"]
            current_ink=after["ink"]["distances"]
            require(len(prior_ink) == len(current_ink) == 2 and
                all(d<=0 for d in prior_ink) and all(d>=2 for d in current_ink),
                f"expected two text crossings → none with a visible gap: {prior_ink!r} → {current_ink!r}")
            observations[name]["inkClearanceCssPx"]={"before":prior_ink,"after":current_ink}
        elif name == "fixed-a5" and before["svg"] is None:
            require(after["svg"] is None, "fixed A5 overflow turned into a fit")
            observations[name]={"sameExplicitOverflow":True}
        else:
            require(canonical_svg_signature(before["svg"])==canonical_svg_signature(after["svg"]),
                    f"{name}: protected control changed")
            observations[name]={"sameSvgExceptGeneratedIds":True}
            if name == "authored-a5":
                require(canonical_svg_signature(before["svg"]) != canonical_svg_signature(rows["before"]["stock-a5"]["svg"]),
                        "author's layout directive did not visibly change the baseline SVG")
                observations[name]["authorLayoutObserved"] = True
    for name in HOST_STYLES:
        observations[name] = check_host_pair(
            name, rows["before"][name], rows["after"][name],
            rows["before"]["stock-a5"], rows["after"]["stock-a5"], canonical_svg_signature,
        )
    unsupported = [name for name in HOST_STYLES if not observations[name]["rollbackProved"]]
    record={"engine":meta,"completeReleaseAcceptance":False,
            "completeLiveCssRollbackCoverage":not unsupported,"unsupportedLiveCapabilities":unsupported,
            "comparedDistributionSHA256":compared,"conditions":observations}
    write_json(args.output/"receipt.json",record)
    print(json.dumps(record,ensure_ascii=False))


if __name__ == "__main__":
    main()
