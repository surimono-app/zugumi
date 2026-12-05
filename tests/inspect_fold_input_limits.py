"""Exercise real public API limits on compact, expanded and framed manuscripts."""

import argparse
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json


def body(count, groups, style=False):
    lines = ["flowchart RL"]
    for g in range(groups):
        lines.extend([f'subgraph frame{g}["編集部 {g}"]', "direction TB"])
    for i in range(count):
        lines.append(f'N{i}["工程 {i}"]')
    for i in range(1, count):
        op = "-.->" if i % 7 == 0 else ("---->" if i % 31 == 0 else "-->")
        lines.append(f"N{i - 1} {op} N{i}")
    if style:
        lines += ["N2 -->|確認| N4", "N5 o--o N8", "style N3 stroke-width:4px"]
    lines += ["end"] * groups
    return "\n".join(lines)


def fanout():
    # Official Mermaid expands the two endpoint lists to 31 × 21 individual edges.
    return (
        "flowchart TB\n"
        + " & ".join(f"A{i}" for i in range(31))
        + " --> "
        + " & ".join(f"B{i}" for i in range(21))
    )


def resolved_lengths(page, browser):
    for direction in ("TB", "BT", "LR", "RL"):
        flat = direction in ("LR", "RL")
        along, cross = ("x", "y") if flat else ("y", "x")
        for rank in (1, 3, 16, 17):
            arrow = "-" * (rank + 1) + ">"
            source = (
                "flowchart "
                + direction
                + "\n"
                + "\n".join(f"N{i} {arrow} N{i + 1}" for i in range(17))
            )
            for mode in ("off", "linear"):
                paper = {
                    "widthPt": 480 if flat else 1100,
                    "heightPt": 1100 if flat else 400,
                    "plannedScale": 1,
                }
                r = render(
                    page,
                    source,
                    mode="view",
                    paper=paper,
                    allowOverflow=True,
                    paperFold=mode,
                )
                assert r["ok"] and r["source"] == source
                layout = r["layout"]
                fold = layout.get("fold")
                # The pinned official FlowDB caps long arrows at 10 ranks.
                resolved = min(rank, 10)
                turns = 0
                assert len(layout["edges"]) == 17
                for i, e in enumerate(layout["edges"]):
                    assert (e["start"], e["end"], e["minLength"], e["arrowEnd"]) == (
                        f"N{i}",
                        f"N{i + 1}",
                        resolved,
                        "arrow_point",
                    )
                    a, b = e["points"][0], e["points"][-1]
                    if fold and abs(a[along] - b[along]) < 0.00001:
                        turns += 1
                        assert (
                            b[cross] - a[cross]
                            >= resolved * (2 * layout["markerSize"] + 1) - 0.001
                        )
                assert not fold or (r["fits"] and turns == fold["lanes"] - 1)
                yield {
                    "browser": browser,
                    "direction": direction,
                    "sourceLength": rank,
                    "resolvedLength": resolved,
                    "policy": mode,
                    "turns": turns,
                }


def run(dist, output):
    cases = {
        "within-group-budget": (body(299, 1), None),
        "over-by-group": (body(300, 1, True), "layout-budget"),
        "over-implicit": (
            "flowchart LR\n" + " --> ".join(f"A{i}" for i in range(500)),
            "layout-budget",
        ),
        "over-nested": (body(300, 2, True), "layout-budget"),
        "fanout": (fanout(), "source-edge-limit"),
    }
    rows, lengths = [], []
    for browser in ("chromium", "webkit"):
        with (
            browser_session(engine=browser, strict=True) as (ctx, meta, net),
            clean_consumer(ctx, dist=dist) as page,
        ):
            for key, (source, code) in cases.items():
                for mode in ("off", "branches"):
                    r = render(
                        page,
                        source,
                        mode="view",
                        allowOverflow=True,
                        paperFold=mode,
                        paperFoldWhen="elongated",
                    )
                    assert r["source"] == source
                    if code:
                        assert not r["ok"] and any(
                            d["code"] == code for d in r["diagnostics"]
                        ), (key, r["diagnostics"])
                        assert "svg" not in r
                    else:
                        assert (
                            r["ok"]
                            and len(r["layout"]["nodes"]) == 299
                            and len(r["layout"]["groups"]) == 1
                        ), (key, r["diagnostics"])
                    rows.append(
                        {
                            "browser": browser,
                            "case": key,
                            "policy": mode,
                            "ok": r["ok"],
                            "fold": r.get("layout", {}).get("fold"),
                            "diagnostics": [
                                {"code": d["code"], "path": d["path"]}
                                for d in r["diagnostics"]
                            ],
                        }
                    )
                    print(rows[-1], flush=True)
            for name in ("paperFold", "paperFoldWhen"):
                for value in (None, False, 1, "bad"):
                    r = render(page, "flowchart LR\nA-->B", **{name: value})
                    assert (
                        not r["ok"]
                        and r["diagnostics"][0]["code"] == "request.invalid"
                        and r["diagnostics"][0]["path"] == name
                        and "svg" not in r
                    )
                    rows.append(
                        {
                            "browser": browser,
                            "option": name,
                            "invalid": value,
                            "caught": True,
                        }
                    )
            lengths.extend(resolved_lengths(page, browser))
            assert not net
    write_json(
        output,
        {
            "bundleSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
            "checks": len(rows) + len(lengths),
            "edgeLengths": lengths,
            "records": rows,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.dist, args.output)
