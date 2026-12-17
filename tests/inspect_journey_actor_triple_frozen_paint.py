"""Regression for the stock Journey trio's producer-side CSS rollback.

Build the selected source with bun run build; then run
python3 tests/inspect_journey_actor_triple_frozen_paint.py
in the pinned offline browser environment from docs/development.md.
Use --engine chromium or --engine webkit for a single lane, and --dist for an
alternate candidate bundle. This focused check is not release acceptance.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render


ORIGINAL = [342, 352, 362]
PROPOSED = [337.5, 354, 370.5]
NEIGHBOR = [442.5, 459, 475.5]
TARGET = "残作業を確認"
OTHER = "次の操作に合意"

CONDITIONAL_STYLE = '''
g:has(> circle[cx="342"], > circle[cx="337.5"]) > text.task {
  stroke: rgb(214, 112, 28) !important; stroke-width: 1px !important;
}
g:has(> circle[cx="337.5"]) > text.task {paint-order: stroke fill markers !important;}
'''

OBSERVE_PRODUCER = r"""(css)=>{
  const original=window.mermaid;
  const nativeGet=window.getComputedStyle;
  const observed=[];
  const adapter=Object.fromEntries(Object.entries(original).map(([k,v])=>[k,typeof v==='function'?v.bind(original):v]));
  let sourceResponses=0;
  adapter.render=async (...args)=>{
    const out=await original.render(...args);
    const n=out.svg.lastIndexOf('</svg>');
    if(n<0 || !out.svg.includes('task-line'))return out;
    sourceResponses++;
    return {...out,svg:out.svg.slice(0,n)+'<style>'+css+'</style>'+out.svg.slice(n)};
  };
  window.mermaid=adapter;
  window.getComputedStyle=function(node,...args){
    const out=nativeGet.call(this,node,...args);
    const parent=node.getRootNode();
    if(observed.length<150 && parent instanceof ShadowRoot && parent.host.style.left==='-100000px'
       && node.matches('text.task') && node.textContent.replace(/\s/g,'')==='残作業を確認' && node.isConnected){
      const c=[...node.parentElement.children].filter(n=>n.localName==='circle'&&/^actor-\d+$/.test(n.getAttribute('class')||'')).map(n=>Number(n.getAttribute('cx')));
      if(c.length===3){
        const b=node.getBBox(),m=node.getScreenCTM();
        observed.push({matchingCx:c,paintOrder:out.paintOrder,stroke:out.stroke,strokeWidth:out.strokeWidth,
           bbox:[b.x,b.y,b.width,b.height],ctm:[m.a,m.b,m.c,m.d,m.e,m.f]});
      }
    }
    return out;
  };
  window.__finishJourneyFrozenPaintTest=()=>{
    window.getComputedStyle=nativeGet;
    window.mermaid=original;
    delete window.__finishJourneyFrozenPaintTest;
    return {observed,sourceResponses};
  };
}"""


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def normalized_rows(rendered, source):
    require(
        rendered["source"] == source and rendered["fits"] and rendered.get("svg"),
        ("Expected printable stock result", rendered.get("diagnostics")),
    )
    svg = ET.fromstring(rendered["svg"])
    prefix = svg.attrib["id"].rsplit("-", 1)[0]
    summary = {
        key: rendered.get(key)
        for key in ("fits", "diagnostics", "nativeLayout", "placement", "mode")
    }
    summary = json.loads(json.dumps(summary).replace(prefix, "zugumi-test-id"))
    rows = {}
    for group in svg.findall(".//{*}g"):
        # The legend may have the same number of actor circles as a task.
        cards = [
            node
            for node in group.findall("./{*}rect")
            if "task" in node.get("class", "").split()
        ]
        if len(cards) != 1:
            continue
        actors = [
            node
            for node in group.findall("./{*}circle")
            if re.fullmatch(r"actor-\d+", node.get("class", ""))
        ]
        if len(actors) != 3:
            continue
        captions = [
            node
            for node in group.findall("./{*}text")
            if "task" in node.get("class", "").split()
        ]
        require(len(captions) == 1, "Expected one caption in each stock task")
        caption = captions[0]
        name = "".join("".join(caption.itertext()).split())
        require(name not in rows, ("Repeated caption", name))
        rows[name] = {
            "cx": [float(actor.attrib["cx"]) for actor in actors],
            "paint": caption.get("paint-order"),
        }
    require(set(rows) == {TARGET, OTHER}, ("Trio rows", rows))
    return rows, summary


def same_ink_geometry(left, right):
    ink = ("bbox", "ctm", "stroke", "strokeWidth")
    return all(left[key] == right[key] for key in ink)


def find_transition(trace):
    before = [
        (index, row)
        for index, row in enumerate(trace["observed"])
        if row["matchingCx"] == ORIGINAL and row["paintOrder"] == "normal"
    ]
    during = [
        (index, row)
        for index, row in enumerate(trace["observed"])
        if row["matchingCx"] == PROPOSED
        and (row["paintOrder"] or "").split()[:1] == ["stroke"]
    ]
    return next(
        (
            (old, tentative)
            for old_index, old in before
            for new_index, tentative in during
            if old_index < new_index
            and old["stroke"] == "rgb(214, 112, 28)"
            and old["strokeWidth"] == "1px"
            and same_ink_geometry(old, tentative)
        ),
        None,
    )


def check_browser(engine, dist, source, late):
    def request(page):
        return render(
            page,
            source,
            paper="A4",
            mode="view",
            allowOverflow=True,
            paperFit="auto",
        )

    page_errors = []
    with browser_session(engine=engine, strict=True) as (ctx, environment, net):
        with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            stock, expected = normalized_rows(request(page), source)
            require(
                stock[TARGET]["cx"] == PROPOSED
                and stock[OTHER]["cx"] == NEIGHBOR,
                (engine, "Stock request did not move both rows", stock),
            )
            # The second caption wraps into the marker band on pinned WPE
            # WebKit at A5. Retain all three original centers on that card.
            if not late:
                small, _ = normalized_rows(
                    render(page, source, paper="A5", mode="proof",
                           allowOverflow=False, paperFit="auto"),
                    source,
                )
                second = [348, 358, 368] if engine == "webkit" else [343.5, 360, 376.5]
                require(
                    small[TARGET]["cx"] == [271.5, 288, 304.5]
                    and small[OTHER]["cx"] == second,
                    (engine, "Unexpected A5 caption clearance", small),
                )
            css = CONDITIONAL_STYLE
            if late:
                # Record the actual drawing after the paper rectangle is inserted.
                css = css.replace(
                    'g:has(> circle[cx="337.5"])',
                    'svg:has(> [data-zg-role="paper"]) g:has(> circle[cx="337.5"])',
                )
            page.evaluate(OBSERVE_PRODUCER, css)
            try:
                guarded = request(page)
            finally:
                trace = page.evaluate("globalThis.__finishJourneyFrozenPaintTest()")
            actual, final = normalized_rows(guarded, source)
        require(not net and not page_errors, (engine, net, page_errors))
    transition = find_transition(trace)
    require(
        trace["sourceResponses"] > 0 and transition is not None,
        (engine, "No real producer CSS change at tentative cx", trace),
    )
    require(
        actual[TARGET]["cx"] == ORIGINAL
        and actual[TARGET]["paint"] == stock[TARGET]["paint"]
        and actual[OTHER] == stock[OTHER],
        (engine, "Expected only the offending row to roll back", actual, stock),
    )
    require(final == expected, (engine, "Placement or diagnostics changed", final))
    return {
        "engine": engine,
        "selector": "with-paper" if late else "immediate",
        "version": environment[engine],
        "bundleSha256": hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "sourceResponses": trace["sourceResponses"],
        "observedTransition": transition,
        "finalRows": actual,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("chromium", "webkit"))
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    dist = args.dist.resolve()
    require((dist / "zugumi.js").is_file(), ("Build the selected source first", dist))
    fixture = ROOT / "fixtures/quality-cases/journey-oncall-handoff.mmd"
    source = fixture.read_text(encoding="utf-8").replace(
        "当番, 次担当", "当番, 次担当, 承認者"
    )
    require(source.count("当番, 次担当, 承認者") == 2, "Stock fixture changed")
    engines = (args.engine,) if args.engine else ("chromium", "webkit")
    for engine in engines:
        for late in (False, True):
            report = check_browser(engine, dist, source, late)
            print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
