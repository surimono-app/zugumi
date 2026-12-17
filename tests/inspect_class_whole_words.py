"""Verify whole-word wrapping in a final, same-scale class diagram."""
import argparse
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render
from inspect_class_words import WORDS

SAMPLE = (ROOT / "fixtures/readability-cases/class-readable-accounting.mmd").read_text()
MEASURE = r"""() => {
 const svg = document.querySelector("svg");
 const box = node => {
   const r = node.getBoundingClientRect();
   return [r.left, r.top, r.right, r.bottom];
 };
 const nodes = [...svg.querySelectorAll("g.node")].map(n => {
   const b = box(n.querySelector(".label-container"));
   const y = [b[1], ...[...n.querySelectorAll(".divider")].map(d=>box(d)[1]), b[3]];
   const insets = [];
   for(const [i,s] of [".label-group text",".members-group text",".methods-group text"].entries())
     for(const t of n.querySelectorAll(s)) {
       const z=box(t);
       insets.push(z[0]-b[0]-.5,b[2]-z[2]-.5,z[1]-y[i]-.5,y[i+1]-z[3]-.5);
     }
   return {b,name:n.querySelector(".label-group").textContent,min:Math.min(...insets)};
 }).sort((a,b)=>a.b[0]-b.b[0]);
 const lanes=nodes.slice(1).map((n,i)=>[nodes[i].b[2],n.b[0],(n.b[1]+n.b[3])/2]);
 const edge = e => {
   const b=box(e),x=(b[0]+b[2])/2;
   const idx=lanes.findIndex(([l,r])=>l<=x&&x<=r);
   if(idx<0) throw Error("relation out of lane");
   const [l,r,y]=lanes[idx];
   return [idx,r-l,b[0]-l,b[1]-y,b[2]-l,b[3]-y];
 };
 const rigid=[...svg.querySelectorAll("path.relation, g.edgeTerminals, g.edgeLabel")]
   .filter(e=>e.matches("path")||e.textContent.trim()).map(edge).flat();
 return {inset:Math.min(...nodes.map(n=>n.min)),rigid,
  owners:nodes.map(n=>n.name),
  text:[...svg.querySelectorAll("text")].map(e=>[e.textContent,getComputedStyle(e).fontSize,
      getComputedStyle(e).fontWeight]),
  relations:[...svg.querySelectorAll("path.relation")].map(e=>[e.getAttribute("data-id"),
      ...["marker-start","marker-end"].map(key=>{
        const id=e.getAttribute(key)?.match(/#([^)]+)/)?.[1];
        return id?document.getElementById(id).innerHTML:null;
      })])};
}"""



# A valid host stylesheet can become active only after the paper rect has
# been inserted, after the diagram's ordinary overlap checks. Exercise the
# actual provider, not an approximation of its SVG or its CSS support.
LATE_RENDER = r"""async ([source, target, always]) => {
  const scope = 'svg:has([data-zg-role="paper"]):has([data-zg-class-reflow])';
  const selector = scope + (always ? '' : ':not(:has(.label-group text > tspan:nth-child(3)))');
  let renders = 0;
  const owner = new Proxy(mermaid, {
    get(api,key) {
      if(key!=="render") return api[key];
      return async (...args) => {
        const drawing = await api.render(...args);
        const xml = new DOMParser().parseFromString(drawing.svg,"image/svg+xml");
        const style = xml.createElementNS("http://www.w3.org/2000/svg","style");
        if (target === "marker-offset") {
          const path = xml.querySelector("path.relation[marker-start]");
          const id = path.getAttribute("marker-start").match(/#([^)]+)/)[1];
          xml.getElementById(id).setAttribute("refX","38");
        } else if (target === "translated-frame") {
          const path = xml.querySelector(".label-container > path:nth-child(2)");
          path.setAttribute("transform","translate(4 0)");
        } else if (target === "stroke") {
          style.textContent = scope + " g.node text {stroke:black !important;stroke-width:8px !important}";
        } else {
          style.textContent = selector + " " + target + " {opacity:0 !important}";
        }
        xml.documentElement.append(style);
        renders++;
        return {...drawing, svg:new XMLSerializer().serializeToString(xml)};
      };
    }
  });
  const result = await Zugumi.renderDiagram({source,mermaid:owner,engine:"print",mode:"view",
    paper:Zugumi.paperPreset("A5"),theme:Zugumi.builtinThemes.sumikei,minFontSizePt:10,
    allowOverflow:true});
  return {result,renders};
}"""


def normalized(svg):
    ids = [n.get("id") for n in ET.fromstring(svg).iter() if "id" in n.attrib]
    for i, ident in sorted(enumerate(ids), key=lambda pair: -len(pair[1])):
        svg = svg.replace(ident, f"canonical-{i}")
    return svg


