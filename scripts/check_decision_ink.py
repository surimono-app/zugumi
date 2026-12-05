"""Check Japanese decision text and actual sloping-edge clearance on narrow printed paper."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_complex_proofs import contract
from coverage_geometry import MEASURE_TEXT, examine_svg
from generate_route_manuscripts import cases as generated_manuscripts

# Two-kanji labels and forced breaks challenge opposite ends of the problem:
# author breaks always survive; automatic lines change with available width.
LABELS = {
    "seven-decisions": ["例示", "分類", "保存", "撮影", "照合", "転記", "受領"],
    "punctuation": [
        "「再校（第二版）」ですか？",
        "「推敲」済み？",
        "参照は必要ですか？",
    ],
    "hard-breaks": [
        "確認<br/>結果",
        "例<br/>示",
        "一行目<br/><br/>三行目",
        "A5判・第2版",
    ],
    "mixed-text": [
        "PDF/A-2u の色を維持できますか？",
        "ISBN 978-4 の控えは？",
        "データの番号を確認",
    ],
    "long-text": ["登録票を照合し、申込書の修正点を確認する。" * 4, "受付", "完了"],
}
WIDTHS = [60, 85, 118, 180]


def manuscript(labels, direction):
    source = [
        f"flowchart {direction}",
        '  start(["資料を開く"])',
        '  done(["確認完了"])',
    ]
    for i, label in enumerate(labels):
        source.append(f'  q{i}{{"{label}"}}')
    for i in range(len(labels)):
        source.extend([f"  start --> q{i}", f"  q{i} --> done"])
    return "\n".join(source) + "\n"


def inspect(host, case, source, width, theme):
    paper = {
        "widthPt": width * 72 / 25.4,
        "heightPt": 180 * 72 / 25.4,
        "plannedScale": 1,
    }
    opts = {"paper": paper, "theme": theme, "paperFold": "auto"}
    result = render(host, source, mode="proof", **opts)
    diag = [d["code"] for d in result["diagnostics"]]
    if not result["ok"]:
        assert "svg" not in result and set(diag) == {"paper.overflow"}, result[
            "diagnostics"
        ]
        result = render(host, source, mode="view", allowOverflow=True, **opts)
    assert result["ok"] and result["source"] == source
    diagram = examine_svg(case, result, allow_overflow=not result["fits"])
    assert not diagram["paintIssues"]
    ink = host.evaluate(
        MEASURE_TEXT,
        {"svg": result["svg"], "headings": [], "theme": theme, "fontSizes": {}},
    )
    assert not ink["issues"] and ink["diamondClearanceEm"] > 0, ink
    questions = [n for n in result["layout"]["nodes"] if n["shape"] == "diamond"]
    for n in questions:
        for line in n["label"]["lines"]:
            # The manuscript only prescribes break lines at legal boundaries.
            assert not line.endswith(tuple("（「［【")) and not line.startswith(
                tuple("）、。］】")
            ), (n["id"], line)
    if case["id"] == "punctuation" and width == 85 and theme == "senmei":
        assert result["fits"], result["diagnostics"]
    lines = questions[0]["label"]["lines"]
    if case["id"] == "long-text":
        assert len(lines) < len(LABELS["long-text"][0]) * 0.55, lines
    return {
        "fits": result["fits"],
        "physicalSizeMm": [diagram["widthMm"], diagram["heightMm"]],
        "firstDecision": lines,
        "inkClearanceEm": round(ink["diamondClearanceEm"], 4),
        "minNodePt": min(n["label"]["font"]["size"] for n in questions) * 0.75,
        "nodes": diagram["nodes"],
        "edges": diagram["edges"],
        "diagnostics": diag,
    }


def check_frame_crossings(host):
    # Font measurement changes which ranks the horizontal fitting pass can
    # retain. Pin all four actual manuscripts found in the 480-source sweep.
    expected = {
        "cross-frames-LR-02": 0,
        "nested-exit-LR-07": 1,
        "nested-exit-RL-07": 0,
        "nested-exit-LR-11": 0,
    }
    inspector = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    records = {}
    for case in generated_manuscripts():
        if case.key not in expected:
            continue
        result = host.evaluate(inspector, asdict(case))
        assert result["ok"] and result["fits"] and not result["issues"], (
            case.key,
            result,
        )
        assert result["crossings"] <= expected[case.key], (case.key, result)
        proof = render(
            host, case.source, theme=case.theme, paper=case.paper, mode="proof"
        )
        assert proof["ok"] and proof["fits"] and proof["source"] == case.source
        records[case.key] = {
            "sourceSHA256": sha256(case.source.encode()).hexdigest(),
            "theme": case.theme,
            "paper": case.paper,
            "crossings": result["crossings"],
            "widthPx": result["widthPx"],
            "heightPx": result["heightPx"],
        }
    assert set(records) == set(expected)
    return records


def run(args):
    rows = []
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, env, network),
        clean_consumer(ctx, dist=args.dist) as host,
    ):
        frame_regressions = check_frame_crossings(host)
        for name, labels in LABELS.items():
            for direction in ("TB", "BT", "LR", "RL"):
                source = manuscript(labels, direction)
                if name == "seven-decisions" and direction == "TB":
                    assert (
                        source
                        == (ROOT / "fixtures/typesetting/two-kanji.mmd").read_text()
                    )
                case = contract(
                    {"id": name, "direction": direction},
                    source,
                    (len(labels) + 2, len(labels) * 2, 0),
                )
                for width in WIDTHS:
                    for theme in args.themes:
                        try:
                            result = inspect(host, case, source, width, theme)
                        except Exception as exc:
                            raise AssertionError(
                                (name, direction, width, theme, str(exc))
                            ) from exc
                        rows.append(
                            {
                                "case": name,
                                "direction": direction,
                                "widthMm": width,
                                "theme": theme,
                                **result,
                            }
                        )
            print(name, len(rows), flush=True)
        assert not network
    short = [
        r
        for r in rows
        if r["case"] == "seven-decisions"
        and r["direction"] == "TB"
        and r["theme"] == "shoseki"
    ]
    if short:
        assert any(r["firstDecision"] == ["例", "示"] for r in short) and any(
            r["firstDecision"] == ["例示"] for r in short
        )
    write_json(
        args.output,
        {
            "coreSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
            "environment": env,
            "combinations": len(rows),
            "frameRegressions": frame_regressions,
            "physicalFits": sum(r["fits"] for r in rows),
            "minInkClearanceEm": min(r["inkClearanceEm"] for r in rows),
            "minMeasuredNodePt": min(r["minNodePt"] for r in rows),
            "externalRequests": network,
            "records": rows,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    p.add_argument("--themes", nargs="+", default=["shoseki", "senmei", "benigara"])
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, required=True)
    run(p.parse_args())
