"""Exercise the public non-flowchart SDK contract using an isolated offline host."""

import argparse
import hashlib
import re
import sys
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json


def audit(engine, dist):
    sequence = (ROOT / "fixtures/system-design/payment-idempotency.mmd").read_text()
    timeline = (ROOT / "fixtures/development-formats/incident-timeline.mmd").read_text()
    journey = (ROOT / "fixtures/development-formats/review-journey.mmd").read_text()
    with (
        browser_session(engine=engine, strict=True) as (context, env, network),
        clean_consumer(context, dist=dist) as page,
    ):
        rows = page.evaluate(
            """async ({sequence,timeline,journey})=>{
              const common={mermaid, paper:Zugumi.paperPreset("A5"), availableFonts:["Noto Sans CJK JP"]};
              const call=(source,extra={})=>Zugumi.renderDiagram({...common,source,...extra});
              const theme={schemaVersion:1,id:"mandatory",version:"1",requiredProperties:["groupHeader"]};
              const missing=await call(sequence,{theme});
              const allowed=await call(sequence,{theme,mode:"view",allowThemeDifferences:["groupHeader"]});
              const fallback=await call(sequence,{engine:"beautiful",fallbacks:["print"],mode:"view"});
              const calendar=await call(timeline); const stages=await call(journey);
              if(!stages.ok || !calendar.ok) throw Error(JSON.stringify([calendar.diagnostics,stages.diagnostics]));
              document.body.innerHTML=stages.svg;
              const shell=document.body.firstElementChild;
              const items=[...shell.querySelectorAll("text.journey-section,text.task")].map(label=>{
                const rect=label.parentNode.querySelector("rect");
                const text=label.getBoundingClientRect(), box=rect.getBoundingClientRect();
                return {label:label.textContent, textColor:getComputedStyle(label).fill, fill:getComputedStyle(rect).fill,
                  within: text.left>=box.left-1 && text.right<=box.right+1 && text.top>=box.top-1 && text.bottom<=box.bottom+1};
              });
              const legendRight=Math.max(...[...shell.querySelectorAll("text.legend")].map(e=>e.getBoundingClientRect().right));
              const firstBox=Math.min(...[...shell.querySelectorAll("rect.journey-section")].map(e=>e.getBoundingClientRect().left));
              document.body.innerHTML=calendar.svg;
              return {proof:{ok:missing.ok,diagnostics:missing.diagnostics.map(d=>[d.path,d.code])},
                view:{ok:allowed.ok,diagnostics:allowed.diagnostics.map(d=>[d.path,d.code])},
                fallback:{ok:fallback.ok,requested:fallback.requestedEngine,actual:fallback.engine,source:fallback.source===sequence,
                codes:fallback.diagnostics.map(d=>d.code)}, journey:{items,legendGap:firstBox-legendRight}, timeline:calendar.nativeLayout};
            }""",
            {"sequence": sequence, "timeline": timeline, "journey": journey},
        )
        assert rows["proof"] == {
            "ok": False,
            "diagnostics": [["groupHeader", "theme-unapplied"]],
        }, rows["proof"]
        assert rows["view"] == {
            "ok": True,
            "diagnostics": [["groupHeader", "theme-unapplied"]],
        }, rows["view"]
        assert rows["fallback"] == {
            "ok": True,
            "requested": "beautiful",
            "actual": "print",
            "source": True,
            "codes": ["engine-diagram-unsupported", "engine-substituted"],
        }, rows["fallback"]
        assert rows["journey"]["legendGap"] >= 3, rows["journey"]
        assert len(rows["journey"]["items"]) == 6
        for item in rows["journey"]["items"]:
            assert item["within"] and item["textColor"] != item["fill"], item
        if engine == "chromium":
            with fitz.open(stream=page.pdf(format="A5"), filetype="pdf") as pdf:
                text = re.sub(r"\s+", "", "".join(p.get_text() for p in pdf))
                for label in (
                    "遅延を検知",
                    "通知を確認",
                    "投入量を制限",
                    "滞留を解消",
                    "通常運用へ復帰",
                ):
                    assert label in text, (label, text)
            rows["timelinePdfEvents"] = 5
        assert not network, network
        return {
            "browser": env[engine],
            "coreSHA256": hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            **rows,
        }


def theme_scale_matrix(engine, dist):
    manuscripts = {
        "system-design": (
            "payment-idempotency",
            "aggregate-order",
            "stock-ledger",
            "job-retry",
            "invoice-context",
            "hotfix-branches",
        ),
        "development-formats": ("review-journey", "incident-timeline", "pr-test-mix"),
    }
    rows = []
    with (
        browser_session(engine=engine, strict=True) as (context, env, network),
        clean_consumer(context, dist=dist) as page,
    ):
        for scale in (0.8, 1.0, 1.2):
            for theme in ("shoseki", "aizuri"):
                for directory, names in manuscripts.items():
                    for name in names:
                        source = (
                            ROOT / "fixtures" / directory / (name + ".mmd")
                        ).read_text()
                        row = page.evaluate(
                            """async ({source,theme,scale})=>{
                               const api = Zugumi;
                               const r = await api.renderDiagram({source,engine:"print",mermaid,
                                   paper:api.paperPreset("A5",15,scale),theme:api.builtinThemes[theme],
                                   mode:"proof",availableFonts:["Noto Sans CJK JP","Noto Serif CJK JP"]});
                               return {ok:r.ok, smallestTextPt:r.nativeLayout?.smallestTextPt,
                                   profile:r.nativeLayout?.profile, placementPt:r.placement?.after,
                                   diagnostics:r.diagnostics.map(d=>({code:d.code,path:d.path,actual:d.actual,expected:d.expected}))};
                            }""",
                            {"source": source, "theme": theme, "scale": scale},
                        )
                        rows.append(
                            {
                                "manuscript": name,
                                "theme": theme,
                                "plannedScale": scale,
                                **row,
                            }
                        )
                        assert row["ok"] or (scale != 1 and row["diagnostics"]), rows[
                            -1
                        ]
                        assert all(
                            d["code"] in ("paper.overflow", "paper.below-minimum")
                            for d in row["diagnostics"]
                        ), rows[-1]
    assert not network
    return {
        "browser": env[engine],
        "coreSHA256": hashlib.sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "paper": "A5",
        "marginMm": 15,
        "mode": "proof",
        "numberOfRequests": len(rows),
        "withinPaperAndMinimums": sum(row["ok"] for row in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--matrix",
        action="store_true",
        help="Check A5 with two themes and three planned scales",
    )
    args = parser.parse_args()
    run = theme_scale_matrix if args.matrix else audit
    write_json(args.out, run(args.browser, args.dist))
