"""Check real A4/A5 print layouts, exact lane requests and same-direction returns."""

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json

MANUSCRIPTS = (
    ("complex/port-relay", "LR", False),
    ("complex/reverse-batches", "RL", False),
    ("folding/edition-branch-tb", "TB", False),
    ("folding/edition-branch-tb", "BT", True),
    ("complex/night-press", "TB", False),
    ("complex/proof-cycles", "TB", False),
    ("complex/parallel-desk", "BT", False),
    ("reading/revision-loop", "TB", False),
    ("reading/revision-loop", "BT", True),
    ("reading/revision-loop", "LR", True),
    ("reading/revision-loop", "RL", True),
)


def signature(layout):
    def label(item):
        text = "".join((item.get("label") or {}).get("lines", []))
        return "".join(text.split())

    return (
        [
            (n["id"], n.get("parent"), n["shape"], label(n), n["label"]["font"])
            for n in layout["nodes"]
        ],
        [
            tuple(
                e[k]
                for k in (
                    "id",
                    "start",
                    "end",
                    "stroke",
                    "arrowStart",
                    "arrowEnd",
                    "minLength",
                )
            )
            + (label(e),)
            for e in layout["edges"]
        ],
        [(g["id"], g.get("parent"), label(g)) for g in layout["groups"]],
    )


