"""Check actual serif/body and sans/heading fonts under required chart type sizes."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_chart_formats import MEASURE as CHART_MEASURE, check_semantics


MEASURE = r"""async args => {
 const api=globalThis.Zugumi;
 let rendered;
 const theme={...api.builtinThemes.shoseki,sizes:{nodePt:9,groupPt:12},requiredProperties:['sizes.nodePt','sizes.groupPt']};
 const Zugumi={...api,renderDiagram:async request=>{
  rendered=await api.renderDiagram({...request,theme,mode:'proof',allowOverflow:false,
   availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']});
  return rendered;
 }};
 try {
  const result=await (""" + CHART_MEASURE + r""")(args);
  const text=[...document.querySelectorAll('svg text,svg tspan')].filter(e=>
   !e.closest('defs') && [...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()) &&
   getComputedStyle(e).display!=='none' && getComputedStyle(e).visibility!=='hidden' &&
   e.getBBox().width>0 && e.getBBox().height>0);
  const typography=text.map(e=>{
   const style=getComputedStyle(e),matrix=e.getScreenCTM();
   return {text:e.textContent.replace(/\s/gu,''),role:e.closest('[data-zg-role]')?.getAttribute('data-zg-role'),
    font:style.fontFamily.replace(/["']/gu,''),sizePt:parseFloat(style.fontSize)*Math.hypot(matrix.c,matrix.d)*.75};
  });
  return {...result,ok:true,typography};
 } catch(error) {
  if(rendered && !rendered.ok)return {ok:false,diagnostics:rendered.diagnostics};
  throw error;
 }
}"""


def sources():
    cases = [
        ("xy-api-latency", "xychart-beta", ["Latency", "ms"]),
        ("sankey-api-traffic", "sankey-beta", []),
        ("packet-request-header", "packet-beta", ["Protocol"]),
        ("kanban-api-migration", "kanban", ["準備", "実装", "完了"]),
        ("radar-design-quality", "radar-beta", ["設計変更"]),
        ("treemap-bundle-size", "treemap-beta", ["Client", "Server"]),
    ]
    for id_, kind, headings in cases:
        source = (ROOT / "fixtures/chart-cases" / (id_ + ".mmd")).read_text()
        if kind == "packet-beta":
            source = source.replace("packet-beta\n", "packet-beta\ntitle Protocol\n", 1)
        yield {"id": id_, "type": kind, "headings": headings, "source": source}


def run(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    core = hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    records, failures, errors = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: errors.append(str(error)))
            for case in sources():
                for paper in ("A4", "A5"):
                    key = f"{case['id']}-{paper}"
                    row = page.evaluate(MEASURE, {**case, "paper": paper, "fixed": False, "scale": 1})
                    row.pop("svg", None)
                    row["sourceSHA256"] = hashlib.sha256(case["source"].encode()).hexdigest()
                    row["type"] = case["type"]
                    row["expectedHeadings"] = case["headings"]
                    records[key] = row
                    if not row["ok"]:
                        failures.append({"id": key, "diagnostics": row["diagnostics"]})
                        continue
                    try:
                        check_semantics(row, case["type"])
                        assert row["fits"] and not row["foreignObjects"], key
                        assert not row["diagnostics"], (key, row["diagnostics"])
                        assert row["typography"], key
                        heading_text = "".join(item["text"] for item in row["typography"] if item["role"] == "group")
                        assert all(label in heading_text for label in case["headings"]), (key, "missing heading roles", heading_text)
                        assert any(item["role"] == "node" for item in row["typography"]), key
                        for item in row["typography"]:
                            expected_font = "Noto Sans CJK JP" if item["role"] == "group" else "Noto Serif CJK JP"
                            expected_size = 12 if item["role"] == "group" else 9
                            assert item["role"] in ("node", "group"), (key, item)
                            assert item["font"] == expected_font, (key, item, expected_font)
                            assert abs(item["sizePt"] - expected_size) < .002, (key, item, expected_size)
                    except AssertionError as error:
                        failures.append({"id": key, "assertion": str(error)})
        assert not network and not errors, (network, errors)
    assert core == hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    report = {
        "browser": environment, "environment": environment, "coreSHA256": core,
        "theme": "shoseki", "requiredSizesPt": {"node": 9, "group": 12},
        "cases": records, "failures": failures, "pageErrors": errors, "externalRequests": network,
    }
    write_json(args.output, report)
    if args.expect_failure:
        assert any(row["id"].startswith("xy-api-latency") for row in failures), failures
    else:
        assert not failures, failures
    print(json.dumps({"browser": args.browser, "cases": len(records), "failures": len(failures),
                      "types": dict(Counter(row["type"] for row in records.values()))}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-failure", action="store_true")
    run(parser.parse_args())
