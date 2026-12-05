"""Exercise inherited reading order, word boundaries and physical ink on connected frame folds."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from collect_paper_examples import unchanged_meaning


def arrow(start, end, label="", head="arrow_point", tail="none"):
    return [start, end, tail, head, label]


CASES = {
    "ledger": {
        "paper": "A5", "direction": "LR", "lanes": 2,
        "labels": {"A": "原本を確認する", "B": "Proofreader", "D": "調査記録の見出しを確定する？",
                   "E": "校了を照合", "F": "配布"},
        "parents": {"A": "C", "B": "C", "D": "O", "E": "P", "F": "P", "I": "O", "C": "I"},
        "directions": {"O": "LR", "I": "BT", "C": "BT", "P": "RL"},
        "edges": [arrow("E", "F"), arrow("A", "B", "原本と照合"), arrow("B", "D"), arrow("D", "E", "承認")],
        "strokes": {"C": 4, "A": 5}, "order": [("A", "B", "BT"), ("E", "F", "RL")],
        "lineBreaks": {"A": "原本を\n\n確認する"}, "words": {"B": "Proofreader"},
    },
    "supplement": {
        "paper": "A4", "direction": "BT", "lanes": 2,
        "labels": {"A": "初校を確認", "B": "再校を確認", "C": "版を確定", "D": "原紙を登録", "E": "台帳を更新"},
        "parents": {"A": "PK", "B": "PK", "C": "ED", "D": "AR", "E": "AR", "ED": "PU", "PK": "ED"},
        "directions": {"PU": "BT", "ED": "RL", "PK": "RL", "AR": "BT"},
        "edges": [arrow("A", "B"), arrow("D", "E"), arrow("B", "C", head="arrow_circle", tail="arrow_circle"),
                  arrow("C", "D", "校了の記録")],
        "strokes": {"ED": 5, "PU": 3}, "order": [("A", "B", "RL"), ("D", "E", "BT")],
    },
    "three-ranks": {
        "paper": "A5", "direction": "LR", "lanes": 3,
        "labels": {"A": "受領", "B": "編集記録を照合する", "C": "原図を確認", "D": "記事を校正",
                   "E": "VersionControl", "F": "配布"},
        "parents": {"A": "A0", "B": "A0", "C": "B0", "D": "B0", "E": "C0", "F": "C0"},
        "directions": {"A0": "LR", "B0": "TB", "C0": "LR"},
        "edges": [arrow("A", "B"), arrow("C", "D"), arrow("E", "F"), arrow("B", "C", "初校"), arrow("D", "E", "校了")],
        "strokes": {"B0": 6}, "order": [("A", "B", "LR"), ("C", "D", "TB"), ("E", "F", "LR")],
        "words": {"E": "VersionControl"},
    },
    "long-word": {
        "paper": "A5", "direction": "RL", "lanes": 2,
        "labels": {"A": "EditorialReferenceIdentifier", "B": "索引の表記を確認する", "C": "初校", "D": "登録"},
        "parents": {"A": "S", "B": "S", "C": "P", "D": "P", "S": "F"},
        "directions": {"P": "RL", "F": "RL", "S": "RL"},
        "edges": [arrow("A", "B"), arrow("C", "D"), arrow("B", "C", "編集部と係が両方確認した場合")],
        "strokes": {"S": 6}, "order": [("A", "B", "RL"), ("C", "D", "RL")],
        "lineBreaks": {"B": "索引の表記を\n\n確認する"}, "words": {"A": "EditorialReferenceIdentifier"},
    },
}


def verify_layout(spec, result, manual):
    layout = result["layout"]
    assert result["placement"]["totalScale"] == 1
    assert layout["direction"] == spec["direction"]
    assert {g["id"]: g["direction"] for g in layout["groups"]} == spec["directions"]
    for n in layout["nodes"] + layout["groups"]:
        assert n.get("parent") == spec["parents"].get(n["id"])
        if n["id"] in spec["strokes"]:
            assert n["paint"]["strokeWidth"] == spec["strokes"][n["id"]]
    nodes = {n["id"]: n for n in layout["nodes"]}
    for start, end, direction in spec["order"]:
        axis = "x" if direction in ("LR", "RL") else "y"
        a, b = nodes[start][axis], nodes[end][axis]
        expected_sign = -1 if direction in ("RL", "BT") else 1
        assert (b - a) * expected_sign > 0, (start, end, direction, a, b)
    for n in nodes.values():
        assert n["label"]["font"]["size"] * 0.75 >= 9
    for key, blank in spec.get("lineBreaks", {}).items():
        # Each paragraph may reflow, but blank paragraphs are part of the source.
        lines = nodes[key]["label"]["lines"]
        assert lines.count("") == 1
        sep = lines.index("")
        assert ["".join(lines[:sep]), "".join(lines[sep + 1:])] == blank.split("\n\n")
    if manual:
        fold = layout.get("fold")
        assert result["fits"] and fold and fold.get("frameRanks") and fold["style"] == "return"
        assert fold["lanes"] == spec["lanes"]
        for node, word in spec.get("words", {}).items():
            assert word in nodes[node]["label"]["lines"]


def inspect(browser, dist):
    inspector = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    routes = {}
    with browser_session(engine=browser) as (ctx, env, requests), clean_consumer(ctx, dist=dist) as page:
        for key, spec in CASES.items():
            source = (ROOT / f"fixtures/frame-boundaries/{key}.mmd").read_text()
            common = {"source": source, "theme": "shoseki", **spec, "heavy": spec["strokes"]}
            rows = {}
            baseline = None
            for mode, options in [
                ("off", {"paperFold": "off"}),
                ("auto", {"paperFold": "auto"}),
                ("elongated", {"paperFold": "auto", "paperFoldWhen": "elongated"}),
                ("return", {"paperFold": "branches", "paperFoldStyle": "return", "paperFoldLanes": spec["lanes"]}),
            ]:
                check = page.evaluate(inspector, {**common, **options})
                assert check["ok"] and not check["issues"], (key, mode, check.get("issues"), check.get("diagnostics"))
                manual = mode == "return"
                result = render(page, source, theme="shoseki", paper=spec["paper"],
                                mode="proof" if manual else "view", allowOverflow=not manual, **options)
                assert result["ok"], (key, mode, result["diagnostics"])
                verify_layout(spec, result, manual)
                if key == "long-word" and mode == "elongated":
                    assert result["fits"] and result["layout"].get("fold", {}).get("frameRanks")
                    label = next(n["label"] for n in result["layout"]["nodes"] if n["id"] == "A")
                    assert label["lines"] == [spec["words"]["A"]]
                meaning = unchanged_meaning(result["svg"])
                if mode == "off":
                    baseline = meaning
                assert meaning == baseline, (key, mode)
                rows[mode] = {
                    "fits": result["fits"], "fold": result["layout"].get("fold"),
                    "widthMM": round(result["placement"]["after"]["widthPt"] * 25.4 / 72, 2),
                    "heightMM": round(result["placement"]["after"]["heightPt"] * 25.4 / 72, 2),
                    "checkedMarkers": check["checkedTerminals"], "markerOrInkIssues": check["issues"],
                    "wordsOnOneLine": all(
                        word in n["label"]["lines"] for n in result["layout"]["nodes"]
                        for key, word in spec.get("words", {}).items() if key == n["id"]
                    ),
                }
            routes[key] = {"paper": spec["paper"], "directions": spec["directions"], "results": rows}
        assert not requests
    return {"browser": browser, "version": env[browser], "bundleSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "cases": routes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium","webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT/"dist")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(args.browser, args.dist.resolve())
    write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