def standalone_matches(result):
    """Verify the serialized SVG, including the full visible connector route."""
    root = ET.fromstring(result["svg"])
    layout = result["layout"]
    nodes = {g.attrib["data-node"]: g for g in root.iter() if "data-node" in g.attrib}
    edges = {
        g.attrib["data-edge"]: g
        for g in root.iter()
        if "data-edge" in g.attrib and "data-start" in g.attrib
    }
    assert len(nodes) == len(layout["nodes"]) and len(edges) == len(layout["edges"])
    for node in layout["nodes"]:
        text = next(
            e for e in nodes[node["id"]].iter() if e.get("data-zg-role") == "node"
        )
        assert "".join(text.itertext()) == "".join(node["label"]["lines"])
        assert (
            abs(
                float(text.get("font-size", "0px").removesuffix("px"))
                - node["label"]["font"]["size"]
            )
            < 0.001
        )
    for edge in layout["edges"]:
        group = edges[edge["id"]]
        assert (group.get("data-start"), group.get("data-end")) == (
            edge["start"],
            edge["end"],
        )
        shaft = next(e for e in group.iter() if e.get("data-zg-rule") == "edge")
        assert bool(shaft.get("marker-start")) == (edge["arrowStart"] != "none")
        assert bool(shaft.get("marker-end")) == (edge["arrowEnd"] != "none")
        coords = [
            float(v) for v in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", shaft.attrib["d"])
        ]
        assert len(coords) == 2 * len(edge["points"])
        assert all(
            abs(value - edge["points"][i // 2]["xy"[i % 2]]) <= 0.00051
            for i, value in enumerate(coords)
        )


def clear_exit_shaft(graph):
    """A labelled cutoff may skirt the outside of a whole revision circuit.
    No part of that printed connector may touch a different printed shaft."""
    exit_edge = next(
        e for e in graph["edges"] if e["start"] == "proof" and e["end"] == "close"
    )
    for a, b in zip(exit_edge["points"], exit_edge["points"][1:]):
        for edge in graph["edges"]:
            if edge is exit_edge:
                continue
            for c, d in zip(edge["points"], edge["points"][1:]):
                touch = all(
                    max(a[k], b[k]) >= min(c[k], d[k]) - 0.001
                    and max(c[k], d[k]) >= min(a[k], b[k]) - 0.001
                    for k in ("x", "y")
                )
                assert not touch, (exit_edge["id"], edge["id"], a, b, c, d)
    return len(exit_edge["points"])


def return_rails(layout, direction):
    flat = direction in ("LR", "RL")
    along, cross = ("x", "y") if flat else ("y", "x")
    sign = 1 if direction in ("TB", "LR") else -1
    rails = []
    for edge in layout["edges"]:
        points = edge["points"]
        if len(points) != 4:
            continue
        a, b, c, d = points
        if not (
            abs(a[along] - b[along]) < 0.001
            and abs(c[along] - d[along]) < 0.001
            and abs(b[cross] - c[cross]) < 0.001
            and a[cross] < b[cross] < d[cross]
            and sign * (c[along] - b[along]) < -0.001
        ):
            continue
        rails.append(
            {
                "from": edge["start"],
                "to": edge["end"],
                "runPx": round(abs(c[along] - b[along]), 2),
            }
        )
    return rails


def save_cycle_detail(context, result, screenshot):
    page = context.new_page()
    try:
        page.set_viewport_size({"width": 980, "height": 1120})
        page.set_content("""<!doctype html><html lang="ja"><meta charset="utf-8">
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f3ed;color:#1d2923;font:20px 'Noto Sans CJK JP',sans-serif}main{padding:32px 44px 30px}
h1{margin:0;font:600 36px 'Noto Serif CJK JP',serif}header p{margin:9px 0 20px;color:#47574e;font-size:19px}
figure{margin:0;background:white;border-top:3px solid #204b3a;padding:22px 25px 17px}figure svg{display:block;width:100%;height:auto;max-width:none}
footer{margin:18px 0 0;display:flex;gap:14px;align-items:flex-start;font-size:18px;line-height:1.6}
i{width:34px;border-top:4px solid #ab4526;margin-top:13px;flex:none}</style>
<main><header><h1>A5に横長の校正工程を組む</h1><p id="measures"></p></header><figure></figure>
<footer><i></i><span>「校了」の朱線は差し戻しの外側を通り、次の行頭にある「版を確定」へ進みます。</span></footer></main></html>""")
        page.evaluate(
            """r => {
          const svg=new DOMParser().parseFromString(r.svg,'image/svg+xml').documentElement;
          const path=svg.querySelector('[data-start="proof"][data-end="close"] path');
          path.setAttribute("stroke","#ab4526"); path.style.setProperty("stroke","#ab4526","important");
          path.style.setProperty("stroke-width","1.4px","important");
          svg.setAttribute("width","100%");svg.removeAttribute("height");svg.style.removeProperty("max-width");
          document.querySelector('figure').append(document.importNode(svg,true));
          document.querySelector('#measures').textContent=
            '本文 118 × 180 mm　／　'+r.layout.nodes.length+'工程　／　自動で'+r.layout.fold.lanes+'行　／　本文 '+(r.layout.nodes[0].label.font.size*0.75).toFixed(1)+' pt';
        }""",
            result,
        )
        page.evaluate("document.fonts.ready")
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        page.locator("main").screenshot(path=str(screenshot))
    finally:
        page.close()


def inspect(engine, dist, screenshot=None):
    requests = [{"paperFold": "off"}, {"paperFold": "auto"}] + [
        {
            "paperFold": "branches",
            "paperFoldStyle": style,
            "paperFoldLanes": lanes,
        }
        for style in ("auto", "snake", "return")
        for lanes in (2, 3)
    ]
    records = []
    observed = set()
    auto_styles = set()
    manuscript_hashes = {}
    cycle_proofs = []
    with (
        browser_session(engine=engine) as (context, env, network),
        clean_consumer(context, dist=dist, with_beautiful=False) as page,
    ):
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        for position, (name, direction, mirror) in enumerate(MANUSCRIPTS):
            if position:
                # Reset the independent recipient page before switching manuscripts.
                # This releases Mermaid render caches during long offline matrices.
                page.reload(wait_until="load")
            source = (ROOT / "fixtures" / f"{name}.mmd").read_text()
            if mirror:
                source = source.replace("flowchart TB", f"flowchart {direction}", 1)
            manuscript_hashes[f"{name}:{direction}"] = hashlib.sha256(
                source.encode()
            ).hexdigest()
            for paper in ("A4", "A5"):
                normal = None
                for options in requests:
                    result = render(
                        page,
                        source,
                        theme="shoseki",
                        paper=paper,
                        mode="view",
                        allowOverflow=True,
                        **options,
                    )
                    assert result["ok"] and result["source"] == source, (
                        name,
                        result["diagnostics"],
                    )
                    graph = result["layout"]
                    standalone_matches(result)
                    topology = signature(graph)
                    if normal is None:
                        normal = topology
                    assert topology == normal, (
                        name,
                        direction,
                        paper,
                        options,
                        "原文・工程寸法",
                    )
                    fold = graph.get("fold")
                    codes = [d["code"] for d in result["diagnostics"]]
                    lane_count = options.get("paperFoldLanes")
                    rails = []
                    if fold:
                        observed.add((direction, fold["style"]))
                        assert result["fits"] and "paper-fold-unavailable" not in codes
                        if lane_count:
                            assert fold["lanes"] == lane_count
                        if options.get("paperFoldStyle") in ("return", "snake"):
                            assert fold["style"] == options["paperFoldStyle"]
                        if fold["style"] == "return":
                            rails = return_rails(graph, direction)
                            assert len(rails) >= 1, (
                                name,
                                direction,
                                paper,
                                options,
                                fold,
                            )
                        if options["paperFold"] == "auto":
                            auto_styles.add(fold["style"])
                    elif lane_count:
                        assert "paper-fold-unavailable" in codes, (paper, options)
                    protected_exit = None
                    if (
                        name == "reading/revision-loop"
                        and options["paperFold"] == "auto"
                    ):
                        assert fold and fold["cycleBlocks"] == 1 and result["fits"]
                        certified = render(
                            page,
                            source,
                            theme="shoseki",
                            paper=paper,
                            mode="proof",
                            **options,
                        )
                        assert (
                            certified["ok"]
                            and certified["fits"]
                            and certified["layout"]["fold"] == fold
                        )
                        assert signature(certified["layout"]) == topology
                        cycle_proofs.append(
                            {"direction": direction, "paper": paper, "fold": fold}
                        )
                        protected_exit = clear_exit_shaft(graph)
                        if paper == "A5" and direction in ("LR", "RL"):
                            if screenshot and direction == "LR":
                                save_cycle_detail(context, result, screenshot)
                            assert protected_exit >= 6, (
                                direction,
                                paper,
                                protected_exit,
                            )
                    if name == "complex/parallel-desk":
                        assert not fold
                    records.append(
                        {
                            "manuscript": name,
                            "direction": direction,
                            "paper": paper,
                            "request": options,
                            "nodes": len(graph["nodes"]),
                            "edges": len(graph["edges"]),
                            "fits": result["fits"],
                            "fold": fold,
                            "returnRails": rails,
                            "protectedExitPoints": protected_exit,
                            "diagnostics": codes,
                        }
                    )
        # A compact direct crossing in two rows and a longer return joining
        # several rows must both be reachable through the automatic policy.
        short = "flowchart LR\n" + "\n".join(
            f"N{i}[工程{i}] --> N{i + 1}[工程{i + 1}]" for i in range(1, 6)
        )
        checked = render(page, short, theme="shoseki", paperFold="auto", paper="A5")
        assert checked["ok"] and checked["fits"]
        short_fold = checked["layout"].get("fold")
        assert short_fold and short_fold["style"] == "snake"
        auto_styles.add(short_fold["style"])
        assert auto_styles == {"snake", "return"}
        assert len(observed) == 8, sorted(observed)
        assert not network and not problems, (network, problems)
        return {
            "browser": engine,
            "version": env[engine],
            "runtimeSHA256": hashlib.sha256(
                (dist / "zugumi.js").read_bytes()
            ).hexdigest(),
            "sourcePreserved": True,
            "physicalNodeFontsPreserved": True,
            "serializedSVGPathsAndTextMatch": True,
            "manuscriptSHA256": manuscript_hashes,
            "revisionLoopPrintProofs": cycle_proofs,
            "rows": len(records),
            "fourDirectionsBothStyles": True,
            "shortAutoA5": short_fold,
            "folded": sum(bool(row["fold"]) for row in records),
            "manualUnavailableReported": sum(
                "paper-fold-unavailable" in row["diagnostics"] for row in records
            ),
            "externalRequests": network,
            "pageErrors": problems,
            "records": records,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    summary = inspect(args.browser, args.dist.resolve(), args.screenshot)
    if args.output:
        write_json(args.output, summary)
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "records"}, ensure_ascii=False
        )
    )