def run(args):
    args.output.mkdir(exist_ok=True, parents=True)
    for engine in ("chromium","webkit"):
        results = {}
        errors = []
        with browser_session(engine=engine, strict=True) as (ctx, _, net):
            # RoughJS may choose different Bezier control points even for
            # straight segments. Seed the disposable pages, never the product.
            ctx.add_init_script("""(() => {
                let value = 0x6a7e3cfd;
                Math.random = () => {
                    value ^= value << 13; value ^= value >>> 17; value ^= value << 5;
                    return (value >>> 0) / 4294967296;
                };
            })();""")
            for variant, dist in (("before",args.previous_dist), ("after",args.dist)):
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda exc:errors.append(str(exc)))
                    for test,source,opts in [
                        ("A5",SAMPLE,{}),
                        ("A4",SAMPLE,{"paper":"A4"}),
                        ("default",SAMPLE,{"minFontSizePt":None}),
                        ("eight",SAMPLE,{"minFontSizePt":8}),
                        ("pagination",SAMPLE,{"allowVerticalPagination":True}),
                        ("scaled",SAMPLE,{"paper":{"widthPt":334.48818897637796,"heightPt":510.23622047244095,"plannedScale":0.75}}),
                        ("fixed",SAMPLE,{"paperFit":"fixed"}),
                        ("padding",SAMPLE,{"appearance":{"paddingPt":8}}),
                        ("color",SAMPLE,{"theme":"senmei"}),
                        ("authored",SAMPLE+"\n classDef special fill:#ffe\n class InvoiceRecord special\n",{}),
                        ("manual",SAMPLE.replace("class InvoiceRecord {",'class InvoiceRecord["Invoice<br/>Record"] {'),{}),
                        ("long",SAMPLE.replace("AccountingEntry","UnbreakablylengthyAccountingEntry"),{}),
                    ]:
                        request=dict(paper="A5",minFontSizePt=10,engine="print",mode="view",allowOverflow=True)
                        got=render(page,source,**{k:v for k,v in {**request,**opts}.items() if v is not None})
                        assert got["source"]==source
                        if test=="scaled":
                            assert not got["ok"] and any(
                                d["code"]=="paper.below-minimum" for d in got["diagnostics"])
                            if variant=="before":
                                results[test]=got["diagnostics"]
                            else:
                                assert results[test]==got["diagnostics"]
                            continue
                        assert got["ok"],(test,got.get("diagnostics"))
                        svg=got["svg"]
                        if test in ("A5","A4"):
                            page.locator("body").evaluate("(b,s)=>{b.innerHTML=s}",svg)
                            info=page.evaluate(WORDS)
                            metrics=page.evaluate(MEASURE)
                            page.locator("svg").screenshot(path=args.output/f"{engine}-{test}-{variant}.png")
                            (args.output/f"{engine}-{test}-{variant}.svg").write_text(svg)
                        if test=="A5":
                            assert got["fits"] and not got["diagnostics"]
                            assert got["nativeLayout"]["layoutScale"]==1
                            assert got["nativeLayout"]["considered"]==3
                            assert got["nativeLayout"]["overlappingLabels"]==got["nativeLayout"]["outsideLabels"]==0
                            if variant=="before":
                                assert info["brokenWords"]==5
                                baseline=metrics
                                old=got["placement"]["after"]
                            else:
                                assert info["brokenWords"]==0,(engine,info)
                                assert metrics["inset"]>=2.5,(engine,metrics)
                                for key in ("owners","text","relations"):
                                    assert baseline[key]==metrics[key],(engine,key)
                                assert len(baseline["rigid"])==len(metrics["rigid"])==48
                                shifts=[abs(a-b) for a,b in zip(baseline["rigid"],metrics["rigid"])]
                                assert max(shifts)<0.05,(engine,shifts)
                                new=got["placement"]["after"]
                                assert new["heightPt"]<=old["heightPt"]
                                print(engine,old,new,metrics["inset"],max(shifts))
                        elif variant=="after":
                            assert results[test]==normalized(svg),(engine,test)
                        else:
                            results[test]=normalized(svg)
                    for target in ("path.relation", "g.nodes", ".members-group text tspan tspan"):
                        for always in (True,False):
                            data = page.evaluate(LATE_RENDER, [SAMPLE,target,always])
                            result = data["result"]
                            assert data["renders"] == 3 and result["ok"] and result["fits"]
                            assert result["source"] == SAMPLE
                            page.locator("body").evaluate("(b,s)=>{b.innerHTML=s}",result["svg"])
                            hidden = page.locator(target).evaluate_all(
                                "els=>els.filter(e=>getComputedStyle(e).opacity==='0').length")
                            breaks = page.evaluate(WORDS)["brokenWords"]
                            print(engine,variant,target,always,"hidden",hidden,"fractures",breaks)
                            if always:
                                assert hidden>0  # Positive control: the rule took effect.
                            else:
                                assert hidden==0 and breaks==5, (engine,target,hidden,breaks)
                                if variant=="before":
                                    results[target]=normalized(result["svg"])
                                else:
                                    assert results[target]==normalized(result["svg"])
                    for target in ("marker-offset","stroke","translated-frame"):
                        result=page.evaluate(LATE_RENDER, [SAMPLE,target,True])["result"]
                        assert result["ok"] and result["source"]==SAMPLE
                        page.locator("body").evaluate("(b,s)=>{b.innerHTML=s}",result["svg"])
                        assert page.evaluate(WORDS)["brokenWords"]==5
                        if target=="marker-offset":
                            assert page.locator("marker[refX='38']").count()==1
                        elif target=="translated-frame":
                            assert page.locator(".label-container > path[transform='translate(4 0)']").count()==1
                        else:
                            assert page.locator("g.node text").first.evaluate(
                                "e=>getComputedStyle(e).strokeWidth")=="8px"
                        if variant=="before":
                            results[target]=normalized(result["svg"])
                        else:
                            assert results[target]==normalized(result["svg"])
            assert not errors and not net
        print(engine,len(results),"unchanged controls")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist",type=Path,required=True)
    parser.add_argument("--dist",type=Path,default=ROOT/"dist")
    parser.add_argument("--output",type=Path,required=True)
    run(parser.parse_args())
