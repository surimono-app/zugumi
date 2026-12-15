"""Focused pinned portrait Sequence self-caption review; this is not release acceptance."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import PIN, browser_session, clean_consumer, render, write_json

TARGETS = {"i2": "入力を検証", "i7": "行番号と理由を保持"}
SOURCE = (ROOT / "fixtures/quality-cases/sequence-partial-batch.mmd").read_text()
UNRELATED = (ROOT / "fixtures/quality-cases/sequence-parallel-cache.mmd").read_text()
CASES = [
    (f"partial-stock-{paper.lower()}", SOURCE, paper, {})
    for paper in ("A5", "A4")
] + [
    (f"{name}-{paper.lower()}", source, paper, options)
    for paper in ("A5", "A4")
    for name, source, options in (
        ("partial-authored-break", SOURCE.replace("入力を検証", "入力を<br/>検証"), {}),
        ("partial-fixed", SOURCE, {"paperFit":"fixed"}),
        ("parallel-unframed", UNRELATED, {}),
    )
] + [
    ("partial-outside-validated-body", SOURCE,
     {"widthPt":600, "heightPt":850, "plannedScale":1}, {}),
]
LIFELINE_INK = r"""targets => {
  const svg = document.querySelector('svg');
  const canvas = document.createElement('canvas').getContext('2d');
  const local = svg.getScreenCTM().inverse();
  return Object.fromEntries(Object.entries(targets).map(([id, word]) => {
    const event = svg.querySelector('path[data-et="message"][data-id="'+id+'"]');
    const text = event?.previousElementSibling;
    if (!event || event.dataset.from !== event.dataset.to || text?.localName !== 'text' ||
        text.textContent !== word) throw Error('self event or owned text missing: ' + id);
    const [owner] = [...svg.querySelectorAll('line[data-et="life-line"]')]
      .filter(line=>line.dataset.id===event.dataset.from);
    const glyphStyle = getComputedStyle(text);
    canvas.font = [glyphStyle.fontStyle,glyphStyle.fontWeight,glyphStyle.fontSize,glyphStyle.fontFamily].join(" ");
    canvas.direction = "ltr"; canvas.textBaseline = "alphabetic";
    const n = text.getNumberOfChars(), advance = canvas.measureText(word);
    if (n !== word.length || Math.abs(text.getComputedTextLength()-advance.width) > .16) {
      throw Error('SVG and Canvas text disagree: '+word);
    }
    const tm = local.multiply(text.getScreenCTM()), lm = local.multiply(owner.getScreenCTM());
    if (tm.a<=0 || tm.d<=0 || tm.b || tm.c || lm.a<=0 || lm.d<=0 || lm.b || lm.c)
      throw Error('unsupported axes');
    const start = text.getStartPositionOfChar(0);
    const bbox = [new DOMPoint(start.x-advance.actualBoundingBoxLeft,
                              start.y-advance.actualBoundingBoxAscent).matrixTransform(tm),
                  new DOMPoint(start.x+advance.actualBoundingBoxRight,
                              start.y+advance.actualBoundingBoxDescent).matrixTransform(tm)];
    const lx = new DOMPoint(owner.x1.baseVal.value,owner.y1.baseVal.value).matrixTransform(lm).x;
    const radius = parseFloat(getComputedStyle(owner).strokeWidth)*lm.a/2;
    const lineLeft = lx-radius,lineRight=lx+radius;
    const left = bbox[0].x,right = bbox[1].x;
    const clear = left >= lineRight ? left-lineRight : right <= lineLeft ? lineLeft-right :
      -Math.min(right-lineLeft,lineRight-left);
    const next = [...svg.querySelectorAll('line[data-et="life-line"]')]
      .map(line=>new DOMPoint(line.x1.baseVal.value,line.y1.baseVal.value)
        .matrixTransform(local.multiply(line.getScreenCTM())).x - parseFloat(getComputedStyle(line).strokeWidth)/2)
      .filter(x=>x>lineRight).sort((a,b)=>a-b)[0];
    return [id,{word, clearance:clear, ownerInk:[lineLeft,lineRight],
      glyphInk:[left,bbox[0].y,right,bbox[1].y], nextLaneGap:next===undefined?null:next-right}];
  }));
}"""


def require(value, why):
    if not value:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(svg):
    root = ET.fromstring(svg)
    ids = {e.attrib["id"]:f"n{i}" for i,e in enumerate(root.iter()) if "id" in e.attrib}
    def map_value(value):
        for old,new in ids.items():
            value = re.sub(r"(?<![\w-])"+re.escape(old)+r"(?![\w-])",new,value)
        return value
    def visit(node):
        return node.tag,sorted((k,map_value(v)) for k,v in node.attrib.items()),node.text,node.tail,[visit(x) for x in node]
    return visit(root)


def label_x_only(old, current):
    roots = [ET.fromstring(svg) for svg in (old,current)]
    rows = []
    for root in roots:
        found = {}
        for p in root.iter():
            seq = list(p)
            for i, e in enumerate(seq):
                identity = e.get("data-id")
                if e.tag.rsplit("}",1)[-1] != "path" or identity not in TARGETS:
                    continue
                require(i>0 and identity not in found, "ambiguous self path")
                label = seq[i-1]
                require(label.tag.rsplit("}",1)[-1]=="text" and label.text==TARGETS[identity], "label lost source ownership")
                found[identity]=label
        require(set(found)==set(TARGETS),"missing event labels")
        rows.append(found)
    shifts={}
    for key in TARGETS:
        before,after = [r[key] for r in rows]
        shift = float(after.get("x"))-float(before.get("x"))
        require(shift>0.01,key+" self label did not move")
        shifts[key] = shift
        after.set("x",before.get("x"))
    require(normalize(old)==normalize(ET.tostring(roots[1],encoding="unicode")),
            "SVG changes escape the two owned caption x positions")
    return shifts


def run(args):
    bundle = lambda: {role:{n:sha(p/n) for n in ("zugumi.js","index.js","beautiful-1.1.3.js","surimono-bridge.js")}
                      for role,p in (("baseline",args.baseline),("candidate",args.dist))}
    source_hashes = bundle()
    args.output.mkdir(exist_ok=False)
    requested = CASES[:1] if args.single_positive else CASES
    results={}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        faces = [environment["fonts"][family]["family"] for family in PIN["fonts"]]
        for role, dist in (("baseline",args.baseline),("candidate",args.dist)):
            got={}
            with clean_consumer(context,dist=dist) as page:
                errors=[]
                page.on("pageerror",lambda error:errors.append(str(error)))
                for name, source, paper, options in requested:
                    result = render(page, source, paper=paper, mode="proof", availableFonts=faces,
                                    allowFontFallback=False, **options)
                    require(result.get("source")==source, "source bytes changed")
                    svg=result.pop("svg",None)
                    drawing={}
                    if svg is not None:
                        (args.output/f"{name}-{role}.svg").write_text(svg)
                    if name.startswith("partial-stock-") and svg:
                        page.evaluate("(svg) => { document.body.innerHTML = svg; }",svg)
                        page.evaluate("document.fonts.ready")
                        drawing=page.evaluate(LIFELINE_INK,TARGETS)
                        page.locator("svg").screenshot(path=args.output/f"{name}-{role}.png")
                    got[name]=(result,svg,drawing)
                require(not errors, str(errors))
            results[role]=got
        require(not network, str(network))
    require(source_hashes==bundle(),"runtime changed while testing")
    observations={}
    for name,source,paper,options in requested:
        (bef,bsvg,bink),(aft,asvg,aink)=[results[role][name] for role in ("baseline","candidate")]
        observations[name] = {"paper":paper,"options":options,
                              "sourceSHA256":hashlib.sha256(source.encode()).hexdigest(),
                              "sameMetadata":bef==aft,"baseline":{"measurements":bink,"report":bef},
                              "candidate":{"measurements":aink,"report":aft},
                              "sameSVG":normalize(bsvg)==normalize(asvg) if bsvg and asvg else bsvg==asvg}
    receipt={"engine":environment,"runtimeSHA256":source_hashes,"completeReleaseAcceptance":False,
             "cases":observations}
    # Store explicit measured failure evidence as well; final assertions are separate.
    write_json(args.output/"observed.json",receipt)
    for name,v in observations.items():
        require(v["sameMetadata"],name+" metadata changed")
        if not name.startswith("partial-stock-"):
            require(v["sameSVG"],name+" retained SVG changed")
            continue
        require(v["baseline"]["report"].get("fits") is True and v["candidate"]["report"].get("fits") is True,
                "stock remained printable")
        old,cur=(results[role][name][1] for role in ("baseline","candidate"))
        v["exactXChanges"]=label_x_only(old,cur)
        for k, pos in v["baseline"]["measurements"].items():
            nxt= v["candidate"]["measurements"][k]
            require(pos["clearance"] < -0.5 and nxt["clearance"] >= 1.4 and nxt["nextLaneGap"] >= 1.4,
                    "did not clear both same and next participant lifelines")
            require(pos["glyphInk"][1::2]==nxt["glyphInk"][1::2], "label Y changed")
    write_json(args.output/"receipt.json",receipt)
    print(json.dumps({k:{"x":v.get("exactXChanges"),"before":v["baseline"]["measurements"],
                         "after":v["candidate"]["measurements"],"sameSVG":v["sameSVG"],"sameMetadata":v["sameMetadata"]}
                      for k,v in observations.items()},ensure_ascii=False))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",choices=("chromium","webkit"),required=True)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--dist",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--single-positive",action="store_true")
    run(parser.parse_args())
