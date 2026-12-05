"""Compare a supplied kit manuscript with its contract without recording its text."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from browser_env import browser_session, clean_consumer, render, write_json


def assert_contract(layout, expected):
    nodes = {node["id"]: node for node in layout["nodes"]}
    groups = {group["id"]: group for group in layout["groups"]}
    edges = layout["edges"]
    assert layout["direction"] == expected["direction"], "図の方向"
    assert set(nodes) == set(expected["nodeIds"]), "ノードの集合"
    assert Counter((e["start"], e["end"]) for e in edges) == Counter(
        map(tuple, expected["edges"])
    ), "向き・多重度を含む辺集合"
    assert set(groups) == set(expected["groups"]), "グループの集合"
    for group, members in expected["groups"].items():
        assert {n["id"] for n in nodes.values() if n.get("parent") == group} == set(
            members
        ), "ノードの所属"
    fan = expected["fanIn"]
    incoming = [e for e in edges if e["end"] == fan["target"]]
    assert Counter(e["start"] for e in incoming) == Counter(fan["sources"]), (
        "合流の始点"
    )
    assert len({(e["points"][-1]["x"], e["points"][-1]["y"]) for e in incoming}) == len(
        incoming
    ), "合流先の端点を区別できる"
    assert nodes[expected["decisionNode"]]["shape"] == "diamond", "分岐の形状"
    assert any(
        [e["start"], e["end"]] == expected["dottedEdge"] and e["stroke"] == "dotted"
        for e in edges
    ), "破線の意味"
    line_break = expected["explicitBreakExample"]
    assert nodes[line_break["node"]]["label"]["lines"] == line_break["lines"], (
        "原文の明示改行"
    )
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "groups": len(groups),
        "fanIn": len(incoming),
        "direction": layout["direction"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="入力原稿の .mmd")
    parser.add_argument(
        "--expected", type=Path, required=True, help="キット付属の構造契約JSON"
    )
    parser.add_argument(
        "--output", type=Path, help="指定時のみ寸法・件数・環境を書き出す"
    )
    args = parser.parse_args()
    data = args.source.read_bytes()
    source = data.decode("utf-8")
    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    report = {"sourceSha256": hashlib.sha256(data).hexdigest(), "engines": {}}
    for engine in ["chromium", "webkit"]:
        with (
            browser_session(strict=True, engine=engine) as (context, meta, network),
            clean_consumer(context) as page,
        ):
            cases = []
            for paper in ["A4", "A5"]:
                result = render(page, source, paper=paper)
                assert result["ok"], [d["code"] for d in result["diagnostics"]]
                assert result["fits"], "紙面の収まり"
                cases.append(
                    {
                        "paper": paper,
                        **assert_contract(result["layout"], expected),
                        "bboxCssPx": result["viewBox"],
                        "fits": True,
                    }
                )
            assert not network, "原図の検査中に外部通信が発生しました。"
            report["engines"][engine] = {"environment": meta, "papers": cases}
            print(f"{engine} {meta[engine]} A4/A5 OK")
    if args.output:
        write_json(args.output, report)


if __name__ == "__main__":
    main()
